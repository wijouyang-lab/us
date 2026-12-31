#!/usr/bin/env python3
"""US 23/5 Overnight & Extended-Hours Black-Swan Read-Only Sentinel.

Monitors Nasdaq / NYSE Arca 23-hour sessions (Night 21:00-04:00 ET, Pre-Market 04:00-09:30 ET,
After-Hours 16:00-20:00 ET) plus CME 23/5 deep equity index futures (ES=F, NQ=F) and ^VIX alongside
live holdings across all 6 Alpaca paper accounts.

STRICTLY READ-ONLY:
  - Pure Python stdlib (zero pip dependencies; safe in lightweight GitHub Actions runners).
  - NEVER places, modifies, or cancels any broker order.
  - NEVER writes to X16_THERM ledgers or strategy parameters.
  - Designed solely to push early WeChat/mobile warnings during Beijing daytime (US Night Session)
    while explicitly instructing to wait for RTH core liquidity (09:35 ET TWAP/Limit) before acting.
"""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
NY_TZ = ZoneInfo("America/New_York")
BJ_TZ = ZoneInfo("Asia/Shanghai")

CASH_PROXY_ETFS = {"BIL", "SGOV", "SHV", "SHY"}
FUTURES_SYMBOLS = {"ES=F", "NQ=F"}
INDEX_SYMBOLS = {"^VIX"}

# Conservative high-signal black-swan thresholds (zero spam)
THRESHOLDS = {
    "es_warn_pct": -2.5,
    "es_crit_pct": -4.0,
    "nq_warn_pct": -3.0,
    "nq_crit_pct": -5.0,
    "vix_level_crit": 30.0,
    "vix_jump_pct": 25.0,
    "holding_drop_pct": -5.0,
    "holding_surge_pct": 12.0,
    "cash_proxy_drop_pct": -3.0,
    "dirty_tick_max_abs_pct": 45.0,
}

SESSION_LABELS_ZH = {
    "NIGHT_23_5": "🌙 美东 23/5 夜盘 (21:00–04:00 ET)",
    "PRE_MARKET": "🌅 美东盘前 (04:00–09:30 ET)",
    "RTH_CORE": "🔔 美东常规盘 (09:30–16:00 ET)",
    "AFTER_HOURS": "🌆 美东盘后 (16:00–20:00 ET)",
    "MAINTENANCE_PAUSE": "⏸️ 美东 23/5 清算停市 (20:00–21:00 ET)",
    "WEEKEND_CLOSED": "🛌 周末休市",
}


def classify_us_23h_session(now_utc: Optional[datetime] = None) -> str:
    """Classify current US equity 23/5 trading session in America/New_York time."""
    dt_ny = (now_utc or datetime.now(timezone.utc)).astimezone(NY_TZ)
    wd = dt_ny.weekday()  # Mon=0 .. Sun=6
    hm = dt_ny.hour * 60 + dt_ny.minute

    if wd == 5:  # Saturday all day
        return "WEEKEND_CLOSED"
    if wd == 6:  # Sunday: 23/5 Night Session opens at 21:00 ET
        return "NIGHT_23_5" if hm >= 21 * 60 else "WEEKEND_CLOSED"
    if wd == 4 and hm >= 20 * 60:  # Friday after 20:00 ET -> weekend
        return "WEEKEND_CLOSED"

    if hm < 4 * 60:
        return "NIGHT_23_5"
    if hm < 9 * 60 + 30:
        return "PRE_MARKET"
    if hm < 16 * 60:
        return "RTH_CORE"
    if hm < 20 * 60:
        return "AFTER_HOURS"
    if hm < 21 * 60:
        return "MAINTENANCE_PAUSE"
    return "NIGHT_23_5"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def discover_active_holdings(data_dir: Path = DATA_DIR, max_tickers: int = 15) -> List[Dict[str, Any]]:
    """Collect active holdings across Account #1 (X16_THERM) and all 6 Alpaca arena accounts."""
    exposure: Dict[str, float] = {}
    owners: Dict[str, List[str]] = {}

    def _add(sym: Any, mv: float, tag: str) -> None:
        tk = str(sym or "").strip().upper()
        if not tk or tk in ("USD", "CASH", "SPY", "QQQ"):
            return
        exposure[tk] = exposure.get(tk, 0.0) + max(0.0, float(mv or 0.0))
        owners.setdefault(tk, [])
        if tag not in owners[tk]:
            owners[tk].append(tag)

    # 1) Primary Account #1 broker snapshot
    bp = _load_json(data_dir / "broker_paper.json")
    for p in bp.get("positions") or []:
        _add(p.get("symbol"), float(p.get("market_value") or 0.0), "主户#1(X16)")

    # 2) Frozen X16_THERM dashboard snapshot fallback
    dash = _load_json(data_dir / "mom_stop12_5.json")
    for p in (dash.get("portfolio") or {}).get("positions") or []:
        _add(p.get("ticker") or p.get("symbol"), float(p.get("market_value") or 0.0), "主户#1(X16)")

    # 3) All 6 Alpaca multi-school accounts
    arena = _load_json(data_dir / "multi_school_broker_arena.json")
    for acct in arena.get("accounts") or []:
        snum = acct.get("slot_num")
        tag = f"户#{snum}" if snum else str(acct.get("slot") or "Arena")
        for p in acct.get("positions") or []:
            _add(p.get("symbol"), float(p.get("market_value") or 0.0), tag)

    ranked = sorted(exposure.items(), key=lambda kv: (-kv[1], kv[0]))[:max_tickers]
    return [
        {
            "symbol": tk,
            "total_usd": round(mv, 2),
            "owners": owners.get(tk, []),
            "is_cash_proxy": tk in CASH_PROXY_ETFS,
        }
        for tk, mv in ranked
    ]


