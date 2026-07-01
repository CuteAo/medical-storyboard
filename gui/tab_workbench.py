"""🚀 工作台 tab - 项目管理 + 流水线执行 + 中间产物编辑"""
from __future__ import annotations
import json
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src import library
from src.docx_io import read_docx_text
from src.pipeline import Pipeline
from src.config import PROJECT_ROOT

from .common import (
    JsonEditor,
    ImagePreviewDialog,
    make_mono_font,
    show_error,
    show_info,
    slugify,
    confirm,
)
from .workers import FullPipelineWorker, GenericWorker, ImageStepWorker, ReviewStepWorker


class WorkbenchTab(QWidget):
    project_changed = Signal(str)

    def __init__(self, get_cfg, parent=None):
        super().__init__(parent)
        self._get_cfg = get_cfg
        self._pipe: Optional[Pipeline] = None
        self._worker: Optional[object] = None
        self._build_ui()
        self.refresh()

    # ---------------- UI ----------------
    def _build_ui(self):
        root = QVBoxLayout(self)

        # 顶部：项目选择
        proj_box = QGroupBox("项目")
        proj_layout = QHBoxLayout(proj_box)
        self.project_combo = QComboBox()
        self.project_combo.setEditable(True)
        self.project_combo.setMinimumWidth(280)
        self.project_combo.lineEdit().setPlaceholderText("项目名（可下拉选已有/输入新建）")
        self.project_combo.currentTextChanged.connect(self._on_project_changed)
        proj_layout.addWidget(QLabel("项目名："))
        proj_layout.addWidget(self.project_combo, 1)

        proj_layout.addWidget(QLabel("图片 prompt 语言："))
        self.lang_en = QRadioButton("EN")
        self.lang_zh = QRadioButton("ZH")
        self.lang_en.setChecked(True)
        proj_layout.addWidget(self.lang_en)
        proj_layout.addWidget(self.lang_zh)

        self.refresh_btn = QPushButton("🔄 刷新项目列表")
        self.refresh_btn.clicked.connect(self.refresh)
        proj_layout.addWidget(self.refresh_btn)

        root.addWidget(proj_box)

        # 中部：输入 + 执行（左右分栏）
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ---------- 输入区 ----------
        input_box = QGroupBox("📥 输入")
        input_layout = QVBoxLayout(input_box)

        input_layout.addWidget(QLabel("从资料库勾选（可多选拼接）："))
        self.lib_list = QListWidget()
        self.lib_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.lib_list.setMinimumHeight(120)
        input_layout.addWidget(self.lib_list)

        input_layout.addWidget(QLabel("或临时附加文件（不入库）："))
        upload_row = QHBoxLayout()
        self.temp_files_label = QLabel("（未选择）")
        self.temp_files_label.setStyleSheet("color: gray;")
        self._temp_files: list[Path] = []
        self.pick_temp_btn = QPushButton("📁 选择文件…")
        self.pick_temp_btn.clicked.connect(self._pick_temp_files)
        self.clear_temp_btn = QPushButton("✕")
        self.clear_temp_btn.setMaximumWidth(28)
        self.clear_temp_btn.clicked.connect(self._clear_temp_files)
        upload_row.addWidget(self.pick_temp_btn)
        upload_row.addWidget(self.clear_temp_btn)
        upload_row.addWidget(self.temp_files_label, 1)
        input_layout.addLayout(upload_row)

        input_layout.addWidget(QLabel("教学需求（自然语言）："))
        self.req_edit = QPlainTextEdit()
        self.req_edit.setPlaceholderText(
            "例如：面向基层部队军医，制作一部 15 分钟的过敏性鼻炎超声引导针刺治疗教学片，"
            "重点讲解蝶腭神经节定位与进针操作……"
        )
        self.req_edit.setMinimumHeight(120)
        input_layout.addWidget(self.req_edit, 1)

        req_file_row = QHBoxLayout()
        self.req_file_label = QLabel("（或不选，使用上方文本）")
        self.req_file_label.setStyleSheet("color: gray;")
        self._req_file: Path | None = None
        self.pick_req_btn = QPushButton("📄 改用需求文件…")
        self.pick_req_btn.clicked.connect(self._pick_req_file)
        self.clear_req_btn = QPushButton("✕")
        self.clear_req_btn.setMaximumWidth(28)
        self.clear_req_btn.clicked.connect(self._clear_req_file)
        req_file_row.addWidget(self.pick_req_btn)
        req_file_row.addWidget(self.clear_req_btn)
        req_file_row.addWidget(self.req_file_label, 1)
        input_layout.addLayout(req_file_row)

        splitter.addWidget(input_box)

        # ---------- 执行区 ----------
        exec_box = QGroupBox("▶️ 执行")
        exec_layout = QVBoxLayout(exec_box)

        # 全流程按钮
        self.run_all_btn = QPushButton("🚀 全流程生成")
        self.run_all_btn.setStyleSheet("font-weight: bold; padding: 10px;")
        self.run_all_btn.clicked.connect(self._run_all)
        exec_layout.addWidget(self.run_all_btn)

        # 单步执行
        step_frame = QFrame()
        step_layout = QGridLayout(step_frame)
        step_layout.addWidget(QLabel("单步重跑："), 0, 0)
        self.step_combo = QComboBox()
        self.step_combo.addItems([
            "1. refine 精炼需求",
            "2. plan 策划方案",
            "3. storyboard 分镜头",
            "4. image 图片",
            "5. review 审查",
        ])
        step_layout.addWidget(self.step_combo, 0, 1)

        step_layout.addWidget(QLabel("仅指定镜头："), 1, 0)
        self.shots_edit = QLineEdit()
        self.shots_edit.setPlaceholderText("逗号分隔，例如 5,7,12（仅 image/review 用）")
        step_layout.addWidget(self.shots_edit, 1, 1)

        self.run_step_btn = QPushButton("▶️ 执行此步")
        self.run_step_btn.clicked.connect(self._run_step)
        step_layout.addWidget(self.run_step_btn, 2, 0, 1, 2)

        self.sync_xlsx_btn = QPushButton("📊 从 03_storyboard.xlsx 反推 JSON")
        self.sync_xlsx_btn.setToolTip(
            "把你在 Excel 里改过的分镜头同步回 03_storyboard.json，\n"
            "之后再单步执行 step4 才会基于新内容生成图片 prompt。"
        )
        self.sync_xlsx_btn.clicked.connect(self._sync_storyboard_from_xlsx)
        step_layout.addWidget(self.sync_xlsx_btn, 3, 0, 1, 2)

        exec_layout.addWidget(step_frame)

        # 进度条
        self.progress_label = QLabel("(空闲)")
        self.progress_label.setStyleSheet("color: gray;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        exec_layout.addWidget(self.progress_label)
        exec_layout.addWidget(self.progress_bar)

        # 日志
        exec_layout.addWidget(QLabel("运行日志："))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(make_mono_font(9))
        self.log_view.setMaximumHeight(180)
        exec_layout.addWidget(self.log_view, 1)

        splitter.addWidget(exec_box)

        splitter.setSizes([500, 500])
        root.addWidget(splitter, 1)

        # 底部：当前项目产物
        self.products_box = QGroupBox("📦 当前项目产物")
        products_outer = QVBoxLayout(self.products_box)

        self.status_row = QHBoxLayout()
        self.status_labels: dict[str, QLabel] = {}
        for key, label in [
            ("step1", "01 精准需求"),
            ("step2", "02 策划方案"),
            ("step3", "03 分镜头"),
            ("step4", "04 图片"),
            ("step5", "05 审查"),
        ]:
            box = QFrame()
            box.setFrameShape(QFrame.Shape.StyledPanel)
            v = QVBoxLayout(box)
            v.setContentsMargins(6, 4, 6, 4)
            title = QLabel(label)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status = QLabel("⬜")
            status.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status.setStyleSheet("font-size: 22px;")
            v.addWidget(title)
            v.addWidget(status)
            self.status_row.addWidget(box)
            self.status_labels[key] = status

        products_outer.addLayout(self.status_row)

        # 中间产物在线编辑（QTabWidget）
        self.products_tabs = QTabWidget()
        self.editors: dict[str, JsonEditor] = {}
        for key, label in [
            ("refined", "01 精准需求"),
            ("plan", "02 策划方案"),
            ("storyboard", "03 分镜头"),
            ("image_prompts", "04 图片 prompt"),
            ("review", "05 审查报告"),
        ]:
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            ed = JsonEditor()
            self.editors[key] = ed
            btn_row = QHBoxLayout()
            save_btn = QPushButton("💾 保存修改")
            save_btn.clicked.connect(lambda _=False, k=key: self._save_product(k))
            reload_btn = QPushButton("🔄 重新载入")
            reload_btn.clicked.connect(lambda _=False, k=key: self._reload_product(k))
            open_btn = QPushButton("📂 打开所在目录")
            open_btn.clicked.connect(self._open_project_dir)
            btn_row.addWidget(save_btn)
            btn_row.addWidget(reload_btn)
            btn_row.addStretch(1)
            btn_row.addWidget(open_btn)
            wl.addLayout(btn_row)
            wl.addWidget(ed, 1)
            self.products_tabs.addTab(wrap, label)

        products_outer.addWidget(self.products_tabs, 1)

        # 网格图预览
        grid_row = QHBoxLayout()
        self.grid_label = QLabel("（暂无网格图）")
        self.grid_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grid_label.setStyleSheet("color: gray;")
        grid_row.addWidget(self.grid_label, 1)
        self.preview_grid_btn = QPushButton("🖼 查看大图")
        self.preview_grid_btn.clicked.connect(self._preview_grid)
        self.preview_grid_btn.setEnabled(False)
        grid_row.addWidget(self.preview_grid_btn)
        products_outer.addLayout(grid_row)

        root.addWidget(self.products_box, 2)

    # ---------------- 数据载入 ----------------
    def refresh(self):
        cur = self.project_combo.currentText().strip()
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        cfg = self._get_cfg()
        out_dir = cfg.pipeline.output_dir if cfg else (PROJECT_ROOT / "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(out_dir.iterdir()):
            if p.is_dir() and not p.name.startswith("_"):
                self.project_combo.addItem(p.name)
        if cur:
            idx = self.project_combo.findText(cur)
            if idx >= 0:
                self.project_combo.setCurrentIndex(idx)
            else:
                self.project_combo.setEditText(cur)
        elif self.project_combo.count() == 0:
            self.project_combo.setEditText("demo")
        self.project_combo.blockSignals(False)
        self._on_project_changed(self.project_combo.currentText())
        self.refresh_library()

    def refresh_library(self):
        self.lib_list.clear()
        for f in library.list_library():
            it = QListWidgetItem(f"{f['name']}  ({f['size']} 字节, {f['modified']})")
            it.setData(Qt.ItemDataRole.UserRole, f["name"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked)
            self.lib_list.addItem(it)

    def _on_project_changed(self, name: str):
        cfg = self._get_cfg()
        if cfg is None or not name.strip():
            self._pipe = None
            return
        self._pipe = Pipeline(cfg, slugify(name))
        self._refresh_status()
        self._refresh_editors()
        self.project_changed.emit(self._pipe.project_name)

    def _refresh_status(self):
        if self._pipe is None:
            return
        mapping = {
            "step1": self._pipe.refined_path,
            "step2": self._pipe.plan_json_path,
            "step3": self._pipe.storyboard_json_path,
            "step4": self._pipe.image_prompts_path,
            "step5": self._pipe.review_json_path,
        }
        for k, p in mapping.items():
            self.status_labels[k].setText("✅" if p.exists() else "⬜")
            self.status_labels[k].setStyleSheet(
                "font-size: 22px; color: #2da44e;" if p.exists() else "font-size: 22px; color: #999;"
            )

        if self._pipe.grid_path.exists():
            pix = QPixmap(str(self._pipe.grid_path)).scaledToWidth(
                760, Qt.TransformationMode.SmoothTransformation
            )
            self.grid_label.setPixmap(pix)
            self.grid_label.setStyleSheet("")
            self.preview_grid_btn.setEnabled(True)
        else:
            self.grid_label.clear()
            self.grid_label.setText("（暂无网格图）")
            self.grid_label.setStyleSheet("color: gray;")
            self.preview_grid_btn.setEnabled(False)

    def _refresh_editors(self):
        if self._pipe is None:
            return
        for key in self.editors:
            self._reload_product(key)

    # ---------------- 输入处理 ----------------
    def _pick_temp_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择背景资料文件",
            filter="支持的格式 (*.docx *.txt *.md);;所有文件 (*.*)",
        )
        if files:
            self._temp_files = [Path(f) for f in files]
            self.temp_files_label.setText(
                "、".join(p.name for p in self._temp_files)[:80]
            )
            self.temp_files_label.setStyleSheet("color: black;")

    def _clear_temp_files(self):
        self._temp_files = []
        self.temp_files_label.setText("（未选择）")
        self.temp_files_label.setStyleSheet("color: gray;")

    def _pick_req_file(self):
        f, _ = QFileDialog.getOpenFileName(
            self, "选择需求文件",
            filter="支持的格式 (*.docx *.txt *.md);;所有文件 (*.*)",
        )
        if f:
            self._req_file = Path(f)
            self.req_file_label.setText(self._req_file.name)
            self.req_file_label.setStyleSheet("color: black;")

    def _clear_req_file(self):
        self._req_file = None
        self.req_file_label.setText("（或不选，使用上方文本）")
        self.req_file_label.setStyleSheet("color: gray;")

    def _gather_inputs(self) -> tuple[str, str]:
        bg_pieces: list[str] = []
        selected = self._selected_lib_names()
        if selected:
            bg_pieces.append(library.read_combined(selected))
        for p in self._temp_files:
            if p.suffix.lower() == ".docx":
                bg_pieces.append(read_docx_text(p))
            else:
                bg_pieces.append(p.read_text(encoding="utf-8"))
        background = "\n\n".join(bg_pieces).strip()

        if self._req_file:
            if self._req_file.suffix.lower() == ".docx":
                requirement = read_docx_text(self._req_file)
            else:
                requirement = self._req_file.read_text(encoding="utf-8")
        else:
            requirement = self.req_edit.toPlainText()

        return background, requirement.strip()

    def _selected_lib_names(self) -> list[str]:
        out = []
        for i in range(self.lib_list.count()):
            it = self.lib_list.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                out.append(it.data(Qt.ItemDataRole.UserRole))
        return out

    # ---------------- 执行控制 ----------------
    def _run_all(self):
        cfg = self._get_cfg()
        if cfg is None:
            show_error(self, "缺少配置", "请先到「⚙️ 配置」标签填好 API key 并保存")
            return
        if self._pipe is None or not self.project_combo.currentText().strip():
            show_error(self, "项目名为空", "请输入或选择一个项目名")
            return
        background, requirement = self._gather_inputs()
        if not background:
            show_error(self, "缺少背景资料", "请勾选资料库或选临时文件")
            return
        if not requirement:
            show_error(self, "缺少需求", "请填写教学需求或选需求文件")
            return

        self._set_running(True)
        self._reset_progress()
        self._log("🚀 开始全流程…")

        prompt_lang = "en" if self.lang_en.isChecked() else "zh"
        self._worker = FullPipelineWorker(self._pipe, background, requirement, prompt_lang)
        self._worker.step_started.connect(self._on_step_started)
        self._worker.step_done.connect(self._on_step_done)
        self._worker.image_progress.connect(self._on_image_progress)
        self._worker.review_progress.connect(self._on_review_progress)
        self._worker.succeeded.connect(self._on_full_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(lambda: self._set_running(False))
        self._worker.start()

    def _run_step(self):
        cfg = self._get_cfg()
        if cfg is None:
            show_error(self, "缺少配置", "请先到「⚙️ 配置」标签填好 API key 并保存")
            return
        if self._pipe is None:
            show_error(self, "项目未选择", "请先选择项目")
            return

        code = self.step_combo.currentText().split(".")[1].split()[0]
        only_shots = None
        if self.shots_edit.text().strip():
            try:
                only_shots = [int(x) for x in self.shots_edit.text().split(",") if x.strip()]
            except ValueError:
                show_error(self, "镜头号格式错", "请用逗号分隔的数字")
                return

        prompt_lang = "en" if self.lang_en.isChecked() else "zh"

        self._set_running(True)
        self._reset_progress()
        self._log(f"▶️ 单步执行 {code}…")

        try:
            if code == "refine":
                bg, req = self._gather_inputs()
                if not bg or not req:
                    show_error(self, "输入不全", "需要背景资料 + 需求")
                    self._set_running(False)
                    return
                self._pipe.inputs_dir.mkdir(parents=True, exist_ok=True)
                (self._pipe.inputs_dir / "background.txt").write_text(bg, encoding="utf-8")
                (self._pipe.inputs_dir / "requirement.txt").write_text(req, encoding="utf-8")
                self._worker = GenericWorker(self._pipe.run_step1, req, bg)

            elif code == "refine":  # unreachable, kept above
                pass
            elif code == "plan":
                refined = self._pipe.load_existing("refined")
                if refined is None:
                    show_error(self, "缺前置", "请先跑 step1 (refine)")
                    self._set_running(False)
                    return
                bg = (self._pipe.inputs_dir / "background.txt").read_text(encoding="utf-8")
                self._worker = GenericWorker(self._pipe.run_step2, refined, bg)
            elif code == "storyboard":
                plan = self._pipe.load_existing("plan")
                if plan is None:
                    show_error(self, "缺前置", "请先跑 step2 (plan)")
                    self._set_running(False)
                    return
                bg = (self._pipe.inputs_dir / "background.txt").read_text(encoding="utf-8")
                self._worker = GenericWorker(self._pipe.run_step3, plan, bg)
            elif code == "image":
                sb = self._pipe.load_existing("storyboard")
                refined = self._pipe.load_existing("refined") or {}
                if sb is None:
                    show_error(self, "缺前置", "请先跑 step3 (storyboard)")
                    self._set_running(False)
                    return
                self._worker = ImageStepWorker(
                    self._pipe, sb, refined.get("visual_style", {}),
                    only_shots=only_shots, prompt_lang=prompt_lang,
                )
                self._worker.progress.connect(self._on_image_progress)
            elif code == "review":
                sb = self._pipe.load_existing("storyboard")
                ip = self._pipe.load_existing("image_prompts")
                imgs = self._pipe.list_existing_images()
                if not (sb and ip and imgs):
                    show_error(self, "缺前置", "需要 storyboard + image_prompts + 图片")
                    self._set_running(False)
                    return
                self._worker = ReviewStepWorker(
                    self._pipe, sb, ip, imgs, only_shots=only_shots,
                )
                self._worker.progress.connect(self._on_review_progress)

            self._worker.succeeded.connect(self._on_step_succeeded)
            self._worker.failed.connect(self._on_failed)
            self._worker.finished.connect(lambda: self._set_running(False))
            self._worker.start()

        except Exception as e:
            self._set_running(False)
            show_error(self, "启动失败", str(e))

    def _set_running(self, running: bool):
        self.run_all_btn.setEnabled(not running)
        self.run_step_btn.setEnabled(not running)
        if not running:
            self._refresh_status()
            self._refresh_editors()

    def _reset_progress(self):
        self.progress_bar.setValue(0)
        self.progress_label.setText("准备…")

    def _log(self, msg: str):
        self.log_view.appendPlainText(msg)
        self.log_view.verticalScrollBar().setValue(
            self.log_view.verticalScrollBar().maximum()
        )

    def _sync_storyboard_from_xlsx(self):
        from pathlib import Path
        import json as _json
        from src.docx_io import read_storyboard_xlsx

        proj = self.project_combo.currentText().strip()
        if not proj:
            show_error(self, "未选择项目", "请先在左侧选择或创建一个项目")
            return
        cfg = self._get_cfg()
        if cfg is None:
            show_error(self, "配置未加载", "请先在「⚙️ 配置」tab 设置")
            return
        proj_dir = Path(cfg.pipeline.output_dir) / proj
        xlsx_path = proj_dir / "03_storyboard.xlsx"
        json_path = proj_dir / "03_storyboard.json"
        if not xlsx_path.exists():
            show_error(self, "Excel 不存在", f"找不到 {xlsx_path}\n请先跑过 step3")
            return
        if not confirm(
            self,
            "确认反推？",
            f"将用 {xlsx_path.name} 的内容覆盖 {json_path.name}。\n"
            "原 JSON 会备份为 03_storyboard.bak.json。继续？",
        ):
            return
        try:
            base: dict = {}
            if json_path.exists():
                try:
                    base = _json.loads(json_path.read_text(encoding="utf-8"))
                    bak = proj_dir / "03_storyboard.bak.json"
                    bak.write_text(_json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception:
                    base = {}
            top_level = {k: v for k, v in base.items() if k not in ("shots", "total_shots")}
            data = read_storyboard_xlsx(xlsx_path, base=top_level)
            json_path.write_text(
                _json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            n = len(data.get("shots", []))
            self._log(f"✅ 已反推 {n} 个镜头 xlsx → json")
            show_info(
                self,
                "同步完成",
                f"已从 Excel 反推 {n} 个镜头到 JSON。\n\n"
                "提示：如需让改动影响图片，请删除 04_image_prompts.json 中\n"
                "对应 shot_no 的条目和 04_images/ 下对应的 png，\n"
                "然后重跑「单步执行 → 4. image」。",
            )
        except Exception as e:
            show_error(self, "反推失败", str(e))

    def _on_step_started(self, name: str):
        self.progress_label.setText(name)
        self._log(f"⏳ {name}")

    def _on_step_done(self, key: str, _data):
        self._log(f"✅ {key} 完成")
        self._refresh_status()

    def _on_image_progress(self, done: int, total: int, msg: str):
        pct = int(done * 100 / max(total, 1))
        self.progress_bar.setValue(pct)
        self.progress_label.setText(f"图片 {msg}")

    def _on_review_progress(self, done: int, total: int):
        pct = int(done * 100 / max(total, 1))
        self.progress_bar.setValue(pct)
        self.progress_label.setText(f"审查 {done}/{total}")

    def _on_full_succeeded(self, _result):
        self.progress_bar.setValue(100)
        self.progress_label.setText("✅ 全流程完成")
        self._log("🎉 全部产物已生成")
        self._refresh_status()
        self._refresh_editors()

    def _on_step_succeeded(self, _result):
        self.progress_bar.setValue(100)
        self.progress_label.setText("✅ 完成")
        self._log("✅ 单步完成")
        self._refresh_status()
        self._refresh_editors()

    def _on_failed(self, msg: str):
        self.progress_label.setText("❌ 失败")
        self._log(f"❌ {msg}")
        show_error(self, "执行失败", "详情见日志或弹窗", detail=msg)

    # ---------------- 中间产物编辑 ----------------
    def _path_for_key(self, key: str) -> Path | None:
        if self._pipe is None:
            return None
        m = {
            "refined": self._pipe.refined_path,
            "plan": self._pipe.plan_json_path,
            "storyboard": self._pipe.storyboard_json_path,
            "image_prompts": self._pipe.image_prompts_path,
            "review": self._pipe.review_json_path,
        }
        return m.get(key)

    def _reload_product(self, key: str):
        path = self._path_for_key(key)
        ed = self.editors[key]
        if path and path.exists():
            ed.setPlainText(path.read_text(encoding="utf-8"))
        else:
            ed.setPlainText("（暂无产物）")

    def _save_product(self, key: str):
        path = self._path_for_key(key)
        ed = self.editors[key]
        if not path:
            return
        try:
            data = ed.parse()
        except Exception as e:
            show_error(self, "JSON 格式错误", str(e))
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        show_info(self, "已保存", f"{path.name} 已写入")
        self._refresh_status()

    def _open_project_dir(self):
        if self._pipe is None:
            return
        import os
        if self._pipe.project_dir.exists():
            os.startfile(str(self._pipe.project_dir))
        else:
            show_info(self, "目录不存在", "项目还没有产物")

    def _preview_grid(self):
        if self._pipe and self._pipe.grid_path.exists():
            ImagePreviewDialog(self._pipe.grid_path, self).exec()
