#!/usr/bin/env python3
"""Phase 68 Research: Zero-Cost Official SEC EDGAR PIT Corporate Events Alpha
(8-K Item 2.02 True Earnings-Reaction PEAD, Forensic 8-K Red-Flag Veto, 424B5 Dilution & Form 144 Insider Sale Audit).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Uses official SEC EDGAR REST API (https://data.sec.gov/submissions/CIK{cik10}.json) with compliant
    User-Agent and strict <= 6.5 req/sec throttle (0.155s between calls).
  - Strict Point-in-Time (PIT) filingDate discipline:
      * Earnings-Reaction Surprise is measured across [f-1 -> f+1] and traded ONLY from f+2 onward (zero lookahead!).
      * Forensic 8-K red flags (1.02/2.05/2.06/3.01/4.01/4.02, NT 10-K/Q) and 424B5/Form 144 apply strictly after filingDate.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026), 20 bps round-trip friction (+75 bps borrow for L/S).
"""
from __future__ import annotations

import json
import math
import sys
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import requests

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase51_clenow_hyper_alpha import _clenow_slope_r2, _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
TICKERS_CACHE = DATA_DIR / "_sec_company_tickers_cache.json"
SEC_PIT_CSV = DATA_DIR / "sec_pit_fundamentals.csv"
EVENTS_CACHE = SCRATCH / "phase68_sec_pit_events.csv"
SERIES_CACHE = SCRATCH / "phase68_sec_event_series_cache.csv"
OUT_JSON = DATA_DIR / "phase68_sec_8k_pead_forensic.json"
REPORT_MD = ROOT / "docs" / "PHASE68_SEC_8K_PEAD_FORENSIC_REPORT.md"

HEADERS = {"User-Agent": "USQuantResearchDesk/2.0 (admin@usquantresearch.org)"}
REDFLAG_ITEMS = {"1.02", "2.05", "2.06", "3.01", "4.01", "4.02"}
_RATE_LOCK = threading.Lock()
_LAST_REQ_TS = 0.0
_SESSION = requests.Session()
_SESSION.headers.update(HEADERS)
_ADAPTER = requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=8)
_SESSION.mount("https://", _ADAPTER)


def _http_get_json(url: str, timeout: int = 18) -> Any:
    global _LAST_REQ_TS
    with _RATE_LOCK:
        now = time.monotonic()
        wait = 0.160 - (now - _LAST_REQ_TS)  # strict <= 6.25 req/sec global SEC rate limit
        if wait > 0:
            time.sleep(wait)
        _LAST_REQ_TS = time.monotonic()
    resp = _SESSION.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def _load_ticker_to_cik() -> Dict[str, str]:
    if TICKERS_CACHE.exists():
        raw = json.loads(TICKERS_CACHE.read_text(encoding="utf-8"))
    else:
        raw = _http_get_json("https://www.sec.gov/files/company_tickers.json")
        TICKERS_CACHE.write_text(json.dumps(raw), encoding="utf-8")
    out: Dict[str, str] = {}
    vals = raw.values() if isinstance(raw, dict) else raw
    for row in vals:
        tk = str(row.get("ticker", "")).upper().strip()
        cik = str(row.get("cik_str", "")).strip()
        if tk and cik:
            out[tk] = cik.zfill(10)
            out[tk.replace("-", ".")] = cik.zfill(10)
    return out


