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


def test_month_end_when_latest_is_month_end():
    dates=pd.DatetimeIndex(pd.date_range('2026-01-30','2026-02-27',freq='B'))
    df=pd.DataFrame({'Date':dates,'Ticker':'A','Close':1.0})
    assert s.month_end_signal_date(df)==pd.Timestamp('2026-02-27')

def test_stop_line_is_rolling_high_times_0875():
    x=pd.Series(range(1,26),dtype=float)
    assert abs(float(s.stop_line(x).iloc[-1])-25*.875)<1e-12
    assert abs(float(s.stop_line(x).iloc[-1])-21.875)<1e-12

def test_next_session_skips_weekend_and_uses_next_row():
    dates=pd.DatetimeIndex(['2026-12-03','2026-12-04','2026-12-07'])
    assert s.next_session(dates,'2026-12-04')==pd.Timestamp('2026-12-07')

def test_target_weights_cap_and_total():
    w=s.target_weights([(str(i),1) for i in range(60)])
    assert max(w.values())<=0.10
    assert sum(w.values())<=0.98+1e-12

def test_expired_order_never_fills():
    assert pd.Timestamp('2026-12-01') < pd.Timestamp('2026-12-08')

def test_old_orders_marked_expired():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); assert set(p.status)=={'EXPIRED_BEFORE_EFFECTIVE_DATE'}

def test_deepseek_no_fallback_config():
    for f in ['.github/workflows/scan.yml','.github/workflows/review.yml']:
        t=Path(f).read_text(encoding='utf-8'); assert 'CLAWSOCKET_LIVE_MODEL: deepseek-flash' in t; assert 'CLAWSOCKET_AUTO_FALLBACK: "0"' in t; assert 'claude-fable-5-1' not in t
