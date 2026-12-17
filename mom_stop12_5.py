#!/usr/bin/env python3
"""Active paper strategy engine (US-50000-001), independent of Core_Dragon.

Primary live strategy: X15_APEX (R75_P0_A8_EXACT) via x15_engine.py:
- COMP_PEAD (28% VCP + 24% Clenow R^2 + 28% Idio-IVOL + 20% PEAD_SUV + Anti-Dist Veto)
- Barra 10-GICS-Sector ETF Factor Prior + 85% Downside Semi-Covariance Optimizer (126d causal beta)
- CTA_V3 Shrunk Minimum-Variance across passing sovereign buckets (Metals / Rates / USD / Commodities)
- Multi-Horizon (50% 40d + 50% 126d) Cross-Asset Tangency (25-55% CTA_V3) + Calm-Bull BAB_MV Recycle + LQD/IEF Credit Guard
- +-1.5% SPY vs SMA200 hysteresis bull/bear gate + 3-day confirmed Bear-Purge
- Vol-adaptive trailing stop: clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear
- Hard caps: 10% single stock, 25% GICS sector, 98% max total exposure (2% cash buffer)
- Causal VolCap (12% rate-hike / 13% normal) + All-Weather Haven Routing (60%/65%)
- Signal at close, execute next session open (no look-ahead, zero leverage).
Preserves X14_*, X12_*, X11_*, X7_TRIN_ME, X6_SUPER_RPSPRO_V3, X2_DUAL_ENGINE_G3_X1, and MOM_STOP12_5 rollback paths.
This module is paper-only. It never sends a broker order.
"""
from __future__ import annotations
import argparse, csv, json, math, sys
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass
import numpy as np
import pandas as pd
import us_market_calendar as mc
import paper_engine as pe

ROOT = Path(__file__).resolve().parent
STRATEGY_ID = "X16_THERM"
VERSION = "6.0.0"
PORTFOLIO_ID = "US-50000-001"
STOP = 0.875
MAXW = 0.10
INVEST = 0.98
PRICE_FILE = ROOT / "quant_factor_price_history.csv"
ARCHIVE_10Y_FILE = ROOT / "research_price_history_sp500_10y.csv"
UNIVERSE_FILE = ROOT / "sp500_constituents.csv"
META = ROOT / "mom_stop12_5_meta.json"
POS = ROOT / "mom_stop12_5_positions.csv"
TXN = ROOT / "mom_stop12_5_transactions.csv"
PENDING = ROOT / "mom_stop12_5_pending_orders.csv"
HIST = ROOT / "mom_stop12_5_history.csv"
DASH = ROOT / "dashboard" / "data" / "mom_stop12_5.json"
REG = ROOT / "strategy_registry.json"

