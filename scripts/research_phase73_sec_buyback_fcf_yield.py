#!/usr/bin/env python3
"""Phase 73 Research: Official SEC EDGAR XBRL PIT Net Share Buyback Yield & Free Cash Flow Yield x Clenow R^2.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Pulls official SEC XBRL companyfacts (https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json)
    with compliant User-Agent + HTTP Keep-Alive + strict <= 6.2 req/sec global throttle.
  - Extracts strictly Point-in-Time (FiledDate-anchored!) Shareholder Yield metrics:
      1. BUYBACK_YOY : YoY Net Share Count Reduction = -(Shares_t / Shares_{t-1yr} - 1)  (positive = net buyback!)
      2. FCF_YIELD   : Trailing-4Q Free Cash Flow (OCF - CapEx) / PIT Market Cap (Price[filed] * Shares[filed])
      3. SH_YIELD    : Composite Shareholder Yield (z(BUYBACK_YOY) + z(FCF_YIELD))
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026), 20 bps round-trip friction.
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
from scripts.research_phase51_clenow_hyper_alpha import _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
TICKERS_CACHE = DATA_DIR / "_sec_company_tickers_cache.json"
BUYBACK_CACHE = SCRATCH / "phase73_sec_buyback_fcf_pit.csv"
SERIES_CACHE = SCRATCH / "phase73_buyback_fcf_series_cache.csv"
OUT_JSON = DATA_DIR / "phase73_sec_buyback_fcf_yield.json"
REPORT_MD = ROOT / "docs" / "PHASE73_SEC_BUYBACK_FCF_YIELD_REPORT.md"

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
        wait = 0.160 - (now - _LAST_REQ_TS)  # strict <= 6.25 req/sec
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


def _extract_quarterly_or_annual_flow(facts_gaap: Dict[str, Any], tags: List[str]) -> Dict[str, Tuple[str, float]]:
    """Return {end_date: (filed_date, annualized_flow)} using standalone ~90d or annual ~365d facts."""
    best: Dict[str, Tuple[str, float, int]] = {}  # end -> (filed, ann_val, priority)
    for pri, tag in enumerate(tags):
        node = facts_gaap.get(tag)
        if not node:
            continue
        usd = (node.get("units") or {}).get("USD") or []
        for item in usd:
            form = str(item.get("form") or "")
            if form not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            filed = str(item.get("filed") or "")
            start = str(item.get("start") or "")
            end = str(item.get("end") or "")
            val = item.get("val")
            if not (filed and start and end and val is not None) or filed < "2014-01-01":
                continue
            try:
                days = (pd.Timestamp(end) - pd.Timestamp(start)).days
            except Exception:
                continue
            if 330 <= days <= 390:
                ann_val = float(val)
            elif 70 <= days <= 115:
                ann_val = float(val) * 4.0
            else:
                continue
            prev = best.get(end)
            if prev is None or (pri < prev[2]) or (pri == prev[2] and filed < prev[0]):
                best[end] = (filed, ann_val, pri)
    return {k: (v[0], v[1]) for k, v in best.items()}


def _extract_shares(facts: Dict[str, Any]) -> List[Tuple[str, str, float]]:
    """Return sorted [(end_date, filed_date, shares)] from dei & us-gaap."""
    by_end: Dict[str, Tuple[str, float, int]] = {}
    sources = [
        ((facts.get("us-gaap") or {}), "WeightedAverageNumberOfDilutedSharesOutstanding", 0),
        ((facts.get("us-gaap") or {}), "CommonStockSharesOutstanding", 1),
        ((facts.get("dei") or {}), "EntityCommonStockSharesOutstanding", 2),
    ]
    for ns, tag, pri in sources:
        node = ns.get(tag)
        if not node:
            continue
        sh_list = (node.get("units") or {}).get("shares") or []
        for item in sh_list:
            form = str(item.get("form") or "")
            if form not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                continue
            filed = str(item.get("filed") or "")
            end = str(item.get("end") or "")
            val = item.get("val")
            if not (filed and end and val is not None) or filed < "2014-01-01":
                continue
            fval = float(val)
            if fval <= 1e5:
                continue
            prev = by_end.get(end)
            if prev is None or pri < prev[2] or (pri == prev[2] and filed < prev[0]):
                by_end[end] = (filed, fval, pri)
    rows = [(end, v[0], v[1]) for end, v in by_end.items()]
    rows.sort(key=lambda x: x[0])
    return rows


def harvest_buyback_fcf(tickers: List[str]) -> pd.DataFrame:
    if BUYBACK_CACHE.exists():
        old = pd.read_csv(BUYBACK_CACHE)
        if len(old) > 4000 and old["Ticker"].nunique() >= 300:
            print(f"[Phase 73] Using cached SEC XBRL Buyback/FCF PIT data: {len(old):,} rows across {old['Ticker'].nunique()} tickers.", flush=True)
            return old

    cik_map = _load_ticker_to_cik()
    rows: List[Tuple[str, str, float, float, float]] = []
    ok_cnt, err_cnt = 0, 0
    t_s = time.time()
    print(f"[Phase 73] Harvesting 2015-2026 SEC XBRL Buyback + FCF companyfacts for {len(tickers)} S&P 500 stocks (<=6.2 req/s)...", flush=True)

    def _fetch_one(tk: str) -> Tuple[bool, List[Tuple[str, str, float, float, float]]]:
        cik = cik_map.get(tk.upper()) or cik_map.get(tk.upper().replace(".", "-"))
        if not cik:
            return False, []
        try:
            d = _http_get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", timeout=22)
            facts = d.get("facts") or {}
            gaap = facts.get("us-gaap") or {}
            ocf = _extract_quarterly_or_annual_flow(gaap, ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"])
            capex = _extract_quarterly_or_annual_flow(gaap, ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"])
            sh_rows = _extract_shares(facts)
            if not sh_rows:
                return True, []
            # Build lookup for YoY share count reduction (end_date ~ 330..410 days prior)
            sh_ts = [(pd.Timestamp(e), f, v) for e, f, v in sh_rows]
            local: List[Tuple[str, str, float, float, float]] = []
            for idx_k, (end_ts, filed, sh_now) in enumerate(sh_ts):
                if filed < "2016-01-01":
                    continue
                buyback_yoy = np.nan
                # Find closest prior point ~365 days earlier
                best_diff = 999
                sh_prev = np.nan
                for j in range(idx_k - 1, -1, -1):
                    dd = (end_ts - sh_ts[j][0]).days
                    if 300 <= dd <= 430 and abs(dd - 365) < best_diff:
                        best_diff = abs(dd - 365)
                        sh_prev = sh_ts[j][2]
                    elif dd > 440:
                        break
                if np.isfinite(sh_prev) and sh_prev > 1e5:
                    # Clip extreme split artifacts (>40% jump or drop is almost always an unadjusted split)
                    chg = sh_now / sh_prev - 1.0
                    if -0.30 <= chg <= 0.45:
                        buyback_yoy = -chg  # positive = net share retirement!

                end_str = str(end_ts.date())
                fcf_ann = np.nan
                if end_str in ocf:
                    ocf_v = ocf[end_str][1]
                    cx_v = abs(capex[end_str][1]) if end_str in capex else 0.0
                    fcf_ann = ocf_v - cx_v
                local.append((tk, filed, buyback_yoy, fcf_ann, sh_now))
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

    df = pd.DataFrame(rows, columns=["Ticker", "FiledDate", "BuybackYoY", "FCF_Ann", "Shares"]).drop_duplicates(subset=["Ticker", "FiledDate"])
    df.to_csv(BUYBACK_CACHE, index=False)
    print(f"[Phase 73] Saved {len(df):,} official SEC Buyback/FCF PIT rows across {df['Ticker'].nunique()} tickers -> {BUYBACK_CACHE}", flush=True)
    return df


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 73: OFFICIAL SEC EDGAR XBRL PIT NET BUYBACK YIELD + FREE CASH FLOW YIELD x CLENOW R^2")
    print("=" * 116)

    close_stk, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = list(close_stk.columns)
    T, N = len(dates), len(cols)

    pit_df = harvest_buyback_fcf(cols)

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    P = close_stk.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_s, axis=1)

    # Build strictly causal PIT matrices (active strictly from FiledDate + 1 trading day!)
    bb_m = np.full((T, N), np.nan)
    fcf_y_m = np.full((T, N), np.nan)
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
            vb = grp["BuybackYoY"].iloc[k]
            vf = grp["FCF_Ann"].iloc[k]
            vs = grp["Shares"].iloc[k]
            if pd.notna(vb):
                bb_m[i0:i1, j] = float(vb)
            if pd.notna(vf) and pd.notna(vs) and float(vs) > 1e5:
                # PIT Market Cap = current live price P[t] * PIT reported Shares (so FCF Yield updates causally!)
                p_slice = P[i0:i1, j]
                mcap = p_slice * float(vs)
                fy = np.where(np.isfinite(mcap) & (mcap > 1e8), float(vf) / mcap, np.nan)
                fcf_y_m[i0:i1, j] = np.clip(fy, -0.35, 0.35)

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
            z_bb = _zscore_cross_sec(np.where(valid, bb_m[t], np.nan))
            z_fcf = _zscore_cross_sec(np.where(valid, fcf_y_m[t], np.nan))

            if mode == "REF_CL2":
                sc = np.where(valid & np.isfinite(z_cl), z_cl, np.nan)
            elif mode == "B1_PURE_SHAREHOLDER_YIELD":
                has_sy = np.isfinite(z_bb) | np.isfinite(z_fcf)
                sc = np.where(valid & has_sy, 0.50 * np.nan_to_num(z_bb, nan=0.0) + 0.50 * np.nan_to_num(z_fcf, nan=0.0), np.nan)
            elif mode == "B2_CLENOW_X_BUYBACK":
                sc = np.where(valid & np.isfinite(z_cl), 0.72 * z_cl + 0.28 * np.nan_to_num(z_bb, nan=0.0), np.nan)
            elif mode == "B3_CLENOW_X_FCF_YIELD":
                sc = np.where(valid & np.isfinite(z_cl), 0.72 * z_cl + 0.28 * np.nan_to_num(z_fcf, nan=0.0), np.nan)
            elif mode == "B4_CLENOW_X_SH_YIELD":
                sc = np.where(valid & np.isfinite(z_cl), 0.65 * z_cl + 0.20 * np.nan_to_num(z_fcf, nan=0.0) + 0.15 * np.nan_to_num(z_bb, nan=0.0), np.nan)
            elif mode == "B5_ANTI_DILUTER_CLENOW":
                # Veto heavy net share diluters (BuybackYoY < -0.05 => >5% YoY dilution) & negative FCF
                clean = (~np.isfinite(bb_m[t]) | (bb_m[t] > -0.05)) & (~np.isfinite(fcf_y_m[t]) | (fcf_y_m[t] > -0.02))
                sc = np.where(valid & clean & np.isfinite(z_cl), z_cl, np.nan)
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
        "P73_B1_PURE_SHAREHOLDER_YIELD": run_variant("B1_PURE_SHAREHOLDER_YIELD"),
        "P73_B2_CLENOW_X_BUYBACK": run_variant("B2_CLENOW_X_BUYBACK"),
        "P73_B3_CLENOW_X_FCF_YIELD": run_variant("B3_CLENOW_X_FCF_YIELD"),
        "P73_B4_CLENOW_X_SH_YIELD": run_variant("B4_CLENOW_X_SH_YIELD"),
        "P73_B5_ANTI_DILUTER_CLENOW": run_variant("B5_ANTI_DILUTER_CLENOW"),
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    x16 = bdf["X16_THERM"].reindex(idx_s).fillna(0.0)

    meta = {
        "REF_SP500_CL2_20BPS": ("基准 · 标普500 残差 Clenow R² (无回购/FCF因子)", True),
        "P73_B1_PURE_SHAREHOLDER_YIELD": ("纯股东回报率 · 50% 净回购率 + 50% 自由现金流收益率 (PIT)", False),
        "P73_B2_CLENOW_X_BUYBACK": ("动量×真回购 · 72% Clenow R² + 28% SEC XBRL 净股本缩减率", False),
        "P73_B3_CLENOW_X_FCF_YIELD": ("动量×真现金 · 72% Clenow R² + 28% SEC XBRL FCF 收益率", False),
        "P73_B4_CLENOW_X_SH_YIELD": ("三核股东动量 · 65% Clenow + 20% FCF收益率 + 15% 净回购率", False),
        "P73_B5_ANTI_DILUTER_CLENOW": ("反增发排雷 · 剔除同比股本稀释>5%或负FCF烧钱股后的 Clenow", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 73 Strategy ID':<30} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7} {'DSR73':>6}")
    print("-" * 114)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr73 = deflated_sharpe_ratio(sr, rf_s, n_trials=73)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm, "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "dsr_73": dsr73,
        })
        print(
            f"{sid:<30} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {corr_x16:>+7.3f} {dsr73:>6.3f}"
        )

    payload = {
        "schema": "phase73_sec_buyback_fcf_yield.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_tickers_covered": int(pit_df["Ticker"].nunique()),
        "n_pit_rows": int(len(pit_df)),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 73 · SEC EDGAR 官方 XBRL PIT 净回购率 + 自由现金流收益率 × Clenow R² 实证",
        "",
        f"- **数据覆盖**：官方 `data.sec.gov/api/xbrl/companyfacts`，覆盖 **{payload['n_tickers_covered']}** 只标普 500（**{payload['n_pit_rows']:,}** 条严格按 `FiledDate` 锚定的股本与经营现金流/资本开支 PIT 记录）。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 与 X16 相关性 | DSR(73) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['corr_x16_oos']:+.2f} | {t['dsr_73']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 73 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
