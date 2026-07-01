from __future__ import annotations
import re
from pathlib import Path
from datetime import datetime

from .config import PROJECT_ROOT


PROMPTS_DIR = PROJECT_ROOT / "prompts"
DEFAULTS_DIR = PROMPTS_DIR / ".defaults"

PROMPT_FILES = {
    "01_refine_requirements": "01 需求精炼",
    "02_plan": "02 策划方案",
    "03_storyboard": "03 分镜头脚本",
    "04_image_prompt": "04 图片 Prompt",
    "05_review": "05 专业审查",
}


def ensure_defaults() -> None:
    DEFAULTS_DIR.mkdir(parents=True, exist_ok=True)
    for stem in PROMPT_FILES:
        cur = PROMPTS_DIR / f"{stem}.md"
        bak = DEFAULTS_DIR / f"{stem}.md"
        if cur.exists() and not bak.exists():
            bak.write_text(cur.read_text(encoding="utf-8"), encoding="utf-8")


def list_prompts() -> list[dict]:
    ensure_defaults()
    out = []
    for stem, label in PROMPT_FILES.items():
        cur = PROMPTS_DIR / f"{stem}.md"
        bak = DEFAULTS_DIR / f"{stem}.md"
        out.append({
            "stem": stem,
            "label": label,
            "path": str(cur),
            "exists": cur.exists(),
            "modified": datetime.fromtimestamp(cur.stat().st_mtime).strftime("%Y-%m-%d %H:%M") if cur.exists() else "",
            "size": cur.stat().st_size if cur.exists() else 0,
            "modified_from_default": (
                cur.exists() and bak.exists()
                and cur.read_text(encoding="utf-8") != bak.read_text(encoding="utf-8")
            ),
        })
    return out


def read_prompt(stem: str) -> str:
    p = PROMPTS_DIR / f"{stem}.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def read_default(stem: str) -> str:
    p = DEFAULTS_DIR / f"{stem}.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def save_prompt(stem: str, content: str, backup: bool = True) -> Path:
    ensure_defaults()
    cur = PROMPTS_DIR / f"{stem}.md"
    if backup and cur.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        bak_dir = PROMPTS_DIR / ".history"
        bak_dir.mkdir(parents=True, exist_ok=True)
        (bak_dir / f"{stem}.{ts}.md").write_text(
            cur.read_text(encoding="utf-8"), encoding="utf-8"
        )
    cur.write_text(content, encoding="utf-8")
    return cur


def restore_default(stem: str) -> Path:
    bak = DEFAULTS_DIR / f"{stem}.md"
    cur = PROMPTS_DIR / f"{stem}.md"
    if not bak.exists():
        raise FileNotFoundError(f"默认版本不存在：{bak}")
    cur.write_text(bak.read_text(encoding="utf-8"), encoding="utf-8")
    return cur


def extract_variables(prompt_text: str) -> list[str]:
    return sorted(set(re.findall(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", prompt_text)))
