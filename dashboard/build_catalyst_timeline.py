#!/usr/bin/env python3
"""$0 Upcoming Market Catalyst Timeline (FOMC + US Macro Releases + OpEx/Quad-Witching + Mega-Cap Earnings).

Strictly read-only display telemetry (NEVER modifies X16_THERM).
Outputs dashboard/data/catalyst_timeline.json covering upcoming ~45 days so the dashboard
can show a chronological catalyst strip in Tab 4 (🏛️ 政策与央行) / Tab 3.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
MACRO_JSON = ROOT / "dashboard" / "data" / "macro_indicators.json"
POS_CSV = ROOT / "mom_stop12_5_positions.csv"
OUT_JSON = ROOT / "dashboard" / "data" / "catalyst_timeline.json"
US_ET = ZoneInfo("America/New_York")

FOMC_SCHEDULE = [
    ("2026-01-28", False), ("2026-03-18", True), ("2026-04-29", False), ("2026-06-17", True),
    ("2026-07-29", False), ("2026-09-16", True), ("2026-10-28", False), ("2026-12-09", True),
    ("2027-01-27", False), ("2027-03-17", True), ("2027-04-28", False), ("2027-06-16", True),
    ("2027-07-28", False), ("2027-09-22", True), ("2027-10-27", False), ("2027-12-15", True),
]

BELLWETHERS = ("NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA", "MU", "AVGO", "JPM")
ETF_SKIP = {"SPY", "QQQ", "IWM", "TLT", "IEF", "SHY", "BIL", "SGOV", "GLD", "SLV", "UUP", "DBC", "VNQ", "LQD", "EFA", "EEM", "IBIT"}


def third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    # Friday = 4
    offset = (4 - first.weekday()) % 7
    return first + timedelta(days=offset + 14)


def _upcoming_opex(ref_date: date, horizon_days: int = 60) -> List[Dict[str, object]]:
    events: List[Dict[str, object]] = []
    end_d = ref_date + timedelta(days=horizon_days)
    y, m = ref_date.year, ref_date.month
    for _ in range(4):
        op = third_friday(y, m)
        if ref_date <= op <= end_d:
            is_quad = m in (3, 6, 9, 12)
            events.append({
                "date": op.isoformat(),
                "days_until": (op - ref_date).days,
                "category": "opex",
                "impact": "high" if is_quad else "medium",
                "title": "🧙 美股四巫日（股指/个股期货与期权同日到期）" if is_quad else "📑 美股月度期权到期日（OpEx）",
                "time_bj": f"{op.isoformat()} 美股收盘波动放大",
                "detail": "四重衍生品结算，尾盘成交量与 Gamma 波动常显著放大" if is_quad else "月度标准期权结算日，注意大权重股 Pinning 效应",
            })
        m += 1
        if m > 12:
            m = 1
            y += 1
    return events


def _fetch_earnings_date_yahoo(ticker: str, timeout: int = 8) -> Optional[str]:
    url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{ticker}?modules=calendarEvents"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        res = ((data.get("quoteSummary") or {}).get("result") or [{}])[0]
        ed = (((res.get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or [])
        if ed and isinstance(ed[0], dict):
            fmt = str(ed[0].get("fmt") or "")[:10]
            if len(fmt) == 10 and fmt[4] == "-":
                return fmt
    except Exception:
        pass
    return None


def _open_equity_tickers() -> List[str]:
    out: List[str] = []
    if POS_CSV.exists():
        try:
            import csv
            with open(POS_CSV, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if str(r.get("status", "OPEN")).upper() == "OPEN":
                        tk = str(r.get("ticker") or "").strip().upper()
                        if tk and tk not in ETF_SKIP:
                            out.append(tk)
        except Exception:
            pass
    return out


def build_catalyst_timeline(
    macro_json: Path = MACRO_JSON,
    out_json: Path = OUT_JSON,
    ref_date: Optional[date] = None,
    horizon_days: int = 45,
    fetch_earnings: bool = True,
) -> Dict[str, object]:
    today = ref_date or datetime.now(US_ET).date()
    end_d = today + timedelta(days=horizon_days)
    events: List[Dict[str, object]] = []

    # 1. FOMC meetings
    for iso_d, has_sep in FOMC_SCHEDULE:
        d = date.fromisoformat(iso_d)
        if today <= d <= end_d:
            events.append({
                "date": iso_d,
                "days_until": (d - today).days,
                "category": "fomc",
                "impact": "high",
                "title": "🏛️ 美联储 FOMC 利率决议" + ("（含点阵图 SEP）" if has_sep else ""),
                "time_bj": f"{iso_d} 次日凌晨 02:00/03:00 北京",
                "detail": "美联储货币政策声明与主席新闻发布会，直接影响全球估值与美元利率",
            })

    # 2. Macro releases from macro_indicators.json
    high_keys = {"cpi_yoy", "core_cpi_yoy", "nonfarm", "unrate", "ism"}
    seen_macro = set()
    if macro_json.exists():
        try:
            mi = json.loads(macro_json.read_text(encoding="utf-8"))
            for it in (mi.get("items") or []):
                if not isinstance(it, dict):
                    continue
                nd = str(it.get("next_release_date") or "")[:10]
                if not nd:
                    continue
                try:
                    d = date.fromisoformat(nd)
                except Exception:
                    continue
                if not (today <= d <= end_d):
                    continue
                key = str(it.get("key") or "")
                # Group duplicate same-day CPI sub-items into one clean catalyst
                if key in ("core_cpi_yoy", "cpi_mom"):
                    continue
                if key == "unrate":
                    continue  # Paired with Nonfarm Payrolls same day/time
                if key == "eia_crude_chg":
                    continue
                name = "美国 CPI 通胀全套数据（名义/核心/环比）" if key == "cpi_yoy" else (
                    "美国非农就业 & 失业率报告" if key == "nonfarm" else str(it.get("name") or key)
                )
                sig = (nd, name)
                if sig in seen_macro:
                    continue
                seen_macro.add(sig)
                val_raw = it.get("value")
                prev_txt = f"{val_raw}{it.get('unit') or ''}" if val_raw is not None else "待公布"
                events.append({
                    "date": nd,
                    "days_until": (d - today).days,
                    "category": "macro",
                    "impact": "high" if key in high_keys else "medium",
                    "title": f"📊 {name}",
                    "time_bj": str(it.get("next_release_bj") or it.get("next_release_et") or nd),
                    "detail": f"前值 {prev_txt}（{it.get('date') or '—'}）· {it.get('release_rule') or ''}",
                })
        except Exception:
            pass

    # 3. OpEx & Quad Witching
    events.extend(_upcoming_opex(today, horizon_days=horizon_days))

    # 4. Mega-Cap Bellwethers & Open Equity Earnings (optional live lookup, fail-closed)
    prior_earnings: Dict[str, str] = {}
    if out_json.exists():
        try:
            old = json.loads(out_json.read_text(encoding="utf-8"))
            for ev in (old.get("events") or []):
                if ev.get("category") == "earnings" and ev.get("ticker") and ev.get("date"):
                    prior_earnings[str(ev["ticker"])] = str(ev["date"])
        except Exception:
            pass

    if fetch_earnings:
        watch = list(dict.fromkeys(_open_equity_tickers() + list(BELLWETHERS)))
        for tk in watch:
            ed_str = _fetch_earnings_date_yahoo(tk) or prior_earnings.get(tk)
            if not ed_str:
                continue
            try:
                ed = date.fromisoformat(ed_str[:10])
            except Exception:
                continue
            if today <= ed <= end_d:
                events.append({
                    "date": ed.isoformat(),
                    "days_until": (ed - today).days,
                    "category": "earnings",
                    "ticker": tk,
                    "impact": "high" if tk in ("NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "MU", "AVGO") else "medium",
                    "title": f"💰 {tk} 季度财报发布",
                    "time_bj": f"{ed.isoformat()}（具体盘前/盘后以官方为准）",
                    "detail": "标普 500 核心权重/关注标的财报催化，注意盘后波动与行业联动",
                })

    events.sort(key=lambda x: (str(x["date"]), 0 if x["impact"] == "high" else 1, str(x["title"])))
    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": today.isoformat(),
        "horizon_days": horizon_days,
        "count": len(events),
        "events": events,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Catalyst Timeline ({len(events)} upcoming events within {horizon_days}d) -> {out_json}")
    return payload


def main() -> int:
    build_catalyst_timeline()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
