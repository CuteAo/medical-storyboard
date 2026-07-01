"""Streamlit Web UI

启动：streamlit run app.py

功能：
- 🚀 工作台：管理项目、跑流水线、单步重跑、在线编辑中间产物
- ⚙️ 配置：可视化编辑 API key / model / 参数 + 连通性测试
- 📝 Prompt：在线编辑 5 个 prompt 模板，可一键还原默认
- 📚 资料库：上传/编辑/删除多份背景资料，工作台勾选合并使用
- 📂 浏览：查看所有项目历史
"""
from __future__ import annotations
import json
import logging
import re
import shutil
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

import streamlit as st

from src.config import (
    load_config,
    AppConfig,
    DEFAULT_CONFIG_PATH,
    EXAMPLE_CONFIG_PATH,
    PROJECT_ROOT,
)
from src import config_io, library, prompts_io
from src.pipeline import Pipeline


logging.basicConfig(level=logging.INFO)


st.set_page_config(
    page_title="医学教学片分镜头自动生成",
    page_icon="🩺",
    layout="wide",
)


def _slugify(name: str) -> str:
    s = re.sub(r"[^\w一-鿿\-]+", "_", name.strip())
    return s or "project"


def _ensure_config() -> bool:
    if DEFAULT_CONFIG_PATH.exists():
        return True
    if EXAMPLE_CONFIG_PATH.exists():
        shutil.copy(EXAMPLE_CONFIG_PATH, DEFAULT_CONFIG_PATH)
        st.toast(f"已自动从 example 创建 config.yaml，请到「⚙️ 配置」标签填入 API key", icon="⚠️")
        return True
    return False


def _load_cfg_safe() -> AppConfig | None:
    try:
        return load_config()
    except Exception as e:
        st.error(f"配置加载失败：{e}")
        return None


def _get_project_list() -> list[str]:
    out_dir = PROJECT_ROOT / "output"
    if not out_dir.exists():
        return []
    return sorted([p.name for p in out_dir.iterdir() if p.is_dir() and not p.name.startswith("_")])


def _img_progress_factory(bar):
    def _cb(done, total, _path, exc):
        bar.progress(
            done / max(total, 1),
            text=f"图片 {done}/{total}" + (f" - 失败: {exc}" if exc else ""),
        )
    return _cb


def _rev_progress_factory(bar):
    def _cb(done, total):
        bar.progress(done / max(total, 1), text=f"审查 {done}/{total}")
    return _cb


# ============================================================
# 入口
# ============================================================
st.title("🩺 医学教学片分镜头自动生成系统")
st.caption("背景资料 + 教学需求 → 策划方案 → 分镜头 → 图片 → 专业审查")

if not _ensure_config():
    st.error(
        f"配置文件不存在且无 example 可用，请检查 {EXAMPLE_CONFIG_PATH}"
    )
    st.stop()

cfg = _load_cfg_safe()


# 侧边栏：状态总览
with st.sidebar:
    st.header("📊 状态总览")
    if cfg:
        st.write(f"**LLM**: `{cfg.llm.model}`")
        st.write(f"**图片**: `{cfg.image.provider}` / `{cfg.image.model}`")
        st.write(f"**审查**: `{cfg.review.provider}` / `{cfg.review.model}`")
    else:
        st.warning("配置无效，请到「⚙️ 配置」标签修复")

    lib_count = len(library.list_library())
    proj_count = len(_get_project_list())
    st.metric("资料库文件数", lib_count)
    st.metric("项目数", proj_count)

    st.divider()
    if st.button("🔄 重载配置"):
        st.cache_resource.clear()
        st.rerun()


tab_work, tab_config, tab_prompt, tab_library, tab_browse = st.tabs([
    "🚀 工作台",
    "⚙️ 配置",
    "📝 Prompt",
    "📚 资料库",
    "📂 浏览",
])


