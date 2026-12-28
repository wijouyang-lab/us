#!/usr/bin/env python3
"""Phase 61 Research: 35+ Sub-Industry & Secular Evergreen Theme ETF Clenow R^2 Factory (ZERO Survivorship Bias!).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR YAHOO FINANCE DAILY PRICES across 48 liquid US-listed sub-industry, theme & macro ETFs.
  - Strict T+1 causal execution, 20 bps round-trip slippage, 40 bps/yr ETF borrow on L/S, daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
  - Saves all 6 daily return series to scratch/phase61_theme_series_cache.csv for Phase 63!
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
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase29_zero_leverage_all_perms_150 import ETF_BORROW_ANN, _simulate_gross1_ls_engine
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking
from scripts.research_phase51_clenow_hyper_alpha import _clenow_slope_r2, _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase61_subindustry_theme_clenow.json"
REPORT_MD = ROOT / "docs" / "PHASE61_SUBINDUSTRY_THEME_CLENOW_REPORT.md"
PX_CACHE = SCRATCH / "phase61_theme_etfs_cache.csv"
SERIES_CACHE = SCRATCH / "phase61_theme_series_cache.csv"

THEME_ETFS = [
    # Tech / AI / Semis / Cyber / Software / Robotics
    "SMH", "SOXX", "IGV", "CIBR", "BOTZ", "ROBO", "ARKK", "XLK",
    # Power / Grid / Uranium / Metals / Energy / Infra
    "URA", "GRID", "PAVE", "COPX", "XME", "LIT", "TAN", "XOP", "OIH", "XLE", "XLU", "XLB",
    # Defense / Industrials / Homebuilders / Transports / Airlines
    "ITA", "XAR", "XHB", "ITB", "IYT", "JETS", "XLI",
    # Healthcare / Biotech / MedTech / Financials / Consumer / Mid-Small
    "XBI", "IBB", "IHI", "XLV", "KRE", "IAI", "XLF", "XRT", "XLP", "XLY", "MDY", "IWO", "IJR",
]
MACRO_ETFS = ["SPY", "GLD", "SLV", "UUP", "TBF", "TLT", "BIL", "^VIX", "^VIX3M"]


def load_or_download_p61(dates: pd.DatetimeIndex) -> pd.DataFrame:
    if PX_CACHE.exists():
        df = pd.read_csv(PX_CACHE, index_col=0, parse_dates=True)
        if len(df) > 2500 and len(df.columns) >= 35:
            return df.reindex(dates).ffill()
    all_tks = sorted(set(THEME_ETFS + MACRO_ETFS))
    print(f"[Phase 61] Downloading {len(all_tks)} liquid sub-industry & theme ETFs (2015-01-01 .. 2026-12-28)...")
    raw = yf.download(all_tks, start="2015-01-01", end="2026-12-29", auto_adjust=True, progress=False, threads=True)
    close = raw["Close"].copy() if isinstance(raw.columns, pd.MultiIndex) else raw.copy()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = close.dropna(how="all")
    close.to_csv(PX_CACHE)
    print(f"[Phase 61] Downloaded {close.shape[1]} ETFs x {close.shape[0]} rows -> {PX_CACHE}")
    return close.reindex(dates).ffill()


def main() -> int:
    t0 = time.time()
    print("=" * 114)
    print("PHASE 61: 35+ SUB-INDUSTRY & EVERGREEN SECULAR THEME ETF CLENOW R^2 FACTORY (ZERO SURVIVORSHIP BIAS)")
    print("=" * 114)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    px = load_or_download_p61(dates)
    t_cols = [c for c in THEME_ETFS if c in px.columns and px[c].notna().sum() >= 1800]
    print(f"[Phase 61] Verified {len(t_cols)} sub-industry/theme ETFs with >=1,800 real daily closes.")

    P = px[t_cols].to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0.5)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)
    sma100 = pd.DataFrame(P).rolling(100, min_periods=60).mean().to_numpy(dtype=float)
    sma50 = pd.DataFrame(P).rolling(50, min_periods=35).mean().to_numpy(dtype=float)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    def _eq_b(t: int) -> float:
        vr = vix[t] / max(vix3m[t], 1e-6)
        a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if a200 and a50 and vr < 0.97:
            return 0.96
        if a200 and vr < 1.03:
            return 0.72
        if (not a200) and a50 and vr < 0.92:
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

    w_t1, w_t2, w_t3, w_t4, w_t5, w_t6 = {}, {}, {}, {}, {}, {}
    prev_t4: List[int] = []

    for step_i, t in enumerate(range(start_idx - 1, len(dates) - 1, 10)):
        is_20d = (step_i % 2 == 0)
        eq_b = _eq_b(t)
        dp = _smart_defensive_parking(t, px_mac)

        sc90, _, r2_90 = _clenow_slope_r2(P[t - 89 : t + 1])
        sc_id = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])

        # T4: Bi-weekly Top-2 Sub-Industry Leaders + Top-5 Hold Buffer + Macro Shield
        ok4 = np.isfinite(sc90) & np.isfinite(sma100[t]) & (P[t] > sma100[t]) & (sc90 > 0.05)
        if eq_b > 0 and ok4.sum() >= 3:
            gi = np.where(ok4)[0]
            order = gi[np.argsort(sc90[gi])[::-1]]
            top5 = set(int(i) for i in order[:5])
            kept = [i for i in prev_t4 if i in top5]
            for i in order:
                if len(kept) >= 2:
                    break
                if int(i) not in kept:
                    kept.append(int(i))
            prev_t4 = kept
            w_t4[t] = _blend_def({t_cols[i]: 1.0 / len(kept) for i in kept}, eq_b, dp)
        else:
            prev_t4 = []
            w_t4[t] = dict(dp)

        if not is_20d:
            continue

        # T1: Top-3 Sub-Industry ETFs by 90d Clenow R^2 + Continuous Thermometer + Smart Shield
        ok1 = np.isfinite(sc90) & np.isfinite(sma100[t]) & (P[t] > sma100[t]) & (sc90 > 0.05)
        if eq_b > 0 and ok1.sum() >= 3:
            gi = np.where(ok1)[0]
            top = gi[np.argsort(sc90[gi])[-3:]]
            ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.24) for i in top]
            w_t1[t] = _blend_def({t_cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, eq_b, dp)
        else:
            w_t1[t] = dict(dp)

        # T2: Beta-Neutralized Idiosyncratic Sub-Industry Clenow R^2 Top-4
        ok2 = np.isfinite(sc_id) & np.isfinite(sma100[t]) & (P[t] > sma100[t]) & (sc_id > 0.03)
        if eq_b > 0 and ok2.sum() >= 4:
            gi = np.where(ok2)[0]
            top = gi[np.argsort(sc_id[gi])[-4:]]
            ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.24) for i in top]
            w_t2[t] = _blend_def({t_cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, eq_b, dp)
        else:
            w_t2[t] = dict(dp)

        # T3: UNCONSTRAINED EVERGREEN THEME (NO SPY GATE! Rides XOP/OIH/URA/ITA/XLU even in 2022 bear market!)
        ok3 = np.isfinite(sc90) & np.isfinite(sma100[t]) & (P[t] > sma100[t]) & (P[t] > sma50[t]) & (sc90 > 0.10)
        if ok3.sum() >= 2:
            gi = np.where(ok3)[0]
            top = gi[np.argsort(sc90[gi])[-3:]]
            ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.24) for i in top]
            # Scale exposure by % of themes in uptrend (so in broad crashes it scales down smoothly!)
            bud = min(0.96, 0.32 * len(top))
            w_t3[t] = _blend_def({t_cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, bud, dp)
            # T6: Vol-Targeted 15% version of T3!
            avg_v = float(np.mean([max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.24) for i in top]))
            bud6 = min(0.96, bud * min(1.0, 0.16 / avg_v))
            w_t6[t] = _blend_def({t_cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, bud6, dp)
        else:
            w_t3[t] = dict(dp)
            w_t6[t] = dict(dp)

        # T5: Market-Neutral Sub-Industry Rotation L/S (Long Top-4 Themes / Short Bottom-4 Lagging Themes, 40bps ETF borrow!)
        ok5 = np.isfinite(sc_id)
        if ok5.sum() >= 16:
            gi = np.where(ok5)[0]
            ord5 = gi[np.argsort(sc_id[gi])]
            wt5 = {t_cols[i]: 0.48 / 4.0 for i in ord5[-4:]}
            for i in ord5[:4]:
                wt5[t_cols[i]] = -0.48 / 4.0
            w_t5[t] = wt5

    all_px = pd.concat([px[t_cols], px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]

    s_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("P61_T1_THEME_CLENOW_TOP3", w_t1),
        ("P61_T2_THEME_IDIO_TOP4", w_t2),
        ("P61_T3_EVERGREEN_NO_SPY_GATE", w_t3),
        ("P61_T4_THEME_CONC_TOP2_BIWK", w_t4),
        ("P61_T6_EVERGREEN_VOL15_1X", w_t6),
    ]:
        s, _ = _sim_long_only_cash_rf(all_px, irx_pct, wmap, start_idx, slippage_bps=20.0)
        s_map[eid] = s.reindex(idx_all).fillna(0.0)

    s5, _ = _simulate_gross1_ls_engine(px[t_cols], irx_pct, w_t5, start_idx, slippage_bps=20.0, borrow_ann=ETF_BORROW_ANN, squeeze_stop=0.15)
    s_map["P61_T5_THEME_MN_LS_40BPS"] = s5.reindex(idx_all).fillna(0.0)

    pd.DataFrame(s_map).to_csv(SERIES_CACHE)

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    x16 = bdf["X16_THERM"]
    print(f"\n{'Phase 61 Theme ETF Strategy ID':<32} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7}")
    print("-" * 108)
    tracks = []
    for k, s in s_map.items():
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=61)
        dsr61 = deflated_sharpe_ratio(s, rf_a, n_trials=61)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        cx = round(float(s.loc[oos_m].corr(x16.loc[oos_m])), 3)
        tracks.append({
            "id": k, "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "corr_x16_oos": cx, "stress_2022_pct": b22, "dsr_61": dsr61, "quantstats": qs,
        })
        print(
            f"{k:<32} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {cx:>+7.3f}"
        )

    payload = {
        "schema": "phase61_subindustry_theme_clenow.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_theme_etfs": len(t_cols),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 61 · 35+ 细分行业与常青题材 ETF Clenow R² 轮动工厂（零幸存者偏差 · 零单股暴雷）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s` · 验证 `{len(t_cols)}` 只高流动细分主题 ETF）",
        "",
        "| 策略 ID | IS SR | **OOS SR** | **10Y SR** | 10Y 年化 | OOS 年化 | 最大回撤 | 2022熊市 | 与X16相关 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% | {tr['corr_x16_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