def fetch_yahoo_extended_quote(symbol: str, timeout: int = 8) -> Optional[Dict[str, Any]]:
    """Fetch live / extended-hours quote via Yahoo Finance v8 chart API using stdlib urllib."""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
        "?range=2d&interval=5m&includePrePost=true"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status >= 400:
                return None
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None

    results = (payload.get("chart") or {}).get("result") or []
    if not results:
        return None
    res = results[0]
    meta = res.get("meta") or {}
    reg_px = meta.get("regularMarketPrice")
    reg_ts = meta.get("regularMarketTime")
    prev_close = meta.get("previousClose") or meta.get("chartPreviousClose")

    timestamps = res.get("timestamp") or []
    quotes = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []

    last_bar_px: Optional[float] = None
    last_bar_ts: Optional[int] = None
    last_bar_vol: Optional[float] = None
    for ts, cl, vol in zip(reversed(timestamps), reversed(closes), reversed(volumes)):
        if cl is not None and math.isfinite(float(cl)) and float(cl) > 0:
            last_bar_px = float(cl)
            last_bar_ts = int(ts) if ts is not None else None
            last_bar_vol = float(vol) if vol is not None else None
            break

    return {
        "symbol": symbol,
        "regular_price": float(reg_px) if reg_px is not None else None,
        "regular_time": int(reg_ts) if reg_ts is not None else None,
        "prev_close": float(prev_close) if prev_close is not None else None,
        "last_bar_price": last_bar_px,
        "last_bar_time": last_bar_ts,
        "last_bar_volume": last_bar_vol,
    }


def compute_effective_move(quote: Dict[str, Any], session: str) -> Tuple[Optional[float], Optional[float], Optional[float], str]:
    """Return (live_px, ref_px, move_pct, basis_label) with strict anti-stale and anti-dirty-tick guards."""
    sym = str(quote.get("symbol") or "")
    reg_px = quote.get("regular_price")
    reg_ts = quote.get("regular_time")
    prev_close = quote.get("prev_close")
    bar_px = quote.get("last_bar_price")
    bar_ts = quote.get("last_bar_time")

    if sym in FUTURES_SYMBOLS or sym in INDEX_SYMBOLS:
        live_px = bar_px if (bar_px and bar_px > 0) else reg_px
        ref_px = prev_close if (prev_close and prev_close > 0) else reg_px
        basis = "vs前结算"
    elif session in ("NIGHT_23_5", "PRE_MARKET", "AFTER_HOURS"):
        # During extended/overnight hours, compare fresher extended print against official RTH close!
        ref_px = reg_px if (reg_px and reg_px > 0) else prev_close
        is_fresher_ext = (
            bar_px is not None
            and bar_px > 0
            and bar_ts is not None
            and reg_ts is not None
            and bar_ts > reg_ts
        )
        if is_fresher_ext:
            live_px = bar_px
            basis = "夜盘/盘外vs收盘"
        else:
            # No new extended print since RTH close -> do not re-alert stale regular session move
            return reg_px, ref_px, 0.0, "无新盘外成交"
    else:
        live_px = reg_px if (reg_px and reg_px > 0) else bar_px
        ref_px = prev_close if (prev_close and prev_close > 0) else reg_px
        basis = "盘中vs昨收"

    if not live_px or not ref_px or live_px <= 0 or ref_px <= 0:
        return None, None, None, basis

    move_pct = round((live_px / ref_px - 1.0) * 100.0, 2)
    if abs(move_pct) > THRESHOLDS["dirty_tick_max_abs_pct"]:
        # Reject uncorroborated single-share dirty tick or stock-split artifact
        return live_px, ref_px, None, "疑似脏价已过滤"

    return round(live_px, 2), round(ref_px, 2), move_pct, basis


