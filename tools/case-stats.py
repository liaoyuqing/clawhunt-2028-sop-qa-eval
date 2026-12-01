"""case-stats：输出用例分布统计表（Markdown + JSON + 终端表格）。

用法: python tools/case-stats.py --out docs/checks
退出码: 0 分布与 suite.yaml 一致 / 1 不一致 / 2 输入错误。
"""
from __future__ import annotations

import json

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import CATEGORY_LABEL, category_counts, distribution_table, load_cases, summarize
from evalkit.sop import SopIndex
from evalkit.suite import load_suite


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="用例分布统计")
    parser.add_argument("--suite", default="suite.yaml")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--out", default="docs/checks")
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    suite = load_suite(root / args.suite)
    cases_path = Path(args.cases or str(suite.get("cases_file", "cases.jsonl")))
    if not cases_path.is_absolute():
        cases_path = root / cases_path
    cases = load_cases(cases_path)
    index = SopIndex.load(root / str(suite.get("context", {}).get("index", "data/sop/index.json")))

    expected = {k: int(v) for k, v in (suite.get("distribution") or {}).items()}
    counts = category_counts(cases)
    table = distribution_table(counts, expected)
    stats = summarize(cases, index)

    lines = []
    lines.append("# 用例分布统计 · " + str(suite.get("suite")))
    lines.append("")
    lines.append("生成命令：`python tools/case-stats.py --out docs/checks`")
    lines.append("")
    lines.append("| 分类 | 说明 | 期望条数 | 实际条数 | 一致 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for row in table:
        lines.append("| %s | %s | %d | %d | %s |" % (
            row["category"], row["label"], row["expected"], row["actual"], "是" if row["match"] else "否"))
    lines.append("| 合计 | - | %d | %d | %s |" % (
        sum(r["expected"] for r in table), sum(r["actual"] for r in table),
        "是" if all(r["match"] for r in table) else "否"))
    lines.append("")
    lines.append("## 覆盖情况")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("| --- | --- |")
    lines.append("| SOP 目录条数 | %d |" % (stats["sop_count"] or 0))
    lines.append("| 版本差异用例所在 SOP | %s |" % "、".join(stats["version_diff_sops"]))
    lines.append("| 多步骤用例的步骤总数 | %d |" % stats["multi_step_steps"])
    lines.append("| 条件分支用例（含 decision） | %d |" % stats["conditional_with_decision"])
    lines.append("| 金额敏感用例（no_amount） | %d |" % stats["no_amount_cases"])
    lines.append("| 期望点总数 | %d |" % stats["expected_points"])
    lines.append("| 禁用点总数 | %d |" % stats["forbidden_points"])
    lines.append("| 目录基准日 | %s |" % stats["as_of"])
    lines.append("")
    lines.append("## 各 SOP 被引用次数")
    lines.append("")
    lines.append("| SOP | 标题 | 用例数 |")
    lines.append("| --- | --- | --- |")
    for sop_id, used in stats["by_sop"].items():
        lines.append("| %s | %s | %d |" % (sop_id, index.title(sop_id), used))
    lines.append("")

    print("[stat] total=%d" % stats["total"])
    for row in table:
        print("[stat] category=%s actual=%d expected=%d match=%s" % (
            row["category"], row["actual"], row["expected"], "yes" if row["match"] else "no"))
    for key in ["sop_count", "multi_step_steps", "conditional_with_decision", "no_amount_cases", "expected_points", "forbidden_points"]:
        print("[stat] %s=%s" % (key, stats[key]))

    out_dir = root / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "distribution.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "distribution.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[out] " + (out_dir / "distribution.md").relative_to(root).as_posix())
    print("[out] " + (out_dir / "distribution.json").relative_to(root).as_posix())

    ok = all(r["match"] for r in table)
    print("[result] %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
