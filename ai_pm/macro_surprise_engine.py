#!/usr/bin/env python3
"""US Macro Economic Surprise & Bridgewater 4-Quadrant Regime Engine (Strictly PIT, Read-Only).

Transforms `dashboard/data/macro_forecast.json` + `dashboard/data/macro_indicators.json` into:
  1. Standardized US Macro Surprise Score (-100..+100) with outlier/unit-mismatch sanity guard.
  2. Growth Impulse vs Inflation Impulse -> Bridgewater All-Weather 4-Quadrant Classification:
       - GOLDILOCKS          : Growth ↑ / Inflation ↓ (Favors US/Global Equities, QQQ/SPY)
       - REFLATION           : Growth ↑ / Inflation ↑ (Favors Commodities/Gold/Equities, DBC/GLD/SPY)
       - STAGFLATION         : Growth ↓ / Inflation ↑ (Favors USD/Gold/Commodities/T-Bills, UUP/GLD/DBC/SHY)
       - DEFLATION_SLOWDOWN  : Growth ↓ / Inflation ↓ (Favors Cash/USD/Quality Defense, SHY/UUP)

Persists `dashboard/data/macro_surprise_quadrant.json` for AI-PM context & MCP Tool #10.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "macro_surprise_quadrant.json"

# (key, axis, sign_for_axis, typical_surprise_scale, max_sane_diff)
# sign_for_axis: +1 means actual > forecast pushes axis UP; -1 means actual < forecast pushes axis UP (e.g. unrate)
SURPRISE_SPECS = {
    "unrate": ("growth", -1.0, 0.20, 1.5),
    "nonfarm": ("growth", +1.0, 50.0, 500.0),
    "adp": ("growth", +1.0, 40.0, 400.0),
    "ism": ("growth", +1.0, 1.5, 10.0),
    "umich": ("growth", +1.0, 3.0, 20.0),
    "core_cpi_yoy": ("inflation", +1.0, 0.15, 1.5),
    "cpi_yoy": ("inflation", +1.0, 0.20, 1.5),
    "cpi_mom": ("inflation", +1.0, 0.10, 1.0),
    "core_pce_yoy": ("inflation", +1.0, 0.15, 1.5),
}

QUADRANT_META = {
    "GOLDILOCKS": {
        "label_zh": "金发姑娘复苏（增长强 + 通胀温和）",
        "favored_arsenal": ["SPY", "QQQ", "EFA", "EEM"],
        "caution_note": "风险资产顺风，关注 X16_THERM 转牛信号。",
    },
    "REFLATION": {
        "label_zh": "再通胀扩张（增长强 + 通胀偏热）",
        "favored_arsenal": ["DBC", "GLD", "SPY", "EEM"],
        "caution_note": "警惕美联储转鹰压制长久期估值，实物资产与顺周期占优。",
    },
    "STAGFLATION": {
        "label_zh": "滞胀逆风（增长放缓 + 通胀黏性）",
        "favored_arsenal": ["UUP", "SHY", "GLD", "DBC"],
        "caution_note": "股债双杀高发象限，严守 SHY/UUP/GLD 避险纪律。",
    },
    "DEFLATION_SLOWDOWN": {
        "label_zh": "衰退通缩（增长走弱 + 通胀回落）",
        "favored_arsenal": ["SHY", "UUP", "GLD"],
        "caution_note": "现金短债与高信用避险优先，等待降息与盈利触底。",
    },
}


def _load(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def compute_macro_surprise_quadrant(
    data_dir: Path = DATA_DIR,
    out_path: Optional[Path] = OUT_JSON,
) -> Dict[str, Any]:
    mf = _load(data_dir / "macro_forecast.json")
    mi = _load(data_dir / "macro_indicators.json")

    growth_z: List[float] = []
    infl_z: List[float] = []
    components: List[Dict[str, Any]] = []

    for it in (mf.get("items") or []):
        key = str(it.get("key") or "").strip().lower()
        spec = SURPRISE_SPECS.get(key)
        if not spec:
            continue
        act, fc = it.get("actual"), it.get("forecast")
        if act is None or fc is None:
            continue
        try:
            a_f, f_f = float(act), float(fc)
        except Exception:
            continue
        if not (math.isfinite(a_f) and math.isfinite(f_f)):
            continue
        axis, sign, scale, max_diff = spec
        diff = a_f - f_f
        # Guard against scraper MoM-vs-YoY unit mismatch (e.g. actual 3.7% YoY vs forecast 0.3% MoM)
        if abs(diff) > max_diff:
            components.append({
                "key": key, "indicator": it.get("indicator"), "axis": axis,
                "actual": a_f, "forecast": f_f, "z_score": None, "status": "SKIPPED_UNIT_MISMATCH",
            })
            continue
        z = max(-2.5, min(2.5, (diff / scale) * sign))
        if axis == "growth":
            growth_z.append(z)
        else:
            infl_z.append(z)
        components.append({
            "key": key, "indicator": it.get("indicator"), "axis": axis,
            "actual": a_f, "forecast": f_f, "diff": round(diff, 3), "z_score": round(z, 3), "status": "OK",
        })

    # Combine forecast surprises with absolute level anchors from macro_indicators.json
    ind_map = {str(x.get("key") or "").lower(): x.get("value") for x in (mi.get("items") or []) if isinstance(x, dict)}
    cpi_level = ind_map.get("core_cpi_yoy") or ind_map.get("cpi_yoy")
    nfp_level = ind_map.get("nonfarm")
    ism_level = ind_map.get("ism")

    # Anchor bias: sticky inflation > 2.8% adds upward inflation impulse; weak NFP < 80K or ISM < 50 drags growth
    infl_anchor = 0.0
    if cpi_level is not None and math.isfinite(float(cpi_level)):
        infl_anchor = max(-1.5, min(1.5, (float(cpi_level) - 2.5) / 0.8))
    growth_anchor = 0.0
    if nfp_level is not None and math.isfinite(float(nfp_level)):
        growth_anchor += max(-1.0, min(1.0, (float(nfp_level) - 120.0) / 100.0))
    if ism_level is not None and math.isfinite(float(ism_level)):
        growth_anchor += max(-1.0, min(1.0, (float(ism_level) - 50.0) / 3.0))

    raw_growth = (sum(growth_z) / len(growth_z) if growth_z else 0.0) * 0.55 + (growth_anchor * 0.45)
    raw_infl = (sum(infl_z) / len(infl_z) if infl_z else 0.0) * 0.50 + (infl_anchor * 0.50)

    growth_score = round(max(-100.0, min(100.0, raw_growth * 45.0)), 1)
    infl_score = round(max(-100.0, min(100.0, raw_infl * 45.0)), 1)
    # Composite economic surprise: positive growth beats minus inflation shocks
    surprise_index = round(max(-100.0, min(100.0, (growth_score - 0.5 * max(0.0, infl_score)))), 1)

    if growth_score >= 0 and infl_score <= 10.0:
        quad = "GOLDILOCKS"
    elif growth_score >= 0 and infl_score > 10.0:
        quad = "REFLATION"
    elif growth_score < 0 and infl_score > 10.0:
        quad = "STAGFLATION"
    else:
        quad = "DEFLATION_SLOWDOWN"

    meta = QUADRANT_META[quad]
    payload = {
        "schema": "macro_surprise_quadrant.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "quadrant": quad,
        "quadrant_label_zh": meta["label_zh"],
        "macro_surprise_index": surprise_index,
        "growth_impulse": growth_score,
        "inflation_impulse": infl_score,
        "favored_arsenal_etfs": meta["favored_arsenal"],
        "caution_note": meta["caution_note"],
        "components": components,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    res = compute_macro_surprise_quadrant()
    print(
        f"[OK] Macro Surprise & 4-Quadrant -> {OUT_JSON} | "
        f"{res['quadrant']} ({res['quadrant_label_zh']}) | "
        f"surprise={res['macro_surprise_index']:+.1f} growth={res['growth_impulse']:+.1f} infl={res['inflation_impulse']:+.1f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
