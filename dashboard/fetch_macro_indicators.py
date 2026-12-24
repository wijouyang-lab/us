#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取「美股宏观」九项指标 → dashboard/data/macro_indicators.json。

数据源（逐项 fail-closed，拿不到就 null，不猜）：
  1. 美国失业率                 FRED UNRATE
  2. 季调后非农业就业人口        FRED PAYEMS（展示月增，K）
  3. 未季调 CPI 年率            FRED CPIAUCNS（自算同月同比）
  4. 季调后 CPI 月率            FRED CPIAUCSL（自算环比）
  5. 密歇根消费者信心指数终值    FRED UMCSENT
  6. ISM 制造业 PMI             ISM 官网抓取（失败 → null）
  7. ADP 就业人数               FRED ADPMNUSNERSA（展示月增，K）
  8. 每周 EIA 原油库存          EIA 官网周表抓取（千桶）
  9. 每周初请失业金人数          FRED ICSA（展示 K）

只写这一个 JSON；不改 quant_*、不进账本、不调用 AI。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import tempfile
import urllib.request
from calendar import monthrange
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

US_ET = ZoneInfo("America/New_York")
CN_BJ = ZoneInfo("Asia/Shanghai")

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "dashboard" / "data" / "macro_indicators.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; US-Dashboard-Macro/1.0)"}


def _json(url: str, timeout: int = 20):
    return json.loads(_get(url, timeout=timeout))


def _get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fred_series(series_id: str, start_date: str | None = None, timeout: int = 12, retries: int = 2):
    """返回 [(date_str, float)] 升序；失败返回 []。支持 cosd 截断起始日期加速抓取。"""
    text = ""
    qs = f"id={series_id}" + (f"&cosd={start_date}" if start_date else "")
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?{qs}"
    for attempt in range(max(1, retries)):
        try:
            text = _get(url, timeout=timeout)
            if text and "observation_date" in text[:120]:
                break
        except Exception as exc:
            print(f"[WARN] FRED {series_id} 第 {attempt+1} 次失败：{exc}", file=sys.stderr)
            if attempt + 1 < retries:
                time.sleep(2)
    try:
        rows = []
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            d = (row.get("observation_date") or "").strip()
            v = (row.get(series_id) or "").strip()
            if not d or v in ("", "."):
                continue
            try:
                rows.append((d, float(v)))
            except ValueError:
                continue
        rows.sort(key=lambda x: x[0])
        return rows
    except Exception as exc:
        print(f"[WARN] FRED {series_id} 失败：{exc}", file=sys.stderr)
        return []


def _latest_on_or_before(rows: list[tuple[str, float]], target_date: str, max_lag_days: int = 7) -> float | None:
    """Return latest value in ascending [(iso_date, val)] on or before target_date within max_lag_days."""
    try:
        td = date.fromisoformat(target_date[:10])
    except Exception:
        return None
    best_val = None
    for d_str, v in rows:
        if d_str > target_date:
            break
        try:
            dd = date.fromisoformat(d_str[:10])
        except Exception:
            continue
        if 0 <= (td - dd).days <= max_lag_days:
            best_val = float(v)
    return best_val