def _extract_events_from_block(ticker: str, blk: Dict[str, Any], rows: List[Tuple[str, str, str]]) -> None:
    forms = blk.get("form", [])
    dates = blk.get("filingDate", [])
    items_list = blk.get("items", [])
    n = min(len(forms), len(dates))
    for i in range(n):
        dt = str(dates[i])
        if dt < "2016-01-01" or dt > "2026-12-31":
            continue
        f = str(forms[i]).upper().strip()
        its_raw = items_list[i] if i < len(items_list) else ""
        if isinstance(its_raw, list):
            its = {str(x).strip() for x in its_raw}
        else:
            its = {x.strip() for x in str(its_raw).split(",") if x.strip()}

        if f in ("8-K", "8-K/A"):
            if "2.02" in its:
                rows.append((ticker, dt, "EARN_8K"))
            if its & REDFLAG_ITEMS:
                rows.append((ticker, dt, "REDFLAG_8K"))
            if "5.02" in its:
                rows.append((ticker, dt, "EXEC_502"))
        elif f in ("NT 10-K", "NT 10-Q", "NT 10-K/A", "NT 10-Q/A"):
            rows.append((ticker, dt, "REDFLAG_8K"))
        elif f in ("424B5", "S-3", "S-3ASR"):
            rows.append((ticker, dt, "DILUTION"))
        elif f == "144":
            rows.append((ticker, dt, "INSIDER_144"))
        elif f in ("SC 13D", "SC 13D/A"):
            rows.append((ticker, dt, "ACTIVIST_13D"))


def harvest_sec_events(tickers: List[str]) -> pd.DataFrame:
    if EVENTS_CACHE.exists():
        df_old = pd.read_csv(EVENTS_CACHE)
        if len(df_old) > 20000 and df_old["Ticker"].nunique() >= 350:
            print(f"[Phase 68] Using cached SEC PIT events: {len(df_old):,} events across {df_old['Ticker'].nunique()} tickers.")
            return df_old

    cik_map = _load_ticker_to_cik()
    rows: List[Tuple[str, str, str]] = []
    ok_cnt = 0
    err_cnt = 0
    t_start = time.time()
    print(f"[Phase 68] Harvesting 2016-2026 official SEC EDGAR PIT events for {len(tickers)} S&P 500 stocks (keep-alive, <=6.2 req/s)...", flush=True)

    def _fetch_one(tk: str) -> Tuple[bool, List[Tuple[str, str, str]]]:
        cik = cik_map.get(tk.upper()) or cik_map.get(tk.upper().replace(".", "-"))
        if not cik:
            return False, []
        local_rows: List[Tuple[str, str, str]] = []
        try:
            d = _http_get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", timeout=18)
            rec = d.get("filings", {}).get("recent", {})
            _extract_events_from_block(tk, rec, local_rows)
            rec_dates = rec.get("filingDate", [])
            min_rec = min(rec_dates) if rec_dates else "2099-01-01"
            if min_rec > "2016-06-01":
                for fmeta in d.get("filings", {}).get("files", [])[:1]:
                    f_to = str(fmeta.get("filingTo", ""))
                    f_from = str(fmeta.get("filingFrom", ""))
                    if f_to >= "2016-01-01" and f_from <= "2026-12-31":
                        fname = fmeta.get("name")
                        if fname:
                            old_blk = _http_get_json(f"https://data.sec.gov/submissions/{fname}", timeout=18)
                            _extract_events_from_block(tk, old_blk, local_rows)
            return True, local_rows
        except Exception:
            return False, local_rows

    done_cnt = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_fetch_one, tk) for tk in tickers]
        for fut in as_completed(futs):
            ok, lrows = fut.result()
            done_cnt += 1
            if ok:
                ok_cnt += 1
                rows.extend(lrows)
            else:
                err_cnt += 1
            if done_cnt % 50 == 0 or done_cnt == len(tickers):
                print(f"  ... {done_cnt}/{len(tickers)} | ok={ok_cnt} err={err_cnt} events={len(rows):,} ({time.time() - t_start:.1f}s)", flush=True)

    df = pd.DataFrame(rows, columns=["Ticker", "FiledDate", "EventType"]).drop_duplicates()
    df.to_csv(EVENTS_CACHE, index=False)
    print(f"[Phase 68] Harvested {len(df):,} official SEC PIT events across {df['Ticker'].nunique()} tickers -> {EVENTS_CACHE}", flush=True)
    return df


