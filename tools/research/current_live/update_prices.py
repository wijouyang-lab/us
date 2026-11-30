#!/usr/bin/env python3
"""Incremental 10-day refresh over the authoritative target pool; quality-gated."""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd, yfinance as yf

ROOT=Path(__file__).resolve().parents[3]
DATA=ROOT/"data/research/current_live_v1"
OUT=DATA/"daily_14m.parquet"; MIN_COVERAGE=0.95
old=pd.read_parquet(OUT)
pool_path=DATA/"target_pool.csv"
pool=pd.read_csv(pool_path); target=sorted(pool.loc[pool.include.astype(bool),"ticker"].astype(str))
yf.set_tz_cache_location(str(ROOT/".cache/yf"))

def one(t):
    try:
        d=yf.download(t,period="10d",interval="1d",progress=False,auto_adjust=False,threads=False)
        if d is None or d.empty: return None
        x=d.dropna(subset=["Close"]).reset_index(); x["ticker"]=t
        return x if len(x) else None
    except Exception:
        return None

frames=[]; failures=[]; progress=[]
for i in range(0,len(target),100):
    chunk=target[i:i+100]
    got=[]
    try:
        d=yf.download(chunk,period="10d",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
        if isinstance(d.columns,pd.MultiIndex):
            for t in chunk:
                if t in d.columns.get_level_values(0):
                    x=d[t].dropna(subset=["Close"]).reset_index()
                    if len(x): x["ticker"]=t; got.append(x)
        elif d is not None and not d.empty:
            x=d.dropna(subset=["Close"]).reset_index(); x["ticker"]=chunk[0]; got.append(x)
    except Exception as e:
        for t in chunk: failures.append({"ticker":t,"stage":"batch","error":str(e)})
    have={x.ticker.iloc[0] for x in got}
    for t in chunk:
        if t not in have: failures.append({"ticker":t,"stage":"batch_missing","error":"empty/404"})
    frames.extend(got); progress.append({"batch":i//100+1,"got":len(got),"of":len(chunk)})
    print(f"batch {i//100+1}: {len(got)}/{len(chunk)}", flush=True)
    time.sleep(0.15)
if not frames: raise SystemExit("no data; preserve old")
new=pd.concat(frames,ignore_index=True)
merged=pd.concat([old,new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last").sort_values(["ticker","Date"])
ed=yf.download(["SPY","QQQ"],period="10d",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
spy=ed["SPY"].dropna(subset=["Close"]).reset_index(); spy_latest=str(pd.to_datetime(spy.Date).max().date())
latest=merged.groupby("ticker").Date.max().dt.date.astype(str).reindex(target)
coverage=float((latest==spy_latest).mean())
status={"updated_at":datetime.now(timezone.utc).isoformat(),"target_pool":len(target),"requested":len(target),
 "returned":int(merged.ticker.nunique()),"success":int((latest==spy_latest).sum()),"failed":int((latest!=spy_latest).sum()),
 "latest_date":str(latest.max()),"spy_latest":spy_latest,"coverage_pct":coverage,"min_coverage":MIN_COVERAGE,
 "failures":len(failures),"status":"OK" if coverage>=MIN_COVERAGE and latest.max()==spy_latest else "STALE","mode":"incremental_10d"}
if status["status"]=="OK":
    tmp=OUT.with_suffix(".tmp.parquet"); merged.to_parquet(tmp,index=False); os.replace(tmp,OUT)
    etf_path=DATA/"etf_1y.parquet"; e_old=pd.read_parquet(etf_path) if etf_path.exists() else pd.DataFrame()
    e=pd.concat([e_old,pd.concat([ed[t].dropna(subset=["Close"]).reset_index().assign(ticker=t) for t in ["SPY","QQQ"]],ignore_index=True)],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last")
    tmp2=etf_path.with_suffix(".tmp.parquet"); e.to_parquet(tmp2,index=False); os.replace(tmp2,etf_path)
    status["action"]="accepted"
else:
    status["action"]="preserved previous data; STALE"
(DATA/"data_status.json").write_text(json.dumps(status,indent=2))
latest.rename("latest_date").reset_index().to_csv(DATA/"latest_dates.csv",index=False)
pd.DataFrame(failures).to_csv(DATA/"download_failures.csv",index=False)
pd.DataFrame(progress).to_csv(DATA/"refresh_progress.csv",index=False)
print(json.dumps(status,indent=2))