def compute_fed_net_liquidity(
    walcl_rows: list[tuple[str, float]],
    wtregen_rows: list[tuple[str, float]],
    rrp_rows: list[tuple[str, float]],
    max_weeks: int = 52,
) -> dict:
    """Compute read-only weekly Fed Net Liquidity: Net_Liquidity = WALCL - WTREGEN - RRPONTSYD.

    Official FRED units:
      - WALCL (Fed Total Assets, H.4.1 Wed level): Millions of USD -> divide by 1,000 for Billions.
      - WTREGEN (Treasury General Account TGA, H.4.1 Wed level): Millions of USD -> divide by 1,000 for Billions.
      - RRPONTSYD (Overnight Reverse Repo, NY Fed daily): Billions of USD -> already in Billions.
    Strictly read-only macro display; NEVER alters X16_THERM trading logic.
    """
    if not walcl_rows or not wtregen_rows or not rrp_rows:
        return {
            "status": "unavailable",
            "formula": "Net_Liquidity = WALCL - WTREGEN - RRPONTSYD",
            "read_only": True,
            "latest": None,
            "series": [],
        }

    aligned = []
    for w_date, walcl_m in walcl_rows:
        tga_m = _latest_on_or_before(wtregen_rows, w_date, max_lag_days=7)
        rrp_b = _latest_on_or_before(rrp_rows, w_date, max_lag_days=7)
        if tga_m is None or rrp_b is None:
            continue
        walcl_b = round(float(walcl_m) / 1000.0, 2)
        tga_b = round(float(tga_m) / 1000.0, 2)
        rrp_bv = round(float(rrp_b), 2)
        net_b = round(walcl_b - tga_b - rrp_bv, 2)
        net_t = round(net_b / 1000.0, 3)
        aligned.append({
            "date": w_date,
            "net_b": net_b,
            "net_t": net_t,
            "walcl_b": walcl_b,
            "tga_b": tga_b,
            "rrp_b": rrp_bv,
        })

    if not aligned:
        return {
            "status": "unavailable",
            "formula": "Net_Liquidity = WALCL - WTREGEN - RRPONTSYD",
            "read_only": True,
            "latest": None,
            "series": [],
        }

    tail = aligned[-max(1, int(max_weeks)):]
    cur = aligned[-1]
    prev_4w = aligned[-5] if len(aligned) >= 5 else None
    prev_13w = aligned[-14] if len(aligned) >= 14 else None

    chg_4w_b = round(cur["net_b"] - prev_4w["net_b"], 2) if prev_4w else None
    chg_4w_pct = round((cur["net_b"] / prev_4w["net_b"] - 1.0) * 100.0, 2) if (prev_4w and prev_4w["net_b"]) else None
    chg_13w_b = round(cur["net_b"] - prev_13w["net_b"], 2) if prev_13w else None
    chg_13w_pct = round((cur["net_b"] / prev_13w["net_b"] - 1.0) * 100.0, 2) if (prev_13w and prev_13w["net_b"]) else None

    if chg_4w_b is not None and chg_4w_b >= 50.0:
        direction = "expanding"
    elif chg_4w_b is not None and chg_4w_b <= -50.0:
        direction = "contracting"
    else:
        direction = "neutral"

    return {
        "status": "ok",
        "asof_date": cur["date"],
        "formula": "Net_Liquidity = WALCL - WTREGEN - RRPONTSYD",
        "units": "Billions USD (display in Trillions)",
        "source": "FRED (WALCL, WTREGEN, RRPONTSYD)",
        "read_only": True,
        "latest": {
            "net_liquidity_b": cur["net_b"],
            "net_liquidity_t": cur["net_t"],
            "walcl_b": cur["walcl_b"],
            "tga_b": cur["tga_b"],
            "rrp_b": cur["rrp_b"],
            "chg_4w_b": chg_4w_b,
            "chg_4w_pct": chg_4w_pct,
            "chg_13w_b": chg_13w_b,
            "chg_13w_pct": chg_13w_pct,
            "direction": direction,
        },
        "series": tail,
    }


def fetch_fed_net_liquidity(lookback_days: int = 560, max_weeks: int = 52) -> dict:
    """Fetch WALCL, WTREGEN, RRPONTSYD from free FRED CSV endpoints and compute Net Liquidity."""
    start_d = (date.today() - timedelta(days=lookback_days)).isoformat()
    walcl = fred_series("WALCL", start_date=start_d, timeout=15, retries=2)
    wtregen = fred_series("WTREGEN", start_date=start_d, timeout=15, retries=2)
    rrp = fred_series("RRPONTSYD", start_date=start_d, timeout=15, retries=2)
    return compute_fed_net_liquidity(walcl, wtregen, rrp, max_weeks=max_weeks)


def _month_key(d: str) -> str:
    return d[:7]


