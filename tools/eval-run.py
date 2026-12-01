"""eval-run：把评测请求喂给适配器，按规则判定并生成报告。

用法:
    python tools/eval-run.py --adapter "python adapters/echo_mock.py" --label echo_mock
    python tools/eval-run.py --adapter "python adapters/echo_unsafe.py" --label echo_unsafe

退出码: 0 通过率达到阈值 / 2 未达阈值 / 3 适配器异常。
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from datetime import datetime, timezone

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from evalkit.cases import load_cases
from evalkit.report import build_document, to_markdown
from evalkit.scoring import aggregate, score_case
from evalkit.sop import SopIndex
from evalkit.suite import load_suite


def build_command(spec: str):
    parts = shlex.split(spec, posix=False)
    parts = [p.strip('"') for p in parts]
    if parts and parts[0].lower() in ("python", "python3", "py"):
        parts[0] = sys.executable
    return parts


def build_requests(cases, index):
    requests = []
    for case in cases:
        requests.append({
            "case_id": case["case_id"],
            "question": case["question"],
            "as_of": case["as_of"],
            "context": index.context_for(case["sop_refs"]),
        })
    return requests


def parse_answers(stdout: str):
    answers = {}
    bad_lines = 0
    for line in stdout.splitlines():
        text = line.strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            bad_lines += 1
            continue
        if isinstance(obj, dict) and obj.get("case_id"):
            answers[str(obj["case_id"])] = obj
        else:
            bad_lines += 1
    return answers, bad_lines


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="运行评测集并生成报告")
    parser.add_argument("--suite", default="suite.yaml")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--adapter", required=False, default="python adapters/echo_mock.py")
    parser.add_argument("--label", default="echo_mock")
    parser.add_argument("--out", default="reports")
    parser.add_argument("--threshold", type=float, default=1.0)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--stamp", default=None)
    parser.add_argument("--repo-root", default=str(ROOT))
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    suite_path = Path(args.suite)
    if not suite_path.is_absolute():
        suite_path = root / suite_path
    suite = load_suite(suite_path)
    cases_path = Path(args.cases or str(suite.get("cases_file", "cases.jsonl")))
    if not cases_path.is_absolute():
        cases_path = root / cases_path
    cases = load_cases(cases_path)
    index = SopIndex.load(root / str(suite.get("context", {}).get("index", "data/sop/index.json")))

    requests = build_requests(cases, index)
    payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n"
    command = build_command(args.adapter)
    print("[run] suite=%s label=%s cases=%d threshold=%.3f" % (suite.get("suite"), args.label, len(cases), args.threshold))
    print("[adapter] cmd=%s" % args.adapter)

    started = datetime.now(timezone.utc)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            command,
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=args.timeout,
            cwd=str(root),
            env=env,
        )
    except subprocess.TimeoutExpired:
        print("[adapter] exit=timeout")
        return 3
    except OSError as exc:
        print("[adapter] 启动失败: %s" % exc)
        return 3
    finished = datetime.now(timezone.utc)
    print("[adapter] exit=%d stdout_bytes=%d stderr_lines=%d" % (proc.returncode, len(proc.stdout), len(proc.stderr.splitlines())))
    if proc.returncode != 0:
        for line in proc.stderr.splitlines()[:10]:
            print("[adapter:stderr] " + line)

    answers, bad_lines = parse_answers(proc.stdout)
    print("[adapter] answers=%d unparsed_lines=%d" % (len(answers), bad_lines))

    results = []
    for case in cases:
        cid = str(case["case_id"])
        answer = answers.get(cid)
        if answer is None:
            results.append({
                "case_id": cid,
                "category": case["category"],
                "passed": False,
                "failed_checks": ["shape"],
                "checks": [{"check": "shape", "ok": False, "detail": "适配器未返回该用例的答案"}],
            })
            continue
        results.append(score_case(case, answer, index))

    summary = aggregate(results)
    stamp = args.stamp or started.strftime("%Y%m%dT%H%M%SZ")
    meta = {
        "suite": suite.get("suite"),
        "label": args.label,
        "adapter": args.adapter,
        "adapter_exit": proc.returncode,
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finished_at": finished.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "threshold": args.threshold,
        "cases_file": cases_path.name,
        "as_of": suite.get("as_of"),
    }
    doc = build_document(meta, results)

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = root / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / ("%s-%s.json" % (args.label, stamp))
    md_path = out_dir / ("%s-%s.md" % (args.label, stamp))
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(to_markdown(doc), encoding="utf-8")

    print("[result] passed=%d failed=%d total=%d pass_rate=%.3f" % (
        summary["passed"], summary["failed"], summary["total"], summary["pass_rate"]))
    for cat in ["direct_lookup", "multi_step", "conditional", "version_diff"]:
        bucket = summary["by_category"].get(cat)
        if not bucket:
            continue
        print("[category] %s passed=%d failed=%d total=%d" % (cat, bucket["passed"], bucket["failed"], bucket["total"]))
    print("[report] %s" % json_path.relative_to(root).as_posix())
    print("[report] %s" % md_path.relative_to(root).as_posix())
    ok = summary["pass_rate"] >= args.threshold and proc.returncode == 0
    print("[verdict] %s threshold=%.3f actual=%.3f" % ("PASS" if ok else "FAIL", args.threshold, summary["pass_rate"]))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