def evaluate_overnight_sentinel(
    data_dir: Path = DATA_DIR,
    now_dt: Optional[datetime] = None,
    quote_fetcher: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
    force_check: bool = False,
) -> Dict[str, Any]:
    """Run read-only 23/5 overnight & extended-hours black-swan scan. Never modifies orders or ledgers."""
    now = now_dt or datetime.now(timezone.utc)
    session = classify_us_23h_session(now)
    session_zh = SESSION_LABELS_ZH.get(session, session)
    bj_str = now.astimezone(BJ_TZ).strftime("%Y-%m-%d %H:%M 北京时间")
    ny_str = now.astimezone(NY_TZ).strftime("%Y-%m-%d %H:%M ET")

    if not force_check and session in ("WEEKEND_CLOSED", "MAINTENANCE_PAUSE"):
        return {
            "checked_at_utc": now.replace(microsecond=0).isoformat(),
            "session": session,
            "session_zh": session_zh,
            "time_bj": bj_str,
            "time_ny": ny_str,
            "status": "SKIPPED_CLOSED",
            "alert_count": 0,
            "alerts": [],
            "snapshots": [],
        }

    fetcher = quote_fetcher or fetch_yahoo_extended_quote
    holdings = discover_active_holdings(data_dir)
    holding_map = {h["symbol"]: h for h in holdings}
    macro_syms = ["ES=F", "NQ=F", "SPY", "QQQ", "^VIX"]
    all_syms = macro_syms + [h["symbol"] for h in holdings if h["symbol"] not in macro_syms]

    snapshots: List[Dict[str, Any]] = []
    alerts: List[Dict[str, Any]] = []
    fetched_ok = 0

    for sym in all_syms:
        q = fetcher(sym)
        if not q:
            continue
        fetched_ok += 1
        live_px, ref_px, move_pct, basis = compute_effective_move(q, session)
        snap = {
            "symbol": sym,
            "live_price": live_px,
            "ref_price": ref_px,
            "move_pct": move_pct,
            "basis": basis,
        }
        snapshots.append(snap)
        if move_pct is None:
            continue

        # 1) Macro futures & index black-swan checks
        if sym in ("ES=F", "SPY"):
            if move_pct <= THRESHOLDS["es_crit_pct"]:
                alerts.append({
                    "id": f"overnight_{sym.lower()}",
                    "severity": "CRITICAL",
                    "symbol": sym,
                    "name": f"美股标普黑天鹅 ({sym})",
                    "move_pct": move_pct,
                    "detail": f"{sym} 现价 {live_px:.2f}（{basis} {move_pct:+.2f}%，跌破 {THRESHOLDS['es_crit_pct']:.1f}% 严重红线）",
                })
            elif move_pct <= THRESHOLDS["es_warn_pct"]:
                alerts.append({
                    "id": f"overnight_{sym.lower()}",
                    "severity": "WARN",
                    "symbol": sym,
                    "name": f"美股标普异动 ({sym})",
                    "move_pct": move_pct,
                    "detail": f"{sym} 现价 {live_px:.2f}（{basis} {move_pct:+.2f}%，跌破 {THRESHOLDS['es_warn_pct']:.1f}% 预警线）",
                })
        elif sym in ("NQ=F", "QQQ"):
            if move_pct <= THRESHOLDS["nq_crit_pct"]:
                alerts.append({
                    "id": f"overnight_{sym.lower()}",
                    "severity": "CRITICAL",
                    "symbol": sym,
                    "name": f"纳指100黑天鹅 ({sym})",
                    "move_pct": move_pct,
                    "detail": f"{sym} 现价 {live_px:.2f}（{basis} {move_pct:+.2f}%，跌破 {THRESHOLDS['nq_crit_pct']:.1f}% 严重红线）",
                })
            elif move_pct <= THRESHOLDS["nq_warn_pct"]:
                alerts.append({
                    "id": f"overnight_{sym.lower()}",
                    "severity": "WARN",
                    "symbol": sym,
                    "name": f"纳指100异动 ({sym})",
                    "move_pct": move_pct,
                    "detail": f"{sym} 现价 {live_px:.2f}（{basis} {move_pct:+.2f}%，跌破 {THRESHOLDS['nq_warn_pct']:.1f}% 预警线）",
                })
        elif sym == "^VIX":
            if (live_px and live_px >= THRESHOLDS["vix_level_crit"]) or move_pct >= THRESHOLDS["vix_jump_pct"]:
                alerts.append({
                    "id": "overnight_vix",
                    "severity": "CRITICAL" if (live_px and live_px >= THRESHOLDS["vix_level_crit"]) else "WARN",
                    "symbol": "^VIX",
                    "name": "恐慌指数 VIX 飙升",
                    "move_pct": move_pct,
                    "detail": f"^VIX 现值 {live_px:.2f}（{basis} {move_pct:+.2f}%，触发恐慌阈值 ≥{THRESHOLDS['vix_level_crit']:.0f} 或 +{THRESHOLDS['vix_jump_pct']:.0f}%）",
                })
        elif sym in holding_map:
            hinfo = holding_map[sym]
            owners_txt = "/".join(hinfo["owners"][:3])
            if hinfo["is_cash_proxy"]:
                if move_pct <= THRESHOLDS["cash_proxy_drop_pct"]:
                    alerts.append({
                        "id": f"overnight_hold_{sym.lower()}",
                        "severity": "CRITICAL",
                        "symbol": sym,
                        "name": f"短债现金替代异常 ({sym})",
                        "move_pct": move_pct,
                        "detail": f"{sym}（{owners_txt}）现价 ${live_px:.2f}（{basis} {move_pct:+.2f}%，异常跌破 {THRESHOLDS['cash_proxy_drop_pct']:.1f}%）",
                    })
            else:
                if move_pct <= THRESHOLDS["holding_drop_pct"]:
                    alerts.append({
                        "id": f"overnight_hold_{sym.lower()}",
                        "severity": "CRITICAL",
                        "symbol": sym,
                        "name": f"重仓持仓黑天鹅 ({sym})",
                        "move_pct": move_pct,
                        "detail": f"{sym}（{owners_txt}）现价 ${live_px:.2f}（{basis} {move_pct:+.2f}%，跌破 {THRESHOLDS['holding_drop_pct']:.1f}% 预警线）",
                    })
                elif move_pct >= THRESHOLDS["holding_surge_pct"]:
                    alerts.append({
                        "id": f"overnight_hold_{sym.lower()}",
                        "severity": "WARN",
                        "symbol": sym,
                        "name": f"持仓重大利好/逼空 ({sym})",
                        "move_pct": move_pct,
                        "detail": f"{sym}（{owners_txt}）现价 ${live_px:.2f}（{basis} {move_pct:+.2f}%，涨幅超 +{THRESHOLDS['holding_surge_pct']:.0f}%）",
                    })

    if fetched_ok == 0:
        status = "SKIPPED_NETWORK"
    elif alerts:
        status = "ALERT"
    else:
        status = "OK"

    return {
        "checked_at_utc": now.replace(microsecond=0).isoformat(),
        "session": session,
        "session_zh": session_zh,
        "time_bj": bj_str,
        "time_ny": ny_str,
        "status": status,
        "tickers_checked": fetched_ok,
        "holdings_monitored": [h["symbol"] for h in holdings],
        "alert_count": len(alerts),
        "alerts": alerts,
        "snapshots": snapshots,
    }


