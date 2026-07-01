from __future__ import annotations
import json
import logging
from pathlib import Path

from ..llm import LLMClient, render_prompt
from ..config import load_prompt

logger = logging.getLogger(__name__)


SYSTEM = "你是一位资深医学教学片策划顾问。严格按用户要求输出结构化 JSON，不输出任何解释文字。"


def refine_requirements(
    llm: LLMClient,
    user_requirement: str,
    background: str,
    out_path: Path,
) -> dict:
    template = load_prompt("01_refine_requirements")

    summary = background[:2000]

    user_prompt = render_prompt(
        template,
        {
            "user_requirement": user_requirement.strip(),
            "background_summary": summary,
        },
    )

    logger.info("Step1: 提炼模糊需求 → 结构化精准需求")
    result = llm.chat_json(SYSTEM, user_prompt)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info(f"Step1 完成 → {out_path}")
    return result
