from __future__ import annotations
import json
import logging
from pathlib import Path

from ..llm import LLMClient, render_prompt
from ..config import load_prompt
from ..docx_io import write_storyboard_docx, write_storyboard_xlsx

logger = logging.getLogger(__name__)


SYSTEM = "你是资深分镜导演。严格按用户要求输出 JSON 分镜表，不输出任何解释。"

CHAPTER_INSTRUCTION = (
    "\n\n# 重要：本次只为下方 plan_json.chapters[0] 这一个章节生成镜头\n"
    "- 不要生成其它章节\n"
    "- 输出 JSON 的 shots 数组只包含这一个章节的镜头（一般 4-10 个）\n"
    "- shot_no 从 1 开始重新编号即可（外层会统一重排）\n"
    "- chapter_id / chapter_name 字段必须填本章的 id 和 name"
)


def generate_storyboard(
    llm: LLMClient,
    plan: dict,
    background: str,
    out_json: Path,
    out_docx: Path,
    out_xlsx: Path,
) -> dict:
    template = load_prompt("03_storyboard")
    chapters = plan.get("chapters", [])
    project_title = plan.get("project_title", "")

    if not chapters:
        # 兼容旧 plan：没有 chapters 时退化为整体生成
        logger.warning("Step3: plan 中无 chapters，使用整体生成模式")
        user_prompt = render_prompt(template, {
            "plan_json": plan,
            "background_full": background,
        })
        storyboard = llm.chat_json(SYSTEM, user_prompt, max_tokens=8000)
        all_shots = storyboard.get("shots", [])
    else:
        all_shots = []
        for idx, ch in enumerate(chapters, 1):
            logger.info(f"Step3: 生成第 {idx}/{len(chapters)} 章「{ch.get('name', '')}」的镜头")
            single_plan = {
                "project_title": project_title,
                "total_duration_min": plan.get("total_duration_min"),
                "chapters": [ch],
            }
            user_prompt = render_prompt(template, {
                "plan_json": single_plan,
                "background_full": background,
            }) + CHAPTER_INSTRUCTION

            try:
                chapter_storyboard = llm.chat_json(SYSTEM, user_prompt, max_tokens=8000)
            except Exception as e:
                logger.error(f"第 {idx} 章生成失败：{e}")
                continue

            chapter_shots = chapter_storyboard.get("shots", [])
            for s in chapter_shots:
                if not s.get("chapter_id"):
                    s["chapter_id"] = ch.get("id")
                if not s.get("chapter_name"):
                    s["chapter_name"] = ch.get("name")
            all_shots.extend(chapter_shots)

    # 全局重新编号
    for i, s in enumerate(all_shots, 1):
        s["shot_no"] = i

    storyboard = {
        "project_title": project_title,
        "total_shots": len(all_shots),
        "shots": all_shots,
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(storyboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_storyboard_docx(storyboard, out_docx)
    write_storyboard_xlsx(storyboard, out_xlsx)
    logger.info(f"Step3 完成 → 共 {len(all_shots)} 个镜头")
    return storyboard
