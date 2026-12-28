#!/usr/bin/env python3
"""Phase 60 Research: Official SEC EDGAR Point-in-Time (PIT) Fundamental Quality & Earnings Acceleration x Clenow R^2.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR PRICES + OFFICIAL SEC EDGAR PIT FILINGS (strictly anchored to FiledDate <= t!).
  - T+1 causal execution, 20 bps round-trip slippage, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
  - Saves all 6 daily return series to scratch/phase60_sec_pit_series_cache.csv for Phase 63!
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
from scripts.research_phase35_sec_quality_and_macro_vrp import _build_full_sec_pit_panels
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase51_clenow_hyper_alpha import _clenow_slope_r2, _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase60_sec_pit_clenow_alpha.json"
REPORT_MD = ROOT / "docs" / "PHASE60_SEC_PIT_CLENOW_REPORT.md"
SERIES_CACHE = SCRATCH / "phase60_sec_pit_series_cache.csv"


def main() -> int:
    t0 = time.time()
    print("=" * 112)
    print("PHASE 60: OFFICIAL SEC EDGAR PIT FUNDAMENTAL QUALITY & EARNINGS SURPRISE x CLENOW R^2")
    print("=" * 112)

    close_stk, _, _, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    cols = list(close_stk.columns)
    print(f"[Phase 60] Building strictly causal SEC EDGAR FiledDate-anchored PIT panels for {len(cols)} S&P stocks...")
    gpa, dgpa, cfq, sue, age = _build_full_sec_pit_panels(dates, cols)
    cov_pct = round(100.0 * float(np.isfinite(gpa[start_idx:]).mean()), 1)
    print(f"[Phase 60] SEC PIT panel coverage across 2017-2026: {cov_pct}% valid stock-days (GPA/dGPA/CFQ/SUE_YOY).")

    P = close_stk.to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)
    sma50_stk = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_stk, axis=1)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    def _eq_b(t: int) -> float:
        vr = vix[t] / max(vix3m[t], 1e-6)
        br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
        a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if a200 and a50 and vr < 0.97:
            return 0.96
        if a200 and vr < 1.03:
            return 0.72
        if (not a200) and a50 and vr < 0.92 and br > 0.52:
            return 0.40
        return 0.0

    def _blend_def(picks: Dict[str, float], eq_b: float, dp: Dict[str, float]) -> Dict[str, float]:
        out = {k: v * eq_b for k, v in picks.items()}
        rem = max(0.0, 0.96 - eq_b)
        if rem > 0.05 and dp:
            td = sum(dp.values())
            sc = min(1.0, rem / max(td, 1e-6)) if td > rem else 1.0
            for dk, dv in dp.items():
                out[dk] = out.get(dk, 0.0) + dv * sc * (rem / 0.96)
        return out

    w_s1, w_s2, w_s3, w_s4, w_s5, w_s6 = {}, {}, {}, {}, {}, {}
    prev_s5: List[int] = []

    for step_i, t in enumerate(range(start_idx - 1, len(dates) - 1, 10)):
        is_20d = (step_i % 2 == 0)
        eq_b = _eq_b(t)
        dp = _smart_defensive_parking(t, px_mac)

        z_gpa = _zscore_cross_sec(gpa[t])
        z_dgpa = _zscore_cross_sec(dgpa[t])
        z_cfq = _zscore_cross_sec(cfq[t])
        z_sue = _zscore_cross_sec(sue[t])
        z_qual = 0.45 * np.nan_to_num(z_gpa, nan=0.0) + 0.30 * np.nan_to_num(z_cfq, nan=0.0) + 0.25 * np.nan_to_num(z_dgpa, nan=0.0)
        z_fund = 0.30 * np.nan_to_num(z_gpa, nan=0.0) + 0.25 * np.nan_to_num(z_dgpa, nan=0.0) + 0.20 * np.nan_to_num(z_cfq, nan=0.0) + 0.25 * np.nan_to_num(z_sue, nan=0.0)
        has_sec = np.isfinite(gpa[t]) | np.isfinite(cfq[t]) | np.isfinite(sue[t])

        sc45, _, _ = _clenow_slope_r2(P[t - 44 : t + 1])
        sc90, _, _ = _clenow_slope_r2(P[t - 89 : t + 1])
        sc180, _, _ = _clenow_slope_r2(P[t - 179 : t + 1])
        z_mh = 0.30 * np.nan_to_num(_zscore_cross_sec(sc45), nan=0.0) + 0.45 * np.nan_to_num(_zscore_cross_sec(sc90), nan=0.0) + 0.25 * np.nan_to_num(_zscore_cross_sec(sc180), nan=0.0)
        ok_mh = np.isfinite(sc45) & np.isfinite(sc90) & np.isfinite(sc180)

        # S5: Bi-Weekly (10d) Multi-Horizon Clenow + SEC Quality-Growth Tilt + Top-25 Hold Buffer
        if eq_b > 0 and ok_mh.sum() >= 35:
            gi = np.where(ok_mh)[0]
            sc5 = 0.78 * z_mh + 0.22 * np.where(has_sec, z_fund, 0.0)
            order = gi[np.argsort(sc5[gi])[::-1]]
            top25 = set(int(i) for i in order[:25])
            kept = [i for i in prev_s5 if i in top25]
            for i in order:
                if len(kept) >= 12:
                    break
                if int(i) not in kept:
                    kept.append(int(i))
            prev_s5 = kept
            w_s5[t] = _blend_def({cols[i]: 1.0 / len(kept) for i in kept}, eq_b, dp)
        else:
            prev_s5 = []
            w_s5[t] = dict(dp)

        if not is_20d:
            continue

        sc_id = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
        z_id = _zscore_cross_sec(sc_id)
        ok_id = np.isfinite(z_id)

        # S1: Idio Clenow R^2 GATED by SEC Quality (reject bottom-30% lowest-quality SEC junk!)
        if eq_b > 0 and ok_id.sum() >= 30:
            q_valid = z_qual[ok_id & has_sec]
            q_cut = float(np.percentile(q_valid, 30)) if len(q_valid) >= 30 else -99.0
            elig = ok_id & ((~has_sec) | (z_qual >= q_cut))
            gi = np.where(elig)[0]
            top = gi[np.argsort(z_id[gi])[-15:]]
            w_s1[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_s1[t] = dict(dp)

        # S2: Quantitative CAN-SLIM (Idio Clenow R^2 + SEC SUE_YOY + dGPA)
        if eq_b > 0 and ok_id.sum() >= 30:
            gi = np.where(ok_id)[0]
            sc2 = 0.60 * z_id + 0.22 * np.nan_to_num(z_sue, nan=0.0) + 0.18 * np.nan_to_num(z_dgpa, nan=0.0)
            top = gi[np.argsort(sc2[gi])[-15:]]
            w_s2[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_s2[t] = dict(dp)

        # S3: Novy-Marx Quality Compounders (Idio Clenow R^2 + SEC GPA + CFQ)
        if eq_b > 0 and ok_id.sum() >= 30:
            gi = np.where(ok_id)[0]
            sc3 = 0.62 * z_id + 0.23 * np.nan_to_num(z_gpa, nan=0.0) + 0.15 * np.nan_to_num(z_cfq, nan=0.0)
            top = gi[np.argsort(sc3[gi])[-15:]]
            w_s3[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_s3[t] = dict(dp)

        # S4: Fresh Official 10-Q/10-K Cash-Backed Earnings Drift x Clenow R^2 (age <= 65d, SUE_YOY > 0.10)
        if eq_b > 0 and ok_id.sum() >= 30:
            fresh_boost = np.where((age[t] <= 65.0) & np.isfinite(sue[t]) & (sue[t] >= 0.10) & (z_cfq > -0.2), 0.75, 0.0)
            gi = np.where(ok_id)[0]
            sc4 = z_id + fresh_boost
            top = gi[np.argsort(sc4[gi])[-15:]]
            w_s4[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_s4[t] = dict(dp)

        # S6: 100% ZERO-PRICE-MOMENTUM Pure SEC PIT Fundamental Compounders (Top-20 by GPA+dGPA+CFQ+SUE_YOY!)
        ok_f = has_sec & np.isfinite(P[t]) & (P[t] > 5.0)
        if eq_b > 0 and ok_f.sum() >= 40:
            gi = np.where(ok_f)[0]
            top = gi[np.argsort(z_fund[gi])[-20:]]
            ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.25) for i in top]
            w_s6[t] = _blend_def({cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, eq_b, dp)
        else:
            w_s6[t] = dict(dp)

    all_px = pd.concat([close_stk, px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]

    s_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("P60_S1_CLENOW_SEC_QUAL_GATE", w_s1),
        ("P60_S2_CANSLIM_SUE_CLENOW", w_s2),
        ("P60_S3_NOVY_MARX_GPA_CLENOW", w_s3),
        ("P60_S4_FRESH_10Q_PEAD_CLENOW", w_s4),
        ("P60_S5_BIWEEKLY_SEC_TOP12", w_s5),
        ("P60_S6_PURE_SEC_FUND_0MOM", w_s6),
    ]:
        s, _ = _sim_long_only_cash_rf(all_px, irx_pct, wmap, start_idx, slippage_bps=20.0)
        s_map[eid] = s.reindex(idx_all).fillna(0.0)

    pd.DataFrame(s_map).to_csv(SERIES_CACHE)

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    cl2_ref = p51["CL2_RESIDUAL_IDIO_CLENOW"]
    print(f"\n{'Phase 60 SEC PIT Strategy ID':<32} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrCL2':>7}")
    print("-" * 108)
    tracks = []
    for k, s in [("REF_P51_CL2_IDIO_CLENOW", cl2_ref)] + list(s_map.items()):
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=60)
        dsr60 = deflated_sharpe_ratio(s, rf_a, n_trials=60)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        ccl2 = round(float(s.loc[oos_m].corr(cl2_ref.loc[oos_m])), 3)
        tracks.append({
            "id": k, "is_benchmark": k.startswith("REF_"),
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "corr_cl2_oos": ccl2, "stress_2022_pct": b22, "dsr_60": dsr60, "quantstats": qs,
        })
        print(
            f"{k:<32} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {ccl2:>+7.3f}"
        )

    payload = {
        "schema": "phase60_sec_pit_clenow_alpha.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "sec_pit_coverage_pct": cov_pct,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 60 · SEC EDGAR 官方 PIT 财报质量与业绩超预期 × Clenow R²（严格按 FiledDate 防未来函数）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s` · SEC PIT 覆盖率 `{cov_pct}%`）",
        "",
        "| 策略 ID | IS SR | OOS SR | 10Y SR | 10Y 年化 | OOS 年化 | 最大回撤 | 2022熊市 | 与CL2相关 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% | {tr['corr_cl2_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
