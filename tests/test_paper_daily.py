import json
import pandas as pd
from pathlib import Path
P=Path("artifacts/current_us_selection_forward_v1")

def _paper(): return json.loads((P/"paper_portfolio.json").read_text())
def test_equity_reconciles():
    p=_paper(); assert abs(p["cash"]+p["market_value"]-p["total_equity"])<0.01
def test_cash_nonnegative(): assert _paper()["cash"]>=0
def test_no_leverage(): assert _paper()["market_value"]<=50000+1e-6
def test_positions_cap():
    p=_paper(); assert 1<=len(p["positions"])<=20
def test_single_weight_cap():
    p=_paper(); assert max(x["weight"] for x in p["positions"])<=0.0501
def test_sector_cap():
    p=_paper(); s={}
    for x in p["positions"]: s[x["industry"]]=s.get(x["industry"],0)+x["weight"]
    assert max(s.values())<=0.2501
def test_trades_match_positions():
    p=_paper(); assert len(p["trades"])>=len(p["positions"])
def test_unrealized_reconciles():
    p=_paper(); assert abs(sum(x["unrealized"] for x in p["positions"])-p["unrealized_pnl"])<0.02
def test_no_short():
    p=_paper(); assert all(x["shares"]>0 for x in p["positions"])
def test_account_isolated():
    p=json.loads((P/"paper_daily_account"/"account_id.json").read_text())
    assert p["account_id"]=="PAPER-DAILY-50000"
    assert "paper_daily_account" in p["path"]
def test_no_duplicate_orders():
    p=_paper(); keys=[(x.get("asof"),x.get("ticker"),x.get("side")) for x in p["trades"]]
    assert len(keys)==len(set(keys))
def test_today_buys():
    p=_paper(); assert p["today_buys"]==10 and p["today_sells"]==0
\n\ndef test_stale_no_sells():\n    p=_paper(); assert p['stale'] is True; assert p['today_sells']==0; assert not any(x.get('reason') in ('BELOW_MA50','OUT_OF_TOP30') for x in p['trades'])\ndef test_stale_account_unchanged():\n    p=_paper(); assert p['cash']>0 and len(p['positions'])==10 and p['realized_pnl']==0\n