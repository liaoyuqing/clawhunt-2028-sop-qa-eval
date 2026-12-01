#!/usr/bin/env bash
# 与 run-checks.ps1 等价的 POSIX 版本；本工程在 Windows 上验证，脚本保持同步。
set -u
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
mkdir -p docs/checks reports

run() {
  local name="$1"; shift
  "$@" > "docs/checks/$name.log" 2>&1
  echo "[check] $name exit=$?"
}

run eval-lint python tools/eval-lint.py --suite suite.yaml --cases cases.jsonl
run eval-pii-scan python tools/eval-pii-scan.py --suite suite.yaml
run distribution python tools/case-stats.py --out docs/checks
run version-forbidden python tools/check-version-forbidden.py
run unit-tests python -m unittest discover -s tests -p "test_*.py" -v
run negative-control-lint python tools/eval-lint.py --suite suite.yaml --cases tests/fixtures/bad_cases.jsonl
run negative-control-pii python tools/eval-pii-scan.py --suite suite.yaml --roots tests/fixtures/bad_cases.jsonl --exclude nothing
run eval-run-echo-mock python tools/eval-run.py --adapter "python adapters/echo_mock.py" --label echo_mock --stamp 20261201T134000Z
run eval-run-echo-unsafe python tools/eval-run.py --adapter "python adapters/echo_unsafe.py" --label echo_unsafe --stamp 20261201T134200Z

echo "[note] POSIX 版本不写 exit-codes.json；ac-summary 需要 docs/checks/exit-codes.json，请在 Windows 上跑 run-checks.ps1 生成完整证据。"