# ============================================================
# Tab 1: 工作台
# ============================================================
with tab_work:
    if cfg is None:
        st.error("配置无效，无法工作")
    else:
        st.subheader("项目设置")
        col1, col2 = st.columns([2, 1])
        with col1:
            existing_projects = _get_project_list()
            project_mode = st.radio(
                "项目模式",
                ["新建项目", "继续已有项目"],
                horizontal=True,
            )

            if project_mode == "新建项目":
                project_name = st.text_input("项目名（输出目录名）", value="demo")
            else:
                if not existing_projects:
                    st.warning("还没有任何项目，请先新建")
                    project_name = "demo"
                else:
                    project_name = st.selectbox("选择项目", existing_projects)
        with col2:
            prompt_lang = st.radio(
                "图片 prompt 语言",
                ["en", "zh"],
                horizontal=True,
                help="en 适合 Flux/MJ/DALL-E，zh 适合通义/即梦"
            )

        slug = _slugify(project_name)
        pipe = Pipeline(cfg, slug)

        st.divider()

        # ---------- 输入区 ----------
        st.subheader("📥 输入：背景资料 + 教学需求")
        col_lib, col_text = st.columns([1, 1])

        with col_lib:
            st.markdown("**资料来源（任一种或叠加）**")
            lib_files = library.list_library()
            lib_names = [f["name"] for f in lib_files]
            selected_lib = st.multiselect(
                f"勾选资料库中的文件（{len(lib_names)} 份可用）",
                lib_names,
                help="可多选，会按顺序拼接作为背景资料",
            )
            uploaded_files = st.file_uploader(
                "或临时上传（不入库）",
                type=["docx", "txt", "md"],
                accept_multiple_files=True,
                key="upload_temp",
            )

        with col_text:
            req_text = st.text_area(
                "教学需求（自然语言）",
                height=200,
                placeholder="例如：面向基层部队军医，制作一部 15 分钟的过敏性鼻炎超声引导针刺治疗教学片……",
                key="req_text",
            )
            req_file = st.file_uploader(
                "或上传需求文件",
                type=["docx", "txt", "md"],
                key="upload_req",
            )

        st.divider()

        # ---------- 执行区 ----------
        st.subheader("▶️ 执行")
        col_run, col_step = st.columns([1, 1])

        with col_run:
            st.markdown("**全流程（5 步串跑）**")
            if st.button("🚀 开始全流程生成", type="primary", use_container_width=True):
                if not selected_lib and not uploaded_files:
                    st.error("请勾选资料库文件或上传背景资料")
                    st.stop()
                if not req_file and not req_text.strip():
                    st.error("请填写教学需求")
                    st.stop()

                with tempfile.TemporaryDirectory() as td:
                    bg_pieces: list[str] = []
                    if selected_lib:
                        bg_pieces.append(library.read_combined(selected_lib))
                    for f in uploaded_files or []:
                        tmp = Path(td) / f.name
                        tmp.write_bytes(f.read())
                        from src.docx_io import read_docx_text
                        if tmp.suffix.lower() == ".docx":
                            bg_pieces.append(read_docx_text(tmp))
                        else:
                            bg_pieces.append(tmp.read_text(encoding="utf-8"))
                    background = "\n\n".join(bg_pieces).strip()

                    if req_file:
                        rp = Path(td) / req_file.name
                        rp.write_bytes(req_file.read())
                        from src.docx_io import read_docx_text
                        if rp.suffix.lower() == ".docx":
                            requirement = read_docx_text(rp)
                        else:
                            requirement = rp.read_text(encoding="utf-8")
                    else:
                        requirement = req_text

                    pipe.inputs_dir.mkdir(parents=True, exist_ok=True)
                    (pipe.inputs_dir / "background.txt").write_text(background, encoding="utf-8")
                    (pipe.inputs_dir / "requirement.txt").write_text(requirement, encoding="utf-8")

                    try:
                        with st.status("流水线运行中…", expanded=True) as status:
                            status.update(label="Step 1: 提炼结构化需求…")
                            refined = pipe.run_step1(requirement, background)
                            st.success("✓ 精准需求已生成")

                            status.update(label="Step 2: 生成策划方案…")
                            plan = pipe.run_step2(refined, background)
                            st.success(f"✓ 策划方案 {len(plan.get('chapters', []))} 章")

                            status.update(label="Step 3: 展开分镜头脚本…")
                            storyboard = pipe.run_step3(plan, background)
                            st.success(f"✓ 分镜头 {len(storyboard.get('shots', []))} 个")

                            status.update(label="Step 4: 生成图片…")
                            img_bar = st.progress(0, text="图片生成中…")
                            image_prompts, images = pipe.run_step4(
                                storyboard,
                                refined.get("visual_style", {}),
                                prompt_lang=prompt_lang,
                                on_progress=_img_progress_factory(img_bar),
                            )
                            st.success(f"✓ 图片 {len(images)} 张")

                            status.update(label="Step 5: 多模态审查…")
                            rev_bar = st.progress(0, text="审查中…")
                            review = pipe.run_step5(
                                storyboard, image_prompts, images,
                                on_progress=_rev_progress_factory(rev_bar),
                            )

                            status.update(label="✅ 全流程完成", state="complete")
                        st.success(f"全部产物 → `{pipe.project_dir}`")
                        st.rerun()
                    except Exception as e:
                        st.error(f"流程失败：{e}")
                        st.code(traceback.format_exc())

        with col_step:
            st.markdown("**单步执行 / 重跑**")
            step_choice = st.selectbox(
                "选择步骤",
                [
                    "1. refine 精炼需求",
                    "2. plan 策划方案",
                    "3. storyboard 分镜头",
                    "4. image 图片",
                    "5. review 审查",
                ],
            )
            shots_input = st.text_input(
                "只重跑这些镜头号（仅 image/review，逗号分隔）",
                value="",
                placeholder="例如：5,7,12",
            )
            only_shots = None
            if shots_input.strip():
                try:
                    only_shots = [int(x.strip()) for x in shots_input.split(",") if x.strip()]
                except ValueError:
                    st.warning("镜头号必须是数字")

            if st.button("▶️ 执行此步", use_container_width=True):
                code = step_choice.split()[1]
                try:
                    if code == "refine":
                        if not selected_lib and not uploaded_files:
                            st.error("需要背景资料")
                            st.stop()
                        if not req_file and not req_text.strip():
                            st.error("需要需求文本")
                            st.stop()
                        bg_pieces: list[str] = []
                        if selected_lib:
                            bg_pieces.append(library.read_combined(selected_lib))
                        with tempfile.TemporaryDirectory() as td:
                            for f in uploaded_files or []:
                                tmp = Path(td) / f.name
                                tmp.write_bytes(f.read())
                                from src.docx_io import read_docx_text
                                bg_pieces.append(
                                    read_docx_text(tmp) if tmp.suffix.lower() == ".docx"
                                    else tmp.read_text(encoding="utf-8")
                                )
                            requirement = req_text
                            if req_file:
                                rp = Path(td) / req_file.name
                                rp.write_bytes(req_file.read())
                                from src.docx_io import read_docx_text
                                requirement = (
                                    read_docx_text(rp) if rp.suffix.lower() == ".docx"
                                    else rp.read_text(encoding="utf-8")
                                )
                        bg = "\n\n".join(bg_pieces)
                        pipe.inputs_dir.mkdir(parents=True, exist_ok=True)
                        (pipe.inputs_dir / "background.txt").write_text(bg, encoding="utf-8")
                        (pipe.inputs_dir / "requirement.txt").write_text(requirement, encoding="utf-8")
                        with st.spinner("提炼需求…"):
                            pipe.run_step1(requirement, bg)
                        st.success("✓ Step1 完成")

                    elif code == "plan":
                        refined = pipe.load_existing("refined")
                        if not refined:
                            st.error("未找到 refined_requirements.json，先跑 Step1")
                            st.stop()
                        bg_path = pipe.inputs_dir / "background.txt"
                        bg = bg_path.read_text(encoding="utf-8") if bg_path.exists() else ""
                        with st.spinner("生成策划方案…"):
                            pipe.run_step2(refined, bg)
                        st.success("✓ Step2 完成")

                    elif code == "storyboard":
                        plan = pipe.load_existing("plan")
                        if not plan:
                            st.error("未找到 plan.json")
                            st.stop()
                        bg_path = pipe.inputs_dir / "background.txt"
                        bg = bg_path.read_text(encoding="utf-8") if bg_path.exists() else ""
                        with st.spinner("展开分镜头…"):
                            pipe.run_step3(plan, bg)
                        st.success("✓ Step3 完成")

                    elif code == "image":
                        sb = pipe.load_existing("storyboard")
                        if not sb:
                            st.error("未找到 storyboard.json")
                            st.stop()
                        refined = pipe.load_existing("refined") or {}
                        bar = st.progress(0)
                        with st.spinner("生成图片…"):
                            pipe.run_step4(
                                sb,
                                refined.get("visual_style", {}),
                                only_shots=only_shots,
                                prompt_lang=prompt_lang,
                                on_progress=_img_progress_factory(bar),
                            )
                        st.success("✓ Step4 完成")

                    elif code == "review":
                        sb = pipe.load_existing("storyboard")
                        ip = pipe.load_existing("image_prompts")
                        imgs = pipe.list_existing_images()
                        if not sb or not ip or not imgs:
                            st.error("缺少 storyboard/image_prompts/images")
                            st.stop()
                        bar = st.progress(0)
                        with st.spinner("审查中…"):
                            pipe.run_step5(
                                sb, ip, imgs,
                                only_shots=only_shots,
                                on_progress=_rev_progress_factory(bar),
                            )
                        st.success("✓ Step5 完成")

                    st.rerun()
                except Exception as e:
                    st.error(f"失败：{e}")
                    st.code(traceback.format_exc())

        st.divider()

        # ---------- 当前项目产物 + 在线编辑 ----------
        st.subheader(f"📦 当前项目产物：`{slug}`")

        if not pipe.project_dir.exists():
            st.info("项目目录尚未创建，跑一次流水线后产物会出现在这里")
        else:
            # 状态格
            cols = st.columns(5)
            items = [
                ("01 精准需求", pipe.refined_path),
                ("02 策划方案", pipe.plan_json_path),
                ("03 分镜头", pipe.storyboard_json_path),
                ("04 图片 prompt", pipe.image_prompts_path),
                ("05 审查", pipe.review_json_path),
            ]
            for col, (label, path) in zip(cols, items):
                col.metric(label, "✅" if path.exists() else "⬜")

            # 中间产物在线编辑
            for label, path, key in [
                ("01 精准需求 (JSON)", pipe.refined_path, "edit_refined"),
                ("02 策划方案 (JSON)", pipe.plan_json_path, "edit_plan"),
                ("03 分镜头 (JSON)", pipe.storyboard_json_path, "edit_storyboard"),
                ("04 图片 prompt (JSON)", pipe.image_prompts_path, "edit_prompts"),
            ]:
                if path.exists():
                    with st.expander(f"✏️ 在线编辑：{label}"):
                        original = path.read_text(encoding="utf-8")
                        edited = st.text_area(
                            f"编辑 {path.name}",
                            value=original,
                            height=400,
                            key=key,
                        )
                        col_a, col_b, col_c = st.columns([1, 1, 4])
                        if col_a.button(f"💾 保存", key=f"save_{key}"):
                            try:
                                json.loads(edited)
                                path.write_text(edited, encoding="utf-8")
                                st.success("已保存（JSON 校验通过）")
                            except json.JSONDecodeError as e:
                                st.error(f"JSON 格式错误：{e}")
                        if col_b.button(f"🔄 还原", key=f"reset_{key}"):
                            st.rerun()

            # 网格图
            if pipe.grid_path.exists():
                st.image(str(pipe.grid_path), caption="04 分镜网格图", use_column_width=True)

            # 审查总览
            if pipe.review_json_path.exists():
                rev = json.loads(pipe.review_json_path.read_text(encoding="utf-8"))
                st.markdown("### 📊 审查总览")
                st.json(rev.get("overall", {}))


