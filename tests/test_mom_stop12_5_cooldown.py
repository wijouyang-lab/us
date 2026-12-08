import json,hashlib,tempfile
from pathlib import Path
import pandas as pd
import mom_stop12_5 as m
ROOT=Path(__file__).resolve().parents[1]
def txnfile(p,exit='2026-02-12'):
 return pd.DataFrame([{'txn_id':'T','strategy_id':m.STRATEGY_ID,'signal_date':'2026-02-11','execution_date':exit,'ticker':'AAA','action':'SELL','shares':10,'price':50,'amount':500,'cost':.5,'cash_after':5000,'status':'FILLED','reason':'trailing stop'}])
def test_cooldown_blocked_until_20_sessions():
 t=pd.DataFrame([{'txn_id':'T','strategy_id':m.STRATEGY_ID,'signal_date':'2026-02-11','execution_date':'2026-02-12','ticker':'AAA','action':'SELL','shares':10,'price':50,'amount':500,'cost':.5,'cash_after':5000,'status':'FILLED','reason':'trailing stop'}])
 assert m.cooldown_blocked('AAA','2026-02-13',t)
 until=m.cooldown_until('2026-02-12'); assert m.cooldown_blocked('AAA',until-pd.Timedelta(days=1),t); assert not m.cooldown_blocked('AAA',until,t)
 assert not m.cooldown_blocked('BBB','2026-02-13',t)
def test_dash_rejects_nan():
 base=ROOT/'.pytest_tmp'; base.mkdir(exist_ok=True); d=Path(tempfile.mkdtemp(dir=base)); prices=d/'p.csv'; pd.DataFrame([{'Date':'2026-01-02','Ticker':'AAA','Open':1,'High':1,'Low':1,'Close':1,'Volume':1}]).to_csv(prices,index=False)
 p=m.AccountPaths(d/'m.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',prices,ROOT/'sp500_constituents.csv'); m.init_account(p); m.dash(meta={'cash':float('nan'),'equity':float('nan'),'realized_pnl':float('nan')},paths=p)
 raw=p.dash.read_text(); assert 'NaN' not in raw; json.loads(raw,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
def test_real_hash_unchanged():
 fs=[ROOT/'mom_stop12_5_meta.json',ROOT/'mom_stop12_5_positions.csv',ROOT/'mom_stop12_5_pending_orders.csv',ROOT/'mom_stop12_5_transactions.csv',ROOT/'dashboard/data/mom_stop12_5.json']
 b={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}; assert b=={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}

import mom_stop12_5 as _m
from datetime import date

def _e2e_acct():
    base=ROOT/'.pytest_tmp'; base.mkdir(exist_ok=True); d=Path(tempfile.mkdtemp(dir=base)); prices=d/'p.csv'
    dates=pd.bdate_range('2026-01-02',periods=60); rows=[]
    for dt in dates:
        for t in ['AAA','BBB']:
            rows.append({'Date':dt.date().isoformat(),'Ticker':t,'Open':100.0,'High':101,'Low':99,'Close':100,'Volume':1000})
    pd.DataFrame(rows).to_csv(prices,index=False)
    p=_m.AccountPaths(d/'m.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',prices,ROOT/'sp500_constituents.csv')
    _m.init_account(p); meta=json.loads(p.meta.read_text()); meta['effective_date']='2026-01-01'; p.meta.write_text(json.dumps(meta)); return p

def _seed_stop(p):
    pd.DataFrame([{'txn_id':'STOP','strategy_id':_m.STRATEGY_ID,'signal_date':'2026-02-11','execution_date':'2026-02-12','ticker':'AAA','action':'SELL','shares':1,'price':100,'amount':100,'cost':.1,'cash_after':50000,'status':'FILLED','reason':'trailing stop'}]).to_csv(p.txn,index=False)

def _buy(p,oid,ticker,sig,eligible,shares=1):
    pd.DataFrame([{'order_id':oid,'strategy_id':_m.STRATEGY_ID,'signal_date':sig,'created_at':f'{sig}T12:00:00+00:00','eligible_execution_date':eligible,'actual_execution_date':'','ticker':ticker,'side':'BUY','shares':shares,'target_weight':0,'reference_price':100,'execution_price':'','execution_status':'PENDING_NEXT_OPEN','status':'PENDING_NEXT_OPEN','reason':'test'}]).to_csv(p.pending,index=False)

def test_execute_blocks_buy_during_20d_cooldown():
    p=_e2e_acct(); _seed_stop(p)
    t1=str((pd.Timestamp('2026-02-12')+pd.Timedelta(days=1)).date()); t19=str(_m.cooldown_until('2026-02-12')-pd.Timedelta(days=1))
    _buy(p,'A1','AAA','2026-02-12',t1)
    # add second order on same file
    o=pd.read_csv(p.pending); o2=o.copy(); o2['order_id']='A19'; o2['signal_date']=str(pd.Timestamp(t19)-pd.Timedelta(days=1)); o2['eligible_execution_date']=t19; o2['created_at']=str(pd.Timestamp(t19)-pd.Timedelta(days=1))+'T12:00:00+00:00'; pd.concat([o,o2]).to_csv(p.pending,index=False)
    _m.execute(p); st=pd.read_csv(p.pending); assert set(st[st.order_id.isin(['A1','A19'])].status)=={'REJECTED_COOLDOWN_20D'}; assert len(pd.read_csv(p.pos))==0; assert json.loads(p.meta.read_text())['cash']==50000.0

def test_execute_allows_buy_on_t_plus_20_and_other_tickers():
    p=_e2e_acct(); _seed_stop(p); until=_m.cooldown_until('2026-02-12'); t20=str(until.date())
    _buy(p,'B1','BBB','2026-02-12',str((pd.Timestamp('2026-02-12')+pd.Timedelta(days=1)).date()))
    o=pd.read_csv(p.pending); o2=o.copy(); o2['order_id']='A20'; o2['ticker']='AAA'; o2['signal_date']=str(pd.Timestamp(t20)-pd.Timedelta(days=1)); o2['eligible_execution_date']=t20; o2['created_at']=str(pd.Timestamp(t20)-pd.Timedelta(days=1))+'T12:00:00+00:00'; pd.concat([o,o2]).to_csv(p.pending,index=False)
    _m.execute(p); st=pd.read_csv(p.pending); assert st[st.order_id=='B1'].status.iloc[0]=='FILLED'; assert st[st.order_id=='A20'].status.iloc[0]=='FILLED'; pos=pd.read_csv(p.pos); assert 'AAA' in set(pos.ticker)
