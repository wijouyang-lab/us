"""X2 dual-engine target construction (research/paper). Pure, causal, no IO side effects."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd

MACRO = ["QQQ","SPY","GLD","TLT","IEF","DBC","EFA"]
SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_STOCK = 0.08
MAX_SECTOR = 0.30
STOP = 0.85

def month_end(df, asof):
    d = pd.to_datetime(df.Date); d = d[d <= pd.Timestamp(asof)]
    if not len(d): return None
    return d.groupby(d.dt.to_period("M")).max().iloc[-1]

def _prices(df, tickers, asof):
    x = df[df.Ticker.isin(tickers)].copy(); x["Date"] = pd.to_datetime(x.Date)
    x = x[x.Date <= pd.Timestamp(asof)].sort_values(["Ticker","Date"])
    return x.pivot(index="Date", columns="Ticker", values="Close")

def regime(df, asof):
    p = _prices(df, ["SPY"], asof)["SPY"].dropna()
    if len(p) < 200: return "BEAR_DEFENSIVE"
    return "BULL_OFFENSIVE" if p.iloc[-1] >= p.tail(200).mean() else "BEAR_DEFENSIVE"

def _score(p):
    mom6 = p.iloc[-1]/p.iloc[-127]-1 if len(p)>=127 else np.nan
    mom12 = p.iloc[-1]/p.iloc[-253]-1 if len(p)>=253 else np.nan
    v60 = p.pct_change().tail(60).std()*math.sqrt(252) if len(p)>=60 else np.nan
    v126 = p.pct_change().tail(126).std()*math.sqrt(252) if len(p)>=126 else np.nan
    pos = (p.diff().tail(126)>0).mean() if len(p)>=126 else np.nan
    return mom6,mom12,v60,v126,pos

def g3_targets(df, sector_map, asof, regime_name=None):
    stocks = [t for t in sector_map if t in set(df.Ticker)]
    px = _prices(df, stocks, asof).dropna(axis=1, how="all")
    if px.empty: return {}
    regime_name = regime_name or regime(df, asof)
    rows=[]
    for t in px.columns:
        p=px[t].dropna(); m6,m12,v60,v126,pos=_score(p)
        if len(p)<252 or not all(map(np.isfinite,[m6,m12,v60,v126,pos])): continue
        if p.iloc[-1] <= p.tail(200).mean() or m6 <= 0 or v60 <= .05 or v126 <= .05: continue
        rows.append({"ticker":t,"m6":m6,"m12":m12,"v60":v60,"v126":v126,"pos":pos,"vol20":p.pct_change().tail(20).std()*math.sqrt(252)})
    if not rows: return {}
    r=pd.DataFrame(rows); r["score"]=.4*r.m6.div(r.v60).rank(pct=True)+.4*r.m12.div(r.v126).rank(pct=True)+.2*r.pos.rank(pct=True)
    r=r.sort_values("score",ascending=False).head(25); r["w"]=(1/r.vol20); r["w"]=r.w/r.w.sum()* (0.98 if regime_name=="BULL_OFFENSIVE" else .35)
    out={}
    for _,x in r.iterrows():
        w=min(float(x.w),MAX_STOCK); sec=sector_map.get(x.ticker,"Unknown"); used=sum(v for k,v in out.items() if sector_map.get(k)==sec)
        out[x.ticker]=max(0.0,min(w,MAX_SECTOR-used))
    if regime_name=="BEAR_DEFENSIVE":
        safe= safe_haven(df, asof); out.update({k:v*.63 for k,v in safe.items()})
    return out

def safe_haven(df, asof):
    p=_prices(df, ["GLD","IEF","SHY"], asof).dropna()
    if len(p)<127: return {"SHY":.63}
    rets=p.iloc[-1]/p.iloc[-127]-1; wins=[t for t in ["GLD","IEF"] if rets.get(t, -9)>rets.get("SHY",-9)]
    return ({t:1/len(wins) for t in wins} if wins else {"SHY":1.0})

def x1_targets(df, asof):
    px=_prices(df, MACRO+[SAFE], asof).dropna(axis=1,how="all")
    if len(px)<253: return {SAFE:1.0}
    rows=[]
    for t in MACRO:
        if t not in px: continue
        p=px[t].dropna()
        if len(p)<253: continue
        rets=[p.iloc[-1]/p.iloc[-64]-1,p.iloc[-1]/p.iloc[-127]-1,p.iloc[-1]/p.iloc[-253]-1]
        shy=px[SAFE].dropna(); sr=[shy.iloc[-1]/shy.iloc[-64]-1,shy.iloc[-1]/shy.iloc[-127]-1,shy.iloc[-1]/shy.iloc[-253]-1]
        if p.iloc[-1] > p.tail(150).mean() and np.mean(rets)>np.mean(sr): rows.append({"ticker":t,"ret":np.mean(rets),"vol":p.pct_change().tail(20).std()*math.sqrt(252)})
    if not rows: return {SAFE:1.0}
    r=pd.DataFrame(rows).sort_values("ret",ascending=False).head(4); r["w"]=1/r.vol; r["w"]=r.w/r.w.sum(); out={x.ticker:min(float(x.w),.35) for x in r.itertuples()}
    used=sum(out.values()); out[SAFE]=out.get(SAFE,0)+(1-used); return out

def combined_targets(df, sector_map, asof):
    reg=regime(df,asof); g=g3_targets(df,sector_map,asof,reg); x=x1_targets(df,asof)
    out={}
    for k,v in g.items(): out[k]=out.get(k,0)+.5*v
    for k,v in x.items(): out[k]=out.get(k,0)+.5*v
    total=sum(out.values())
    if total>MAX_TOTAL: out={k:v*MAX_TOTAL/total for k,v in out.items()}
    return {"regime":reg,"targets":out,"total":sum(out.values())}


MACRO_SET = set(MACRO + [SAFE])

def check_daily_stock_stops(df, positions, blocked=()):
    """Return SELL signals for stocks only; macro ETFs are never stopped."""
    out=[]
    for r in positions:
        t=str(r.get("ticker")); shares=float(r.get("shares",0) or 0)
        if shares<=0 or t in MACRO_SET or str(r.get("status","")).upper()!="OPEN": continue
        p=_prices(df,[t],df.Date.max())[t].dropna() if t in set(df.Ticker) else pd.Series(dtype=float)
        if len(p)<20: continue
        line=float(p.tail(20).max()*.85)
        if float(p.iloc[-1]) < line:
            out.append({"ticker":t,"shares":shares,"stop_price":line,"reason":"trailing stop 15%"})
    return out

def generate_x2_combined_targets(df, sector_map, asof=None, open_positions=None, blocked=()):
    asof = asof or df.Date.max()
    return combined_targets(df, sector_map, asof)