def build_event_matrices(
    ev_df: pd.DataFrame, dates: pd.DatetimeIndex, cols: List[str], P: np.ndarray, R1: np.ndarray
) -> Dict[str, np.ndarray]:
    """Build strictly causal daily PIT matrices (T x N) anchored strictly to FiledDate!"""
    T, N = len(dates), len(cols)
    col_idx = {c: j for j, c in enumerate(cols)}
    date_vals = dates.values  # datetime64[ns]

    # Precompute 20-day rolling volatility for vol-normalized earnings surprise
    vol20 = pd.DataFrame(R1).rolling(20, min_periods=10).std().to_numpy(dtype=float)

    pead_score = np.full((T, N), np.nan, dtype=float)   # Latest 8-K 2.02 surprise, active from f+2 .. f+42
    pead_fresh = np.zeros((T, N), dtype=float)          # 1.0 if filed within 2..25 trading days ago
    redflag_cnt = np.zeros((T, N), dtype=float)         # Count of REDFLAG_8K in trailing 63 trading days
    dilution_cnt = np.zeros((T, N), dtype=float)        # Count of 424B5/S-3 in trailing 63 trading days
    ins144_cnt = np.zeros((T, N), dtype=float)          # Count of Form 144 sales in trailing 63 trading days
    activist_flg = np.zeros((T, N), dtype=float)        # Activist 13D in trailing 63 trading days

    ev_df = ev_df.copy()
    ev_df["dt64"] = pd.to_datetime(ev_df["FiledDate"]).values

    for row in ev_df.itertuples(index=False):
        j = col_idx.get(row.Ticker)
        if j is None:
            continue
        f_idx = int(np.searchsorted(date_vals, row.dt64, side="left"))
        if f_idx >= T:
            continue
        et = row.EventType
        if et == "EARN_8K":
            # Measure earnings reaction strictly using [f-1 -> f+1], activate signal ONLY from f+2 onward!
            if f_idx >= 2 and (f_idx + 2) < T:
                p_pre = P[f_idx - 1, j]
                p_post = P[f_idx + 1, j]
                v_pre = vol20[f_idx - 1, j]
                if np.isfinite(p_pre) and np.isfinite(p_post) and p_pre > 1.0 and np.isfinite(v_pre) and v_pre > 0.003:
                    surp = (p_post / p_pre - 1.0) / (v_pre * math.sqrt(2.0))
                    surp = float(np.clip(surp, -6.0, 6.0))
                    end_i = min(T, f_idx + 45)
                    pead_score[f_idx + 2 : end_i, j] = surp
                    pead_fresh[f_idx + 2 : min(T, f_idx + 26), j] = 1.0
        elif et == "REDFLAG_8K":
            s0 = min(T, f_idx + 1)
            redflag_cnt[s0 : min(T, s0 + 63), j] += 1.0
        elif et == "DILUTION":
            s0 = min(T, f_idx + 1)
            dilution_cnt[s0 : min(T, s0 + 63), j] += 1.0
        elif et == "INSIDER_144":
            s0 = min(T, f_idx + 1)
            ins144_cnt[s0 : min(T, s0 + 63), j] += 1.0
        elif et == "ACTIVIST_13D":
            s0 = min(T, f_idx + 1)
            activist_flg[s0 : min(T, s0 + 63), j] = 1.0

    return {
        "pead_score": pead_score,
        "pead_fresh": pead_fresh,
        "redflag_cnt": redflag_cnt,
        "dilution_cnt": dilution_cnt,
        "ins144_cnt": ins144_cnt,
        "activist_flg": activist_flg,
    }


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


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 68: OFFICIAL SEC EDGAR PIT 8-K ITEM 2.02 TRUE PEAD + FORENSIC RED-FLAG / DILUTION / FORM 144 ALPHA")
    print("=" * 116)

    stock_close, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = list(stock_close.columns)

    ev_df = harvest_sec_events(cols)

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    P = stock_close.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_s, axis=1)

    ev_mats = build_event_matrices(ev_df, dates, cols, P, R1)
    gpa_m, cfq_m, sue_m = _load_sec_pit_matrices(dates, cols)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    start_idx = int(np.searchsorted(dates, pd.Timestamp("2017-01-03")))
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    is_cut = pd.Timestamp(IS_END)

    def run_variant(mode: str, rebal_days: int = 20, top_k: int = 15) -> pd.Series:
        w_map: Dict[int, Dict[str, float]] = {}
        for t in range(start_idx - 1, len(dates) - 1, rebal_days):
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

            w: Dict[str, float] = {}
            if eq_b > 0.05 and t >= 130:
                valid = (
                    np.isfinite(P[t]) & (P[t] > 5.0)
                    & np.isfinite(sma50_s[t]) & (P[t] > sma50_s[t])
                    & np.isfinite(P[t - 90]) & (P[t - 90] > 1.0)
                )
                r60 = R1[t - 59 : t + 1]
                vol60 = np.nanstd(r60, axis=0) * math.sqrt(252.0)
                vol60 = np.where(np.isfinite(vol60) & (vol60 > 0.05), vol60, np.nan)

                pead_t = ev_mats["pead_score"][t]
                fresh_t = ev_mats["pead_fresh"][t]
                rf_t = ev_mats["redflag_cnt"][t]
                dil_t = ev_mats["dilution_cnt"][t]
                i144_t = ev_mats["ins144_cnt"][t]

                if mode == "E1_PURE_8K_PEAD":
                    elig = valid & np.isfinite(vol60) & (fresh_t > 0.5) & np.isfinite(pead_t) & (pead_t > 0.5) & (rf_t == 0)
                    score = np.where(elig, pead_t, np.nan)
                else:
                    cl_idio = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
                    z_cl = _zscore_cross_sec(np.where(valid, cl_idio, np.nan))
                    z_pead = _zscore_cross_sec(np.where(valid & np.isfinite(pead_t), pead_t, np.nan))
                    z_sue = _zscore_cross_sec(np.where(valid, sue_m[t], np.nan))
                    z_gpa = _zscore_cross_sec(np.where(valid, gpa_m[t], np.nan))
                    z_cfq = _zscore_cross_sec(np.where(valid, cfq_m[t], np.nan))

                    clean_veto = (rf_t == 0) & (dil_t == 0)
                    ins_pen = np.where(i144_t >= 4.0, -0.35, 0.0)
                    if mode == "REF_CL2":
                        score = np.where(valid & np.isfinite(z_cl), z_cl, np.nan)
                    elif mode == "E2_FORENSIC_VETO_CL2":
                        score = np.where(valid & clean_veto & np.isfinite(z_cl), z_cl + ins_pen, np.nan)
                    elif mode == "E3_8K_PEAD_X_CLENOW_SEC":
                        comb = (
                            0.55 * z_cl
                            + 0.22 * np.where(np.isfinite(z_pead), z_pead, 0.0)
                            + 0.13 * np.where(np.isfinite(z_sue), z_sue, 0.0)
                            + 0.05 * np.where(np.isfinite(z_gpa), z_gpa, 0.0)
                            + 0.05 * np.where(np.isfinite(z_cfq), z_cfq, 0.0)
                            + ins_pen
                        )
                        score = np.where(valid & clean_veto & np.isfinite(z_cl), comb, np.nan)
                    elif mode == "E4_BIWEEKLY_PEAD_SEC_TOP12":
                        comb = (
                            0.52 * z_cl
                            + 0.25 * np.where(np.isfinite(z_pead), z_pead, 0.0)
                            + 0.13 * np.where(np.isfinite(z_sue), z_sue, 0.0)
                            + 0.10 * np.where(np.isfinite(z_gpa), z_gpa, 0.0)
                            + ins_pen
                        )
                        score = np.where(valid & clean_veto & np.isfinite(z_cl), comb, np.nan)
                    else:
                        score = np.where(valid & np.isfinite(z_cl), z_cl, np.nan)

                ok = np.where(np.isfinite(score) & np.isfinite(vol60))[0]
                if len(ok) >= 5:
                    picks = ok[np.argsort(-score[ok])[:top_k]]
                    iv = 1.0 / np.clip(vol60[picks], 0.12, 0.85)
                    iv = iv / iv.sum()
                    for idx_p, wt in zip(picks, iv):
                        w[cols[int(idx_p)]] = float(eq_b * wt)

            def_b = max(0.0, 0.96 - sum(w.values()))
            if def_b > 0.01:
                dp = _smart_defensive_parking(t, px_mac)
                for dk, dv in dp.items():
                    w[dk] = w.get(dk, 0.0) + dv * (def_b / 0.96)
            w_map[t] = w

        full_px = pd.concat([stock_close.reindex(dates), px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
        full_px = full_px.loc[:, ~full_px.columns.duplicated()]
        return _sim_long_only_cash_rf(full_px, irx_pct, w_map, start_idx, slippage_bps=20.0)[0]

    # E5: Zero-Beta Market-Neutral 8-K PEAD + Forensic Event L/S (20 bps + 75 bps borrow!)
    def run_event_ls() -> pd.Series:
        out = np.zeros(len(dates) - start_idx, dtype=float)
        long_w: Dict[int, float] = {}
        short_w: Dict[int, float] = {}
        borrow_d = 0.0075 / 252.0
        for step_i, t in enumerate(range(start_idx, len(dates))):
            if step_i % 10 == 0:
                t_sig = t - 1
                pead_t = ev_mats["pead_score"][t_sig]
                rf_t = ev_mats["redflag_cnt"][t_sig]
                dil_t = ev_mats["dilution_cnt"][t_sig]
                ok_l = np.where(np.isfinite(P[t_sig]) & (P[t_sig] > 5.0) & np.isfinite(pead_t) & (pead_t > 1.0) & (rf_t == 0) & (dil_t == 0))[0]
                ok_s = np.where(np.isfinite(P[t_sig]) & (P[t_sig] > 5.0) & ((np.isfinite(pead_t) & (pead_t < -1.0)) | (rf_t > 0) | (dil_t > 0)))[0]
                new_l, new_s = {}, {}
                if len(ok_l) >= 10 and len(ok_s) >= 10:
                    lp = ok_l[np.argsort(-pead_t[ok_l])[:20]]
                    s_sc = np.where(np.isfinite(pead_t), pead_t, 0.0) - 2.0 * rf_t - 1.5 * dil_t
                    sp = ok_s[np.argsort(s_sc[ok_s])[:20]]
                    new_l = {int(k): 0.50 / len(lp) for k in lp}
                    new_s = {int(k): 0.50 / len(sp) for k in sp}
                all_k = set(long_w) | set(new_l) | set(short_w) | set(new_s)
                turn = sum(abs(new_l.get(k, 0.0) - long_w.get(k, 0.0)) + abs(new_s.get(k, 0.0) - short_w.get(k, 0.0)) for k in all_k)
                tc = turn * (20.0 / 10000.0)
                long_w, short_w = new_l, new_s
            else:
                tc = 0.0
            day_l = sum(wt * (R1[t, k] if np.isfinite(R1[t, k]) else 0.0) for k, wt in long_w.items())
            day_s = sum(wt * (R1[t, k] if np.isfinite(R1[t, k]) else 0.0) for k, wt in short_w.items())
            rf_today = float(rf_d.iloc[t])
            gross_s = sum(short_w.values())
            out[step_i] = day_l - day_s + rf_today - gross_s * borrow_d - tc
        return pd.Series(out, index=dates[start_idx:])

    series_map = {
        "REF_SP500_CL2_NO_EVENTS": run_variant("REF_CL2", rebal_days=20, top_k=15),
        "P68_E1_PURE_8K_PEAD_10D": run_variant("E1_PURE_8K_PEAD", rebal_days=10, top_k=15),
        "P68_E2_FORENSIC_VETO_CL2": run_variant("E2_FORENSIC_VETO_CL2", rebal_days=20, top_k=15),
        "P68_E3_8K_PEAD_CLENOW_SEC": run_variant("E3_8K_PEAD_X_CLENOW_SEC", rebal_days=20, top_k=15),
        "P68_E4_BIWK_PEAD_SEC_TOP12": run_variant("E4_BIWEEKLY_PEAD_SEC_TOP12", rebal_days=10, top_k=12),
        "P68_E5_EVENT_FORENSIC_LS": run_event_ls(),
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    x16 = bdf["X16_THERM"].reindex(dates[start_idx:]).fillna(0.0)
    idx_s = dates[start_idx:]
    rf_s = rf_d.reindex(idx_s).ffill().fillna(0.03 / 252.0)
    is_m, oos_m = idx_s <= is_cut, idx_s > is_cut

    meta_zh = {
        "REF_SP500_CL2_NO_EVENTS": ("基准 · 标普500 残差Clenow R² (无8-K事件过滤)", True),
        "P68_E1_PURE_8K_PEAD_10D": ("纯官方 8-K Item 2.02 财报跳空漂移 (PEAD · 10日调仓)", False),
        "P68_E2_FORENSIC_VETO_CL2": ("法证排雷版 · 剔除 8-K 暴雷/424B5增发/Form144密集减持", False),
        "P68_E3_8K_PEAD_CLENOW_SEC": ("三核合流 · Clenow R² × 8-K真PEAD × SEC财报质量 + 法证排雷", False),
        "P68_E4_BIWK_PEAD_SEC_TOP12": ("双周高纯度 · Top12 8-K真PEAD × Clenow × SEC + 法证排雷", False),
        "P68_E5_EVENT_FORENSIC_LS": ("零贝塔多空 · 做多正PEAD清洁股 / 做空负PEAD+暴雷增发股", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 68 Strategy ID':<28} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7} {'DSR68':>6}")
    print("-" * 112)
    for sid, sr in series_map.items():
        sr = sr.reindex(idx_s).fillna(0.0)
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        r22 = sr.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr68 = deflated_sharpe_ratio(sr, rf_s, n_trials=68)
        nm_zh, is_bm = meta_zh[sid]
        tracks.append({
            "id": sid,
            "name_zh": nm_zh,
            "is_benchmark": is_bm,
            "corr_x16_oos": corr_x16,
            "is_2017_2021": si,
            "oos_2022_2026": so,
            "full_2017_2026": sf,
            "stress_2022_pct": b22,
            "dsr_68": dsr68,
        })
        print(
            f"{sid:<28} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {corr_x16:>7.3f} {dsr68:>6.3f}"
        )

    ev_counts = ev_df["EventType"].value_counts().to_dict()
    payload = {
        "schema": "phase68_sec_8k_pead_forensic.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_tickers_covered": int(ev_df["Ticker"].nunique()),
        "n_total_events": int(len(ev_df)),
        "event_breakdown": {str(k): int(v) for k, v in ev_counts.items()},
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 68 · SEC EDGAR 官方 PIT 8-K 真 PEAD 与法证排雷（增发/暴雷/Form 144）实证",
        "",
        f"- **官方数据覆盖**：直连 `data.sec.gov/submissions`，覆盖 **{payload['n_tickers_covered']}** 只标普 500 成分股，共抓取 **{payload['n_total_events']:,}** 条 2016–2026 严格按 `FiledDate` 锚定的官方事件（`8-K 2.02` 财报日、`1.02/2.05/2.06/4.01/4.02` 法证暴雷、`424B5/S-3` 股权稀释、`Form 144` 高管计划减持）。",
        "- **绝对防前瞻纪律**：财报反应跳空取 `[f-1 → f+1]`，严格于 **`f+2` 日起** 才允许建仓，彻底隔绝财报日当天偷看。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 与 X16 相关性 | DSR(68) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['corr_x16_oos']:+.3f} | {t['dsr_68']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 68 saved -> {OUT_JSON} & {REPORT_MD} ({time.time() - t0:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
