#!/usr/bin/env python3
"""Upsert Phase 38 World-Record Champions (P38_M12_ELITE5_1X & P38_M8_PURE_LONG_HRP) into 10Y Tearsheets & QuantStats.

Strictly read-only to frozen X16_THERM & production ledgers.
Expands `dashboard/data/strategy_history_tearsheets.json` from 32 -> 34 entries (all 33 live shadow
strategies + SPY_BuyHold) and automatically rebuilds `dashboard/data/quantstats_tearsheet_metrics.json` (34 entries).
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_champions_tearsheets_and_blackswan import TEARSHEETS_JSON, _build_tearsheet_entry
from scripts.build_quantstats_metrics import build_quantstats_json
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import load_extras_panel, simulate_e2_crypto_trend
from scripts.research_phase38_online_meta_allocator import run_walkforward_meta, simulate_p34_pair


def main() -> int:
    t0 = time.time()
    print("[Upsert P38] Loading 10Y panel for P38_M12_ELITE5_1X & P38_M8_PURE_LONG_HRP...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    spy_r = etf_close["SPY"].pct_change().fillna(0.0)

    x16_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    kal_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_KALMAN20", start_idx)
    hmm_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_HMM20", start_idx)
    idx_all = x16_r.index

    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    p34_f4, p34_f11 = simulate_p34_pair(close_stk, open_stk, vol_stk, etf_close, irx_pct, sectors, start_idx)

    x16_s = x16_r.reindex(idx_all).fillna(0.0)
    ent_s = ent_r.reindex(idx_all).fillna(0.0)
    kal_s = kal_r.reindex(idx_all).fillna(0.0)
    hmm_s = hmm_r.reindex(idx_all).fillna(0.0)
    cry_s = e2_crypto.reindex(idx_all).fillna(0.0)
    f4_s = p34_f4.reindex(idx_all).fillna(0.0)
    f11_s = p34_f11.reindex(idx_all).fillna(0.0)

    # Exact Phase 38 M12_ELITE5_IS_OPT (IS-frozen 1.0x zero-leverage world record!)
    r_m12 = 0.5991 * ent_s + 0.2432 * cry_s + 0.0904 * f4_s + 0.0395 * x16_s + 0.0278 * f11_s

    # Exact Phase 38 M8_PURE_LONG_HRP_1X (Strictly causal 252d Online Walk-Forward Pure Long-Only HRP!)
    pure_long_df = pd.DataFrame({
        "X16_THERM": x16_s,
        "X16_ENTROPY20": ent_s,
        "X16_KALMAN20": kal_s,
        "X16_HMM20": hmm_s,
        "P34_F11_CONVEX_LONG": f11_s,
    })
    r_m8, _ = run_walkforward_meta(pure_long_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    e_m12 = _build_tearsheet_entry(
        "P38_M12_ELITE5_1X",
        "Shadow 1.0x ALL-TIME #1 Champion (P38 五精锐真Alpha合体: 60% ENT20 + 24% IBIT趋势 + 9% 右尾凸性L/S + 4% X16 + 3% F11 · 10Y SR 1.684 / OOS 1.140 / CAGR +19.4%)",
        r_m12, spy_r, rf_d,
        {
            "X16_ENTROPY20_CORE": (0.5991 * ent_s, "ETF", "谱熵数学核心底盘", 59.9),
            "IBIT_CRYPTO_TREND": (0.2432 * cry_s, "ETF", "加密现货趋势腿", 24.3),
            "P34_F4_CONVEX_LS": (0.0904 * f4_s, "Stock", "右尾凸性市场中性L/S", 9.0),
            "X16_THERM_BASE": (0.0395 * x16_s, "ETF", "现役温度计底盘", 4.0),
            "P34_F11_CONVEX_LONG": (0.0278 * f11_s, "Stock", "残差动量+连续信息选股", 2.8),
        },
    )
    e_m8 = _build_tearsheet_entry(
        "P38_M8_PURE_LONG_HRP",
        "Shadow #1 Pure Long-Only Zero-Crypto Champion (P38 传统5引擎252日在线HRP: X16+ENT20+KAL20+HMM20+F11 · 10Y SR 1.230 / OOS 1.003 / CAGR +14.1%)",
        r_m8, spy_r, rf_d,
        {
            "X16_THERM_CORE": (0.2743 * x16_s, "ETF", "现役温度计底盘", 27.4),
            "X16_ENTROPY20": (0.2333 * ent_s, "ETF", "香农谱熵Copula", 23.3),
            "X16_HMM20": (0.2098 * hmm_s, "ETF", "3态高斯HMM", 21.0),
            "X16_KALMAN20": (0.1920 * kal_s, "ETF", "卡尔曼马氏距离", 19.2),
            "P34_F11_CONVEX_LONG": (0.0906 * f11_s, "Stock", "新因子纯多Top15", 9.1),
        },
    )

    doc = json.loads(TEARSHEETS_JSON.read_text(encoding="utf-8"))
    drop_ids = {"P38_M12_ELITE5_1X", "P38_M8_PURE_LONG_HRP"}
    kept = [s for s in (doc.get("strategies") or []) if s.get("id") not in drop_ids]
    ins_at = next((i + 1 for i, s in enumerate(kept) if s.get("id") == "X16_THERM"), 1)
    merged = kept[:ins_at] + [e_m12, e_m8] + kept[ins_at:]
    doc["strategies"] = merged
    doc["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    TEARSHEETS_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    qs_out = build_quantstats_json()
    print(f"[OK] Upserted P38_M12 & P38_M8 -> tearsheets={len(merged)}, quantstats={qs_out.get('strategy_count')} ({time.time() - t0:.1f}s)")
    print("  P38_M12_ELITE5_1X overall:", e_m12["overall"])
    print("  P38_M8_PURE_LONG_HRP overall:", e_m8["overall"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
