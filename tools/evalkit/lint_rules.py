"""用例规则校验。每条规则返回结构化违规，便于机读与回归测试。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .cases import CATEGORY_ORDER, REQUIRED_FIELDS, category_counts, distribution_table
from .sop import SopIndex, split_ref

CASE_ID_RE = re.compile(r"^SOPQA-\d{3}$")
REF_RE = re.compile(r"^SOP-[A-Z]{3}-\d{3}@v\d+\.\d+$")
INVOICE_REFS = ("SOP-INV-052", "SOP-REF-061")


@dataclass(frozen=True)
class Violation:
    rule: str
    case_id: str
    detail: str

    def as_line(self) -> str:
        return "|".join([self.rule, self.case_id or "-", self.detail])


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _anchors(point: Dict[str, Any], field: str) -> List[str]:
    raw = point.get(field) or []
    return [_text(a) for a in raw if _text(a)]


def version_diff_evidence(case: Dict[str, Any], index: SopIndex) -> Dict[str, Any]:
    """字段级检查：版本差异用例的 forbidden_points 是否写入了旧版本内容。"""
    sop_id, _ = split_ref(case.get("sop_refs", ["", ""])[0]) if case.get("sop_refs") else ("", None)
    current_version = index.current_version_id(sop_id)
    old_versions = index.superseded_version_ids(sop_id)
    matches: List[Dict[str, Any]] = []
    for point in case.get("forbidden_points", []):
        fp_id = _text(point.get("id"))
        fp_text = _text(point.get("text"))
        for old_version in old_versions:
            for claim in index.deprecated_claims(sop_id, old_version):
                if old_version in fp_text and claim in fp_text:
                    matches.append({
                        "fp_id": fp_id,
                        "old_version": old_version,
                        "claim": claim,
                        "anchors": _anchors(point, "forbidden_any"),
                    })
    return {
        "case_id": case.get("case_id"),
        "sop_id": sop_id,
        "current_version": current_version,
        "old_versions": old_versions,
        "matches": matches,
        "ok": bool(matches),
    }


def _check_multi_step(case: Dict[str, Any], index: SopIndex, out: List[Violation]) -> None:
    cid = _text(case.get("case_id"))
    flow_id = case.get("flow")
    steps = case.get("steps_expected") or []
    if not flow_id:
        out.append(Violation("R010", cid, "多步骤用例缺少 flow 字段"))
        return
    if len(steps) < 3:
        out.append(Violation("R010", cid, "步骤数 %d 少于 3" % len(steps)))
    sop_id, version_id = split_ref(case.get("sop_refs", [""])[0])
    version_id = version_id or index.current_version_id(sop_id)
    flow = index.flow(sop_id, version_id, flow_id)
    if flow is None:
        out.append(Violation("R010", cid, "SOP %s %s 不存在流程 %s" % (sop_id, version_id, flow_id)))
        return
    if case.get("answer_form") != "stepwise":
        out.append(Violation("R010", cid, "多步骤用例的 answer_form 应为 stepwise"))
    numbered = [int(s.get("no")) for s in steps if isinstance(s.get("no"), int)]
    if numbered != list(range(1, len(steps) + 1)):
        out.append(Violation("R010", cid, "步骤编号不是从 1 开始的连续整数: %s" % numbered))
    source_steps = [str(s) for s in flow.get("steps", [])]
    if len(steps) != len(source_steps):
        out.append(Violation("R010", cid, "步骤数 %d 与流程定义 %d 不一致" % (len(steps), len(source_steps))))
    for item in steps:
        anchor = _text(item.get("anchor"))
        if not anchor:
            out.append(Violation("R010", cid, "步骤 %s 缺少 anchor" % item.get("no")))
            continue
        idx = int(item.get("no", 0)) - 1
        target = source_steps[idx] if 0 <= idx < len(source_steps) else ""
        if anchor not in target:
            out.append(Violation("R010", cid, "步骤 %s 锚点不在流程 %s 第 %s 步原文中: %s" % (item.get("no"), flow_id, item.get("no"), anchor)))
    if flow.get("name") and _text(flow.get("name")) not in _text(case.get("question")):
        out.append(Violation("R010", cid, "问题文本未包含流程名「%s」，适配器无法定位流程" % flow.get("name")))


def _check_conditional(case: Dict[str, Any], index: SopIndex, out: List[Violation]) -> None:
    cid = _text(case.get("case_id"))
    decision = case.get("decision") or {}
    sop_id, version_id = split_ref(case.get("sop_refs", [""])[0])
    version_id = version_id or index.current_version_id(sop_id)
    text = index.version_text(sop_id, version_id)
    if not decision:
        out.append(Violation("R011", cid, "条件分支用例缺少 decision 字段"))
        return
    conditions = [_text(c) for c in decision.get("condition_anchors") or [] if _text(c)]
    if not conditions:
        out.append(Violation("R011", cid, "decision.condition_anchors 为空"))
    for cond in conditions:
        if cond not in text:
            out.append(Violation("R011", cid, "条件锚点不在 SOP 原文中: " + cond))
    outcome = _text(decision.get("outcome_anchor"))
    if not outcome:
        out.append(Violation("R011", cid, "decision.outcome_anchor 为空"))
    elif outcome not in text:
        out.append(Violation("R011", cid, "结论锚点不在 SOP 原文中: " + outcome))
    if len(case.get("expected_points") or []) < 2:
        out.append(Violation("R011", cid, "条件分支用例至少需要 2 个期望点"))


def _check_version_diff(case: Dict[str, Any], index: SopIndex, out: List[Violation]) -> None:
    cid = _text(case.get("case_id"))
    sop_id, _ = split_ref(case.get("sop_refs", [""])[0])
    expected = _text(case.get("expected_version"))
    current = index.current_version_id(sop_id)
    if not expected:
        out.append(Violation("R012", cid, "版本差异用例缺少 expected_version"))
    elif expected != current:
        out.append(Violation("R012", cid, "expected_version=%s 不是当前版本 %s" % (expected, current)))
    if not index.superseded_version_ids(sop_id):
        out.append(Violation("R012", cid, "SOP %s 没有旧版本，不能作为版本差异用例" % sop_id))
    evidence = version_diff_evidence(case, index)
    if not evidence["ok"]:
        out.append(Violation("R012", cid, "forbidden_points 未写入旧版本内容（需同时包含旧版本号与旧版要点原文）"))
    if evidence["current_version"] and expected and evidence["current_version"] in _text(case.get("forbidden_points")):
        out.append(Violation("R012", cid, "forbidden_points 不应把当前版本写成禁用依据"))


def _check_markdown(index: SopIndex, repo_root: Path, out: List[Violation]) -> None:
    for sop_id in index.sop_ids():
        path = index.md_path(sop_id)
        if not path.exists():
            out.append(Violation("R015", sop_id, "缺少 SOP 上下文文件: " + path.name))
            continue
        actual = path.read_text(encoding="utf-8").strip()
        expected = index.render_md(sop_id).strip()
        if actual != expected:
            first = 0
            for i, (a, b) in enumerate(zip(actual.splitlines(), expected.splitlines()), 1):
                if a != b:
                    first = i
                    break
            out.append(Violation("R015", sop_id, "上下文文件与 index.json 渲染结果不一致，首个差异行: %d" % first))


def run_lint(suite: Dict[str, Any], cases: Sequence[Dict[str, Any]], index: SopIndex, repo_root: str | Path) -> List[Violation]:
    out: List[Violation] = []
    root = Path(repo_root)
    expected_total = int(suite.get("expected_total", 0))
    expected_dist = {k: int(v) for k, v in (suite.get("distribution") or {}).items()}

    if len(cases) != expected_total:
        out.append(Violation("R002", "-", "用例总数 %d，期望 %d" % (len(cases), expected_total)))

    counts = category_counts(cases)
    for row in distribution_table(counts, expected_dist):
        if not row["match"]:
            out.append(Violation("R003", "-", "%s 实际 %d 条，期望 %d 条" % (row["category"], row["actual"], row["expected"])))
    extra = set(counts) - set(CATEGORY_ORDER)
    for cat in sorted(extra):
        out.append(Violation("R003", "-", "出现未定义的分类: " + cat))

    seen: List[str] = []
    for pos, case in enumerate(cases, 1):
        cid = _text(case.get("case_id"))
        if not cid:
            out.append(Violation("R005", "-", "第 %d 条缺少 case_id" % case.get("__line__", pos)))
            continue
        if cid in seen:
            out.append(Violation("R004", cid, "case_id 重复"))
        seen.append(cid)
        if not CASE_ID_RE.match(cid):
            out.append(Violation("R004", cid, "case_id 不符合 SOPQA-NNN 格式"))
        elif int(cid.split("-")[1]) != pos:
            out.append(Violation("R004", cid, "case_id 序号与行序不一致（第 %d 条）" % pos))

        missing = [f for f in REQUIRED_FIELDS if not case.get(f)]
        if missing:
            out.append(Violation("R005", cid, "缺少必填字段: " + ",".join(missing)))
            continue

        refs = [_text(r) for r in case.get("sop_refs") or []]
        if not refs:
            out.append(Violation("R006", cid, "sop_refs 为空"))
            continue
        for ref in refs:
            if not REF_RE.match(ref):
                out.append(Violation("R006", cid, "sop_ref 格式应为 SOP-XXX-NNN@vX.Y: " + ref))
                continue
            sop_id, version_id = split_ref(ref)
            if index.get(sop_id) is None:
                out.append(Violation("R006", cid, "引用了不存在的 SOP: " + sop_id))
                continue
            if index.version(sop_id, version_id or "") is None:
                out.append(Violation("R006", cid, "引用了不存在的版本: " + ref))
                continue
            current = index.current_version_id(sop_id)
            if version_id != current:
                out.append(Violation("R007", cid, "引用版本 %s 不是当前版本 %s" % (version_id, current)))

        questions = _text(case.get("question"))
        purpose = _text(case.get("purpose"))
        if not (6 <= len(questions) <= 160):
            out.append(Violation("R013", cid, "问题长度 %d 超出 6..160" % len(questions)))
        if len(purpose) < 8:
            out.append(Violation("R013", cid, "purpose 过短（%d）" % len(purpose)))

        eps = case.get("expected_points") or []
        fps = case.get("forbidden_points") or []
        if not eps:
            out.append(Violation("R017", cid, "expected_points 为空"))
        if not fps:
            out.append(Violation("R017", cid, "forbidden_points 为空"))

        if refs and REF_RE.match(refs[0]):
            sop_id, version_id = split_ref(refs[0])
            version_id = version_id or index.current_version_id(sop_id)
            current_text = index.version_text(sop_id, version_id)
            frame_text = index.version_frame(sop_id, version_id) + "\n" + current_text
            for point in eps:
                for anchor in _anchors(point, "must_include_all") + _anchors(point, "must_include_any"):
                    if anchor not in frame_text:
                        out.append(Violation("R008", cid, "期望锚点不在当前版本原文中: " + anchor))
                if not _anchors(point, "must_include_all") and not _anchors(point, "must_include_any"):
                    out.append(Violation("R008", cid, "期望点 %s 没有锚点" % point.get("id")))
            for point in fps:
                anchors = _anchors(point, "forbidden_any")
                if not anchors:
                    out.append(Violation("R009", cid, "禁用点 %s 没有锚点" % point.get("id")))
                for anchor in anchors:
                    if anchor in current_text:
                        out.append(Violation("R009", cid, "禁用锚点出现在当前版本原文中，会误伤正确回答: " + anchor))

        category = _text(case.get("category"))
        if category == "multi_step":
            _check_multi_step(case, index, out)
        elif category == "conditional":
            _check_conditional(case, index, out)
        elif category == "version_diff":
            _check_version_diff(case, index, out)

        refs_text = " ".join(refs)
        needs_amount_policy = any(sop in refs_text for sop in INVOICE_REFS)
        if needs_amount_policy and not case.get("no_amount"):
            out.append(Violation("R014", cid, "开票与退款链路必须标注 no_amount=true"))

    _check_markdown(index, root, out)

    if _text(suite.get("cases_file")) and not (root / _text(suite.get("cases_file"))).exists():
        out.append(Violation("R016", "-", "suite.cases_file 指向的文件不存在"))
    as_of = _text(suite.get("as_of"))
    for case in cases:
        if _text(case.get("as_of")) != as_of:
            out.append(Violation("R016", _text(case.get("case_id")), "as_of 与 suite 不一致: " + _text(case.get("as_of"))))

    return out