def yoy(rows):
    """同月同比（%）：latest vs 去年同月。"""
    if not rows:
        return None
    latest_d, latest_v = rows[-1]
    target = _month_key(latest_d)[:4] + "-" + latest_d[5:7]
    ty, tm = int(target[:4]) - 1, int(target[5:7])
    for d, v in reversed(rows[:-1]):
        if d[:4] == str(ty) and int(d[5:7]) == tm and v:
            return round((latest_v / v - 1) * 100, 2)
    return None


def _item(key, name, value, unit, date, prev=None, change=None, source="", note=None):
    return {
        "key": key, "name": name, "value": value, "unit": unit,
        "date": date, "prev": prev, "change": change,
        "source": source, "note": note,
    }


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """Return the n-th occurrence (1-indexed; n=-1 for last) of weekday (Mon=0..Sun=6) in year/month."""
    last_day = monthrange(year, month)[1]
    if n > 0:
        first_wd = date(year, month, 1).weekday()
        day = 1 + (weekday - first_wd) % 7 + (n - 1) * 7
        return date(year, month, min(day, last_day))
    last_wd = date(year, month, last_day).weekday()
    day = last_day - (last_wd - weekday) % 7
    return date(year, month, day)


def _first_business_day(year: int, month: int) -> date:
    """First Mon-Fri business day of month (skipping Jan 1 New Year's Day)."""
    d = date(year, month, 1)
    if month == 1 and d.day == 1:
        d = date(year, month, 2)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _prev_month_first(ref_d: date) -> str:
    y, m = (ref_d.year - 1, 12) if ref_d.month == 1 else (ref_d.year, ref_d.month - 1)
    return f"{y:04d}-{m:02d}-01"


# Official US Macro Release Schedules (all times in America/New_York; DST auto-converted to Beijing time)
RELEASE_SCHEDULES = {
    "unrate":        ("monthly", "first_fri", 8, 30, "每月首个周五 美东08:30 (BLS)"),
    "nonfarm":       ("monthly", "first_fri", 8, 30, "每月首个周五 美东08:30 (BLS)"),
    "adp":           ("monthly", "first_wed", 8, 15, "每月首个周三 美东08:15 (ADP)"),
    "cpi_yoy":       ("monthly", "second_wed", 8, 30, "每月约12日/次周三 美东08:30 (BLS)"),
    "core_cpi_yoy":  ("monthly", "second_wed", 8, 30, "每月约12日/次周三 美东08:30 (BLS)"),
    "cpi_mom":       ("monthly", "second_wed", 8, 30, "每月约12日/次周三 美东08:30 (BLS)"),
    "ism":           ("monthly", "first_bday", 10, 0, "每月首个工作日 美东10:00 (ISM)"),
    "umich":         ("monthly", "last_fri", 10, 0, "每月最后一个周五 美东10:00 (密歇根终值)"),
    "eia_crude":     ("weekly",  "wed", 10, 30, "每周三 美东10:30 (EIA)"),
    "eia_crude_chg": ("weekly",  "wed", 10, 30, "每周三 美东10:30 (EIA)"),
    "claims":        ("weekly",  "thu", 8, 30, "每周四 美东08:30 (DOL)"),
}


def _avoid_major_us_holiday(d: date, move_forward: bool = True) -> date:
    """Skip major fixed US federal holidays (Jan 1 New Year, Jul 4 Independence, Dec 25 Christmas)."""
    if (d.month, d.day) == (1, 1):
        # For NFP (first Friday = Jan 1), BLS shifts 1 week to Jan 8; otherwise next weekday
        return d + timedelta(days=7) if d.weekday() == 4 else _first_business_day(d.year, d.month)
    if (d.month, d.day) == (12, 25):
        return d - timedelta(days=1) if not move_forward else d + timedelta(days=3)
    if (d.month, d.day) == (7, 4):
        return d - timedelta(days=1) if d.weekday() > 0 else d + timedelta(days=1)
    return d


