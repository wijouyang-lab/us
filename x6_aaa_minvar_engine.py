"""X6 Super RPSPro v3: causal allocation and execution primitives (paper only)."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd

MACRO10 = ["SPY","EFA","EEM","IWM","VNQ","GLD","DBC","TLT","IEF","SHY"]
SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_LEVERAGE = 1.0
VOL_CAP = 0.13
PRUNE = 0.025
STOP_BULL = 0.80
STOP_BEAR = 0.85

def _px(df, tickers, asof):
    d=df[df.Ticker.isin(tickers)].copy(); d["Date"]=pd.to_datetime(d.Date); d=d[d.Date<=pd.Timestamp(asof)]
    return d.pivot(index="Date",columns="Ticker",values="Close").sort_index()

def min_variance_weights(rets, shrink=0.15, iters=500):
    x=np.asarray(rets,dtype=float); x=x[np.isfinite(x).all(axis=1)]
    if len(x)<5: return {}
    cov=np.cov(x,rowvar=False); n=cov.shape[0]
    if n==0: return {}
    cov=(1-shrink)*cov+shrink*np.diag(np.diag(cov))+1e-10*np.eye(n)
    inv=np.linalg.pinv(cov); w=np.maximum(inv@np.ones(n),0)
    if w.sum()<=0: w=np.ones(n)
    for _ in range(iters):
        w=np.maximum(w,0); w=w/w.sum(); grad=cov@w; w=w/(grad+1e-12); w=np.maximum(w,0); w=w/w.sum()
    return dict(zip(range(n),w))

def risk_parity_weights(vols):
    v=np.asarray(vols,dtype=float); v=np.where(np.isfinite(v)&(v>0),v,np.nan)
    if not np.isfinite(v).any(): return np.zeros(len(v))
    v=np.where(np.isfinite(v),v,np.nanmedian(v)); w=1/v; return w/w.sum()

def rank_buffer(scores, current=(), top=40, hold=60, n=10):
    s=pd.Series(scores,dtype=float).dropna().sort_values(ascending=False)
    keep=[t for t in current if t in s.index and s.rank(ascending=False)[t]<=hold]
    out=list(dict.fromkeys(keep+list(s.head(top).index)))
    return out[:n]

def apply_deadband(target, current, band=.03, vix=None):
    band=.05 if vix is not None and float(vix)>30 else band
    out={}
    for k in set(target)|set(current):
        t=float(target.get(k,0)); c=float(current.get(k,0))
        out[k]=t if abs(t-c)>=band else c
    return out

def prune_tail_weights(weights, floor=PRUNE, total=MAX_TOTAL):
    w={k:max(0.,float(v)) for k,v in weights.items() if float(v)>=floor or k==SAFE}
    s=sum(w.values())
    if s<=0: return {SAFE:total}
    return {k:v/s*total for k,v in w.items()}

def apply_port_vol_cap(weights, port_vol, cap=VOL_CAP):
    if not np.isfinite(port_vol) or port_vol<=cap: return dict(weights)
    scale=max(.35,cap/port_vol); out={k:v*scale for k,v in weights.items() if k!=SAFE}; out[SAFE]=out.get(SAFE,0)+sum(weights.values())-sum(out.values()); return out

def route_smart_cash(weights, liquid, sma150, mom63, max_alt=.45):
    idle=float(weights.get(SAFE,0))
    if idle<.08: return dict(weights)
    eligible=[t for t in ["GLD","IEF","TLT","TIP"] if liquid.get(t,0)>0 and sma150.get(t,False) and mom63.get(t,0)>.005]
    if not eligible: return dict(weights)
    inv=np.array([1/liquid[t] for t in eligible]); inv=inv/inv.sum(); move=idle*min(max_alt,.45)
    out=dict(weights); out[SAFE]=idle-move
    for t,w in zip(eligible,inv): out[t]=out.get(t,0)+move*w
    return out

def stop_orders(positions, prices, asof, bull=True):
    out=[]; mult=STOP_BULL if bull else STOP_BEAR
    for t,sh in positions.items():
        p=prices[t].dropna() if t in prices else pd.Series(dtype=float); p=p[p.index<=pd.Timestamp(asof)]
        if len(p)<20 or sh<=0 or t in MACRO10: continue
        if float(p.iloc[-1]) < float(p.tail(20).max())*mult: out.append({"ticker":t,"shares":sh,"side":"SELL","reason":"X6 stop"})
    return out

def rebalance_orders(target_weights, prices, cash, equity, positions=None):
    """Sell first, then buy floor shares; never margin/short."""
    positions=positions or {}; rows=[]; cash=float(cash); pos=dict(positions)
    rows.append({"ticker":"CASH","action":"CHECK","cash":cash,"equity":equity})
    sells=[]
    for t,sh in pos.items():
        px=float(prices.get(t,np.nan)); tgt=float(target_weights.get(t,0))*equity
        if np.isfinite(px) and px>0 and tgt < sh*px:
            q=min(sh,int(math.floor((sh*px-tgt)/px))); sells.append((t,q,px))
    for t,q,px in sells:
        if q>0: cash+=q*px; pos[t]-=q; rows.append({"ticker":t,"action":"SELL","shares":q,"price":px})
    for t,w in sorted(target_weights.items(), key=lambda x:-x[1]):
        px=float(prices.get(t,np.nan)); tgt=w*equity; have=pos.get(t,0)*px if np.isfinite(px) else 0
        if not np.isfinite(px) or px<=0: continue
        q=int(math.floor(max(0,tgt-have)/px)); q=min(q,int(math.floor(cash/px)))
        if q>0: cash-=q*px; pos[t]=pos.get(t,0)+q; rows.append({"ticker":t,"action":"BUY","shares":q,"price":px})
    return rows, cash, pos
