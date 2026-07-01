from __future__ import annotations
from pathlib import Path
from typing import Any
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL


def read_docx_text(path: Path) -> str:
    doc = Document(str(path))
    parts: list[str] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            parts.append(t)
    for ti, table in enumerate(doc.tables):
        parts.append(f"\n[表格 {ti + 1}]")
        for row in table.rows:
            cells = [c.text.replace("\n", " ").strip() for c in row.cells]
            parts.append(" | ".join(cells))
    return "\n".join(parts)


def write_plan_docx(plan: dict[str, Any], out_path: Path) -> Path:
    doc = Document()

    title = doc.add_heading(plan.get("title", "教学片策划方案"), level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    if plan.get("subtitle"):
        sub = doc.add_paragraph(plan["subtitle"])
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub.runs[0].italic = True

    doc.add_paragraph()
    info = doc.add_paragraph()
    info.add_run("总时长：").bold = True
    info.add_run(f"{plan.get('total_duration_min', '?')} 分钟    ")
    info.add_run("受众：").bold = True
    info.add_run(plan.get("target_audience_recap", ""))
    doc.add_paragraph()

    for idx, ch in enumerate(plan.get("chapters", []), 1):
        doc.add_heading(
            f"第 {idx} 章 · {ch.get('name', '')} （{ch.get('duration_min', '?')} 分钟）",
            level=1,
        )

        if ch.get("purpose"):
            p = doc.add_paragraph()
            p.add_run("章节作用：").bold = True
            p.add_run(ch["purpose"])

        if ch.get("scene_description"):
            p = doc.add_paragraph()
            p.add_run("画面：").bold = True
            p.add_run(ch["scene_description"])

        if ch.get("narration"):
            p = doc.add_paragraph()
            p.add_run("旁白：").bold = True
            p.add_run(ch["narration"])

        if ch.get("key_concepts"):
            p = doc.add_paragraph()
            p.add_run("核心概念：").bold = True
            p.add_run("、".join(ch["key_concepts"]))

        if ch.get("visual_assets_needed"):
            doc.add_paragraph("视觉素材需求：", style="Intense Quote")
            for v in ch["visual_assets_needed"]:
                doc.add_paragraph(f"• {v}", style="List Bullet")

        if ch.get("audio_cues"):
            p = doc.add_paragraph()
            p.add_run("音频提示：").bold = True
            p.add_run(ch["audio_cues"])

        if ch.get("transition_to_next"):
            p = doc.add_paragraph()
            p.add_run("过渡到下一章：").bold = True
            p.add_run(ch["transition_to_next"])

        doc.add_paragraph()

    if plan.get("production_notes"):
        doc.add_heading("制作注意事项", level=1)
        for n in plan["production_notes"]:
            doc.add_paragraph(f"• {n}", style="List Bullet")

    if plan.get("compliance_check"):
        doc.add_heading("合规性检查", level=1)
        cc = plan["compliance_check"]
        for k, v in cc.items():
            doc.add_paragraph(f"• {k}：{v}", style="List Bullet")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


STORYBOARD_HEADERS = [
    "镜号",
    "拍摄场地",
    "拍摄时间",
    "光线和颜色",
    "景别",
    "拍摄方法",
    "镜头时长",
    "画面",
    "角色动作",
    "人物台词/旁白",
    "音乐/音效",
    "后期剪辑和特效要求",
]


def write_storyboard_docx(storyboard: dict[str, Any], out_path: Path) -> Path:
    doc = Document()

    section = doc.sections[0]
    section.left_margin = Cm(1.5)
    section.right_margin = Cm(1.5)
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)

    title = doc.add_heading(
        storyboard.get("project_title", "分镜头脚本"),
        level=0,
    )
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    info = doc.add_paragraph(
        f"共 {storyboard.get('total_shots', len(storyboard.get('shots', [])))} 个镜头",
    )
    info.alignment = WD_ALIGN_PARAGRAPH.CENTER

    table = doc.add_table(rows=1, cols=len(STORYBOARD_HEADERS))
    table.style = "Table Grid"
    table.autofit = False

    hdr = table.rows[0].cells
    for i, h in enumerate(STORYBOARD_HEADERS):
        hdr[i].text = h
        for run in hdr[i].paragraphs[0].runs:
            run.bold = True
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        hdr[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement

        tc_pr = hdr[i]._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "2C5282")
        tc_pr.append(shd)

    for shot in storyboard.get("shots", []):
        row = table.add_row().cells
        row[0].text = str(shot.get("shot_no") or "")
        row[1].text = shot.get("location") or ""
        row[2].text = shot.get("time_of_day") or ""
        row[3].text = shot.get("lighting") or ""
        row[4].text = shot.get("shot_type") or ""
        row[5].text = shot.get("camera_movement") or ""
        row[6].text = f"{shot.get('duration_sec') or ''}秒"
        row[7].text = shot.get("scene") or ""
        row[8].text = shot.get("action") or ""
        row[9].text = shot.get("narration") or ""
        row[10].text = shot.get("audio") or ""
        row[11].text = shot.get("vfx") or ""
        for cell in row:
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def read_storyboard_xlsx(in_path: Path, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """从 xlsx 反推 storyboard dict。base 提供顶层字段（project_title 等）的兜底。"""
    import pandas as pd

    df = pd.read_excel(in_path, sheet_name="分镜头")
    col_map = {
        "镜号": ("shot_no", "int"),
        "章节ID": ("chapter_id", "int"),
        "章节名": ("chapter_name", "str"),
        "拍摄场地": ("location", "str"),
        "拍摄时间": ("time_of_day", "str"),
        "光线和颜色": ("lighting", "str"),
        "景别": ("shot_type", "str"),
        "拍摄方法": ("camera_movement", "str"),
        "时长(秒)": ("duration_sec", "int"),
        "镜头类别": ("shot_category", "str"),
        "画面": ("scene", "str"),
        "角色动作": ("action", "str"),
        "旁白": ("narration", "str"),
        "字幕": ("subtitle", "str"),
        "音乐音效": ("audio", "str"),
        "后期特效": ("vfx", "str"),
        "关键视觉元素": ("key_visual_elements", "list"),
        "医学要点": ("medical_accuracy_notes", "str"),
    }

    def _to(val, kind):
        if pd.isna(val):
            return [] if kind == "list" else (None if kind == "int" else "")
        if kind == "int":
            try:
                return int(val)
            except (ValueError, TypeError):
                return None
        if kind == "list":
            s = str(val).strip()
            if not s:
                return []
            return [x.strip() for x in s.split(";") if x.strip()]
        return str(val).strip()

    shots: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        shot: dict[str, Any] = {}
        for col, (key, kind) in col_map.items():
            if col in df.columns:
                shot[key] = _to(row[col], kind)
        shots.append(shot)

    result = dict(base or {})
    result["shots"] = shots
    result["total_shots"] = len(shots)
    return result


def write_storyboard_xlsx(storyboard: dict[str, Any], out_path: Path) -> Path:
    import pandas as pd

    rows = []
    for shot in storyboard.get("shots", []):
        rows.append({
            "镜号": shot.get("shot_no"),
            "章节ID": shot.get("chapter_id"),
            "章节名": shot.get("chapter_name"),
            "拍摄场地": shot.get("location"),
            "拍摄时间": shot.get("time_of_day"),
            "光线和颜色": shot.get("lighting"),
            "景别": shot.get("shot_type"),
            "拍摄方法": shot.get("camera_movement"),
            "时长(秒)": shot.get("duration_sec"),
            "镜头类别": shot.get("shot_category"),
            "画面": shot.get("scene"),
            "角色动作": shot.get("action"),
            "旁白": shot.get("narration"),
            "字幕": shot.get("subtitle"),
            "音乐音效": shot.get("audio"),
            "后期特效": shot.get("vfx"),
            "关键视觉元素": "; ".join(shot.get("key_visual_elements") or []),
            "医学要点": shot.get("medical_accuracy_notes"),
        })
    df = pd.DataFrame(rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(out_path, index=False, sheet_name="分镜头")
    return out_path


def write_review_md(review: dict[str, Any], out_path: Path) -> Path:
    lines: list[str] = []
    lines.append("# 分镜头审查报告")
    lines.append("")

    overall = review.get("overall") or review.get("project_summary") or {}
    if overall:
        lines.append("## 总体概览")
        lines.append("")
        lines.append(f"- 总分镜数: **{overall.get('total_shots', '?')}**")
        lines.append(f"- 平均匹配度: **{overall.get('average_match_score', '?')}**")
        lines.append(f"- 医学合格率: **{overall.get('medical_pass_rate', '?')}**")
        lines.append(f"- 完整性合格率: **{overall.get('completeness_pass_rate', '?')}**")
        lines.append(f"- 建议重生成镜头: {overall.get('shots_to_regenerate', [])}")
        lines.append(f"- 总评级: **{overall.get('overall_verdict', '?')}**")
        lines.append("")
        if overall.get("executive_summary"):
            lines.append(f"> {overall['executive_summary']}")
            lines.append("")

        if overall.get("critical_issues"):
            lines.append("### 关键问题")
            for it in overall["critical_issues"]:
                lines.append(f"- {it}")
            lines.append("")

        if overall.get("suggested_next_steps"):
            lines.append("### 后续建议")
            for it in overall["suggested_next_steps"]:
                lines.append(f"- {it}")
            lines.append("")

    lines.append("## 逐镜审查")
    lines.append("")
    for s in review.get("shots", []):
        lines.append(f"### 镜头 {s.get('shot_no')}")
        lines.append("")
        lines.append(f"- 匹配度: {s.get('match_score', '?')}")
        ma = s.get("medical_accuracy", {})
        lines.append(f"- 医学准确性: {ma.get('rating', '?')} (得分 {ma.get('score', '?')})")
        vc = s.get("visual_completeness", {})
        lines.append(f"- 视觉完整性: {vc.get('rating', '?')} (得分 {vc.get('score', '?')})")
        cq = s.get("composition_quality", {})
        lines.append(f"- 构图质量: {cq.get('rating', '?')} (得分 {cq.get('score', '?')})")
        if s.get("issues"):
            lines.append("- 问题:")
            for iss in s["issues"]:
                lines.append(f"  - {iss}")
        if s.get("suggestions"):
            lines.append("- 建议:")
            for sug in s["suggestions"]:
                lines.append(f"  - {sug}")
        if s.get("regenerate_recommended"):
            lines.append("- ⚠️ **建议重新生成**")
        lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
