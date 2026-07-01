"""数据目录设置对话框（首次启动 + 用户主动切换）"""
from __future__ import annotations
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from src import user_settings


class DataDirDialog(QDialog):
    """切换/初次配置数据目录"""

    def __init__(
        self,
        current_dir: Path,
        parent=None,
        first_time: bool = False,
    ):
        super().__init__(parent)
        self.setWindowTitle(
            "首次启动：选择数据目录" if first_time else "切换数据目录"
        )
        self.resize(640, 460)
        self._first_time = first_time
        self._current_dir = current_dir
        self._chosen: Path | None = None
        self._migrate: bool = False
        self._build(current_dir)

    def _build(self, current_dir: Path):
        root = QVBoxLayout(self)

        intro = QLabel()
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.TextFormat.RichText)
        if self._first_time:
            intro.setText(
                "<b>欢迎使用医学教学片分镜头自动生成系统！</b><br><br>"
                "请选择一个目录用于存放：<br>"
                "&nbsp;&nbsp;• 配置文件（API key 等）<br>"
                "&nbsp;&nbsp;• 提示词模板（可在 UI 内编辑）<br>"
                "&nbsp;&nbsp;• 资料库文件<br>"
                "&nbsp;&nbsp;• 项目产物输出<br><br>"
                "<b>建议默认</b>（推荐普通用户）：放在 AppData，每个用户独立、不需要管理员权限。<br>"
                "<b>自定义路径</b>（推荐有大数据的用户）：放在大硬盘或方便备份的地方。"
            )
        else:
            intro.setText(
                f"<b>当前数据目录：</b>{current_dir}<br><br>"
                "切换后，下次启动会用新目录加载配置 / 提示词 / 项目。<br>"
                "可勾选「迁移现有数据」把当前数据搬到新目录。"
            )
        root.addWidget(intro)

        recommended = user_settings.default_data_dir()
        rec_row = QHBoxLayout()
        self.use_default_btn = QPushButton(f"📦 用默认（{recommended}）")
        self.use_default_btn.clicked.connect(lambda: self._set_path(str(recommended)))
        rec_row.addWidget(self.use_default_btn)
        root.addLayout(rec_row)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("数据目录："))
        self.path_edit = QLineEdit(str(current_dir))
        path_row.addWidget(self.path_edit, 1)
        browse_btn = QPushButton("📂 浏览…")
        browse_btn.clicked.connect(self._browse)
        path_row.addWidget(browse_btn)
        root.addLayout(path_row)

        if not self._first_time:
            self.migrate_check = QCheckBox(
                "把当前数据目录的内容（config / prompts / library / output）复制到新目录"
            )
            self.migrate_check.setChecked(False)
            root.addWidget(self.migrate_check)
        else:
            self.migrate_check = None

        warn = QLabel(
            "⚠️ 切换数据目录后需要重启软件才能生效。"
            if not self._first_time
            else "首次设置后会立刻初始化默认 prompt 和示例配置。"
        )
        warn.setStyleSheet("color: #888; font-size: 12px;")
        warn.setWordWrap(True)
        root.addWidget(warn)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)

    def _set_path(self, p: str):
        self.path_edit.setText(p)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择数据目录", self.path_edit.text() or str(Path.home())
        )
        if d:
            self.path_edit.setText(d)

    def _on_accept(self):
        new_path = self.path_edit.text().strip()
        if not new_path:
            QMessageBox.warning(self, "路径为空", "请选择或输入一个目录")
            return
        new_dir = Path(new_path).expanduser().resolve()
        try:
            new_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            QMessageBox.critical(
                self, "无法创建目录", f"创建 {new_dir} 失败：\n{e}"
            )
            return
        if not self._writable(new_dir):
            QMessageBox.critical(
                self, "目录不可写",
                f"{new_dir} 不可写。\n请选另一个目录（建议放在用户文档/AppData 等可写位置）。"
            )
            return

        self._chosen = new_dir
        self._migrate = bool(self.migrate_check and self.migrate_check.isChecked())
        self.accept()

    @staticmethod
    def _writable(p: Path) -> bool:
        try:
            test = p / ".__write_test"
            test.write_text("x", encoding="utf-8")
            test.unlink()
            return True
        except Exception:
            return False

    def chosen_dir(self) -> Path | None:
        return self._chosen

    def should_migrate(self) -> bool:
        return self._migrate


def migrate_data(src: Path, dst: Path) -> list[str]:
    """把当前数据目录内容复制到新目录。返回已迁移的项列表。"""
    items = ["config.yaml", "config.example.yaml", "prompts", "library", "output", "logs"]
    moved: list[str] = []
    dst.mkdir(parents=True, exist_ok=True)
    for name in items:
        s = src / name
        d = dst / name
        if not s.exists():
            continue
        if d.exists():
            continue
        if s.is_dir():
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
        moved.append(name)
    return moved
