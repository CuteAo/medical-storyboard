"""主窗口 - 装载 5 tab + 状态栏"""
from __future__ import annotations
import shutil
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QIcon
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QTabWidget,
    QWidget,
)

from src.config import (
    AppConfig,
    DEFAULT_CONFIG_PATH,
    EXAMPLE_CONFIG_PATH,
    PROJECT_ROOT,
    SOURCE_DIR,
    SOURCE_EXAMPLE_CONFIG_PATH,
    SOURCE_PROMPTS_DIR,
    load_config,
)
from src import user_settings

from .tab_workbench import WorkbenchTab
from .tab_config import ConfigTab
from .tab_prompts import PromptsTab
from .tab_library import LibraryTab
from .tab_browse import BrowseTab
from .common import show_error, show_info, confirm
from .data_dir_dialog import DataDirDialog, migrate_data


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self._cfg: Optional[AppConfig] = None
        self.setWindowTitle("🩺 医学教学片分镜头自动生成系统")
        self.resize(1400, 900)
        self._ensure_config_file()
        self._reload_config()
        self._build_ui()
        self._build_menu()
        self._update_status()

        # 首次启动且打包模式：弹数据目录设置向导
        from PySide6.QtCore import QTimer
        import sys as _sys
        is_frozen = getattr(_sys, "frozen", False)
        no_settings = not user_settings.load_settings().get("data_dir")
        if is_frozen and no_settings:
            QTimer.singleShot(300, self._first_run_wizard)

    def _first_run_wizard(self):
        dlg = DataDirDialog(PROJECT_ROOT, parent=self, first_time=True)
        if dlg.exec() != DataDirDialog.DialogCode.Accepted:
            return
        chosen = dlg.chosen_dir()
        if chosen is None:
            return
        try:
            user_settings.update_setting("data_dir", str(chosen))
        except Exception as e:
            show_error(self, "保存设置失败", str(e))
            return
        if chosen != PROJECT_ROOT:
            show_info(
                self,
                "请重启",
                f"已选择数据目录：\n{chosen}\n\n请关闭此窗口并重新打开软件以应用。",
            )

    def _ensure_config_file(self):
        # 确保 PROJECT_ROOT 里有 config.example.yaml 和 prompts/（首次切到新目录会缺）
        if not EXAMPLE_CONFIG_PATH.exists() and SOURCE_EXAMPLE_CONFIG_PATH.exists():
            try:
                shutil.copy2(SOURCE_EXAMPLE_CONFIG_PATH, EXAMPLE_CONFIG_PATH)
            except Exception:
                pass
        prompts_dir = PROJECT_ROOT / "prompts"
        if not prompts_dir.exists() and SOURCE_PROMPTS_DIR.exists():
            try:
                shutil.copytree(SOURCE_PROMPTS_DIR, prompts_dir)
            except Exception:
                pass
        for d in ("output", "library", "logs"):
            (PROJECT_ROOT / d).mkdir(parents=True, exist_ok=True)
        if not DEFAULT_CONFIG_PATH.exists() and EXAMPLE_CONFIG_PATH.exists():
            shutil.copy2(EXAMPLE_CONFIG_PATH, DEFAULT_CONFIG_PATH)

    def _reload_config(self):
        try:
            self._cfg = load_config()
        except Exception as e:
            show_error(self, "配置加载失败", str(e))
            self._cfg = None

    def _get_cfg(self) -> AppConfig | None:
        return self._cfg

    def _build_ui(self):
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        self.tab_workbench = WorkbenchTab(self._get_cfg)
        self.tab_config = ConfigTab()
        self.tab_prompts = PromptsTab()
        self.tab_library = LibraryTab()
        self.tab_browse = BrowseTab(self._get_cfg)

        self.tabs.addTab(self.tab_workbench, "🚀 工作台")
        self.tabs.addTab(self.tab_config, "⚙️ 配置")
        self.tabs.addTab(self.tab_prompts, "📝 Prompt")
        self.tabs.addTab(self.tab_library, "📚 资料库")
        self.tabs.addTab(self.tab_browse, "📂 浏览")

        self.setCentralWidget(self.tabs)

        self.tab_config.config_saved.connect(self._on_config_saved)
        self.tab_library.library_changed.connect(self.tab_workbench.refresh_library)
        self.tab_workbench.project_changed.connect(lambda _: self.tab_browse.refresh())

        self.tabs.currentChanged.connect(self._on_tab_changed)

        # 状态栏
        self.status = QStatusBar()
        self.setStatusBar(self.status)

        self.status_llm = QLabel()
        self.status_image = QLabel()
        self.status_review = QLabel()
        self.status_data = QLabel()
        for w in (self.status_llm, self.status_image, self.status_review, self.status_data):
            w.setStyleSheet("padding: 0 8px;")
            self.status.addPermanentWidget(w)

        self.status_data.setStyleSheet("padding: 0 8px; color: #2563eb; text-decoration: underline;")
        self.status_data.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_data.setToolTip("点击切换数据目录")
        self.status_data.mousePressEvent = lambda e: self._switch_data_dir()

    def _build_menu(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("文件(&F)")

        action_open_data = QAction("📂 打开数据目录", self)
        action_open_data.triggered.connect(self._open_data_dir)
        file_menu.addAction(action_open_data)

        action_switch_data = QAction("🔄 切换数据目录…", self)
        action_switch_data.triggered.connect(self._switch_data_dir)
        file_menu.addAction(action_switch_data)

        file_menu.addSeparator()

        action_export_cfg = QAction("📤 导出配置…", self)
        action_export_cfg.triggered.connect(self._export_config)
        file_menu.addAction(action_export_cfg)

        action_import_cfg = QAction("📥 导入配置…", self)
        action_import_cfg.triggered.connect(self._import_config)
        file_menu.addAction(action_import_cfg)

        file_menu.addSeparator()
        action_quit = QAction("退出(&Q)", self)
        action_quit.setShortcut("Ctrl+Q")
        action_quit.triggered.connect(self.close)
        file_menu.addAction(action_quit)

        tools_menu = menubar.addMenu("工具(&T)")
        action_reload = QAction("🔄 重载配置", self)
        action_reload.triggered.connect(self._on_config_saved)
        tools_menu.addAction(action_reload)

        help_menu = menubar.addMenu("帮助(&H)")
        action_about = QAction("关于…", self)
        action_about.triggered.connect(self._show_about)
        help_menu.addAction(action_about)

    def _on_tab_changed(self, idx: int):
        widget = self.tabs.widget(idx)
        if hasattr(widget, "refresh"):
            widget.refresh()

    def _on_config_saved(self):
        self._reload_config()
        self.tab_workbench.refresh()
        self.tab_browse.refresh()
        self._update_status()

    def _update_status(self):
        if self._cfg:
            self.status_llm.setText(f"🧠 {self._cfg.llm.model}")
            self.status_image.setText(f"🎨 {self._cfg.image.provider} / {self._cfg.image.model}")
            self.status_review.setText(f"🔍 {self._cfg.review.provider} / {self._cfg.review.model}")
        else:
            self.status_llm.setText("⚠️ 配置未加载")
            self.status_image.setText("")
            self.status_review.setText("")
        self.status_data.setText(f"📁 {PROJECT_ROOT}")

    def _open_data_dir(self):
        import os
        os.startfile(str(PROJECT_ROOT))

    def _switch_data_dir(self):
        dlg = DataDirDialog(PROJECT_ROOT, parent=self, first_time=False)
        if dlg.exec() != DataDirDialog.DialogCode.Accepted:
            return
        new_dir = dlg.chosen_dir()
        if new_dir is None or new_dir == PROJECT_ROOT:
            return

        if dlg.should_migrate():
            try:
                moved = migrate_data(PROJECT_ROOT, new_dir)
                show_info(self, "迁移完成", f"已复制 {len(moved)} 项：\n" + "\n".join(moved))
            except Exception as e:
                show_error(self, "迁移失败", str(e))
                return

        try:
            user_settings.update_setting("data_dir", str(new_dir))
        except Exception as e:
            show_error(self, "保存设置失败", str(e))
            return

        if confirm(
            self,
            "立刻重启？",
            f"新数据目录已保存：\n{new_dir}\n\n点「是」立刻退出软件（请手动重新打开以应用新目录）。",
        ):
            self.close()

    def _export_config(self):
        if not DEFAULT_CONFIG_PATH.exists():
            show_error(self, "无配置可导出", "config.yaml 不存在")
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "导出配置到…", "config.yaml",
            filter="YAML (*.yaml *.yml);;所有文件 (*.*)",
        )
        if target:
            shutil.copy2(DEFAULT_CONFIG_PATH, target)
            show_info(self, "已导出", f"配置已保存到 {target}")

    def _import_config(self):
        source, _ = QFileDialog.getOpenFileName(
            self, "选择要导入的配置文件…",
            filter="YAML (*.yaml *.yml);;所有文件 (*.*)",
        )
        if not source:
            return
        try:
            shutil.copy2(source, DEFAULT_CONFIG_PATH)
            self._on_config_saved()
            self.tab_config.reload()
            show_info(self, "已导入", "配置已加载")
        except Exception as e:
            show_error(self, "导入失败", str(e))

    def _show_about(self):
        QMessageBox.about(
            self,
            "关于 医学教学片分镜头自动生成系统",
            "<h3>🩺 医学教学片分镜头自动生成系统</h3>"
            "<p>版本 0.1.0 · 原生 GUI 版本</p>"
            "<p>把医学背景资料 + 教学需求，<br>"
            "自动变成<b>策划方案 + 分镜头脚本 + 每镜一张图 + 专业审查</b>。</p>"
            f"<p>数据目录：<code>{PROJECT_ROOT}</code></p>",
        )