X15_STRATEGY_IDS = {"X16_THERM", "X15_APEX", "X15_GROWTH", "X15_HAR3"}
X14_STRATEGY_IDS = {"X14_GROWTH", "X14_APEX", "X14_PIT"}
X12_STRATEGY_IDS = {"X12_GROWTH", "X12_APEX", "X12_PIT"}
X11_STRATEGY_IDS = {"X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80", "X11_R49_SORTINO", "X7_TRIN_ME"}
MODERN_STRATEGY_IDS = X15_STRATEGY_IDS | X14_STRATEGY_IDS | X12_STRATEGY_IDS | X11_STRATEGY_IDS
STRATEGY_DESCRIPTIONS = {
    "X16_THERM": (
        "R85_X16_THERM_PW45",
        "X16_THERM: X15_APEX + 5-Factor Bidirectional Continuous Regime Thermometer + Pollet-Wilson Implied Correlation Crisis Gate (>0.45 -> +15% CTA)",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X15_APEX": (
        "R75_P0_A8_EXACT",
        "X15_APEX: COMP_PEAD (Barra 10-Sec 85% SemiCov) + CTA_V3 Shrunk-MinVar + Multi-Horizon 40d/126d Tangency + BAB_MV Recycle + Credit Guard",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X15_GROWTH": (
        "R71_X15_GROWTH_BARRA",
        "X15_GROWTH: 65% COMP_PEAD (Barra 10-Sec EWMA-30 SemiCov, GP to_pen=0.15) + 35% Bucketed CTA_V3 + BAB_MV Recycle + Credit Guard",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X15_HAR3": (
        "R74_H3_ALL_HAR3",
        "X15_HAR3: Full-Stack Corsi HAR (21d/63d/189d) Barra SemiCov COMP_PEAD + HAR CTA_V3 MinVar + HAR Multi-Horizon Tangency",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X14_GROWTH": (
        "R63_GROWTH_GP_35",
        "X14_GROWTH: 65% COMP_PEAD (GP Shrunk-MV) + 35% Bucketed CTA_V3 + Calm-Bull BAB_MV Recycle + LQD/IEF Credit Guard",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X14_APEX": (
        "R63_JOINT_MV_GRW",
        "X14_APEX: COMP_PEAD (Shrunk-MV) + Joint Multi-Asset Tangency (25-55% CTA_V3) + Calm-Bull BAB_MV Recycle + Credit Guard",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X14_PIT": (
        "R63_APEX_GP_55",
        "X14_PIT: 45% COMP_PEAD (GP Shrunk-MV) + 55% Bucketed CTA_V3 + Calm-Bull BAB_MV Recycle + LQD/IEF Credit Guard",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X12_GROWTH": (
        "R55_S5_APEX_CTA35",
        "X12_GROWTH: 65% COMP_A (VCP+Clenow+IdioIVOL, Corr-Alloc) + 35% Bucketed CTA_V3",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X12_APEX": (
        "R57_T1_2ENG_V3_CTA55",
        "X12_APEX: 45% COMP_A (VCP+Clenow+IdioIVOL, Corr-Alloc) + 55% Bucketed CTA_V3",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X12_PIT": (
        "R57_T7_3ENG_B35_C55",
        "X12_PIT: 45% [65% COMP_A + 35% BAB_QUAL] + 55% Bucketed CTA_V3",
        "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
    "X11_APEX": (
        "R48_G1_SECREL_6%",
        "X11_APEX: 80% [50% X9_PRO + 50% X7_TRIN] + 14% WF-Poly-ML + 6% SECREL",
        "vol-adaptive trailing stop clip(0.85*vol60, 12%, 26%) bull / clip(0.65*vol60, 10%, 20%) bear + 3d Bear-Purge",
    ),
}
X11_ETF_SET = {
    "SPY", "IWM", "EFA", "EEM", "VNQ", "GLD", "TLT", "IEF", "LQD", "TIP",
    "UUP", "DBC", "SLV", "SHY", "QQQ", "VTV", "VBR", "VIG",
    "XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB",
    "^VIX", "^IRX",
}
PENDING_COLUMNS = [
    "order_id", "strategy_id", "signal_date", "created_at",
    "eligible_execution_date", "actual_execution_date", "ticker", "side",
    "shares", "target_weight", "reference_price", "execution_price",
    "execution_status", "status", "reason",
]


@dataclass(frozen=True)
class AccountPaths:
    meta: Path
    pos: Path
    txn: Path
    pending: Path
    hist: Path
    dash: Path
    reg: Path
    price_file: Path
    universe_file: Path


DEFAULT_PATHS = AccountPaths(META, POS, TXN, PENDING, HIST, DASH, REG, PRICE_FILE, UNIVERSE_FILE)


def resolve_paths(paths=None):
    return paths if paths is not None else DEFAULT_PATHS


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_prices(paths=None, min_archive_date: str = "2022-01-03"):
    p = resolve_paths(paths)
    df = pd.read_csv(p.price_file)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date", "Ticker", "Close"])
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    if "Open" in df.columns:
        df["Open"] = pd.to_numeric(df["Open"], errors="coerce")
    if "Volume" in df.columns:
        df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce")
    df = df[df.Close > 0]
    # In production mode (paths is None), prepend 5Y historical stock OHLCV from the 10Y archive
    # so 252d momentum, PEAD_SUV catalyst volume, and 36M rolling ML always have full lookback depth.
    if paths is None and ARCHIVE_10Y_FILE.exists():
        try:
            arc = pd.read_csv(ARCHIVE_10Y_FILE, usecols=["Date", "Ticker", "Open", "Close", "Volume"])
            arc = arc[arc["Date"] >= min_archive_date]
            arc["Date"] = pd.to_datetime(arc["Date"], errors="coerce")
            arc["Close"] = pd.to_numeric(arc["Close"], errors="coerce")
            arc["Open"] = pd.to_numeric(arc["Open"], errors="coerce")
            arc["Volume"] = pd.to_numeric(arc["Volume"], errors="coerce")
            arc = arc.dropna(subset=["Date", "Ticker", "Close"])
            arc = arc[arc.Close > 0]
            # Live quant_factor_price_history.csv always takes precedence on overlapping (Ticker, Date)
            df = pd.concat([arc, df], ignore_index=True)
            df = df.drop_duplicates(["Ticker", "Date"], keep="last")
        except Exception:
            pass
    df = df.sort_values(["Ticker", "Date"]).drop_duplicates(["Ticker", "Date"], keep="last")
    return df


def _calendar():
    return mc.get_calendar()


def month_end_signal_date(df):
    """Last completed month-end XNYS session, robust to partial current month."""
    dates = pd.DatetimeIndex(sorted(set(pd.to_datetime(df.Date))))
    latest = dates[-1]
    cal = _calendar()
    periods = pd.period_range(dates[0].to_period("M"), latest.to_period("M"), freq="M")
    for per in reversed(periods):
        start = per.to_timestamp(how="start")
        end = per.to_timestamp(how="end")
        sessions = cal.sessions_in_range(start.normalize(), end.normalize())
        if len(sessions) == 0:
            continue
        last = sessions[-1]
        if last <= latest:
            return pd.Timestamp(last)
    return latest


def next_session(dates, d):
    """Next XNYS session strictly after d; fail closed if calendar unavailable."""
    cal = _calendar()
    start = pd.Timestamp(d).normalize() + pd.Timedelta(days=1)
    sessions = cal.sessions_in_range(start, start + pd.Timedelta(days=14))
    return pd.Timestamp(sessions[0]) if len(sessions) else None


def cooldown_until(exit_date):
    """20 XNYS sessions after a stop-exit execution date, fail closed."""
    cal = _calendar()
    start = pd.Timestamp(exit_date).normalize() + pd.Timedelta(days=1)
    sessions = cal.sessions_in_range(start, start + pd.Timedelta(days=60))
    return pd.Timestamp(sessions[19]) if len(sessions) >= 20 else None


def cooldown_blocked(ticker, transaction_date, txn):
    if txn is None or not len(txn):
        return False
    try:
        rows = txn[
            (txn.ticker == ticker)
            & (txn.action.astype(str).str.upper() == "SELL")
            & (txn.status.astype(str).str.upper() == "FILLED")
        ]
        rows = rows[rows.reason.astype(str).str.lower().str.contains("stop")]
    except Exception:
        return True
    if not len(rows):
        return False
    last = pd.to_datetime(rows.execution_date).max()
    until = cooldown_until(last)
    return until is not None and pd.Timestamp(transaction_date) < until


def stop_line(series):
    """POC08.4: rolling 20-session highest close * 0.875."""
    return pd.Series(series).rolling(20, min_periods=20).max() * 0.875


def stop_triggered(close, stop_price):
    return bool(pd.notna(close) and pd.notna(stop_price) and float(close) < float(stop_price))


def can_fill_order(signal_date, created_at, eligible_execution_date, actual_execution_date, effective_date):
    """True only when a fill is provably next-session and not retroactive."""
    try:
        sig = pd.Timestamp(signal_date).normalize()
        created = pd.Timestamp(created_at).normalize()
        elig = pd.Timestamp(eligible_execution_date).normalize()
        actual = pd.Timestamp(actual_execution_date).normalize()
        eff = pd.Timestamp(effective_date).normalize()
    except Exception:
        return False
    return actual == elig and actual > sig and created <= actual and actual >= eff


def target_weights(top, n=None):
    n = len(top) if n is None else n
    if n <= 0:
        return {}
    w = min(MAXW, INVEST / n)
    return {t: w for t, _ in top}


def ranks(df):
    px = df.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    sig = month_end_signal_date(df)
    i = px.index.get_loc(sig)
    if i < 126:
        return sig, []
    vals = {}
    for t in px.columns:
        try:
            a = float(px.iloc[i - 21][t])
            b = float(px.iloc[i - 126][t])
            if a > 0 and b > 0 and math.isfinite(a) and math.isfinite(b):
                vals[t] = a / b - 1
        except Exception:
            pass
    top = sorted(vals.items(), key=lambda x: x[1], reverse=True)[:50]
    return sig, top


def init_account(paths=None):
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    if META.exists():
        return json.loads(META.read_text(encoding="utf-8"))
    if HIST.exists():
        h = pd.read_csv(HIST)
    elif paths is None:
        h = pd.read_csv(ROOT / "portfolio_50000_history.csv")
    else:
        h = pd.DataFrame([{"Date": "2026-01-02", "Cash": 50000.0, "Total_Equity": 50000.0, "Realized_PnL": 0.0}])
    last = h.iloc[-1]
    cash = float(last["Cash"])
    equity = float(last["Total_Equity"])
    realized = float(last["Realized_PnL"])
    meta = {
        "portfolio_id": PORTFOLIO_ID,
        "active_strategy_id": STRATEGY_ID,
        "strategy_version": VERSION,
        "status": "ACTIVE_PAPER_STRATEGY",
        "migration_date": "2026-12-08",
        "effective_date": "2026-12-08",
        "migrated_from": "Core_Dragon legacy ledger",
        "initial_capital": 50000.0,
        "cash": round(cash, 2),
        "equity": round(equity, 2),
        "realized_pnl": round(realized, 2),
        "positions": 0,
        "last_mark_date": str(pd.to_datetime(last["Date"]).date()),
        "last_strategy_review": "2026-12-10",
        "source_poc": "R75_P0_A8_EXACT",
        "max_drawdown_target": 0.25,
        "stop_rule": "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
        "entry_rule": "X15_APEX: COMP_PEAD (Barra 10-Sec 85% SemiCov) + CTA_V3 Shrunk-MinVar + Multi-Horizon 40d/126d Tangency + BAB_MV Recycle + Credit Guard",
        "execution_rule": "next session open",
        "benchmark_status": "VERIFIED_20Y_FULL_TORTURE_AND_CLEAN_PIT",
        "pit_status": "CLEAN_DATE_ADDED_PIT_VERIFIED",
    }
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if not POS.exists():
        write_csv(POS, [], ["portfolio_id", "strategy_id", "ticker", "shares", "entry_price", "entry_date", "cost_basis", "stop_price", "last_price", "market_value", "unrealized_pnl", "weight_pct", "status", "signal_date"])
    if not TXN.exists():
        write_csv(TXN, [], ["txn_id", "strategy_id", "signal_date", "execution_date", "ticker", "action", "shares", "price", "amount", "cost", "cash_after", "status", "reason"])
    if not PENDING.exists():
        write_csv(PENDING, [], PENDING_COLUMNS)
    if not HIST.exists():
        write_csv(HIST, [{"date": meta["last_mark_date"], "cash": cash, "stock_value": 0.0, "equity": equity, "realized_pnl": realized, "unrealized_pnl": 0.0, "return_pct": round((equity / 50000 - 1) * 100, 4), "open_positions": 0, "portfolio_id": PORTFOLIO_ID, "strategy_id": STRATEGY_ID}], ["date", "cash", "stock_value", "equity", "realized_pnl", "unrealized_pnl", "return_pct", "open_positions", "portfolio_id", "strategy_id"])
    reg = load_json(REG, {})
    # Never overwrite the active strategy selected in the registry.
    reg.setdefault("active_strategy_id", STRATEGY_ID)
    reg["status"] = "ACTIVE_PAPER_STRATEGY"
    reg["version"] = VERSION
    reg.setdefault("effective_date", "2026-12-08")
    reg.setdefault("max_drawdown_target", 0.25)
    reg["cooldown_sessions"] = 20
    reg.setdefault("backtest_return_20bps", 10.396)
    reg.setdefault("backtest_sharpe_20bps", 1.270)
    reg.setdefault("backtest_mdd_20bps", -0.0977)
    reg.setdefault("entry_rule", meta["entry_rule"])
    reg.setdefault("stop_rule", meta["stop_rule"])
    reg.setdefault("execution_rule", meta["execution_rule"])
    reg.setdefault("benchmark_status", meta["benchmark_status"])
    reg.setdefault("pit_status", meta["pit_status"])
    reg["last_strategy_review"] = "2026-12-10"
    REG.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    return meta


def _active_strategy(paths=None):
    p = resolve_paths(paths)
    r = load_json(p.reg, {})
    return r.get("active_strategy_id", STRATEGY_ID), r


def _sector_map(paths=None):
    p = resolve_paths(paths)
    f = p.universe_file if p.universe_file.exists() else (ROOT / "sp500_constituents.csv")
    if not f.exists():
        return {}
    d = pd.read_csv(f)
    return dict(zip(d.Ticker.astype(str), d.Sector.astype(str)))


def _portfolio_vol_20d(hist_path: Path, asof_date) -> float | None:
    """Strictly causal 20-session annualized portfolio realized volatility."""
    if not hist_path.exists():
        return None
    try:
        h = pd.read_csv(hist_path)
        if "date" not in h.columns or "equity" not in h.columns or len(h) < 21:
            return None
        h["date"] = pd.to_datetime(h["date"], errors="coerce")
        h["equity"] = pd.to_numeric(h["equity"], errors="coerce")
        h = h.dropna(subset=["date", "equity"]).sort_values("date")
        h = h[h["date"] <= pd.Timestamp(asof_date)]
        if len(h) < 21:
            return None
        rets = h["equity"].pct_change().dropna().tail(20)
        if len(rets) < 20:
            return None
        vol = float(rets.std() * np.sqrt(252.0))
        return vol if math.isfinite(vol) and vol > 0 else None
    except Exception:
        return None


def _spy_hysteresis_state(df: pd.DataFrame, asof_date=None) -> tuple[bool, int]:
    """Return (is_bull, consecutive_bear_sessions) on strictly causal +-1.5% SPY vs SMA200 gate."""
    import x11_apex_engine as x11
    sub = df[df.Ticker == "SPY"].copy()
    if asof_date is not None:
        sub = sub[sub.Date <= pd.Timestamp(asof_date)]
    sub = sub.sort_values("Date").drop_duplicates("Date")
    if sub.empty:
        return True, 0
    spy_s = pd.Series(sub["Close"].values, index=pd.DatetimeIndex(sub["Date"]))
    hb = x11.compute_hysteresis_bull(spy_s, band=0.015)
    is_bull = bool(hb.iloc[-1])
    streak = 0
    if not is_bull:
        for v in reversed(hb.values):
            if not bool(v):
                streak += 1
            else:
                break
    return is_bull, streak


def _spy_hysteresis_bull(df: pd.DataFrame, asof_date=None) -> bool:
    return _spy_hysteresis_state(df, asof_date=asof_date)[0]


def scan_x11(paths=None, mode=None):
    """Run X15 / X14 / X12 / X11 / X7_TRIN_ME causal signal scan."""
    import x11_apex_engine as x11
    import x12_engine as x12
    import x14_engine as x14
    import x15_engine as x15
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    meta = init_account(paths)
    active, _ = _active_strategy(paths)
    engine_mode = mode or ("X7_TRIN" if active == "X7_TRIN_ME" else active)
    df = load_prices(paths)
    if not {"SPY", "SHY"}.issubset(set(df.Ticker)):
        print("NO_MACRO_DATA: SPY/SHY required", file=sys.stderr)
        return 2

    asof = df.Date.max()
    sig = month_end_signal_date(df)
    nxt = next_session(df.Date.unique(), sig)
    effective_dt = pd.Timestamp(meta.get("effective_date", "2026-12-08"))

    pos = pd.read_csv(POS) if POS.exists() else pd.DataFrame()
    txn = pd.read_csv(TXN) if TXN.exists() else pd.DataFrame()
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    openmap = {
        str(r.ticker): float(r.shares)
        for _, r in pos.iterrows()
        if str(r.get("status", "")).upper() == "OPEN"
    } if len(pos) else {}

    # Post-migration initial deployment: if the account has never filled yet and the last month-end's
    # next-session open predates effective_date, generate a strictly-causal T+1 signal from latest close.
    initial_deploy = (
        len(openmap) == 0
        and len(txn) == 0
        and (nxt is None or pd.Timestamp(nxt) < effective_dt)
    )
    if initial_deploy:
        sig = asof
        nxt = next_session(df.Date.unique(), sig)

    hist = df[df.Date <= sig]
    sectors = _sector_map(paths)

    close_all = hist.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    if "Open" in hist.columns:
        open_all = hist.pivot(index="Date", columns="Ticker", values="Open").sort_index()
    else:
        open_all = close_all.copy()
    if "Volume" in hist.columns:
        vol_all = hist.pivot(index="Date", columns="Ticker", values="Volume").sort_index()
    else:
        vol_all = pd.DataFrame(0.0, index=close_all.index, columns=close_all.columns)

    # Align to valid SPY NYSE sessions so non-NYSE holiday rows cannot inject NaNs into rolling windows.
    valid_dates = close_all.index[close_all["SPY"].notna()]
    close_all = close_all.loc[valid_dates]
    open_all = open_all.reindex(valid_dates)
    vol_all = vol_all.reindex(valid_dates)

    etf_cols = [c for c in close_all.columns if c in X11_ETF_SET]
    etf_close = close_all[etf_cols].copy()
    if "TLT" not in etf_close.columns:
        etf_close["TLT"] = etf_close["SHY"]

    stk_cols = [c for c in close_all.columns if c in sectors and c not in X11_ETF_SET and not str(c).startswith("^")]
    if not stk_cols:
        stk_cols = [c for c in close_all.columns if c not in X11_ETF_SET and not str(c).startswith("^")]
    close_stk = close_all[stk_cols].copy()
    open_stk = open_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(close_stk)
    vol_stk = vol_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(0.0)
    irx_pct = close_all["^IRX"].dropna() if "^IRX" in close_all.columns else pd.Series(dtype=float)
    vix_series = close_all["^VIX"].dropna() if "^VIX" in close_all.columns else pd.Series(dtype=float)

    port_vol = _portfolio_vol_20d(HIST, sig)
    if engine_mode in X15_STRATEGY_IDS:
        targets, diag = x15.compute_x15_targets(
            close_stk=close_stk,
            vol_stk=vol_stk,
            etf_close=etf_close,
            irx_pct=irx_pct,
            vix_series=vix_series,
            sector_map=sectors,
            current_held=list(openmap.keys()),
            mode=engine_mode,
            portfolio_vol_20d=port_vol,
        )
    elif engine_mode in X14_STRATEGY_IDS:
        targets, diag = x14.compute_x14_targets(
            close_stk=close_stk,
            vol_stk=vol_stk,
            etf_close=etf_close,
            irx_pct=irx_pct,
            vix_series=vix_series,
            sector_map=sectors,
            current_held=list(openmap.keys()),
            mode=engine_mode,
            portfolio_vol_20d=port_vol,
        )
    elif engine_mode in X12_STRATEGY_IDS:
        targets, diag = x12.compute_x12_targets(
            close_stk=close_stk,
            etf_close=etf_close,
            irx_pct=irx_pct,
            sector_map=sectors,
            current_held=list(openmap.keys()),
            mode=engine_mode,
            portfolio_vol_20d=port_vol,
        )
    else:
        targets, diag = x11.compute_x11_targets(
            close_stk=close_stk,
            open_stk=open_stk,
            etf_close=etf_close,
            irx_pct=irx_pct,
            sector_map=sectors,
            current_held=list(openmap.keys()),
            mode=engine_mode,
            portfolio_vol_20d=port_vol,
        )
    targets = {k: float(v) for k, v in targets.items() if math.isfinite(float(v)) and float(v) > 0}

    eligible = str(pd.Timestamp(nxt).date()) if nxt is not None else ""
    sig_str = str(sig.date())
    ts_now = now()

    # Mid-month guard: once the account is live (has open positions or filled txns), do NOT re-emit
    # stale prior-month-end orders whose eligible execution session is already in the past.
    stale_mid_month = (
        (not initial_deploy)
        and (len(openmap) > 0 or len(txn) > 0)
        and (nxt is None or pd.Timestamp(nxt) <= asof or pd.Timestamp(nxt) < effective_dt)
    )
    if stale_mid_month:
        src_poc, ent_rule, stp_rule = STRATEGY_DESCRIPTIONS.get(
            active,
            (
                active,
                "X15_APEX: COMP_PEAD (Barra 10-Sec 85% SemiCov) + CTA_V3 Shrunk-MinVar + Multi-Horizon 40d/126d Tangency",
                "vol-adaptive trailing stop clip(1.15*vol60, 14%, 28%) bull / clip(0.75*vol60, 10%, 20%) bear + 3d Bear-Purge",
            ),
        )
        meta.update({
            "active_strategy_id": active,
            "strategy_version": VERSION,
            "source_poc": src_poc,
            "entry_rule": ent_rule,
            "stop_rule": stp_rule,
            "last_signal_at": ts_now,
            "regime": diag["regime"],
            "is_bull": diag["is_bull"],
            "is_rate_hike": diag["is_rate_hike"],
            "vol_cap": diag["vol_cap"],
        })
        META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(json.dumps({
            "strategy_id": active,
            "signal_date": sig_str,
            "regime": diag["regime"],
            "is_bull": diag["is_bull"],
            "is_rate_hike": diag["is_rate_hike"],
            "new_orders": 0,
            "skipped_mid_month": True,
            "targets_count": len(targets),
            "total": round(sum(targets.values()), 6),
        }, indent=2))
        return 0

    # Supersede stale/out-of-target PENDING_NEXT_OPEN orders and expire pre-effective or prior-strategy pending orders.
    updated_buy_tickers = set()
    if len(pending):
        for col in PENDING_COLUMNS:
            if col not in pending.columns:
                pending[col] = ""
        for idx, row in pending.iterrows():
            if str(row.get("status", "")) != "PENDING_NEXT_OPEN":
                continue
            row_sig = str(row.get("signal_date", ""))
            row_elig = str(row.get("eligible_execution_date", ""))
            row_strat = str(row.get("strategy_id", ""))
            side = str(row.get("side", "")).upper()
            if initial_deploy and row_sig != sig_str and row_elig and pd.Timestamp(row_elig) < effective_dt:
                pending.loc[idx, "execution_status"] = "EXPIRED_BEFORE_EFFECTIVE_DATE"
                pending.loc[idx, "status"] = "EXPIRED_BEFORE_EFFECTIVE_DATE"
                pending.loc[idx, "reason"] = f"pre-effective signal superseded by {active} initial deploy"
                continue
            if row_sig != sig_str:
                if side == "BUY" and (row_strat != active or initial_deploy):
                    pending.loc[idx, "execution_status"] = "EXPIRED_INVALID_TIMING"
                    pending.loc[idx, "status"] = "EXPIRED_INVALID_TIMING"
                    pending.loc[idx, "reason"] = f"prior-signal order superseded by {active} {sig_str}"
                continue
            tk = str(row.get("ticker", ""))
            if side == "BUY" and tk in targets and tk not in updated_buy_tickers:
                ref = df[(df.Ticker == tk) & (df.Date == asof)].Close
                pending.loc[idx, "order_id"] = f"{active}|{sig_str}|{tk}|BUY"
                pending.loc[idx, "strategy_id"] = active
                pending.loc[idx, "target_weight"] = float(targets[tk])
                if len(ref):
                    pending.loc[idx, "reference_price"] = float(ref.iloc[0])
                pending.loc[idx, "execution_status"] = "PENDING_NEXT_OPEN"
                pending.loc[idx, "status"] = "PENDING_NEXT_OPEN"
                pending.loc[idx, "reason"] = f"{active} {diag['regime']}"
                updated_buy_tickers.add(tk)
            elif side == "BUY":
                pending.loc[idx, "execution_status"] = "EXPIRED_INVALID_TIMING"
                pending.loc[idx, "status"] = "EXPIRED_INVALID_TIMING"
                pending.loc[idx, "reason"] = f"superseded by {active} {diag['regime']}"

    existing_active_sells = set(
        pending[(pending.status.astype(str) == "PENDING_NEXT_OPEN") & (pending.side.astype(str).str.upper() == "SELL")]["order_id"].astype(str)
    ) if len(pending) else set()

    rows = []
    for tk, w in sorted(targets.items(), key=lambda x: -x[1]):
        if tk in updated_buy_tickers:
            continue
        ref = df[(df.Ticker == tk) & (df.Date == asof)].Close
        rows.append({
            "order_id": f"{active}|{sig_str}|{tk}|BUY",
            "strategy_id": active,
            "signal_date": sig_str,
            "created_at": ts_now,
            "eligible_execution_date": eligible,
            "actual_execution_date": "",
            "ticker": tk,
            "side": "BUY",
            "shares": "",
            "target_weight": float(w),
            "reference_price": float(ref.iloc[0]) if len(ref) else None,
            "execution_price": "",
            "execution_status": "PENDING_NEXT_OPEN",
            "status": "PENDING_NEXT_OPEN",
            "reason": f"{active} {diag['regime']}",
        })

    # Bear-Purge & rebalance exits for any currently held position outside target portfolio
    for tk, sh in openmap.items():
        if tk not in targets:
            oid = f"{active}|{sig_str}|{tk}|SELL"
            if oid not in existing_active_sells:
                ref = df[(df.Ticker == tk) & (df.Date == asof)].Close
                rows.append({
                    "order_id": oid,
                    "strategy_id": active,
                    "signal_date": sig_str,
                    "created_at": ts_now,
                    "eligible_execution_date": eligible,
                    "actual_execution_date": "",
                    "ticker": tk,
                    "side": "SELL",
                    "shares": float(sh),
                    "target_weight": 0.0,
                    "reference_price": float(ref.iloc[0]) if len(ref) else None,
                    "execution_price": "",
                    "execution_status": "PENDING_NEXT_OPEN",
                    "status": "PENDING_NEXT_OPEN",
                    "reason": f"{active} bear-purge" if not diag["is_bull"] else f"{active} rebalance exit",
                })

    allrows = pending.to_dict("records") + rows if len(pending) else rows
    write_csv(PENDING, allrows, PENDING_COLUMNS)

    stk_w = sum(v for k, v in targets.items() if k not in X11_ETF_SET)
    etf_w = sum(v for k, v in targets.items() if k in X11_ETF_SET)
    cash_w = max(0.0, 1.0 - sum(targets.values()))
    src_poc, ent_rule, stp_rule = STRATEGY_DESCRIPTIONS.get(
        active,
        (
            active,
            "X11_APEX: 80% [50% X9_PRO + 50% X7_TRIN] + 14% WF-Poly-ML + 6% SECREL",
            "vol-adaptive trailing stop clip(0.85*vol60, 12%, 26%) bull / clip(0.65*vol60, 10%, 20%) bear + 3d Bear-Purge",
        ),
    )
    meta.update({
        "active_strategy_id": active,
        "strategy_version": VERSION,
        "source_poc": src_poc,
        "entry_rule": ent_rule,
        "stop_rule": stp_rule,
        "benchmark_status": "VERIFIED_20Y_FULL_TORTURE_AND_CLEAN_PIT",
        "pit_status": "CLEAN_DATE_ADDED_PIT_VERIFIED",
        "last_strategy_review": "2026-12-10",
        "last_signal_at": ts_now,
        "last_signal_date": sig_str,
        "regime": diag["regime"],
        "is_bull": diag["is_bull"],
        "is_rate_hike": diag["is_rate_hike"],
        "vol_cap": diag["vol_cap"],
        "stock_weight_pct": round(stk_w * 100.0, 2),
        "etf_weight_pct": round(etf_w * 100.0, 2),
        "cash_weight_pct": round(cash_w * 100.0, 2),
    })
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({
        "strategy_id": active,
        "signal_date": sig_str,
        "regime": diag["regime"],
        "is_bull": diag["is_bull"],
        "is_rate_hike": diag["is_rate_hike"],
        "new_orders": len(rows),
        "targets_count": len(targets),
        "total": round(sum(targets.values()), 6),
    }, indent=2))
    return 0


