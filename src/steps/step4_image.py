from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Callable

from ..llm import LLMClient, render_prompt
from ..image_gen import ImageGenerator, make_grid, read_image_prompt
from ..config import load_prompt

logger = logging.getLogger(__name__)


PROMPT_SYSTEM = "你是精通 Flux/MJ/DALL-E 的提示词工程师。严格按用户要求输出 JSON，不输出任何解释。"


def _generate_prompts(
    llm: LLMClient,
    storyboard: dict,
    visual_style: dict,
    out_path: Path,
    only_shots: list[int] | None = None,
) -> dict:
    template = load_prompt("04_image_prompt")

    prompts: dict[int, dict] = {}
    if out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            for p in existing.get("prompts", []):
                prompts[int(p["shot_no"])] = p
            logger.info(f"已加载 {len(prompts)} 条历史 prompt（增量补全）")
        except Exception:
            prompts = {}

    shots = storyboard.get("shots", [])
    targets = [s for s in shots if (only_shots is None or int(s["shot_no"]) in only_shots)]

    def _shot_signature(s: dict) -> str:
        keys = ("scene", "action", "narration", "shot_type", "camera_movement",
                "location", "time_of_day", "lighting", "vfx", "key_visual_elements")
        return json.dumps({k: s.get(k) for k in keys}, ensure_ascii=False, sort_keys=True)

    for shot in targets:
        sn = int(shot["shot_no"])
        sig = _shot_signature(shot)
        if only_shots is None and sn in prompts:
            old_sig = prompts[sn].get("_shot_sig")
            if old_sig == sig and "error" not in prompts[sn]:
                continue
            if old_sig and old_sig != sig:
                logger.info(f"  镜头 {sn} 内容已变更，重生成 prompt")

        user = render_prompt(
            template,
            {
                "shot_json": shot,
                "visual_style": visual_style,
            },
        )
        try:
            ip = llm.chat_json(PROMPT_SYSTEM, user, max_tokens=2048)
            ip["shot_no"] = sn
            ip["_shot_sig"] = sig
            prompts[sn] = ip
            logger.info(f"  prompt 镜头 {sn} 完成")
        except Exception as e:
            logger.exception(f"  prompt 镜头 {sn} 失败: {e}")
            prompts[sn] = {"shot_no": sn, "error": str(e), "_shot_sig": sig}

    payload = {
        "project_title": storyboard.get("project_title"),
        "total_shots": len(prompts),
        "prompts": [prompts[k] for k in sorted(prompts)],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def _generate_pictures(
    image_gen: ImageGenerator,
    prompts_payload: dict,
    out_dir: Path,
    on_progress: Callable[[int, int, Path | None, Exception | None], None] | None = None,
    only_shots: list[int] | None = None,
    prompt_lang: str = "en",
) -> dict[int, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[int, Path] = {}
    items: list[tuple[str, str, Path]] = []
    expected_paths: dict[Path, int] = {}

    for p in prompts_payload.get("prompts", []):
        sn = int(p["shot_no"])
        if only_shots is not None and sn not in only_shots:
            continue
        if "error" in p:
            continue
        positive_key = "positive_prompt_en" if prompt_lang == "en" else "positive_prompt_zh"
        positive = p.get(positive_key) or p.get("positive_prompt_en") or p.get("positive_prompt_zh") or ""
        negative = p.get("negative_prompt") or ""
        op = out_dir / f"shot_{sn:02d}.png"
        if only_shots is None and op.exists():
            stored = read_image_prompt(op)
            if stored is not None and stored == positive:
                results[sn] = op
                continue
            if stored is None:
                logger.info(f"  镜头 {sn} 旧图无 prompt 元数据，将重新生成")
            else:
                logger.info(f"  镜头 {sn} prompt 已变更，将重新生成")
        items.append((positive, negative, op))
        expected_paths[op] = sn

    if not items:
        logger.info("无需生成新图片")
        return results

    logger.info(f"开始批量生成 {len(items)} 张图片，并发 {image_gen.cfg.parallel}")
    outcomes = image_gen.generate_batch(items, on_progress=on_progress)
    for op, exc in outcomes.items():
        sn = expected_paths[op]
        if exc is None and op.exists():
            results[sn] = op
        else:
            logger.error(f"镜头 {sn} 图片失败: {exc}")
    return results


def generate_images(
    llm: LLMClient,
    image_gen: ImageGenerator,
    storyboard: dict,
    visual_style: dict,
    out_prompts_json: Path,
    out_images_dir: Path,
    out_grid_path: Path | None = None,
    grid_columns: int = 5,
    only_shots: list[int] | None = None,
    prompt_lang: str = "en",
    on_progress: Callable[[int, int, Path | None, Exception | None], None] | None = None,
) -> tuple[dict, dict[int, Path]]:
    logger.info("Step4: 生成图片 prompt")
    payload = _generate_prompts(llm, storyboard, visual_style, out_prompts_json, only_shots)

    logger.info("Step4: 调用图片 API 生成图片")
    pictures = _generate_pictures(
        image_gen,
        payload,
        out_images_dir,
        on_progress=on_progress,
        only_shots=only_shots,
        prompt_lang=prompt_lang,
    )

    if out_grid_path and pictures:
        ordered = [pictures[k] for k in sorted(pictures)]
        try:
            make_grid(ordered, out_grid_path, columns=grid_columns)
            logger.info(f"Step4: 拼接网格图 → {out_grid_path}")
        except Exception as e:
            logger.warning(f"拼接网格图失败: {e}")

    return payload, pictures
