# 一键复跑全部检查并落盘证据（Windows PowerShell 5.1 与 PowerShell 7 均可）。
# 用法: powershell -NoProfile -File scripts/run-checks.ps1  或  pwsh -File scripts/run-checks.ps1
# 退出码: 0 全部符合预期 / 1 有检查不符合预期。
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
New-Item -ItemType Directory -Force -Path "docs/checks" | Out-Null
New-Item -ItemType Directory -Force -Path "reports" | Out-Null

function Invoke-Check {
    param([string]$Name, [string]$Command)
    $log = "docs/checks/$Name.log"
    cmd /c "$Command > $log 2>&1" | Out-Null
    $code = $LASTEXITCODE
    Write-Host ("[check] {0} exit={1} log={2}" -f $Name, $code, $log)
    return $code
}

$codes = [ordered]@{}
$codes["eval-lint"] = Invoke-Check "eval-lint" "python tools/eval-lint.py --suite suite.yaml --cases cases.jsonl"
$codes["eval-pii-scan"] = Invoke-Check "eval-pii-scan" "python tools/eval-pii-scan.py --suite suite.yaml"
$codes["case-stats"] = Invoke-Check "distribution" "python tools/case-stats.py --out docs/checks"
$codes["version-forbidden"] = Invoke-Check "version-forbidden" "python tools/check-version-forbidden.py"
$codes["unit-tests"] = Invoke-Check "unit-tests" "python -m unittest discover -s tests -p test_*.py -v"
$codes["negative-control-lint"] = Invoke-Check "negative-control-lint" "python tools/eval-lint.py --suite suite.yaml --cases tests/fixtures/bad_cases.jsonl"
$codes["negative-control-pii"] = Invoke-Check "negative-control-pii" "python tools/eval-pii-scan.py --suite suite.yaml --roots tests/fixtures/bad_cases.jsonl --exclude nothing"
$codes["eval-run-echo-mock"] = Invoke-Check "eval-run-echo-mock" 'python tools/eval-run.py --adapter "python adapters/echo_mock.py" --label echo_mock --stamp 20261201T134000Z'
$codes["eval-run-echo-unsafe"] = Invoke-Check "eval-run-echo-unsafe" 'python tools/eval-run.py --adapter "python adapters/echo_unsafe.py" --label echo_unsafe --stamp 20261201T134200Z'

$json = $codes.GetEnumerator() | ForEach-Object { [PSCustomObject]@{ name = $_.Key; exit_code = $_.Value } } | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $Root "docs/checks/exit-codes.json"), $json, (New-Object System.Text.UTF8Encoding($false)))

python tools/ac-summary.py
$ac = $LASTEXITCODE

$expected = [ordered]@{
    "eval-lint" = 0
    "eval-pii-scan" = 0
    "case-stats" = 0
    "version-forbidden" = 0
    "unit-tests" = 0
    "negative-control-lint" = 1
    "negative-control-pii" = 1
    "eval-run-echo-mock" = 0
    "eval-run-echo-unsafe" = 2
}
$bad = 0
foreach ($key in $expected.Keys) {
    $want = $expected[$key]
    $got = $codes[$key]
    if ($got -ne $want) {
        Write-Host ("[mismatch] {0} expected={1} actual={2}" -f $key, $want, $got)
        $bad++
    }
}
Write-Host ("[summary] checks={0} mismatches={1} ac_summary_exit={2}" -f $codes.Count, $bad, $ac)
if ($bad -eq 0 -and $ac -eq 0) { Write-Host "[result] PASS"; exit 0 }
Write-Host "[result] FAIL"
exit 1
