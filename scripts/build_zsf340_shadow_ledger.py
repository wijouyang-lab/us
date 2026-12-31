#!/usr/bin/env python3
"""Phase 349 (Mine 194): Read-Only Live 2026 Shadow Ledger & Holdings Builder for ZSF-340 / V7_HYBRID_SECTOR!
100% READ-ONLY RESEARCH SHADOW LEDGER — NEVER touches frozen live X16_THERM, broker_executor.py, or production CSVs.

Exports `dashboard/data/zsf340_live_shadow_ledger.json` with:
  - Live `2026-12-29` Top-15 `V7_HYBRID_SECTOR` holdings + exact GICS Sector allocation breakdown (verifying <= 35% cap!)
  - Live 2026 YTD daily/monthly performance for `ZSF340_ALL_SEMI_PURE`, `ZSF340_TRAD_HRP_PURE`,
    `ZSF340_ALL_SEMI_3X`, `CASH_ALL_SEMI_V7`, `GLB5_V7_BARBELL`, `V7_HYBRID_DUAL_AB`, and `SPY`.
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
from scripts.build_investment_schools_arena import _build_pit_matrix
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase25_full_permission_150 import IS_END


def _zs(a: np.ndarray) -> np.ndarray:
    ok = np.isfinite(a)
    if ok.sum() < 5:
        return np.zeros_like(a)
    med = np.nanmedian(a[ok])
    mad = np.nanmedian(np.abs(a[ok] - med)) * 1.4826
    sd = mad if (np.isfinite(mad) and mad > 1e-6) else np.nanstd(a[ok])
    return np.nan_to_num(np.clip((a - med) / max(sd, 1e-6), -3.5, 3.5), nan=0.0)


def _zs_sector(a: np.ndarray, ok: np.ndarray, sec_ids: np.ndarray, n_sec: int) -> np.ndarray:
    out = np.zeros_like(a, dtype=float)
    for sid in range(n_sec):
        m = ok & (sec_ids == sid) & np.isfinite(a)
        if m.sum() >= 5:
            vals = a[m]
            med = np.nanmedian(vals)
            mad = np.nanmedian(np.abs(vals - med)) * 1.4826
            sd = mad if (np.isfinite(mad) and mad > 1e-6) else np.nanstd(vals)
            out[m] = np.clip((vals - med) / max(sd, 1e-6), -3.5, 3.5)
    return out


def main() -> int:
    t0 = time.time()
    panel_c, panel_o, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    idx_s = dates[dates >= pd.Timestamp("2017-01-01")]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(2.5) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_s).fillna(0.0)
    is_m = idx_s <= pd.Timestamp(IS_END)
    hdg = pd.read_csv(SCRATCH / "phase161_rsp_spy_tr.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    r_spy_full = hdg["SPY"].pct_change().fillna(0.0)
    r_spy = r_spy_full.reindex(idx_s).fillna(0.0)

    # 1. Compute live latest-session Top-15 V7_HYBRID_SECTOR holdings + exact GICS sector weights
    C_df = panel_c.reindex(dates).ffill()
    O_df = panel_o.reindex(dates).fillna(C_df)
    cols = [str(c).upper().replace(".", "-") for c in C_df.columns]
    C_df.columns = O_df.columns = cols
    col_idx = {c: j for j, c in enumerate(cols)}
    P, O = C_df.to_numpy(dtype=float), O_df.to_numpy(dtype=float)
    T, N = P.shape
    R_raw = np.clip(C_df.pct_change().to_numpy(dtype=float), -0.50, 0.50)
    R_df = pd.DataFrame(R_raw, index=dates, columns=cols)
    rv63 = (R_df.rolling(63, min_periods=35).std() * math.sqrt(252.0)).to_numpy(dtype=float)
    semiv63 = np.sqrt(pd.DataFrame(np.minimum(np.nan_to_num(R_raw, nan=0.0), 0.0) ** 2, index=dates).rolling(63, min_periods=35).mean().to_numpy(dtype=float) * 252.0)

    sp_df = pd.read_csv(ROOT / "sp500_constituents.csv")
    sp_df["Ticker"] = sp_df["Ticker"].astype(str).str.upper().str.replace(".", "-", regex=False)
    add_map = {row["Ticker"]: pd.to_datetime(row["Date_Added"], errors="coerce").toordinal() for _, row in sp_df.iterrows() if pd.notna(pd.to_datetime(row.get("Date_Added"), errors="coerce"))}
    sec_map = {row["Ticker"]: str(row.get("Sector", "Unknown")).strip() for _, row in sp_df.iterrows()}
    uniq_secs = sorted(set(sec_map.values()) | {"Unknown"})
    sec_to_id = {s: i for i, s in enumerate(uniq_secs)}
    sec_ids = np.array([sec_to_id.get(sec_map.get(c, "Unknown"), sec_to_id["Unknown"]) for c in cols], dtype=int)
    n_sec = len(uniq_secs)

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
    id_eps_arr = id_r - beta126 * pd.DataFrame(id_r, index=dates).mean(axis=1).to_numpy(dtype=float)[:, None]

    ev_df = pd.read_csv(SCRATCH / "phase68_sec_pit_events.csv")
    earn_ev = ev_df[ev_df["EventType"].astype(str).str.upper().str.contains("EARN")]
    em = np.zeros((T, N), dtype=bool)
    for tk, dt_s in zip(earn_ev["Ticker"], earn_ev["FiledDate"]):
        tku = str(tk).upper().replace(".", "-")
        if tku in col_idx:
            dt_ts = pd.to_datetime(dt_s, errors="coerce")
            if pd.notna(dt_ts):
                pos = int(np.searchsorted(dates, dt_ts))
                em[max(0, pos - 3):min(T, pos + 4), col_idx[tku]] = True
    df_q = pd.DataFrame(np.where(em, np.nan, id_eps_arr), index=dates)
    q252 = (df_q.rolling(252, min_periods=105).mean() / df_q.rolling(252, min_periods=105).std().clip(lower=1e-4)).to_numpy(dtype=float)
    q126 = (df_q.rolling(126, min_periods=52).mean() / df_q.rolling(126, min_periods=52).std().clip(lower=1e-4)).to_numpy(dtype=float)
    q63 = (df_q.rolling(63, min_periods=26).mean() / df_q.rolling(63, min_periods=26).std().clip(lower=1e-4)).to_numpy(dtype=float)
    p151 = _build_pit_matrix(SCRATCH / "phase151_sec_pit_rd_payout_dupont.csv", dates, cols, ["RD_To_Assets", "NetCash_To_Assets"])
    p153 = _build_pit_matrix(SCRATCH / "phase153_sec_pit_ev_orgcap_wc.csv", dates, cols, ["GP_To_SGA"])

    s_l = T - 1
    ok_l = valid_pit[s_l]
    c_l = np.where(ok_l)[0]
    br_l = 0.25*_zs(np.where(ok_l, p151["RD_To_Assets"][s_l], np.nan)) + 0.20*_zs(np.where(ok_l, p151["NetCash_To_Assets"][s_l], np.nan)) + 0.20*_zs(np.where(ok_l, resid_ir[s_l], np.nan)) + 0.15*_zs(np.where(ok_l, p153["GP_To_SGA"][s_l], np.nan)) + 0.08*_zs(np.where(ok_l, q252[s_l], np.nan)) + 0.07*_zs(np.where(ok_l, q126[s_l], np.nan)) + 0.05*_zs(np.where(ok_l, q63[s_l], np.nan))
    in_l = 0.25*_zs_sector(p151["RD_To_Assets"][s_l], ok_l, sec_ids, n_sec) + 0.20*_zs_sector(p151["NetCash_To_Assets"][s_l], ok_l, sec_ids, n_sec) + 0.20*_zs_sector(resid_ir[s_l], ok_l, sec_ids, n_sec) + 0.15*_zs_sector(p153["GP_To_SGA"][s_l], ok_l, sec_ids, n_sec) + 0.08*_zs_sector(q252[s_l], ok_l, sec_ids, n_sec) + 0.07*_zs_sector(q126[s_l], ok_l, sec_ids, n_sec) + 0.05*_zs_sector(q63[s_l], ok_l, sec_ids, n_sec)
    sc_l = 0.50 * br_l + 0.50 * in_l
    sel_l = np.array(list(c_l[np.argsort(sc_l[c_l])[::-1]])[:15], dtype=int)
    iv_l = (np.maximum(sc_l[sel_l] - np.min(sc_l[sel_l]) + 0.25, 0.10) ** 2) / np.clip(semiv63[s_l, sel_l], 0.10, 1.20)
    w_l = iv_l / iv_l.sum()
    for _ in range(20):
        w_l = np.minimum(w_l, 0.12)
        for sid in set(sec_ids[sel_l]):
            ms = (sec_ids[sel_l] == sid)
            if w_l[ms].sum() > 0.35:
                w_l[ms] *= (0.35 / w_l[ms].sum())
        w_l /= w_l.sum()

    live_v7 = []
    sec_breakdown = {}
    for i, j in enumerate(sel_l):
        sname = sec_map.get(cols[j], "Unknown")
        wpct = round(float(w_l[i]) * 100.0, 2)
        sec_breakdown[sname] = round(sec_breakdown.get(sname, 0.0) + wpct, 2)
        live_v7.append({"rank": i + 1, "ticker": cols[j], "sector": sname, "weight_pct": wpct, "score": round(float(sc_l[j]), 3), "close_usd": round(float(P[s_l, j]), 2)})

    # 2. Build 2026 Shadow Trackers for ZSF-340 Champions
    df306 = pd.read_csv(SCRATCH / "phase306_zsf306_pillars_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p336 = pd.read_csv(SCRATCH / "phase336_v7_hybrid_sector_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p293 = pd.read_csv(SCRATCH / "phase293_3tranche_overlap_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p295 = pd.read_csv(SCRATCH / "phase295_crisis_ivp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p272 = pd.read_csv(SCRATCH / "phase272_adr_purged_ml_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p204 = pd.read_csv(SCRATCH / "phase204_theme_etf_mc_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    x16_col = [c for c in p204.columns if "X16_THERM" in c.upper()][0]

    df340 = df306.copy(); df340["US_V4AB_ML4"] = p336["V7_AB_0B"]
    df340 = df340.rename(columns={"US_V4AB_ML4": "US_V7AB_PURE"})
    mw_all = {"US_V7AB_PURE": 0.22, "ADR_DUAL": 0.16, "QMJ_IDX": 0.16, "HAVEN_V7B": 0.26, "P96A_AW": 0.16, "E9_V2B": 0.12, "CRISIS_IVP": 0.12, "CR1_BTC": 0.10}
    mw_tr = {k: v + 0.02 for k, v in mw_all.items() if k != "CR1_BTC"}
    w_semi = fit_semi_erc(df340.loc[is_m], rf_s.loc[is_m], max_w=mw_all, shrink=0.0)
    w_hrp = fit_hrp(df340.drop(columns=["CR1_BTC"]).loc[is_m], max_w=mw_tr, method="ward")
    s_semi = (df340 * w_semi).sum(axis=1)
    s_hrp = (df340.drop(columns=["CR1_BTC"]) * w_hrp).sum(axis=1)
    s_semi3 = 3.0 * s_semi - 2.0 * (rf_s + 0.015 / 252.0)

    r_gld_tr = pd.Series(np.where(etf_close["GLD"].shift(1).reindex(idx_s) > etf_close["GLD"].rolling(126).mean().shift(1).reindex(idx_s), etf_close["GLD"].pct_change().reindex(idx_s).fillna(0.0), etf_close["SHY"].pct_change().reindex(idx_s).fillna(0.0)), index=idx_s)
    df_cash7 = pd.DataFrame({"US_V7_3T": p336["V7_3T_RAW"], "ADR_LO": p293["ADR_3TRANCHE_RAW"], "CRISIS_IVP": p295["CR1_RAW"], "GLD_TREND": r_gld_tr, "X16_FROZEN": p204[x16_col], "CR1_BTC_IBIT": p57["CR1_BTC_CLENOW_R2_SMOOTH"]}, index=idx_s)
    mw_ca = {c: 0.35 for c in df_cash7.columns}; mw_ca["CR1_BTC_IBIT"] = 0.15
    w_cash7 = fit_semi_erc(df_cash7.loc[is_m], rf_s.loc[is_m], max_w=mw_ca, shrink=0.0)
    s_cash7 = (df_cash7 * w_cash7).sum(axis=1)
    s_glb5 = 0.30 * p336["V7_AB_RAW"] + 0.20 * p272["BENCH_RAW"] + 0.50 * p295["CR1_RAW"]

    m26 = idx_s.year == 2026
    trackers = []
    for sid, label, ser in [
        ("ZSF340_ALL_SEMI_PURE_1X", "ZSF-340 Zero-ML SEMI-ERC (1.0x)", s_semi),
        ("ZSF340_TRAD_HRP_PURE_1X", "ZSF-340 0%-Crypto HRP_WARD (1.0x)", s_hrp),
        ("ZSF340_ALL_SEMI_PURE_3X", "ZSF-340 Zero-ML SEMI-ERC (3.0x IBKR)", s_semi3),
        ("CASH_ALL_SEMI_V7_1X", "Cash-Account All-Weather V7 (0M)", s_cash7),
        ("GLB5_V7_BARBELL_1X", "GLB5_V7 Global LO Barbell (0M)", s_glb5),
        ("V7_HYBRID_DUAL_AB_LO", "V7_HYBRID_SECTOR Strict-PIT US Eq (33.8% Tech)", p336["V7_AB_RAW"]),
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
        "schema": "zsf340_live_shadow_ledger.v1",
        "asof_date": str(dates[-1].date()),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "READ_ONLY_SHADOW_TRACKER_X16_THERM_100PCT_FROZEN",
        "live_v7_hybrid_sector_breakdown_pct": dict(sorted(sec_breakdown.items(), key=lambda kv: -kv[1])),
        "live_v7_hybrid_top15": live_v7,
        "weights_zsf340_all_semi_pure": {k: round(float(v), 4) for k, v in w_semi.items()},
        "weights_zsf340_trad_hrp_pure": {k: round(float(v), 4) for k, v in w_hrp.items()},
        "weights_cash_all_semi_v7": {k: round(float(v), 4) for k, v in w_cash7.items()},
        "shadow_trackers_2026": trackers,
    }
    out_p = ROOT / "dashboard" / "data" / "zsf340_live_shadow_ledger.json"
    out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[ZSF340 SHADOW LEDGER] Exported {out_p} in {time.time() - t0:.1f}s")
    print("  [LIVE V7_HYBRID GICS SECTOR BREAKDOWN]:", payload["live_v7_hybrid_sector_breakdown_pct"])
    print("  [LIVE V7_HYBRID TOP-15]:", ", ".join([f"{x['ticker']}({x['weight_pct']}%/{x['sector'][:4]})" for x in live_v7]))
    for tr in trackers:
        print(f"  {tr['id']:<26s} | 2026 YTD {tr['ytd_2026_return_pct']:+6.2f}% (SR {tr['ytd_2026_sharpe']:5.2f}, MDD {tr['ytd_2026_mdd_pct']:+6.2f}%) | 10Y SR {tr['full_10y_sharpe']:5.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
