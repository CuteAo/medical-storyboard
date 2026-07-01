"""GUI 主入口（开发时用 python gui_main.py 启动）

打包后由 launcher.py 调用。
"""
from __future__ import annotations
import sys
from pathlib import Path


def main() -> int:
    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    from gui.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
