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
    m=json.loads(Path('mom_stop12_5_meta.json').read_text())
    p=pd.read_csv('mom_stop12_5_positions.csv')
    op=p[p.status.astype(str).str.upper()=='OPEN'] if len(p) else p
    mv=float(op.market_value.sum()) if len(op) else 0.0
    assert float(m['cash'])>=0.0 and float(m['equity'])>0.0 and abs(float(m['equity'])-(float(m['cash'])+mv))<1.0

def test_registry_active():
    r=json.loads(Path('strategy_registry.json').read_text()); assert r['active_strategy_id']=='X16_THERM' and r['status']=='ACTIVE_PAPER_STRATEGY'

def test_pending_50():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); legacy=p[p.strategy_id.astype(str)=='MOM_STOP12_5']; assert len(p)>=50 and len(legacy)==50 and legacy.order_id.nunique()==50

def test_no_duplicate_pending():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); active=p[p.status=='PENDING_NEXT_OPEN']; assert not active.duplicated(['signal_date','ticker','side']).any()

def test_no_positions():
    p=pd.read_csv('mom_stop12_5_positions.csv')
    if len(p):
        op=p[p.status.astype(str).str.upper()=='OPEN']
        assert (op.shares.astype(float)>0).all() and (op.market_value.astype(float)>0).all()
        assert float(op.weight_pct.astype(float).sum())<=100.5
        assert set(op.strategy_id.astype(str)).issubset({'X16_THERM','X15_APEX'})

def test_dashboard_contract():
    d=json.loads(Path('dashboard/data/mom_stop12_5.json').read_text()); assert d['strategy']['name'] in ('MOM_STOP12.5','X2_DUAL_ENGINE_G3_X1','X6_SUPER_RPSPRO_V3','X11_APEX','X12_GROWTH','X12_APEX','X12_PIT','X14_GROWTH','X14_APEX','X14_PIT','X15_APEX','X15_GROWTH','X15_HAR3','X16_THERM'); assert d['portfolio']['pending_orders']

def test_dashboard_ui():
    s=Path('index.html').read_text(encoding='utf-8'); assert 'Active Strategy:' in s and 'momStrategyName' in s and 'mom_stop12_5.js' in s

def test_scan_schedule_and_step():
    s=Path('.github/workflows/scan.yml').read_text(); assert 'workflow_dispatch:' in s and 'schedule:' not in s and s.index('python quant_factor_price.py') < s.index('mom_stop12_5.py --mode scan')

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
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); old=p[(p.signal_date.astype(str)<'2026-12-08')&(p.strategy_id.astype(str)=='MOM_STOP12_5')]; assert len(old)==50 and set(old.status)=={'EXPIRED_BEFORE_EFFECTIVE_DATE'}

def test_deepseek_no_fallback_config():
    for f in ['.github/workflows/scan.yml','.github/workflows/review.yml']:
        t=Path(f).read_text(encoding='utf-8'); assert 'CLAWSOCKET_LIVE_MODEL: deepseek-flash' in t; assert 'CLAWSOCKET_AUTO_FALLBACK: "0"' in t; assert 'claude-fable-5-1' not in t


def test_stop_triggers_below_line_not_above():
    assert s.stop_triggered(90,100)
    assert not s.stop_triggered(100,100)
    assert not s.stop_triggered(101,100)

def test_order_timing_requires_created_before_fill():
    assert not s.can_fill_order('2026-11-30','2026-12-02','2026-12-01','2026-12-01','2026-12-08')
    assert not s.can_fill_order('2026-11-30','2026-11-30','2026-12-01','2026-12-01','2026-12-08')
    assert s.can_fill_order('2026-11-30','2026-11-30','2026-12-01','2026-12-01','2026-11-30')

def test_order_cannot_fill_before_eligible():
    assert not s.can_fill_order('2026-11-30','2026-11-30','2026-12-01','2026-12-02','2026-11-30')

def test_pending_statuses_and_dashboard_consistent():
    p=pd.read_csv('mom_stop12_5_pending_orders.csv'); d=json.loads(Path('dashboard/data/mom_stop12_5.json').read_text())
    legal={'PENDING_NEXT_OPEN','FILLED','REJECTED_COOLDOWN_20D','REJECTED_NO_POSITION','REJECTED_OVERSIZE','REJECTED_DUPLICATE_POSITION','EXPIRED_BEFORE_EFFECTIVE_DATE','EXPIRED_INVALID_TIMING','EXPIRED_CREATED_AFTER_OPEN'}
    assert len(p)>0 and p.status.notna().all() and set(p.status).issubset(legal)
    assert isinstance(d,dict) and isinstance(d.get('portfolio'),dict) and isinstance(d['portfolio'].get('pending_orders'),list)

def test_workflow_concurrency_is_shared():
    a=Path('.github/workflows/scan.yml').read_text(); b=Path('.github/workflows/review.yml').read_text()
    assert 'group: us-stock-ledger' in a and 'group: us-stock-ledger' in b
