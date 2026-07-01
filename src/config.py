from __future__ import annotations
import os
import sys
import yaml
from pathlib import Path
from dataclasses import dataclass
from typing import Any

from . import user_settings


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _source_dir() -> Path:
    """开发模式下，源码所在的项目目录（含 prompts/、config.example.yaml 等内置资源）"""
    if _is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
    return Path(__file__).resolve().parent.parent


def _resolve_project_root() -> Path:
    """决定 PROJECT_ROOT，优先级：
       1. 环境变量 MEDICAL_STORYBOARD_DATA_DIR
       2. 用户 settings.json 里的 data_dir
       3. 打包模式 → AppData/MedicalStoryboard/data
       4. 开发模式 → 项目源码目录
    """
    env = os.environ.get("MEDICAL_STORYBOARD_DATA_DIR")
    if env:
        p = Path(env).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    settings = user_settings.load_settings()
    if settings.get("data_dir"):
        p = Path(settings["data_dir"]).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    if _is_frozen():
        p = user_settings.default_data_dir()
        p.mkdir(parents=True, exist_ok=True)
        return p

    return Path(__file__).resolve().parent.parent


PROJECT_ROOT = _resolve_project_root()
SOURCE_DIR = _source_dir()
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
EXAMPLE_CONFIG_PATH = PROJECT_ROOT / "config.example.yaml"
SOURCE_EXAMPLE_CONFIG_PATH = SOURCE_DIR / "config.example.yaml"
SOURCE_PROMPTS_DIR = SOURCE_DIR / "prompts"


@dataclass
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int


@dataclass
class ImageConfig:
    provider: str
    api_key: str
    base_url: str
    model: str
    size: str
    quality: str
    style: str
    retries: int
    parallel: int
    extra: dict


@dataclass
class ReviewConfig:
    provider: str
    api_key: str
    base_url: str
    model: str


@dataclass
class PipelineConfig:
    shot_count_min: int
    shot_count_max: int
    default_duration: int
    output_dir: Path
    generate_grid: bool
    grid_columns: int


@dataclass
class AppConfig:
    llm: LLMConfig
    image: ImageConfig
    review: ReviewConfig
    pipeline: PipelineConfig
    raw: dict


def load_config(path: Path | str | None = None) -> AppConfig:
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if not p.exists():
        if EXAMPLE_CONFIG_PATH.exists():
            raise FileNotFoundError(
                f"配置文件不存在：{p}\n请复制 {EXAMPLE_CONFIG_PATH.name} 为 config.yaml 并填入 API key"
            )
        raise FileNotFoundError(f"配置文件不存在：{p}")

    with open(p, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    llm_provider = raw["llm"]["provider"]
    llm_block = raw["llm"][llm_provider]
    llm = LLMConfig(
        api_key=os.environ.get("LLM_API_KEY") or llm_block["api_key"],
        base_url=llm_block["base_url"],
        model=llm_block["model"],
        temperature=raw["llm"].get("temperature", 0.4),
        max_tokens=raw["llm"].get("max_tokens", 8192),
    )

    img_provider = raw["image"]["provider"]
    img_block = raw["image"][img_provider]
    image = ImageConfig(
        provider=img_provider,
        api_key=os.environ.get("IMAGE_API_KEY") or img_block.get("api_key", ""),
        base_url=img_block.get("base_url", ""),
        model=img_block.get("model", ""),
        size=img_block.get("size", "1280x720"),
        quality=img_block.get("quality", "standard"),
        style=img_block.get("style", "natural"),
        retries=raw["image"].get("retries", 3),
        parallel=raw["image"].get("parallel", 4),
        extra=img_block,
    )

    rev_provider = raw["review"]["provider"]
    rev_block = raw["review"][rev_provider]
    review = ReviewConfig(
        provider=rev_provider,
        api_key=os.environ.get("REVIEW_API_KEY") or rev_block["api_key"],
        base_url=rev_block.get("base_url", ""),
        model=rev_block["model"],
    )

    pl = raw["pipeline"]
    out_dir = Path(pl.get("output_dir", "./output"))
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    pipeline = PipelineConfig(
        shot_count_min=pl.get("shot_count_min", 8),
        shot_count_max=pl.get("shot_count_max", 30),
        default_duration=pl.get("default_duration", 15),
        output_dir=out_dir,
        generate_grid=pl.get("generate_grid", True),
        grid_columns=pl.get("grid_columns", 5),
    )

    return AppConfig(llm=llm, image=image, review=review, pipeline=pipeline, raw=raw)


def load_prompt(name: str) -> str:
    p = PROJECT_ROOT / "prompts" / name
    if not p.suffix:
        p = p.with_suffix(".md")
    return p.read_text(encoding="utf-8")
