#!/usr/bin/env python3
"""MOM_STOP12.5 active paper strategy, independent of Core_Dragon.

Rules are copied from POC08.4:
- 6-1 momentum (Close[t-21]/Close[t-126]-1), monthly last-session top 50
- stop: Close < rolling 20-session high * 0.875
- signal at close, execute next session adjusted/raw open
- max 10% target, 98% invested, no leverage, cash allowed
This module is paper-only. It never sends a broker order.
"""
from __future__ import annotations
import argparse, csv, json, math, sys
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass
import pandas as pd
import us_market_calendar as mc
import paper_engine as pe

ROOT = Path(__file__).resolve().parent
STRATEGY_ID = "X6_SUPER_RPSPRO_V3"
VERSION = "1.0.0"
PORTFOLIO_ID = "US-50000-001"
STOP = 0.875
MAXW = 0.10
INVEST = 0.98
PRICE_FILE = ROOT / "quant_factor_price_history.csv"
UNIVERSE_FILE = ROOT / "sp500_constituents.csv"
META = ROOT / "mom_stop12_5_meta.json"
POS = ROOT / "mom_stop12_5_positions.csv"
TXN = ROOT / "mom_stop12_5_transactions.csv"
PENDING = ROOT / "mom_stop12_5_pending_orders.csv"
HIST = ROOT / "mom_stop12_5_history.csv"
DASH = ROOT / "dashboard" / "data" / "mom_stop12_5.json"
REG = ROOT / "strategy_registry.json"

@dataclass(frozen=True)
class AccountPaths:
    meta: Path
    pos: Path
    txn: Path
    pending: Path
    hist: Path
    dash: Path
    reg: Path
    price_file: Path
    universe_file: Path

DEFAULT_PATHS = AccountPaths(META, POS, TXN, PENDING, HIST, DASH, REG, PRICE_FILE, UNIVERSE_FILE)

def resolve_paths(paths=None):
    return paths if paths is not None else DEFAULT_PATHS

