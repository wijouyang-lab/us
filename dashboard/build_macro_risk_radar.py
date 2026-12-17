#!/usr/bin/env python3
"""$0 Wall Street 3-in-1 Macro Crisis Early-Warning Panel (Strictly Read-Only Telemetry).

Computes and publishes dashboard/data/macro_risk_radar.json:
  1. US High-Yield Credit Spread (FRED BAMLH0A0HYM2 — HY OAS %)
  2. US Treasury Yield Curve (FRED T10Y2Y — 10Y minus 2Y %)
  3. Volatility Term Structure (^VIX / ^VIX3M contango vs backwardation ratio)

NEVER modifies X16_THERM trading logic. Fail-closed: falls back to local research_cache/fred
or prior committed JSON if upstream FRED / Yahoo temporarily time out on CI.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "dashboard" / "data" / "macro_risk_radar.json"
LOCAL_FRED_CACHE = ROOT.parent / "research_cache" / "fred"
UA = {"User-Agent": "Mozilla/5.0 (compatible; USQuantDashboard/1.0)"}


def _fetch_fred_csv(series_id: str, cosd: str = "2025-01-01", timeout: int = 12) -> List[Tuple[str, float]]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={cosd}"
    rows: List[Tuple[str, float]] = []
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", "replace")
        if "observation_date" in text[:120] or "DATE" in text[:120]:
            for r in csv.DictReader(io.StringIO(text)):
                d = (r.get("observation_date") or r.get("DATE") or "").strip()
                v = (r.get(series_id) or "").strip()
                if d and v not in ("", "."):
                    try:
                        rows.append((d[:10], float(v)))
                    except ValueError:
                        pass
            rows.sort(key=lambda x: x[0])
            if rows:
                return rows
    except Exception:
        pass

    # Fallback to local official FRED cache if present (e.g. research_cache/fred)
    p = LOCAL_FRED_CACHE / f"{series_id}.csv"
    if p.exists():
        try:
            with open(p, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    d = (r.get("observation_date") or r.get("DATE") or "").strip()
                    v = (r.get(series_id) or "").strip()
                    if d and d >= cosd and v not in ("", "."):
                        try:
                            rows.append((d[:10], float(v)))
                        except ValueError:
                            pass
            rows.sort(key=lambda x: x[0])
        except Exception:
            rows = []
    return rows


def _fetch_yahoo_close_series(symbol: str, range_str: str = "1y", timeout: int = 12) -> List[Tuple[str, float]]:
    import urllib.parse
    q = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{q}?range={range_str}&interval=1d"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        res = (data.get("chart") or {}).get("result") or []
        if not res:
            return []
        ts = res[0].get("timestamp") or []
        closes = ((res[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        rows: List[Tuple[str, float]] = []
        for t, c in zip(ts, closes):
            if t is None or c is None:
                continue
            try:
                fv = float(c)
                if fv > 0:
                    d_str = datetime.fromtimestamp(int(t), tz=timezone.utc).strftime("%Y-%m-%d")
                    rows.append((d_str, round(fv, 3)))
            except Exception:
                continue
        # Deduplicate by date keeping latest
        by_d = {d: v for d, v in rows}
        return sorted(by_d.items())
    except Exception:
        return []


def classify_hy_oas(val_pct: Optional[float]) -> Dict[str, str]:
    if val_pct is None:
        return {"level": "unknown", "label_zh": "暂无数据"}
    if val_pct >= 5.0:
        return {"level": "danger", "label_zh": "🔴 信用利差危机警报 (≥5.0%)"}
    if val_pct >= 3.8:
        return {"level": "warn", "label_zh": "🟡 信用压力抬升 (3.8–5.0%)"}
    return {"level": "ok", "label_zh": "🟢 信用环境宽松 (<3.8%)"}


def classify_yield_curve(val_pct: Optional[float]) -> Dict[str, str]:
    if val_pct is None:
        return {"level": "unknown", "label_zh": "暂无数据"}
    if val_pct < 0.0:
        return {"level": "danger", "label_zh": "🔴 收益率曲线倒挂 (<0%)"}
    if val_pct < 0.25:
        return {"level": "warn", "label_zh": "🟡 曲线偏平坦 (0–0.25%)"}
    return {"level": "ok", "label_zh": "🟢 正常正斜率 (≥0.25%)"}


def classify_vix_term(ratio: Optional[float]) -> Dict[str, str]:
    if ratio is None:
        return {"level": "unknown", "label_zh": "暂无数据"}
    if ratio >= 1.0:
        return {"level": "danger", "label_zh": "🔴 恐慌期限倒挂 (≥1.00 危机信号)"}
    if ratio >= 0.90:
        return {"level": "warn", "label_zh": "🟡 近月波动抬升 (0.90–1.00)"}
    return {"level": "ok", "label_zh": "🟢 正常升水结构 (<0.90)"}


def _summarize_series(rows: List[Tuple[str, float]], lookback_pts: int = 20, max_pts: int = 90) -> Dict[str, object]:
    if not rows:
        return {"status": "unavailable", "latest": None, "asof_date": None, "chg_20d": None, "series": []}
    asof, cur = rows[-1]
    prev_idx = max(0, len(rows) - 1 - lookback_pts)
    prev_val = rows[prev_idx][1]
    tail = rows[-max_pts:]
    return {
        "status": "ok",
        "asof_date": asof,
        "latest": round(cur, 3),
        "chg_20d": round(cur - prev_val, 3),
        "series": [{"date": d, "value": round(v, 3)} for d, v in tail],
    }


def build_macro_risk_radar(out_path: Path = OUT_JSON) -> Dict[str, object]:
    prior: Dict[str, object] = {}
    if out_path.exists():
        try:
            prior = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:
            prior = {}

    hy_rows = _fetch_fred_csv("BAMLH0A0HYM2")
    hy = _summarize_series(hy_rows, lookback_pts=20, max_pts=90)
    if hy["status"] != "ok" and isinstance(prior.get("hy_oas"), dict) and prior["hy_oas"].get("status") == "ok":
        hy = dict(prior["hy_oas"])
        hy["stale_preserved"] = True
    hy.update(classify_hy_oas(hy.get("latest")))

    yc_rows = _fetch_fred_csv("T10Y2Y")
    yc = _summarize_series(yc_rows, lookback_pts=20, max_pts=90)
    if yc["status"] != "ok" and isinstance(prior.get("yield_curve_10y2y"), dict) and prior["yield_curve_10y2y"].get("status") == "ok":
        yc = dict(prior["yield_curve_10y2y"])
        yc["stale_preserved"] = True
    yc.update(classify_yield_curve(yc.get("latest")))

    vix_rows = _fetch_yahoo_close_series("^VIX", range_str="1y")
    vix3m_rows = _fetch_yahoo_close_series("^VIX3M", range_str="1y")
    vix3m_map = dict(vix3m_rows)
    ratio_rows: List[Tuple[str, float]] = []
    latest_vix = None
    latest_vix3m = None
    for d, vx in vix_rows:
        v3 = vix3m_map.get(d)
        if v3 and v3 > 0:
            ratio_rows.append((d, round(vx / v3, 4)))
            latest_vix = round(vx, 2)
            latest_vix3m = round(v3, 2)
    vt = _summarize_series(ratio_rows, lookback_pts=20, max_pts=90)
    if vt["status"] == "ok":
        vt["vix"] = latest_vix
        vt["vix3m"] = latest_vix3m
    elif isinstance(prior.get("vix_term_structure"), dict) and prior["vix_term_structure"].get("status") == "ok":
        vt = dict(prior["vix_term_structure"])
        vt["stale_preserved"] = True
    vt.update(classify_vix_term(vt.get("latest")))

    levels = [hy.get("level"), yc.get("level"), vt.get("level")]
    danger_n = sum(1 for x in levels if x == "danger")
    warn_n = sum(1 for x in levels if x == "warn")
    if danger_n >= 2:
        overall = {"level": "danger", "label_zh": "🔴 宏观危机预警（多项红灯共振）"}
    elif danger_n == 1 or warn_n >= 2:
        overall = {"level": "warn", "label_zh": "🟡 宏观警戒状态（需关注信用/波动变化）"}
    else:
        overall = {"level": "ok", "label_zh": "🟢 宏观危机指标整体健康"}

    payload: Dict[str, object] = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "read_only": True,
        "overall": overall,
        "danger_count": danger_n,
        "warn_count": warn_n,
        "hy_oas": hy,
        "yield_curve_10y2y": yc,
        "vix_term_structure": vt,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] Macro Risk Radar -> {out_path} "
        f"(HY={hy.get('latest')}% YC={yc.get('latest')}% VIX/VIX3M={vt.get('latest')} overall={overall['level']})"
    )
    return payload


def main() -> int:
    build_macro_risk_radar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
