"""📂 浏览 tab - 查看历史项目所有产物"""
from __future__ import annotations
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.config import PROJECT_ROOT
from src.pipeline import Pipeline
from .common import ImagePreviewDialog, make_mono_font, show_info


class BrowseTab(QWidget):
    def __init__(self, get_cfg, parent=None):
        super().__init__(parent)
        self._get_cfg = get_cfg
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("项目："))
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(280)
        self.project_combo.currentTextChanged.connect(self._on_project_changed)
        top.addWidget(self.project_combo, 1)

        self.refresh_btn = QPushButton("🔄 刷新")
        self.refresh_btn.clicked.connect(self.refresh)
        top.addWidget(self.refresh_btn)

        self.open_btn = QPushButton("📂 打开项目目录")
        self.open_btn.clicked.connect(self._open_dir)
        top.addWidget(self.open_btn)
        root.addLayout(top)

        # 状态格
        status_row = QHBoxLayout()
        self.status_labels: dict[str, QLabel] = {}
        for key, label in [
            ("step1", "01 精准需求"),
            ("step2", "02 策划方案"),
            ("step3", "03 分镜头"),
            ("step4", "04 网格图"),
            ("step5", "05 审查"),
        ]:
            box = QFrame()
            box.setFrameShape(QFrame.Shape.StyledPanel)
            v = QVBoxLayout(box)
            v.setContentsMargins(6, 4, 6, 4)
            tlbl = QLabel(label)
            tlbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            slbl = QLabel("⬜")
            slbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            slbl.setStyleSheet("font-size: 22px;")
            v.addWidget(tlbl)
            v.addWidget(slbl)
            status_row.addWidget(box)
            self.status_labels[key] = slbl
        root.addLayout(status_row)

        # 主内容（多 tab）
        self.content_tabs = QTabWidget()

        # --- 精准需求 ---
        self.refined_view = QPlainTextEdit()
        self.refined_view.setReadOnly(True)
        self.refined_view.setFont(make_mono_font(10))
        self.content_tabs.addTab(self._wrap_scroll(self.refined_view), "01 精准需求")

        # --- 策划方案 ---
        self.plan_view = QPlainTextEdit()
        self.plan_view.setReadOnly(True)
        self.content_tabs.addTab(self._wrap_scroll(self.plan_view), "02 策划方案")

        # --- 分镜头表 ---
        sb_wrap = QWidget()
        sb_layout = QVBoxLayout(sb_wrap)
        sb_layout.setContentsMargins(0, 0, 0, 0)
        self.sb_table = QTableWidget()
        self.sb_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.sb_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        sb_layout.addWidget(self.sb_table)
        self.content_tabs.addTab(sb_wrap, "03 分镜头")

        # --- 图片墙 ---
        img_wrap = QWidget()
        img_outer = QVBoxLayout(img_wrap)
        img_outer.setContentsMargins(0, 0, 0, 0)

        self.grid_label = QLabel("（暂无网格图）")
        self.grid_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grid_label.setStyleSheet("color: gray;")
        self.preview_grid_btn = QPushButton("🖼 查看网格大图")
        self.preview_grid_btn.clicked.connect(self._preview_grid)
        self.preview_grid_btn.setEnabled(False)
        img_outer.addWidget(self.grid_label)
        img_outer.addWidget(self.preview_grid_btn)

        # 单张缩略图墙
        thumb_scroll = QScrollArea()
        thumb_scroll.setWidgetResizable(True)
        self.thumb_inner = QWidget()
        self.thumb_layout = QGridLayout(self.thumb_inner)
        self.thumb_layout.setSpacing(8)
        thumb_scroll.setWidget(self.thumb_inner)
        img_outer.addWidget(thumb_scroll, 1)

        self.content_tabs.addTab(img_wrap, "04 图片")

        # --- 审查报告 ---
        rev_wrap = QWidget()
        rev_layout = QVBoxLayout(rev_wrap)
        rev_layout.setContentsMargins(0, 0, 0, 0)
        self.review_view = QPlainTextEdit()
        self.review_view.setReadOnly(True)
        rev_layout.addWidget(self.review_view)
        self.content_tabs.addTab(rev_wrap, "05 审查报告")

        root.addWidget(self.content_tabs, 1)

    def _wrap_scroll(self, widget: QWidget) -> QWidget:
        wrap = QWidget()
        layout = QVBoxLayout(wrap)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(widget)
        return wrap

    def refresh(self):
        cur = self.project_combo.currentText()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        cfg = self._get_cfg()
        out_dir = cfg.pipeline.output_dir if cfg else (PROJECT_ROOT / "output")
        if out_dir.exists():
            for p in sorted(out_dir.iterdir()):
                if p.is_dir() and not p.name.startswith("_"):
                    self.project_combo.addItem(p.name)
        if cur and self.project_combo.findText(cur) >= 0:
            self.project_combo.setCurrentText(cur)
        self.project_combo.blockSignals(False)
        self._on_project_changed(self.project_combo.currentText())

    def _on_project_changed(self, name: str):
        if not name:
            return
        cfg = self._get_cfg()
        if cfg is None:
            return
        pipe = Pipeline(cfg, name)

        mapping = {
            "step1": pipe.refined_path,
            "step2": pipe.plan_json_path,
            "step3": pipe.storyboard_json_path,
            "step4": pipe.grid_path,
            "step5": pipe.review_json_path,
        }
        for k, p in mapping.items():
            self.status_labels[k].setText("✅" if p.exists() else "⬜")
            self.status_labels[k].setStyleSheet(
                "font-size: 22px; color: #2da44e;" if p.exists() else "font-size: 22px; color: #999;"
            )

        if pipe.refined_path.exists():
            self.refined_view.setPlainText(
                pipe.refined_path.read_text(encoding="utf-8")
            )
        else:
            self.refined_view.setPlainText("（未生成）")

        if pipe.plan_json_path.exists():
            try:
                plan = json.loads(pipe.plan_json_path.read_text(encoding="utf-8"))
                lines = [f"# {plan.get('title', '')}",
                         f"总时长 {plan.get('total_duration_min', '?')} 分钟",
                         "",
                         f"受众：{plan.get('target_audience_recap', '')}",
                         "",
                         "## 章节列表"]
                for ch in plan.get("chapters", []):
                    lines.append("")
                    lines.append(f"### 第 {ch.get('id')} 章 · {ch.get('name')} ({ch.get('duration_min')} 分钟)")
                    lines.append(f"画面：{ch.get('scene_description', '')}")
                    lines.append(f"旁白：{ch.get('narration', '')}")
                self.plan_view.setPlainText("\n".join(lines))
            except Exception as e:
                self.plan_view.setPlainText(f"解析失败：{e}")
        else:
            self.plan_view.setPlainText("（未生成）")

        if pipe.storyboard_json_path.exists():
            try:
                sb = json.loads(pipe.storyboard_json_path.read_text(encoding="utf-8"))
                shots = sb.get("shots", [])
                cols = ["镜号", "场地", "时长", "景别", "运动", "画面", "旁白"]
                self.sb_table.setRowCount(len(shots))
                self.sb_table.setColumnCount(len(cols))
                self.sb_table.setHorizontalHeaderLabels(cols)
                for i, s in enumerate(shots):
                    self.sb_table.setItem(i, 0, QTableWidgetItem(str(s.get("shot_no", ""))))
                    self.sb_table.setItem(i, 1, QTableWidgetItem(s.get("location", "")))
                    self.sb_table.setItem(i, 2, QTableWidgetItem(f"{s.get('duration_sec', '')}秒"))
                    self.sb_table.setItem(i, 3, QTableWidgetItem(s.get("shot_type", "")))
                    self.sb_table.setItem(i, 4, QTableWidgetItem(s.get("camera_movement", "")))
                    self.sb_table.setItem(i, 5, QTableWidgetItem((s.get("scene") or "")[:80]))
                    self.sb_table.setItem(i, 6, QTableWidgetItem((s.get("narration") or "")[:80]))
                self.sb_table.resizeColumnsToContents()
            except Exception as e:
                self.sb_table.setRowCount(0)
        else:
            self.sb_table.setRowCount(0)

        # 网格图与图片墙
        if pipe.grid_path.exists():
            pix = QPixmap(str(pipe.grid_path)).scaledToWidth(
                900, Qt.TransformationMode.SmoothTransformation
            )
            self.grid_label.setPixmap(pix)
            self.grid_label.setStyleSheet("")
            self.preview_grid_btn.setEnabled(True)
            self._grid_path = pipe.grid_path
        else:
            self.grid_label.clear()
            self.grid_label.setText("（暂无网格图）")
            self.grid_label.setStyleSheet("color: gray;")
            self.preview_grid_btn.setEnabled(False)
            self._grid_path = None

        # 缩略图墙
        for i in reversed(range(self.thumb_layout.count())):
            w = self.thumb_layout.itemAt(i).widget()
            if w:
                w.setParent(None)

        images = pipe.list_existing_images()
        cols = 5
        for idx, (sn, p) in enumerate(sorted(images.items())):
            r, c = divmod(idx, cols)
            wrap = QFrame()
            wrap.setFrameShape(QFrame.Shape.StyledPanel)
            v = QVBoxLayout(wrap)
            v.setContentsMargins(4, 4, 4, 4)
            label = QLabel()
            pix = QPixmap(str(p)).scaledToWidth(200, Qt.TransformationMode.SmoothTransformation)
            label.setPixmap(pix)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap = QPushButton(f"镜头 {sn}")
            cap.clicked.connect(lambda _=False, path=p: ImagePreviewDialog(path, self).exec())
            v.addWidget(label)
            v.addWidget(cap)
            self.thumb_layout.addWidget(wrap, r, c)

        if pipe.review_md_path.exists():
            self.review_view.setPlainText(
                pipe.review_md_path.read_text(encoding="utf-8")
            )
        elif pipe.review_json_path.exists():
            self.review_view.setPlainText(
                pipe.review_json_path.read_text(encoding="utf-8")
            )
        else:
            self.review_view.setPlainText("（未生成）")

    def _open_dir(self):
        cfg = self._get_cfg()
        if cfg is None:
            return
        name = self.project_combo.currentText()
        if not name:
            return
        import os
        path = cfg.pipeline.output_dir / name
        if path.exists():
            os.startfile(str(path))
        else:
            show_info(self, "目录不存在", f"{path} 还没有产物")

    def _preview_grid(self):
        if hasattr(self, "_grid_path") and self._grid_path:
            ImagePreviewDialog(self._grid_path, self).exec()