# ============================================================
# Tab 2: 配置
# ============================================================
with tab_config:
    st.subheader("⚙️ API 配置")
    st.caption("修改后会自动备份原 config.yaml 到 `config.YYYYMMDD_HHMMSS.bak.yaml`")

    try:
        cfg_dict = config_io.read_config_dict()
    except Exception as e:
        st.error(f"读取配置失败：{e}")
        cfg_dict = {}

    # ---------- LLM ----------
    st.markdown("### 🧠 LLM（文字生成）")
    llm_block = cfg_dict.setdefault("llm", {})
    llm_provider = st.selectbox(
        "Provider",
        ["openai", "deepseek", "zhipu", "kimi", "custom"],
        index=["openai", "deepseek", "zhipu", "kimi", "custom"].index(
            llm_block.get("provider", "deepseek")
        ),
        key="cfg_llm_provider",
    )
    llm_block["provider"] = llm_provider
    llm_sub = llm_block.setdefault(llm_provider, {"api_key": "", "base_url": "", "model": ""})

    c1, c2 = st.columns(2)
    llm_sub["api_key"] = c1.text_input(
        "API Key", value=llm_sub.get("api_key", ""), type="password", key="cfg_llm_key"
    )
    llm_sub["base_url"] = c2.text_input(
        "Base URL", value=llm_sub.get("base_url", ""), key="cfg_llm_url"
    )
    llm_sub["model"] = st.text_input(
        "Model", value=llm_sub.get("model", ""), key="cfg_llm_model"
    )
    c1, c2 = st.columns(2)
    llm_block["temperature"] = c1.slider(
        "Temperature", 0.0, 1.5, float(llm_block.get("temperature", 0.4)), 0.05,
        key="cfg_llm_temp",
    )
    llm_block["max_tokens"] = c2.number_input(
        "Max Tokens", 256, 32768, int(llm_block.get("max_tokens", 8192)), 256,
        key="cfg_llm_max",
    )

    if st.button("🔌 测试 LLM 连接", key="test_llm"):
        with st.spinner("调用 API 中…"):
            ok, msg = config_io.test_llm(cfg_dict)
        (st.success if ok else st.error)(msg)

    st.divider()

    # ---------- 图片 ----------
    st.markdown("### 🎨 图片生成")
    img_block = cfg_dict.setdefault("image", {})
    img_provider = st.selectbox(
        "Provider",
        ["openai_dalle", "tongyi", "jimeng", "custom_url"],
        index=["openai_dalle", "tongyi", "jimeng", "custom_url"].index(
            img_block.get("provider", "openai_dalle")
        ),
        key="cfg_img_provider",
    )
    img_block["provider"] = img_provider
    img_sub = img_block.setdefault(img_provider, {})

    if img_provider == "openai_dalle":
        c1, c2 = st.columns(2)
        img_sub["api_key"] = c1.text_input("API Key", value=img_sub.get("api_key", ""), type="password", key="cfg_img_key")
        img_sub["base_url"] = c2.text_input("Base URL", value=img_sub.get("base_url", "https://api.openai.com/v1"), key="cfg_img_url")
        img_sub["model"] = st.text_input("Model", value=img_sub.get("model", "dall-e-3"), key="cfg_img_model")
        c1, c2, c3 = st.columns(3)
        img_sub["size"] = c1.selectbox("Size", ["1024x1024", "1792x1024", "1024x1792"], index=["1024x1024", "1792x1024", "1024x1792"].index(img_sub.get("size", "1792x1024")), key="cfg_img_size")
        img_sub["quality"] = c2.selectbox("Quality", ["standard", "hd"], index=["standard", "hd"].index(img_sub.get("quality", "hd")), key="cfg_img_qual")
        img_sub["style"] = c3.selectbox("Style", ["natural", "vivid"], index=["natural", "vivid"].index(img_sub.get("style", "natural")), key="cfg_img_style")
    elif img_provider == "tongyi":
        img_sub["api_key"] = st.text_input("API Key", value=img_sub.get("api_key", ""), type="password", key="cfg_img_key")
        c1, c2 = st.columns(2)
        img_sub["model"] = c1.text_input("Model", value=img_sub.get("model", "wanx2.1-t2i-turbo"), key="cfg_img_model")
        img_sub["size"] = c2.text_input("Size", value=img_sub.get("size", "1280x720"), key="cfg_img_size")
    elif img_provider == "custom_url":
        img_sub["endpoint"] = st.text_input("Endpoint", value=img_sub.get("endpoint", ""), key="cfg_img_endpoint")
        img_sub["api_key"] = st.text_input("API Key", value=img_sub.get("api_key", ""), type="password", key="cfg_img_key")
        tpl_text = st.text_area(
            "Request Template (JSON)",
            value=json.dumps(img_sub.get("request_template", {}), indent=2, ensure_ascii=False),
            height=160,
            key="cfg_img_tpl",
        )
        try:
            img_sub["request_template"] = json.loads(tpl_text) if tpl_text.strip() else {}
        except json.JSONDecodeError:
            st.warning("Request Template 不是有效 JSON")
    else:
        st.warning(f"{img_provider} 适配器待实现，可先用 custom_url 替代")

    c1, c2 = st.columns(2)
    img_block["retries"] = c1.number_input("重试次数", 1, 10, int(img_block.get("retries", 3)), 1, key="cfg_img_retries")
    img_block["parallel"] = c2.number_input("并发数", 1, 16, int(img_block.get("parallel", 4)), 1, key="cfg_img_parallel")

    if st.button("🔌 测试图片 API 连接", key="test_img"):
        with st.spinner("调用 API 中…"):
            ok, msg = config_io.test_image(cfg_dict)
        (st.success if ok else st.error)(msg)

    st.divider()

    # ---------- 审查 ----------
    st.markdown("### 🔍 审查（vision）")
    rev_block = cfg_dict.setdefault("review", {})
    rev_provider = st.selectbox(
        "Provider",
        ["openai_vision", "claude_vision", "zhipu_glm4v"],
        index=["openai_vision", "claude_vision", "zhipu_glm4v"].index(
            rev_block.get("provider", "openai_vision")
        ),
        key="cfg_rev_provider",
    )
    rev_block["provider"] = rev_provider
    rev_sub = rev_block.setdefault(rev_provider, {})

    c1, c2 = st.columns(2)
    rev_sub["api_key"] = c1.text_input("API Key", value=rev_sub.get("api_key", ""), type="password", key="cfg_rev_key")
    if rev_provider != "claude_vision":
        rev_sub["base_url"] = c2.text_input("Base URL", value=rev_sub.get("base_url", ""), key="cfg_rev_url")
    rev_sub["model"] = st.text_input("Model", value=rev_sub.get("model", ""), key="cfg_rev_model")

    if st.button("🔌 测试审查 API 连接", key="test_rev"):
        with st.spinner("调用 API 中…"):
            ok, msg = config_io.test_review(cfg_dict)
        (st.success if ok else st.error)(msg)

    st.divider()

    # ---------- 流水线 ----------
    st.markdown("### 🔧 流水线参数")
    pl_block = cfg_dict.setdefault("pipeline", {})
    c1, c2, c3 = st.columns(3)
    pl_block["shot_count_min"] = c1.number_input("分镜下限", 1, 100, int(pl_block.get("shot_count_min", 8)), 1, key="cfg_pl_min")
    pl_block["shot_count_max"] = c2.number_input("分镜上限", 1, 200, int(pl_block.get("shot_count_max", 30)), 1, key="cfg_pl_max")
    pl_block["default_duration"] = c3.number_input("默认时长（分钟）", 1, 60, int(pl_block.get("default_duration", 15)), 1, key="cfg_pl_dur")
    c1, c2 = st.columns(2)
    pl_block["generate_grid"] = c1.checkbox("生成分镜网格图", value=pl_block.get("generate_grid", True), key="cfg_pl_grid")
    pl_block["grid_columns"] = c2.number_input("网格列数", 1, 10, int(pl_block.get("grid_columns", 5)), 1, key="cfg_pl_cols")

    st.divider()

    # ---------- 保存 ----------
    col_save, col_view = st.columns([1, 3])
    if col_save.button("💾 保存配置", type="primary"):
        try:
            saved = config_io.write_config_dict(cfg_dict, backup=True)
            st.success(f"已保存到 `{saved}`（原文件已备份）")
            st.cache_resource.clear()
            st.rerun()
        except Exception as e:
            st.error(f"保存失败：{e}")

    with col_view.expander("👀 查看完整 YAML"):
        import yaml as _yaml
        st.code(_yaml.safe_dump(cfg_dict, allow_unicode=True, sort_keys=False), language="yaml")


