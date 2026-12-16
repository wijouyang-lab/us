import json,tempfile
from pathlib import Path
import numpy as np,pandas as pd
import x2_dual_engine as x2
ROOT=Path(__file__).resolve().parents[1]
def make(regime='bull'):
    dates=pd.bdate_range('2023-01-02',periods=300); rows=[]
    for t in ['AAA','BBB','CCC','DDD']:
        for i,d in enumerate(dates):
            px=(100+i*.08) if (regime=='bull' or t in ['AAA','BBB']) else (120-i*.05)
            rows.append({'Date':d.date().isoformat(),'Ticker':t,'Open':px,'High':px*1.01,'Low':px*.99,'Close':px,'Volume':1000})
    macro={'SPY':(120,80) if regime=='bear' else (100,120),'QQQ':(100,130),'GLD':(100,110),'TLT':(100,90),'IEF':(100,95),'DBC':(100,105),'EFA':(100,102),'SHY':(100,101)}
    for t,(a,b) in macro.items():
        for i,d in enumerate(dates): rows.append({'Date':d.date().isoformat(),'Ticker':t,'Open':a+i*(b-a)/299,'High':a+i*(b-a)/299,'Low':a+i*(b-a)/299,'Close':a+i*(b-a)/299,'Volume':1000})
    return pd.DataFrame(rows)
def test_bull_caps():
    df=make('bull'); r=x2.combined_targets(df,{'AAA':'Tech','BBB':'Tech','CCC':'Health','DDD':'Health'},df.Date.max()); assert r['regime']=='BULL_OFFENSIVE'; assert r['total']<=.980001; assert sum(v for k,v in r['targets'].items() if k in ['AAA','BBB'])<=.300001
def test_bear_reduces_stocks():
    df=make('bear'); r=x2.combined_targets(df,{'AAA':'Tech','BBB':'Tech','CCC':'Health','DDD':'Health'},df.Date.max()); assert r['regime']=='BEAR_DEFENSIVE'; assert sum(v for k,v in r['targets'].items() if k in ['AAA','BBB','CCC','DDD'])<=.175001; assert 'GLD' in r['targets'] or 'IEF' in r['targets'] or 'SHY' in r['targets']
def test_registry_archive_7():
    d=json.loads((ROOT/'strategy_registry.json').read_text()); assert d['active_strategy_id'] in ('X15_APEX','X16_THERM'); assert len(d['strategy_archive'])>=18
def test_lab_page(): assert 'strategy_archive' in (ROOT/'strategy_lab.html').read_text() and 'X2' in (ROOT/'strategy_registry.json').read_text()

import tempfile,hashlib
import mom_stop12_5 as m

def _acct(days=280):
    base=ROOT/'.pytest_tmp'; base.mkdir(exist_ok=True); d=Path(tempfile.mkdtemp(dir=base)); pf=d/'p.csv'; rows=[]
    dates=pd.bdate_range('2024-01-02',periods=days)
    for t,tick in [('AAA',0),('QQQ',0),('GLD',0)]:
        for i,dt in enumerate(dates):
            px=100+i*.15 if t=='AAA' else 100+i*.05
            if i==len(dates)-1: px*=.70
            rows.append({'Date':dt.date().isoformat(),'Ticker':tick or t,'Open':px,'High':px*1.01,'Low':px*.99,'Close':px,'Volume':1000})
    pd.DataFrame(rows).to_csv(pf,index=False)
    p=m.AccountPaths(d/'meta.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',pf,ROOT/'sp500_constituents.csv'); m.init_account(p); return p

def test_x2_mark_15pct_stock_stop_ignores_etfs():
    p=_acct(); rows=[{'portfolio_id':'US-50000-001','strategy_id':m.STRATEGY_ID,'ticker':t,'shares':1,'entry_price':100,'entry_date':'2024-01-02','cost_basis':100,'stop_price':0,'last_price':100,'market_value':100,'unrealized_pnl':0,'weight_pct':0,'status':'OPEN','signal_date':'2024-01-02'} for t in ['AAA','QQQ','GLD']]
    pd.DataFrame(rows).to_csv(p.pos,index=False)
    m.mark(p); o=pd.read_csv(p.pending); sells=o[o.side=='SELL']; assert len(sells)==1 and sells.ticker.iloc[0]=='AAA'; assert not set(sells.ticker)&{'QQQ','GLD'}

