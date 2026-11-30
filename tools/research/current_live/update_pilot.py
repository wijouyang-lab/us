#!/usr/bin/env python3
"""PILOT-100 incremental refresh; separate from FULL_UNIVERSE status."""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd, yfinance as yf

ROOT=Path(__file__).resolve().parents[3]
DATA=ROOT/"data/research/current_live_v1"
OUT=Path(os.environ.get("PILOT_DATA_OUT",str(DATA)))
OUT.mkdir(parents=True,exist_ok=True)
pilot=pd.read_csv(DATA/"pilot_universe_100.csv"); tickers=list(dict.fromkeys(pilot.ticker.astype(str)))
old=pd.read_parquet(DATA/"daily_14m.parquet")
pos=pd.read_csv(ROOT/"artifacts/current_us_selection_forward_v1/paper_positions.csv").ticker.astype(str).tolist()
request=list(dict.fromkeys(tickers+pos+["SPY"]))
yf.set_tz_cache_location(str(ROOT/".cache/yf"))
frames=[]; failures=[]
for i in range(0,len(request),10):
    chunk=request[i:i+10]
    try:
        d=yf.download(chunk,period="10d",interval="1d",group_by="ticker",progress=False,auto_adjust=False,threads=True)
        for t in chunk:
            try:
                x=d[t].dropna(subset=["Close"]).reset_index() if isinstance(d.columns,pd.MultiIndex) else d.dropna(subset=["Close"]).reset_index()
                if len(x): x["ticker"]=t; frames.append(x)
            except Exception: failures.append({"ticker":t,"error":"no data"})
    except Exception as e:
        failures.extend({"ticker":t,"error":str(e)} for t in chunk)
    time.sleep(0.2)
new=pd.concat(frames,ignore_index=True)
merged=pd.concat([old,new],ignore_index=True).drop_duplicates(["ticker","Date"],keep="last").sort_values(["ticker","Date"])
ed=yf.download(["SPY"],period="10d",interval="1d",group_by="ticker",progress=False,auto_adjust=False)
spy=ed["SPY"].dropna(subset=["Close"]).reset_index(); spy_latest=str(pd.to_datetime(spy.Date).max().date())
latest=merged.groupby("ticker").Date.max().dt.date.astype(str)
p_latest=latest.reindex(tickers); h_latest=latest.reindex(pos)
p_cov=float((p_latest==spy_latest).mean()); h_ok=bool((h_latest==spy_latest).all())
status={"version":"pilot100.v1","updated_at":datetime.now(timezone.utc).isoformat(),"pilot":len(tickers),"requested":len(request),"returned":int(len({t for t in request if t in latest.index})),"success":int((p_latest==spy_latest).sum()),"failed":int((p_latest!=spy_latest).sum()),"coverage_pct":p_cov,"spy_latest":spy_latest,"latest_date":str(p_latest.max()),"holdings_ok":h_ok,"status":"OK" if p_cov>=0.95 and h_ok else "STALE","full_universe":"FULL_UNIVERSE_STALE"}
if status["status"]=="OK":
    tmp=OUT/"daily_14m.parquet"; merged.to_parquet(tmp,index=False)
    # if output dir differs, caller copies atomically; if same, os.replace
    if tmp.resolve()!= (DATA/"daily_14m.parquet").resolve():
        status["output"]=str(tmp)
    else:
        os.replace(tmp, DATA/"daily_14m.parquet")
else:
    status["action"]="preserve old data; no new trades"
(OUT/"pilot_status.json").write_text(json.dumps(status,indent=2))
pd.DataFrame({"ticker":request}).merge(p_latest.rename("latest_date").reset_index(),on="ticker",how="left").to_csv(OUT/"pilot_latest_dates.csv",index=False)
pd.DataFrame(failures).to_csv(OUT/"pilot_failures.csv",index=False)
print(json.dumps(status,indent=2))
