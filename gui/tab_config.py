"""⚙️ 配置 tab - 表单方式编辑 config.yaml + 三个 API 连通性测试"""
from __future__ import annotations
import json
import yaml

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src import config_io
from .common import make_mono_font, show_error, show_info
from .workers import GenericWorker


LLM_PROVIDERS = ["openai", "deepseek", "zhipu", "kimi", "custom"]
IMAGE_PROVIDERS = ["openai_dalle", "tongyi", "kling", "jimeng", "custom_url"]
REVIEW_PROVIDERS = ["openai_vision", "claude_vision", "zhipu_glm4v"]


class ConfigTab(QWidget):
    config_saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cfg_dict: dict = {}
        self._build_ui()
        self.reload()

    # ---------- UI ----------
    def _build_ui(self):
        root = QVBoxLayout(self)

        intro = QLabel(
            "改完点「💾 保存」即生效。每次保存会自动备份原文件为 "
            "<code>config.YYYYMMDD_HHMMSS.bak.yaml</code>。"
        )
        intro.setTextFormat(Qt.TextFormat.RichText)
        intro.setStyleSheet("color: #555;")
        root.addWidget(intro)

        # ---------- LLM ----------
        llm_box = QGroupBox("🧠 LLM（文字生成）")
        llm_form = QFormLayout(llm_box)
        self.llm_provider = QComboBox()
        self.llm_provider.addItems(LLM_PROVIDERS)
        self.llm_provider.currentTextChanged.connect(self._on_llm_provider_changed)
        llm_form.addRow("Provider", self.llm_provider)

        self.llm_key = QLineEdit()
        self.llm_key.setEchoMode(QLineEdit.EchoMode.Password)
        llm_form.addRow("API Key", self.llm_key)

        self.llm_url = QLineEdit()
        llm_form.addRow("Base URL", self.llm_url)

        self.llm_model = QLineEdit()
        llm_form.addRow("Model", self.llm_model)

        self.llm_temp = QDoubleSpinBox()
        self.llm_temp.setRange(0.0, 1.5)
        self.llm_temp.setSingleStep(0.05)
        self.llm_temp.setValue(0.4)
        llm_form.addRow("Temperature", self.llm_temp)

        self.llm_max_tokens = QSpinBox()
        self.llm_max_tokens.setRange(256, 32768)
        self.llm_max_tokens.setSingleStep(256)
        self.llm_max_tokens.setValue(8192)
        llm_form.addRow("Max Tokens", self.llm_max_tokens)

        self.llm_test_btn = QPushButton("🔌 测试 LLM 连接")
        self.llm_test_btn.clicked.connect(self._test_llm)
        llm_form.addRow("", self.llm_test_btn)

        self.llm_test_result = QLabel("")
        self.llm_test_result.setWordWrap(True)
        llm_form.addRow("", self.llm_test_result)
        root.addWidget(llm_box)

        # ---------- 图片 ----------
        img_box = QGroupBox("🎨 图片生成")
        img_form = QFormLayout(img_box)
        self.img_provider = QComboBox()
        self.img_provider.addItems(IMAGE_PROVIDERS)
        self.img_provider.currentTextChanged.connect(self._on_img_provider_changed)
        img_form.addRow("Provider", self.img_provider)

        self.img_key = QLineEdit()
        self.img_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.img_key_label = QLabel("API Key")
        img_form.addRow(self.img_key_label, self.img_key)

        # Kling 专属：Secret Key
        self.img_secret = QLineEdit()
        self.img_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.img_secret_label = QLabel("Secret Key")
        img_form.addRow(self.img_secret_label, self.img_secret)
        self.img_secret.setVisible(False)
        self.img_secret_label.setVisible(False)

        self.img_url = QLineEdit()
        img_form.addRow("Base URL", self.img_url)

        self.img_model = QLineEdit()
        img_form.addRow("Model", self.img_model)

        self.img_size = QLineEdit()
        self.img_size_label = QLabel("Size")
        img_form.addRow(self.img_size_label, self.img_size)

        # Kling 专属：Aspect Ratio
        self.img_aspect = QComboBox()
        self.img_aspect.addItems(["16:9", "9:16", "1:1", "4:3", "3:4", "21:9", "3:2", "2:3"])
        self.img_aspect_label = QLabel("Aspect Ratio")
        img_form.addRow(self.img_aspect_label, self.img_aspect)
        self.img_aspect.setVisible(False)
        self.img_aspect_label.setVisible(False)

        # custom_url 专属
        self.img_endpoint = QLineEdit()
        self.img_endpoint.setVisible(False)
        self.img_endpoint_label = QLabel("Endpoint")
        img_form.addRow(self.img_endpoint_label, self.img_endpoint)
        self.img_endpoint_label.setVisible(False)

        self.img_template = QPlainTextEdit()
        self.img_template.setMaximumHeight(120)
        self.img_template.setFont(make_mono_font(9))
        self.img_template.setVisible(False)
        self.img_template_label = QLabel("Request Template (JSON)")
        img_form.addRow(self.img_template_label, self.img_template)
        self.img_template_label.setVisible(False)

        # DALL-E 专属
        self.img_quality = QComboBox()
        self.img_quality.addItems(["standard", "hd"])
        img_form.addRow("Quality (DALL-E)", self.img_quality)

        self.img_style = QComboBox()
        self.img_style.addItems(["natural", "vivid"])
        img_form.addRow("Style (DALL-E)", self.img_style)

        self.img_retries = QSpinBox()
        self.img_retries.setRange(1, 10)
        self.img_retries.setValue(3)
        img_form.addRow("重试次数", self.img_retries)

        self.img_parallel = QSpinBox()
        self.img_parallel.setRange(1, 16)
        self.img_parallel.setValue(4)
        img_form.addRow("并发数", self.img_parallel)

        self.img_test_btn = QPushButton("🔌 测试图片 API")
        self.img_test_btn.clicked.connect(self._test_image)
        img_form.addRow("", self.img_test_btn)
        self.img_test_result = QLabel("")
        self.img_test_result.setWordWrap(True)
        img_form.addRow("", self.img_test_result)

        root.addWidget(img_box)

        # ---------- 审查 ----------
        rev_box = QGroupBox("🔍 审查（vision）")
        rev_form = QFormLayout(rev_box)
        self.rev_provider = QComboBox()
        self.rev_provider.addItems(REVIEW_PROVIDERS)
        self.rev_provider.currentTextChanged.connect(self._on_rev_provider_changed)
        rev_form.addRow("Provider", self.rev_provider)

        self.rev_key = QLineEdit()
        self.rev_key.setEchoMode(QLineEdit.EchoMode.Password)
        rev_form.addRow("API Key", self.rev_key)

        self.rev_url = QLineEdit()
        rev_form.addRow("Base URL", self.rev_url)

        self.rev_model = QLineEdit()
        rev_form.addRow("Model", self.rev_model)

        self.rev_test_btn = QPushButton("🔌 测试审查 API")
        self.rev_test_btn.clicked.connect(self._test_review)
        rev_form.addRow("", self.rev_test_btn)
        self.rev_test_result = QLabel("")
        self.rev_test_result.setWordWrap(True)
        rev_form.addRow("", self.rev_test_result)

        root.addWidget(rev_box)

        # ---------- 流水线参数 ----------
        pl_box = QGroupBox("🔧 流水线参数")
        pl_form = QFormLayout(pl_box)

        # 输出目录（带浏览按钮）
        self.pl_output_dir = QLineEdit()
        self.pl_output_dir.setPlaceholderText("./output 或绝对路径，如 D:/medical_outputs")
        out_row = QHBoxLayout()
        out_row.setContentsMargins(0, 0, 0, 0)
        out_row.addWidget(self.pl_output_dir, 1)
        pick_out_btn = QPushButton("📂 浏览…")
        pick_out_btn.clicked.connect(self._pick_output_dir)
        out_row.addWidget(pick_out_btn)
        open_out_btn = QPushButton("🔍 打开")
        open_out_btn.setToolTip("在资源管理器中打开当前输出目录")
        open_out_btn.clicked.connect(self._open_output_dir)
        out_row.addWidget(open_out_btn)
        out_wrap = QWidget()
        out_wrap.setLayout(out_row)
        pl_form.addRow("输出目录", out_wrap)

        self.pl_min = QSpinBox()
        self.pl_min.setRange(1, 100)
        self.pl_min.setValue(8)
        pl_form.addRow("分镜下限", self.pl_min)
        self.pl_max = QSpinBox()
        self.pl_max.setRange(1, 200)
        self.pl_max.setValue(30)
        pl_form.addRow("分镜上限", self.pl_max)
        self.pl_dur = QSpinBox()
        self.pl_dur.setRange(1, 60)
        self.pl_dur.setValue(15)
        pl_form.addRow("默认时长（分）", self.pl_dur)
        self.pl_grid_cols = QSpinBox()
        self.pl_grid_cols.setRange(1, 10)
        self.pl_grid_cols.setValue(5)
        pl_form.addRow("网格图列数", self.pl_grid_cols)
        root.addWidget(pl_box)

        # ---------- 操作按钮 ----------
        btn_row = QHBoxLayout()
        save_btn = QPushButton("💾 保存配置")
        save_btn.setStyleSheet("font-weight: bold; padding: 6px 14px;")
        save_btn.clicked.connect(self._save)
        reload_btn = QPushButton("🔄 重载")
        reload_btn.clicked.connect(self.reload)
        view_btn = QPushButton("👀 查看完整 YAML")
        view_btn.clicked.connect(self._view_yaml)
        btn_row.addWidget(save_btn)
        btn_row.addWidget(reload_btn)
        btn_row.addWidget(view_btn)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

    # ---------- 数据载入 ----------
    def reload(self):
        try:
            self._cfg_dict = config_io.read_config_dict()
        except Exception as e:
            show_error(self, "读取配置失败", str(e))
            return
        self._populate()

    def _populate(self):
        c = self._cfg_dict

        llm = c.get("llm", {})
        provider = llm.get("provider", "deepseek")
        if provider not in LLM_PROVIDERS:
            provider = "deepseek"
        self.llm_provider.setCurrentText(provider)
        sub = llm.get(provider, {})
        self.llm_key.setText(sub.get("api_key", ""))
        self.llm_url.setText(sub.get("base_url", ""))
        self.llm_model.setText(sub.get("model", ""))
        self.llm_temp.setValue(float(llm.get("temperature", 0.4)))
        self.llm_max_tokens.setValue(int(llm.get("max_tokens", 8192)))

        img = c.get("image", {})
        provider = img.get("provider", "openai_dalle")
        if provider not in IMAGE_PROVIDERS:
            provider = "openai_dalle"
        self.img_provider.setCurrentText(provider)
        sub = img.get(provider, {})
        if provider == "kling":
            self.img_key.setText(sub.get("access_key", ""))
            self.img_secret.setText(sub.get("secret_key", ""))
        else:
            self.img_key.setText(sub.get("api_key", ""))
            self.img_secret.setText("")
        self.img_url.setText(sub.get("base_url", ""))
        self.img_model.setText(sub.get("model", ""))
        self.img_size.setText(sub.get("size", ""))
        self.img_aspect.setCurrentText(sub.get("aspect_ratio", "16:9"))
        self.img_quality.setCurrentText(sub.get("quality", "standard"))
        self.img_style.setCurrentText(sub.get("style", "natural"))
        self.img_endpoint.setText(sub.get("endpoint", ""))
        if "request_template" in sub:
            self.img_template.setPlainText(json.dumps(sub["request_template"], indent=2, ensure_ascii=False))
        self.img_retries.setValue(int(img.get("retries", 3)))
        self.img_parallel.setValue(int(img.get("parallel", 4)))
        self._on_img_provider_changed(provider)

        rev = c.get("review", {})
        provider = rev.get("provider", "openai_vision")
        if provider not in REVIEW_PROVIDERS:
            provider = "openai_vision"
        self.rev_provider.setCurrentText(provider)
        sub = rev.get(provider, {})
        self.rev_key.setText(sub.get("api_key", ""))
        self.rev_url.setText(sub.get("base_url", ""))
        self.rev_model.setText(sub.get("model", ""))
        self._on_rev_provider_changed(provider)

        pl = c.get("pipeline", {})
        self.pl_output_dir.setText(pl.get("output_dir", "./output"))
        self.pl_min.setValue(int(pl.get("shot_count_min", 8)))
        self.pl_max.setValue(int(pl.get("shot_count_max", 30)))
        self.pl_dur.setValue(int(pl.get("default_duration", 15)))
        self.pl_grid_cols.setValue(int(pl.get("grid_columns", 5)))

    def _on_llm_provider_changed(self, provider: str):
        sub = self._cfg_dict.get("llm", {}).get(provider, {})
        if sub:
            self.llm_key.setText(sub.get("api_key", ""))
            self.llm_url.setText(sub.get("base_url", ""))
            self.llm_model.setText(sub.get("model", ""))

    def _on_img_provider_changed(self, provider: str):
        is_custom = provider == "custom_url"
        self.img_endpoint.setVisible(is_custom)
        self.img_endpoint_label.setVisible(is_custom)
        self.img_template.setVisible(is_custom)
        self.img_template_label.setVisible(is_custom)

        is_dalle = provider == "openai_dalle"
        self.img_quality.setEnabled(is_dalle)
        self.img_style.setEnabled(is_dalle)

        is_kling = provider == "kling"
        self.img_key_label.setText("Access Key" if is_kling else "API Key")
        self.img_secret.setVisible(is_kling)
        self.img_secret_label.setVisible(is_kling)
        self.img_aspect.setVisible(is_kling)
        self.img_aspect_label.setVisible(is_kling)
        self.img_size.setVisible(not is_kling)
        self.img_size_label.setVisible(not is_kling)

        sub = self._cfg_dict.get("image", {}).get(provider, {})
        if sub:
            if is_kling:
                self.img_key.setText(sub.get("access_key", ""))
                self.img_secret.setText(sub.get("secret_key", ""))
                self.img_aspect.setCurrentText(sub.get("aspect_ratio", "16:9"))
            else:
                self.img_key.setText(sub.get("api_key", ""))
            self.img_url.setText(sub.get("base_url", ""))
            self.img_model.setText(sub.get("model", ""))
            self.img_size.setText(sub.get("size", ""))
            if is_custom:
                self.img_endpoint.setText(sub.get("endpoint", ""))
                if "request_template" in sub:
                    self.img_template.setPlainText(
                        json.dumps(sub["request_template"], indent=2, ensure_ascii=False)
                    )

    def _on_rev_provider_changed(self, provider: str):
        sub = self._cfg_dict.get("review", {}).get(provider, {})
        is_claude = provider == "claude_vision"
        self.rev_url.setEnabled(not is_claude)
        if sub:
            self.rev_key.setText(sub.get("api_key", ""))
            self.rev_url.setText(sub.get("base_url", ""))
            self.rev_model.setText(sub.get("model", ""))

    def _pick_output_dir(self):
        from pathlib import Path
        from src.config import PROJECT_ROOT
        cur = self.pl_output_dir.text().strip() or "./output"
        cur_path = Path(cur)
        if not cur_path.is_absolute():
            cur_path = PROJECT_ROOT / cur_path
        if not cur_path.exists():
            cur_path = PROJECT_ROOT
        d = QFileDialog.getExistingDirectory(
            self, "选择输出目录", str(cur_path)
        )
        if d:
            self.pl_output_dir.setText(d)

    def _open_output_dir(self):
        import os
        from pathlib import Path
        from src.config import PROJECT_ROOT
        cur = self.pl_output_dir.text().strip() or "./output"
        cur_path = Path(cur)
        if not cur_path.is_absolute():
            cur_path = PROJECT_ROOT / cur_path
        cur_path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(cur_path))

    # ---------- 收集 + 保存 ----------
    def _collect(self) -> dict:
        c = self._cfg_dict
        c.setdefault("llm", {})
        c.setdefault("image", {})
        c.setdefault("review", {})
        c.setdefault("pipeline", {})

        prov = self.llm_provider.currentText()
        c["llm"]["provider"] = prov
        c["llm"].setdefault(prov, {})
        c["llm"][prov]["api_key"] = self.llm_key.text()
        c["llm"][prov]["base_url"] = self.llm_url.text()
        c["llm"][prov]["model"] = self.llm_model.text()
        c["llm"]["temperature"] = self.llm_temp.value()
        c["llm"]["max_tokens"] = self.llm_max_tokens.value()

        prov = self.img_provider.currentText()
        c["image"]["provider"] = prov
        c["image"].setdefault(prov, {})
        if prov == "kling":
            c["image"][prov]["access_key"] = self.img_key.text()
            c["image"][prov]["secret_key"] = self.img_secret.text()
            c["image"][prov]["aspect_ratio"] = self.img_aspect.currentText()
        else:
            c["image"][prov]["api_key"] = self.img_key.text()
        c["image"][prov]["base_url"] = self.img_url.text()
        c["image"][prov]["model"] = self.img_model.text()
        if prov != "kling":
            c["image"][prov]["size"] = self.img_size.text()
        if prov == "openai_dalle":
            c["image"][prov]["quality"] = self.img_quality.currentText()
            c["image"][prov]["style"] = self.img_style.currentText()
        if prov == "custom_url":
            c["image"][prov]["endpoint"] = self.img_endpoint.text()
            tpl_text = self.img_template.toPlainText().strip()
            if tpl_text:
                try:
                    c["image"][prov]["request_template"] = json.loads(tpl_text)
                except json.JSONDecodeError as e:
                    raise ValueError(f"图片 Request Template JSON 格式错误: {e}")
        c["image"]["retries"] = self.img_retries.value()
        c["image"]["parallel"] = self.img_parallel.value()

        prov = self.rev_provider.currentText()
        c["review"]["provider"] = prov
        c["review"].setdefault(prov, {})
        c["review"][prov]["api_key"] = self.rev_key.text()
        if prov != "claude_vision":
            c["review"][prov]["base_url"] = self.rev_url.text()
        c["review"][prov]["model"] = self.rev_model.text()

        out_dir = self.pl_output_dir.text().strip() or "./output"
        c["pipeline"]["output_dir"] = out_dir
        c["pipeline"]["shot_count_min"] = self.pl_min.value()
        c["pipeline"]["shot_count_max"] = self.pl_max.value()
        c["pipeline"]["default_duration"] = self.pl_dur.value()
        c["pipeline"]["grid_columns"] = self.pl_grid_cols.value()
        c["pipeline"].setdefault("generate_grid", True)

        return c

    def _save(self):
        try:
            c = self._collect()
            saved = config_io.write_config_dict(c, backup=True)
            self._cfg_dict = c
            show_info(self, "已保存", f"配置已写入 {saved.name}（原文件已备份）")
            self.config_saved.emit()
        except Exception as e:
            show_error(self, "保存失败", str(e))

    def _view_yaml(self):
        try:
            c = self._collect()
        except Exception as e:
            show_error(self, "校验失败", str(e))
            return
        dlg = QMessageBox(self)
        dlg.setWindowTitle("当前配置（未保存）")
        dlg.setText("以下是即将保存的 YAML：")
        text_box = QPlainTextEdit()
        text_box.setReadOnly(True)
        text_box.setFont(make_mono_font(9))
        text_box.setPlainText(yaml.safe_dump(c, allow_unicode=True, sort_keys=False))
        dlg.layout().addWidget(text_box, 1, 0, 1, dlg.layout().columnCount())
        dlg.exec()

    # ---------- 测试连接 ----------
    def _test_llm(self):
        try:
            c = self._collect()
        except Exception as e:
            show_error(self, "校验失败", str(e))
            return
        self.llm_test_result.setText("⏳ 测试中…")
        self.llm_test_btn.setEnabled(False)

        worker = GenericWorker(config_io.test_llm, c)
        worker.succeeded.connect(self._on_llm_test_done)
        worker.failed.connect(lambda e: self._on_llm_test_done((False, e)))
        worker.finished.connect(lambda: self.llm_test_btn.setEnabled(True))
        self._llm_worker = worker
        worker.start()

    def _on_llm_test_done(self, result):
        ok, msg = result if isinstance(result, tuple) else (False, str(result))
        self.llm_test_result.setText(("✅ " if ok else "❌ ") + msg)
        self.llm_test_result.setStyleSheet(
            "color: #2da44e;" if ok else "color: #d1242f;"
        )

    def _test_image(self):
        try:
            c = self._collect()
        except Exception as e:
            show_error(self, "校验失败", str(e))
            return
        self.img_test_result.setText("⏳ 测试中…")
        self.img_test_btn.setEnabled(False)

        worker = GenericWorker(config_io.test_image, c)
        worker.succeeded.connect(self._on_img_test_done)
        worker.failed.connect(lambda e: self._on_img_test_done((False, e)))
        worker.finished.connect(lambda: self.img_test_btn.setEnabled(True))
        self._img_worker = worker
        worker.start()

    def _on_img_test_done(self, result):
        ok, msg = result if isinstance(result, tuple) else (False, str(result))
        self.img_test_result.setText(("✅ " if ok else "❌ ") + msg)
        self.img_test_result.setStyleSheet(
            "color: #2da44e;" if ok else "color: #d1242f;"
        )

    def _test_review(self):
        try:
            c = self._collect()
        except Exception as e:
            show_error(self, "校验失败", str(e))
            return
        self.rev_test_result.setText("⏳ 测试中…")
        self.rev_test_btn.setEnabled(False)

        worker = GenericWorker(config_io.test_review, c)
        worker.succeeded.connect(self._on_rev_test_done)
        worker.failed.connect(lambda e: self._on_rev_test_done((False, e)))
        worker.finished.connect(lambda: self.rev_test_btn.setEnabled(True))
        self._rev_worker = worker
        worker.start()

    def _on_rev_test_done(self, result):
        ok, msg = result if isinstance(result, tuple) else (False, str(result))
        self.rev_test_result.setText(("✅ " if ok else "❌ ") + msg)
        self.rev_test_result.setStyleSheet(
            "color: #2da44e;" if ok else "color: #d1242f;"
        )
