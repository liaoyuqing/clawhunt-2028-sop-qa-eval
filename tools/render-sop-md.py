"""render-sop-md：把 data/sop/index.json 渲染为每个 SOP 的 Markdown 上下文文件。

用法: python tools/render-sop-md.py [--check]
--check 只比对不写盘，存在差异时退出码 1（eval-lint 的 R015 用的是同一套渲染函数）。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.sop import SopIndex


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="渲染 SOP 上下文文件")
    parser.add_argument("--index", default="data/sop/index.json")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    index = SopIndex.load(root / args.index)
    changed = 0
    for sop_id in index.sop_ids():
        path = index.md_path(sop_id)
        want = index.render_md(sop_id)
        if path.exists() and path.read_text(encoding="utf-8") == want:
            print("[keep] %s" % path.relative_to(root).as_posix())
            continue
        changed += 1
        if args.check:
            print("[diff] %s" % path.relative_to(root).as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(want, encoding="utf-8")
            print("[write] %s" % path.relative_to(root).as_posix())
    print("[stat] sops=%d changed=%d" % (len(index.sop_ids()), changed))
    print("[result] %s" % ("PASS" if args.check is False or changed == 0 else "FAIL"))
    return 0 if (args.check is False or changed == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
