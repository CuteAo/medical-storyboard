"""PyInstaller 打包入口

打包后双击 .exe：
1. 解析 PROJECT_ROOT（环境变量 / 用户 settings / AppData 默认）
2. 首次启动把内置 prompts/、config.example.yaml 复制到 PROJECT_ROOT
3. 启动 PySide6 主窗口
"""
from __future__ import annotations
import os
import sys
import shutil
from pathlib import Path


def _frozen() -> bool:
    return getattr(sys, "frozen", False)


def _resource_path(rel: str) -> Path:
    if _frozen():
        return Path(getattr(sys, "_MEIPASS")) / rel
    return Path(__file__).resolve().parent / rel


def _bootstrap_runtime(runtime: Path) -> None:
    """把内置只读资源复制到运行时数据目录（首次或缺失时）"""
    runtime.mkdir(parents=True, exist_ok=True)

    items = [
        ("prompts", True),
        ("config.example.yaml", False),
        ("使用指南.md", False),
        ("README.md", False),
    ]
    for name, is_dir in items:
        src = _resource_path(name)
        dst = runtime / name
        if not src.exists() or dst.exists():
            continue
        if is_dir:
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)

    cfg = runtime / "config.yaml"
    cfg_ex = runtime / "config.example.yaml"
    if not cfg.exists() and cfg_ex.exists():
        shutil.copy2(cfg_ex, cfg)

    for d in ("output", "library", "logs"):
        (runtime / d).mkdir(parents=True, exist_ok=True)


def main() -> int:
    code_root = _resource_path(".")
    if str(code_root) not in sys.path:
        sys.path.insert(0, str(code_root))

    from src.config import PROJECT_ROOT

    _bootstrap_runtime(PROJECT_ROOT)

    os.chdir(PROJECT_ROOT)

    from gui.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
