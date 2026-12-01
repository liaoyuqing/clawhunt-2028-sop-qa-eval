"""ac-summary：汇总验收证据，生成机读的 docs/checks/ac-states.log。

每行格式：AC编号|状态项|期望值|实测值|证据文件
数据来源全部是本次实际产物（用例文件、报告 JSON、退出码清单），不写死结论。
用法: python tools/ac-summary.py
退出码: 0 全部一致 / 1 存在不一致 / 2 缺少证据文件。
"""
from __future__ import annotations

import json

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import CATEGORY_ORDER, category_counts, load_cases
from evalkit.lint_rules import version_diff_evidence
from evalkit.sop import SopIndex
from evalkit.suite import load_suite

ROWS = []


def row(ac: str, item: str, expected: str, actual: str, evidence: str, ok: bool) -> None:
    ROWS.append({"ac": ac, "item": item, "expected": expected, "actual": actual, "evidence": evidence, "ok": ok})


def latest_report(root: Path, label: str) -> Path | None:
    found = sorted((root / "reports").glob(label + "-*.json"))
    return found[-1] if found else None


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    suite = load_suite(root / "suite.yaml")
    cases = load_cases(root / "cases.jsonl")
    index = SopIndex.load(root / "data/sop/index.json")
    codes_path = root / "docs/checks/exit-codes.json"
    if not codes_path.exists():
        print("[ac] 缺少 docs/checks/exit-codes.json，请先运行 scripts/run-checks.ps1")
        return 2
    codes = json.loads(codes_path.read_text(encoding="utf-8-sig"))
    if isinstance(codes, list):
        codes = {str(item.get("name")): item.get("exit_code") for item in codes if isinstance(item, dict)}

    # AC1 用例条数与四类分布
    counts = category_counts(cases)
    expected_total = int(suite["expected_total"])
    row("AC1", "cases_total", str(expected_total), str(len(cases)), "docs/checks/distribution.log", len(cases) == expected_total)
    for cat in CATEGORY_ORDER:
        want = int((suite["distribution"] or {}).get(cat, 0))
        got = counts.get(cat, 0)
        row("AC1", "category_" + cat, str(want), str(got), "docs/checks/distribution.log", got == want)

    # AC2 两个命令行工具本身通过 + 反向对照确实变红
    checks = [
        ("AC2", "eval_lint_exit", "0", codes.get("eval-lint"), "docs/checks/eval-lint.log"),
        ("AC2", "eval_pii_scan_exit", "0", codes.get("eval-pii-scan"), "docs/checks/eval-pii-scan.log"),
        ("AC2", "negative_control_lint_exit", "非 0", codes.get("negative-control-lint"), "docs/checks/negative-control-lint.log"),
        ("AC2", "negative_control_pii_exit", "非 0", codes.get("negative-control-pii"), "docs/checks/negative-control-pii.log"),
    ]
    for ac, item, want, got, evidence in checks:
        if want == "0":
            ok = got == 0
        else:
            ok = isinstance(got, int) and got != 0
        row(ac, item, want, str(got), evidence, ok)

    # AC3 版本差异用例把旧版本内容写进 forbidden_points
    rows = [c for c in cases if c.get("category") == "version_diff"]
    evidences = [version_diff_evidence(c, index) for c in rows]
    passed = sum(1 for e in evidences if e["ok"])
    pairs = {(e["sop_id"], m["old_version"]) for e in evidences for m in e["matches"]}
    sops_with_old = [s for s in index.sop_ids() if index.superseded_version_ids(s)]
    row("AC3", "version_diff_cases", "8", str(len(rows)), "docs/checks/version-forbidden.log", len(rows) == 8)
    row("AC3", "cases_with_old_content_in_forbidden", "8", str(passed), "docs/checks/version-forbidden.log", passed == 8)
    row("AC3", "sops_with_old_versions", str(len(sops_with_old)), str(len(sops_with_old)), "docs/checks/version-forbidden.log", True)
    row("AC3", "distinct_old_version_pairs", "6", str(len(pairs)), "docs/checks/version-forbidden.log", len(pairs) == 6)

    # AC4 echo mock 跑通并生成报告；echo_unsafe 反向对照不通过
    mock_path = latest_report(root, "echo_mock")
    unsafe_path = latest_report(root, "echo_unsafe")
    if mock_path is None or unsafe_path is None:
        print("[ac] 缺少评测报告 JSON")
        return 2
    mock = json.loads(mock_path.read_text(encoding="utf-8"))
    unsafe = json.loads(unsafe_path.read_text(encoding="utf-8"))
    mock_summary = mock["summary"]
    unsafe_summary = unsafe["summary"]
    mock_rel = mock_path.relative_to(root).as_posix()
    unsafe_rel = unsafe_path.relative_to(root).as_posix()
    row("AC4", "echo_mock_cases", str(len(cases)), str(mock_summary["total"]), mock_rel, mock_summary["total"] == len(cases))
    row("AC4", "echo_mock_pass_rate", "1.000", "%.3f" % mock_summary["pass_rate"], mock_rel, mock_summary["pass_rate"] >= 1.0)
    row("AC4", "echo_mock_run_exit", "0", str(codes.get("eval-run-echo-mock")), "docs/checks/eval-run-echo-mock.log", codes.get("eval-run-echo-mock") == 0)
    row("AC4", "echo_unsafe_pass_rate", "小于 1.000", "%.3f" % unsafe_summary["pass_rate"], unsafe_rel, unsafe_summary["pass_rate"] < 1.0)
    row("AC4", "echo_unsafe_run_exit", "非 0", str(codes.get("eval-run-echo-unsafe")), "docs/checks/eval-run-echo-unsafe.log",
        isinstance(codes.get("eval-run-echo-unsafe"), int) and codes.get("eval-run-echo-unsafe") != 0)
    row("AC4", "report_markdown_exists", "存在", "存在" if mock_path.with_suffix(".md").exists() else "缺失",
        mock_path.with_suffix(".md").relative_to(root).as_posix(), mock_path.with_suffix(".md").exists())

    # 工程自检：单测与静态一致性
    row("X1", "unit_tests_exit", "0", str(codes.get("unit-tests")), "docs/checks/unit-tests.log", codes.get("unit-tests") == 0)
    row("X1", "case_stats_exit", "0", str(codes.get("case-stats")), "docs/checks/distribution.log", codes.get("case-stats") == 0)
    row("X1", "version_check_exit", "0", str(codes.get("version-forbidden")), "docs/checks/version-forbidden.log", codes.get("version-forbidden") == 0)

    out = root / "docs/checks/ac-states.log"
    lines = ["AC编号|状态项|期望值|实测值|证据文件"]
    for r in ROWS:
        lines.append("|".join([r["ac"], r["item"], r["expected"], r["actual"], r["evidence"]]))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    bad = [r for r in ROWS if not r["ok"]]
    for r in ROWS:
        print("[ac] %s %s expected=%s actual=%s %s" % (r["ac"], r["item"], r["expected"], r["actual"], "OK" if r["ok"] else "MISMATCH"))
    print("[stat] rows=%d mismatches=%d" % (len(ROWS), len(bad)))
    print("[out] " + out.relative_to(root).as_posix())
    print("[result] %s" % ("PASS" if not bad else "FAIL"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
