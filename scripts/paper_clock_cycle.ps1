# Hourly paper-clock cycle for the forward-evidence window (paper only).
# Invoked by the OpenCode automation cron: Mon-Fri 09:30-15:30 IST.
# Idempotent: --resume restores clock_state.json; --cycles 1 bounds the run;
# --shadow-barrier-hv logs HIGH_VOLATILITY barrier shadow signals (never orders).
#
# NOTE: the paper service logs warnings to stderr; PowerShell's `2>&1` turns
# those into ErrorRecords, so EAP must be Continue while the child runs or the
# wrapper throws before the clock cycle finishes.
$ErrorActionPreference = 'Stop'
$repo = 'D:\Projects\QuantEdge-AI'
$env:PYTHONUSERBASE = 'D:\Environment\Python_Environment\userbase'
$env:PYTHONUTF8 = '1'
Set-Location $repo

$stamp = Get-Date -Format 'yyyyMMddTHHmmss'
$log = Join-Path $repo 'reports\paper_trading\clock_automation.log'

try {
    $ErrorActionPreference = 'Continue'
    $out = & py -3.12 -c "import sys; sys.path.insert(0,'src'); from quantedge.main import main; raise SystemExit(main(['paper','clock','--cycles','1','--resume','--interval-seconds','1','--shadow-barrier-hv']))" 2>&1
    $code = if ($null -eq $LASTEXITCODE) { -1 } else { $LASTEXITCODE }
    $ErrorActionPreference = 'Stop'
    $tail = @($out | ForEach-Object { "$_" }) | Select-Object -Last 8
    $lines = @("[$stamp] exit=$code") + $tail
}
catch {
    $code = -1
    $lines = @("[$stamp] exception: $_")
}

Add-Content -Path $log -Value $lines
exit $code
