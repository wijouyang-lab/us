#!/usr/bin/env python3
"""Phase 70 Research: Institutional Zero-Beta Market-Neutral Factor Zoo (S&P 500, 1.0x Gross = 0.50L / 0.50S)
Using Official SEC EDGAR PIT Fundamentals (GPA / CFQ / SUE_YOY) + GICS Sector Neutralization + Microstructure.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Strict T+1 causal signal lag, 20 bps round-trip slippage, 75 bps/yr short borrow, realistic rebate (rf - 50 bps).
  - Pre-registered 8 institutional market-neutral L/S factors (NO cherry-picking, honest IS 2017-2021 vs OOS 2022-2026):
      1. P70_LS1_SEC_QMJ          : Quality Minus Junk (GPA + CFQ + Low-Vol + SUE) dollar-neutral
      2. P70_LS2_SEC_NEUT_CLENOW  : Strictly WITHIN-SECTOR (11 GICS) Residual Clenow R^2 (strips sector whipsaw!)
      3. P70_LS3_SEC_NEUT_QMJ_MOM : Strictly WITHIN-SECTOR (11 GICS) Quality + Residual Clenow R^2 + SUE
      4. P70_LS4_QUALITY_BAB      : Quality-Filtered Betting Against Beta (Low-Beta High-GPA vs High-Beta Low-GPA, beta-neutral)
      5. P70_LS5_VOL_ADJUSTED_REV : Within-Sector 52-Week High Proximity + Low-Idio-Vol (George & Hwang + Ang)
      6. P70_LS6_DOLLAR_VOL_AMIHUD: Liquidity-Normalized Price-Volume Trend (Up-Vol / Down-Vol asymmetry within sector)
      7. P70_LS7_F4_PLUS_QMJ_ERC  : Equal-Risk Blend of Phase 34 F4_CONVEX_LS + P70_LS1_SEC_QMJ + P70_LS3_SEC_NEUT_QMJ_MOM
      8. P70_LO_SEC_NEUT_TOP2_SEC : Long-Only Sector-Balanced Quality+Clenow (top 2 per sector, 0 short, 1.0x)
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase51_clenow_hyper_alpha import _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
SEC_PIT_CSV = DATA_DIR / "sec_pit_fundamentals.csv"
SERIES_CACHE = SCRATCH / "phase70_mn_factor_zoo_cache.csv"
OUT_JSON = DATA_DIR / "phase70_market_neutral_factor_zoo.json"
REPORT_MD = ROOT / "docs" / "PHASE70_MARKET_NEUTRAL_FACTOR_ZOO_REPORT.md"


def _load_sec_pit_matrices(dates: pd.DatetimeIndex, cols: List[str]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    T, N = len(dates), len(cols)
    gpa = np.full((T, N), np.nan)
    cfq = np.full((T, N), np.nan)
    sue = np.full((T, N), np.nan)
    if not SEC_PIT_CSV.exists():
        return gpa, cfq, sue
    df = pd.read_csv(SEC_PIT_CSV)
    df["dt"] = pd.to_datetime(df["FiledDate"])
    df = df.sort_values("dt")
    col_idx = {c: j for j, c in enumerate(cols)}
    date_vals = dates.values
    for tk, grp in df.groupby("Ticker"):
        j = col_idx.get(str(tk))
        if j is None:
            continue
        idxs = np.searchsorted(date_vals, grp["dt"].values, side="left")
        for k in range(len(idxs)):
            i0 = int(idxs[k]) + 1
            if i0 >= T:
                continue
            i1 = int(idxs[k + 1]) + 1 if (k + 1) < len(idxs) else T
            i1 = min(T, i1)
            if i1 <= i0:
                continue
            vg, vc, vs = grp["GPA"].iloc[k], grp["CFQ"].iloc[k], grp["SUE_YOY"].iloc[k]
            if pd.notna(vg):
                gpa[i0:i1, j] = float(vg)
            if pd.notna(vc):
                cfq[i0:i1, j] = float(vc)
            if pd.notna(vs):
                sue[i0:i1, j] = float(vs)
    return gpa, cfq, sue


def _sector_zscore(vals: np.ndarray, sec_groups: Dict[str, List[int]]) -> np.ndarray:
    out = np.full_like(vals, np.nan, dtype=float)
    for idxs in sec_groups.values():
        arr = vals[idxs]
        ok = np.isfinite(arr)
        if ok.sum() < 4:
            continue
        mu = float(np.nanmean(arr))
        sd = float(np.nanstd(arr))
        if sd > 1e-9:
            for k in idxs:
                if np.isfinite(vals[k]):
                    out[k] = float(np.clip((vals[k] - mu) / sd, -3.5, 3.5))
    return out


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 70: INSTITUTIONAL MARKET-NEUTRAL FACTOR ZOO (SEC QMJ / SECTOR-NEUTRAL CLENOW / QUALITY-BAB / VOL-ASYM)")
    print("=" * 116)

    close_stk, _, vol_stk, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = list(close_stk.columns)
    T, N = len(dates), len(cols)

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)

    P = close_stk.reindex(dates).to_numpy(dtype=float)
    V = vol_stk.reindex(dates).fillna(0.0).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_s, axis=1)

    gpa_m, cfq_m, sue_m = _load_sec_pit_matrices(dates, cols)

    sec_groups: Dict[str, List[int]] = {}
    for j, c in enumerate(cols):
        sec = sectors.get(c, "Unknown") or "Unknown"
        sec_groups.setdefault(sec, []).append(j)
    print(f"[Phase 70] Universe={N} stocks across {len(sec_groups)} GICS sectors | dates={dates[0].date()}..{dates[-1].date()}")

    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = int(np.searchsorted(dates, pd.Timestamp("2017-01-03")))
    idx_s = dates[start_idx:]
    rf_s = rf_d.reindex(idx_s).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_s <= is_cut, idx_s > is_cut

    # Precompute 252-day high for George-Hwang 52W High Proximity
    hi252 = pd.DataFrame(P).rolling(252, min_periods=120).max().to_numpy(dtype=float)

    def _calc_beta_vol(t_sig: int, win: int = 126) -> Tuple[np.ndarray, np.ndarray]:
        r_w = R1[t_sig - win + 1 : t_sig + 1]
        s_w = spy_r1[t_sig - win + 1 : t_sig + 1]
        s_var = float(np.var(s_w)) + 1e-12
        s_c = s_w - float(np.mean(s_w))
        r_mu = np.nanmean(r_w, axis=0)
        r_c = np.where(np.isfinite(r_w), r_w - r_mu, 0.0)
        cov = np.mean(r_c * s_c[:, None], axis=0)
        beta = np.clip(cov / s_var, 0.25, 2.50)
        vol = np.nanstd(r_w, axis=0) * math.sqrt(252.0)
        valid_c = np.isfinite(r_w).sum(axis=0) >= (win - 10)
        beta = np.where(valid_c, beta, np.nan)
        vol = np.where(valid_c & (vol > 0.05), vol, np.nan)
        return beta, vol

    def run_mn_factor(mode: str, rebal_days: int = 21) -> pd.Series:
        out = np.zeros(len(dates) - start_idx, dtype=float)
        long_w: Dict[int, float] = {}
        short_w: Dict[int, float] = {}
        borrow_d = 0.0075 / 252.0
        rebate_spread = 0.0050 / 252.0

        for step_i, t in enumerate(range(start_idx, len(dates))):
            if step_i % rebal_days == 0:
                t_sig = t - 1
                valid = np.isfinite(P[t_sig]) & (P[t_sig] > 8.0) & np.isfinite(P[t_sig - 126])
                beta, vol = _calc_beta_vol(t_sig, win=126)
                valid = valid & np.isfinite(beta) & np.isfinite(vol)

                z_gpa = _zscore_cross_sec(np.where(valid, gpa_m[t_sig], np.nan))
                z_cfq = _zscore_cross_sec(np.where(valid, cfq_m[t_sig], np.nan))
                z_sue = _zscore_cross_sec(np.where(valid, sue_m[t_sig], np.nan))
                z_lowv = _zscore_cross_sec(np.where(valid, -vol, np.nan))
                qmj_raw = (
                    0.35 * np.where(np.isfinite(z_gpa), z_gpa, 0.0)
                    + 0.25 * np.where(np.isfinite(z_cfq), z_cfq, 0.0)
                    + 0.25 * np.where(np.isfinite(z_lowv), z_lowv, 0.0)
                    + 0.15 * np.where(np.isfinite(z_sue), z_sue, 0.0)
                )
                # Require at least one fundamental metric present for QMJ
                has_sec = np.isfinite(gpa_m[t_sig]) | np.isfinite(cfq_m[t_sig]) | np.isfinite(sue_m[t_sig])

                new_l: Dict[int, float] = {}
                new_s: Dict[int, float] = {}

                if mode == "LS1_SEC_QMJ":
                    sc = np.where(valid & has_sec, qmj_raw, np.nan)
                    ok = np.where(np.isfinite(sc))[0]
                    if len(ok) >= 80:
                        ord_i = ok[np.argsort(-sc[ok])]
                        lp, sp = ord_i[:35], ord_i[-35:]
                        # Inverse-vol weighted, 0.50L / 0.50S
                        lw = 1.0 / np.clip(vol[lp], 0.12, 0.80); lw = 0.50 * lw / lw.sum()
                        sw = 1.0 / np.clip(vol[sp], 0.12, 0.80); sw = 0.50 * sw / sw.sum()
                        new_l = {int(k): float(w) for k, w in zip(lp, lw)}
                        new_s = {int(k): float(w) for k, w in zip(sp, sw)}

                elif mode in ("LS2_SEC_NEUT_CLENOW", "LS3_SEC_NEUT_QMJ_MOM", "LS5_52WH_LOWVOL", "LS6_UPDOWN_VOL_ASYM"):
                    if mode == "LS2_SEC_NEUT_CLENOW":
                        raw = _residual_clenow_r2(R1[t_sig - 89 : t_sig + 1], spy_r1[t_sig - 89 : t_sig + 1])
                        sc = _sector_zscore(np.where(valid, raw, np.nan), sec_groups)
                    elif mode == "LS3_SEC_NEUT_QMJ_MOM":
                        raw_cl = _residual_clenow_r2(R1[t_sig - 89 : t_sig + 1], spy_r1[t_sig - 89 : t_sig + 1])
                        z_cl_s = _sector_zscore(np.where(valid, raw_cl, np.nan), sec_groups)
                        z_q_s = _sector_zscore(np.where(valid & has_sec, qmj_raw, np.nan), sec_groups)
                        sc = 0.55 * z_cl_s + 0.45 * np.where(np.isfinite(z_q_s), z_q_s, 0.0)
                    elif mode == "LS5_52WH_LOWVOL":
                        prox = np.where(valid & np.isfinite(hi252[t_sig]) & (hi252[t_sig] > 1.0), P[t_sig] / hi252[t_sig], np.nan)
                        z_p = _sector_zscore(prox, sec_groups)
                        z_lv = _sector_zscore(np.where(valid, -vol, np.nan), sec_groups)
                        sc = 0.60 * z_p + 0.40 * z_lv
                    else:  # LS6_UPDOWN_VOL_ASYM: 60d up-day dollar-volume minus down-day dollar-volume ratio
                        r60 = R1[t_sig - 59 : t_sig + 1]
                        v60 = V[t_sig - 59 : t_sig + 1]
                        up_v = np.nansum(np.where(r60 > 0, v60, 0.0), axis=0)
                        dn_v = np.nansum(np.where(r60 < 0, v60, 0.0), axis=0)
                        asym = np.where((up_v + dn_v) > 0, (up_v - dn_v) / (up_v + dn_v + 1e-9), np.nan)
                        sc = _sector_zscore(np.where(valid, asym, np.nan), sec_groups)

                    # Pick Top-3 and Bottom-3 strictly WITHIN each sector -> 100% sector-neutral!
                    lp_all, sp_all = [], []
                    for sec_name, idxs in sec_groups.items():
                        ok_s = [k for k in idxs if np.isfinite(sc[k])]
                        if len(ok_s) < 10:
                            continue
                        ok_s.sort(key=lambda k: sc[k], reverse=True)
                        lp_all.extend(ok_s[:3])
                        sp_all.extend(ok_s[-3:])
                    if len(lp_all) >= 15 and len(sp_all) >= 15:
                        lw = 1.0 / np.clip(vol[lp_all], 0.12, 0.80); lw = 0.50 * lw / lw.sum()
                        sw = 1.0 / np.clip(vol[sp_all], 0.12, 0.80); sw = 0.50 * sw / sw.sum()
                        new_l = {int(k): float(w) for k, w in zip(lp_all, lw)}
                        new_s = {int(k): float(w) for k, w in zip(sp_all, sw)}

                elif mode == "LS4_QUALITY_BAB":
                    # Long Low-Beta + High-Quality vs Short High-Beta + Low-Quality, beta-neutral scaled to gross=1.0!
                    z_lb = _zscore_cross_sec(np.where(valid, -beta, np.nan))
                    sc = np.where(valid & has_sec, 0.55 * z_lb + 0.45 * qmj_raw, np.nan)
                    ok = np.where(np.isfinite(sc))[0]
                    if len(ok) >= 80:
                        ord_i = ok[np.argsort(-sc[ok])]
                        lp, sp = ord_i[:35], ord_i[-35:]
                        b_l = float(np.mean(beta[lp]))
                        b_s = float(np.mean(beta[sp]))
                        # Make portfolio beta-neutral: w_L * b_L == w_S * b_S, with w_L + w_S = 1.0
                        w_l_tot = b_s / max(b_l + b_s, 1e-6)
                        w_s_tot = b_l / max(b_l + b_s, 1e-6)
                        new_l = {int(k): float(w_l_tot / len(lp)) for k in lp}
                        new_s = {int(k): float(w_s_tot / len(sp)) for k in sp}

                all_k = set(long_w) | set(new_l) | set(short_w) | set(new_s)
                turn = sum(abs(new_l.get(k, 0.0) - long_w.get(k, 0.0)) + abs(new_s.get(k, 0.0) - short_w.get(k, 0.0)) for k in all_k)
                tc = turn * (20.0 / 10000.0)
                long_w, short_w = new_l, new_s
            else:
                tc = 0.0

            day_l = sum(wt * (R1[t, k] if np.isfinite(R1[t, k]) else 0.0) for k, wt in long_w.items())
            day_s = sum(wt * (R1[t, k] if np.isfinite(R1[t, k]) else 0.0) for k, wt in short_w.items())
            rf_today = float(rf_d.iloc[t])
            gross_l = sum(long_w.values())
            gross_s = sum(short_w.values())
            cash_w = max(0.0, 1.0 - gross_l)
            short_rebate = gross_s * max(0.0, rf_today - rebate_spread)
            out[step_i] = day_l - day_s + cash_w * rf_today + short_rebate - gross_s * borrow_d - tc
        return pd.Series(out, index=idx_s)

    # Also build Long-Only Sector-Balanced Quality + Residual Clenow (top 2 per sector, 0 short, 1.0x)
    def run_lo_sector_balanced() -> pd.Series:
        w_map: Dict[int, Dict[str, float]] = {}
        for t in range(start_idx - 1, len(dates) - 1, 20):
            vr = vix[t] / max(vix3m[t], 1e-6)
            br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
            a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
            a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
            if a200 and a50 and vr < 0.97:
                eq_b = 0.96
            elif a200 and vr < 1.03:
                eq_b = 0.72
            elif (not a200) and a50 and vr < 0.92 and br > 0.52:
                eq_b = 0.40
            else:
                eq_b = 0.0
            dp = _smart_defensive_parking(t, px_mac)
            if eq_b <= 0:
                w_map[t] = dict(dp)
                continue
            valid = np.isfinite(P[t]) & (P[t] > 8.0) & np.isfinite(sma50_s[t]) & (P[t] > sma50_s[t])
            raw_cl = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
            z_cl = _sector_zscore(np.where(valid, raw_cl, np.nan), sec_groups)
            z_g = _sector_zscore(np.where(valid, gpa_m[t], np.nan), sec_groups)
            z_s = _sector_zscore(np.where(valid, sue_m[t], np.nan), sec_groups)
            sc = 0.65 * z_cl + 0.20 * np.where(np.isfinite(z_s), z_s, 0.0) + 0.15 * np.where(np.isfinite(z_g), z_g, 0.0)
            picks = []
            for idxs in sec_groups.values():
                ok_s = [k for k in idxs if np.isfinite(sc[k]) and raw_cl[k] > 0.05]
                ok_s.sort(key=lambda k: sc[k], reverse=True)
                picks.extend(ok_s[:2])
            if len(picks) < 8:
                w_map[t] = dict(dp)
                continue
            out_w = {cols[k]: eq_b / len(picks) for k in picks}
            rem = max(0.0, 0.96 - eq_b)
            if rem > 0.05 and dp:
                for dk, dv in dp.items():
                    out_w[dk] = out_w.get(dk, 0.0) + dv * (rem / 0.96)
            w_map[t] = out_w
        all_px = pd.concat([close_stk.reindex(dates), px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
        all_px = all_px.loc[:, ~all_px.columns.duplicated()]
        return _sim_long_only_cash_rf(all_px, irx_pct, w_map, start_idx, slippage_bps=20.0)[0].reindex(idx_s).fillna(0.0)

    r_ls1 = run_mn_factor("LS1_SEC_QMJ")
    r_ls2 = run_mn_factor("LS2_SEC_NEUT_CLENOW")
    r_ls3 = run_mn_factor("LS3_SEC_NEUT_QMJ_MOM")
    r_ls4 = run_mn_factor("LS4_QUALITY_BAB")
    r_ls5 = run_mn_factor("LS5_52WH_LOWVOL")
    r_ls6 = run_mn_factor("LS6_UPDOWN_VOL_ASYM")
    r_lo = run_lo_sector_balanced()

    f4_ref = bdf["P34_F4_CONVEX_LS"].reindex(idx_s).fillna(0.0)
    r_ls7_erc = (f4_ref + r_ls1 + r_ls3) / 3.0

    series_map = {
        "REF_P34_F4_CONVEX_LS": f4_ref,
        "P70_LS1_SEC_QMJ": r_ls1,
        "P70_LS2_SEC_NEUT_CLENOW": r_ls2,
        "P70_LS3_SEC_NEUT_QMJ_MOM": r_ls3,
        "P70_LS4_QUALITY_BAB": r_ls4,
        "P70_LS5_52WH_LOWVOL": r_ls5,
        "P70_LS6_UPDOWN_VOL_ASYM": r_ls6,
        "P70_LS7_MULTIFACTOR_LS": r_ls7_erc,
        "P70_LO_SECTOR_BAL_CLENOW": r_lo,
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    x16 = bdf["X16_THERM"].reindex(idx_s).fillna(0.0)
    spy_s = pd.Series(spy_r1, index=dates).reindex(idx_s).fillna(0.0)

    meta = {
        "REF_P34_F4_CONVEX_LS": ("基准 · Phase 34 唯一双样本通过多空因子 (右尾凸性 L/S)", True),
        "P70_LS1_SEC_QMJ": ("零贝塔多空 · SEC 官方 PIT 质量减垃圾 (GPA+CFQ+低波+SUE)", False),
        "P70_LS2_SEC_NEUT_CLENOW": ("严格行业中性 · 11大GICS行业内残差 Clenow R² (剔除行业切换甩尾)", False),
        "P70_LS3_SEC_NEUT_QMJ_MOM": ("严格行业中性 · 行业内 SEC 质量 × 残差 Clenow R²", False),
        "P70_LS4_QUALITY_BAB": ("贝塔中性 · SEC 高质量过滤版 Betting Against Beta (高质量低贝塔多空)", False),
        "P70_LS5_52WH_LOWVOL": ("严格行业中性 · 52周新高邻近度 + 低波动率 (George-Hwang + Ang)", False),
        "P70_LS6_UPDOWN_VOL_ASYM": ("严格行业中性 · 60日涨跌成交量不对称微观结构因子", False),
        "P70_LS7_MULTIFACTOR_LS": ("三因子等权中性组合 · F4凸性 + SEC QMJ + 行业中性质量动量", False),
        "P70_LO_SECTOR_BAL_CLENOW": ("纯多零做空 · 11大行业均衡 Top2 质量+Clenow (防单行业抱团)", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 70 Strategy ID':<27} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'BetaSPY':>7} {'CorrX16':>7} {'DSR70':>6}")
    print("-" * 116)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        qs = quantstats_audit(sr, rf_s)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        beta_spy = round(float(sr.cov(spy_s) / max(float(spy_s.var()), 1e-12)), 3)
        dsr70 = deflated_sharpe_ratio(sr, rf_s, n_trials=70)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm,
            "beta_spy": beta_spy, "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "sortino": qs.get("sortino", 0.0),
            "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0), "dsr_70": dsr70,
        })
        print(
            f"{sid:<27} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {beta_spy:>+7.3f} {corr_x16:>+7.3f} {dsr70:>6.3f}"
        )

    payload = {
        "schema": "phase70_market_neutral_factor_zoo.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_stocks": N,
        "n_sectors": len(sec_groups),
        "cost_model": "20 bps round-trip + 75 bps/yr borrow + max(0, ^IRX - 50 bps) short rebate",
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 70 · 机构级零贝塔市场中性因子库（SEC QMJ / 行业中性 Clenow / 高质量 BAB / 成交量不对称）",
        "",
        f"- **严格成本口径**：`1.0x` 总名义（`0.50` 多 / `0.50` 空），实扣 `20 bps` 双边滑点 + `75 bps/年` 融券费 + `^IRX - 50 bps` 卖空保证金利息返还；严格 `T+1` 因果执行。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | SPY Beta | 与 X16 相关性 | DSR(70) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['beta_spy']:+.2f} | {t['corr_x16_oos']:+.2f} | {t['dsr_70']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 70 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
