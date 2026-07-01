"""命令行入口

# 跑全流程
python cli.py --background "F:\\Claudecode\\案例\\相关背景资料.docx" \
              --requirement "F:\\Claudecode\\案例\\需求.docx" \
              --project demo

# 单步重跑（依赖前一步输出）
python cli.py --step plan       --project demo
python cli.py --step storyboard --project demo
python cli.py --step image      --project demo
python cli.py --step image      --project demo --shots 5,7,12
python cli.py --step review     --project demo
"""
from __future__ import annotations
import argparse
import logging
import sys
from pathlib import Path

from src.config import load_config
from src.pipeline import Pipeline


def _setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def _parse_shots(s: str | None) -> list[int] | None:
    if not s:
        return None
    return [int(x.strip()) for x in s.split(",") if x.strip()]


def _print_progress(done: int, total: int, _path, exc):
    bar = "█" * (done * 30 // max(total, 1)) + "░" * (30 - done * 30 // max(total, 1))
    sys.stdout.write(f"\r  [{bar}] {done}/{total}")
    sys.stdout.flush()
    if done == total:
        sys.stdout.write("\n")


def _print_review_progress(done: int, total: int):
    bar = "█" * (done * 30 // max(total, 1)) + "░" * (30 - done * 30 // max(total, 1))
    sys.stdout.write(f"\r  [{bar}] {done}/{total}")
    sys.stdout.flush()
    if done == total:
        sys.stdout.write("\n")


def main():
    parser = argparse.ArgumentParser(description="医学教学片分镜头自动生成系统")
    parser.add_argument("--config", help="配置文件路径", default=None)
    parser.add_argument("--project", required=True, help="项目名（输出目录名）")
    parser.add_argument("--background", help="背景资料文件（docx 或 txt）")
    parser.add_argument("--requirement", help="教学需求文件（docx 或 txt）")
    parser.add_argument(
        "--step",
        choices=["all", "refine", "plan", "storyboard", "image", "review"],
        default="all",
        help="单步执行（默认 all 跑全流程）",
    )
    parser.add_argument("--shots", help="只重跑指定镜头（逗号分隔），用于 image/review")
    parser.add_argument(
        "--prompt-lang",
        choices=["en", "zh"],
        default="en",
        help="图片 prompt 语言（en 适合 Flux/MJ/DALL-E，zh 适合通义/即梦）",
    )
    args = parser.parse_args()

    _setup_logging()
    cfg = load_config(args.config)
    pipe = Pipeline(cfg, args.project)

    only_shots = _parse_shots(args.shots)

    if args.step == "all":
        if not args.background or not args.requirement:
            parser.error("--step all 需要 --background 和 --requirement")
        result = pipe.run_all(
            args.background,
            args.requirement,
            prompt_lang=args.prompt_lang,
            on_image_progress=_print_progress,
            on_review_progress=_print_review_progress,
        )
        print(f"\n✓ 全流程完成 → {result['project_dir']}")
        return

    if args.step == "refine":
        if not args.background or not args.requirement:
            parser.error("--step refine 需要 --background 和 --requirement")
        bg, req = pipe.prepare_inputs(args.background, args.requirement)
        pipe.run_step1(req, bg)
        print(f"✓ Step1 完成 → {pipe.refined_path}")
        return

    if args.step == "plan":
        refined = pipe.load_existing("refined")
        if not refined:
            parser.error("未找到 refined_requirements.json，先跑 --step refine")
        bg = (pipe.inputs_dir / "background.txt").read_text(encoding="utf-8")
        pipe.run_step2(refined, bg)
        print(f"✓ Step2 完成 → {pipe.plan_docx_path}")
        return

    if args.step == "storyboard":
        plan = pipe.load_existing("plan")
        if not plan:
            parser.error("未找到 plan.json，先跑 --step plan")
        bg = (pipe.inputs_dir / "background.txt").read_text(encoding="utf-8")
        pipe.run_step3(plan, bg)
        print(f"✓ Step3 完成 → {pipe.storyboard_docx_path}")
        return

    if args.step == "image":
        storyboard = pipe.load_existing("storyboard")
        if not storyboard:
            parser.error("未找到 storyboard.json，先跑 --step storyboard")
        refined = pipe.load_existing("refined") or {}
        visual_style = refined.get("visual_style", {})
        pipe.run_step4(
            storyboard,
            visual_style,
            only_shots=only_shots,
            prompt_lang=args.prompt_lang,
            on_progress=_print_progress,
        )
        print(f"✓ Step4 完成 → {pipe.images_dir}")
        return

    if args.step == "review":
        storyboard = pipe.load_existing("storyboard")
        image_prompts = pipe.load_existing("image_prompts")
        if not storyboard or not image_prompts:
            parser.error("缺少 storyboard 或 image_prompts，先跑 --step storyboard 和 --step image")
        images = pipe.list_existing_images()
        if not images:
            parser.error("未找到图片，先跑 --step image")
        pipe.run_step5(
            storyboard,
            image_prompts,
            images,
            only_shots=only_shots,
            on_progress=_print_review_progress,
        )
        print(f"✓ Step5 完成 → {pipe.review_md_path}")
        return


if __name__ == "__main__":
    main()