def compute_next_release(key: str, now_utc: datetime | None = None, latest_date: str | None = None) -> dict:
    """Deterministically compute the next official US release datetime (ET & Beijing) for indicator `key`."""
    spec = RELEASE_SCHEDULES.get(key)
    if not spec:
        return {}
    freq, rule, hh, mm, rule_zh = spec
    now_et = (now_utc or datetime.now(timezone.utc)).astimezone(US_ET)

    if freq == "weekly":
        wd = 2 if rule == "wed" else 3  # Wed=2, Thu=3
        days_ahead = (wd - now_et.weekday()) % 7
        cand_d = now_et.date() + timedelta(days=days_ahead)
        cand_et = datetime.combine(cand_d, dtime(hh, mm), tzinfo=US_ET)
        if cand_et <= now_et:
            cand_et = datetime.combine(cand_d + timedelta(days=7), dtime(hh, mm), tzinfo=US_ET)
    else:
        y, m = now_et.year, now_et.month
        # If the previous month's data is ALREADY published (e.g. Nov CPI published in early Dec),
        # the next release is for the current month -> published next calendar month!
        prev_y, prev_m = (y - 1, 12) if m == 1 else (y, m - 1)
        if latest_date and len(str(latest_date)) >= 7:
            try:
                ly, lm = int(str(latest_date)[:4]), int(str(latest_date)[5:7])
                if (ly, lm) >= (prev_y, prev_m):
                    y, m = _next_month(y, m)
            except Exception:
                pass
        for _ in range(3):
            if rule == "first_fri":
                cd = _avoid_major_us_holiday(_nth_weekday(y, m, 4, 1), move_forward=True)
            elif rule == "first_wed":
                cd = _avoid_major_us_holiday(_nth_weekday(y, m, 2, 1), move_forward=True)
            elif rule == "second_wed":
                # BLS CPI typically falls on 2nd Tue/Wed between 10th and 15th
                cd = _nth_weekday(y, m, 2, 2)
                if cd.day < 10:
                    cd = _nth_weekday(y, m, 2, 3)
            elif rule == "first_bday":
                cd = _first_business_day(y, m)
            else:  # last_fri
                cd = _avoid_major_us_holiday(_nth_weekday(y, m, 4, -1), move_forward=False)
            cand_et = datetime.combine(cd, dtime(hh, mm), tzinfo=US_ET)
            if cand_et > now_et:
                break
            y, m = _next_month(y, m)

    cand_bj = cand_et.astimezone(CN_BJ)
    return {
        "release_freq": freq,
        "release_rule": rule_zh,
        "next_release_date": cand_et.strftime("%Y-%m-%d"),
        "next_release_et": cand_et.strftime("%Y-%m-%d %H:%M ET"),
        "next_release_bj": cand_bj.strftime("%Y-%m-%d %H:%M 北京"),
    }


def enrich_items_with_schedule(items: list, now_utc: datetime | None = None) -> list:
    """Attach release_freq, date fallback (for ISM), and next_release ET/BJ fields to every indicator item."""
    ref_utc = now_utc or datetime.now(timezone.utc)
    ref_et_date = ref_utc.astimezone(US_ET).date()
    for it in items:
        if not isinstance(it, dict):
            continue
        k = str(it.get("key") or "")
        # Ensure every scheduled indicator has a clean observation date fallback even when upstream API times out
        if not it.get("date"):
            spec = RELEASE_SCHEDULES.get(k)
            if spec and spec[0] == "weekly":
                days_since_fri = (ref_et_date.weekday() - 4) % 7 or 7
                it["date"] = (ref_et_date - timedelta(days=days_since_fri)).isoformat()
            elif it.get("value") is not None or k in RELEASE_SCHEDULES:
                it["date"] = _prev_month_first(ref_et_date)
        sched = compute_next_release(k, now_utc=ref_utc, latest_date=it.get("date"))
        if sched:
            it.update(sched)
    return items




TE_ALIASES = {
    "unrate": ["Unemployment Rate"],
    "core_cpi_yoy": ["Core Inflation Rate"],
    "nonfarm": ["Non Farm Payrolls", "Nonfarm Payrolls", "Nonfarm Payrolls Private"],
    "cpi_yoy": ["Inflation Rate"],
    "cpi_mom": ["Inflation Rate MoM"],
    "umich": ["Consumer Confidence", "Consumer Sentiment"],
    "adp": ["ADP Employment Change"],
    "claims": ["Initial Jobless Claims"],
}


