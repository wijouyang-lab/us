<#
.SYNOPSIS
  One-click 3-second local Morning Health Check for US Quant System (US-50000-001).
  Checks latest GitHub Actions runs (via proxy 127.0.0.1:57777), CSV-vs-Alpaca reconciliation,
  current regime + 5-factor thermometer, open positions, and 18-strategy YTD top standings.
#>
param(
    [string]$Proxy = "http://127.0.0.1:57777",
    [switch]$SkipGitHub
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PyExe = Join-Path (Split-Path -Parent $RepoRoot) ".venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) { $PyExe = "python" }

Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host "  US QUANT MORNING HEALTH CHECK  |  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

Push-Location $RepoRoot
try {
    if (-not $SkipGitHub) {
        Write-Host "`n[1/4] GitHub Actions Latest Runs (via $Proxy)" -ForegroundColor Yellow
        $env:HTTP_PROXY = $Proxy
        $env:HTTPS_PROXY = $Proxy
        foreach ($wf in @("scan.yml", "alpaca-paper.yml", "review.yml")) {
            $line = gh run list --workflow $wf --limit 1 2>$null
            if ($line) {
                Write-Host ("  {0,-18} -> {1}" -f $wf, $line)
            } else {
                Write-Host ("  {0,-18} -> (unable to query; check gh auth / proxy)" -f $wf) -ForegroundColor DarkGray
            }
        }
    }

    Write-Host "`n[2/4] CSV Theoretical Ledger vs Alpaca Paper Reconciliation" -ForegroundColor Yellow
    & $PyExe scripts/reconcile_audit.py --summary

    Write-Host "`n[3/4] Live X15_APEX Regime, 5-Factor Thermometer & Positions" -ForegroundColor Yellow
    @'
import json
d = json.load(open("dashboard/data/mom_stop12_5.json", encoding="utf-8"))
p = d.get("portfolio", {})
sig = d.get("signals", {})
th = sig.get("thermometer", {})
print(f"  Regime      : {d.get('regime')}  |  Equity: ${p.get('equity')}  |  Cash: ${p.get('cash')}")
print(f"  Thermometer : {th.get('score_100')}/100 ({th.get('gear')})  |  ImpliedCorr: {th.get('implied_corr_10d')} (gate={th.get('corr_gate_active')})")
pos = p.get("positions", [])
if pos:
    for x in pos:
        print(f"  Position    : {x['ticker']:<6} {x['shares']:>8.2f} sh @ ${x['entry_price']:.2f} -> ${x['last_price']:.2f}  ({x['weight_pct']:.1f}%, PnL ${x['unrealized_pnl']:+.2f})")
else:
    print("  Position    : (0 open positions)")
pend = [o for o in p.get("pending_orders", []) if o.get("status") == "PENDING_NEXT_OPEN"]
print(f"  Pending     : {len(pend)} active next-open order(s)")
'@ | & $PyExe -

    Write-Host "`n[4/4] 18-Strategy Shadow Race YTD Top Standings" -ForegroundColor Yellow
    @'
import json
r = json.load(open("dashboard/data/x11_shadow_race.json", encoding="utf-8"))
spy = r.get("spy_benchmark", {})
print(f"  As of {r.get('asof_date')}  |  SPY Benchmark: {spy.get('ytd_return_pct'):+.2f}% (MDD {spy.get('ytd_mdd_pct')}%)")
for s in r.get("strategies", [])[:6]:
    print(f"  {s['id']:<16} : YTD {s['ytd_return_pct']:>+6.2f}%  |  Sharpe {s['ytd_sharpe']:>5.3f}  |  MDD {s['ytd_mdd_pct']:>6.2f}%")
'@ | & $PyExe -
}
finally {
    Pop-Location
}
Write-Host "`nDone. Live Dashboard: https://wijouyang-lab.github.io/us/" -ForegroundColor Green
