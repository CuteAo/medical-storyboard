"""📚 资料库 tab - 上传/编辑/删除背景资料"""
from __future__ import annotations
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src import library
from .common import make_mono_font, show_error, show_info, confirm


class LibraryTab(QWidget):
    library_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current: str | None = None
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)

        intro = QLabel(
            f"位置：<code>{library.LIBRARY_DIR}</code>。"
            "工作台「输入」区会列出这里所有文件，可勾选拼接作为背景资料。"
        )
        intro.setTextFormat(Qt.TextFormat.RichText)
        intro.setStyleSheet("color: #555;")
        root.addWidget(intro)

        # 顶部按钮栏
        btn_row = QHBoxLayout()
        upload_btn = QPushButton("📤 上传文件…")
        upload_btn.clicked.connect(self._upload_files)
        new_text_btn = QPushButton("✏️ 新建文本资料")
        new_text_btn.clicked.connect(self._new_text)
        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.clicked.connect(self.refresh)
        btn_row.addWidget(upload_btn)
        btn_row.addWidget(new_text_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：列表
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("资料文件"))
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_item_changed)
        ll.addWidget(self.list_widget, 1)

        op_row = QHBoxLayout()
        self.delete_btn = QPushButton("🗑 删除")
        self.delete_btn.clicked.connect(self._delete)
        op_row.addWidget(self.delete_btn)
        op_row.addStretch(1)
        ll.addLayout(op_row)
        splitter.addWidget(left)

        # 右侧：内容预览/编辑
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)

        self.title_label = QLabel("（未选择）")
        self.title_label.setStyleSheet("color: #555;")
        rl.addWidget(self.title_label)

        self.editor = QPlainTextEdit()
        self.editor.setFont(make_mono_font(10))
        rl.addWidget(self.editor, 1)

        save_row = QHBoxLayout()
        self.save_btn = QPushButton("💾 保存修改")
        self.save_btn.clicked.connect(self._save)
        self.save_btn.setEnabled(False)
        self.note_label = QLabel("docx 文件只读预览，要改请删除后重新上传 txt/md 版本")
        self.note_label.setStyleSheet("color: #888; font-size: 12px;")
        save_row.addWidget(self.save_btn)
        save_row.addWidget(self.note_label, 1)
        rl.addLayout(save_row)

        splitter.addWidget(right)
        splitter.setSizes([280, 720])
        root.addWidget(splitter, 1)

    def refresh(self):
        cur = self._current
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        for f in library.list_library():
            txt = f"{f['name']}    ({f['size']} 字节, {f['modified']})"
            it = QListWidgetItem(txt)
            it.setData(Qt.ItemDataRole.UserRole, f["name"])
            it.setToolTip(f"{library.LIBRARY_DIR / f['name']}")
            self.list_widget.addItem(it)
        self.list_widget.blockSignals(False)

        if cur:
            for i in range(self.list_widget.count()):
                if self.list_widget.item(i).data(Qt.ItemDataRole.UserRole) == cur:
                    self.list_widget.setCurrentRow(i)
                    return
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        else:
            self._current = None
            self.editor.clear()
            self.title_label.setText("（资料库为空，先上传或新建）")
            self.save_btn.setEnabled(False)

    def _on_item_changed(self, current: QListWidgetItem | None, _previous):
        if current is None:
            self._current = None
            self.editor.clear()
            self.save_btn.setEnabled(False)
            return
        name = current.data(Qt.ItemDataRole.UserRole)
        self._current = name
        try:
            text = library.read_one(name)
            self.editor.setPlainText(text)
            is_docx = name.lower().endswith(".docx")
            self.editor.setReadOnly(is_docx)
            self.save_btn.setEnabled(not is_docx)
            self.title_label.setText(f"📄 {name}" + ("（只读）" if is_docx else ""))
        except Exception as e:
            show_error(self, "读取失败", str(e))

    def _upload_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "上传到资料库",
            filter="支持的格式 (*.docx *.txt *.md);;所有文件 (*.*)",
        )
        if not files:
            return
        added = []
        for f in files:
            p = Path(f)
            try:
                library.add_file(p.name, p.read_bytes(), overwrite=True)
                added.append(p.name)
            except Exception as e:
                show_error(self, f"添加 {p.name} 失败", str(e))
        if added:
            show_info(self, "已添加", f"成功 {len(added)} 份：{', '.join(added)}")
            self.refresh()
            self.library_changed.emit()

    def _new_text(self):
        name, ok = QInputDialog.getText(
            self, "新建文本资料", "文件名（不含扩展名）：", text="新资料"
        )
        if not ok or not name.strip():
            return
        try:
            p = library.add_text(name, "")
            self._current = p.name
            self.refresh()
            self.library_changed.emit()
        except Exception as e:
            show_error(self, "创建失败", str(e))

    def _save(self):
        if not self._current:
            return
        try:
            library.update_text(self._current, self.editor.toPlainText())
            show_info(self, "已保存", f"{self._current} 已写入")
            self.refresh()
            self.library_changed.emit()
        except Exception as e:
            show_error(self, "保存失败", str(e))

    def _delete(self):
        if not self._current:
            return
        if not confirm(self, "确认删除", f"删除 {self._current}？此操作不可恢复"):
            return
        try:
            library.remove_file(self._current)
            self._current = None
            self.refresh()
            self.library_changed.emit()
        except Exception as e:
            show_error(self, "删除失败", str(e))
