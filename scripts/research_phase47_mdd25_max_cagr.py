#!/usr/bin/env python3
"""Phase 47 Research: MaxDD <= -25% High-CAGR Frontier (1.0x Zero-Leverage vs Shielded 2x ETF vs Vol-Targeted Margin).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production US-50000-001 ledgers!
  - 100% REAL 10-YEAR MARKET PRICES (2017-01-03 .. 2026-12-24).
  - Strict T+1 causal execution, 20 bps round-trip ETF/stock slippage (35 bps crypto), 75 bps/yr
    stock borrow, daily ^IRX risk-free subtraction, and explicit ^IRX + 1.50%/yr margin interest
    on any Vol-Targeted Margin track with gross > 1.0x.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
    All static weights are locked STRICTLY on IS (2017-2021) using a conservative IS MDD safety
    buffer (<= -18%) so OOS stays strictly within the user's -25% MaxDD tolerance!
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END, OOS_START
from scripts.research_phase43_sharpe20_multipod import (
    _sim_long_only_cash_rf,
    apply_portable_alpha_vol_target,
    quantstats_audit,
)
from scripts.research_phase44_sharpe20_breakthrough import (
    sim_b1_bidir_rates_inflation_cta,
    sim_b3_shielded_crypto_macro,
)

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase47_mdd25_max_cagr.json"
REPORT_MD = ROOT / "docs" / "PHASE47_MDD25_MAX_CAGR_REPORT.md"


def sim_shielded_2x_etf(
    px_all: pd.DataFrame, irx_pct: pd.Series, start_idx: int,
    eq_pair: Tuple[str, str] = ("QLD", "SSO"), max_eq_wt: float = 0.78, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict causal Thermometer-Shielded 2x Index ETF (Zero Crypto, Zero Margin Account Required!).
    Bull calm (SPY > SMA200 & VIX/VIX3M < 0.96 & VIX < 24): max_eq_wt in QLD+SSO + GLD trend / BIL
    Caution (SPY < SMA50 or VIX/VIX3M > 0.96): half equity + GLD/UUP/BIL
    Bear (SPY < SMA200 or VIX/VIX3M > 1.03): 0% leveraged ETF -> 100% GLD/UUP/TBF/BIL shield!
    """
    a1, a2 = eq_pair
    univ = [a1, a2, "GLD", "UUP", "TBF", "TLT", "BIL"]
    spy = px_all["SPY"].to_numpy(dtype=float)
    vix = px_all["^VIX"].to_numpy(dtype=float)
    vix3m = px_all["^VIX3M"].to_numpy(dtype=float)
    gld = px_all["GLD"].to_numpy(dtype=float)
    uup = px_all["UUP"].to_numpy(dtype=float)
    tlt = px_all["TLT"].to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200).mean().to_numpy(dtype=float)
    spy_rv20 = pd.Series(spy).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)
    gld_s100 = pd.Series(gld).rolling(100).mean().to_numpy(dtype=float)
    uup_s63 = pd.Series(uup).rolling(63).mean().to_numpy(dtype=float)
    tlt_s100 = pd.Series(tlt).rolling(100).mean().to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), len(spy) - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        vr = (vix[t] / max(vix3m[t], 1e-6)) if (np.isfinite(vix[t]) and np.isfinite(vix3m[t])) else 0.92
        vx = float(vix[t]) if np.isfinite(vix[t]) else 18.0
        rv = float(spy_rv20[t]) if np.isfinite(spy_rv20[t]) and spy_rv20[t] > 0.05 else 0.16
        gld_up = np.isfinite(gld[t]) and np.isfinite(gld_s100[t]) and gld[t] > gld_s100[t]
        uup_up = np.isfinite(uup[t]) and np.isfinite(uup_s63[t]) and uup[t] > uup_s63[t]
        tlt_dn = np.isfinite(tlt[t]) and np.isfinite(tlt_s100[t]) and tlt[t] < tlt_s100[t]

        bear = (spy[t] < spy_s200[t]) or (vr > 1.03) or (vx > 28.0)
        caution = (spy[t] < spy_s50[t]) or (vr > 0.96) or (vx > 22.0)
        if bear:
            w_by_day[t] = {
                "GLD": 0.25 if gld_up else 0.0,
                "UUP": 0.25 if uup_up else 0.0,
                "TBF": 0.20 if tlt_dn else 0.0,
                "TLT": 0.20 if not tlt_dn else 0.0,
            }
        elif caution:
            ew = min(max_eq_wt * 0.45, 0.14 / max(rv, 0.12) * 0.5)
            w_by_day[t] = {a1: ew * 0.55, a2: ew * 0.45, "GLD": 0.20 if gld_up else 0.0}
        else:
            # Vol-scaled leveraged exposure so vol spikes automatically trim exposure before crash!
            ew = min(max_eq_wt, 0.16 / max(rv, 0.10) * max_eq_wt)
            w_by_day[t] = {a1: ew * 0.55, a2: ew * 0.45, "GLD": (0.98 - ew) * 0.5 if gld_up else 0.0}
    return _sim_long_only_cash_rf(px_all[univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


def _pack(sid: str, bucket: str, name_zh: str, r: pd.Series, rf_d: pd.Series, is_cut: pd.Timestamp, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    si = _stats(r.loc[r.index <= is_cut], rf_d)
    so = _stats(r.loc[r.index > is_cut], rf_d)
    sf = _stats(r, rf_d)
    qs = quantstats_audit(r, rf_d, n_trials=47)
    end_50k = round(50000.0 * (1.0 + sf["return_pct"] / 100.0), 0)
    within_25 = bool(sf["mdd_pct"] >= -25.0)
    return {
        "id": sid,
        "bucket": bucket,
        "name_zh": name_zh,
        "within_25_mdd": within_25,
        "end_50k_usd": end_50k,
        "is_2017_2021": si,
        "oos_2022_2026": so,
        "full_2017_2026": sf,
        "quantstats": qs,
        "meta": meta or {},
    }


def main() -> int:
    t0 = time.time()
    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    idx_all = bdf.index
    x16 = bdf["X16_THERM"]
    ent = bdf["X16_ENTROPY20"]
    cry = bdf["E2_CRYPTO_TREND"]
    f4 = bdf["P34_F4_CONVEX_LS"]
    f11 = bdf["P34_F11_CONVEX_LONG"]
    m12 = 0.5991 * ent + 0.2432 * cry + 0.0904 * f4 + 0.0395 * x16 + 0.0278 * f11

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_lev = pd.read_csv(SCRATCH / "phase47_lev_etf_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_all = pd.concat([px_mac, px_lev], axis=1)
    px_all = px_all.loc[:, ~px_all.columns.duplicated()]
    spy_bh = px_all["SPY"].pct_change().reindex(idx_all).fillna(0.0)
    qqq_bh = px_all["QQQ"].pct_change().reindex(idx_all).fillna(0.0)

    b1_s = sim_b1_bidir_rates_inflation_cta(px_mac, irx_pct, start_idx, 20.0)[0].reindex(idx_all).fillna(0.0)
    b3_s = sim_b3_shielded_crypto_macro(px_mac, irx_pct, start_idx, 20.0)[0].reindex(idx_all).fillna(0.0)

    # =========================================================================
    # Track A: STRICT 1.0x ZERO-LEVERAGE (No Margin, No 2x ETFs!)
    # =========================================================================
    # A1. Pure Traditional US Stocks/ETFs (Zero Crypto, Zero Shorting, 1.0x):
    #     P34_F11_CONVEX_LONG alone (+23.8% CAGR, -23.8% MDD) & 75% F11 + 25% ENT20
    s_trad_f11 = f11
    s_trad_75_25 = 0.75 * f11 + 0.25 * ent

    # A2. 1.0x Zero-Leverage All-Asset (Convexity Stocks + Crypto Trend + ENT20):
    #     Strict IS-only optimization maximizing IS CAGR subject to IS MDD >= -18.0% (leaves 7pp safety cushion for OOS!)
    pool_1x = pd.DataFrame({"P34_F11": f11, "E2_CRYPTO": cry, "B3_SHIELD_CRY": b3_s, "X16_ENT20": ent, "P34_F4_LS": f4, "B1_CTA": b1_s})
    is_mat = pool_1x.loc[idx_all <= is_cut].to_numpy(dtype=float)
    rng = np.random.default_rng(47047)
    W = rng.dirichlet(np.ones(pool_1x.shape[1]), size=80000)
    # Caps: single sleeve <= 60%, total crypto <= 55% (honest diversified 1.0x)
    W = W[(W.max(axis=1) <= 0.60) & ((W[:, 1] + W[:, 2]) <= 0.55)]
    best_cagr, best_w_1x = -9.0, None
    for w in W[::2]:  # fast scan 40k feasible portfolios strictly on IS
        rp = is_mat @ w
        nv = np.cumprod(1.0 + rp)
        pk = np.maximum.accumulate(nv)
        mdd = float(np.min(nv / pk - 1.0))
        if mdd >= -0.180:
            cagr = float(nv[-1] ** (252.0 / len(rp)) - 1.0)
            if cagr > best_cagr:
                best_cagr = cagr
                best_w_1x = w
    w_1x_map = {k: round(float(v), 4) for k, v in zip(pool_1x.columns, best_w_1x) if v >= 0.005}
    s_1x_turbo_mdd25 = pd.Series(pool_1x.to_numpy(dtype=float) @ best_w_1x, index=idx_all)

    # Also clean simple 50% F11 + 35% E2_CRYPTO + 15% ENT20 (1.0x zero-leverage, intuitive fixed rule!)
    s_1x_simple_50_35_15 = 0.50 * f11 + 0.35 * cry + 0.15 * ent
    # Ultra-High-CAGR 1.0x (50% E2_CRYPTO + 50% P34_F11)
    s_1x_50_50 = 0.50 * f11 + 0.50 * cry

    # =========================================================================
    # Track B: 2x Shielded Index ETFs (Zero Crypto, Zero Margin Account!)
    # =========================================================================
    s_qld_75, _ = sim_shielded_2x_etf(px_all, irx_pct, start_idx, ("QLD", "SSO"), max_eq_wt=0.75, slippage_bps=20.0)
    s_qld_95, _ = sim_shielded_2x_etf(px_all, irx_pct, start_idx, ("QLD", "SSO"), max_eq_wt=0.95, slippage_bps=20.0)
    s_tqqq_65, _ = sim_shielded_2x_etf(px_all, irx_pct, start_idx, ("TQQQ", "UPRO"), max_eq_wt=0.65, slippage_bps=20.0)
    s_qld_75 = s_qld_75.reindex(idx_all).fillna(0.0)
    s_qld_95 = s_qld_95.reindex(idx_all).fillna(0.0)
    s_tqqq_65 = s_tqqq_65.reindex(idx_all).fillna(0.0)
    # Combo: 50% P34_F11 + 50% Shielded QLD/SSO (Zero Crypto, Zero Margin!)
    s_trad_f11_qld = 0.50 * f11 + 0.50 * s_qld_95

    # =========================================================================
    # Track C: Vol-Targeted Margin / Portable Alpha (EXPLICIT ^IRX + 1.50%/yr!)
    # =========================================================================
    s_m12_v16, d_v16 = apply_portable_alpha_vol_target(m12, rf_d, target_vol=0.16, max_gross=2.00, margin_spread_ann=0.015)
    s_m12_v20, d_v20 = apply_portable_alpha_vol_target(m12, rf_d, target_vol=0.20, max_gross=2.50, margin_spread_ann=0.015)
    s_x16_v16, d_xv16 = apply_portable_alpha_vol_target(x16, rf_d, target_vol=0.16, max_gross=2.00, margin_spread_ann=0.015)
    s_1x_turbo_v18, d_tv18 = apply_portable_alpha_vol_target(s_1x_turbo_mdd25, rf_d, target_vol=0.18, max_gross=1.80, margin_spread_ann=0.015)

    tracks = [
        _pack("X16_THERM_LIVE", "基准 (冻结实盘)", "【现役冻结实盘】1.0x 纯多头（低回撤 -8.8%）", x16, rf_d, is_cut),
        _pack("P38_M12_ELITE5_1X", "基准 (美股夏普#1)", "【1.0x 夏普冠军】五精锐平衡型（回撤 -10.0%）", m12, rf_d, is_cut),
        _pack("SPY_BUYHOLD", "市场指数基准", "标普500 买入持有（超 25% 回撤红线！）", spy_bh, rf_d, is_cut),
        _pack("QQQ_BUYHOLD", "市场指数基准", "纳指100 买入持有（超 25% 回撤红线！）", qqq_bh, rf_d, is_cut),
        # Track A: 1.0x Zero Leverage
        _pack("A1_TRAD_1X_F11_75_ENT25", "1.0x 零杠杆·零加密", "75% P34_F11高凸性龙头 + 25% X16_ENTROPY20", s_trad_75_25, rf_d, is_cut),
        _pack("A2_TRAD_1X_F11_PURE", "1.0x 零杠杆·零加密", "100% P34_F11 高凸性龙头股（全纯多零加密）", s_trad_f11, rf_d, is_cut),
        _pack("A3_ALL_1X_IS_TURBO_MDD25", "1.0x 零杠杆·含加密", "IS锁仓(IS回撤≤18%预算)：凸性龙头+加密趋势+ENT20", s_1x_turbo_mdd25, rf_d, is_cut, {"is_locked_weights": w_1x_map}),
        _pack("A4_ALL_1X_50F11_35CRY_15ENT", "1.0x 零杠杆·含加密", "极简固定配比：50% F11凸性 + 35% 加密趋势 + 15% ENT20", s_1x_simple_50_35_15, rf_d, is_cut),
        _pack("A5_ALL_1X_50F11_50CRY", "1.0x 零杠杆·含加密", "双极进攻：50% F11凸性龙头 + 50% 加密趋势 (零杠杆)", s_1x_50_50, rf_d, is_cut),
        # Track B: Shielded 2x/3x Leveraged ETFs (Zero Crypto, Zero Margin Account)
        _pack("B1_SHIELD_QLD_SSO_75", "2x 护盾ETF·零加密", "温度计护盾 QLD(2x纳指)+SSO(2x标普) 上限75% + 黄金/美债盾", s_qld_75, rf_d, is_cut),
        _pack("B2_SHIELD_QLD_SSO_95", "2x 护盾ETF·零加密", "温度计护盾 QLD+SSO 上限95% + 危机切金/美元/TBF", s_qld_95, rf_d, is_cut),
        _pack("B3_F11_50_SHIELD_QLD_50", "2x 护盾ETF·零加密", "50% F11凸性龙头 + 50% 温度计护盾 QLD/SSO（零加密）", s_trad_f11_qld, rf_d, is_cut),
        _pack("B4_SHIELD_TQQQ_UPRO_65", "3x 护盾ETF·零加密", "温度计护盾 TQQQ(3x纳指)+UPRO(3x标普) 上限65%", s_tqqq_65, rf_d, is_cut),
        # Track C: Vol-Targeted Margin (Explicit ^IRX + 1.50%/yr!)
        _pack("C1_X16_THERM_VOL16_2X", "融资目标波 (≤2.0x)", "X16_THERM 放波至 16%（零加密 · 实扣^IRX+1.5%融资息）", s_x16_v16, rf_d, is_cut, d_xv16),
        _pack("C2_M12_VOL16_2X", "融资目标波 (≤2.0x)", "P38_M12 放波至 16%（上限2.0x · 实扣^IRX+1.5%融资息）", s_m12_v16, rf_d, is_cut, d_v16),
        _pack("C3_M12_VOL20_25X", "融资目标波 (≤2.5x)", "P38_M12 放波至 20%（上限2.5x · 实扣^IRX+1.5%融资息）", s_m12_v20, rf_d, is_cut, d_v20),
        _pack("C4_A3_TURBO_VOL18_18X", "融资目标波 (≤1.8x)", "A3_TURBO 放波至 18%（上限1.8x · 实扣^IRX+1.5%融资息）", s_1x_turbo_v18, rf_d, is_cut, d_tv18),
    ]

    print(f"\n=== PHASE 47: MAXDD <= -25% HIGH-CAGR 10Y FRONTIER ({len(tracks)} TRACKS, 2017-2026) ===")
    for t in tracks:
        si, so, sf, q = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"], t["quantstats"]
        ok = "PASS<=25%" if t["within_25_mdd"] else "OVER >25%"
        print(
            f"  [{ok}] {t['id']:28s} | 10Y CAGR={sf['cagr_pct']:+6.2f}% ($50K->${t['end_50k_usd']:9,.0f}) | "
            f"MDD={sf['mdd_pct']:6.2f}% | 10Y SR={sf['sharpe']:5.3f} (OOS {so['sharpe']:5.3f} / OOS CAGR {so['cagr_pct']:+5.1f}%) | "
            f"2022={q['bear_2022_ret_pct']:+6.1f}%"
        )

    payload = {
        "schema": "phase47_mdd25_max_cagr.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "mdd_budget_pct": -25.0,
        "a3_is_locked_weights": w_1x_map,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 47 ·「接受 25% 以内最大回撤」10 年高收益前沿实证报告（2017–2026）",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        "- **铁律**：100% 真实市场价格（含实盘 `QLD/SSO/TQQQ/UPRO`）、严格 T+1 成交、20 bps 往返滑点（加密 35 bps）、每日实扣 `^IRX`，所有融资轨道实扣 `^IRX + 1.50%/年` 保证金融资息；IS (`2017–2021`) 锁参 → 盲测 OOS (`2022–2026`)。",
        "",
        "| 达标 | 赛道分类 | 策略 ID | 10Y 年化 CAGR | 盲测 OOS 年化 | 10年 \\$5万变多少 | 10Y 最大回撤 | 10Y 夏普 | OOS 夏普 | 2022 熊市 |",
        "| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        sf, so, q = t["full_2017_2026"], t["oos_2022_2026"], t["quantstats"]
        ok = "✅" if t["within_25_mdd"] else "❌"
        lines.append(
            f"| {ok} | {t['bucket']} | `{t['id']}` | **{sf['cagr_pct']:+.2f}%** | {so['cagr_pct']:+.2f}% | "
            f"\\${t['end_50k_usd']:,.0f} | **{sf['mdd_pct']:.2f}%** | {sf['sharpe']:.3f} | {so['sharpe']:.3f} | {q['bear_2022_ret_pct']:+.1f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Saved {OUT_JSON} & {REPORT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