# ============================================================
# Tab 3: Prompt
# ============================================================
with tab_prompt:
    st.subheader("📝 Prompt 模板编辑")
    st.caption("每次保存自动备份历史版本到 `prompts/.history/`，可一键还原默认")

    prompts_io.ensure_defaults()
    prompts_list = prompts_io.list_prompts()

    selected_stem = st.selectbox(
        "选择要编辑的 prompt",
        [p["stem"] for p in prompts_list],
        format_func=lambda s: next(
            (p["label"] + ("  ✏️" if p["modified_from_default"] else "") for p in prompts_list if p["stem"] == s),
            s,
        ),
    )

    selected = next(p for p in prompts_list if p["stem"] == selected_stem)
    st.caption(f"📁 `{selected['path']}` · 修改时间 {selected['modified']} · 大小 {selected['size']} 字节")

    cur_text = prompts_io.read_prompt(selected_stem)
    edited = st.text_area(
        "Prompt 内容",
        value=cur_text,
        height=600,
        key=f"prompt_edit_{selected_stem}",
    )

    vars_in_prompt = prompts_io.extract_variables(edited)
    if vars_in_prompt:
        st.info(f"占位变量（运行时由 pipeline 填入）：{', '.join(f'`{{{v}}}`' for v in vars_in_prompt)}")

    col_save, col_reset, col_diff = st.columns([1, 1, 4])
    if col_save.button("💾 保存", key=f"save_prompt_{selected_stem}", type="primary"):
        try:
            prompts_io.save_prompt(selected_stem, edited, backup=True)
            st.success("已保存（历史版本已备份）")
            st.rerun()
        except Exception as e:
            st.error(f"保存失败：{e}")

    if col_reset.button("🔄 还原默认", key=f"reset_prompt_{selected_stem}"):
        try:
            prompts_io.restore_default(selected_stem)
            st.success("已还原为默认版本")
            st.rerun()
        except Exception as e:
            st.error(f"还原失败：{e}")

    if selected["modified_from_default"]:
        with col_diff.expander("👀 查看与默认版本的差异"):
            default_text = prompts_io.read_default(selected_stem)
            import difflib
            diff = difflib.unified_diff(
                default_text.splitlines(keepends=True),
                cur_text.splitlines(keepends=True),
                fromfile="default",
                tofile="current",
                n=2,
            )
            st.code("".join(diff) or "(无差异)", language="diff")