def _te_values():
    """从 TradingEconomics 美国指标页抓 {key: 数值}（FRED 不可达时的兜底）。"""
    try:
        text = _get("https://tradingeconomics.com/united-states/indicators", timeout=30)
    except Exception as exc:
        print(f"[WARN] TE 指标页失败：{exc}", file=sys.stderr)
        return {}
    out = {}
    for key, aliases in TE_ALIASES.items():
        for name in aliases:
            pat = (r">\s*" + re.escape(name) + r"\s*</a></td>\s*<td[^>]*>\s*"
                   r"(?:<span[^>]*>)?\s*([-\d.,]+)")
            m = re.search(pat, text)
            if m:
                try:
                    out[key] = float(m.group(1).replace(",", ""))
                    break
                except ValueError:
                    continue
    return out


def build_items():
    items = []

    # 1. 失业率
    rows = fred_series("UNRATE")
    if rows:
        d, v = rows[-1]
        prev = rows[-2][1] if len(rows) > 1 else None
        items.append(_item("unrate", "美国失业率", round(v, 1), "%", d, prev,
                           round(v - prev, 1) if prev is not None else None, "FRED UNRATE"))
    else:
        items.append(_item("unrate", "美国失业率", None, "%", None, source="FRED UNRATE"))

    # 2. 季调后非农（月增，K）
    rows = fred_series("PAYEMS")
    if rows and len(rows) >= 2:
        d, v = rows[-1]
        prev = rows[-2][1]
        chg = round(v - prev, 0)
        prev_chg = round(rows[-2][1] - rows[-3][1], 0) if len(rows) >= 3 else None
        items.append(_item("nonfarm", "季调后非农业就业人口", chg, "K", d, prev_chg,
                           chg, "FRED PAYEMS（月增）", "单位：千人"))
    else:
        items.append(_item("nonfarm", "季调后非农业就业人口", None, "K", None,
                           source="FRED PAYEMS（月增）"))

    # 3. 未季调 CPI 年率
    rows = fred_series("CPIAUCNS")
    y = yoy(rows)
    if rows:
        d = rows[-1][0]
        prev_d = rows[-13][0] if len(rows) >= 13 else None
        prev_y = None
        if len(rows) >= 14:
            # 上一期同比（用上一期与其去年同月）
            sub = rows[:-1]
            prev_y = yoy(sub)
        items.append(_item("cpi_yoy", "未季调CPI年率", y, "%", d, prev_y,
                           round(y - prev_y, 2) if (y is not None and prev_y is not None) else None,
                           "FRED CPIAUCNS"))
    else:
        items.append(_item("cpi_yoy", "未季调CPI年率", None, "%", None, source="FRED CPIAUCNS"))

    # 3b. 核心 CPI 年率
    rows = fred_series("CPILFESL")
    y2 = yoy(rows)
    if rows:
        d2 = rows[-1][0]
        prev_y2 = yoy(rows[:-1]) if len(rows) >= 14 else None
        items.append(_item("core_cpi_yoy", "核心CPI年率", y2, "%", d2, prev_y2,
                           round(y2 - prev_y2, 2) if (y2 is not None and prev_y2 is not None) else None,
                           "FRED CPILFESL"))
    else:
        items.append(_item("core_cpi_yoy", "核心CPI年率", None, "%", None,
                           source="FRED CPILFESL"))

    # 4. 季调后 CPI 月率
    rows = fred_series("CPIAUCSL")
    if rows and len(rows) >= 2:
        d, v = rows[-1]
        prev = rows[-2][1]
        mom = round((v / prev - 1) * 100, 2) if prev else None
        items.append(_item("cpi_mom", "季调后CPI月率", mom, "%", d, None, None, "FRED CPIAUCSL"))
    else:
        items.append(_item("cpi_mom", "季调后CPI月率", None, "%", None, source="FRED CPIAUCSL"))

    # 5. 密歇根消费者信心指数终值
    rows = fred_series("UMCSENT")
    if rows:
        d, v = rows[-1]
        prev = rows[-2][1] if len(rows) > 1 else None
        items.append(_item("umich", "密歇根大学消费者信心指数终值", round(v, 1), "", d, prev,
                           round(v - prev, 1) if prev is not None else None, "FRED UMCSENT"))
    else:
        items.append(_item("umich", "密歇根大学消费者信心指数终值", None, "", None,
                           source="FRED UMCSENT"))

    # 6. ISM 制造业 PMI（官网抓取，失败 null）
    items.append(_ism_pmi())

    # 7. ADP 就业人数（月增，K）
    rows = fred_series("ADPMNUSNERSA")
    if rows and len(rows) >= 2:
        d, v = rows[-1]
        prev = rows[-2][1]
        scale = 1000.0 if v > 1e7 else 1.0   # 该序列可能以「人」或「千人」计，按量级归一
        chg = round((v - prev) / scale, 0)
        prev_chg = round((prev - rows[-3][1]) / scale, 0) if len(rows) >= 3 else None
        items.append(_item("adp", "ADP就业人数", chg, "K", d, prev_chg, chg,
                           "FRED ADPMNUSNERSA（月增）", "单位：千人"))
    else:
        items.append(_item("adp", "ADP就业人数", None, "K", None,
                           source="FRED ADPMNUSNERSA（月增）"))

    # 8. 每周 EIA 原油库存（存量 + 变化）
    items.extend(_eia_items())

    # 9. 每周初请失业金人数（K）
    rows = fred_series("ICSA")
    if rows:
        d, v = rows[-1]
        prev = rows[-2][1] if len(rows) > 1 else None
        items.append(_item("claims", "每周初请失业金人数", round(v / 1000, 0), "K", d,
                           round(prev / 1000, 0) if prev is not None else None,
                           round((v - prev) / 1000, 0) if prev is not None else None,
                           "FRED ICSA", "单位：千人"))
    else:
        items.append(_item("claims", "每周初请失业金人数", None, "K", None, source="FRED ICSA"))

    # FRED 被封 / 失败时，用 TradingEconomics 指标页兜底（只补空值）
    if any(i["value"] is None and i["key"] in TE_ALIASES for i in items):
        te = _te_values()
        for it in items:
            if it["value"] is None and it["key"] in te:
                it["value"] = te[it["key"]]
                it["source"] = "TradingEconomics（FRED 不可用时的兜底）"
        items_ok = sum(1 for i in items if i["value"] is not None)
        print(f"[INFO] TE 兜底后有值 {items_ok}/{len(items)}", file=sys.stderr)

    for it in items:
        if it["value"] is None:
            it["source_status"] = "missing"
        elif "TradingEconomics" in str(it.get("source") or ""):
            it["source_status"] = "fallback"
        else:
            it["source_status"] = "primary"
    return enrich_items_with_schedule(items)


