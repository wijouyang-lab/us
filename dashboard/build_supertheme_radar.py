#!/usr/bin/env python3
"""Evergreen Theme-Agnostic Super-Theme & Scarcity-Cycle Radar (ZERO Hardcoded Tickers!).

Purely READ-ONLY research radar (NEVER trades, NEVER modifies frozen X16_THERM!).
Scans all S&P 500 constituents in `quant_factor_price_history.csv` (plus newly spun-off
liquid names like SNDK if present in cache/yfinance) using 3 universal cross-era fingerprints:
  1. GICS Sector Cluster Resonance (63d RS vs SPY + % of stocks > SMA50)
  2. Official SEC EDGAR PIT Fundamental Confirmation (`sec_pit_fundamentals.csv` SUE_YOY / GPA)
  3. Institutional Accumulation & Trend Stage (Pullback-Near-SMA50 vs Breakout vs Extended)

Output: dashboard/data/supertheme_radar.json
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "supertheme_radar.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"
SEC_PIT_CSV = DATA_DIR / "sec_pit_fundamentals.csv"

SECTOR_ZH = {
    "Information Technology": "信息技术 / 芯片硬件",
    "Energy": "能源 / 油气资源",
    "Health Care": "医疗健康 / 生物医药",
    "Industrials": "工业 / 基建国防电力设备",
    "Financials": "金融 / 券商银行",
    "Utilities": "公用事业 / 电力核电",
    "Materials": "原材料 / 铜锂矿产化工",
    "Communication Services": "通信服务 / 传媒互联网",
    "Consumer Discretionary": "可选消费",
    "Consumer Staples": "必需消费",
    "Real Estate": "房地产 / 数据中心 REIT",
}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _load_latest_sec_pit() -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if not SEC_PIT_CSV.exists():
        return out
    try:
        df = pd.read_csv(SEC_PIT_CSV)
        df["FiledDate"] = pd.to_datetime(df["FiledDate"], errors="coerce")
        df = df.dropna(subset=["Ticker", "FiledDate"]).sort_values("FiledDate")
        for tk, grp in df.groupby("Ticker"):
            last = grp.iloc[-1]
            sue = float(last["SUE_YOY"]) if pd.notna(last.get("SUE_YOY")) else None
            gpa = float(last["GPA"]) if pd.notna(last.get("GPA")) else None
            out[str(tk).upper()] = {
                "filed_date": str(last["FiledDate"].date()),
                "sue_yoy_pct": round(sue * 100.0, 1) if sue is not None else None,
                "gpa_pct": round(gpa * 100.0, 1) if gpa is not None else None,
            }
    except Exception:
        pass
    return out


def build_supertheme_radar(output_path: Path = OUT_JSON) -> Dict[str, Any]:
    import mom_stop12_5 as m

    df = m.load_prices()
    sectors = m._sector_map()
    close_all = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    vol_all = df.pivot_table(index="Date", columns="Ticker", values="Volume", aggfunc="last").sort_index() if "Volume" in df.columns else pd.DataFrame(0.0, index=close_all.index, columns=close_all.columns)
    if "SPY" in close_all.columns:
        valid_dates = close_all.index[close_all["SPY"].notna()]
        close_all = close_all.loc[valid_dates]
        vol_all = vol_all.reindex(valid_dates)

    asof = str(close_all.index[-1].date())
    spy = close_all["SPY"].ffill()
    spy_r21 = float(spy.iloc[-1] / spy.iloc[-22] - 1.0) if len(spy) >= 22 else 0.0
    spy_r63 = float(spy.iloc[-1] / spy.iloc[-64] - 1.0) if len(spy) >= 64 else 0.0
    spy_r126 = float(spy.iloc[-1] / spy.iloc[-127] - 1.0) if len(spy) >= 127 else 0.0

    sec_pit = _load_latest_sec_pit()
    etf_excl = set(m.X11_ETF_SET) | {"IBIT", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"}
    dual_class_excl = {"FOXA", "GOOG", "NWSA"}

    # Group all S&P 500 stocks dynamically by GICS sector (ZERO hardcoded themes!)
    by_sec: Dict[str, List[Dict[str, Any]]] = {}
    for tk in close_all.columns:
        if tk in etf_excl or tk in dual_class_excl or str(tk).startswith("^"):
            continue
        sec = sectors.get(tk)
        if not sec:
            continue
        s = close_all[tk].dropna()
        if len(s) < 130:
            continue
        c0 = float(s.iloc[-1])
        if c0 < 10.0:
            continue
        r21 = float(c0 / float(s.iloc[-22]) - 1.0)
        r63 = float(c0 / float(s.iloc[-64]) - 1.0)
        r126 = float(c0 / float(s.iloc[-127]) - 1.0)
        sma50 = float(s.iloc[-50:].mean())
        hi126 = float(s.iloc[-126:].max())
        dist_sma50 = float(c0 / sma50 - 1.0) if sma50 > 0 else 0.0
        pct_of_hi = float(c0 / hi126) if hi126 > 0 else 0.0
        vs = vol_all[tk].dropna() if tk in vol_all.columns else pd.Series(dtype=float)
        vol_ratio = float(vs.iloc[-20:].mean() / max(float(vs.iloc[-60:].mean()), 1.0)) if len(vs) >= 60 else 1.0
        pit = sec_pit.get(tk, {})
        sue_pct = pit.get("sue_yoy_pct")
        gpa_pct = pit.get("gpa_pct")
        pit_confirmed = (sue_pct is not None and sue_pct >= 5.0) or (sue_pct is None and gpa_pct is not None and gpa_pct >= 15.0)

        # Actionable entry stage label (warns against chasing extended +25% above SMA50!)
        if c0 <= sma50:
            stage = "BELOW_SMA50"
            stage_zh = "🔴 跌破50日线"
        elif dist_sma50 <= 0.08:
            stage = "PULLBACK_SWEET_SPOT"
            stage_zh = "🟢 均线附近蓄势"
        elif dist_sma50 <= 0.18:
            stage = "UPTREND_HEALTHY"
            stage_zh = "🔵 主升浪健康"
        else:
            stage = "EXTENDED_DONT_CHASE"
            stage_zh = "🟠 短期偏高防追高"

        by_sec.setdefault(sec, []).append({
            "ticker": tk,
            "sector": sec,
            "sector_zh": SECTOR_ZH.get(sec, sec),
            "price": round(c0, 2),
            "r21_pct": round(r21 * 100.0, 1),
            "r63_pct": round(r63 * 100.0, 1),
            "r126_pct": round(r126 * 100.0, 1),
            "rs63_vs_spy_pct": round((r63 - spy_r63) * 100.0, 1),
            "rs126_vs_spy_pct": round((r126 - spy_r126) * 100.0, 1),
            "dist_sma50_pct": round(dist_sma50 * 100.0, 1),
            "pct_of_126d_high": round(pct_of_hi * 100.0, 1),
            "vol_ratio_20_60": round(vol_ratio, 2),
            "above_sma50": bool(c0 > sma50),
            "sec_sue_yoy_pct": sue_pct,
            "sec_gpa_pct": gpa_pct,
            "sec_filed_date": pit.get("filed_date"),
            "pit_confirmed": pit_confirmed,
            "stage": stage,
            "stage_zh": stage_zh,
        })

    # Rank all GICS sectors by cluster resonance
    sector_board = []
    for sec, items in by_sec.items():
        if len(items) < 5:
            continue
        med_rs63 = float(np.median([x["rs63_vs_spy_pct"] for x in items]))
        med_r63 = float(np.median([x["r63_pct"] for x in items]))
        breadth = 100.0 * float(np.mean([1.0 if x["above_sma50"] else 0.0 for x in items]))
        pit_rate = 100.0 * float(np.mean([1.0 if (x["above_sma50"] and x["pit_confirmed"]) else 0.0 for x in items]))
        score = med_rs63 + 0.35 * (breadth - 50.0)
        sector_board.append({
            "sector": sec,
            "sector_zh": SECTOR_ZH.get(sec, sec),
            "stocks_count": len(items),
            "breadth_sma50_pct": round(breadth, 1),
            "median_r63_pct": round(med_r63, 1),
            "median_rs63_vs_spy_pct": round(med_rs63, 1),
            "pit_breakout_density_pct": round(pit_rate, 1),
            "resonance_score": round(score, 2),
            "is_leading": bool(breadth >= 50.0 and (med_rs63 > 0 or med_r63 > 3.0)),
        })
    sector_board.sort(key=lambda x: -x["resonance_score"])
    top3_secs = {s["sector"] for s in sector_board[:3]}

    # Pick Top 12 Fundamental-Confirmed Super-Theme Leaders across Top 3 dynamic sectors (max 4 per sector)
    cands = []
    for sec in top3_secs:
        for x in by_sec.get(sec, []):
            if not x["above_sma50"] or x["pct_of_126d_high"] < 85.0 or not x["pit_confirmed"]:
                continue
            rs_combo = 0.55 * x["rs63_vs_spy_pct"] + 0.45 * x["rs126_vs_spy_pct"]
            if rs_combo <= 5.0:
                continue
            sue_b = min(max(x["sec_sue_yoy_pct"] or 0.0, 0.0), 100.0) * 0.20
            x["supertheme_score"] = round(rs_combo + sue_b + 5.0 * min(x["vol_ratio_20_60"] - 1.0, 0.5), 1)
            cands.append(x)
    cands.sort(key=lambda x: -x["supertheme_score"])

    leaders = []
    sec_c: Dict[str, int] = {}
    for x in cands:
        if sec_c.get(x["sector"], 0) >= 4:
            continue
        leaders.append(x)
        sec_c[x["sector"]] = sec_c.get(x["sector"], 0) + 1
        if len(leaders) >= 12:
            break

    payload = {
        "schema": "supertheme_radar.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "zero_hardcoded_themes": True,
        "read_only_research": True,
        "spy_context": {
            "r21_pct": round(spy_r21 * 100.0, 1),
            "r63_pct": round(spy_r63 * 100.0, 1),
            "r126_pct": round(spy_r126 * 100.0, 1),
        },
        "leading_sectors": sector_board[:5],
        "all_sectors": sector_board,
        "supertheme_leaders": leaders,
    }
    _atomic_write(output_path, payload)
    return payload


if __name__ == "__main__":
    res = build_supertheme_radar()
    print(json.dumps({
        "asof_date": res["asof_date"],
        "top_sectors": [(s["sector_zh"], s["breadth_sma50_pct"], s["median_rs63_vs_spy_pct"]) for s in res["leading_sectors"][:3]],
        "leaders": [(x["ticker"], x["sector_zh"], x["r63_pct"], x["sec_sue_yoy_pct"], x["stage_zh"]) for x in res["supertheme_leaders"]],
    }, ensure_ascii=False, indent=2))
