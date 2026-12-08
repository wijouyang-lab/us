import json, tempfile
from pathlib import Path
import pandas as pd
import mom_stop12_5 as m

ROOT=Path(__file__).resolve().parents[1]
def acct():
 d=Path(tempfile.mkdtemp(dir=ROOT/'.pytest_tmp')); prices=d/'prices.csv'
 dates=pd.bdate_range('2026-01-02',periods=30); rows=[]
 for i,dt in enumerate(dates):
  px=100+i
  rows.append({'Date':dt.date().isoformat(),'Ticker':'AAA','Open':px+1,'High':px+2,'Low':px-1,'Close':px,'Volume':1000})
 pd.DataFrame(rows).to_csv(prices,index=False)
 return m.AccountPaths(d/'meta.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',prices,ROOT/'sp500_constituents.csv')

def seed_pos(p,shares=10,cost=1000):
 pd.DataFrame([{'portfolio_id':'US-50000-001','strategy_id':'MOM_STOP12_5','ticker':'AAA','shares':shares,'entry_price':100.0,'entry_date':'2026-01-02','cost_basis':cost,'stop_price':0.0,'last_price':100.0,'market_value':1000.0,'unrealized_pnl':0.0,'weight_pct':0.0,'status':'OPEN','signal_date':'2026-01-02'}]).to_csv(p.pos,index=False)

def test_partial_sell_accounting():
 p=acct(); m.init_account(p); _m=json.loads(p.meta.read_text()); _m['effective_date']='2026-01-01'; p.meta.write_text(json.dumps(_m)); seed_pos(p,10,1000)
 pd.DataFrame([{'order_id':'X|2026-02-12|AAA|SELL','strategy_id':'MOM_STOP12_5','signal_date':'2026-02-11','created_at':'2026-02-11T12:00:00+00:00','eligible_execution_date':'2026-02-12','actual_execution_date':'','ticker':'AAA','side':'SELL','shares':5.0,'target_weight':0.0,'reference_price':100,'execution_price':'','execution_status':'PENDING_NEXT_OPEN','status':'PENDING_NEXT_OPEN','reason':'test'}]).to_csv(p.pending,index=False)
 m.execute(p); pos=pd.read_csv(p.pos); meta=json.loads(p.meta.read_text())
 assert abs(float(pos.shares.iloc[0])-5)<1e-9 and pos.status.iloc[0]=='OPEN'
 assert abs(meta['cash']-50649.35)<1e-6
 assert abs(float(pos.cost_basis.iloc[0])-500.0)<1e-9
 assert abs(meta['realized_pnl']-149.35)<1e-6
 pend=pd.read_csv(p.pending); assert pend.status.iloc[0]=='FILLED'
 tx=pd.read_csv(p.txn); assert len(tx)==1 and tx.action.iloc[0]=='SELL' and abs(float(tx.cost.iloc[0])-.65)<1e-9

def test_full_sell_closed_and_idempotent():
 p=acct(); m.init_account(p); _m=json.loads(p.meta.read_text()); _m['effective_date']='2026-01-01'; p.meta.write_text(json.dumps(_m)); seed_pos(p,10,1000)
 pd.DataFrame([{'order_id':'X|2026-02-12|AAA|SELL','strategy_id':'MOM_STOP12_5','signal_date':'2026-02-11','created_at':'2026-02-11T12:00:00+00:00','eligible_execution_date':'2026-02-12','actual_execution_date':'','ticker':'AAA','side':'SELL','shares':10.0,'target_weight':0.0,'reference_price':100,'execution_price':'','execution_status':'PENDING_NEXT_OPEN','status':'PENDING_NEXT_OPEN','reason':'test'}]).to_csv(p.pending,index=False)
 m.execute(p); assert len(pd.read_csv(p.pos))==0
 m.execute(p); assert len(pd.read_csv(p.txn))==1


def _meta_effective(p):
    x=json.loads(p.meta.read_text()); x['effective_date']='2026-01-01'; p.meta.write_text(json.dumps(x))

def test_mark_stop_triggers_next_xnys_session():
    p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000)
    d=pd.read_csv(p.price_file); d.loc[d.index[-1],'Close']=50.0; d.to_csv(p.price_file,index=False)
    m.mark(p); o=pd.read_csv(p.pending); assert len(o)==1 and o.side.iloc[0]=='SELL'
    assert o.eligible_execution_date.iloc[0]==str(m.next_session(d.Date.unique(),d.Date.max()).date())
    m.mark(p); assert len(pd.read_csv(p.pending))==1

def test_mark_no_stop_no_sell():
    p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000)
    m.mark(p); assert len(pd.read_csv(p.pending))==0

def test_mark_less_than_20_sessions_fail_closed():
    p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000)
    d=pd.read_csv(p.price_file); d=d[d.Date>='2026-02-03']; d.to_csv(p.price_file,index=False)
    m.mark(p); assert len(pd.read_csv(p.pending))==0


def _sell_order(p,created='2026-02-11T12:00:00+00:00',eligible='2026-02-12',shares=10.0):
 pd.DataFrame([{'order_id':'X|2026-02-11|AAA|SELL','strategy_id':'MOM_STOP12_5','signal_date':'2026-02-11','created_at':created,'eligible_execution_date':eligible,'actual_execution_date':'','ticker':'AAA','side':'SELL','shares':shares,'target_weight':0.0,'reference_price':100,'execution_price':'','execution_status':'PENDING_NEXT_OPEN','status':'PENDING_NEXT_OPEN','reason':'test'}]).to_csv(p.pending,index=False)

def test_execute_rejects_after_open_est():
 p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000); _sell_order(p,created='2026-02-12T14:35:00+00:00')
 m.execute(p); assert len(pd.read_csv(p.txn))==0 and pd.read_csv(p.pos).shares.iloc[0]==10; assert pd.read_csv(p.pending).status.iloc[0].startswith('EXPIRED_')

def test_execute_rejects_after_open_edt():
 p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000); _sell_order(p,created='2026-07-07T13:35:00+00:00',eligible='2026-07-07')
 m.execute(p); assert len(pd.read_csv(p.txn))==0 and pd.read_csv(p.pos).shares.iloc[0]==10

def test_execute_missing_open_fail_closed():
 p=acct(); m.init_account(p); _meta_effective(p); seed_pos(p,10,1000); d=pd.read_csv(p.price_file); d.loc[d.index[-1],'Open']=float('nan'); d.to_csv(p.price_file,index=False); _sell_order(p)
 m.execute(p); assert len(pd.read_csv(p.txn))==0 and pd.read_csv(p.pos).shares.iloc[0]==10
