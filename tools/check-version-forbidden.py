"""check-version-forbidden：字段级检查 8 条版本差异用例是否把旧版本内容写进 forbidden_points。

用法: python tools/check-version-forbidden.py --cases cases.jsonl --index data/sop/index.json
退出码: 0 全部通过 / 1 存在缺口 / 2 输入错误。
"""
from __future__ import annotations

import json

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import load_cases
from evalkit.lint_rules import version_diff_evidence
from evalkit.sop import SopIndex


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="版本差异用例的旧版本内容检查")
    parser.add_argument("--cases", default="cases.jsonl")
    parser.add_argument("--index", default="data/sop/index.json")
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    index = SopIndex.load(root / args.index if not Path(args.index).is_absolute() else args.index)
    cases = load_cases(root / args.cases if not Path(args.cases).is_absolute() else args.cases)
    rows = [c for c in cases if c.get("category") == "version_diff"]

    print("[check] version_diff_cases=%d sops=%d" % (len(rows), len(index.sop_ids())))
    failed = 0
    covered_sops = set()
    covered_old = set()
    for case in rows:
        evidence = version_diff_evidence(case, index)
        if evidence["ok"]:
            covered_sops.add(evidence["sop_id"])
            for m in evidence["matches"]:
                covered_old.add((evidence["sop_id"], m["old_version"]))
            for m in evidence["matches"]:
                print("CASE|%s|version_diff|%s|current=%s|old=%s|fp=%s|claim=%s|status=PASS" % (
                    evidence["case_id"], evidence["sop_id"], evidence["current_version"],
                    m["old_version"], m["fp_id"], m["claim"]))
        else:
            failed += 1
            print("CASE|%s|version_diff|%s|current=%s|old=%s|fp=-|claim=-|status=FAIL" % (
                evidence["case_id"], evidence["sop_id"], evidence["current_version"],
                ",".join(evidence["old_versions"]) or "-"))

    print("[stat] cases=%d passed=%d failed=%d" % (len(rows), len(rows) - failed, failed))
    print("[stat] sops_with_old_versions=%d covered=%d pairs=%d" % (
        len({s for s in index.sop_ids() if index.superseded_version_ids(s)}), len(covered_sops), len(covered_old)))
    print("[result] %s" % ("PASS" if failed == 0 else "FAIL"))
    if len(rows) != 8:
        print("[result] FAIL 版本差异用例应为 8 条，实际 %d 条" % len(rows))
        return 1
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
