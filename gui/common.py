"""GUI 公共工具与控件"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


MONO_FONT_FAMILIES = ["Cascadia Code", "JetBrains Mono", "Consolas", "Courier New", "monospace"]


def make_mono_font(size: int = 10) -> QFont:
    f = QFont()
    for name in MONO_FONT_FAMILIES:
        f.setFamily(name)
        if QFont(name).exactMatch():
            break
    f.setPointSize(size)
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def slugify(name: str) -> str:
    s = re.sub(r"[^\w一-鿿\-]+", "_", name.strip())
    return s or "project"


def show_error(parent: QWidget | None, title: str, message: str, detail: str | None = None) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle(title)
    box.setText(message)
    if detail:
        box.setDetailedText(detail)
    box.exec()


def show_info(parent: QWidget | None, title: str, message: str) -> None:
    QMessageBox.information(parent, title, message)


def confirm(parent: QWidget | None, title: str, message: str) -> bool:
    return (
        QMessageBox.question(
            parent,
            title,
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        == QMessageBox.StandardButton.Yes
    )


class JsonEditor(QPlainTextEdit):
    saved = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(make_mono_font(10))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

    def set_data(self, data: dict | list) -> None:
        self.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))

    def parse(self) -> dict | list:
        text = self.toPlainText().strip()
        return json.loads(text)


class ScrollArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

    def setContentLayout(self, layout) -> None:
        wrap = QWidget()
        wrap.setLayout(layout)
        self.setWidget(wrap)


class ImagePreviewDialog(QDialog):
    def __init__(self, image_path: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"图片预览：{image_path.name}")
        self.resize(900, 700)

        layout = QVBoxLayout(self)
        label = QLabel()
        pix = QPixmap(str(image_path))
        if pix.isNull():
            label.setText("无法加载图片")
        else:
            scaled = pix.scaled(880, 660, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            label.setPixmap(scaled)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        scroll = QScrollArea()
        scroll.setWidget(label)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.reject)
        btns.accepted.connect(self.accept)
        layout.addWidget(btns)
