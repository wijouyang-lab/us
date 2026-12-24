#!/usr/bin/env python3
"""Upsert Phase 34 Live Shadow Winners (P34_F11_CONVEX_LONG & P34_F4_CONVEX_LS) into 10Y Tearsheets & QuantStats.

Strictly read-only to frozen X16_THERM & production ledgers.
Expands `dashboard/data/strategy_history_tearsheets.json` from 30 -> 32 entries (all 31 live shadow
strategies + SPY_BuyHold) and automatically rebuilds `dashboard/data/quantstats_tearsheet_metrics.json` (32 entries).
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_champions_tearsheets_and_blackswan import TEARSHEETS_JSON, _build_tearsheet_entry
from scripts.build_quantstats_metrics import build_quantstats_json
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase29_zero_leverage_all_perms_150 import STOCK_BORROW_ANN, _simulate_gross1_ls_engine
from scripts.research_phase34_factor_alpha_factory import _compute_all_9_factors_at_t


def main() -> int:
    t0 = time.time()
    print("[Upsert P34] Loading 10Y panel for P34_F11_CONVEX_LONG & P34_F4_CONVEX_LS...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex(index=dates, columns=cols).fillna(close_stk).to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.zeros_like(P)
    R1[1:] = P[1:] / np.maximum(P[:-1], 1e-6) - 1.0
    R1[~np.isfinite(R1)] = np.nan

    spy_s = etf_close["SPY"].ffill()
    spy_r1 = spy_s.pct_change().fillna(0.0).to_numpy(dtype=float)
    spy_sma200 = spy_s.rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_px = spy_s.to_numpy(dtype=float)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in cols], dtype=int)

    f4_w: Dict[int, Dict[str, float]] = {}
    f11_w: Dict[int, Dict[str, float]] = {}

    for step_k, t in enumerate(range(start_idx - 1, len(dates) - 1, 20)):
        f_map = _compute_all_9_factors_at_t(t, P, O, V, R1, spy_r1, sector_ids)
        v4 = f_map["F4_RIGHT_TAIL_CONVEX"]
        good4 = np.where(np.isfinite(v4))[0]
        if len(good4) >= 60:
            ord4 = good4[np.argsort(v4[good4])]
            k = min(25, len(ord4) // 4)
            per = 0.48 / k
            wt = {}
            for i in ord4[-k:]:
                wt[cols[i]] = per
            for i in ord4[:k]:
                wt[cols[i]] = -per
            f4_w[t] = wt

        is_bull = math.isfinite(spy_sma200[t]) and (spy_px[t] > spy_sma200[t])
        if is_bull:
            combo = 0.40 * f_map["F1_IDIO_MOM"] + 0.35 * f_map["F2_FROG_IN_THE_PAN"] + 0.25 * v4
            sma200_stk = np.nanmean(P[max(0, t - 199) : t + 1], axis=0)
            elig = np.where(np.isfinite(combo) & (P[t] > sma200_stk))[0]
            if len(elig) >= 15:
                top15 = elig[np.argsort(combo[elig])[-15:]]
                vol60 = np.std(np.nan_to_num(R1[t - 59 : t + 1, top15], nan=0.0), axis=0) + 1e-4
                iv = 1.0 / np.maximum(vol60, 0.01)
                iv /= iv.sum()
                f11_w[t] = {cols[top15[j]]: float(iv[j] * 0.96) for j in range(len(top15))}
            else:
                f11_w[t] = {"SHY": 0.98}
        else:
            dw = {}
            for dtk in ("UUP", "GLD"):
                if dtk in etf_close.columns and float(etf_close[dtk].iloc[t]) > float(etf_close[dtk].iloc[t - 63]):
                    dw[dtk] = 0.35
            dw["SHY"] = 0.98 - sum(dw.values())
            f11_w[t] = dw

    all_px = pd.concat([close_stk, etf_close], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]
    r_f4, _ = _simulate_gross1_ls_engine(close_stk, irx_pct, f4_w, start_idx=start_idx, borrow_ann=STOCK_BORROW_ANN)
    r_f11, _ = _simulate_gross1_ls_engine(all_px, irx_pct, f11_w, start_idx=start_idx, borrow_ann=0.0)
    spy_r = etf_close["SPY"].pct_change().dropna()

    e_f11 = _build_tearsheet_entry(
        "P34_F11_CONVEX_LONG",
        "Shadow Factor Rocket (P34 1.0x纯多Top15: 残差动量F1 + 连续信息F2 + 右尾凸性F4 + 熊市盾 · 10Y CAGR +17.1%)",
        r_f11, spy_r, rf_d,
        {
            "F1_F2_F4_BULL_STOCKS": (r_f11.where(etf_close["SPY"].reindex(r_f11.index) > etf_close["SPY"].rolling(200).mean().reindex(r_f11.index), 0.0), "Stock", "牛市Top15新因子选股", 76.0),
            "BEAR_UUP_GLD_SHY": (r_f11.where(etf_close["SPY"].reindex(r_f11.index) <= etf_close["SPY"].rolling(200).mean().reindex(r_f11.index), 0.0), "ETF", "熊市美元黄金短债防盾", 24.0),
        },
    )
    e_f4 = _build_tearsheet_entry(
        "P34_F4_CONVEX_LS",
        "Shadow True-Alpha L/S (P34 唯一双样本通过市场中性新因子: 大盘右尾凸性MAX5多空 · IS 0.617 / 盲测 0.501)",
        r_f4, spy_r, rf_d,
        {
            "F4_CONVEX_LS_BOOK": (r_f4, "Stock", "标普行业中性右尾凸性多空", 96.0),
        },
    )

    doc = json.loads(TEARSHEETS_JSON.read_text(encoding="utf-8"))
    drop_ids = {"P34_F11_CONVEX_LONG", "P34_F4_CONVEX_LS"}
    kept = [s for s in (doc.get("strategies") or []) if s.get("id") not in drop_ids]
    # Insert right after P32_BARBELL_CPPI (index 6)
    ins_at = next((i + 1 for i, s in enumerate(kept) if s.get("id") == "P32_BARBELL_CPPI"), 1)
    merged = kept[:ins_at] + [e_f11, e_f4] + kept[ins_at:]
    doc["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc["strategy_count"] = len(merged)
    doc["strategies"] = merged
    TEARSHEETS_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    qs = build_quantstats_json()
    print(f"[OK] Upserted P34_F11 & P34_F4 -> tearsheets={len(merged)}, quantstats={qs['strategy_count']} ({time.time()-t0:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
