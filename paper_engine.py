"""Pure paper-account execution and accounting helpers (MOM_STOP12.5)."""
from __future__ import annotations
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
import math
import pandas as pd

NY = ZoneInfo("America/New_York")
UTC = timezone.utc

def session_open_utc(session_date):
    d = pd.Timestamp(session_date).date()
    # NYSE regular open is 09:30 America/New_York; zoneinfo handles DST.
    return datetime(d.year, d.month, d.day, 9, 30, tzinfo=NY).astimezone(UTC)

def created_before_open(created_at, session_date):
    c = pd.Timestamp(created_at)
    if c.tzinfo is None:
        return False
    return c.to_pydatetime() < session_open_utc(session_date)

def eligible_fill(signal_date, created_at, eligible_date, actual_date, effective_date, open_px):
    if open_px is None or not math.isfinite(float(open_px)) or float(open_px) <= 0:
        return False, "MISSING_OPEN"
    try:
        s = pd.Timestamp(signal_date).normalize(); e = pd.Timestamp(eligible_date).normalize()
        a = pd.Timestamp(actual_date).normalize(); eff = pd.Timestamp(effective_date).normalize()
    except Exception:
        return False, "BAD_DATE"
    if a != e or a <= s or a < eff:
        return False, "INVALID_TIMING"
    if not created_before_open(created_at, a):
        return False, "CREATED_AFTER_OPEN"
    return True, "OK"

def stop_line(closes):
    s = pd.Series(closes, dtype=float)
    return s.rolling(20, min_periods=20).max() * 0.875

def stop_trigger(close, line):
    return bool(pd.notna(close) and pd.notna(line) and float(close) < float(line))

def apply_buy(cash, shares, px, cost_bps=10):
    amount = float(shares) * float(px); cost = amount * cost_bps / 10000.0
    if amount + cost > float(cash) + 1e-9:
        return None
    return {"cash": float(cash) - amount - cost, "amount": amount, "cost": cost, "shares": float(shares)}

def apply_sell(cash, shares, cost_basis, px, cost_bps=10):
    amount = float(shares) * float(px); cost = amount * cost_bps / 10000.0
    proceeds = amount - cost; realized = proceeds - float(cost_basis)
    return {"cash": float(cash) + proceeds, "proceeds": proceeds, "cost": cost, "realized": realized}

def equity(cash, positions):
    return float(cash) + sum(float(x["shares"]) * float(x["last_price"]) for x in positions)
