"""Account-Level Hard Kill Switch (Independent Pre-Trade Guardrail).

Evaluated strictly BEFORE any broker order submission in broker_executor.py.
If ANY of the 4 hard checks triggers, ALL new orders for the session are aborted immediately:
  1. Core market / haven ticker data missing or stale (> max_stale_calendar_days behind today_ny).
  2. Suspected unadjusted split or dirty-data single-day price jump (> +/-45% without known split record).
  3. Same-day duplicate order detected on broker for the same (symbol, side).
  4. Local CSV ledger (mom_stop12_5_meta.json) vs live Broker equity drift > 1.5%.

Strictly read-only on production ledgers; zero strategy modifications.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import pandas as pd

CORE_GUARD_TICKERS: Tuple[str, ...] = ("SPY", "UUP", "SHY", "^IRX", "GLD", "TLT", "IEF")
DEFAULT_MAX_STALE_CALENDAR_DAYS = 5
DEFAULT_MAX_SINGLE_DAY_JUMP = 0.45   # +/- 45% unadjusted split / dirty-data guard
DEFAULT_MAX_EQUITY_DRIFT_PCT = 0.015 # 1.5% local CSV vs broker equity drift limit


@dataclass(frozen=True)
class KillSwitchConfig:
    core_tickers: Tuple[str, ...] = CORE_GUARD_TICKERS
    max_stale_calendar_days: int = DEFAULT_MAX_STALE_CALENDAR_DAYS
    max_single_day_jump: float = DEFAULT_MAX_SINGLE_DAY_JUMP
    max_equity_drift_pct: float = DEFAULT_MAX_EQUITY_DRIFT_PCT
    known_splits: Tuple[str, ...] = ()


@dataclass
class KillSwitchReport:
    triggered: bool
    reasons: List[str] = field(default_factory=list)
    checks: Dict[str, Dict[str, object]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "triggered": bool(self.triggered),
            "reasons": list(self.reasons),
            "checks": dict(self.checks),
        }


def _parse_iso_date(val: str) -> Optional[date]:
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except Exception:
        return None


def _is_twap_coid(coid: str) -> bool:
    s = str(coid or "").upper()
    return "_T1" in s or "_T2" in s or s.endswith("T1") or s.endswith("T2")


def evaluate_kill_switch(
    *,
    today_ny: str,
    broker_equity: float,
    recent_orders: Sequence[Dict[str, object]],
    planned_sides: Optional[Sequence[Tuple[str, str]]] = None,
    price_history_csv: Optional[Path] = None,
    price_df: Optional[pd.DataFrame] = None,
    meta_json: Optional[Path] = None,
    live_quotes: Optional[Dict[str, Tuple[float, Optional[float]]]] = None,
    watch_symbols: Optional[Iterable[str]] = None,
    config: Optional[KillSwitchConfig] = None,
) -> KillSwitchReport:
    """Run all 4 independent Kill Switch checks. Never raises on malformed data (fails closed!)."""
    cfg = config or KillSwitchConfig()
    reasons: List[str] = []
    checks: Dict[str, Dict[str, object]] = {}
    today_d = _parse_iso_date(today_ny)
    known_split_set = {s.strip().upper() for s in cfg.known_splits}

    # Load price history once if provided
    df: Optional[pd.DataFrame] = price_df
    if df is None and price_history_csv is not None and price_history_csv.exists():
        try:
            df = pd.read_csv(price_history_csv, usecols=["Date", "Ticker", "Close"])
        except Exception as exc:
            reasons.append(f"CORE_DATA_READ_ERROR: {exc}")
            checks["core_data_freshness"] = {"ok": False, "error": str(exc)}
            df = None

    # --- Check 1: Core Market & Haven Data Presence + Freshness ---
    missing_core: List[str] = []
    stale_core: List[str] = []
    if df is not None and len(df):
        d_sub = df.copy()
        d_sub["Ticker"] = d_sub["Ticker"].astype(str).str.strip().str.upper()
        d_sub["Close"] = pd.to_numeric(d_sub["Close"], errors="coerce")
        d_sub = d_sub.dropna(subset=["Close"])
        d_sub = d_sub[d_sub["Close"] > 0]
        latest_by_tk = d_sub.groupby("Ticker")["Date"].max().to_dict()

        for tk in cfg.core_tickers:
            last_dt_s = latest_by_tk.get(tk.upper())
            if not last_dt_s:
                missing_core.append(tk)
                continue
            last_d = _parse_iso_date(str(last_dt_s))
            if last_d is None:
                missing_core.append(tk)
                continue
            if today_d is not None:
                age_days = (today_d - last_d).days
                if age_days > cfg.max_stale_calendar_days:
                    stale_core.append(f"{tk}({last_d.isoformat()}, {age_days}d old)")

        if missing_core:
            reasons.append(f"CORE_DATA_MISSING: {', '.join(missing_core)}")
        if stale_core:
            reasons.append(f"CORE_DATA_STALE (>{cfg.max_stale_calendar_days}d): {', '.join(stale_core)}")
        checks["core_data_freshness"] = {
            "ok": not (missing_core or stale_core),
            "missing": missing_core,
            "stale": stale_core,
            "max_stale_days": cfg.max_stale_calendar_days,
        }
    elif price_history_csv is not None and not price_history_csv.exists():
        reasons.append(f"CORE_DATA_MISSING: price history file not found ({price_history_csv.name})")
        checks["core_data_freshness"] = {"ok": False, "missing": list(cfg.core_tickers), "stale": []}
    else:
        checks["core_data_freshness"] = {"ok": True, "skipped": True}

    # --- Check 2: Suspected Unadjusted Split / Dirty-Data Jump (> +/-45%) ---
    jump_alerts: List[str] = []
    watch_set: Set[str] = {t.upper() for t in cfg.core_tickers}
    if watch_symbols:
        watch_set.update(str(s).strip().upper() for s in watch_symbols if str(s).strip())

    if df is not None and len(df):
        d_sub = df[df["Ticker"].astype(str).str.upper().isin(watch_set)].copy()
        d_sub["Ticker"] = d_sub["Ticker"].astype(str).str.upper()
        d_sub["Close"] = pd.to_numeric(d_sub["Close"], errors="coerce")
        d_sub = d_sub.dropna(subset=["Close"]).sort_values(["Ticker", "Date"])
        for tk, grp in d_sub.groupby("Ticker"):
            if tk in known_split_set or len(grp) < 2:
                continue
            c_prev = float(grp["Close"].iloc[-2])
            c_last = float(grp["Close"].iloc[-1])
            if c_prev > 0 and math.isfinite(c_prev) and math.isfinite(c_last):
                ret = c_last / c_prev - 1.0
                if abs(ret) > cfg.max_single_day_jump:
                    jump_alerts.append(f"{tk} hist {ret * 100:+.1f}% ({c_prev:.2f}->{c_last:.2f})")

    if live_quotes:
        for sym, (px, prev_c) in live_quotes.items():
            tk = str(sym).strip().upper()
            if tk in known_split_set:
                continue
            if prev_c is not None and prev_c > 0 and px > 0 and math.isfinite(px) and math.isfinite(prev_c):
                ret = px / prev_c - 1.0
                if abs(ret) > cfg.max_single_day_jump:
                    jump_alerts.append(f"{tk} live {ret * 100:+.1f}% ({prev_c:.2f}->{px:.2f})")

    if jump_alerts:
        reasons.append(f"DIRTY_DATA_JUMP (>{cfg.max_single_day_jump * 100:.0f}%): {', '.join(jump_alerts)}")
    checks["dirty_data_jump"] = {
        "ok": len(jump_alerts) == 0,
        "threshold_pct": round(cfg.max_single_day_jump * 100.0, 1),
        "alerts": jump_alerts,
    }

    # --- Check 3: Same-Day Duplicate Order Guard ---
    dup_alerts: List[str] = []
    active_today_counts: Dict[Tuple[str, str], int] = {}
    for o in recent_orders or []:
        st = str(o.get("status") or "").upper()
        if st in ("CANCELED", "CANCELLED", "EXPIRED", "REJECTED"):
            continue
        created = str(o.get("created_at") or "")
        if not created.startswith(today_ny):
            continue
        otype = str(o.get("order_type") or "").upper()
        if "STOP" in otype:
            continue  # Protective GTC stop is separate from regular rebalance order
        coid = str(o.get("client_order_id") or "")
        if _is_twap_coid(coid):
            continue  # Intentional TWAP tranche pair
        sym = str(o.get("symbol") or "").strip().upper()
        side = str(o.get("side") or "").strip().upper()
        if sym and side:
            key = (sym, side)
            active_today_counts[key] = active_today_counts.get(key, 0) + 1

    for (sym, side), cnt in sorted(active_today_counts.items()):
        if cnt >= 2:
            dup_alerts.append(f"{side} {sym} already has {cnt} active/filled orders on {today_ny}")

    if planned_sides:
        seen_plan: Set[Tuple[str, str]] = set()
        for sym, side in planned_sides:
            k = (str(sym).strip().upper(), str(side).strip().upper())
            if k in seen_plan:
                dup_alerts.append(f"duplicate planned intent {k[1]} {k[0]} on {today_ny}")
            seen_plan.add(k)
            if active_today_counts.get(k, 0) >= 1:
                dup_alerts.append(f"same-day order already exists for {k[1]} {k[0]} on {today_ny}")

    if dup_alerts:
        reasons.append(f"DUPLICATE_ORDER_SAME_DAY: {'; '.join(dup_alerts)}")
    checks["same_day_duplicate"] = {
        "ok": len(dup_alerts) == 0,
        "alerts": dup_alerts,
    }

    # --- Check 4: Local CSV Ledger vs Broker Equity Drift (> 1.5%) ---
    # Dividend-aware protection: when a held ETF/stock pays a cash dividend (e.g. UUP annual payout)
    # credited to broker cash while local CSV doesn't book cash dividends, credit up to the verified
    # recent holding dividend amount ONLY when broker_equity > csv_equity so genuine losses still trip.
    drift_pct: Optional[float] = None
    csv_eq: Optional[float] = None
    div_adj_usd = 0.0
    drift_ok = True
    if meta_json is not None and meta_json.exists() and broker_equity > 0:
        try:
            meta = json.loads(meta_json.read_text(encoding="utf-8"))
            if meta.get("equity") is not None and float(meta["equity"]) > 0:
                csv_eq = float(meta["equity"])
                eff_csv_eq = csv_eq
                if broker_equity > csv_eq:
                    div_p = meta_json.parent / "dashboard" / "data" / "holding_dividends.json"
                    if div_p.exists():
                        try:
                            dv = json.loads(div_p.read_text(encoding="utf-8"))
                            rec_div = float((dv.get("summary") or {}).get("total_recent_div_broker_usd") or 0.0)
                            if rec_div > 0:
                                div_adj_usd = min(rec_div, broker_equity - csv_eq)
                                eff_csv_eq = csv_eq + div_adj_usd
                        except Exception:
                            pass
                drift_pct = (broker_equity / eff_csv_eq) - 1.0
                if abs(drift_pct) > cfg.max_equity_drift_pct:
                    drift_ok = False
                    reasons.append(
                        f"EQUITY_DRIFT_BREACH: broker ${broker_equity:.2f} vs CSV ${csv_eq:.2f} "
                        f"({drift_pct * 100:+.2f}%, limit +/-{cfg.max_equity_drift_pct * 100:.1f}%)"
                    )
        except Exception as exc:
            drift_ok = False
            reasons.append(f"EQUITY_DRIFT_META_ERROR: {exc}")
    checks["equity_drift"] = {
        "ok": drift_ok,
        "csv_equity": round(csv_eq, 2) if csv_eq is not None else None,
        "broker_equity": round(broker_equity, 2),
        "dividend_adjusted_usd": round(div_adj_usd, 2),
        "drift_pct": round(drift_pct * 100.0, 3) if drift_pct is not None else None,
        "limit_pct": round(cfg.max_equity_drift_pct * 100.0, 2),
    }

    return KillSwitchReport(triggered=len(reasons) > 0, reasons=reasons, checks=checks)
