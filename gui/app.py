"""GUI 入口（QApplication）"""
from __future__ import annotations
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QPalette, QColor
from PySide6.QtWidgets import QApplication


def _setup_logging():
    from datetime import datetime
    from src.config import PROJECT_ROOT

    logs_dir = PROJECT_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / f"app_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    datefmt = "%H:%M:%S"

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(fmt, datefmt))
    root.addHandler(console)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(fmt, datefmt))
    root.addHandler(file_handler)


def _apply_modern_style(app: QApplication):
    app.setStyle("Fusion")
    base_font = QFont()
    for name in ("Microsoft YaHei UI", "PingFang SC", "Segoe UI", "Arial"):
        f = QFont(name)
        if f.exactMatch():
            base_font = f
            break
    base_font.setPointSize(10)
    app.setFont(base_font)


def main() -> int:
    _setup_logging()

    app = QApplication(sys.argv)
    app.setApplicationName("医学教学片分镜头自动生成")
    app.setOrganizationName("MedStoryboard")
    _apply_modern_style(app)

    # 防止 Python 顶层 import 路径问题
    here = Path(__file__).resolve().parent.parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))

    from .main_window import MainWindow

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