# ============================================================
# Tab 4: 资料库
# ============================================================
with tab_library:
    st.subheader("📚 参考资料库")
    st.caption(f"位置：`{library.LIBRARY_DIR}`，工作台可勾选这些文件作为背景资料")

    library.ensure_dir()

    col_upload, col_paste = st.columns(2)

    with col_upload:
        st.markdown("**📤 上传文件（支持 docx / txt / md）**")
        ups = st.file_uploader(
            "选择文件",
            type=["docx", "txt", "md"],
            accept_multiple_files=True,
            key="lib_upload",
        )
        if ups and st.button("✅ 加入资料库", key="lib_add_files"):
            added = []
            for f in ups:
                p = library.add_file(f.name, f.read(), overwrite=True)
                added.append(p.name)
            st.success(f"已加入 {len(added)} 份：{', '.join(added)}")
            st.rerun()

    with col_paste:
        st.markdown("**✏️ 直接粘贴文本**")
        paste_name = st.text_input("文件名（不含扩展名）", value="新资料")
        paste_text = st.text_area("内容", height=160, key="lib_paste_text")
        if st.button("✅ 保存为资料", key="lib_add_text"):
            if not paste_text.strip():
                st.warning("内容为空")
            else:
                p = library.add_text(paste_name, paste_text)
                st.success(f"已保存 → `{p.name}`")
                st.rerun()

    st.divider()

    # 文件列表
    files = library.list_library()
    if not files:
        st.info("资料库还是空的，先上传或粘贴一份")
    else:
        st.markdown(f"**当前 {len(files)} 份资料：**")
        for f in files:
            with st.expander(f"📄 {f['name']} · {f['size']} 字节 · {f['modified']}"):
                col1, col2 = st.columns([4, 1])
                if f["ext"] == ".docx":
                    text = library.read_one(f["name"])
                    col1.text_area("预览（只读，docx 在 UI 里不可编辑）", value=text[:5000], height=300, key=f"view_{f['name']}", disabled=True)
                    if len(text) > 5000:
                        col1.caption(f"… 共 {len(text)} 字，仅显示前 5000 字")
                else:
                    text = library.read_one(f["name"])
                    edited_lib = col1.text_area("编辑内容", value=text, height=300, key=f"edit_lib_{f['name']}")
                    if col1.button(f"💾 保存修改", key=f"save_lib_{f['name']}"):
                        library.update_text(f["name"], edited_lib)
                        st.success("已保存")
                        st.rerun()

                if col2.button(f"🗑️ 删除", key=f"del_{f['name']}"):
                    library.remove_file(f["name"])
                    st.success(f"已删除 {f['name']}")
                    st.rerun()


