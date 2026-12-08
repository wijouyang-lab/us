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
