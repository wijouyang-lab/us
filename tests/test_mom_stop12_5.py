import json, math
from pathlib import Path
import pandas as pd
import mom_stop12_5 as s

def test_signal_month_complete():
    df=s.load_prices(); d=s.month_end_signal_date(df); assert d < df.Date.max() and d.month != df.Date.max().month

def test_top50():
    df=s.load_prices(); sig,top=s.ranks(df); assert sig==pd.Timestamp('2026-11-30'); assert len(top)==50

def test_stop_width():
    assert s.STOP==0.875

def test_meta_cash_preserved():
    m=json.loads(Path('mom_stop12_5_meta.json').read_text()); assert m['cash']==49824.92 and m['equity']==49824.92 and m['realized_pnl']==-175.08

def test_registry_active():
    r=json.loads(Path('strategy_registry.json').read_text()); assert r['active_strategy_id']=='MOM_STOP12_5' and r['status']=='ACTIVE_PAPER_STRATEGY'

def test_pending_50():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); assert len(p)==50 and p.order_id.nunique()==50

def test_no_duplicate_pending():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); assert not p.duplicated(['signal_date','ticker','side']).any()

def test_no_positions():
    p=pd.read_csv('mom_stop12_5_positions.csv'); assert len(p)==0

def test_dashboard_contract():
    d=json.loads(Path('dashboard/data/mom_stop12_5.json').read_text()); assert d['strategy']['name']=='MOM_STOP12.5'; assert d['portfolio']['pending_orders']

def test_dashboard_ui():
    s=Path('index.html').read_text(); assert 'Active Strategy: MOM_STOP12.5' in s and 'mom_stop12_5.js' in s

def test_scan_schedule_and_step():
    s=Path('.github/workflows/scan.yml').read_text(); assert 'schedule:' in s and 'mom_stop12_5.py --mode scan' in s

def test_review_engine_step():
    s=Path('.github/workflows/review.yml').read_text(); assert 'mom_stop12_5.py --mode mark' in s and 'mom_stop12_5_meta.json' in s

def test_old_core_files_not_modified_by_module():
    # module only targets mom_stop12_5_* and separate registry/dashboard payload
    assert 'portfolio_50000_meta.json' not in Path('mom_stop12_5.py').read_text()

def test_no_evolve_workflow():
    assert not Path('.github/workflows/evolve.yml').exists()