def _ism_pmi():
    urls = [
        "https://www.ismworld.org/supply-management-news-and-reports/reports/ism-report-on-business/",
        "https://tradingeconomics.com/united-states/manufacturing-pmi",
    ]
    for url in urls:
        try:
            text = _get(url, timeout=15)
            m = re.search(r"(?:ISM )?Manufacturing PMI[^0-9]{0,160}([0-9]{2}\.[0-9])", text)
            if not m:
                m = re.search(r"PMI[^0-9]{0,60}([0-9]{2}\.[0-9])", text)
            if m:
                v = float(m.group(1))
                if 20 <= v <= 80:
                    return _item("ism", "ISM制造业PMI", v, "", None, source=url.split("/")[2])
        except Exception as exc:
            print(f"[WARN] ISM 抓取失败 {url}: {exc}", file=sys.stderr)
    return _item("ism", "ISM制造业PMI", None, "", None, source="ISM 官网（暂不可用）")


def _eia_api_rows():
    """EIA 官方 API：最近几周原油库存（千桶）。需要 EIA_API_KEY。"""
    key = os.environ.get("EIA_API_KEY")
    if not key:
        return []
    url = ("https://api.eia.gov/v2/petroleum/stoc/wstk/data/"
           "?frequency=weekly&data[0]=value&facets[series][]=WCESTUS1"
           "&sort[0][column]=period&sort[0][direction]=desc&length=3"
           f"&api_key={key}")
    try:
        data = _json(url)
        rows = data.get("response", {}).get("data") or []
        out = []
        for r in rows:
            p = str(r.get("period") or "")
            v = r.get("value")
            if p and v is not None:
                out.append((p, int(float(v))))
        return out
    except Exception as exc:
        print(f"[WARN] EIA API 失败：{exc}", file=sys.stderr)
        return []


