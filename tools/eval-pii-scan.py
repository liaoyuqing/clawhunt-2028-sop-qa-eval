"""eval-pii-scan：扫描评测集与工程文本中的个人信息、真实机构名与禁用串。

用法:
    python tools/eval-pii-scan.py --suite suite.yaml
    python tools/eval-pii-scan.py --roots cases.jsonl data --exclude tests/fixtures

退出码: 0 无命中 / 1 存在命中 / 2 输入错误。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.pii import scan_paths
from evalkit.policy import Policy
from evalkit.suite import SuiteError, load_suite


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="个人信息与禁用串扫描")
    parser.add_argument("--suite", default="suite.yaml")
    parser.add_argument("--policy", default=None)
    parser.add_argument("--roots", nargs="*", default=None)
    parser.add_argument("--exclude", nargs="*", default=None)
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    pii_policy = {}
    if args.suite:
        suite_path = Path(args.suite)
        if not suite_path.is_absolute():
            suite_path = root / suite_path
        if suite_path.exists():
            try:
                suite = load_suite(suite_path)
            except SuiteError as exc:
                print("[pii] suite 读取失败: %s" % exc)
                print("[result] FAIL")
                return 2
            pii_policy = suite.get("pii_policy") or {}

    policy_path = args.policy or pii_policy.get("denylist") or "data/policy/denylist.json"
    policy_file = Path(policy_path)
    if not policy_file.is_absolute():
        policy_file = root / policy_file
    if not policy_file.exists():
        print("[pii] 策略文件不存在: %s" % policy_file)
        print("[result] FAIL")
        return 2
    policy = Policy.load(policy_file)

    roots = args.roots if args.roots else (pii_policy.get("scan_roots") or ["cases.jsonl"])
    exclude = args.exclude if args.exclude is not None else (pii_policy.get("exclude") or [])

    findings, scanned = scan_paths(root, roots, exclude, policy)
    print("[pii] policy=%s" % policy_file.relative_to(root).as_posix())
    print("[pii] roots=%s exclude=%s" % (",".join(roots), ",".join(exclude) if exclude else "-"))
    for path in scanned:
        print("[scan] " + path)
    for item in findings:
        print("FINDING|" + item.as_line())
    print("[stat] files_scanned=%d findings=%d banned_patterns=%d" % (
        len(scanned), len(findings), len(policy.banned_patterns)))
    print("[result] %s findings=%d" % ("PASS" if not findings else "FAIL", len(findings)))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
