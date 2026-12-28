#!/usr/bin/env python3
"""Phase 76 Research: Official SEC EDGAR XBRL PIT Accounting Anomalies x Clenow R^2
  1. Sloan (1996) Cash-Flow Accruals (ACC = (OCF - NetIncome) / Assets)
  2. Cooper-Gulen-Schill / Fama-French CMA Conservative Asset Growth (-YoY_AssetGrowth)
  3. Operating Margin Acceleration (Delta_OpMargin = OpMargin_t - OpMargin_{t-1yr}: true pricing power / AI operating leverage!)

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Uses official SEC XBRL companyfacts API with compliant User-Agent + HTTP Keep-Alive + <= 6.2 req/s throttle.
  - Strict Point-in-Time (FiledDate + 1 trading day) discipline, 20 bps round-trip friction, IS (2017-2021) vs OOS (2022-2026).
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
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase51_clenow_hyper_alpha import _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
TICKERS_CACHE = DATA_DIR / "_sec_company_tickers_cache.json"
PIT_CACHE = SCRATCH / "phase76_sec_accruals_cma_pit.csv"
SERIES_CACHE = SCRATCH / "phase76_accruals_cma_series_cache.csv"
OUT_JSON = DATA_DIR / "phase76_sec_accruals_cma_margin.json"
REPORT_MD = ROOT / "docs" / "PHASE76_SEC_ACCRUALS_CMA_MARGIN_REPORT.md"

HEADERS = {"User-Agent": "USQuantResearchDesk/2.0 (admin@usquantresearch.org)"}
_RATE_LOCK = threading.Lock()
_LAST_REQ_TS = 0.0
_SESSION = requests.Session()
_SESSION.headers.update(HEADERS)
_SESSION.mount("https://", requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=8))


def _http_get_json(url: str, timeout: int = 20) -> Any:
    global _LAST_REQ_TS
    with _RATE_LOCK:
        now = time.monotonic()
        wait = 0.160 - (now - _LAST_REQ_TS)
        if wait > 0:
            time.sleep(wait)
        _LAST_REQ_TS = time.monotonic()
    r = _SESSION.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _load_ticker_to_cik() -> Dict[str, str]:
    raw = json.loads(TICKERS_CACHE.read_text(encoding="utf-8"))
    out: Dict[str, str] = {}
    for row in (raw.values() if isinstance(raw, dict) else raw):
        tk = str(row.get("ticker", "")).upper().strip()
        cik = str(row.get("cik_str", "")).strip()
        if tk and cik:
            out[tk] = cik.zfill(10)
            out[tk.replace("-", ".")] = cik.zfill(10)
    return out


def _extract_flow(gaap: Dict[str, Any], tags: List[str]) -> Dict[str, Tuple[str, float]]:
    best: Dict[str, Tuple[str, float, int]] = {}
    for pri, tag in enumerate(tags):
        node = gaap.get(tag)
        if not node:
            continue
        for item in ((node.get("units") or {}).get("USD") or []):
            if str(item.get("form") or "") not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            filed, start, end, val = str(item.get("filed") or ""), str(item.get("start") or ""), str(item.get("end") or ""), item.get("val")
            if not (filed and start and end and val is not None) or filed < "2014-01-01":
                continue
            try:
                days = (pd.Timestamp(end) - pd.Timestamp(start)).days
            except Exception:
                continue
            if 330 <= days <= 390:
                ann = float(val)
            elif 70 <= days <= 115:
                ann = float(val) * 4.0
            else:
                continue
            prev = best.get(end)
            if prev is None or pri < prev[2] or (pri == prev[2] and filed < prev[0]):
                best[end] = (filed, ann, pri)
    return {k: (v[0], v[1]) for k, v in best.items()}


def _extract_instant(gaap: Dict[str, Any], tags: List[str]) -> Dict[str, Tuple[str, float]]:
    best: Dict[str, Tuple[str, float, int]] = {}
    for pri, tag in enumerate(tags):
        node = gaap.get(tag)
        if not node:
            continue
        for item in ((node.get("units") or {}).get("USD") or []):
            if str(item.get("form") or "") not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            filed, end, val = str(item.get("filed") or ""), str(item.get("end") or ""), item.get("val")
            if not (filed and end and val is not None) or filed < "2014-01-01" or float(val) <= 1e6:
                continue
            prev = best.get(end)
            if prev is None or pri < prev[2] or (pri == prev[2] and filed < prev[0]):
                best[end] = (filed, float(val), pri)
    return {k: (v[0], v[1]) for k, v in best.items()}


def harvest_accounting_pit(tickers: List[str]) -> pd.DataFrame:
    if PIT_CACHE.exists():
        old = pd.read_csv(PIT_CACHE)
        if len(old) > 5000 and old["Ticker"].nunique() >= 300:
            print(f"[Phase 76] Using cached SEC XBRL Accruals/CMA/OpMargin PIT data: {len(old):,} rows across {old['Ticker'].nunique()} tickers.", flush=True)
            return old

    cik_map = _load_ticker_to_cik()
    rows: List[Tuple[str, str, float, float, float]] = []
    ok_cnt, err_cnt = 0, 0
    t_s = time.time()
    print(f"[Phase 76] Harvesting 2015-2026 SEC XBRL Accruals / AssetGrowth / OpMarginAccel for {len(tickers)} S&P 500 stocks (<=6.2 req/s)...", flush=True)

    def _fetch_one(tk: str) -> Tuple[bool, List[Tuple[str, str, float, float, float]]]:
        cik = cik_map.get(tk.upper()) or cik_map.get(tk.upper().replace(".", "-"))
        if not cik:
            return False, []
        try:
            d = _http_get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", timeout=22)
            gaap = (d.get("facts") or {}).get("us-gaap") or {}
            assets = _extract_instant(gaap, ["Assets"])
            ocf = _extract_flow(gaap, ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"])
            ni = _extract_flow(gaap, ["NetIncomeLoss", "ProfitLoss"])
            opinc = _extract_flow(gaap, ["OperatingIncomeLoss"])
            rev = _extract_flow(gaap, ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"])

            ends = sorted(set(assets.keys()) | set(rev.keys()))
            end_ts_list = [(pd.Timestamp(e), e) for e in ends]
            # Precompute OpMargin per end date
            opm_map: Dict[str, float] = {}
            for e in ends:
                if e in opinc and e in rev and abs(rev[e][1]) > 1e6:
                    opm_map[e] = float(np.clip(opinc[e][1] / rev[e][1], -0.8, 0.8))

            local: List[Tuple[str, str, float, float, float]] = []
            for idx_k, (ts_now, e_now) in enumerate(end_ts_list):
                filed_cands = [m[e_now][0] for m in (assets, ocf, ni, opinc, rev) if e_now in m]
                if not filed_cands:
                    continue
                filed = max(filed_cands)  # conservative: use latest filing date among components!
                if filed < "2016-01-01":
                    continue
                # 1) Sloan Cash Accrual Quality = (OCF - NI) / Assets (higher = cleaner cash earnings!)
                acc = np.nan
                if e_now in ocf and e_now in ni and e_now in assets and assets[e_now][1] > 1e6:
                    acc = float(np.clip((ocf[e_now][1] - ni[e_now][1]) / assets[e_now][1], -0.5, 0.5))

                # Find prior year end (~365d earlier) for CMA & Delta_OpMargin
                best_diff = 999
                e_prev = None
                for j in range(idx_k - 1, -1, -1):
                    dd = (ts_now - end_ts_list[j][0]).days
                    if 300 <= dd <= 430 and abs(dd - 365) < best_diff:
                        best_diff = abs(dd - 365)
                        e_prev = end_ts_list[j][1]
                    elif dd > 440:
                        break

                cma = np.nan
                if e_prev and e_now in assets and e_prev in assets and assets[e_prev][1] > 1e6:
                    ag = assets[e_now][1] / assets[e_prev][1] - 1.0
                    cma = float(np.clip(-ag, -1.5, 0.6))  # positive = conservative asset discipline!

                d_opm = np.nan
                if e_prev and e_now in opm_map and e_prev in opm_map:
                    d_opm = float(np.clip(opm_map[e_now] - opm_map[e_prev], -0.4, 0.4))

                if np.isfinite(acc) or np.isfinite(cma) or np.isfinite(d_opm):
                    local.append((tk, filed, acc, cma, d_opm))
            return True, local
        except Exception:
            return False, []

    done = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_fetch_one, tk) for tk in tickers]
        for fut in as_completed(futs):
            ok, lrows = fut.result()
            done += 1
            if ok:
                ok_cnt += 1
                rows.extend(lrows)
            else:
                err_cnt += 1
            if done % 50 == 0 or done == len(tickers):
                print(f"  ... {done}/{len(tickers)} | ok={ok_cnt} err={err_cnt} rows={len(rows):,} ({time.time() - t_s:.1f}s)", flush=True)

    df = pd.DataFrame(rows, columns=["Ticker", "FiledDate", "SloanAccrual", "CMA_NegAssetGr", "DeltaOpMargin"]).drop_duplicates(subset=["Ticker", "FiledDate"])
    df.to_csv(PIT_CACHE, index=False)
    print(f"[Phase 76] Saved {len(df):,} official SEC Accounting PIT rows across {df['Ticker'].nunique()} tickers -> {PIT_CACHE}", flush=True)
    return df


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 76: OFFICIAL SEC EDGAR XBRL PIT SLOAN ACCRUALS + FAMA-FRENCH CMA + OPERATING MARGIN ACCEL x CLENOW R^2")
    print("=" * 116)

    close_stk, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = list(close_stk.columns)
    T, N = len(dates), len(cols)

    pit_df = harvest_accounting_pit(cols)

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    P = close_stk.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_s, axis=1)

    acc_m = np.full((T, N), np.nan)
    cma_m = np.full((T, N), np.nan)
    opm_m = np.full((T, N), np.nan)
    col_idx = {c: j for j, c in enumerate(cols)}
    date_vals = dates.values

    pit_df = pit_df.copy()
    pit_df["dt"] = pd.to_datetime(pit_df["FiledDate"])
    pit_df = pit_df.sort_values("dt")
    for tk, grp in pit_df.groupby("Ticker"):
        j = col_idx.get(str(tk))
        if j is None:
            continue
        idxs = np.searchsorted(date_vals, grp["dt"].values, side="left")
        for k in range(len(idxs)):
            i0 = int(idxs[k]) + 1
            if i0 >= T:
                continue
            i1 = min(T, int(idxs[k + 1]) + 1) if (k + 1) < len(idxs) else T
            if i1 <= i0:
                continue
            va, vc, vo = grp["SloanAccrual"].iloc[k], grp["CMA_NegAssetGr"].iloc[k], grp["DeltaOpMargin"].iloc[k]
            if pd.notna(va):
                acc_m[i0:i1, j] = float(va)
            if pd.notna(vc):
                cma_m[i0:i1, j] = float(vc)
            if pd.notna(vo):
                opm_m[i0:i1, j] = float(vo)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    start_idx = int(np.searchsorted(dates, pd.Timestamp("2017-01-03")))
    idx_s = dates[start_idx:]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_s).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_s <= is_cut, idx_s > is_cut

    def run_variant(mode: str, top_k: int = 15) -> pd.Series:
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
            cl_id = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
            z_cl = _zscore_cross_sec(np.where(valid, cl_id, np.nan))
            z_acc = _zscore_cross_sec(np.where(valid, acc_m[t], np.nan))
            z_cma = _zscore_cross_sec(np.where(valid, cma_m[t], np.nan))
            z_opm = _zscore_cross_sec(np.where(valid, opm_m[t], np.nan))

            if mode == "REF_CL2":
                sc = np.where(valid & np.isfinite(z_cl), z_cl, np.nan)
            elif mode == "A1_CLENOW_X_SLOAN_ACC":
                sc = np.where(valid & np.isfinite(z_cl), 0.72 * z_cl + 0.28 * np.nan_to_num(z_acc, nan=0.0), np.nan)
            elif mode == "A2_CLENOW_X_CMA_DISCIPLINE":
                sc = np.where(valid & np.isfinite(z_cl), 0.72 * z_cl + 0.28 * np.nan_to_num(z_cma, nan=0.0), np.nan)
            elif mode == "A3_CLENOW_X_OPMARGIN_ACCEL":
                sc = np.where(valid & np.isfinite(z_cl), 0.70 * z_cl + 0.30 * np.nan_to_num(z_opm, nan=0.0), np.nan)
            elif mode == "A4_CLENOW_X_TRIPLE_ACCT":
                sc = np.where(valid & np.isfinite(z_cl), 0.58 * z_cl + 0.18 * np.nan_to_num(z_opm, nan=0.0) + 0.14 * np.nan_to_num(z_acc, nan=0.0) + 0.10 * np.nan_to_num(z_cma, nan=0.0), np.nan)
            elif mode == "A5_PURE_OPMARGIN_SLOAN_QUAL":
                has_q = np.isfinite(z_opm) | np.isfinite(z_acc)
                sc = np.where(valid & has_q, 0.50 * np.nan_to_num(z_opm, nan=0.0) + 0.30 * np.nan_to_num(z_acc, nan=0.0) + 0.20 * np.nan_to_num(z_cma, nan=0.0), np.nan)
            else:
                sc = np.where(valid & np.isfinite(z_cl), z_cl, np.nan)

            ok = np.where(np.isfinite(sc))[0]
            if len(ok) < 8:
                w_map[t] = dict(dp)
                continue
            picks = ok[np.argsort(-sc[ok])[:top_k]]
            out_w = {cols[int(i)]: eq_b / len(picks) for i in picks}
            rem = max(0.0, 0.96 - eq_b)
            if rem > 0.05 and dp:
                for dk, dv in dp.items():
                    out_w[dk] = out_w.get(dk, 0.0) + dv * (rem / 0.96)
            w_map[t] = out_w

        all_px = pd.concat([close_stk.reindex(dates), px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
        all_px = all_px.loc[:, ~all_px.columns.duplicated()]
        return _sim_long_only_cash_rf(all_px, irx_pct, w_map, start_idx, slippage_bps=20.0)[0].reindex(idx_s).fillna(0.0)

    series_map = {
        "REF_SP500_CL2_20BPS": run_variant("REF_CL2"),
        "P76_A1_CLENOW_X_SLOAN_ACC": run_variant("A1_CLENOW_X_SLOAN_ACC"),
        "P76_A2_CLENOW_X_CMA_ASSET": run_variant("A2_CLENOW_X_CMA_DISCIPLINE"),
        "P76_A3_CLENOW_X_OPMARGIN": run_variant("A3_CLENOW_X_OPMARGIN_ACCEL"),
        "P76_A4_CLENOW_TRIPLE_ACCT": run_variant("A4_CLENOW_X_TRIPLE_ACCT"),
        "P76_A5_PURE_OPM_SLOAN_CMA": run_variant("A5_PURE_OPMARGIN_SLOAN_QUAL"),
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    x16 = bdf["X16_THERM"].reindex(idx_s).fillna(0.0)
    meta = {
        "REF_SP500_CL2_20BPS": ("基准 · 标普500 残差 Clenow R² (无会计异象因子)", True),
        "P76_A1_CLENOW_X_SLOAN_ACC": ("动量×Sloan应计质量 · 72% Clenow + 28% (OCF-NI)/Assets", False),
        "P76_A2_CLENOW_X_CMA_ASSET": ("动量×法玛CMA资产克制 · 72% Clenow + 28% (-资产同比增速)", False),
        "P76_A3_CLENOW_X_OPMARGIN": ("动量×营业利润率扩张 · 70% Clenow + 30% ΔOpMargin (经营杠杆)", False),
        "P76_A4_CLENOW_TRIPLE_ACCT": ("三会计异象合体 · 58% Clenow + 18% ΔOpM + 14% Sloan + 10% CMA", False),
        "P76_A5_PURE_OPM_SLOAN_CMA": ("纯基本面会计组合 · 50% ΔOpM + 30% Sloan + 20% CMA (无动量)", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 76 Strategy ID':<29} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7} {'DSR76':>6}")
    print("-" * 112)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr76 = deflated_sharpe_ratio(sr, rf_s, n_trials=76)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm, "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "dsr_76": dsr76,
        })
        print(
            f"{sid:<29} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {corr_x16:>+7.3f} {dsr76:>6.3f}"
        )

    payload = {
        "schema": "phase76_sec_accruals_cma_margin.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_tickers_covered": int(pit_df["Ticker"].nunique()),
        "n_pit_rows": int(len(pit_df)),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 76 · SEC EDGAR XBRL PIT 三大经典会计异象（Sloan 应计 / 法玛 CMA / 营业利润率扩张）× Clenow R²",
        "",
        f"- **数据覆盖**：官方 `companyfacts` API，覆盖 **{payload['n_tickers_covered']}** 只标普 500（**{payload['n_pit_rows']:,}** 条严格 `FiledDate` 锚定记录）。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 与 X16 相关性 | DSR(76) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['corr_x16_oos']:+.2f} | {t['dsr_76']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 76 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
