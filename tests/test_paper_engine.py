import pandas as pd
from datetime import datetime, timezone
import paper_engine as e

def test_stop_line_20day():
    assert abs(float(e.stop_line(range(1,21)).iloc[-1])-20*.875)<1e-12

def test_stop_trigger():
    assert e.stop_trigger(87,100); assert not e.stop_trigger(101,100)

def test_created_before_open_after_open_rejected():
    d='2026-12-01'; created=datetime(2026,12,1,14,31,tzinfo=timezone.utc) # 09:31 ET
    assert not e.created_before_open(created,d)

def test_created_before_open_ok():
    d='2026-12-01'; created=datetime(2026,12,1,12,0,tzinfo=timezone.utc)
    assert e.created_before_open(created,d)

def test_eligible_rejects_backfill():
    ok,why=e.eligible_fill('2026-11-30','2026-11-30T21:00:00+00:00','2026-12-01','2026-12-02','2026-11-01',10)
    assert not ok and why=='INVALID_TIMING'

def test_eligible_accepts_next_open():
    ok,why=e.eligible_fill('2026-11-30','2026-11-30T21:00:00+00:00','2026-12-01','2026-12-01','2026-11-01',10)
    assert ok and why=='OK'

def test_missing_open_fail_closed():
    assert not e.eligible_fill('2026-11-30','2026-11-30T21:00:00+00:00','2026-12-01','2026-12-01','2026-11-01',None)[0]

def test_buy_cash_and_cost():
    r=e.apply_buy(50000,100,100); assert abs(r['cash']-39990.0)<1e-9

def test_buy_insufficient_cash():
    assert e.apply_buy(5000,100,100) is None

def test_sell_realized_and_cost():
    r=e.apply_sell(1000,100,8000,100); assert abs(r['realized']-1990.0)<1e-9

def test_equity_identity():
    assert e.equity(100, [{'shares':2,'last_price':50}])==200

def test_dst_summer_open():
    assert e.session_open_utc('2026-07-01').hour==13

def test_dst_winter_open():
    assert e.session_open_utc('2026-12-01').hour==14

def test_dst_after_open_rejected_summer():
    bad=datetime(2026,7,1,13,31,tzinfo=timezone.utc); assert not e.created_before_open(bad,'2026-07-01')

def test_no_sell_when_close_above_stop():
    assert not e.stop_trigger(101,100)

def test_sell_above_stop():
    assert e.stop_trigger(99.9,100)
