#!/usr/bin/env python3
"""Phase 321 (Mine 166): Read-Only Shadow Ledger & Live 2026 Forward Telemetry Builder for ZSF-320 Champions!
100% READ-ONLY RESEARCH SHADOW LEDGER — NEVER touches frozen live X16_THERM, broker_executor.py, or production CSVs.

Exports `dashboard/data/zsf320_live_shadow_ledger.json` containing:
  - 2026 YTD daily NAV points & exact monthly return matrix (Jan..Dec 2026) for:
      1. ZSF291_ALL_SEMI_ERC (1.0x, Zero-Opt 10Y 2.10 / OOS 1.82)
      2. ZSF291_TRAD_HRP (0% Crypto, 1.0x, OOS 1.86 / 10Y 1.91)
      3. ZSF291_ALL_SEMI_ERC_3X (3.0x IBKR Portfolio Margin)
      4. CASH_ALL_SEMI (100% Cash-Account: 0 Short, 0 Opt, 0 Margin)
      5. GLB4_V5 (Global Long-Only Barbell: 30% V5 + 20% ADR + 50% CRISIS_IVP)
      6. V5_TRI_SEMIVOL (100% Long-Only Strict-PIT US Innovation+Tri-Intraday+SemiVol)
      7. SPY (S&P 500 Buy & Hold Benchmark)
  - Live `2026-12-29` target holdings & weights for V5_TRI_SEMIVOL (Top-15), ADR_DUAL (Top-20),
    HAVEN_V7B (4-Leg 63d IVP + ^SKEW/^VVIX gate), and CRISIS_V1_IVP!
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

from phase127b_aligned_new_schools import sim_aligned_stock_portfolio
from phase130_grand_sharpe2_quest import hedge_true_beta_1x
from phase136b_calendar_vrp_macro_cta import _m
from phase278_hrp_mdp_cvar_zsf import fit_hrp
from phase287_semicov_hrp_erc import fit_semi_erc
from scripts.build_investment_schools_arena import _build_pit_matrix
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase25_full_permission_150 import IS_END


def _zs(a: np.ndarray) -> np.ndarray:
    ok = np.isfinite(a)
    if ok.sum() < 12:
        return np.zeros_like(a)
    med = np.nanmedian(a[ok])
    mad = np.nanmedian(np.abs(a[ok] - med)) * 1.4826
    sd = mad if (np.isfinite(mad) and mad > 1e-6) else np.nanstd(a[ok])
    return np.nan_to_num(np.clip((a - med) / max(sd, 1e-6), -3.5, 3.5), nan=0.0)


def _bsc(r: pd.Series, rf: pd.Series, tv: float = 0.050, win: int = 63) -> pd.Series:
    rv = (r.rolling(win, min_periods=35).std() * math.sqrt(252.0)).shift(1).clip(lower=0.03)
    w = (tv / rv).clip(0.25, 1.0).fillna(1.0)
    return w * r + (1.0 - w) * rf


def _lever(r_base: pd.Series, rf: pd.Series, L: float, spread_ann: float = 0.015) -> pd.Series:
    return L * r_base - (L - 1.0) * (rf + spread_ann / 252.0)


def main() -> int:
    t0 = time.time()
    panel_c, panel_o, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    idx_s = dates[dates >= pd.Timestamp("2017-01-01")]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(2.5) / 100.0) / 252.0
    rf_arr = rf_d.to_numpy(dtype=float)
    rf_s = rf_d.reindex(idx_s).fillna(0.0)
    is_m = idx_s <= pd.Timestamp(IS_END)

    hdg = pd.read_csv(SCRATCH / "phase161_rsp_spy_tr.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    p127 = pd.read_csv(SCRATCH / "phase127_etf_credit_sector_global_tr.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    p201_px = pd.read_csv(SCRATCH / "phase201_theme_def_etfs.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    etf_all = pd.concat([hdg, etf_close.reindex(dates).ffill()[[c for c in etf_close.columns if c not in hdg.columns]], p127[[c for c in p127.columns if c not in hdg.columns and c not in etf_close.columns]], p201_px[[c for c in p201_px.columns if c not in hdg.columns and c not in etf_close.columns and c not in p127.columns]]], axis=1)
    r_rsp_full = hdg["RSP"].pct_change().fillna(0.0)
    r_spy_full = hdg["SPY"].pct_change().fillna(0.0)
    r_spy = r_spy_full.reindex(idx_s).fillna(0.0)

    # 1. V5_TRI_SEMIVOL (Strict PIT age >= 730) + Live Top-15
    C_df = panel_c.reindex(dates).ffill()
    O_df = panel_o.reindex(dates).fillna(C_df)
    cols = [str(c).upper().replace(".", "-") for c in C_df.columns]
    C_df.columns = O_df.columns = cols
    P, O = C_df.to_numpy(dtype=float), O_df.to_numpy(dtype=float)
    T, N = P.shape
    R_raw = np.clip(C_df.pct_change().to_numpy(dtype=float), -0.50, 0.50)
    R_df = pd.DataFrame(R_raw, index=dates, columns=cols)
    rv63 = (R_df.rolling(63, min_periods=35).std() * math.sqrt(252.0)).to_numpy(dtype=float)
    semiv63 = np.sqrt(pd.DataFrame(np.minimum(np.nan_to_num(R_raw, nan=0.0), 0.0) ** 2, index=dates).rolling(63, min_periods=35).mean().to_numpy(dtype=float) * 252.0)

    sp_df = pd.read_csv(ROOT / "sp500_constituents.csv")
    sp_df["Ticker"] = sp_df["Ticker"].astype(str).str.upper().str.replace(".", "-", regex=False)
    add_map = {row["Ticker"]: pd.to_datetime(row["Date_Added"], errors="coerce").toordinal() for _, row in sp_df.iterrows() if pd.notna(pd.to_datetime(row.get("Date_Added"), errors="coerce"))}
    date_ord = np.array([d.toordinal() for d in dates], dtype=int)
    pit_2y = np.ones((T, N), dtype=bool)
    for j, c in enumerate(cols):
        if c in add_map:
            pit_2y[:, j] = (date_ord - add_map[c]) >= 730
    valid_pit = np.isfinite(P) & (P >= 5.0) & np.isfinite(rv63) & (rv63 > 0.08) & pit_2y

    beta126 = R_df.rolling(126, min_periods=80).cov(r_spy_full).div(r_spy_full.rolling(126, min_periods=80).var().replace(0.0, np.nan), axis=0).clip(-0.5, 3.0).to_numpy(dtype=float)
    eps_df = pd.DataFrame(R_raw - beta126 * r_spy_full.to_numpy(dtype=float)[:, None], index=dates, columns=cols)
    resid_ir = (eps_df.rolling(126, min_periods=80).mean() / eps_df.rolling(126, min_periods=80).std().clip(lower=1e-4)).to_numpy(dtype=float)
    id_r = np.clip((P / np.where(O > 0, O, np.nan)) - 1.0, -0.25, 0.25)
    id_eps = pd.DataFrame(id_r - beta126 * pd.DataFrame(id_r, index=dates).mean(axis=1).to_numpy(dtype=float)[:, None], index=dates)
    id252 = (id_eps.rolling(252, min_periods=160).mean() / id_eps.rolling(252, min_periods=160).std().clip(lower=1e-4)).to_numpy(dtype=float)
    id126 = (id_eps.rolling(126, min_periods=80).mean() / id_eps.rolling(126, min_periods=80).std().clip(lower=1e-4)).to_numpy(dtype=float)
    id63 = (id_eps.rolling(63, min_periods=40).mean() / id_eps.rolling(63, min_periods=40).std().clip(lower=1e-4)).to_numpy(dtype=float)
    p151 = _build_pit_matrix(SCRATCH / "phase151_sec_pit_rd_payout_dupont.csv", dates, cols, ["RD_To_Assets", "NetCash_To_Assets"])
    p153 = _build_pit_matrix(SCRATCH / "phase153_sec_pit_ev_orgcap_wc.csv", dates, cols, ["GP_To_SGA"])

    def v5_sc(s, ok):
        return (
            0.25 * _zs(np.where(ok, p151["RD_To_Assets"][s], np.nan))
            + 0.20 * _zs(np.where(ok, p151["NetCash_To_Assets"][s], np.nan))
            + 0.20 * _zs(np.where(ok, resid_ir[s], np.nan))
            + 0.15 * _zs(np.where(ok, p153["GP_To_SGA"][s], np.nan))
            + 0.08 * _zs(np.where(ok, id252[s], np.nan))
            + 0.07 * _zs(np.where(ok, id126[s], np.nan))
            + 0.05 * _zs(np.where(ok, id63[s], np.nan))
        )

    rm_q = np.zeros(T, dtype=bool)
    for t in range(265, T):
        if dates[t].month != dates[t - 1].month and dates[t].month in (1, 4, 7, 10):
            rm_q[t] = True
    W = np.zeros((T, N), dtype=float); held = set()
    for t in range(265, T):
        if not rm_q[t]: continue
        s = t - 1; ok = valid_pit[s]; cand = np.where(ok)[0]
        if len(cand) < 15: continue
        sc = v5_sc(s, ok)
        rk = list(cand[np.argsort(sc[cand])[::-1]])
        rp = {int(j): r for r, j in enumerate(rk)}
        sel = [j for j in held if j in rp and rp[j] < 30]
        for j in rk:
            if len(sel) >= 15: break
            if int(j) not in sel: sel.append(int(j))
        held = set(sel); sa = np.array(sel, dtype=int)
        sc_s = sc[sa]
        iv = (np.maximum(sc_s - np.min(sc_s) + 0.25, 0.10) ** 2) / np.clip(semiv63[s, sa], 0.10, 1.20)
        w_v = iv / iv.sum()
        for _ in range(12):
            if not (w_v > 0.12).any(): break
            w_v = np.minimum(w_v, 0.12); w_v /= w_v.sum()
        W[t, sa] = w_v
    v5_raw_f = sim_aligned_stock_portfolio(P, O, W, rm_q, rf_arr, dates, tc_bps=20.0)
    v5_raw = v5_raw_f.reindex(idx_s).fillna(0.0)
    v5_0b = _bsc(hedge_true_beta_1x(v5_raw_f, r_rsp_full, rf_d, dates, tc_bps=20.0, borrow_ann=0.0075).reindex(idx_s).fillna(0.0), rf_s)

    # Live Top-15 V5_TRI_SEMIVOL on last trading session
    s_l = T - 1; ok_l = valid_pit[s_l]; c_l = np.where(ok_l)[0]
    sc_l = v5_sc(s_l, ok_l)
    sel_l = list(c_l[np.argsort(sc_l[c_l])[::-1]])[:15]
    iv_l = (np.maximum(sc_l[sel_l] - np.min(sc_l[sel_l]) + 0.25, 0.10) ** 2) / np.clip(semiv63[s_l, sel_l], 0.10, 1.20)
    w_l = iv_l / iv_l.sum()
    for _ in range(12):
        if not (w_l > 0.12).any(): break
        w_l = np.minimum(w_l, 0.12); w_l /= w_l.sum()
    live_v5 = [{"rank": i + 1, "ticker": cols[j], "weight_pct": round(float(w_l[i]) * 100.0, 2), "score": round(float(sc_l[j]), 3), "close_usd": round(float(P[s_l, j]), 2)} for i, j in enumerate(sel_l)]

    # 2. Load Remaining Pillars & Assemble 6 Flagship Shadow Trackers
    p222 = pd.read_csv(SCRATCH / "phase222_options_skew_etfs.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    p174 = pd.read_csv(SCRATCH / "phase174_sovereign_fx_vrp_v5_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p253 = pd.read_csv(SCRATCH / "phase253_purged_wf_ml_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p272 = pd.read_csv(SCRATCH / "phase272_adr_purged_ml_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p293 = pd.read_csv(SCRATCH / "phase293_3tranche_overlap_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p295 = pd.read_csv(SCRATCH / "phase295_crisis_ivp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p96 = pd.read_csv(SCRATCH / "phase96_options_vrp_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p201 = pd.read_csv(SCRATCH / "phase201_theme_def_etf_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p204 = pd.read_csv(SCRATCH / "phase204_theme_etf_mc_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)

    skew_s = p222["^SKEW"].shift(1).reindex(idx_s).fillna(130.0)
    vvix_s = p222["^VVIX"].shift(1).reindex(idx_s).fillna(95.0)
    w_sk_vvix = pd.Series(np.where((skew_s >= 125.0) & (vvix_s <= 120.0), 1.00, 0.65), index=idx_s).rolling(21, min_periods=1).mean().fillna(1.0)
    legs_n = pd.DataFrame({k: p174[k] for k in ["GLD_PUT_GVZ", "IEF_BIDIR_MOVE", "TLT_BIDIR_MOVE", "TIP_BIDIR_MOVE"]})
    iv_w = (1.0 / (legs_n.rolling(63, min_periods=35).std() * math.sqrt(252.0)).clip(lower=0.015)).shift(1)
    iv_w = iv_w.div(iv_w.sum(axis=1), axis=0).rolling(21, min_periods=1).mean().fillna(0.25)
    r_hv7b = w_sk_vvix * (iv_w * legs_n).sum(axis=1) + (1.0 - w_sk_vvix) * rf_s
    r_e9b = w_sk_vvix * p49["E9_MULTI_REGIME_VRP_PUT"] + (1.0 - w_sk_vvix) * rf_s
    crisis_col = [c for c in p201.columns if "CRISIS" in c.upper() and not c.endswith("_T")][0]
    r_crisis_ew_bsc = _bsc(p201[crisis_col], rf_s, tv=0.050)
    r_qmj = _bsc(hedge_true_beta_1x(0.5 * (etf_all["SPY"].pct_change().fillna(0.0) + etf_all["QQQ"].pct_change().fillna(0.0)), 0.5 * (etf_all["IWM"].pct_change().fillna(0.0) + etf_all["MDY"].pct_change().fillna(0.0)), rf_d, dates, tc_bps=20.0, borrow_ann=0.0075).reindex(idx_s).fillna(0.0), rf_s)

    df_zsf = pd.DataFrame({"US_V5_ML4": 0.50 * v5_0b + 0.50 * p253["ML4_50V3_50NONLIN_0B"], "ADR_DUAL": p272["BENCH_0B"], "QMJ_IDX": r_qmj, "HAVEN_V7B": r_hv7b, "P96A_AW": p96["P96A_1X_P95MM_80_E9VRP_20"], "E9_V2B": r_e9b, "CRISIS_LO": r_crisis_ew_bsc, "CR1_BTC": p57["CR1_BTC_CLENOW_R2_SMOOTH"]})
    mw_all = {"US_V5_ML4": 0.22, "ADR_DUAL": 0.16, "QMJ_IDX": 0.16, "HAVEN_V7B": 0.26, "P96A_AW": 0.16, "E9_V2B": 0.12, "CRISIS_LO": 0.12, "CR1_BTC": 0.10}
    mw_tr = {k: v + 0.02 for k, v in mw_all.items() if k != "CR1_BTC"}

    w_semi = fit_semi_erc(df_zsf.loc[is_m], rf_s.loc[is_m], max_w=mw_all, shrink=0.0)
    w_hrp = fit_hrp(df_zsf.drop(columns=["CR1_BTC"]).loc[is_m], max_w=mw_tr, method="ward")
    s_semi = (df_zsf * w_semi).sum(axis=1)
    s_hrp = (df_zsf.drop(columns=["CR1_BTC"]) * w_hrp).sum(axis=1)
    s_semi3 = _lever(s_semi, rf_s, 3.0, 0.015)
    s_glb4 = 0.30 * v5_raw + 0.20 * p272["BENCH_RAW"] + 0.50 * p295["CR1_RAW"]

    x16_col = [c for c in p204.columns if "X16_THERM" in c.upper()][0]
    r_gld_tr = pd.Series(np.where(etf_close["GLD"].shift(1).reindex(idx_s) > etf_close["GLD"].rolling(126).mean().shift(1).reindex(idx_s), etf_close["GLD"].pct_change().reindex(idx_s).fillna(0.0), etf_close["SHY"].pct_change().reindex(idx_s).fillna(0.0)), index=idx_s)
    df_cash = pd.DataFrame({"US_V4_LO": p293["V4_3TRANCHE_RAW"], "ADR_LO": p293["ADR_3TRANCHE_RAW"], "CRISIS_IVP": p295["CR1_RAW"], "GLD_TREND": r_gld_tr, "X16_FROZEN": p204[x16_col], "CR1_BTC_IBIT": p57["CR1_BTC_CLENOW_R2_SMOOTH"]}, index=idx_s)
    mw_ca = {c: 0.35 for c in df_cash.columns}; mw_ca["CR1_BTC_IBIT"] = 0.15
    w_cash = fit_semi_erc(df_cash.loc[is_m], rf_s.loc[is_m], max_w=mw_ca, shrink=0.0)
    s_cash = (df_cash * w_cash).sum(axis=1)

    m26 = idx_s.year == 2026
    trackers = []
    for sid, label, ser in [
        ("ZSF_ALL_SEMI_ERC_1X", "ZSF All-Asset SEMI-ERC (1.0x 0-Opt)", s_semi),
        ("ZSF_TRAD_HRP_1X", "ZSF 0%-Crypto HRP_WARD (1.0x 0-Opt)", s_hrp),
        ("ZSF_ALL_SEMI_ERC_3X", "ZSF All-Asset SEMI-ERC (3.0x IBKR)", s_semi3),
        ("CASH_ALL_SEMI_1X", "Cash-Account All-Weather (0Short/0Opt/0M)", s_cash),
        ("GLB4_V5_BARBELL_1X", "GLB4_V5 Global LO Barbell (0M)", s_glb4),
        ("V5_TRI_SEMIVOL_LO", "V5_TRI_SEMIVOL Strict-PIT US Equity (1.0x)", v5_raw),
        ("SPY_BENCHMARK", "SPY S&P 500 Buy & Hold", r_spy),
    ]:
        s26 = ser[m26]
        nav26 = (1.0 + s26).cumprod()
        ytd_ret = float(nav26.iloc[-1] - 1.0) * 100.0
        ytd_mdd = float((nav26 / nav26.cummax() - 1.0).min()) * 100.0
        ytd_sr = _m(s26, rf_s[m26])["sharpe"]
        m10 = _m(ser, rf_s)
        # Monthly returns in 2026
        mo_map = {}
        for m in range(1, 13):
            sub = s26[s26.index.month == m]
            if len(sub) > 0:
                mo_map[f"2026-{m:02d}"] = round(float((1.0 + sub).prod() - 1.0) * 100.0, 2)
        # Weekly downsampled NAV points for compact JSON
        pts = [{"date": str(dt.date()), "pct": round(float(v - 1.0) * 100.0, 2)} for dt, v in list(nav26.items())[::5]]
        if pts[-1]["date"] != str(nav26.index[-1].date()):
            pts.append({"date": str(nav26.index[-1].date()), "pct": round(ytd_ret, 2)})
        trackers.append({
            "id": sid, "label": label,
            "ytd_2026_return_pct": round(ytd_ret, 2), "ytd_2026_sharpe": round(ytd_sr, 2), "ytd_2026_mdd_pct": round(ytd_mdd, 2),
            "full_10y_sharpe": round(m10["sharpe"], 2), "full_10y_cagr_pct": round(m10["cagr"] * 100.0, 2), "full_10y_mdd_pct": round(m10["mdd"] * 100.0, 2),
            "monthly_2026_pct": mo_map, "nav_2026_points": pts,
        })

    # Live HAVEN_V7B 63d IVP leg weights
    iv_now = 1.0 / (legs_n.iloc[-63:].std() * math.sqrt(252.0)).clip(lower=0.015)
    iv_now = iv_now / iv_now.sum()
    # Live CRISIS_V1_IVP weights
    cr_now = {}
    cr_vols = {}
    for tk in ["BTAL", "GLD", "UUP"]:
        px = etf_all[tk]
        cr_vols[tk] = max(float(px.pct_change().iloc[-63:].std() * math.sqrt(252.0)), 0.03)
    inv_sum = sum(1.0 / v for v in cr_vols.values())
    for tk in ["BTAL", "GLD", "UUP"]:
        px = etf_all[tk]
        above = bool(px.iloc[-1] > px.rolling(126).mean().iloc[-1])
        cr_now[tk] = {"above_sma126": above, "target_weight_pct": round(((1.0 / cr_vols[tk]) / inv_sum) * 100.0, 2) if above else 0.0}
    cr_now["SHY_CASH"] = {"target_weight_pct": round(100.0 - sum(v["target_weight_pct"] for v in cr_now.values()), 2)}

    payload = {
        "schema": "zsf320_live_shadow_ledger.v1",
        "asof_date": str(dates[-1].date()),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "READ_ONLY_SHADOW_TRACKER_X16_THERM_100PCT_FROZEN",
        "live_vol_surface": {"cboe_skew": round(float(skew_s.iloc[-1]), 2), "cboe_vvix": round(float(vvix_s.iloc[-1]), 2), "staggered_21dte_gate": round(float(w_sk_vvix.iloc[-1]), 3)},
        "live_haven_v7b_ivp_weights_pct": {k: round(float(v) * 100.0, 2) for k, v in iv_now.items()},
        "live_crisis_v1_ivp": cr_now,
        "live_v5_tri_semivol_top15": live_v5,
        "weights_zsf_all_semi_erc": {k: round(float(v), 4) for k, v in w_semi.items()},
        "weights_zsf_trad_hrp": {k: round(float(v), 4) for k, v in w_hrp.items()},
        "weights_cash_all_semi": {k: round(float(v), 4) for k, v in w_cash.items()},
        "shadow_trackers_2026": trackers,
    }
    out_p = ROOT / "dashboard" / "data" / "zsf320_live_shadow_ledger.json"
    out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[ZSF320 SHADOW LEDGER] Exported {out_p} in {time.time() - t0:.1f}s")
    for tr in trackers:
        print(f"  {tr['id']:<24s} | 2026 YTD {tr['ytd_2026_return_pct']:+6.2f}% (SR {tr['ytd_2026_sharpe']:5.2f}, MDD {tr['ytd_2026_mdd_pct']:+6.2f}%) | 10Y SR {tr['full_10y_sharpe']:5.2f} ({tr['full_10y_cagr_pct']:+5.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
