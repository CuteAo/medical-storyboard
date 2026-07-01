from __future__ import annotations
import json
import logging
from pathlib import Path

from ..llm import LLMClient, render_prompt
from ..config import load_prompt
from ..docx_io import write_plan_docx

logger = logging.getLogger(__name__)


SYSTEM = "你是医学纪录片总策划。严格按用户要求输出结构化 JSON 策划方案，不输出任何解释。"


def generate_plan(
    llm: LLMClient,
    refined: dict,
    background: str,
    out_json: Path,
    out_docx: Path,
) -> dict:
    template = load_prompt("02_plan")

    user_prompt = render_prompt(
        template,
        {
            "refined_requirements": refined,
            "background_full": background,
        },
    )

    logger.info("Step2: 生成策划方案")
    plan = llm.chat_json(SYSTEM, user_prompt, max_tokens=8192)

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_plan_docx(plan, out_docx)
    logger.info(f"Step2 完成 → {out_json.name}, {out_docx.name}")
    return plan