def scan_x2(paths=None):
    import x2_dual_engine as x2
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    meta = init_account(paths)
    active, _ = _active_strategy(paths)
    df = load_prices(paths)
    if not {"SPY", "SHY"}.issubset(set(df.Ticker)):
        print("NO_MACRO_DATA: SPY/SHY required", file=sys.stderr)
        return 2
    asof = df.Date.max()
    sig = month_end_signal_date(df)
    hist = df[df.Date <= sig]
    sectors = _sector_map(paths)
    pos = pd.read_csv(POS) if POS.exists() else pd.DataFrame()
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    res = x2.combined_targets(hist, sectors, sig)
    targets = res["targets"]
    nxt = next_session(df.Date.unique(), sig)
    eligible = str(pd.Timestamp(nxt).date()) if nxt is not None else ""
    openmap = {r.ticker: float(r.shares) for _, r in pos.iterrows() if str(r.status).upper() == "OPEN"} if len(pos) else {}
    existing = set(pending.order_id.astype(str)) if len(pending) else set()
    rows = []
    for t, w in targets.items():
        if w <= 0.015:
            continue
        oid = f"{active}|{sig.date()}|{t}|BUY"
        if oid in existing or (len(pending) and ((pending.signal_date.astype(str) == str(sig.date())) & (pending.ticker.astype(str) == str(t)) & (pending.side.astype(str) == "BUY")).any()):
            continue
        rows.append({"order_id": oid, "strategy_id": active, "signal_date": str(sig.date()), "created_at": now(), "eligible_execution_date": eligible, "actual_execution_date": "", "ticker": t, "side": "BUY", "target_weight": float(w), "reference_price": float(df[(df.Ticker == t) & (df.Date == asof)].Close.iloc[0]) if len(df[(df.Ticker == t) & (df.Date == asof)]) else None, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": f"X2 target {res['regime']}"})
    for t, sh in openmap.items():
        if t not in targets:
            oid = f"{active}|{sig.date()}|{t}|SELL"
            if oid not in existing:
                rows.append({"order_id": oid, "strategy_id": active, "signal_date": str(sig.date()), "created_at": now(), "eligible_execution_date": eligible, "actual_execution_date": "", "ticker": t, "side": "SELL", "shares": sh, "target_weight": 0, "reference_price": None, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": "X2 rebalance exit"})
    allrows = pending.to_dict("records") + rows if len(pending) else rows
    write_csv(PENDING, allrows, PENDING_COLUMNS)
    meta.update({"active_strategy_id": active, "last_signal_at": now(), "last_signal_date": str(sig.date()), "regime": res["regime"], "stock_weight_pct": round(sum(v for k, v in targets.items() if k not in x2.MACRO_SET) * 100, 2), "etf_weight_pct": round(sum(v for k, v in targets.items() if k in x2.MACRO_SET) * 100, 2), "cash_weight_pct": round(max(0, 1 - sum(targets.values())) * 100, 2)})
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({"signal_date": str(sig.date()), "regime": res["regime"], "new_orders": len(rows), "total": res["total"]}, indent=2))
    return 0


def scan_x6(paths=None):
    import x6_aaa_minvar_engine as x6
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    meta = init_account(paths)
    active, _ = _active_strategy(paths)
    df = load_prices(paths)
    sectors = _sector_map(paths)
    asof = df.Date.max()
    sig = month_end_signal_date(df)
    hist = df[df.Date <= sig]
    res = x6.x6_targets(hist, sectors, sig)
    targets = x6.prune_tail_weights(res["targets"], total=0.98)
    nxt = next_session(df.Date.unique(), sig)
    eligible = str(pd.Timestamp(nxt).date()) if nxt is not None else ""
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    active_p = pending[pending.status.astype(str) == "PENDING_NEXT_OPEN"].copy() if len(pending) else pd.DataFrame()
    rows = []
    for t, w in targets.items():
        if float(w) <= 0:
            continue
        oid = f"{active}|{sig.date()}|{t}|BUY"
        hit = active_p[(active_p.signal_date.astype(str) == str(sig.date())) & (active_p.ticker.astype(str) == str(t)) & (active_p.side.astype(str) == "BUY")] if len(active_p) else pd.DataFrame()
        if len(hit):
            idx = hit.index[0]
            pending.loc[idx, "order_id"] = oid
            pending.loc[idx, "strategy_id"] = active
            pending.loc[idx, "target_weight"] = float(w)
            pending.loc[idx, "execution_status"] = "PENDING_NEXT_OPEN"
            pending.loc[idx, "status"] = "PENDING_NEXT_OPEN"
            continue
        ref = df[(df.Ticker == t) & (df.Date == asof)].Close
        rows.append({"order_id": oid, "strategy_id": active, "signal_date": str(sig.date()), "created_at": now(), "eligible_execution_date": eligible, "actual_execution_date": "", "ticker": t, "side": "BUY", "target_weight": float(w), "reference_price": float(ref.iloc[0]) if len(ref) else None, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": f"X6 {res['regime']}"})
    allrows = pending.to_dict("records") + rows if len(pending) else rows
    write_csv(PENDING, allrows, PENDING_COLUMNS)
    meta.update({"active_strategy_id": active, "last_signal_at": now(), "last_signal_date": str(sig.date()), "regime": res["regime"], "stock_weight_pct": round(sum(v for k, v in targets.items() if k not in x6.MACRO10) * 100, 2), "etf_weight_pct": round(sum(v for k, v in targets.items() if k in x6.MACRO10) * 100, 2), "cash_weight_pct": round(max(0, 1 - sum(targets.values())) * 100, 2)})
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({"signal_date": str(sig.date()), "regime": res["regime"], "new_orders": len(rows), "total": res["total"]}, indent=2))
    return 0


def scan(paths=None):
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    txn = pd.read_csv(TXN) if TXN.exists() else pd.DataFrame()
    active, _ = _active_strategy(paths)
    if active in MODERN_STRATEGY_IDS:
        return scan_x11(paths)
    if active == "X6_SUPER_RPSPRO_V3":
        return scan_x6(paths)
    if active == "X2_DUAL_ENGINE_G3_X1":
        return scan_x2(paths)
    meta = init_account(paths)
    df = load_prices(paths)
    sig, top = ranks(df)
    if not top:
        print("NO_SIGNAL: insufficient history", file=sys.stderr)
        return 2
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    existing = set(zip(pending.get("signal_date", []), pending.get("ticker", []))) if len(pending) else set()
    refs = df[df.Date == df.Date.max()].set_index("Ticker").Close.to_dict()
    n = len(top)
    weight = min(MAXW, INVEST / n)
    rows = []
    for t, score in top:
        if cooldown_blocked(t, sig, txn):
            continue
        if (str(sig.date()), t) in existing:
            continue
        nxt = next_session(df.Date.unique(), sig)
        eligible = str(pd.Timestamp(nxt).date()) if nxt is not None else ""
        effective = pd.Timestamp(meta.get("effective_date", "2026-12-08"))
        status = "PENDING_NEXT_OPEN" if (nxt is not None and pd.Timestamp(nxt) >= effective) else "EXPIRED_BEFORE_EFFECTIVE_DATE"
        rows.append({"order_id": f"{active}|{sig.date()}|{t}|BUY", "strategy_id": active, "signal_date": str(sig.date()), "created_at": now(), "eligible_execution_date": eligible, "actual_execution_date": "", "ticker": t, "side": "BUY", "target_weight": weight, "reference_price": float(refs.get(t, float("nan"))), "execution_price": "", "execution_status": status, "status": status, "reason": f"6-1 momentum rank; score={score:.6f}"})
    allrows = pending.to_dict("records") + rows if len(pending) else rows
    write_csv(PENDING, allrows, PENDING_COLUMNS)
    meta["active_strategy_id"] = active
    meta["last_signal_at"] = now()
    meta["last_signal_date"] = str(sig.date())
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({"signal_date": str(sig.date()), "top_n": len(top), "new_pending": len(rows), "target_weight": weight}, indent=2))


def mark(paths=None, now=None):
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    created_ts = now or datetime.now(timezone.utc)
    active, _ = _active_strategy(paths)
    import x2_dual_engine as _x2
    import x11_apex_engine as x11
    import x12_engine as x12
    import x14_engine as x14
    import x15_engine as x15

    meta = init_account(paths)
    df = load_prices(paths)
    pos = pd.read_csv(POS) if POS.exists() else pd.DataFrame()
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    latest = df.Date.max()
    px = df[df.Date == latest].set_index("Ticker").Close.to_dict()
    is_bull, bear_streak = _spy_hysteresis_state(df, asof_date=latest) if active in MODERN_STRATEGY_IDS else (True, 0)
    etf_exempt = set(_x2.MACRO_SET) | X11_ETF_SET

    rows = []
    stock = 0.0
    unreal = 0.0
    op = 0
    neworders = []
    for _, r in pos.iterrows():
        if str(r.get("status", "")).upper() != "OPEN":
            continue
        pxv = px.get(r.ticker)
        hist_s = df[df.Ticker == r.ticker].sort_values("Date").Close.reset_index(drop=True)
        if pxv is None or not math.isfinite(float(pxv)) or len(hist_s) < 20:
            rows.append({**r.to_dict()})
            stock += float(r.last_price) * float(r.shares)
            unreal += float(r.unrealized_pnl)
            op += 1
            continue
        pv = float(pxv)
        mval = pv * float(r.shares)
        u = mval - float(r.cost_basis)
        if str(r.ticker) in etf_exempt:
            rows.append({**r.to_dict(), "last_price": pv, "market_value": mval, "unrealized_pnl": u, "weight_pct": 0.0, "status": "OPEN"})
            stock += mval
            unreal += u
            op += 1
            continue
        if active in MODERN_STRATEGY_IDS:
            vol60_ann = float(hist_s.pct_change().tail(60).std() * np.sqrt(252.0)) if len(hist_s) >= 20 else 0.24
            if active in X15_STRATEGY_IDS:
                stop_ratio = x15.vol_adaptive_stop_ratio(vol60_ann, is_bull)
            elif active in X14_STRATEGY_IDS:
                stop_ratio = x14.vol_adaptive_stop_ratio(vol60_ann, is_bull)
            elif active in X12_STRATEGY_IDS:
                stop_ratio = x12.vol_adaptive_stop_ratio(vol60_ann, is_bull)
            else:
                stop_ratio = x11.vol_adaptive_stop_ratio(vol60_ann, is_bull)
            line = float(hist_s.tail(20).max() * stop_ratio)
            # R49 audit: require 3 consecutive bear sessions before mid-month Bear-Purge to avoid 1-day whipsaw
            bear_purge = active.startswith(("X11", "X12", "X14", "X15", "X16")) and (not is_bull) and (bear_streak >= 3)
        elif active == "X2_DUAL_ENGINE_G3_X1" or active.startswith("X6"):
            line = float(hist_s.tail(20).max() * 0.85)
            bear_purge = False
        else:
            line = float(pe.stop_line(hist_s).iloc[-1])
            bear_purge = False

        if pe.stop_trigger(pv, line) or bear_purge:
            nxt = next_session(df.Date.unique(), latest)
            oid = f"{active}|{latest.date()}|{r.ticker}|SELL"
            if nxt is not None and not (len(pending) and oid in set(pending.order_id.astype(str))):
                st = "PENDING_NEXT_OPEN" if pd.Timestamp(nxt) >= pd.Timestamp(meta.get("effective_date", "2026-12-08")) else "EXPIRED_BEFORE_EFFECTIVE_DATE"
                reason = (
                    f"{active} bear-purge (SPY < SMA200*0.985)"
                    if (bear_purge and not pe.stop_trigger(pv, line))
                    else f"trailing stop close {pv:.6f} < {line:.6f}"
                )
                neworders.append({
                    "order_id": oid,
                    "strategy_id": active,
                    "signal_date": str(latest.date()),
                    "created_at": created_ts.isoformat(),
                    "eligible_execution_date": str(nxt.date()),
                    "actual_execution_date": "",
                    "ticker": r.ticker,
                    "side": "SELL",
                    "shares": float(r.shares),
                    "target_weight": 0.0,
                    "reference_price": pv,
                    "execution_price": "",
                    "execution_status": st,
                    "status": st,
                    "reason": reason,
                })
        rows.append({**r.to_dict(), "stop_price": line, "last_price": pv, "market_value": mval, "unrealized_pnl": u, "weight_pct": 0.0, "status": "OPEN"})
        stock += mval
        unreal += u
        op += 1

    if neworders:
        pending = pd.concat([pending, pd.DataFrame(neworders)], ignore_index=True) if len(pending) else pd.DataFrame(neworders)
    write_csv(PENDING, pending.to_dict("records") if len(pending) else [], PENDING_COLUMNS)
    eq = float(meta["cash"]) + stock
    for r in rows:
        r["weight_pct"] = r["market_value"] / eq * 100 if eq else 0
    write_csv(POS, rows, ["portfolio_id", "strategy_id", "ticker", "shares", "entry_price", "entry_date", "cost_basis", "stop_price", "last_price", "market_value", "unrealized_pnl", "weight_pct", "status", "signal_date"])
    hist = pd.read_csv(HIST) if HIST.exists() else pd.DataFrame()
    hist = hist[hist.date.astype(str) != str(latest.date())]
    hist = pd.concat([hist, pd.DataFrame([{"date": str(latest.date()), "cash": float(meta["cash"]), "stock_value": stock, "equity": eq, "realized_pnl": float(meta["realized_pnl"]), "unrealized_pnl": unreal, "return_pct": (eq / 50000 - 1) * 100, "open_positions": op, "portfolio_id": PORTFOLIO_ID, "strategy_id": active}])], ignore_index=True)
    hist.to_csv(HIST, index=False)
    meta.update({"active_strategy_id": active, "equity": round(eq, 2), "positions": op, "last_mark_date": str(latest.date()), "last_portfolio_update": created_ts.isoformat()})
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    dash(meta, pos, hist, paths=paths)
    print(json.dumps({"equity": eq, "cash": meta["cash"], "positions": op, "new_sell_orders": len(neworders)}, indent=2))


def execute(paths=None):
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    meta = init_account(paths)
    active, _ = _active_strategy(paths)
    df = load_prices(paths)
    pending = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    if not len(pending):
        print("NO_PENDING")
        return 0
    latest = df.Date.max()
    effective = pd.Timestamp(meta.get("effective_date", "2026-12-08"))
    dates = pd.DatetimeIndex(sorted(df.Date.unique()))
    pos = pd.read_csv(POS) if POS.exists() else pd.DataFrame()
    txn = pd.read_csv(TXN) if TXN.exists() else pd.DataFrame()
    cash = float(meta["cash"])
    realized = float(meta["realized_pnl"])
    keep = []
    fills = 0

    # Always process SELL orders BEFORE BUY orders on the same session so exit proceeds
    # are credited to cash before new rebalance BUYs size against available funds.
    open_tickers_init = set(
        pos[pos.status.astype(str).str.upper() == "OPEN"].ticker.astype(str)
    ) if len(pos) else set()

    def _exec_order_key(rec):
        if str(rec.get("status", "")) != "PENDING_NEXT_OPEN":
            return (0, "", 0)
        sd = str(rec.get("side", "")).upper()
        tk = str(rec.get("ticker", ""))
        # SELL exits (0) -> existing-position delta trims/rebalances (1) -> new BUYs (2)
        if sd == "SELL":
            prio = 0
        elif tk in open_tickers_init:
            prio = 1
        else:
            prio = 2
        return (1, str(rec.get("eligible_execution_date", "")), prio)

    ordered_pending = sorted(pending.to_dict("records"), key=_exec_order_key)

    # Determine strategy rebalance deadband for target-weight delta rebalancing
    rebal_deadband = 0.02
    if active in X15_STRATEGY_IDS:
        import x15_engine as _x15
        rebal_deadband = float(_x15.deadband_for_mode(active))
    elif active in X14_STRATEGY_IDS:
        import x14_engine as _x14
        rebal_deadband = float(_x14.deadband_for_mode(active))
    elif active in X12_STRATEGY_IDS:
        import x12_engine as _x12
        rebal_deadband = float(_x12.REBALANCE_DEADBAND)

    def _current_equity_at(ex_dt):
        val = cash
        if len(pos):
            for _, pr in pos.iterrows():
                if str(pr.get("status", "")).upper() != "OPEN":
                    continue
                p_ex = df[(df.Date == ex_dt) & (df.Ticker == pr.ticker)].Open
                px_u = float(p_ex.iloc[0]) if len(p_ex) and math.isfinite(float(p_ex.iloc[0])) else float(pr.last_price)
                val += float(pr.shares) * px_u
        return val

    for rec in ordered_pending:
        r = pd.Series(rec)
        if str(r.status) != "PENDING_NEXT_OPEN":
            keep.append(dict(rec))
            continue
        sig = pd.Timestamp(r.signal_date)
        nxt = dates[dates > sig]
        if len(nxt) == 0 or nxt[0] > latest:
            keep.append(dict(rec))
            continue
        ex = nxt[0]
        px = df[(df.Date == ex) & (df.Ticker == r.ticker)].Open
        px = float(px.iloc[0]) if len(px) else None
        ok, why = pe.eligible_fill(sig, r.created_at, r.eligible_execution_date, ex, effective, px)
        if not ok:
            d = dict(rec)
            d["status"] = "EXPIRED_" + why
            d["execution_status"] = d["status"]
            d["reason"] = why
            keep.append(d)
            continue
        side = str(r.side).upper()
        ord_strat = str(r.get("strategy_id") or active)
        raw_sh = r.get("shares", 0)
        shares = 0.0 if (raw_sh is None or pd.isna(raw_sh) or str(raw_sh).strip() == "") else float(raw_sh)
        amount = shares * px
        cost = amount * 0.001
        if side == "SELL":
            m = pos[(pos.ticker == r.ticker) & (pos.status.astype(str).str.upper() == "OPEN")] if len(pos) else pd.DataFrame()
            if len(m) == 0 or shares <= 0:
                d = dict(rec)
                d["status"] = "REJECTED_NO_POSITION"
                keep.append(d)
                continue
            idx = m.index[0]
            remaining = float(m.loc[idx, "shares"]) - shares
            if remaining < -1e-9:
                d = dict(rec)
                d["status"] = "REJECTED_OVERSIZE"
                keep.append(d)
                continue
            basis = float(m.loc[idx, "cost_basis"]) * (shares / float(m.loc[idx, "shares"]))
            proceeds = amount - cost
            cash += proceeds
            realized += proceeds - basis
            if remaining <= 1e-9:
                pos = pos.drop(idx)
            else:
                pos.loc[idx, ["shares", "cost_basis", "last_price", "market_value", "unrealized_pnl", "weight_pct"]] = [remaining, float(m.loc[idx, "cost_basis"]) - basis, px, remaining * px, 0.0, 0.0]
            d = dict(rec)
            d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px})
            keep.append(d)
            tr = txn.to_dict("records") if len(txn) else []
            tr.append({"txn_id": f"{ord_strat}|{sig.date()}|{r.ticker}|SELL|{ex.date()}", "strategy_id": ord_strat, "signal_date": str(sig.date()), "execution_date": str(ex.date()), "ticker": r.ticker, "action": "SELL", "shares": shares, "price": px, "amount": amount, "cost": cost, "cash_after": cash, "status": "FILLED", "reason": str(r.get("reason") or "trailing stop")})
            txn = pd.DataFrame(tr)
            fills += 1
        elif side == "BUY":
            if cooldown_blocked(r.ticker, ex, txn):
                d = dict(rec)
                d.update({"status": "REJECTED_COOLDOWN_20D", "execution_status": "REJECTED_COOLDOWN_20D", "reason": "20-session post-stop cooldown"})
                keep.append(d)
                continue
            tw = float(r.target_weight) if (pd.notna(r.get("target_weight")) and str(r.get("target_weight")).strip() != "") else 0.0
            cur_eq = _current_equity_at(ex)
            existing_pos = pos[(pos.ticker == r.ticker) & (pos.status.astype(str).str.upper() == "OPEN")] if len(pos) else pd.DataFrame()
            if len(existing_pos):
                # Fixed-share duplicate BUY still rejects; target-weight rebalance order delta-rebalances cleanly!
                if shares > 0 or tw <= 0:
                    d = dict(rec)
                    d["status"] = "REJECTED_DUPLICATE_POSITION"
                    keep.append(d)
                    continue
                idx = existing_pos.index[0]
                cur_sh = float(existing_pos.loc[idx, "shares"])
                cur_val = cur_sh * px
                tgt_val = cur_eq * tw
                cur_w = cur_val / cur_eq if cur_eq > 0 else 0.0
                if abs(tw - cur_w) < rebal_deadband:
                    d = dict(rec)
                    d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px, "reason": f"within {rebal_deadband*100:.0f}% rebalance deadband"})
                    keep.append(d)
                    continue
                if tgt_val < cur_val:
                    trim_sh = float(math.floor((cur_val - tgt_val) / px))
                    trim_sh = min(trim_sh, cur_sh)
                    if trim_sh < 1.0:
                        d = dict(rec)
                        d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px, "reason": "rebalance held (integer trim < 1 share)"})
                        keep.append(d)
                        continue
                    trim_amt = trim_sh * px
                    trim_cost = trim_amt * 0.001
                    basis = float(existing_pos.loc[idx, "cost_basis"]) * (trim_sh / cur_sh)
                    proceeds = trim_amt - trim_cost
                    cash += proceeds
                    realized += proceeds - basis
                    rem_sh = cur_sh - trim_sh
                    if rem_sh <= 1e-9:
                        pos = pos.drop(idx)
                    else:
                        pos.loc[idx, ["shares", "cost_basis", "last_price", "market_value", "unrealized_pnl"]] = [rem_sh, float(existing_pos.loc[idx, "cost_basis"]) - basis, px, rem_sh * px, rem_sh * px - (float(existing_pos.loc[idx, "cost_basis"]) - basis)]
                    d = dict(rec)
                    d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px, "reason": f"rebalance trim to {tw*100:.1f}%"})
                    keep.append(d)
                    tr = txn.to_dict("records") if len(txn) else []
                    tr.append({"txn_id": f"{ord_strat}|{sig.date()}|{r.ticker}|TRIM|{ex.date()}", "strategy_id": ord_strat, "signal_date": str(sig.date()), "execution_date": str(ex.date()), "ticker": r.ticker, "action": "SELL", "shares": trim_sh, "price": px, "amount": trim_amt, "cost": trim_cost, "cash_after": cash, "status": "FILLED", "reason": f"rebalance trim to {tw*100:.1f}%"})
                    txn = pd.DataFrame(tr)
                    fills += 1
                    continue
                add_sh = float(math.floor(min((tgt_val - cur_val) / px, cash / (px * 1.001))))
                if add_sh < 1.0:
                    d = dict(rec)
                    d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px, "reason": "rebalance held (insufficient free cash for >= 1 integer share)"})
                    keep.append(d)
                    continue
                add_amt = add_sh * px
                add_cost = add_amt * 0.001
                cash -= add_amt + add_cost
                new_sh = cur_sh + add_sh
                new_basis = float(existing_pos.loc[idx, "cost_basis"]) + add_amt + add_cost
                pos.loc[idx, ["shares", "cost_basis", "entry_price", "last_price", "market_value", "unrealized_pnl"]] = [new_sh, new_basis, new_basis / new_sh, px, new_sh * px, new_sh * px - new_basis]
                d = dict(rec)
                d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px, "reason": f"rebalance top-up to {tw*100:.1f}%"})
                keep.append(d)
                tr = txn.to_dict("records") if len(txn) else []
                tr.append({"txn_id": f"{ord_strat}|{sig.date()}|{r.ticker}|BUY|{ex.date()}", "strategy_id": ord_strat, "signal_date": str(sig.date()), "execution_date": str(ex.date()), "ticker": r.ticker, "action": "BUY", "shares": add_sh, "price": px, "amount": add_amt, "cost": add_cost, "cash_after": cash, "status": "FILLED", "reason": f"rebalance top-up to {tw*100:.1f}%"})
                txn = pd.DataFrame(tr)
                fills += 1
                continue
            raw_sh_buy = min(shares, cash / (px * 1.001)) if shares > 0 else min((cur_eq * tw) / px, cash / (px * 1.001))
            sh = float(math.floor(raw_sh_buy))
            if sh < 1.0:
                keep.append(dict(rec))
                continue
            amount = sh * px
            cost = amount * 0.001
            cash -= amount + cost
            pos = pd.concat([pos, pd.DataFrame([{"portfolio_id": PORTFOLIO_ID, "strategy_id": ord_strat, "ticker": r.ticker, "shares": sh, "entry_price": px, "entry_date": str(ex.date()), "cost_basis": amount + cost, "stop_price": 0.0, "last_price": px, "market_value": sh * px, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": str(sig.date())}])], ignore_index=True)
            d = dict(rec)
            d.update({"status": "FILLED", "execution_status": "FILLED", "actual_execution_date": str(ex.date()), "execution_price": px})
            keep.append(d)
            tr = txn.to_dict("records") if len(txn) else []
            tr.append({"txn_id": f"{ord_strat}|{sig.date()}|{r.ticker}|BUY|{ex.date()}", "strategy_id": ord_strat, "signal_date": str(sig.date()), "execution_date": str(ex.date()), "ticker": r.ticker, "action": "BUY", "shares": sh, "price": px, "amount": amount, "cost": cost, "cash_after": cash, "status": "FILLED", "reason": "next-session open"})
            txn = pd.DataFrame(tr)
            fills += 1
    if len(pos):
        pos.to_csv(POS, index=False)
    elif POS.exists():
        pd.DataFrame(columns=pos.columns).to_csv(POS, index=False)
    if len(txn):
        txn.to_csv(TXN, index=False)
    write_csv(PENDING, keep, PENDING_COLUMNS)
    meta["cash"] = round(cash, 2)
    meta["realized_pnl"] = round(realized, 2)
    meta["equity"] = round(cash + sum(float(x.shares) * float(x.last_price) for _, x in pos.iterrows()), 2)
    META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    dash(paths=paths)
    print(json.dumps({"fills": fills, "remaining": len(keep), "cash": cash}, indent=2))
    return 0


def _compute_dashboard_signals(df: pd.DataFrame, pos: pd.DataFrame, pend: pd.DataFrame, sectors: dict, meta: dict) -> dict:
    """Compute strictly-causal 4-light strategy regime telemetry & GICS sector risk budget for dashboard UI."""
    out = {
        "spy_close": None,
        "spy_sma200": None,
        "spy_vs_sma200_pct": None,
        "spy_sma50": None,
        "spy_below_sma50": False,
        "irx_pct": None,
        "tlt_close": None,
        "tlt_sma150": None,
        "tlt_vs_sma150_pct": None,
        "is_rate_hike": bool(meta.get("is_rate_hike", False)),
        "is_bull": bool(meta.get("is_bull", False)),
        "lqd_ief_r63_pct": None,
        "credit_stress": False,
        "vix_latest": None,
        "vix_calm_ok": False,
        "sector_weights_pct": {},
        "max_single_stock_pct": 0.0,
        "max_sector_pct": 0.0,
        "asof_date": None,
    }
    if df is None or df.empty or "SPY" not in set(df.Ticker):
        return out
    try:
        spy_s = df[df.Ticker == "SPY"].sort_values("Date").set_index("Date").Close.dropna()
        if len(spy_s):
            out["asof_date"] = str(spy_s.index[-1].date())
            sc = float(spy_s.iloc[-1])
            out["spy_close"] = round(sc, 2)
            if len(spy_s) >= 200:
                s200 = float(spy_s.tail(200).mean())
                out["spy_sma200"] = round(s200, 2)
                out["spy_vs_sma200_pct"] = round((sc / s200 - 1.0) * 100.0, 2)
            if len(spy_s) >= 50:
                s50 = float(spy_s.tail(50).mean())
                out["spy_sma50"] = round(s50, 2)
                out["spy_below_sma50"] = bool(sc < s50)

        tlt_s = df[df.Ticker == "TLT"].sort_values("Date").set_index("Date").Close.dropna()
        if len(tlt_s):
            tc = float(tlt_s.iloc[-1])
            out["tlt_close"] = round(tc, 2)
            if len(tlt_s) >= 150:
                t150 = float(tlt_s.tail(150).mean())
                out["tlt_sma150"] = round(t150, 2)
                out["tlt_vs_sma150_pct"] = round((tc / t150 - 1.0) * 100.0, 2)

        irx_s = df[df.Ticker == "^IRX"].sort_values("Date").Close.dropna()
        if len(irx_s):
            out["irx_pct"] = round(float(irx_s.iloc[-1]), 2)

        vix_s = df[df.Ticker == "^VIX"].sort_values("Date").Close.dropna()
        if len(vix_s):
            vx = float(vix_s.iloc[-1])
            out["vix_latest"] = round(vx, 2)
            out["vix_calm_ok"] = bool((not out["is_rate_hike"]) and vx < 19.5)

        lqd_s = df[df.Ticker == "LQD"].sort_values("Date").set_index("Date").Close.dropna()
        ief_s = df[df.Ticker == "IEF"].sort_values("Date").set_index("Date").Close.dropna()
        common = lqd_s.index.intersection(ief_s.index)
        if len(common) >= 64:
            ratio = lqd_s.loc[common] / ief_s.loc[common]
            r63 = float(ratio.iloc[-1] / ratio.iloc[-64] - 1.0)
            out["lqd_ief_r63_pct"] = round(r63 * 100.0, 2)
            out["credit_stress"] = bool(out["spy_below_sma50"] and r63 < -0.015)

        # Sector & single-stock exposure from OPEN positions (or active PENDING_NEXT_OPEN target weights if flat)
        w_map = {}
        if len(pos):
            op = pos[pos.status.astype(str).str.upper() == "OPEN"]
            for _, r in op.iterrows():
                w_map[str(r.ticker)] = float(r.get("weight_pct", 0.0) or 0.0)
        if not w_map and len(pend):
            ap = pend[(pend.status.astype(str) == "PENDING_NEXT_OPEN") & (pend.side.astype(str).str.upper() == "BUY")]
            for _, r in ap.iterrows():
                tw = float(r.get("target_weight", 0.0) or 0.0) * 100.0
                if tw > 0:
                    w_map[str(r.ticker)] = tw
        sec_w = {}
        max_stk = 0.0
        for tk, wp in w_map.items():
            if tk in X11_ETF_SET:
                continue
            max_stk = max(max_stk, wp)
            sec = sectors.get(tk, "Other")
            sec_w[sec] = round(sec_w.get(sec, 0.0) + wp, 2)
        out["sector_weights_pct"] = dict(sorted(sec_w.items(), key=lambda kv: -kv[1]))
        out["max_single_stock_pct"] = round(max_stk, 2)
        out["max_sector_pct"] = round(max(sec_w.values()), 2) if sec_w else 0.0

        # R82+R85 5-Factor Bidirectional Regime Risk Thermometer + Pollet-Wilson Implied Correlation
        try:
            import x15_engine as _x15
            close_piv = df.pivot(index="Date", columns="Ticker", values="Close").sort_index()
            if "SPY" in close_piv.columns:
                valid_d = close_piv.index[close_piv["SPY"].notna()]
                close_piv = close_piv.loc[valid_d]
                etf_c = close_piv[[c for c in close_piv.columns if c in X11_ETF_SET]].copy()
                stk_c = close_piv[[c for c in close_piv.columns if c in sectors and c not in X11_ETF_SET and not str(c).startswith("^")]].copy()
                vix_ser = close_piv["^VIX"].dropna() if "^VIX" in close_piv.columns else None
                risk_5f, tdiag = _x15.compute_regime_thermometer_5f(stk_c, etf_c, vix_ser)
                vx_v = out.get("vix_latest") if out.get("vix_latest") is not None else 20.0
                if not out["is_bull"]:
                    gear = "BEAR_DEFENSIVE"
                elif tdiag.get("corr_gate_active") or risk_5f >= 0.55:
                    gear = "TOP_WARNING"
                elif risk_5f < 0.30 and (not out["is_rate_hike"]) and vx_v < 18.5:
                    gear = "CALM_BULL_OFFENSE"
                else:
                    gear = "BALANCED_BULL"
                out["thermometer"] = {
                    "score_100": round(risk_5f * 100.0, 1),
                    "gear": gear,
                    **tdiag,
                }
        except Exception:
            pass
    except Exception:
        pass
    return out


def dash(meta=None, pos=None, hist=None, paths=None):
    p = resolve_paths(paths)
    META, POS, TXN, PENDING, HIST, DASH, REG = p.meta, p.pos, p.txn, p.pending, p.hist, p.dash, p.reg
    meta = meta or init_account(paths)
    active, reg = _active_strategy(paths)
    pos = pd.read_csv(POS) if POS.exists() else pd.DataFrame()
    hist = pd.read_csv(HIST) if HIST.exists() else pd.DataFrame()
    pend = pd.read_csv(PENDING) if PENDING.exists() else pd.DataFrame()
    txn_df = pd.read_csv(TXN) if TXN.exists() else pd.DataFrame()
    try:
        px_df = load_prices(paths)
        sec_map = _sector_map(paths)
    except Exception:
        px_df, sec_map = pd.DataFrame(), {}
    sig_diag = _compute_dashboard_signals(px_df, pos, pend, sec_map, meta)

    arch_entry = next((s for s in reg.get("strategy_archive", []) if s.get("id") == active), {})
    bt_ret = arch_entry.get("return_20bps", reg.get("backtest_return_20bps", 18.89))
    bt_sharpe = arch_entry.get("sharpe_20bps", reg.get("backtest_sharpe_20bps", 1.267))
    bt_mdd = arch_entry.get("mdd_20bps", reg.get("backtest_mdd_20bps", -0.1459))
    bt_cagr = arch_entry.get("cagr_20y", reg.get("backtest_cagr", 0.1614))

    out = {
        "schema": 1,
        "generated_at": now(),
        "strategy": {
            "id": active,
            "name": active,
            "status": meta.get("status"),
            "effective_date": meta.get("effective_date"),
            "version": VERSION,
            "source_poc": meta.get("source_poc", reg.get("source_poc", "R48_G1_SECREL_6%")),
            "backtest_return": bt_ret,
            "backtest_cagr": bt_cagr,
            "backtest_sharpe": bt_sharpe,
            "backtest_max_drawdown": bt_mdd,
            "clean_pit_sharpe": arch_entry.get("clean_pit_sharpe", reg.get("clean_pit_sharpe", 1.067)),
            "clean_pit_mdd": arch_entry.get("clean_pit_mdd", reg.get("clean_pit_mdd", -0.1077)),
            "dsr_212": arch_entry.get("dsr_531", arch_entry.get("dsr_392", arch_entry.get("dsr_314", arch_entry.get("dsr_212", reg.get("dsr_531", reg.get("dsr_392", reg.get("dsr_212", 0.995))))))),
            "dsr_314": arch_entry.get("dsr_531", arch_entry.get("dsr_392", arch_entry.get("dsr_314", reg.get("dsr_531", reg.get("dsr_392", 0.995))))),
            "dsr_392": arch_entry.get("dsr_531", arch_entry.get("dsr_392", arch_entry.get("dsr_314", reg.get("dsr_531", reg.get("dsr_392", 0.995))))),
            "dsr_531": arch_entry.get("dsr_531", arch_entry.get("dsr_392", arch_entry.get("dsr_314", reg.get("dsr_531", reg.get("dsr_392", 0.995))))),
            "trades_per_year": arch_entry.get("trades_per_year", reg.get("trades_per_year", 49.5)),
            "max_drawdown_target": 0.25,
            "model_id": "deepseek-flash",
            "auto_fallback": False,
            "last_signal_at": meta.get("last_signal_at"),
            "benchmark_status": meta.get("benchmark_status"),
            "pit_status": meta.get("pit_status"),
        },
        "regime": meta.get("regime", "UNKNOWN"),
        "stock_weight_pct": meta.get("stock_weight_pct", 0),
        "etf_weight_pct": meta.get("etf_weight_pct", 0),
        "cash_weight_pct": meta.get("cash_weight_pct", 0),
        "signals": sig_diag,
        "portfolio": {
            "portfolio_id": PORTFOLIO_ID,
            "cash": meta.get("cash"),
            "equity": meta.get("equity"),
            "positions_count": int((pos.status.astype(str).str.upper() == "OPEN").sum()) if len(pos) else 0,
            "realized_pnl": meta.get("realized_pnl"),
            "return_pct": (float(meta.get("equity", 50000)) / 50000 - 1) * 100,
            "last_trade_date": hist.iloc[-1].date if len(hist) else None,
            "last_update": meta.get("last_portfolio_update"),
            "positions": pos.to_dict("records") if len(pos) else [],
            "pending_orders": pend.to_dict("records") if len(pend) else [],
            "transactions": txn_df.tail(50).to_dict("records") if len(txn_df) else [],
            "history": hist.tail(120).to_dict("records") if len(hist) else [],
        },
        "runtime": {
            "generated_at": now(),
            "last_signal_at": meta.get("last_signal_at"),
            "last_portfolio_update": meta.get("last_portfolio_update"),
            "stale": False,
        },
    }

    def _clean(v):
        if isinstance(v, dict):
            return {k: _clean(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_clean(x) for x in v]
        try:
            if isinstance(v, float) and not math.isfinite(v):
                return None
        except Exception:
            pass
        return v

    DASH.parent.mkdir(parents=True, exist_ok=True)
    DASH.write_text(json.dumps(_clean(out), indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["init", "scan", "execute", "mark", "dashboard"], default="dashboard")
    a = ap.parse_args()
    if a.mode == "init":
        print(json.dumps(init_account(), indent=2))
    elif a.mode == "scan":
        return scan()
    elif a.mode == "execute":
        return execute()
    elif a.mode == "mark":
        return mark()
    else:
        dash()
        print("dashboard written")


if __name__ == "__main__":
    raise SystemExit(main())
