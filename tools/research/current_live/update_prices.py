#!/usr/bin/env python3
"""Refresh current prices with target-pool coverage gate. Preserve old file on failure."""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd, yfinance as yf

ROOT=Path(__file__).resolve().parents[3]
DATA=ROOT/"data/research/current_live_v1"
OUT=DATA/"daily_14m.parquet"; MIN_COVERAGE=0.95
old=pd.read_parquet(OUT)
cache=ROOT/"data/research/current_live_v1/target_pool.csv"
if cache.exists():
    target=sorted(pd.read_csv(cache).query("include == True").ticker.astype(str).tolist())
else:
    target=sorted(old.ticker.unique())
yf.set_tz_cache_location(str(ROOT/".cache/yf"))
def fetch(chunk,retries=2):
    last=None
    for n in range(retries+1):
        try:
            d=yf.download(chunk,period="7d",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
            if d is None or d.empty: raise ValueError("empty response")
            if isinstance(d.columns,pd.MultiIndex):
                out=[]
                for t in chunk:
                    if t in d.columns.get_level_values(0):
                        x=d[t].dropna(subset=["Close"]).reset_index()
                        if len(x): x["ticker"]=t; out.append(x)
                return out
            return [d.dropna(subset=["Close"]).reset_index().assign(ticker=chunk[0])]
        except Exception as e:
            last=e; time.sleep(1+n)
    raise last
frames=[]; failures=[]
for i in range(0,len(target),100):
    chunk=target[i:i+100]
    try: frames.extend(fetch(chunk))
    except Exception as e: failures.extend({"ticker":t,"error":str(e)} for t in chunk)
    time.sleep(0.25)
if not frames: raise SystemExit("all downloads failed; preserve old data")
new=pd.concat(frames,ignore_index=True)
merged=pd.concat([old,new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last").sort_values(["ticker","Date"])
# independent SPY check
ed=yf.download(["SPY","QQQ"],period="7d",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
etf=[]
for t in ["SPY","QQQ"]:
    x=ed[t].dropna(subset=["Close"]).reset_index(); x["ticker"]=t; etf.append(x)
e_new=pd.concat(etf,ignore_index=True)
spy_latest=str(pd.to_datetime(e_new[e_new.ticker=="SPY"].Date).max().date())
latest_dates=merged.groupby("ticker").Date.max().dt.date.astype(str)
latest_dates=latest_dates.reindex(target)
coverage=float((latest_dates==spy_latest).mean())
status={"updated_at":datetime.now(timezone.utc).isoformat(),"target_pool":len(target),"requested":len(target),
        "returned":int(merged.ticker.nunique()),"success":int((latest_dates==spy_latest).sum()),
        "failed":int((latest_dates!=spy_latest).sum()),"latest_date":str(latest_dates.max()),
        "spy_latest":spy_latest,"coverage_pct":coverage,"min_coverage":MIN_COVERAGE,
        "failures":len(failures),"status":"OK" if coverage>=MIN_COVERAGE and not failures else "STALE"}
if status["status"]=="OK":
    tmp=OUT.with_suffix(".tmp.parquet"); merged.to_parquet(tmp,index=False); os.replace(tmp,OUT)
    etf_path=DATA/"etf_1y.parquet"; e_old=pd.read_parquet(etf_path) if etf_path.exists() else pd.DataFrame()
    e=pd.concat([e_old,e_new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last")
    tmp2=etf_path.with_suffix(".tmp.parquet"); e.to_parquet(tmp2,index=False); os.replace(tmp2,etf_path)
    status["action"]="accepted"
else:
    status["action"]="preserved previous valid data; no new trades"
status["target_pool_path"]="data/research/current_live_v1/target_pool.csv"
latest_dates.rename("latest_date").reset_index().to_csv(DATA/"latest_dates.csv",index=False)
(DATA/"data_status.json").write_text(json.dumps(status,indent=2))
pd.DataFrame(failures).to_csv(DATA/"download_failures.csv",index=False)
print(json.dumps(status,indent=2))
