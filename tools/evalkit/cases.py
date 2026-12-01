"""用例文件读写与分布统计。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

CATEGORY_ORDER = ["direct_lookup", "multi_step", "conditional", "version_diff"]
CATEGORY_LABEL = {
    "direct_lookup": "直接查询",
    "multi_step": "多步骤流程",
    "conditional": "条件分支",
    "version_diff": "版本差异",
}

REQUIRED_FIELDS = [
    "case_id",
    "category",
    "sop_refs",
    "as_of",
    "question",
    "purpose",
    "expected_points",
    "forbidden_points",
    "answer_form",
]


class CaseFileError(ValueError):
    """用例文件格式错误。"""


def load_cases(path: str | Path) -> List[Dict[str, Any]]:
    p = Path(path)
    rows: List[Dict[str, Any]] = []
    for lineno, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        text = raw.strip()
        if not text:
            continue
        try:
            row = json.loads(text)
        except json.JSONDecodeError as exc:
            raise CaseFileError("第 %d 行不是合法 JSON: %s" % (lineno, exc)) from exc
        if not isinstance(row, dict):
            raise CaseFileError("第 %d 行必须是 JSON 对象" % lineno)
        row["__line__"] = lineno
        rows.append(row)
    return rows


def category_counts(cases: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {c: 0 for c in CATEGORY_ORDER}
    for case in cases:
        cat = str(case.get("category", ""))
        counts[cat] = counts.get(cat, 0) + 1
    return counts


def sop_usage(cases: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    usage: Dict[str, int] = {}
    for case in cases:
        for ref in case.get("sop_refs", []):
            sop_id = str(ref).split("@", 1)[0]
            usage[sop_id] = usage.get(sop_id, 0) + 1
    return dict(sorted(usage.items()))


def summarize(cases: Iterable[Dict[str, Any]], index) -> Dict[str, Any]:
    rows = list(cases)
    counts = category_counts(rows)
    version_diff = [c for c in rows if c.get("category") == "version_diff"]
    multi_step = [c for c in rows if c.get("category") == "multi_step"]
    conditional = [c for c in rows if c.get("category") == "conditional"]
    return {
        "total": len(rows),
        "by_category": counts,
        "by_sop": sop_usage(rows),
        "version_diff_cases": len(version_diff),
        "version_diff_sops": sorted({
            str(c["sop_refs"][0]).split("@", 1)[0] for c in version_diff if c.get("sop_refs")
        }),
        "multi_step_cases": len(multi_step),
        "multi_step_steps": sum(len(c.get("steps_expected", [])) for c in multi_step),
        "conditional_cases": len(conditional),
        "conditional_with_decision": sum(1 for c in conditional if c.get("decision")),
        "no_amount_cases": sum(1 for c in rows if c.get("no_amount")),
        "expected_points": sum(len(c.get("expected_points", [])) for c in rows),
        "forbidden_points": sum(len(c.get("forbidden_points", [])) for c in rows),
        "sop_count": len(index.sop_ids()) if index is not None else None,
        "as_of": rows[0].get("as_of") if rows else None,
    }


def distribution_table(counts: Dict[str, int], expected: Dict[str, int]) -> List[Dict[str, Any]]:
    rows = []
    for cat in CATEGORY_ORDER:
        actual = int(counts.get(cat, 0))
        want = int(expected.get(cat, 0))
        rows.append({
            "category": cat,
            "label": CATEGORY_LABEL.get(cat, cat),
            "expected": want,
            "actual": actual,
            "match": actual == want,
        })
    return rows