def format_overnight_push_message(res: Dict[str, Any], is_test: bool = False) -> Tuple[str, str]:
    """Build crisp Chinese PushPlus/mobile push title & body with strict read-only guardrail notice."""
    sess_zh = res.get("session_zh") or res.get("session") or "美东23/5"
    if is_test:
        title = f"🌙 美股 23/5 夜盘只读哨兵 · 连通测试 ({res.get('status')})"
        snaps = [s for s in (res.get("snapshots") or [])[:6] if s.get("live_price") is not None]
        lines = [
            f"时段：{sess_zh}",
            f"时间：{res.get('time_bj')} / {res.get('time_ny')}",
            f"监控持仓（{len(res.get('holdings_monitored') or [])}只）：{', '.join((res.get('holdings_monitored') or [])[:8]) or '无'}",
        ]
        for s in snaps:
            mp = f"{s['move_pct']:+.2f}%" if s.get("move_pct") is not None else "N/A"
            lines.append(f"• {s['symbol']}：{s['live_price']:.2f} ({s.get('basis', '')} {mp})")
        lines.append("🛡️ 严格只读哨兵：仅在 ES/SPY≤-2.5%、NQ/QQQ≤-3%、VIX≥30 或持仓跌≥5% 时触发微信告警，绝不在夜盘薄流动性自动砍仓。")
        return title, "\n".join(lines)

    n = int(res.get("alert_count") or 0)
    has_crit = any(a.get("severity") == "CRITICAL" for a in (res.get("alerts") or []))
    prefix = "🚨" if has_crit else "⚠️"
    title = f"{prefix} 美股 23/5 夜盘黑天鹅只读预警 ({n}项)"
    lines = [
        f"时段：{sess_zh}",
        f"时间：{res.get('time_bj')} / {res.get('time_ny')}",
    ]
    for a in res.get("alerts") or []:
        lines.append(f"• [{a.get('severity')}] {a.get('detail')}")
    lines.append("")
    lines.append("🛡️ 严格只读预警 · 系统绝不在夜盘薄流动性中自动市价砍仓！请先核实是否系实质基本面/宏观冲击（防薄盘口插针），等待美东 09:35 ET 常规盘流动性恢复后再按风控纪律（限价/TWAP）执行。")
    return title, "\n".join(lines)