def test_x2_execute_enforces_20d_stop_cooldown():
    p=_acct(); m.init_account(p); pd.DataFrame([{'txn_id':'T','strategy_id':m.STRATEGY_ID,'signal_date':'2024-02-01','execution_date':'2024-02-02','ticker':'AAA','action':'SELL','shares':1,'price':100,'amount':100,'cost':.1,'cash_after':50000,'status':'FILLED','reason':'trailing stop'}]).to_csv(p.txn,index=False)
    pd.DataFrame([{'order_id':'B','strategy_id':m.STRATEGY_ID,'signal_date':'2024-02-02','created_at':'2024-02-02T12:00:00+00:00','eligible_execution_date':'2024-02-05','actual_execution_date':'','ticker':'AAA','side':'BUY','shares':1,'target_weight':0,'reference_price':100,'execution_price':'','execution_status':'PENDING_NEXT_OPEN','status':'PENDING_NEXT_OPEN','reason':'test'}]).to_csv(p.pending,index=False)
    meta=json.loads(p.meta.read_text()); meta['effective_date']='2024-01-01'; p.meta.write_text(json.dumps(meta)); m.execute(p); o=pd.read_csv(p.pending); assert o[o.order_id=='B'].status.iloc[0].startswith('REJECTED_COOLDOWN')

def test_x2_full_chain_scan_execute_mark_dash_and_sha256():
    import hashlib,tempfile,json
    from datetime import datetime,timezone
    fs=[ROOT/'mom_stop12_5_meta.json',ROOT/'mom_stop12_5_positions.csv',ROOT/'mom_stop12_5_pending_orders.csv',ROOT/'mom_stop12_5_transactions.csv',ROOT/'dashboard/data/mom_stop12_5.json']
    before={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}
    d=Path(tempfile.mkdtemp(dir=ROOT/'.pytest_tmp')); dates=pd.bdate_range('2024-01-02',periods=320); rows=[]
    for t in ['AAPL','MSFT','JPM','XOM']:
        for i,dt in enumerate(dates):
            px=100+i*.12; rows.append({'Date':dt.date().isoformat(),'Ticker':t,'Open':px,'High':px*1.01,'Low':px*.99,'Close':px,'Volume':1000})
    macro={'SPY':(100,150),'QQQ':(100,160),'GLD':(100,120),'TLT':(100,90),'IEF':(100,95),'DBC':(100,105),'EFA':(100,110),'SHY':(100,101)}
    for t,(a,b) in macro.items():
        for i,dt in enumerate(dates): rows.append({'Date':dt.date().isoformat(),'Ticker':t,'Open':a+i*(b-a)/319,'High':a+i*(b-a)/319,'Low':a+i*(b-a)/319,'Close':a+i*(b-a)/319,'Volume':1000})
    pf=d/'p.csv'; pd.DataFrame(rows).to_csv(pf,index=False)
    p=m.AccountPaths(d/'meta.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',pf,ROOT/'sp500_constituents.csv'); m.init_account(p)
    meta=json.loads(p.meta.read_text()); meta['effective_date']='2024-01-01'; p.meta.write_text(json.dumps(meta))
    old=m.now; m.now=lambda:'2025-02-28T21:00:00+00:00'
    try: m.scan(p)
    finally: m.now=old
    m.execute(p); m.mark(p,now=datetime(2025,3,3,21,tzinfo=timezone.utc)); m.execute(p); m.dash(paths=p)
    out=json.loads(p.dash.read_text()); assert out['strategy']['id'] in ('X2_DUAL_ENGINE_G3_X1','X6_SUPER_RPSPRO_V3','X11_APEX','X12_GROWTH','X12_APEX','X12_PIT','X14_GROWTH','X14_APEX','X14_PIT','X15_APEX','X15_GROWTH','X15_HAR3','X16_THERM'); assert 'regime' in out and 'stock_weight_pct' in out and 'etf_weight_pct' in out
    pos=pd.read_csv(p.pos); meta=json.loads(p.meta.read_text()); assert abs(meta['equity']-(meta['cash']+float(pos.market_value.sum())))<.01
    assert json.loads((ROOT/'strategy_registry.json').read_text())['active_strategy_id'] in ('X15_APEX','X16_THERM')
    assert {str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}==before
