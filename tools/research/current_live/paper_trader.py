#!/usr/bin/env python3
"""PAPER-DAILY-50000 daily execution. Separate account path/ID; no production DB."""
import json, os, math
from pathlib import Path
import pandas as pd
from tools.paper_trading.account import AccountState, AccountStore, execute_fill, positions_view

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(os.environ.get("CURRENT_OUT",str(ROOT/"artifacts/current_us_selection_forward_v1")))
W=json.loads((OUT/"watchlist_data.json").read_text()); S=W["signals"]; ASOF=W["asof"]; INIT=50000.0
scores=pd.read_csv(OUT/"all_scores.csv").set_index("ticker")
spy=float(W["market"]["spy"]); expected=W["coverage"].get("spy_last",ASOF)
status_path=ROOT/"data/research/current_live_v1/data_status.json"
if status_path.exists():
    ds=json.loads(status_path.read_text()); expected=ds.get("spy_latest",expected); stale=(ASOF!=expected) or ds.get("status")!="OK"
else:
    stale = ASOF != expected
pilot_path=ROOT/"data/research/current_live_v1/pilot_status.json"
if pilot_path.exists():
    ps=json.loads(pilot_path.read_text()); expected=ps.get("spy_latest",expected); stale=(ASOF!=expected) or ps.get("status")!="OK"
state_dir=OUT/"paper_daily_account"; store=AccountStore(state_dir); st=store.load()
st.account_id="PAPER-DAILY-50000"; st.account_type="PAPER"; st.real_trading=False
st.initial_cash=INIT
ledger=[]
if (state_dir/"ledger.jsonl").exists():
    for line in (state_dir/"ledger.jsonl").read_text().splitlines():
        try: ledger.append(json.loads(line))
        except Exception: pass
done={(x.get("asof"),x.get("ticker"),x.get("side")) for x in ledger if x.get("type")=="FILL"}
def px(t):
    return float(scores.loc[t,"price"]) if t in scores.index else None
def industry(t):
    return str(scores.loc[t,"industry"]) if t in scores.index and pd.notna(scores.loc[t,"industry"]) else "UNKNOWN"
def sell_all(t, reason):
    sh=sum(l.shares for l in st.lots if l.ticker==t and l.shares>0)
    if sh<=0: return None
    oid=f"DAILY-{ASOF}-{t}-SELL"
    if (ASOF,t,"SELL") in done: return None
    p=px(t)
    if p is None: return None
    fill=execute_fill(st,ticker=t,side="SELL",shares=sh,reference_price=p,strategy="TREND",slippage_bps=5,order_id=oid)
    rec={"type":"FILL","asof":ASOF,"reason":reason,**fill}; store.append_ledger(rec); done.add((ASOF,t,"SELL")); return rec
def buy(t, reason, risk):
    if sum(1 for l in st.lots if l.shares>0)>=20: return None
    if any(l.ticker==t and l.shares>0 for l in st.lots): return None
    if (ASOF,t,"BUY") in done: return None
    p=px(t)
    if p is None: return None
    equity=st.cash+sum(l.shares*(px(l.ticker) or l.cost_per_share) for l in st.lots if l.shares>0)
    target=equity*0.05
    # sector cap uses current market values
    ind=industry(t); sector=sum(l.shares*(px(l.ticker) or l.cost_per_share) for l in st.lots if l.shares>0 and industry(l.ticker)==ind)
    if ind=="UNKNOWN": return None
    if (sector+target)/equity>0.25: return None
    shares=int(target/(p*1.001))
    if shares<1: return None
    try: fill=execute_fill(st,ticker=t,side="BUY",shares=shares,reference_price=p,strategy="TREND",slippage_bps=5,order_id=f"DAILY-{ASOF}-{t}-BUY")
    except ValueError: return None
    rec={"type":"FILL","asof":ASOF,"reason":reason,"risk":risk,**fill}; store.append_ledger(rec); done.add((ASOF,t,"BUY")); return rec
