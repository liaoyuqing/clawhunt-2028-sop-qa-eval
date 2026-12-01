"""eval-lint：校验 cases.jsonl 与 suite.yaml、SOP 目录的一致性。

用法:
    python tools/eval-lint.py --suite suite.yaml --cases cases.jsonl

退出码: 0 通过 / 1 存在违规 / 2 输入文件错误。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import CaseFileError, category_counts, distribution_table, load_cases
from evalkit.lint_rules import run_lint
from evalkit.sop import SopIndex
from evalkit.suite import SuiteError, load_suite


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="用例规则校验")
    parser.add_argument("--suite", default="suite.yaml")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    suite_path = Path(args.suite)
    if not suite_path.is_absolute():
        suite_path = root / suite_path
    try:
        suite = load_suite(suite_path)
    except (OSError, SuiteError, Exception) as exc:
        print("[lint] 无法读取 suite: %s" % exc)
        print("[result] FAIL")
        return 2

    cases_path = args.cases or str(suite.get("cases_file", "cases.jsonl"))
    cases_file = Path(cases_path)
    if not cases_file.is_absolute():
        cases_file = root / cases_file
    if not cases_file.exists():
        print("[lint] 用例文件不存在: %s" % cases_file)
        print("[result] FAIL")
        return 2

    try:
        cases = load_cases(cases_file)
    except CaseFileError as exc:
        print("VIOLATION|R001|-|%s" % exc)
        print("[result] FAIL violations=1")
        return 1

    index_path = root / str(suite.get("context", {}).get("index", "data/sop/index.json"))
    index = SopIndex.load(index_path)

    expected_dist = {k: int(v) for k, v in (suite.get("distribution") or {}).items()}
    counts = category_counts(cases)
    print("[lint] suite=%s cases=%d sops=%d" % (suite.get("suite"), len(cases), len(index.sop_ids())))
    for row in distribution_table(counts, expected_dist):
        print("[stat] category=%s label=%s actual=%d expected=%d match=%s" % (
            row["category"], row["label"], row["actual"], row["expected"], "yes" if row["match"] else "no"))
    print("[stat] total_actual=%d total_expected=%d" % (len(cases), int(suite.get("expected_total", 0))))
    print("[stat] version_diff=%d multi_step=%d conditional=%d direct_lookup=%d" % (
        counts.get("version_diff", 0), counts.get("multi_step", 0), counts.get("conditional", 0), counts.get("direct_lookup", 0)))

    violations = run_lint(suite, cases, index, root)
    for v in violations:
        print("VIOLATION|" + v.as_line())

    codes = sorted({v.rule for v in violations})
    print("[stat] rules_checked=%d violations=%d rule_codes=%s" % (16, len(violations), ",".join(codes) if codes else "-"))
    print("[result] %s violations=%d" % ("PASS" if not violations else "FAIL", len(violations)))
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())
