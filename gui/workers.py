"""后台工作线程 —— 跑 LLM/图片/审查的耗时调用，不阻塞 UI"""
from __future__ import annotations
import traceback
from typing import Any, Callable
from pathlib import Path

from PySide6.QtCore import QThread, Signal


class GenericWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    log = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            result = self._fn(*self._args, **self._kwargs)
            self.succeeded.emit(result)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}\n\n{traceback.format_exc()}")


class FullPipelineWorker(QThread):
    step_started = Signal(str)
    step_done = Signal(str, object)
    image_progress = Signal(int, int, str)
    review_progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)
    log = Signal(str)

    def __init__(
        self,
        pipe,
        background: str,
        requirement: str,
        prompt_lang: str = "en",
    ):
        super().__init__()
        self.pipe = pipe
        self.background = background
        self.requirement = requirement
        self.prompt_lang = prompt_lang

    def run(self):
        try:
            self.pipe.inputs_dir.mkdir(parents=True, exist_ok=True)
            (self.pipe.inputs_dir / "background.txt").write_text(self.background, encoding="utf-8")
            (self.pipe.inputs_dir / "requirement.txt").write_text(self.requirement, encoding="utf-8")

            self.step_started.emit("Step 1: 提炼结构化需求")
            refined = self.pipe.run_step1(self.requirement, self.background)
            self.step_done.emit("step1", refined)

            self.step_started.emit("Step 2: 生成策划方案")
            plan = self.pipe.run_step2(refined, self.background)
            self.step_done.emit("step2", plan)

            self.step_started.emit("Step 3: 展开分镜头脚本")
            storyboard = self.pipe.run_step3(plan, self.background)
            self.step_done.emit("step3", storyboard)

            self.step_started.emit("Step 4: 生成图片 prompt + 调用图片 API")

            def img_cb(done, total, path, exc):
                msg = f"{done}/{total}" + (f" 失败: {exc}" if exc else "")
                self.image_progress.emit(done, total, msg)

            image_prompts, images = self.pipe.run_step4(
                storyboard,
                refined.get("visual_style", {}),
                prompt_lang=self.prompt_lang,
                on_progress=img_cb,
            )
            self.step_done.emit("step4", {"prompts": image_prompts, "images": {k: str(v) for k, v in images.items()}})

            self.step_started.emit("Step 5: 多模态审查")

            def rev_cb(done, total):
                self.review_progress.emit(done, total)

            review = self.pipe.run_step5(
                storyboard, image_prompts, images,
                on_progress=rev_cb,
            )
            self.step_done.emit("step5", review)

            self.succeeded.emit({
                "refined": refined,
                "plan": plan,
                "storyboard": storyboard,
                "image_prompts": image_prompts,
                "images": images,
                "review": review,
            })
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}\n\n{traceback.format_exc()}")


class ImageStepWorker(QThread):
    progress = Signal(int, int, str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, pipe, storyboard, visual_style, only_shots=None, prompt_lang="en"):
        super().__init__()
        self.pipe = pipe
        self.storyboard = storyboard
        self.visual_style = visual_style
        self.only_shots = only_shots
        self.prompt_lang = prompt_lang

    def run(self):
        try:
            def cb(done, total, path, exc):
                msg = f"{done}/{total}" + (f" 失败: {exc}" if exc else "")
                self.progress.emit(done, total, msg)

            result = self.pipe.run_step4(
                self.storyboard,
                self.visual_style,
                only_shots=self.only_shots,
                prompt_lang=self.prompt_lang,
                on_progress=cb,
            )
            self.succeeded.emit(result)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}\n\n{traceback.format_exc()}")


class ReviewStepWorker(QThread):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, pipe, storyboard, image_prompts, images, only_shots=None):
        super().__init__()
        self.pipe = pipe
        self.storyboard = storyboard
        self.image_prompts = image_prompts
        self.images = images
        self.only_shots = only_shots

    def run(self):
        try:
            def cb(done, total):
                self.progress.emit(done, total)

            result = self.pipe.run_step5(
                self.storyboard,
                self.image_prompts,
                self.images,
                only_shots=self.only_shots,
                on_progress=cb,
            )
            self.succeeded.emit(result)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}\n\n{traceback.format_exc()}")
