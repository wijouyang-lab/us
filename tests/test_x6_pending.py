import json,shutil,tempfile
from pathlib import Path
import pandas as pd
import mom_stop12_5 as m
ROOT=Path(__file__).resolve().parents[1]
def acct(extra=()):
    base=ROOT/'.pytest_tmp'; base.mkdir(exist_ok=True); d=Path(tempfile.mkdtemp(dir=base)); shutil.copy(ROOT/'quant_factor_price_history.csv',d/'p.csv')
    p=m.AccountPaths(d/'m.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',d/'p.csv',ROOT/'sp500_constituents.csv')
    m.init_account(p); r=json.loads(p.reg.read_text()); r['active_strategy_id']='X6_SUPER_RPSPRO_V3'; p.reg.write_text(json.dumps(r)); meta=json.loads(p.meta.read_text()); meta['effective_date']='2026-01-01'; p.meta.write_text(json.dumps(meta)); return p
def test_scan_x6_ignores_expired_pending_dedup():
    p=acct(); pd.DataFrame([{'order_id':'OLD|SHY','strategy_id':m.STRATEGY_ID,'signal_date':'2026-11-30','created_at':'2026-01-01T00:00:00+00:00','eligible_execution_date':'2026-12-01','actual_execution_date':'','ticker':'SHY','side':'BUY','target_weight':.5,'reference_price':80,'execution_price':'','execution_status':'EXPIRED_INVALID_TIMING','status':'EXPIRED_INVALID_TIMING','reason':'x'}]).to_csv(p.pending,index=False)
    old=m.now; m.now=lambda:'2026-11-30T21:00:00+00:00'
    try: m.scan(p)
    finally: m.now=old
    o=pd.read_csv(p.pending); assert 'SHY' in set(o[o.status=='PENDING_NEXT_OPEN'].ticker)
def test_scan_x6_pending_weights_match_target():
    p=acct(); old=m.now; m.now=lambda:'2026-11-30T21:00:00+00:00'
    try: m.scan(p)
    finally: m.now=old
    o=pd.read_csv(p.pending); a=o[o.status=='PENDING_NEXT_OPEN']; meta=json.loads(p.meta.read_text()); assert len(a)>=1; assert abs(a.target_weight.sum()-(1-meta['cash_weight_pct']/100))<1e-6 or abs(a.target_weight.sum()-.98)<1e-6