sells=[]; buys=[]
# exit checks first; no fundamental change is inferred from missing data
current={r["ticker"] for r in S}
for p in positions_view(st):
    if stale: continue
    t=p["ticker"]; row=scores.loc[t] if t in scores.index else None
    rank=None
    if row is not None:
        rank=int((scores.score>row.score).sum()+1)
        ma50=row.get("ma50"); price=row.get("price")
        if pd.notna(ma50) and pd.notna(price) and price<ma50:
            sells.append(sell_all(t,"BELOW_MA50"))
        elif t not in current and rank>30:
            sells.append(sell_all(t,"OUT_OF_TOP30"))
# buys: only if not stale and a real latest session
if not stale:
    held={l.ticker for l in st.lots if l.shares>0}
    for r in S:
        t=r["ticker"]
        if t in held: continue
        b=buy(t,r.get("why"),r.get("risk"));
        if b: buys.append(b); held.add(t)
store.save(st); (state_dir/"account_id.json").write_text(json.dumps({"account_id":"PAPER-DAILY-50000","path":"artifacts/current_us_selection_forward_v1/paper_daily_account","production":False}))
# value
rows=[]; mv=0
for p in positions_view(st):
    t=p["ticker"]; q=px(t) or p["avg_cost"]; value=p["shares"]*q; mv+=value
    rows.append({"ticker":t,"shares":p["shares"],"avg_cost":p["avg_cost"],"price":q,"market_value":value,"unrealized":value-p["cost"],"industry":industry(t)})
total=st.cash+mv
for r in rows: r["weight"]=r["market_value"]/total if total else 0
hist_path=OUT/"paper_equity.csv"; hist=pd.read_csv(hist_path) if hist_path.exists() else pd.DataFrame(columns=["date","equity","cash","invested","spy"])
# remove duplicate date, then append current
hist=hist[hist.date.astype(str)!=ASOF]
hist=pd.concat([hist,pd.DataFrame([{"date":ASOF,"equity":total,"cash":st.cash,"invested":mv,"spy":spy}])],ignore_index=True)
hist.to_csv(hist_path,index=False)
peak=hist.equity.cummax(); dd=float((hist.equity/peak-1).min()) if len(hist) else 0.0
spy_start=float(W.get("paper_start_spy",spy))
meta_path=OUT/"paper_meta.json"; meta=json.loads(meta_path.read_text()) if meta_path.exists() else {"start_date":ASOF,"start_spy":spy,"start_cash":INIT}
if "start_date" not in meta: meta={"start_date":ASOF,"start_spy":spy,"start_cash":INIT}
meta_path.write_text(json.dumps(meta,indent=2)); W["paper_start_spy"]=meta["start_spy"]; W["paper_start_date"]=meta["start_date"]
spy_ret=spy/meta["start_spy"]-1
trades=[]
for e in ledger+[x for x in [*sells,*buys] if x]:
    if e.get("type")=="FILL": trades.append(e)
port={"account":"PAPER-DAILY-50000","asof":ASOF,"stale":bool(stale),"initial_cash":INIT,"start_date":meta["start_date"],"cash":st.cash,"market_value":mv,"total_equity":total,"realized_pnl":st.realized_pnl,"unrealized_pnl":total-INIT-st.realized_pnl,"return_since_start":total/INIT-1,"spy_return_since_start":spy_ret,"relative_to_spy":(total/INIT-1)-spy_ret,"max_drawdown":dd,"positions":rows,"trades":trades,"today_buys":sum(1 for x in trades if x.get("asof")==ASOF and x.get("side")=="BUY"),"today_sells":sum(1 for x in trades if x.get("asof")==ASOF and x.get("side")=="SELL"),"rules":{"max_single_weight":0.05,"max_sector_weight":0.25,"max_names":20,"long_only":True,"leverage":False,"exit":"top30 drop / below MA50 / data anomaly -> review"}}
(OUT/"paper_portfolio.json").write_text(json.dumps(port,indent=2)); pd.DataFrame(rows).to_csv(OUT/"paper_positions.csv",index=False); pd.DataFrame(trades).to_csv(OUT/"paper_trades.csv",index=False)
W["paper"]=port; W["stale"]=bool(stale); W["status"]="STALE" if stale else W.get("status","WATCHLIST")
(OUT/"watchlist_data.json").write_text(json.dumps(W,indent=2))
print(json.dumps({k:port[k] for k in ["stale","cash","market_value","total_equity","return_since_start","spy_return_since_start","relative_to_spy","max_drawdown","today_buys","today_sells"]},indent=2))
