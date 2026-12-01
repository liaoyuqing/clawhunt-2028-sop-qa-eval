"""评测报告生成（Markdown + JSON）。"""
from __future__ import annotations

from typing import Any, Dict, List

from .cases import CATEGORY_LABEL
from .scoring import aggregate


def build_document(meta: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary = aggregate(results)
    return {
        "meta": meta,
        "summary": summary,
        "results": results,
    }


def _fmt_rate(value: float) -> str:
    return "%.3f" % value


def to_markdown(doc: Dict[str, Any]) -> str:
    meta = doc["meta"]
    summary = doc["summary"]
    results: List[Dict[str, Any]] = doc["results"]
    lines: List[str] = []
    lines.append("# 评测报告 · " + str(meta.get("suite")) + " · " + str(meta.get("label")))
    lines.append("")
    lines.append("- 适配器：" + str(meta.get("adapter")))
    lines.append("- 适配器退出码：" + str(meta.get("adapter_exit")))
    lines.append("- 开始时间：" + str(meta.get("started_at")))
    lines.append("- 结束时间：" + str(meta.get("finished_at")))
    lines.append("- 判定阈值：" + _fmt_rate(float(meta.get("threshold", 1.0))))
    lines.append("- 用例总数：" + str(summary["total"]))
    lines.append("- 通过：" + str(summary["passed"]) + "；失败：" + str(summary["failed"]))
    lines.append("- 通过率：" + _fmt_rate(summary["pass_rate"]))
    lines.append("")
    lines.append("## 分类通过率")
    lines.append("")
    lines.append("| 分类 | 用例数 | 通过 | 失败 | 通过率 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for cat in ["direct_lookup", "multi_step", "conditional", "version_diff"]:
        bucket = summary["by_category"].get(cat)
        if not bucket:
            continue
        rate = bucket["passed"] / bucket["total"] if bucket["total"] else 0.0
        lines.append("| %s | %d | %d | %d | %s |" % (
            CATEGORY_LABEL.get(cat, cat), bucket["total"], bucket["passed"], bucket["failed"], _fmt_rate(rate)))
    lines.append("")
    failed = [r for r in results if not r["passed"]]
    lines.append("## 失败用例（%d 条）" % len(failed))
    lines.append("")
    if failed:
        lines.append("| 用例 | 分类 | 失败检查 | 说明 |")
        lines.append("| --- | --- | --- | --- |")
        for row in failed:
            detail = ""
            for check in row["checks"]:
                if not check["ok"]:
                    detail = str(check["detail"]).replace("|", "/")
                    break
            lines.append("| %s | %s | %s | %s |" % (
                row["case_id"], CATEGORY_LABEL.get(str(row["category"]), row["category"]),
                ",".join(row["failed_checks"]), detail))
    else:
        lines.append("无失败用例。")
    lines.append("")
    lines.append("## 全部用例结果")
    lines.append("")
    lines.append("| 用例 | 分类 | 结果 | 失败检查 |")
    lines.append("| --- | --- | --- | --- |")
    for row in results:
        lines.append("| %s | %s | %s | %s |" % (
            row["case_id"], CATEGORY_LABEL.get(str(row["category"]), row["category"]),
            "pass" if row["passed"] else "fail", ",".join(row["failed_checks"]) or "-"))
    return "\n".join(lines) + "\n"
