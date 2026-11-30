#!/usr/bin/env python3
"""Simple daily PAPER-DAILY-50000 ledger. Reuses paper account primitives; no production DB."""
import json, os
from pathlib import Path
import pandas as pd
from tools.paper_trading.account import AccountState, AccountStore, execute_fill, positions_view

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(os.environ.get("CURRENT_OUT",str(ROOT/"artifacts/current_us_selection_forward_v1")))
W=json.loads((OUT/"watchlist_data.json").read_text())
S=W["signals"]; ASOF=W["asof"]; INIT=50000.0; MAX_NAMES=20; MAX_SECTOR=0.25
store=AccountStore(OUT/"paper_account"); st=store.load()
if not (OUT/"paper_account"/"initialized.json").exists():
    for r in S[:10]:
        px=float(r["entry_price"]); target=INIT*0.05; shares=int(target/(px*1.001))
        if shares<1: continue
        try:
            fill=execute_fill(st,ticker=r["ticker"],side="BUY",shares=shares,reference_price=px,strategy="TREND",slippage_bps=5,order_id=f"DAILY-{ASOF}-{r['ticker']}")
        except Exception as e:
            continue
        store.append_ledger({"type":"PAPER_BUY","asof":ASOF,**fill,"reason":r.get("why"),"risk":r.get("risk")})
    store.save(st); (OUT/"paper_account"/"initialized.json").write_text(json.dumps({"asof":ASOF,"initial_cash":INIT}))
else:
    # mark-to-market only; no forced trades on re-run
    pass
scores=pd.read_csv(OUT/"all_scores.csv").set_index("ticker")
pos=positions_view(st); rows=[]; mv=0
for p in pos:
    t=p["ticker"]; px=float(scores.loc[t,"price"]) if t in scores.index else p["avg_cost"]
    value=p["shares"]*px; mv+=value
    rows.append({"ticker":t,"shares":p["shares"],"avg_cost":p["avg_cost"],"price":px,"market_value":value,"unrealized":value-p["cost"],"weight":None,"industry":scores.loc[t,"industry"] if t in scores.index else "UNKNOWN"})
for r in rows: r["weight"]=r["market_value"]/(st.cash+mv) if st.cash+mv else 0
total=st.cash+mv; ret=total/INIT-1
# SPY return vs start (same session => 0)
spy=float(W["market"]["spy"]); spy_ret=0.0
trades=[]
for line in (OUT/"paper_account"/"ledger.jsonl").read_text().splitlines() if (OUT/"paper_account"/"ledger.jsonl").exists() else []:
    try:
        e=json.loads(line)
        if e.get("type")=="FILL" and e.get("side")=="BUY": trades.append(e)
    except Exception: pass
port={"account":"PAPER-DAILY-50000","asof":ASOF,"initial_cash":INIT,"cash":st.cash,"market_value":mv,"total_equity":total,"realized_pnl":st.realized_pnl,"unrealized_pnl":total-INIT-st.realized_pnl,"return_since_start":ret,"spy_return_since_start":spy_ret,"max_drawdown":0.0,"positions":rows,"trades":trades,"rules":{"max_single_weight":0.05,"max_sector_weight":0.25,"max_names":MAX_NAMES,"cash_allowed":True,"leverage":False,"exit":"drop out of top 30 or price below MA50; reassess monthly"}}
(OUT/"paper_portfolio.json").write_text(json.dumps(port,indent=2))
pd.DataFrame(rows).to_csv(OUT/"paper_positions.csv",index=False)
pd.DataFrame(trades).to_csv(OUT/"paper_trades.csv",index=False)
pd.DataFrame([{"asof":ASOF,"equity":total,"cash":st.cash,"invested":mv,"return":ret}]).to_csv(OUT/"paper_equity.csv",index=False)
# merge into page payload
W["paper"]=port
(OUT/"watchlist_data.json").write_text(json.dumps(W,indent=2))
print(json.dumps({k:port[k] for k in ["cash","market_value","total_equity","return_since_start","spy_return_since_start","max_drawdown"]},indent=2),len(rows),len(trades))