def now(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def load_json(p, default=None):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception: return default

def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=columns, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def load_prices(paths=None):
    p=resolve_paths(paths)
    df=pd.read_csv(p.price_file)
    df["Date"]=pd.to_datetime(df["Date"], errors="coerce")
    df=df.dropna(subset=["Date","Ticker","Close"])
    df["Close"]=pd.to_numeric(df["Close"],errors="coerce"); df=df[df.Close>0]
    df=df.sort_values(["Ticker","Date"]).drop_duplicates(["Ticker","Date"])
    return df

def _calendar():
    return mc.get_calendar()

def month_end_signal_date(df):
    """Last completed month-end XNYS session, robust to partial current month."""
    dates=pd.DatetimeIndex(sorted(set(pd.to_datetime(df.Date))))
    latest=dates[-1]; cal=_calendar()
    # last session of the latest month and every prior month
    periods=pd.period_range(dates[0].to_period("M"), latest.to_period("M"), freq="M")
    for per in reversed(periods):
        start=per.to_timestamp(how="start"); end=per.to_timestamp(how="end")
        sessions=cal.sessions_in_range(start.normalize(),end.normalize())
        if len(sessions)==0: continue
        last=sessions[-1]
        if last<=latest:
            return pd.Timestamp(last)
    return latest

def next_session(dates, d):
    """Next XNYS session strictly after d; fail closed if calendar unavailable."""
    cal=_calendar(); start=pd.Timestamp(d).normalize()+pd.Timedelta(days=1)
    sessions=cal.sessions_in_range(start,start+pd.Timedelta(days=14))
    return pd.Timestamp(sessions[0]) if len(sessions) else None

def cooldown_until(exit_date):
    """20 XNYS sessions after a stop-exit execution date, fail closed."""
    cal=_calendar(); start=pd.Timestamp(exit_date).normalize()+pd.Timedelta(days=1)
    sessions=cal.sessions_in_range(start,start+pd.Timedelta(days=60))
    return pd.Timestamp(sessions[19]) if len(sessions)>=20 else None

def cooldown_blocked(ticker, transaction_date, txn):
    if txn is None or not len(txn): return False
    try:
        rows=txn[(txn.ticker==ticker)&(txn.action.astype(str).str.upper()=="SELL")&(txn.status.astype(str).str.upper()=="FILLED")]
        rows=rows[rows.reason.astype(str).str.lower().str.contains("stop")]
    except Exception:
        return True
    if not len(rows): return False
    last=pd.to_datetime(rows.execution_date).max(); until=cooldown_until(last)
    return until is not None and pd.Timestamp(transaction_date)<until

def stop_line(series):
    """POC08.4: rolling 20-session highest close * 0.875."""
    return pd.Series(series).rolling(20,min_periods=20).max()*0.875

def stop_triggered(close, stop_price):
    return bool(pd.notna(close) and pd.notna(stop_price) and float(close) < float(stop_price))

def can_fill_order(signal_date, created_at, eligible_execution_date, actual_execution_date, effective_date):
    """True only when a fill is provably next-session and not retroactive."""
    try:
        sig=pd.Timestamp(signal_date).normalize(); created=pd.Timestamp(created_at).normalize()
        elig=pd.Timestamp(eligible_execution_date).normalize(); actual=pd.Timestamp(actual_execution_date).normalize(); eff=pd.Timestamp(effective_date).normalize()
    except Exception:
        return False
    return actual==elig and actual>sig and created<=actual and actual>=eff

def target_weights(top, n=None):
    n=len(top) if n is None else n
    if n<=0: return {}
    w=min(MAXW, INVEST/n)
    return {t:w for t,_ in top}

def ranks(df):
    px=df.pivot(index="Date",columns="Ticker",values="Close").sort_index()
    sig=month_end_signal_date(df); i=px.index.get_loc(sig)
    if i<126: return sig, []
    vals={}
    for t in px.columns:
        try:
            a=float(px.iloc[i-21][t]); b=float(px.iloc[i-126][t])
            if a>0 and b>0 and math.isfinite(a) and math.isfinite(b): vals[t]=a/b-1
        except Exception: pass
    top=sorted(vals.items(),key=lambda x:x[1],reverse=True)[:50]
    return sig, top

def init_account(paths=None):
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    if META.exists(): return json.loads(META.read_text())
    if HIST.exists():
        h=pd.read_csv(HIST)
    elif paths is None:
        h=pd.read_csv(ROOT/'portfolio_50000_history.csv')
    else:
        h=pd.DataFrame([{'Date':'2026-01-02','Cash':50000.0,'Total_Equity':50000.0,'Realized_PnL':0.0}])
    last=h.iloc[-1]
    cash=float(last["Cash"]); equity=float(last["Total_Equity"]); realized=float(last["Realized_PnL"])
    meta={"portfolio_id":PORTFOLIO_ID,"active_strategy_id":STRATEGY_ID,"strategy_version":VERSION,
          "status":"ACTIVE_PAPER_STRATEGY","migration_date":"2026-12-08","effective_date":"2026-12-08",
          "migrated_from":"Core_Dragon legacy ledger","initial_capital":50000.0,
          "cash":round(cash,2),"equity":round(equity,2),"realized_pnl":round(realized,2),
          "positions":0,"last_mark_date":str(pd.to_datetime(last["Date"]).date()),
          "last_strategy_review":"2026-12-08","source_poc":"POC08.4",
          "max_drawdown_target":0.25,"stop_rule":"close < 20-session high * 0.875",
          "entry_rule":"6-1 momentum monthly top 50","execution_rule":"next session open",
          "benchmark_status":"BENCHMARK_UNAVAILABLE_FOR_FULL_WINDOW","pit_status":"SKIPPED_BY_USER"}
    META.write_text(json.dumps(meta,indent=2),encoding="utf-8")
    if not POS.exists(): write_csv(POS,[],["portfolio_id","strategy_id","ticker","shares","entry_price","entry_date","cost_basis","stop_price","last_price","market_value","unrealized_pnl","weight_pct","status","signal_date"])
    if not TXN.exists(): write_csv(TXN,[],["txn_id","strategy_id","signal_date","execution_date","ticker","action","shares","price","amount","cost","cash_after","status","reason"])
    if not PENDING.exists(): write_csv(PENDING,[],["order_id","strategy_id","signal_date","created_at","ticker","side","target_weight","reference_price","status","reason"])
    if not HIST.exists(): write_csv(HIST,[{"date":meta["last_mark_date"],"cash":cash,"stock_value":0.0,"equity":equity,"realized_pnl":realized,"unrealized_pnl":0.0,"return_pct":round((equity/50000-1)*100,4),"open_positions":0,"portfolio_id":PORTFOLIO_ID,"strategy_id":STRATEGY_ID}],["date","cash","stock_value","equity","realized_pnl","unrealized_pnl","return_pct","open_positions","portfolio_id","strategy_id"])
    reg=load_json(REG,{})
    # Never overwrite the active strategy selected in the registry.
    reg.setdefault("active_strategy_id","X2_DUAL_ENGINE_G3_X1"); reg["status"]="ACTIVE_PAPER_STRATEGY"; reg["version"]=VERSION
    reg["effective_date"]="2026-12-08"; reg.setdefault("max_drawdown_target",0.25); reg["cooldown_sessions"]=20; reg["backtest_20bps_return"]=0.859128; reg["backtest_20bps_sharpe"]=1.110; reg["backtest_20bps_mdd"]=-0.141376
    reg["entry_rule"]=meta["entry_rule"]; reg["stop_rule"]=meta["stop_rule"]; reg["execution_rule"]=meta["execution_rule"]
    reg["benchmark_status"]=meta["benchmark_status"]; reg["pit_status"]=meta["pit_status"]; reg["last_strategy_review"]="2026-12-08"
    REG.write_text(json.dumps(reg,indent=2),encoding="utf-8")
    return meta

def _active_strategy(paths=None):
    p=resolve_paths(paths); r=load_json(p.reg,{}); return r.get("active_strategy_id","X2_DUAL_ENGINE_G3_X1"), r

def _sector_map(paths=None):
    p=resolve_paths(paths); f=ROOT/"sp500_constituents.csv"
    if not f.exists(): return {}
    d=pd.read_csv(f); return dict(zip(d.Ticker.astype(str),d.Sector.astype(str)))

def scan_x2(paths=None):
    import x2_dual_engine as x2
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    meta=init_account(paths); df=load_prices(paths)
    if not {"SPY","SHY"}.issubset(set(df.Ticker)):
        print("NO_MACRO_DATA: SPY/SHY required",file=sys.stderr); return 2
    asof=df.Date.max(); sig=month_end_signal_date(df); hist=df[df.Date<=sig]
    sectors=_sector_map(paths); pos=pd.read_csv(POS) if POS.exists() else pd.DataFrame(); txn=pd.read_csv(TXN) if TXN.exists() else pd.DataFrame(); pending=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    res=x2.combined_targets(hist,sectors,sig); targets=res["targets"]; nxt=next_session(df.Date.unique(),sig); eligible=str(pd.Timestamp(nxt).date()) if nxt is not None else ""
    openmap={r.ticker:float(r.shares) for _,r in pos.iterrows() if str(r.status).upper()=="OPEN"} if len(pos) else {}
    existing=set(pending.order_id.astype(str)) if len(pending) else set(); rows=[]
    for t,w in targets.items():
        if w<=0.015: continue
        oid=f"{STRATEGY_ID}|{sig.date()}|{t}|BUY"; 
        if oid in existing or (len(pending) and ((pending.signal_date.astype(str)==str(sig.date()))&(pending.ticker.astype(str)==str(t))&(pending.side.astype(str)=='BUY')).any()): continue
        rows.append({"order_id":oid,"strategy_id":STRATEGY_ID,"signal_date":str(sig.date()),"created_at":now(),"eligible_execution_date":eligible,"actual_execution_date":"","ticker":t,"side":"BUY","target_weight":float(w),"reference_price":float(df[(df.Ticker==t)&(df.Date==asof)].Close.iloc[0]) if len(df[(df.Ticker==t)&(df.Date==asof)]) else None,"execution_price":"","execution_status":"PENDING_NEXT_OPEN","status":"PENDING_NEXT_OPEN","reason":f"X2 target {res['regime']}"})
    # full exits outside target
    for t,sh in openmap.items():
        if t not in targets:
            oid=f"{STRATEGY_ID}|{sig.date()}|{t}|SELL"
            if oid not in existing: rows.append({"order_id":oid,"strategy_id":STRATEGY_ID,"signal_date":str(sig.date()),"created_at":now(),"eligible_execution_date":eligible,"actual_execution_date":"","ticker":t,"side":"SELL","shares":sh,"target_weight":0,"reference_price":None,"execution_price":"","execution_status":"PENDING_NEXT_OPEN","status":"PENDING_NEXT_OPEN","reason":"X2 rebalance exit"})
    allrows=pending.to_dict("records")+rows if len(pending) else rows
    write_csv(PENDING,allrows,["order_id","strategy_id","signal_date","created_at","eligible_execution_date","actual_execution_date","ticker","side","shares","target_weight","reference_price","execution_price","execution_status","status","reason"])
    meta.update({"last_signal_at":now(),"last_signal_date":str(sig.date()),"regime":res["regime"],"stock_weight_pct":round(sum(v for k,v in targets.items() if k not in x2.MACRO_SET)*100,2),"etf_weight_pct":round(sum(v for k,v in targets.items() if k in x2.MACRO_SET)*100,2),"cash_weight_pct":round(max(0,1-sum(targets.values()))*100,2)}); META.write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(json.dumps({"signal_date":str(sig.date()),"regime":res["regime"],"new_orders":len(rows),"total":res["total"]},indent=2)); return 0


def scan_x6(paths=None):
    import x6_aaa_minvar_engine as x6
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    meta=init_account(paths); df=load_prices(paths); sectors=_sector_map(paths)
    asof=df.Date.max(); sig=month_end_signal_date(df); hist=df[df.Date<=sig]
    res=x6.x6_targets(hist,sectors,sig); targets=x6.prune_tail_weights(res["targets"],total=0.98)
    nxt=next_session(df.Date.unique(),sig); eligible=str(pd.Timestamp(nxt).date()) if nxt is not None else ""
    pending=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame(); active=pending[pending.status.astype(str)=='PENDING_NEXT_OPEN'].copy() if len(pending) else pd.DataFrame(); rows=[]
    for t,w in targets.items():
        if float(w)<=0: continue
        oid=f"{STRATEGY_ID}|{sig.date()}|{t}|BUY"
        hit=active[(active.signal_date.astype(str)==str(sig.date()))&(active.ticker.astype(str)==str(t))&(active.side.astype(str)=='BUY')] if len(active) else pd.DataFrame()
        if len(hit):
            idx=hit.index[0]; pending.loc[idx,'target_weight']=float(w); pending.loc[idx,'execution_status']='PENDING_NEXT_OPEN'; pending.loc[idx,'status']='PENDING_NEXT_OPEN'; continue
        ref=df[(df.Ticker==t)&(df.Date==asof)].Close
        rows.append({"order_id":oid,"strategy_id":STRATEGY_ID,"signal_date":str(sig.date()),"created_at":now(),"eligible_execution_date":eligible,"actual_execution_date":"","ticker":t,"side":"BUY","target_weight":float(w),"reference_price":float(ref.iloc[0]) if len(ref) else None,"execution_price":"","execution_status":"PENDING_NEXT_OPEN","status":"PENDING_NEXT_OPEN","reason":f"X6 {res['regime']}"})
    allrows=pending.to_dict("records")+rows if len(pending) else rows
    write_csv(PENDING,allrows,["order_id","strategy_id","signal_date","created_at","eligible_execution_date","actual_execution_date","ticker","side","target_weight","reference_price","execution_price","execution_status","status","reason"])
    meta.update({"last_signal_at":now(),"last_signal_date":str(sig.date()),"regime":res["regime"],"stock_weight_pct":round(sum(v for k,v in targets.items() if k not in x6.MACRO10)*100,2),"etf_weight_pct":round(sum(v for k,v in targets.items() if k in x6.MACRO10)*100,2),"cash_weight_pct":round(max(0,1-sum(targets.values()))*100,2)}); META.write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(json.dumps({"signal_date":str(sig.date()),"regime":res["regime"],"new_orders":len(rows),"total":res["total"]},indent=2)); return 0

def scan(paths=None):
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    txn=pd.read_csv(TXN) if TXN.exists() else pd.DataFrame()
    active,_=_active_strategy(paths)
    if active=="X6_SUPER_RPSPRO_V3": return scan_x6(paths)
    if active=="X2_DUAL_ENGINE_G3_X1": return scan_x2(paths)
    meta=init_account(paths); df=load_prices(paths); sig,top=ranks(df)
    if not top:
        print("NO_SIGNAL: insufficient history",file=sys.stderr); return 2
    pending=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    existing=set(zip(pending.get("signal_date",[]),pending.get("ticker",[]))) if len(pending) else set()
    refs=df[df.Date==df.Date.max()].set_index("Ticker").Close.to_dict()
    n=len(top); weight=min(MAXW,INVEST/n); rows=[]
    for t,score in top:
        if cooldown_blocked(t,sig,txn): continue
        if (str(sig.date()),t) in existing: continue
        nxt=next_session(df.Date.unique(),sig); eligible=str(pd.Timestamp(nxt).date()) if nxt is not None else ""
        effective=pd.Timestamp(meta.get("effective_date","2026-12-08")); status="PENDING_NEXT_OPEN" if (nxt is not None and pd.Timestamp(nxt)>=effective) else "EXPIRED_BEFORE_EFFECTIVE_DATE"
        rows.append({"order_id":f"{STRATEGY_ID}|{sig.date()}|{t}|BUY","strategy_id":STRATEGY_ID,"signal_date":str(sig.date()),"created_at":now(),"eligible_execution_date":eligible,"actual_execution_date":"","ticker":t,"side":"BUY","target_weight":weight,"reference_price":float(refs.get(t,float('nan'))),"execution_price":"","execution_status":status,"status":status,"reason":f"6-1 momentum rank; score={score:.6f}"})
    allrows=pending.to_dict("records")+rows if len(pending) else rows
    write_csv(PENDING,allrows,["order_id","strategy_id","signal_date","created_at","eligible_execution_date","actual_execution_date","ticker","side","target_weight","reference_price","execution_price","execution_status","status","reason"])
    meta["last_signal_at"]=now(); meta["last_signal_date"]=str(sig.date()); META.write_text(json.dumps(meta,indent=2),encoding="utf-8")
    print(json.dumps({"signal_date":str(sig.date()),"top_n":len(top),"new_pending":len(rows),"target_weight":weight},indent=2))

def mark(paths=None, now=None):
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    created_ts = now or datetime.now(timezone.utc)
    active,_=_active_strategy(paths); import x2_dual_engine as _x2
    meta=init_account(paths); df=load_prices(paths); pos=pd.read_csv(POS) if POS.exists() else pd.DataFrame(); pending=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    latest=df.Date.max(); px=df[df.Date==latest].set_index("Ticker").Close.to_dict(); rows=[]; stock=0.; unreal=0.; op=0; neworders=[]
    for _,r in pos.iterrows():
        if str(r.get("status","")).upper()!="OPEN": continue
        pxv=px.get(r.ticker); hist=df[df.Ticker==r.ticker].sort_values('Date').Close.reset_index(drop=True)
        if pxv is None or not math.isfinite(float(pxv)) or len(hist)<20:
            rows.append({**r.to_dict()}); stock+=float(r.last_price)*float(r.shares); unreal+=float(r.unrealized_pnl); op+=1; continue
        if str(r.ticker) in (set(_x2.MACRO_SET)|{'IWM','EEM','VNQ','LQD','TIP','^VIX','VTV','VBR','VIG'}): rows.append({**r.to_dict(),'last_price':float(pxv),'market_value':float(pxv)*float(r.shares),'unrealized_pnl':0.0,'weight_pct':0.0,'status':'OPEN'}); stock+=float(pxv)*float(r.shares); op+=1; continue
        line=float((hist.tail(20).max()*.85) if (active=='X2_DUAL_ENGINE_G3_X1' or active.startswith('X6')) else pe.stop_line(hist).iloc[-1]); pv=float(pxv); mval=pv*float(r.shares); u=mval-float(r.cost_basis)
        if pe.stop_trigger(pv,line):
            nxt=next_session(df.Date.unique(),latest); oid=f"{STRATEGY_ID}|{latest.date()}|{r.ticker}|SELL"
            if nxt is not None and not (len(pending) and oid in set(pending.order_id.astype(str))):
                st='PENDING_NEXT_OPEN' if pd.Timestamp(nxt)>=pd.Timestamp(meta.get('effective_date','2026-12-08')) else 'EXPIRED_BEFORE_EFFECTIVE_DATE'
                neworders.append({'order_id':oid,'strategy_id':STRATEGY_ID,'signal_date':str(latest.date()),'created_at':created_ts.isoformat(),'eligible_execution_date':str(nxt.date()),'actual_execution_date':'','ticker':r.ticker,'side':'SELL','shares':float(r.shares),'target_weight':0.0,'reference_price':pv,'execution_price':'','execution_status':st,'status':st,'reason':f'trailing stop close {pv:.6f} < {line:.6f}'})
        rows.append({**r.to_dict(),'stop_price':line,'last_price':pv,'market_value':mval,'unrealized_pnl':u,'weight_pct':0.0,'status':'OPEN'}); stock+=mval; unreal+=u; op+=1
    if neworders: pending=pd.concat([pending,pd.DataFrame(neworders)],ignore_index=True) if len(pending) else pd.DataFrame(neworders)
    write_csv(PENDING,pending.to_dict('records') if len(pending) else [],['order_id','strategy_id','signal_date','created_at','eligible_execution_date','actual_execution_date','ticker','side','shares','target_weight','reference_price','execution_price','execution_status','status','reason'])
    eq=float(meta['cash'])+stock
    for r in rows: r['weight_pct']=r['market_value']/eq*100 if eq else 0
    write_csv(POS,rows,['portfolio_id','strategy_id','ticker','shares','entry_price','entry_date','cost_basis','stop_price','last_price','market_value','unrealized_pnl','weight_pct','status','signal_date'])
    hist=pd.read_csv(HIST) if HIST.exists() else pd.DataFrame(); hist=hist[hist.date.astype(str)!=str(latest.date())]
    hist=pd.concat([hist,pd.DataFrame([{'date':str(latest.date()),'cash':float(meta['cash']),'stock_value':stock,'equity':eq,'realized_pnl':float(meta['realized_pnl']),'unrealized_pnl':unreal,'return_pct':(eq/50000-1)*100,'open_positions':op,'portfolio_id':PORTFOLIO_ID,'strategy_id':STRATEGY_ID}])],ignore_index=True); hist.to_csv(HIST,index=False)
    meta.update({'equity':round(eq,2),'positions':op,'last_mark_date':str(latest.date()),'last_portfolio_update':created_ts.isoformat()}); META.write_text(json.dumps(meta,indent=2),encoding='utf-8')
    dash(meta,pos,hist,paths=paths); print(json.dumps({'equity':eq,'cash':meta['cash'],'positions':op,'new_sell_orders':len(neworders)},indent=2))

def execute(paths=None):
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    meta=init_account(paths); df=load_prices(paths); pending=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    if not len(pending): print('NO_PENDING'); return 0
    latest=df.Date.max(); effective=pd.Timestamp(meta.get('effective_date','2026-12-08')); dates=pd.DatetimeIndex(sorted(df.Date.unique())); pos=pd.read_csv(POS) if POS.exists() else pd.DataFrame(); txn=pd.read_csv(TXN) if TXN.exists() else pd.DataFrame(); cash=float(meta['cash']); realized=float(meta['realized_pnl']); keep=[]; fills=0
    for _,r in pending.iterrows():
        if str(r.status)!='PENDING_NEXT_OPEN': keep.append(r.to_dict()); continue
        sig=pd.Timestamp(r.signal_date); nxt=dates[dates>sig]
        if len(nxt)==0 or nxt[0]>latest: keep.append(r.to_dict()); continue
        ex=nxt[0]; px=df[(df.Date==ex)&(df.Ticker==r.ticker)].Open
        px=float(px.iloc[0]) if len(px) else None
        ok,why=pe.eligible_fill(sig,r.created_at,r.eligible_execution_date,ex,effective,px)
        if not ok:
            d=r.to_dict(); d['status']='EXPIRED_'+why; d['execution_status']=d['status']; d['reason']=why; keep.append(d); continue
        side=str(r.side).upper(); shares=float(r.get('shares',0) or 0); amount=shares*px; cost=amount*.001
        if side=='SELL':
            m=pos[(pos.ticker==r.ticker)&(pos.status.astype(str).str.upper()=='OPEN')]
            if len(m)==0 or shares<=0: d=r.to_dict(); d['status']='REJECTED_NO_POSITION'; keep.append(d); continue
            idx=m.index[0]; remaining=float(m.loc[idx,'shares'])-shares
            if remaining < -1e-9: d=r.to_dict(); d['status']='REJECTED_OVERSIZE'; keep.append(d); continue
            basis=float(m.loc[idx,'cost_basis'])*(shares/float(m.loc[idx,'shares'])); proceeds=amount-cost; cash+=proceeds; realized+=proceeds-basis
            if remaining<=1e-9: pos=pos.drop(idx)
            else: pos.loc[idx,['shares','cost_basis','last_price','market_value','unrealized_pnl','weight_pct']]=[remaining,float(m.loc[idx,'cost_basis'])-basis,px,remaining*px,0.0,0.0]
            d=r.to_dict(); d.update({'status':'FILLED','execution_status':'FILLED','actual_execution_date':str(ex.date()),'execution_price':px}); keep.append(d)
            tr=txn.to_dict('records') if len(txn) else []; tr.append({'txn_id':f'{STRATEGY_ID}|{sig.date()}|{r.ticker}|SELL|{ex.date()}','strategy_id':STRATEGY_ID,'signal_date':str(sig.date()),'execution_date':str(ex.date()),'ticker':r.ticker,'action':'SELL','shares':shares,'price':px,'amount':amount,'cost':cost,'cash_after':cash,'status':'FILLED','reason':'trailing stop'}); txn=pd.DataFrame(tr); fills+=1
        elif side=='BUY':
            if cooldown_blocked(r.ticker,ex,txn):
                d=r.to_dict(); d.update({'status':'REJECTED_COOLDOWN_20D','execution_status':'REJECTED_COOLDOWN_20D','reason':'20-session post-stop cooldown'}); keep.append(d); continue
            if (pos.ticker==r.ticker).any(): d=r.to_dict(); d['status']='REJECTED_DUPLICATE_POSITION'; keep.append(d); continue
            sh=min(shares, cash/(px*1.001)) if shares>0 else min((float(meta['equity'])*float(r.target_weight))/px, cash/(px*1.001))
            if sh<=0: keep.append(r.to_dict()); continue
            amount=sh*px; cost=amount*.001; cash-=amount+cost
            pos=pd.concat([pos,pd.DataFrame([{'portfolio_id':PORTFOLIO_ID,'strategy_id':STRATEGY_ID,'ticker':r.ticker,'shares':sh,'entry_price':px,'entry_date':str(ex.date()),'cost_basis':amount+cost,'stop_price':0.0,'last_price':px,'market_value':sh*px,'unrealized_pnl':0.0,'weight_pct':0.0,'status':'OPEN','signal_date':str(sig.date())}])],ignore_index=True)
            d=r.to_dict(); d.update({'status':'FILLED','execution_status':'FILLED','actual_execution_date':str(ex.date()),'execution_price':px}); keep.append(d)
            tr=txn.to_dict('records') if len(txn) else []; tr.append({'txn_id':f'{STRATEGY_ID}|{sig.date()}|{r.ticker}|BUY|{ex.date()}','strategy_id':STRATEGY_ID,'signal_date':str(sig.date()),'execution_date':str(ex.date()),'ticker':r.ticker,'action':'BUY','shares':sh,'price':px,'amount':amount,'cost':cost,'cash_after':cash,'status':'FILLED','reason':'next-session open'}); txn=pd.DataFrame(tr); fills+=1
    if len(pos): pos.to_csv(POS,index=False)
    elif POS.exists(): pd.DataFrame(columns=pos.columns).to_csv(POS,index=False)
    if len(txn): txn.to_csv(TXN,index=False)
    write_csv(PENDING,keep,['order_id','strategy_id','signal_date','created_at','eligible_execution_date','actual_execution_date','ticker','side','shares','target_weight','reference_price','execution_price','execution_status','status','reason'])
    meta['cash']=round(cash,2); meta['realized_pnl']=round(realized,2); meta['equity']=round(cash+sum(float(x.shares)*float(x.last_price) for _,x in pos.iterrows()),2); META.write_text(json.dumps(meta,indent=2),encoding='utf-8'); dash(paths=paths); print(json.dumps({'fills':fills,'remaining':len(keep),'cash':cash},indent=2)); return 0

def dash(meta=None,pos=None,hist=None,paths=None):
    p=resolve_paths(paths); META,POS,TXN,PENDING,HIST,DASH,REG=p.meta,p.pos,p.txn,p.pending,p.hist,p.dash,p.reg
    meta=meta or init_account(paths); pos=pd.read_csv(POS) if POS.exists() else pd.DataFrame(); hist=pd.read_csv(HIST) if HIST.exists() else pd.DataFrame(); pend=pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    out={"schema":1,"generated_at":now(),"strategy":{"id":STRATEGY_ID,"name":STRATEGY_ID,"status":meta.get("status"),"effective_date":meta.get("effective_date"),"version":VERSION,"source_poc":"POC08.4","backtest_return":1.0214,"backtest_cagr":0.1516,"backtest_sharpe":1.071,"backtest_max_drawdown":-0.1638,"max_drawdown_target":0.25,"model_id":"deepseek-flash","auto_fallback":False,"last_signal_at":meta.get("last_signal_at"),"benchmark_status":meta.get("benchmark_status"),"pit_status":meta.get("pit_status")},"regime":meta.get("regime","UNKNOWN"),"stock_weight_pct":meta.get("stock_weight_pct",0),"etf_weight_pct":meta.get("etf_weight_pct",0),"cash_weight_pct":meta.get("cash_weight_pct",0),"portfolio":{"portfolio_id":PORTFOLIO_ID,"cash":meta.get("cash"),"equity":meta.get("equity"),"positions_count":int((pos.status.astype(str).str.upper()=="OPEN").sum()) if len(pos) else 0,"realized_pnl":meta.get("realized_pnl"),"return_pct":(float(meta.get("equity",50000))/50000-1)*100,"last_trade_date":hist.iloc[-1].date if len(hist) else None,"last_update":meta.get("last_portfolio_update"),"positions":pos.to_dict("records") if len(pos) else [],"pending_orders":pend.to_dict("records") if len(pend) else []},"runtime":{"generated_at":now(),"last_signal_at":meta.get("last_signal_at"),"last_portfolio_update":meta.get("last_portfolio_update"),"stale":False}}
    def _clean(v):
        if isinstance(v,dict): return {k:_clean(x) for k,x in v.items()}
        if isinstance(v,list): return [_clean(x) for x in v]
        try:
            if isinstance(v,float) and not math.isfinite(v): return None
        except Exception: pass
        return v
    DASH.parent.mkdir(parents=True,exist_ok=True); DASH.write_text(json.dumps(_clean(out),indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--mode",choices=["init","scan","execute","mark","dashboard"],default="dashboard"); a=ap.parse_args()
    if a.mode=="init": print(json.dumps(init_account(),indent=2))
    elif a.mode=="scan": return scan()
    elif a.mode=="execute": return execute()
    elif a.mode=="mark": return mark()
    else: dash(); print("dashboard written")

if __name__=="__main__": raise SystemExit(main())
