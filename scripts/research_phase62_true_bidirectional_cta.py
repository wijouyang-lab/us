#!/usr/bin/env python3
"""Phase 62 Research: True Moskowitz-Ooi-Pedersen (2012 JFE) Bidirectional TSMOM & Clenow-R^2 Macro CTA (1.0x).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR PRICES across 16 liquid macro ETFs (Rates, Commodities, FX, Global Equities).
  - Strict 1.0x gross cap (sum(|w_i|) <= 0.98), T+1 causal execution, 20 bps round-trip slippage,
    40 bps/yr ETF borrow, realistic short rebate (max(0, ^IRX - 50bps)), daily ^IRX subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
  - Saves all 4 daily return series to scratch/phase62_cta_series_cache.csv for Phase 63!
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase29_zero_leverage_all_perms_150 import ETF_BORROW_ANN, _simulate_gross1_ls_engine
from scripts.research_phase43_sharpe20_multipod import deflated_sharpe_ratio, quantstats_audit

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase62_bidirectional_tsmom_cta.json"
REPORT_MD = ROOT / "docs" / "PHASE62_BIDIRECTIONAL_TSMOM_CTA_REPORT.md"
SERIES_CACHE = SCRATCH / "phase62_cta_series_cache.csv"


def _signed_clenow_r2(arr: np.ndarray) -> tuple[float, float]:
    if len(arr) < 30 or not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        return 0.0, 0.0
    y = np.log(arr)
    x = np.arange(len(y), dtype=float)
    xm = x - x.mean()
    ym = y - y.mean()
    slope = float(np.dot(xm, ym)) / max(float(np.dot(xm, xm)), 1e-10)
    ss_res = float(np.sum((ym - xm * slope) ** 2))
    ss_tot = max(float(np.sum(ym ** 2)), 1e-10)
    r2 = max(0.0, min(1.0, 1.0 - ss_res / ss_tot))
    return (1.0 if slope >= 0 else -1.0) * r2, r2


def main() -> int:
    t0 = time.time()
    print("=" * 112)
    print("PHASE 62: TRUE MOSKOWITZ-OOI-PEDERSEN (2012) BIDIRECTIONAL TSMOM & CLENOW-R^2 MACRO CTA (1.0x)")
    print("=" * 112)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    px52 = pd.read_csv(SCRATCH / "phase52_global_assets_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px44 = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px = pd.concat([px52, px44], axis=1)
    px = px.loc[:, ~px.columns.duplicated()]
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    buckets = {
        "RATES": [t for t in ("TLT", "IEF", "TIP") if t in px.columns],
        "COMMOD": [t for t in ("GLD", "SLV", "CPER", "USO", "DBA", "URA", "DBC") if t in px.columns],
        "FX": [t for t in ("UUP", "FXE", "FXY", "FXB") if t in px.columns],
        "EQUITY": [t for t in ("SPY", "QQQ", "EFA", "EEM") if t in px.columns],
    }
    all_tks = [t for lst in buckets.values() for t in lst]
    non_eq_tks = [t for b, lst in buckets.items() if b != "EQUITY" for t in lst]
    print(f"[Phase 62] Verified {len(all_tks)} macro instruments across 4 buckets: { {k: len(v) for k, v in buckets.items()} }")

    P = px[all_tks].to_numpy(dtype=float)
    im = {t: i for i, t in enumerate(all_tks)}
    R1 = np.zeros_like(P)
    ok = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0)
    R1[1:] = np.where(ok, P[1:] / np.where(ok, P[:-1], 1.0) - 1.0, 0.0)
    rv60 = pd.DataFrame(R1).rolling(60, min_periods=20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    w_cta1, w_cta2, w_cta3, w_cta4 = {}, {}, {}, {}

    for t in range(max(255, start_idx - 1), len(dates) - 1, 10):
        raw1, raw2, raw3, raw4 = {}, {}, {}, {}
        for bname, tks in buckets.items():
            b_bud = 0.24  # Equal risk-budget across 4 macro buckets (sum = 0.96)
            for tk in tks:
                j = im[tk]
                p_now = P[t, j]
                v = max(0.04, float(rv60[t, j]) if np.isfinite(rv60[t, j]) else 0.14)
                if not np.isfinite(p_now) or p_now <= 0:
                    continue
                # Multi-horizon Moskowitz-Ooi-Pedersen TSMOM signal: 21d/63d/126d/252d
                sigs = []
                for lb in (21, 63, 126, 252):
                    if np.isfinite(P[t - lb, j]) and P[t - lb, j] > 0:
                        r_lb = p_now / P[t - lb, j] - 1.0
                        sigs.append(math.tanh(r_lb / (v * math.sqrt(lb / 252.0))))
                if len(sigs) < 3:
                    continue
                ts_sig = float(np.mean(sigs))
                # Clenow R^2 signed smoothness (63d + 126d)
                sc63, r2_63 = _signed_clenow_r2(P[t - 62 : t + 1, j])
                sc126, r2_126 = _signed_clenow_r2(P[t - 125 : t + 1, j])
                smooth_sig = 0.50 * sc63 + 0.50 * sc126

                # Vol-normalized weight scaled by bucket size
                unit_w = (0.09 / v) / max(1, len(tks))
                if abs(ts_sig) >= 0.18:
                    raw1[tk] = max(-0.18, min(0.18, ts_sig * unit_w * 2.2))
                    if bname != "EQUITY":
                        raw2[tk] = max(-0.22, min(0.22, ts_sig * unit_w * 2.8))
                if abs(smooth_sig) >= 0.28:
                    raw3[tk] = max(-0.20, min(0.20, smooth_sig * unit_w * 2.8))
                # CTA4: Asymmetric crisis CTA — full longs in uptrends, shorts ONLY in strong confirmed downtrends (R2>0.35)!
                if smooth_sig >= 0.25:
                    raw4[tk] = max(0.0, min(0.20, smooth_sig * unit_w * 2.6))
                elif smooth_sig <= -0.35 and bname in ("RATES", "EQUITY", "FX"):
                    raw4[tk] = max(-0.18, min(0.0, smooth_sig * unit_w * 2.2))

        for target_d, raw in [(w_cta1, raw1), (w_cta2, raw2), (w_cta3, raw3), (w_cta4, raw4)]:
            g = sum(abs(v) for v in raw.values())
            if g > 0.96:
                sc = 0.96 / g
                raw = {k: v * sc for k, v in raw.items()}
            target_d[t] = raw

    s_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("P62_CTA1_MOP_TSMOM_16ASSET", w_cta1),
        ("P62_CTA2_NON_EQUITY_12ASSET", w_cta2),
        ("P62_CTA3_CLENOW_R2_CTA_16", w_cta3),
        ("P62_CTA4_CRISIS_ASYM_CTA", w_cta4),
    ]:
        s, _ = _simulate_gross1_ls_engine(
            px[all_tks], irx_pct, wmap, start_idx, slippage_bps=20.0, borrow_ann=ETF_BORROW_ANN, squeeze_stop=0.15
        )
        s_map[eid] = s.reindex(idx_all).fillna(0.0)

    pd.DataFrame(s_map).to_csv(SERIES_CACHE)

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    x16 = bdf["X16_THERM"]
    spy_r = px["SPY"].pct_change().reindex(idx_all).fillna(0.0)
    print(f"\n{'Phase 62 Bidirectional CTA ID':<32} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrSPY':>7}")
    print("-" * 108)
    tracks = []
    for k, s in s_map.items():
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=62)
        dsr62 = deflated_sharpe_ratio(s, rf_a, n_trials=62)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        cspy = round(float(s.loc[oos_m].corr(spy_r.loc[oos_m])), 3)
        cx16 = round(float(s.loc[oos_m].corr(x16.loc[oos_m])), 3)
        tracks.append({
            "id": k, "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "corr_spy_oos": cspy, "corr_x16_oos": cx16, "stress_2022_pct": b22, "dsr_62": dsr62, "quantstats": qs,
        })
        print(
            f"{k:<32} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {cspy:>+7.3f}"
        )

    payload = {
        "schema": "phase62_bidirectional_tsmom_cta.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 62 · 真·双向管理期货 CTA（Moskowitz-Ooi-Pedersen TSMOM × Clenow R² 宏观多空 · 40bps ETF融券）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s`）",
        "",
        "| 策略 ID | IS SR | **OOS SR** | **10Y SR** | 10Y 年化 | OOS 年化 | 最大回撤 | **2022熊市** | 与SPY相关 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | **{tr['stress_2022_pct']:+.2f}%** | {tr['corr_spy_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
