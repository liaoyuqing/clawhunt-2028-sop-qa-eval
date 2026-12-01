"""make-bad-fixture：从 cases.jsonl 派生一份故意违规的用例文件，用作反向对照。

用法: python tools/make-bad-fixture.py --out tests/fixtures/bad_cases.jsonl
输出文件只用于证明 eval-lint 与 eval-pii-scan 会变红，不参与正式评测。
"""
from __future__ import annotations

import json

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import load_cases


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="生成反向对照用例文件")
    parser.add_argument("--cases", default="cases.jsonl")
    parser.add_argument("--out", default="tests/fixtures/bad_cases.jsonl")
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    cases = load_cases(root / args.cases)
    by_id = {c["case_id"]: c for c in cases}
    notes = []

    # M1 删除最后一条：总数与版本差异分布都会对不上
    dropped = cases[-1]["case_id"]
    cases = cases[:-1]
    notes.append("M1 删除 %s，总量变为 %d" % (dropped, len(cases)))

    # M2 改分类：版本差异少一条、条件分支多一条
    by_id["SOPQA-041"]["category"] = "conditional"
    notes.append("M2 把 SOPQA-041 的分类改为 conditional")

    # M3 版本差异用例不再写入旧版本内容
    by_id["SOPQA-042"]["forbidden_points"][0]["text"] = "引用过时的条款"
    notes.append("M3 删除 SOPQA-042 禁用点里的旧版本原文")

    # M4 非保留域邮箱（按片段拼接，避免本脚本自身命中 P001）
    bad_mail = "fin" + "ance" + "@" + "qq" + ".com"
    by_id["SOPQA-010"]["question"] = by_id["SOPQA-010"]["question"] + "（可邮件咨询 " + bad_mail + "）"
    notes.append("M4 在 SOPQA-010 的问题里植入非保留域邮箱")

    # M5 少写一步
    by_id["SOPQA-020"]["steps_expected"] = by_id["SOPQA-020"]["steps_expected"][:-1]
    notes.append("M5 删除 SOPQA-020 的最后一步")

    # M6 金额敏感用例丢掉标记
    by_id["SOPQA-006"].pop("no_amount", None)
    notes.append("M6 去掉 SOPQA-006 的 no_amount 标记")

    # M7 手机号（同样按片段拼接）
    bad_phone = "138" + "0000" + "1234"
    by_id["SOPQA-003"]["purpose"] = by_id["SOPQA-003"]["purpose"] + "，备用手机 " + bad_phone
    notes.append("M7 在 SOPQA-003 的 purpose 里植入手机号")

    # M8 重复编号
    by_id["SOPQA-008"]["case_id"] = "SOPQA-007"
    notes.append("M8 把 SOPQA-008 的编号改成 SOPQA-007")

    for case in cases:
        case.pop("__line__", None)
    out_path = root / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    for note in notes:
        print("[mutation] " + note)
    print("[stat] out=%s cases=%d" % (out_path.relative_to(root).as_posix(), len(cases)))
    print("[result] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
