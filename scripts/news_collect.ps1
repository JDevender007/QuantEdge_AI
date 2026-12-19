# Forward news collection for the P7 corpus (scheduled, append-only).
# Invoked by the OpenCode automation cron on weekday mornings/evenings IST.
# NSE announcements, RSS feeds and Yahoo per-symbol news are deduped by the
# NewsStore, so repeated runs only add new articles.
$ErrorActionPreference = 'Stop'
$repo = 'D:\Projects\QuantEdge-AI'
$env:PYTHONUSERBASE = 'D:\Environment\Python_Environment\userbase'
$env:PYTHONUTF8 = '1'
Set-Location $repo

$stamp = Get-Date -Format 'yyyyMMddTHHmmss'
$log = Join-Path $repo 'reports\news_collect.log'

try {
    $ErrorActionPreference = 'Continue'
    $out = & py -3.12 -m quantedge news collect --scorer lexicon 2>&1
    $code = if ($null -eq $LASTEXITCODE) { -1 } else { $LASTEXITCODE }
    $ErrorActionPreference = 'Stop'
    $tail = @($out | ForEach-Object { "$_" }) | Select-Object -Last 6
    $lines = @("[$stamp] exit=$code") + $tail
}
catch {
    $code = -1
    $lines = @("[$stamp] exception: $_")
}

Add-Content -Path $log -Value $lines
exit $code
