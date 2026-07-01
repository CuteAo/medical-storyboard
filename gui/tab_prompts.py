"""📝 Prompt tab - 编辑 5 个提示词模板，支持还原默认与历史备份"""
from __future__ import annotations
import difflib

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src import prompts_io
from .common import make_mono_font, show_error, show_info, confirm


class PromptsTab(QWidget):
    prompt_saved = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current: str | None = None
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)

        intro = QLabel(
            "在右侧编辑器修改后点「💾 保存」即生效（自动备份历史版本到 prompts/.history/）。"
            "改过的项会标 ✏️。点「🔄 还原默认」可恢复初始版本。"
        )
        intro.setStyleSheet("color: #555;")
        intro.setWordWrap(True)
        root.addWidget(intro)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：列表
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("Prompt 列表"))
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_item_changed)
        left_layout.addWidget(self.list_widget, 1)
        splitter.addWidget(left)

        # 右侧：编辑器
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.path_label = QLabel("（未选择）")
        self.path_label.setStyleSheet("color: #666; font-size: 12px;")
        right_layout.addWidget(self.path_label)

        self.editor = QPlainTextEdit()
        self.editor.setFont(make_mono_font(10))
        right_layout.addWidget(self.editor, 1)

        self.vars_label = QLabel("占位变量：")
        self.vars_label.setStyleSheet("color: #555; font-size: 12px;")
        self.vars_label.setWordWrap(True)
        right_layout.addWidget(self.vars_label)

        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("💾 保存")
        self.save_btn.setStyleSheet("font-weight: bold;")
        self.save_btn.clicked.connect(self._save)
        self.reset_btn = QPushButton("🔄 还原默认")
        self.reset_btn.clicked.connect(self._restore_default)
        self.diff_btn = QPushButton("📊 与默认对比")
        self.diff_btn.clicked.connect(self._show_diff)
        self.reload_btn = QPushButton("↩️ 重新载入")
        self.reload_btn.clicked.connect(self._reload_current)
        btn_row.addWidget(self.save_btn)
        btn_row.addWidget(self.reset_btn)
        btn_row.addWidget(self.diff_btn)
        btn_row.addWidget(self.reload_btn)
        btn_row.addStretch(1)
        right_layout.addLayout(btn_row)

        # diff 显示区
        self.diff_view = QTextEdit()
        self.diff_view.setFont(make_mono_font(9))
        self.diff_view.setReadOnly(True)
        self.diff_view.setMaximumHeight(180)
        self.diff_view.setVisible(False)
        right_layout.addWidget(self.diff_view)

        splitter.addWidget(right)
        splitter.setSizes([220, 760])
        root.addWidget(splitter, 1)

    def refresh(self):
        prompts_io.ensure_defaults()
        items = prompts_io.list_prompts()
        cur_stem = self._current
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        for p in items:
            label = p["label"]
            if p["modified_from_default"]:
                label = "✏️ " + label
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, p["stem"])
            it.setToolTip(f"{p['path']}\n大小 {p['size']} 字节")
            self.list_widget.addItem(it)
        self.list_widget.blockSignals(False)

        if cur_stem:
            for i in range(self.list_widget.count()):
                if self.list_widget.item(i).data(Qt.ItemDataRole.UserRole) == cur_stem:
                    self.list_widget.setCurrentRow(i)
                    return
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _on_item_changed(self, current: QListWidgetItem | None, _previous):
        if current is None:
            return
        stem = current.data(Qt.ItemDataRole.UserRole)
        self._current = stem
        self._reload_current()

    def _reload_current(self):
        if not self._current:
            return
        text = prompts_io.read_prompt(self._current)
        self.editor.setPlainText(text)
        self.path_label.setText(f"📁 prompts/{self._current}.md")
        vars_ = prompts_io.extract_variables(text)
        if vars_:
            self.vars_label.setText("占位变量（运行时由 pipeline 填入）：" + "  ".join(f"{{{v}}}" for v in vars_))
        else:
            self.vars_label.setText("占位变量：（无）")
        self.diff_view.setVisible(False)

    def _save(self):
        if not self._current:
            return
        try:
            prompts_io.save_prompt(self._current, self.editor.toPlainText(), backup=True)
            show_info(self, "已保存", f"{self._current}.md 已保存（历史已备份）")
            self.prompt_saved.emit(self._current)
            self.refresh()
        except Exception as e:
            show_error(self, "保存失败", str(e))

    def _restore_default(self):
        if not self._current:
            return
        if not confirm(self, "确认还原", f"将 {self._current}.md 还原为默认版本？\n（当前修改会先备份到 .history）"):
            return
        try:
            prompts_io.save_prompt(
                self._current, self.editor.toPlainText(), backup=True
            )
            prompts_io.restore_default(self._current)
            self._reload_current()
            self.refresh()
            show_info(self, "已还原", "已恢复默认版本")
        except Exception as e:
            show_error(self, "还原失败", str(e))

    def _show_diff(self):
        if not self._current:
            return
        default = prompts_io.read_default(self._current)
        cur = self.editor.toPlainText()
        diff_lines = list(difflib.unified_diff(
            default.splitlines(keepends=True),
            cur.splitlines(keepends=True),
            fromfile="default",
            tofile="current",
            n=2,
        ))
        if not diff_lines:
            self.diff_view.setPlainText("（与默认版本完全一致，无差异）")
        else:
            html_lines = []
            for line in diff_lines:
                escaped = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                if line.startswith("+") and not line.startswith("+++"):
                    html_lines.append(f'<span style="color: #2da44e;">{escaped}</span>')
                elif line.startswith("-") and not line.startswith("---"):
                    html_lines.append(f'<span style="color: #d1242f;">{escaped}</span>')
                elif line.startswith("@@"):
                    html_lines.append(f'<span style="color: #8250df;">{escaped}</span>')
                else:
                    html_lines.append(f'<span>{escaped}</span>')
            self.diff_view.setHtml(f'<pre style="margin:0;">{"".join(html_lines)}</pre>')
        self.diff_view.setVisible(True)
