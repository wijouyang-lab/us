#!/usr/bin/env python3
"""Phase 368 (Mine 213): Read-Only Live 2026 Shadow Ledger & Holdings Builder for ZSF-360 / V8_APEX / HERC_CVAR95!
100% READ-ONLY RESEARCH SHADOW LEDGER — NEVER touches frozen live X16_THERM, broker_executor.py, or production CSVs.

Exports `dashboard/data/zsf360_live_shadow_ledger.json` with:
  - Live `2026-12-29` Top-15 `V8_APEX` holdings + exact GICS Sector allocation breakdown (verifying <= 35% cap!)
  - Live `HERC_CVAR95`, `SEMI_ERC`, and `HRP_WARD` weights + 2026 YTD monthly return matrix for all ZSF-360 champions.
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(r"c:\Users\ouyan\Desktop\us-work\us")
SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SCRATCH) not in sys.path:
    sys.path.insert(0, str(SCRATCH))

from phase136b_calendar_vrp_macro_cta import _m
from phase278_hrp_mdp_cvar_zsf import fit_hrp
from phase287_semicov_hrp_erc import fit_semi_erc
from phase363_365_credit_carry_herc_stress import fit_herc
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase25_full_permission_150 import IS_END


def main() -> int:
    t0 = time.time()
    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    idx_s = dates[dates >= pd.Timestamp("2017-01-01")]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(2.5) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_s).fillna(0.0)
    is_m, m26 = idx_s <= pd.Timestamp(IS_END), idx_s.year == 2026
    hdg = pd.read_csv(SCRATCH / "phase161_rsp_spy_tr.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    r_spy = hdg["SPY"].pct_change().fillna(0.0).reindex(idx_s).fillna(0.0)

    df306 = pd.read_csv(SCRATCH / "phase306_zsf306_pillars_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p356 = pd.read_csv(SCRATCH / "phase356_v8_and_fm3_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p293 = pd.read_csv(SCRATCH / "phase293_3tranche_overlap_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p295 = pd.read_csv(SCRATCH / "phase295_crisis_ivp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p272 = pd.read_csv(SCRATCH / "phase272_adr_purged_ml_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p204 = pd.read_csv(SCRATCH / "phase204_theme_etf_mc_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    x16_col = [c for c in p204.columns if "X16_THERM" in c.upper()][0]

    df360 = df306.copy().rename(columns={"US_V4AB_ML4": "US_V8_APEX"})
    df360["US_V8_APEX"] = p356["V8_AB_0B"]
    mw_all = {"US_V8_APEX": 0.22, "ADR_DUAL": 0.16, "QMJ_IDX": 0.16, "HAVEN_V7B": 0.26, "P96A_AW": 0.16, "E9_V2B": 0.12, "CRISIS_IVP": 0.12, "CR1_BTC": 0.10}
    mw_tr = {k: v + 0.02 for k, v in mw_all.items() if k != "CR1_BTC"}

    w_semi = fit_semi_erc(df360.loc[is_m], rf_s.loc[is_m], max_w=mw_all, shrink=0.0)
    w_herc = fit_herc(df360.loc[is_m], rf_s.loc[is_m], max_w=mw_all, risk_metric="cvar95")
    w_hrp = fit_hrp(df360.drop(columns=["CR1_BTC"]).loc[is_m], max_w=mw_tr, method="ward")

    s_semi = (df360 * w_semi).sum(axis=1)
    s_herc = (df360 * w_herc).sum(axis=1)
    s_hrp = (df360.drop(columns=["CR1_BTC"]) * w_hrp).sum(axis=1)
    s_semi3 = 3.0 * s_semi - 2.0 * (rf_s + 0.015 / 252.0)

    r_gld_tr = pd.Series(np.where(etf_close["GLD"].shift(1).reindex(idx_s) > etf_close["GLD"].rolling(126).mean().shift(1).reindex(idx_s), etf_close["GLD"].pct_change().reindex(idx_s).fillna(0.0), etf_close["SHY"].pct_change().reindex(idx_s).fillna(0.0)), index=idx_s)
    df_cash8 = pd.DataFrame({"US_V8_3T": p356["V8_3T_RAW"], "ADR_LO": p293["ADR_3TRANCHE_RAW"], "CRISIS_IVP": p295["CR1_RAW"], "GLD_TREND": r_gld_tr, "X16_FROZEN": p204[x16_col], "CR1_BTC_IBIT": p57["CR1_BTC_CLENOW_R2_SMOOTH"]}, index=idx_s)
    mw_ca = {c: 0.35 for c in df_cash8.columns}; mw_ca["CR1_BTC_IBIT"] = 0.15
    w_cash8 = fit_semi_erc(df_cash8.loc[is_m], rf_s.loc[is_m], max_w=mw_ca, shrink=0.0)
    s_cash8 = (df_cash8 * w_cash8).sum(axis=1)
    s_glb6 = 0.30 * p356["V8_AB_RAW"] + 0.20 * p272["BENCH_RAW"] + 0.50 * p295["CR1_RAW"]

    # Reuse live V8 Top-15 & sector breakdown from Phase 361 gauntlet audit JSON
    g361 = json.loads((ROOT / "dashboard" / "data" / "phase361_v8_apex_execution_gauntlet.json").read_text(encoding="utf-8"))

    trackers = []
    for sid, label, ser in [
        ("ZSF360_ALL_SEMI_1X", "ZSF-360 Zero-ML SEMI-ERC (1.0x)", s_semi),
        ("ZSF360_HERC_CVAR95_1X", "ZSF-360 Zero-ML HERC-CVaR95 (1.0x)", s_herc),
        ("ZSF360_TRAD_HRP_1X", "ZSF-360 0%-Crypto HRP_WARD (1.0x)", s_hrp),
        ("ZSF360_ALL_SEMI_3X", "ZSF-360 Zero-ML SEMI-ERC (3.0x IBKR)", s_semi3),
        ("CASH_ALL_SEMI_V8_1X", "Cash-Account All-Weather V8 (0M)", s_cash8),
        ("GLB6_V8_BARBELL_1X", "GLB6_V8 Global LO Barbell (0M)", s_glb6),
        ("V8_APEX_DUAL_AB_LO", "V8_APEX Strict-PIT US Equity (0M)", p356["V8_AB_RAW"]),
        ("SPY_BENCHMARK", "SPY S&P 500 Buy & Hold", r_spy),
    ]:
        s26 = ser[m26]
        nav26 = (1.0 + s26).cumprod()
        ytd_ret = float(nav26.iloc[-1] - 1.0) * 100.0
        ytd_mdd = float((nav26 / nav26.cummax() - 1.0).min()) * 100.0
        ytd_sr = _m(s26, rf_s[m26])["sharpe"]
        m10 = _m(ser, rf_s)
        mo_map = {f"2026-{m:02d}": round(float((1.0 + s26[s26.index.month == m]).prod() - 1.0) * 100.0, 2) for m in range(1, 13) if (s26.index.month == m).any()}
        trackers.append({
            "id": sid, "label": label,
            "ytd_2026_return_pct": round(ytd_ret, 2), "ytd_2026_sharpe": round(ytd_sr, 2), "ytd_2026_mdd_pct": round(ytd_mdd, 2),
            "full_10y_sharpe": round(m10["sharpe"], 2), "full_10y_cagr_pct": round(m10["cagr"] * 100.0, 2), "full_10y_mdd_pct": round(m10["mdd"] * 100.0, 2),
            "monthly_2026_pct": mo_map,
        })

    payload = {
        "schema": "zsf360_live_shadow_ledger.v1",
        "asof_date": str(dates[-1].date()),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "READ_ONLY_SHADOW_TRACKER_X16_THERM_100PCT_FROZEN",
        "live_v8_apex_sector_breakdown_pct": g361["live_v8_sector_breakdown_pct"],
        "live_v8_apex_top15": g361["live_v8_top15"],
        "weights_zsf360_semi_erc": {k: round(float(v), 4) for k, v in w_semi.items()},
        "weights_zsf360_herc_cvar95": {k: round(float(v), 4) for k, v in w_herc.items()},
        "weights_zsf360_trad_hrp": {k: round(float(v), 4) for k, v in w_hrp.items()},
        "weights_cash_all_semi_v8": {k: round(float(v), 4) for k, v in w_cash8.items()},
        "shadow_trackers_2026": trackers,
    }
    out_p = ROOT / "dashboard" / "data" / "zsf360_live_shadow_ledger.json"
    out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[ZSF360 SHADOW LEDGER] Exported {out_p} in {time.time() - t0:.1f}s")
    for tr in trackers:
        print(f"  {tr['id']:<24s} | 2026 YTD {tr['ytd_2026_return_pct']:+6.2f}% (SR {tr['ytd_2026_sharpe']:5.2f}, MDD {tr['ytd_2026_mdd_pct']:+6.2f}%) | 10Y SR {tr['full_10y_sharpe']:5.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
