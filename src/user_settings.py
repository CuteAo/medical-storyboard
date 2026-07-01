"""用户级别的设置（跨次启动持久化）

settings.json 存在用户配置目录，记录用户在 GUI 里选的数据目录等元配置。
不要把 API key / 项目数据放这里——那些归 PROJECT_ROOT 管。
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path


APP_NAME = "MedicalStoryboard"


def user_config_dir() -> Path:
    """返回当前用户的应用级配置目录（跨平台）"""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
        return Path.home() / "AppData" / "Roaming" / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / APP_NAME
    return Path.home() / ".config" / APP_NAME


def settings_path() -> Path:
    return user_config_dir() / "settings.json"


def load_settings() -> dict:
    p = settings_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(data: dict) -> Path:
    p = settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return p


def update_setting(key: str, value) -> Path:
    s = load_settings()
    s[key] = value
    return save_settings(s)


def default_data_dir() -> Path:
    """打包模式下推荐的默认数据目录"""
    return user_config_dir() / "data"
