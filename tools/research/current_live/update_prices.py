#!/usr/bin/env python3
"""Refresh current 14-month daily prices and write a status file atomically."""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd, yfinance as yf

ROOT=Path(__file__).resolve().parents[3]
DATA=ROOT/"data/research/current_live_v1"
OUT=DATA/"daily_14m.parquet"
old=pd.read_parquet(OUT); tickers=sorted(old.ticker.unique())
yf.set_tz_cache_location(str(ROOT/".cache/yf"))
frames=[]; failures=[]
for i in range(0,len(tickers),100):
    chunk=tickers[i:i+100]
    try:
        d=yf.download(chunk,period="14mo",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
        if isinstance(d.columns,pd.MultiIndex):
            for t in chunk:
                if t in d.columns.get_level_values(0):
                    x=d[t].dropna(subset=["Close"]).reset_index(); x["ticker"]=t; frames.append(x)
        else:
            x=d.dropna(subset=["Close"]).reset_index(); x["ticker"]=chunk[0]; frames.append(x)
    except Exception as e:
        failures.extend({"ticker":t,"error":str(e)} for t in chunk)
    time.sleep(0.3)
if not frames: raise SystemExit("all downloads failed; keep previous data")
new=pd.concat(frames,ignore_index=True)
if new.empty: raise SystemExit("empty download; keep previous data")
merged=pd.concat([old,new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last").sort_values(["ticker","Date"])
tmp=OUT.with_suffix(".tmp.parquet"); merged.to_parquet(tmp,index=False); os.replace(tmp,OUT)
spy=merged[merged.ticker=="SPY"]; latest=str(pd.to_datetime(merged.Date).max().date()); spy_latest=str(pd.to_datetime(spy.Date).max().date()) if len(spy) else latest
status={"updated_at":datetime.now(timezone.utc).isoformat(),"latest_date":latest,"spy_latest":spy_latest,"rows":len(merged),"tickers":int(merged.ticker.nunique()),"failures":len(failures),"stale":latest!=spy_latest,"source":"yfinance free"}
# ETF refresh
etf_path=DATA/"etf_1y.parquet"; e_old=pd.read_parquet(etf_path) if etf_path.exists() else pd.DataFrame()
try:
    ed=yf.download(["SPY","QQQ"],period="14mo",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
    ef=[]
    for t in ["SPY","QQQ"]:
        x=ed[t].dropna(subset=["Close"]).reset_index(); x["ticker"]=t; ef.append(x)
    e_new=pd.concat(ef,ignore_index=True)
    e=pd.concat([e_old,e_new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last").sort_values(["ticker","Date"])
    e.to_parquet(etf_path,index=False)
except Exception as ex:
    status["etf_error"]=str(ex)
(DATA/"data_status.json").write_text(json.dumps(status,indent=2))
pd.DataFrame(failures).to_csv(DATA/"download_failures.csv",index=False)
print(status)