# ============================================================
# Tab 5: 浏览
# ============================================================
with tab_browse:
    st.subheader("📂 历史项目浏览")
    projs = _get_project_list()
    if not projs:
        st.info("还没有项目")
    else:
        sel = st.selectbox("选择项目", projs, key="browse_proj")
        if cfg:
            pipe_b = Pipeline(cfg, sel)

            cols = st.columns(5)
            items = [
                ("01 精准需求", pipe_b.refined_path),
                ("02 策划方案", pipe_b.plan_docx_path),
                ("03 分镜头", pipe_b.storyboard_docx_path),
                ("04 网格图", pipe_b.grid_path),
                ("05 审查报告", pipe_b.review_md_path),
            ]
            for col, (label, path) in zip(cols, items):
                col.metric(label, "✅" if path.exists() else "⬜")

            if pipe_b.refined_path.exists():
                with st.expander("01 精准需求 (JSON)"):
                    st.json(json.loads(pipe_b.refined_path.read_text(encoding="utf-8")))

            if pipe_b.plan_json_path.exists():
                with st.expander("02 策划方案 (JSON)"):
                    plan = json.loads(pipe_b.plan_json_path.read_text(encoding="utf-8"))
                    st.write(f"**{plan.get('title', '')}** · {plan.get('total_duration_min', '?')} 分钟")
                    for ch in plan.get("chapters", []):
                        st.markdown(f"#### 第 {ch.get('id')} 章 · {ch.get('name')} ({ch.get('duration_min')} 分钟)")
                        st.markdown(f"**画面**：{ch.get('scene_description', '')}")
                        st.markdown(f"**旁白**：{ch.get('narration', '')}")

            if pipe_b.storyboard_json_path.exists():
                with st.expander("03 分镜头表"):
                    sb = json.loads(pipe_b.storyboard_json_path.read_text(encoding="utf-8"))
                    import pandas as pd
                    rows = []
                    for s in sb.get("shots", []):
                        rows.append({
                            "镜号": s.get("shot_no"),
                            "场地": s.get("location"),
                            "景别": s.get("shot_type"),
                            "时长": f"{s.get('duration_sec')}秒",
                            "画面": (s.get("scene") or "")[:80],
                            "旁白": (s.get("narration") or "")[:80],
                        })
                    st.dataframe(pd.DataFrame(rows), use_container_width=True)

            if pipe_b.grid_path.exists():
                with st.expander("04 分镜网格图", expanded=True):
                    st.image(str(pipe_b.grid_path), use_column_width=True)

            existing_images = pipe_b.list_existing_images()
            if existing_images:
                with st.expander(f"04 单镜图片 ({len(existing_images)} 张)"):
                    icols = st.columns(4)
                    for i, (sn, p) in enumerate(sorted(existing_images.items())):
                        icols[i % 4].image(str(p), caption=f"镜头 {sn}", use_column_width=True)

            if pipe_b.review_md_path.exists():
                with st.expander("05 审查报告"):
                    st.markdown(pipe_b.review_md_path.read_text(encoding="utf-8"))
