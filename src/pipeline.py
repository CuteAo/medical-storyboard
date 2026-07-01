from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Callable

from .config import AppConfig
from .llm import LLMClient
from .image_gen import ImageGenerator
from .vision import VisionReviewer
from .docx_io import read_docx_text
from .steps import (
    refine_requirements,
    generate_plan,
    generate_storyboard,
    generate_images,
    review_storyboard,
)

logger = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, cfg: AppConfig, project_name: str):
        self.cfg = cfg
        self.project_name = project_name
        self.project_dir = cfg.pipeline.output_dir / project_name
        self.project_dir.mkdir(parents=True, exist_ok=True)

        self.inputs_dir = self.project_dir / "00_inputs"
        self.images_dir = self.project_dir / "04_images"

        self.refined_path = self.project_dir / "01_refined_requirements.json"
        self.plan_json_path = self.project_dir / "02_plan.json"
        self.plan_docx_path = self.project_dir / "02_plan.docx"
        self.storyboard_json_path = self.project_dir / "03_storyboard.json"
        self.storyboard_docx_path = self.project_dir / "03_storyboard.docx"
        self.storyboard_xlsx_path = self.project_dir / "03_storyboard.xlsx"
        self.image_prompts_path = self.project_dir / "04_image_prompts.json"
        self.grid_path = self.project_dir / "04_grid.png"
        self.review_json_path = self.project_dir / "05_review.json"
        self.review_md_path = self.project_dir / "05_review.md"

        self.llm = LLMClient(cfg.llm)
        self.image_gen = ImageGenerator(cfg.image)
        self.reviewer = VisionReviewer(cfg.review)

    def prepare_inputs(
        self,
        background_source: Path | str,
        requirement_source: Path | str,
    ) -> tuple[str, str]:
        self.inputs_dir.mkdir(parents=True, exist_ok=True)

        background = self._extract_text(Path(background_source))
        requirement = self._extract_text(Path(requirement_source))

        (self.inputs_dir / "background.txt").write_text(background, encoding="utf-8")
        (self.inputs_dir / "requirement.txt").write_text(requirement, encoding="utf-8")
        return background, requirement

    def _extract_text(self, source: Path) -> str:
        if not source.exists():
            return str(source)
        if source.suffix.lower() == ".docx":
            return read_docx_text(source)
        return source.read_text(encoding="utf-8")

    def run_step1(self, requirement: str, background: str) -> dict:
        return refine_requirements(self.llm, requirement, background, self.refined_path)

    def run_step2(self, refined: dict, background: str) -> dict:
        return generate_plan(
            self.llm, refined, background, self.plan_json_path, self.plan_docx_path
        )

    def run_step3(self, plan: dict, background: str) -> dict:
        return generate_storyboard(
            self.llm,
            plan,
            background,
            self.storyboard_json_path,
            self.storyboard_docx_path,
            self.storyboard_xlsx_path,
        )

    def run_step4(
        self,
        storyboard: dict,
        visual_style: dict,
        only_shots: list[int] | None = None,
        prompt_lang: str = "en",
        on_progress: Callable | None = None,
    ) -> tuple[dict, dict[int, Path]]:
        return generate_images(
            self.llm,
            self.image_gen,
            storyboard,
            visual_style,
            self.image_prompts_path,
            self.images_dir,
            self.grid_path if self.cfg.pipeline.generate_grid else None,
            self.cfg.pipeline.grid_columns,
            only_shots=only_shots,
            prompt_lang=prompt_lang,
            on_progress=on_progress,
        )

    def run_step5(
        self,
        storyboard: dict,
        image_prompts: dict,
        images: dict[int, Path],
        only_shots: list[int] | None = None,
        on_progress: Callable | None = None,
    ) -> dict:
        return review_storyboard(
            self.reviewer,
            storyboard,
            image_prompts,
            images,
            self.review_json_path,
            self.review_md_path,
            only_shots=only_shots,
            on_progress=on_progress,
        )

    def run_all(
        self,
        background_source: Path | str,
        requirement_source: Path | str,
        prompt_lang: str = "en",
        on_image_progress: Callable | None = None,
        on_review_progress: Callable | None = None,
    ) -> dict:
        background, requirement = self.prepare_inputs(background_source, requirement_source)

        refined = self.run_step1(requirement, background)
        plan = self.run_step2(refined, background)
        storyboard = self.run_step3(plan, background)

        visual_style = refined.get("visual_style", {})
        image_prompts, images = self.run_step4(
            storyboard,
            visual_style,
            prompt_lang=prompt_lang,
            on_progress=on_image_progress,
        )

        review = self.run_step5(
            storyboard, image_prompts, images, on_progress=on_review_progress
        )

        return {
            "project_dir": str(self.project_dir),
            "refined": refined,
            "plan": plan,
            "storyboard": storyboard,
            "image_prompts": image_prompts,
            "images": {k: str(v) for k, v in images.items()},
            "review": review,
        }

    def load_existing(self, kind: str) -> dict | None:
        path_map = {
            "refined": self.refined_path,
            "plan": self.plan_json_path,
            "storyboard": self.storyboard_json_path,
            "image_prompts": self.image_prompts_path,
            "review": self.review_json_path,
        }
        p = path_map.get(kind)
        if p and p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return None

    def list_existing_images(self) -> dict[int, Path]:
        if not self.images_dir.exists():
            return {}
        result: dict[int, Path] = {}
        for f in sorted(self.images_dir.glob("shot_*.png")):
            try:
                sn = int(f.stem.split("_")[1])
                result[sn] = f
            except (IndexError, ValueError):
                continue
        return result
