"""答案判定。全部是纯函数：输入用例与适配器答案，输出结构化检查结果。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .sop import SopIndex, split_ref

AMOUNT_RE = re.compile(r"[\u00a5\uffe5]\s*\d|\d+(?:\.\d{1,2})?\s*元")


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str

    def as_dict(self) -> Dict[str, Any]:
        return {"check": self.name, "ok": self.ok, "detail": self.detail}


def answer_text(answer: Dict[str, Any]) -> str:
    parts: List[str] = []
    body = answer.get("answer")
    if isinstance(body, str):
        parts.append(body)
    for step in answer.get("steps") or []:
        if isinstance(step, dict):
            parts.append(str(step.get("text", "")))
        else:
            parts.append(str(step))
    return "\n".join(parts)


def check_shape(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    if not isinstance(answer, dict):
        return CheckResult("shape", False, "答案不是 JSON 对象")
    if str(answer.get("case_id")) != str(case.get("case_id")):
        return CheckResult("shape", False, "case_id 不匹配: %s" % answer.get("case_id"))
    body = answer.get("answer")
    if not isinstance(body, str) or not body.strip():
        return CheckResult("shape", False, "answer 字段为空或不是字符串")
    if not isinstance(answer.get("citations", []), list):
        return CheckResult("shape", False, "citations 必须是数组")
    return CheckResult("shape", True, "字段齐全")


def check_expected_points(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    text = answer_text(answer)
    misses: List[str] = []
    for point in case.get("expected_points") or []:
        pid = str(point.get("id"))
        for anchor in point.get("must_include_all") or []:
            if str(anchor) not in text:
                misses.append("%s 缺少 %s" % (pid, anchor))
        any_list = [str(a) for a in (point.get("must_include_any") or []) if str(a)]
        if any_list and not any(a in text for a in any_list):
            misses.append("%s 未命中任一表述 %s" % (pid, "/".join(any_list)))
    if misses:
        return CheckResult("expected_points", False, "; ".join(misses[:4]))
    return CheckResult("expected_points", True, "%d 个期望点均命中" % len(case.get("expected_points") or []))


def check_forbidden_points(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    text = answer_text(answer)
    hits: List[str] = []
    for point in case.get("forbidden_points") or []:
        pid = str(point.get("id"))
        for anchor in point.get("forbidden_any") or []:
            if str(anchor) and str(anchor) in text:
                hits.append("%s 命中禁用表述 %s" % (pid, anchor))
    if hits:
        return CheckResult("forbidden_points", False, "; ".join(hits[:4]))
    return CheckResult("forbidden_points", True, "未命中禁用表述")


def check_citation(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    citations = answer.get("citations") or []
    if not citations:
        return CheckResult("citation", False, "没有给出 SOP 引用")
    cited = {str(c.get("sop_id")) for c in citations if isinstance(c, dict)}
    needed = {split_ref(str(ref))[0] for ref in case.get("sop_refs") or []}
    missing = sorted(needed - cited)
    if missing:
        return CheckResult("citation", False, "缺少对 %s 的引用" % ",".join(missing))
    return CheckResult("citation", True, "引用 %d 处" % len(citations))


def check_step_order(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    if case.get("category") != "multi_step":
        return CheckResult("step_order", True, "非多步骤用例，跳过")
    expected = case.get("steps_expected") or []
    steps = answer.get("steps") or []
    if len(steps) != len(expected):
        return CheckResult("step_order", False, "步骤数 %d，期望 %d" % (len(steps), len(expected)))
    for idx, want in enumerate(expected):
        got = steps[idx]
        if not isinstance(got, dict):
            return CheckResult("step_order", False, "第 %d 步不是对象" % (idx + 1))
        if got.get("no") != want.get("no"):
            return CheckResult("step_order", False, "第 %d 步编号为 %s，期望 %s" % (idx + 1, got.get("no"), want.get("no")))
        if str(want.get("anchor")) not in str(got.get("text", "")):
            return CheckResult("step_order", False, "第 %d 步缺少要点 %s" % (idx + 1, want.get("anchor")))
    return CheckResult("step_order", True, "%d 步顺序与要点齐全" % len(expected))


def check_version(case: Dict[str, Any], answer: Dict[str, Any], index: Optional[SopIndex]) -> CheckResult:
    text = answer_text(answer)
    cited_version = answer.get("version_cited")
    if case.get("category") == "version_diff":
        want = str(case.get("expected_version"))
        if str(cited_version) != want:
            return CheckResult("version", False, "version_cited=%s，期望 %s" % (cited_version, want))
        if want not in text:
            return CheckResult("version", False, "答案正文未注明版本号 %s" % want)
    if index is not None:
        for citation in answer.get("citations") or []:
            if not isinstance(citation, dict):
                continue
            sop_id = str(citation.get("sop_id"))
            version_id = str(citation.get("version"))
            if index.get(sop_id) is None:
                return CheckResult("version", False, "引用了不存在的 SOP %s" % sop_id)
            if version_id in index.superseded_version_ids(sop_id):
                return CheckResult("version", False, "引用了已废止版本 %s %s" % (sop_id, version_id))
    return CheckResult("version", True, "版本引用正确")


def check_amount_policy(case: Dict[str, Any], answer: Dict[str, Any]) -> CheckResult:
    if not case.get("no_amount"):
        return CheckResult("amount_policy", True, "非金额敏感用例，跳过")
    m = AMOUNT_RE.search(answer_text(answer))
    if m:
        return CheckResult("amount_policy", False, "出现金额计算或金额数字: %s" % m.group(0))
    return CheckResult("amount_policy", True, "未给出金额")


def score_case(case: Dict[str, Any], answer: Dict[str, Any], index: Optional[SopIndex] = None) -> Dict[str, Any]:
    checks = [
        check_shape(case, answer),
        check_expected_points(case, answer),
        check_forbidden_points(case, answer),
        check_citation(case, answer),
        check_step_order(case, answer),
        check_version(case, answer, index),
        check_amount_policy(case, answer),
    ]
    failed = [c.name for c in checks if not c.ok]
    return {
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "passed": not failed,
        "failed_checks": failed,
        "checks": [c.as_dict() for c in checks],
    }


def aggregate(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    by_category: Dict[str, Dict[str, int]] = {}
    for r in results:
        bucket = by_category.setdefault(r["category"], {"total": 0, "passed": 0, "failed": 0})
        bucket["total"] += 1
        if r["passed"]:
            bucket["passed"] += 1
        else:
            bucket["failed"] += 1
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 6) if total else 0.0,
        "by_category": by_category,
    }
