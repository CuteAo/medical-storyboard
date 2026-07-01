from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Callable

from ..vision import VisionReviewer
from ..config import load_prompt
from ..llm import render_prompt
from ..docx_io import write_review_md

logger = logging.getLogger(__name__)


def review_storyboard(
    reviewer: VisionReviewer,
    storyboard: dict,
    image_prompts: dict,
    images: dict[int, Path],
    out_json_path: Path,
    out_md_path: Path,
    only_shots: list[int] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> dict:
    template = load_prompt("05_review")

    parts = template.split("# 输入")
    system = parts[0].strip()

    prompt_index = {int(p["shot_no"]): p for p in image_prompts.get("prompts", [])}
    shots = storyboard.get("shots", [])

    review_results: list[dict] = []
    targets = [
        s for s in shots
        if int(s["shot_no"]) in images
        and (only_shots is None or int(s["shot_no"]) in only_shots)
    ]
    total = len(targets)
    done = 0

    for shot in targets:
        sn = int(shot["shot_no"])
        img_path = images[sn]
        ip = prompt_index.get(sn, {})

        user_text = render_prompt(
            template,
            {
                "shot_json": shot,
                "image_prompt_json": ip,
            },
        ).split("# 输出要求")[1] if "# 输出要求" in template else template
        user_text = "请根据以下分镜文字与图片，按规定的 JSON 输出审查报告。\n\n" + json.dumps(
            {"shot": shot, "image_prompt": ip}, ensure_ascii=False, indent=2
        )

        try:
            r = reviewer.review(system, user_text, img_path)
            r["shot_no"] = sn
            review_results.append(r)
            logger.info(f"  审查镜头 {sn} 完成 score={r.get('match_score')}")
        except Exception as e:
            logger.exception(f"审查镜头 {sn} 失败: {e}")
            review_results.append({"shot_no": sn, "error": str(e)})

        done += 1
        if on_progress:
            on_progress(done, total)

    overall = _aggregate_overall(review_results, storyboard)
    payload = {
        "project_title": storyboard.get("project_title"),
        "total_shots_reviewed": len(review_results),
        "shots": review_results,
        "overall": overall,
    }

    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_review_md(payload, out_md_path)
    logger.info(f"Step5 完成 → {out_json_path.name}, {out_md_path.name}")
    return payload


def _aggregate_overall(results: list[dict], storyboard: dict) -> dict:
    valid = [r for r in results if "error" not in r]
    if not valid:
        return {
            "total_shots": len(results),
            "average_match_score": 0,
            "medical_pass_rate": 0,
            "completeness_pass_rate": 0,
            "shots_to_regenerate": [],
            "critical_issues": ["全部审查失败"],
            "overall_verdict": "FAIL",
            "executive_summary": "全部审查请求失败，请检查 vision API 配置",
        }

    avg = sum(r.get("match_score", 0) for r in valid) / len(valid)

    def _pass_rate(key: str) -> float:
        ok = sum(
            1 for r in valid
            if r.get(key, {}).get("rating", "") == "PASS"
        )
        return round(ok / len(valid), 3)

    medical_pass = _pass_rate("medical_accuracy")
    completeness_pass = _pass_rate("visual_completeness")

    to_regen = [r["shot_no"] for r in valid if r.get("regenerate_recommended")]
    critical = []
    for r in valid:
        ma = r.get("medical_accuracy", {})
        if ma.get("rating") == "FAIL":
            critical.append(f"镜头 {r['shot_no']}: 医学准确性 FAIL")

    verdict = "PASS"
    if critical:
        verdict = "FAIL_NEEDS_REWORK"
    elif to_regen or medical_pass < 0.85:
        verdict = "PASS_WITH_REVISIONS"

    return {
        "total_shots": len(results),
        "successfully_reviewed": len(valid),
        "average_match_score": round(avg, 3),
        "medical_pass_rate": medical_pass,
        "completeness_pass_rate": completeness_pass,
        "shots_to_regenerate": sorted(to_regen),
        "critical_issues": critical,
        "overall_verdict": verdict,
        "executive_summary": (
            f"共审查 {len(valid)} 个镜头，平均匹配度 {round(avg, 3)}，"
            f"医学合格率 {medical_pass*100:.1f}%，"
            f"完整性合格率 {completeness_pass*100:.1f}%。"
            f"建议重生成 {len(to_regen)} 个镜头。"
        ),
    }