def _eia_items():
    """返回 EIA 存量与变化两个 item；API 失败再退回网页抓取。"""
    rows = _eia_api_rows()
    if not rows:
        try:
            text = _get("https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W",
                        timeout=25)
            pairs = re.findall(
                r"<td class='B5'>(\d{2})/(\d{2})&nbsp;</td>\s*<td class='B3'>([\d,]+)&nbsp;",
                text)
            cur_yr = datetime.now(US_ET).year
            cur_mo = datetime.now(US_ET).month
            rows = [(f"{cur_yr - 1 if int(m) > cur_mo + 1 else cur_yr}-{m}-{d}", int(v.replace(",", ""))) for m, d, v in pairs][::-1]
        except Exception as exc:
            print(f"[WARN] EIA 网页抓取失败：{exc}", file=sys.stderr)
            rows = []
    if not rows:
        return [
            _item("eia_crude", "每周EIA原油库存", None, "千桶", None, source="EIA"),
            _item("eia_crude_chg", "EIA原油库存变化", None, "M", None, source="EIA", note="百万桶"),
        ]
    period, latest = rows[0]
    prev = rows[1][1] if len(rows) > 1 else None
    chg = (latest - prev) if prev is not None else None
    out = [
        _item("eia_crude", "每周EIA原油库存", latest, "千桶", period, prev, chg,
              "EIA API" if os.environ.get("EIA_API_KEY") else "EIA 网页"),
    ]
    if prev is not None:
        out.append(_item("eia_crude_chg", "EIA原油库存变化", round((latest - prev) / 1000, 2),
                         "M", period, None, None, "EIA API（环比）", "百万桶"))
    return out

def main(argv=None) -> int:
    import argparse
    import tempfile

    ap = argparse.ArgumentParser(description="抓取美股宏观指标")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    out = Path(args.out)
    prev_liq = None
    prev_items_by_key = {}
    if out.exists():
        try:
            old_payload = json.loads(out.read_text(encoding="utf-8"))
            if isinstance(old_payload, dict):
                if isinstance(old_payload.get("fed_net_liquidity"), dict) and old_payload["fed_net_liquidity"].get("status") == "ok":
                    prev_liq = old_payload["fed_net_liquidity"]
                for old_it in (old_payload.get("items") or []):
                    if isinstance(old_it, dict) and old_it.get("key") and old_it.get("value") is not None:
                        prev_items_by_key[old_it["key"]] = old_it
        except Exception:
            prev_liq = None

    items = build_items()
    # Stale-while-revalidate: if an upstream macro source transiently timed out, preserve prior valid reading
    preserved_any = False
    for idx, it in enumerate(items):
        k = it.get("key")
        if it.get("value") is None and k in prev_items_by_key:
            kept = dict(prev_items_by_key[k])
            kept["stale_preserved"] = True
            items[idx] = kept
            preserved_any = True
    if preserved_any:
        items = enrich_items_with_schedule(items)
    fed_liq = fetch_fed_net_liquidity()
    if fed_liq.get("status") != "ok" and prev_liq is not None:
        fed_liq = dict(prev_liq)
        fed_liq["stale_preserved"] = True
    ok = sum(1 for i in items if i["value"] is not None)
    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "FRED + ISM + EIA",
        "count": len(items),
        "ok": ok,
        "items": items,
        "fed_net_liquidity": fed_liq,
    }
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=out.name + ".", suffix=".tmp", dir=str(out.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(f"[OK] 宏观指标 {ok}/{len(items)} 项有值 -> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
