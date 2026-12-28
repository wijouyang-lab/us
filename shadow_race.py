#!/usr/bin/env python3
"""17-Strategy Paper Shadow Race Tracker: X15_APEX/GROWTH/LEV14 + X16_THERM/SHIELD (R80-R82) vs X14 vs X12 vs X11 vs X7_TRIN_ME.

Purely causal, read-only shadow comparison over the live multi-year price history
(no brokerage orders, never modifies US-50000-001 production ledger files).
Writes dashboard/data/x11_shadow_race.json for strategy_lab.html head-to-head tracking.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

import math_sleeves as ms
import mom_stop12_5 as m
import x11_apex_engine as x11
import x12_engine as x12
import x14_engine as x14
import x15_engine as x15

ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "dashboard" / "data" / "x11_shadow_race.json"

RACE_STRATEGIES = [
    # --- 🟢 现役基准 (LIVE_BENCH: 1 + AI_CIO_DYNAMIC = 2) ---
    ("X16_THERM", "X16_THERM", "Primary Live Champion (R85 5因子温度计 + 隐含相关性危机门 · 冻结现役实盘)"),
    # --- ⚡ 有杠杆精英组 (LEVERAGED: 5 >= 3) ---
    ("P63_C3B_SEC_CPPI20", "P63_C3B_SEC_CPPI20", "Elite 63-Phase 2.0x Causal CPPI Champion (SEC CAN-SLIM×Clenow + 平滑BTC ≤2.0x 实扣^IRX+1.5% · 10Y +49.3% / 盲测 +28.6% / MDD -19.4%)"),
    ("P55_C3B_MDD25_CPPI175", "P55_C3B_MDD25_CPPI175", "Elite 55-Phase 1.75x Causal CPPI (去Beta Clenow + IBIT ≤1.75x 实扣融资息 · 10Y +45.1% / 盲测 +25.2% / MDD -19.7%)"),
    ("P50_C3B_MDD25_CPPI", "P50_C3B_MDD25_CPPI", "Elite 50-Phase 1.50x Causal CPPI (Clenow R² + IBIT + 硬通货 ≤1.5x 实扣融资息 · 10Y +38.6% / MDD -18.5% / SR 1.557)"),
    ("P48_H11_CPPI_TRAD_20X", "P48_H11_CPPI_TRAD_20X", "Elite Zero-Crypto 2.0x CPPI (零加密纯传统 50% F11 + 50% X16 ≤2.0x 因果CPPI · 10Y +20.6% / 盲测 +20.1% / MDD -18.7%)"),
    ("X15_LEV14", "X15_LEV14", "Elite Mild 1.4x Margin Research (1.0x–1.4x 波动缩放融资对照 · 实盘低回撤高夏普)"),
    # --- 📉 含做空 / 多空对冲精英组 (SHORT_ENABLED: 5 >= 3) ---
    ("P63_C1_SEC_APEX_1X", "P63_C1_SEC_APEX_1X", "Elite 63-Phase #1 US 1.0x Max-Sharpe (SEC PIT CAN-SLIM + 平滑BTC + ENT20 + 硬通货 + 12%右尾L/S · 10Y SR 1.747 / MDD -7.15%)"),
    ("P55_C1_APEX_US_1X", "P55_C1_APEX_US_1X", "Elite 55-Phase 1.0x 8-Pod Max-Sharpe (ENT20 + 去Beta Clenow + IBIT + 硬通货 + 12%右尾L/S · 10Y SR 1.726 / 盲测 1.159)"),
    ("P50_C1_APEX_US_1X", "P50_C1_APEX_US_1X", "Elite 50-Phase 1.0x 6-Pod Max-Sharpe (ENT20 + Clenow R² + IBIT + 硬通货 + 12%右尾L/S · 10Y SR 1.710 / MDD -6.6%)"),
    ("P40_NO_CRYPTO_FULL_1X", "P40_NO_CRYPTO_FULL_1X", "Elite Zero-Crypto L/S Fusion (零加密含14%右尾中性多空: ENT20 + X16 + F11 + F4 L/S · 10Y SR 1.182 / CAGR +14.7%)"),
    ("P34_F4_CONVEX_LS", "P34_F4_CONVEX_LS", "Elite Pure Market-Neutral L/S Anchor (72期唯一双样本通过纯市场中性多空因子: 大盘右尾凸性MAX5多空 · 1.0x)"),
    # --- 🌐 全资产 / 跨资产精英组 (ALL_ASSET: 7 >= 3) ---
    ("P63_C3A_SEC_MDD25_1X", "P63_C3A_SEC_MDD25_1X", "Elite 63-Phase 1.0x All-Asset Max-CAGR (50% SEC CAN-SLIM×Clenow + 50% 平滑BTC/IBIT · 10Y +37.1% / SR 1.700 / MDD -15.1%)"),
    ("P55_C3A_MDD25_1X", "P55_C3A_MDD25_1X", "Elite 55-Phase 1.0x All-Asset Rocket (50% 去Beta/Top8 Clenow + 45% IBIT + 5% 硬通货 · 10Y +38.4% / SR 1.666 / MDD -17.6%)"),
    ("P50_C3A_MDD25_1X", "P50_C3A_MDD25_1X", "Elite 50-Phase 1.0x All-Asset Trio (45% Clenow R² + 45% IBIT + 10% 硬通货 · 10Y +34.5% / MDD -16.8% / SR 1.607)"),
    ("X16_DEF_CTA20", "X16_DEF_CTA20", "Elite Defensive All-Asset Frontier (80% X16_THERM + 20% 纯宏观商品/黄金/美债/美元CTA · 留出集Calmar 1.99)"),
    ("X16_THERM_IBIT5", "X16_THERM_IBIT5", "Elite Satellite All-Asset Core (95% X16_THERM + 5% IBIT 趋势卫星 · 12Y SR 1.358)"),
    ("P44_APEX_ONLINE_HRP", "P44_APEX_ONLINE_HRP", "Elite 2022-Positive Crisis All-Asset HRP (零拟合在线全资产危机HRP · 2022熊市+1.92% / MDD -7.39%)"),
    ("P38_M12_ELITE5_1X", "P38_M12_ELITE5_1X", "Elite 38-Phase 5-Engine All-Asset Benchmark (ENT20 + IBIT + F4 L/S + X16 + F11 · 10Y SR 1.684 / 盲测 1.140)"),
    # --- 🛡️ 无杠杆纯传统 / 核心单引擎精英组 (ZERO_LEVERAGE: 11 >= 3) ---
    ("P72_TRAD_FORTRESS_1X", "P72_TRAD_FORTRESS_1X", "Elite 72-Phase Pure-Trad Fortress (0加密0空0杠杆: 30% SEC Clenow + 25% 11行业均衡Clenow + 25% ENT20 + 20% 硬通货 · 2022仅-1.77% / 盲测 1.196)"),
    ("P72_C2_TRAD_PLUS_SECBAL", "P72_C2_TRAD_PLUS_SECBAL", "Elite 72-Phase #1 Pure-Trad Online (0加密0空0杠杆: 纳入11行业均衡Clenow · 10Y SR 1.332 / 盲测 1.163 / 剔最佳年 1.252)"),
    ("P63_C2_TRAD_SEC_1X", "P63_C2_TRAD_SEC_1X", "Elite 63-Phase Pure-Trad SEC Champion (0加密0空0杠杆: SEC CAN-SLIM + Top8防盾 + ENT20 + 硬通货 · 盲测 1.152 / 2022 -0.73%)"),
    ("P55_C2_TRAD_1X_APEX", "P55_C2_TRAD_1X_APEX", "Elite 55-Phase Pure-Trad Champion (0加密0空0杠杆: 去Beta Clenow + Top8防盾 + ENT20 + 硬通货 · 10Y SR 1.328 / 盲测 1.136)"),
    ("P50_C2_TRAD_1X_APEX", "P50_C2_TRAD_1X_APEX", "Elite 50-Phase Pure-Trad Champion (0加密0空0杠杆: Clenow R² + ENT20 + 硬通货 + X16 · 2022正收益 / 盲测 1.130)"),
    ("P49_E1_CLENOW_R2_1X", "P49_E1_CLENOW_R2_1X", "Elite Single-Engine Max-Return 1.0x (纯美股 Clenow 90D斜率×R² Top-15 + 智能避险 · 10Y +30.0% / 盲测 +32.1%)"),
    ("X16_ENTROPY20", "X16_ENTROPY20", "Elite Math Core (80% X16_THERM + 20% 香农谱熵下尾Copula · 1.0x无杠杆低回撤高夏普基石)"),
    ("X16_KALMAN20", "X16_KALMAN20", "Elite Math Challenger (80% X16_THERM + 20% 卡尔曼马氏距离 · 留出集Calmar 2.49)"),
    ("X16_HMM20", "X16_HMM20", "Elite Math Challenger (80% X16_THERM + 20% 3态高斯HMM贝叶斯 · 留出集SR 1.006)"),
    ("X16_THERM_AR", "X16_THERM_AR", "Elite Crisis Absorption Core (Kritzman跨资产吸收率>1.5σ共振减仓 · 四象限全胜)"),
    ("X16_SHIELD", "X16_SHIELD", "Elite Breadth Crisis Shield (R80 广度顶背离盾 + 牛市月中补龙头 · 10Y SR 1.255 · 1.0x)"),
]

ELITE30_CATEGORY_MAP: Dict[str, str] = {
    "X16_THERM": "LIVE_BENCH",
    "AI_CIO_DYNAMIC": "LIVE_BENCH",
    "P63_C3B_SEC_CPPI20": "LEVERAGED",
    "P55_C3B_MDD25_CPPI175": "LEVERAGED",
    "P50_C3B_MDD25_CPPI": "LEVERAGED",
    "P48_H11_CPPI_TRAD_20X": "LEVERAGED",
    "X15_LEV14": "LEVERAGED",
    "P63_C1_SEC_APEX_1X": "SHORT_ENABLED",
    "P55_C1_APEX_US_1X": "SHORT_ENABLED",
    "P50_C1_APEX_US_1X": "SHORT_ENABLED",
    "P40_NO_CRYPTO_FULL_1X": "SHORT_ENABLED",
    "P34_F4_CONVEX_LS": "SHORT_ENABLED",
    "P63_C3A_SEC_MDD25_1X": "ALL_ASSET",
    "P55_C3A_MDD25_1X": "ALL_ASSET",
    "P50_C3A_MDD25_1X": "ALL_ASSET",
    "X16_DEF_CTA20": "ALL_ASSET",
    "X16_THERM_IBIT5": "ALL_ASSET",
    "P44_APEX_ONLINE_HRP": "ALL_ASSET",
    "P38_M12_ELITE5_1X": "ALL_ASSET",
    "P72_TRAD_FORTRESS_1X": "ZERO_LEVERAGE",
    "P72_C2_TRAD_PLUS_SECBAL": "ZERO_LEVERAGE",
    "P63_C2_TRAD_SEC_1X": "ZERO_LEVERAGE",
    "P55_C2_TRAD_1X_APEX": "ZERO_LEVERAGE",
    "P50_C2_TRAD_1X_APEX": "ZERO_LEVERAGE",
    "P49_E1_CLENOW_R2_1X": "ZERO_LEVERAGE",
    "X16_ENTROPY20": "ZERO_LEVERAGE",
    "X16_KALMAN20": "ZERO_LEVERAGE",
    "X16_HMM20": "ZERO_LEVERAGE",
    "X16_THERM_AR": "ZERO_LEVERAGE",
    "X16_SHIELD": "ZERO_LEVERAGE",
}

PRUNED_LEGACY_STRATEGIES = [
    "X11_APEX", "X11_R49_SORTINO", "X11_PIT", "X11_DEF", "X11_ACT80", "X7_TRIN_ME",
    "X12_GROWTH", "X12_APEX", "X12_PIT", "X14_APEX", "X14_GROWTH", "X14_PIT",
    "X15_APEX", "X15_GROWTH", "X16_CRYPTO_PEAD", "P29_REAL_IS_OPT", "FUSION_D_ELITE_4P",
    "L3_PORTSTACK_16X", "D2_P29_VOL3_SHIELD", "P32_BARBELL_CPPI", "P34_F11_CONVEX_LONG",
    "P38_M8_PURE_LONG_HRP", "P39_PURE_LONG_ERC", "P39_GRAND_1X_IS_OPT", "P44_APEX_1X_IS_OPT",
    "P44_NO_CRYPTO_1X_OPT", "P47_A1_TRAD_1X_MDD25", "P47_A4_ALL_1X_MDD25", "P47_A5_ALL_1X_50_50",
    "P48_H6_CPPI_M12_25X", "P48_H10_CPPI_M12_28X",
]


# Declarative registry for all Phase 39–48+ flagship composite & Causal CPPI shadow strategies.
# Adding ANY future champion requires only 1 entry here (100% causal, auto-wired to IBIT/short/margin flags).
SHADOW_COMPOSITE_SPECS: Dict[str, Dict[str, object]] = {
    "P72_TRAD_FORTRESS_1X": {
        "weights": {"sec_clenow": 0.30, "sec_bal": 0.25, "ent": 0.25, "hm": 0.20},
        "regime_prefix": "P72_TRAD_FORT",
    },
    "P72_C2_TRAD_PLUS_SECBAL": {
        "weights": {"ent": 0.26, "sec_clenow": 0.24, "sec_bal": 0.18, "cl5": 0.12, "hm": 0.14, "x16": 0.06},
        "regime_prefix": "P72_C2_TRAD",
    },
    "P63_C3B_SEC_CPPI20": {
        "weights": {"sec_clenow": 0.32, "cl5": 0.18, "ibit_smooth": 0.25, "ibit": 0.25},
        "regime_prefix": "P63_C3B_CPPI20",
        "cppi": {"target_vol": 0.30, "max_gross": 2.00, "dd_brake_start": -0.08, "dd_brake_full": -0.18},
    },
    "P63_C1_SEC_APEX_1X": {
        "weights": {"ent": 0.28, "sec_clenow": 0.22, "ibit_smooth": 0.14, "ibit": 0.10, "hm": 0.14, "f4": 0.12},
        "regime_prefix": "P63_C1_SEC",
    },
    "P63_C2_TRAD_SEC_1X": {
        "weights": {"ent": 0.30, "sec_clenow": 0.30, "cl5": 0.16, "hm": 0.16, "x16": 0.08},
        "regime_prefix": "P63_C2_TRAD_SEC",
    },
    "P63_C3A_SEC_MDD25_1X": {
        "weights": {"sec_clenow": 0.32, "cl5": 0.18, "ibit_smooth": 0.25, "ibit": 0.25},
        "regime_prefix": "P63_C3A_SEC",
    },
    "P55_C1_APEX_US_1X": {
        "weights": {"ent": 0.28, "cl2": 0.14, "cl5": 0.10, "ibit": 0.22, "hm": 0.14, "f4": 0.12},
        "regime_prefix": "P55_C1_APEX",
    },
    "P55_C2_TRAD_1X_APEX": {
        "weights": {"ent": 0.30, "cl2": 0.24, "cl5": 0.20, "hm": 0.18, "x16": 0.08},
        "regime_prefix": "P55_C2_TRAD",
    },
    "P55_C3A_MDD25_1X": {
        "weights": {"cl2": 0.25, "cl5": 0.25, "ibit": 0.45, "hm": 0.05},
        "regime_prefix": "P55_C3A_1X",
    },
    "P55_C3B_MDD25_CPPI175": {
        "weights": {"cl2": 0.25, "cl5": 0.25, "ibit": 0.45, "hm": 0.05},
        "regime_prefix": "P55_C3B_CPPI175",
        "cppi": {"target_vol": 0.28, "max_gross": 1.75, "dd_brake_start": -0.08, "dd_brake_full": -0.18},
    },
    "P50_C1_APEX_US_1X": {
        "weights": {"ent": 0.30, "clenow": 0.20, "ibit": 0.22, "hm": 0.16, "f4": 0.12},
        "regime_prefix": "P50_C1_APEX",
    },
    "P50_C2_TRAD_1X_APEX": {
        "weights": {"clenow": 0.35, "ent": 0.35, "hm": 0.20, "x16": 0.10},
        "regime_prefix": "P50_C2_TRAD",
    },
    "P50_C3A_MDD25_1X": {
        "weights": {"clenow": 0.45, "ibit": 0.45, "hm": 0.10},
        "regime_prefix": "P50_C3A_1X",
    },
    "P50_C3B_MDD25_CPPI": {
        "weights": {"clenow": 0.45, "ibit": 0.45, "hm": 0.10},
        "regime_prefix": "P50_C3B_CPPI15",
        "cppi": {"target_vol": 0.26, "max_gross": 1.50, "dd_brake_start": -0.08, "dd_brake_full": -0.18},
    },
    "P49_E1_CLENOW_R2_1X": {
        "weights": {"clenow": 1.00},
        "regime_prefix": "P49_CLENOW_R2",
    },
    "P39_GRAND_1X_IS_OPT": {
        "weights": {"f11": 0.3778, "ibit": 0.2767, "ent": 0.1816, "x16": 0.1452, "f4": 0.0187},
        "regime_prefix": "P39_GRAND_1X",
    },
    "P39_PURE_LONG_ERC": {
        "weights": {"kal": 0.35, "hmm": 0.30, "ent": 0.15, "x16": 0.05, "f11": 0.15},
        "regime_prefix": "P39_PL_ERC",
    },
    "P40_NO_CRYPTO_FULL_1X": {
        "weights": {"ent": 0.4132, "x16": 0.2387, "f11": 0.2094, "f4": 0.1387},
        "regime_prefix": "P40_NOCRY_1X",
    },
    "P44_APEX_1X_IS_OPT": {
        "weights": {"ent": 0.38, "ibit": 0.22, "f11": 0.12, "f4": 0.10, "cta": 0.14, "x16": 0.04},
        "regime_prefix": "P44_APEX_1X",
    },
    "P44_APEX_ONLINE_HRP": {
        "weights": {"ent": 0.28, "x16": 0.22, "cta": 0.28, "ibit": 0.10, "f11": 0.07, "f4": 0.05},
        "regime_prefix": "P44_CRISIS_HRP",
    },
    "P44_NO_CRYPTO_1X_OPT": {
        "weights": {"ent": 0.36, "f11": 0.26, "cta": 0.24, "x16": 0.14},
        "regime_prefix": "P44_NOCRY_1X",
    },
    "P47_A1_TRAD_1X_MDD25": {
        "weights": {"f11": 0.75, "ent": 0.25},
        "regime_prefix": "P47_TRAD_MDD25",
    },
    "P47_A4_ALL_1X_MDD25": {
        "weights": {"f11": 0.50, "ibit": 0.35, "ent": 0.15},
        "regime_prefix": "P47_ALL_MDD25",
    },
    "P47_A5_ALL_1X_50_50": {
        "weights": {"f11": 0.50, "ibit": 0.50},
        "regime_prefix": "P47_50_50_1X",
    },
    "P48_H11_CPPI_TRAD_20X": {
        "weights": {"f11": 0.50, "x16": 0.50},
        "regime_prefix": "P48_CPPI_TRAD2X",
        "cppi": {"target_vol": 0.22, "max_gross": 2.00, "dd_brake_start": -0.08, "dd_brake_full": -0.18},
    },
    "P48_H6_CPPI_M12_25X": {
        "weights": {"ent": 0.5991, "ibit": 0.2432, "f4": 0.0904, "x16": 0.0395, "f11": 0.0278},
        "regime_prefix": "P48_CPPI_M12_25X",
        "cppi": {"target_vol": 0.22, "max_gross": 2.50, "dd_brake_start": -0.07, "dd_brake_full": -0.16},
    },
    "P48_H10_CPPI_M12_28X": {
        "weights": {"ent": 0.5991, "ibit": 0.2432, "f4": 0.0904, "x16": 0.0395, "f11": 0.0278},
        "regime_prefix": "P48_CPPI_M12_28X",
        "cppi": {"target_vol": 0.26, "max_gross": 2.80, "dd_brake_start": -0.09, "dd_brake_full": -0.20},
    },
}


def _compute_macro_cta_def_sleeve(etf_close: pd.DataFrame) -> Dict[str, float]:
    """Causal 1.0x crisis/inflation CTA sleeve over available macro ETFs (GLD/SLV/DBC/UUP/TLT/SHY)."""
    cands = [t for t in ("GLD", "SLV", "DBC", "UUP", "TLT") if t in etf_close.columns]
    if len(etf_close) < 130 or not cands:
        return {x11.SAFE: x15.MAX_TOTAL}
    raw: Dict[str, float] = {}
    for tk in cands:
        s = etf_close[tk].dropna()
        if len(s) < 130:
            continue
        p0, p21, p63, p126 = float(s.iloc[-1]), float(s.iloc[-22]), float(s.iloc[-64]), float(s.iloc[-127])
        tr = ((1.0 if p0 > p21 else 0.0) + (1.0 if p0 > p63 else 0.0) + (1.0 if p0 > p126 else 0.0)) / 3.0
        if tr >= 0.66:
            rv = float(s.pct_change().tail(20).std(ddof=1) * math.sqrt(252.0))
            raw[tk] = min(0.30, (0.025 / max(0.06, rv if math.isfinite(rv) else 0.14)) * tr)
    tot = sum(raw.values())
    if tot > x15.MAX_TOTAL:
        raw = {k: v * (x15.MAX_TOTAL / tot) for k, v in raw.items()}
    elif tot < x15.MAX_TOTAL:
        raw[x11.SAFE] = x15.MAX_TOTAL - tot
    return raw


MARGIN_SPREAD_ANN = 0.015  # IBKR Pro benchmark margin financing spread (^IRX + 1.50%/yr)


def _scale_x15_margin_14x(base_tgt: Dict[str, float], pv20: float | None = None) -> tuple[Dict[str, float], float]:
    """Read-only C5_LEV_14X_NOSHORT research overlay: scale active (non-SHY) X15_APEX weights 1.0x..1.4x by vol."""
    scale = 1.40
    if pv20 is not None and math.isfinite(pv20) and pv20 > 0.11:
        scale = max(1.0, min(1.40, 1.40 * (0.11 / pv20)))
    active_w = {k: v * scale for k, v in base_tgt.items() if k != x11.SAFE}
    tot_act = sum(active_w.values())
    if tot_act < x15.MAX_TOTAL:
        active_w[x11.SAFE] = x15.MAX_TOTAL - tot_act
    return active_w, scale


_P29_MONTHLY_CORE_CACHE: Dict[str, tuple] = {}
_P29_DAILY_SLEEVE_CACHE: Dict[str, tuple] = {}
_P34_SLEEVE_CACHE: Dict[str, tuple] = {}
_P49_SLEEVE_CACHE: Dict[str, tuple] = {}
_P51_SLEEVE_CACHE: Dict[str, tuple] = {}
_P60_SLEEVE_CACHE: Dict[str, tuple] = {}
_P70_SLEEVE_CACHE: Dict[str, tuple] = {}
_KAL_HMM_CACHE: Dict[str, tuple] = {}
_STOP_STAT_CACHE: Dict[str, tuple] = {}


def _compute_targets(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map, held, mode: str, pv20=None, ibit_series=None, cur_dd: float = 0.0):
    if mode in SHADOW_COMPOSITE_SPECS:
        spec = SHADOW_COMPOSITE_SPECS[mode]
        w_spec: Dict[str, float] = spec["weights"]  # type: ignore[assignment]
        asof_key = str(etf_close.index[-1].date()) if len(etf_close) else "NA"
        ym_key = asof_key  # Exact YYYY-MM-DD key prevents any cross-cadence intra-month cache lookahead!
        if ym_key not in _P29_MONTHLY_CORE_CACHE:
            base_tgt, base_diag = x15.compute_x15_targets(
                close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
                current_held=(), mode="X16_THERM", portfolio_vol_20d=None,
            )
            ent_w, ent_diag = ms.compute_entropy_copula_sleeve(etf_close, irx_pct, vix_series)
            core_ent = ms.blend_with_x16(base_tgt, ent_w, sleeve_weight=0.20)
            _P29_MONTHLY_CORE_CACHE[ym_key] = (core_ent, dict(base_diag), dict(ent_diag), dict(base_tgt))
        cached_core = _P29_MONTHLY_CORE_CACHE[ym_key]
        core_ent, diag, ent_diag = cached_core[0], dict(cached_core[1]), cached_core[2]
        base_tgt = cached_core[3] if len(cached_core) > 3 else core_ent
        if ("f4" in w_spec or "f11" in w_spec) and ym_key not in _P34_SLEEVE_CACHE:
            _P34_SLEEVE_CACHE[ym_key] = ms.compute_p34_convex_sleeves(close_stk, etf_close, sector_map)
        f4_ls_w, f11_w, _ = _P34_SLEEVE_CACHE.get(ym_key, ({}, {}, {}))
        legs = []
        if "x16" in w_spec:
            legs.append((base_tgt, float(w_spec["x16"])))
        if "ent" in w_spec:
            legs.append((core_ent, float(w_spec["ent"])))
        if ("kal" in w_spec or "hmm" in w_spec) and ym_key not in _KAL_HMM_CACHE:
            kal_w, _ = ms.compute_kalman_mahal_sleeve(etf_close, irx_pct, vix_series)
            hmm_w, _ = ms.compute_hmm_bayes_sleeve(etf_close, irx_pct, vix_series)
            _KAL_HMM_CACHE[ym_key] = (
                ms.blend_with_x16(base_tgt, kal_w, sleeve_weight=0.20),
                ms.blend_with_x16(base_tgt, hmm_w, sleeve_weight=0.20),
            )
        if "kal" in w_spec:
            legs.append((_KAL_HMM_CACHE[ym_key][0], float(w_spec["kal"])))
        if "hmm" in w_spec:
            legs.append((_KAL_HMM_CACHE[ym_key][1], float(w_spec["hmm"])))
        if "ibit" in w_spec:
            ib_w, ib_diag = x15.apply_ibit_trend_satellite({x11.SAFE: x15.MAX_TOTAL}, ibit_series, weight=1.0)
            legs.append((ib_w, float(w_spec["ibit"])))
            diag.update(ib_diag)
        if "ibit_smooth" in w_spec:
            legs.append((ms.compute_p57_smooth_ibit_sleeve(ibit_series, etf_close), float(w_spec["ibit_smooth"])))
        if "sec_clenow" in w_spec:
            if ym_key not in _P60_SLEEVE_CACHE:
                _P60_SLEEVE_CACHE[ym_key] = ms.compute_p60_sec_canslim_clenow_sleeve(close_stk, etf_close, vix_series)
            legs.append((_P60_SLEEVE_CACHE[ym_key][0], float(w_spec["sec_clenow"])))
            diag.update(_P60_SLEEVE_CACHE[ym_key][1])
        if "sec_bal" in w_spec:
            if ym_key not in _P70_SLEEVE_CACHE:
                _P70_SLEEVE_CACHE[ym_key] = ms.compute_p70_sector_balanced_clenow_sleeve(close_stk, etf_close, sector_map, vix_series)
            legs.append((_P70_SLEEVE_CACHE[ym_key][0], float(w_spec["sec_bal"])))
            diag.update(_P70_SLEEVE_CACHE[ym_key][1])
        if "f4" in w_spec:
            legs.append((f4_ls_w, float(w_spec["f4"])))
        if "f11" in w_spec:
            legs.append((f11_w, float(w_spec["f11"])))
        if "cta" in w_spec:
            legs.append((_compute_macro_cta_def_sleeve(etf_close), float(w_spec["cta"])))
        if ("clenow" in w_spec or "hm" in w_spec) and ym_key not in _P49_SLEEVE_CACHE:
            cl_w, cl_diag = ms.compute_p49_clenow_r2_sleeve(close_stk, etf_close, vix_series)
            hm_w = ms.compute_p49_hard_money_sleeve(etf_close)
            _P49_SLEEVE_CACHE[ym_key] = (cl_w, hm_w, cl_diag)
        if "clenow" in w_spec:
            legs.append((_P49_SLEEVE_CACHE[ym_key][0], float(w_spec["clenow"])))
            diag.update(_P49_SLEEVE_CACHE[ym_key][2])
        if "hm" in w_spec:
            legs.append((_P49_SLEEVE_CACHE[ym_key][1], float(w_spec["hm"])))
        if ("cl2" in w_spec or "cl5" in w_spec) and ym_key not in _P51_SLEEVE_CACHE:
            _P51_SLEEVE_CACHE[ym_key] = ms.compute_p51_clenow_hyper_sleeves(close_stk, etf_close, sector_map, vix_series)
        if "cl2" in w_spec:
            legs.append((_P51_SLEEVE_CACHE[ym_key][0], float(w_spec["cl2"])))
            diag.update(_P51_SLEEVE_CACHE[ym_key][2])
        if "cl5" in w_spec:
            legs.append((_P51_SLEEVE_CACHE[ym_key][1], float(w_spec["cl5"])))

        tgt = ms.blend_signed_sleeves(legs)
        cppi = spec.get("cppi")
        if isinstance(cppi, dict):
            # Strictly causal CPPI drawdown-braked vol scaling (uses realized pv20 & cur_dd <= 0!)
            t_vol = float(cppi.get("target_vol", 0.22))
            max_g = float(cppi.get("max_gross", 2.0))
            dd_start = float(cppi.get("dd_brake_start", -0.07))
            dd_full = float(cppi.get("dd_brake_full", -0.16))
            vol_est = float(pv20) if (pv20 is not None and math.isfinite(pv20) and pv20 > 0.04) else 0.12
            raw_g = min(max_g, max(0.50, t_vol / vol_est))
            if cur_dd < dd_start:
                frac = max(0.0, min(1.0, (cur_dd - dd_full) / max(1e-6, dd_start - dd_full)))
                scale = 0.45 + frac * (raw_g - 0.45)
            else:
                scale = raw_g
            # Scale risky assets by `scale`; any idle below 0.98 parks in SHY
            risky = {k: v * scale for k, v in tgt.items() if k != x11.SAFE}
            gross_r = sum(abs(v) for v in risky.values())
            if gross_r < x15.MAX_TOTAL:
                risky[x11.SAFE] = x15.MAX_TOTAL - gross_r
            tgt = risky
            diag["cppi_scale"] = round(scale, 3)
            diag["cppi_cur_dd_pct"] = round(cur_dd * 100.0, 2)
        elif "f4" not in w_spec:
            tgt = {k: v for k, v in tgt.items() if v > 1e-4}
            tot_w = sum(tgt.values())
            if tot_w > x15.MAX_TOTAL:
                tgt = {k: v * (x15.MAX_TOTAL / tot_w) for k, v in tgt.items()}
        diag.update(ent_diag)
        diag["mode"] = mode
        diag["regime"] = f"{spec.get('regime_prefix', mode)}_{diag.get('regime', 'AUTO')}"
        return tgt, diag
    if mode in ("P38_M12_ELITE5_1X", "P38_M8_PURE_LONG_HRP"):
        asof_key = str(etf_close.index[-1].date()) if len(etf_close) else "NA"
        ym_key = asof_key  # Exact YYYY-MM-DD key prevents any cross-cadence intra-month cache lookahead!
        if ym_key not in _P29_MONTHLY_CORE_CACHE:
            base_tgt, base_diag = x15.compute_x15_targets(
                close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
                current_held=(), mode="X16_THERM", portfolio_vol_20d=None,
            )
            ent_w, ent_diag = ms.compute_entropy_copula_sleeve(etf_close, irx_pct, vix_series)
            core_ent = ms.blend_with_x16(base_tgt, ent_w, sleeve_weight=0.20)
            _P29_MONTHLY_CORE_CACHE[ym_key] = (core_ent, dict(base_diag), dict(ent_diag), dict(base_tgt))
        cached_core = _P29_MONTHLY_CORE_CACHE[ym_key]
        core_ent, diag, ent_diag = cached_core[0], dict(cached_core[1]), cached_core[2]
        base_tgt = cached_core[3] if len(cached_core) > 3 else core_ent
        if ym_key not in _P34_SLEEVE_CACHE:
            _P34_SLEEVE_CACHE[ym_key] = ms.compute_p34_convex_sleeves(close_stk, etf_close, sector_map)
        f4_ls_w, f11_w, p34_diag = _P34_SLEEVE_CACHE[ym_key]
        if mode == "P38_M12_ELITE5_1X":
            ib_w, ib_diag = x15.apply_ibit_trend_satellite({x11.SAFE: x15.MAX_TOTAL}, ibit_series, weight=1.0)
            tgt = ms.blend_signed_sleeves([
                (core_ent, 0.5991),
                (ib_w, 0.2432),
                (f4_ls_w, 0.0904),
                (base_tgt, 0.0395),
                (f11_w, 0.0278),
            ])
            diag.update(ent_diag)
            diag.update(ib_diag)
            diag["mode"] = mode
            diag["regime"] = f"ELITE5_1X_{diag.get('regime', 'AUTO')}"
            return tgt, diag
        else:
            kal_w, _ = ms.compute_kalman_mahal_sleeve(etf_close, irx_pct, vix_series)
            hmm_w, _ = ms.compute_hmm_bayes_sleeve(etf_close, irx_pct, vix_series)
            core_kal = ms.blend_with_x16(base_tgt, kal_w, sleeve_weight=0.20)
            core_hmm = ms.blend_with_x16(base_tgt, hmm_w, sleeve_weight=0.20)
            tgt = ms.blend_signed_sleeves([
                (base_tgt, 0.2743),
                (core_ent, 0.2333),
                (core_kal, 0.1920),
                (core_hmm, 0.2098),
                (f11_w, 0.0906),
            ])
            tgt = {k: v for k, v in tgt.items() if v > 1e-4}
            tot_w = sum(tgt.values())
            if tot_w > x15.MAX_TOTAL:
                tgt = {k: v * (x15.MAX_TOTAL / tot_w) for k, v in tgt.items()}
            diag["mode"] = mode
            diag["regime"] = f"PURE_LONG_HRP_{diag.get('regime', 'AUTO')}"
            return tgt, diag
    if mode in ("P34_F11_CONVEX_LONG", "P34_F4_CONVEX_LS"):
        asof_key = str(etf_close.index[-1].date()) if len(etf_close) else "NA"
        ym_key = asof_key  # Exact YYYY-MM-DD key prevents any cross-cadence intra-month cache lookahead!
        if ym_key not in _P34_SLEEVE_CACHE:
            _P34_SLEEVE_CACHE[ym_key] = ms.compute_p34_convex_sleeves(close_stk, etf_close, sector_map)
        f4_ls_w, f11_w, p34_diag = _P34_SLEEVE_CACHE[ym_key]
        spy_s = etf_close["SPY"].ffill()
        is_bull = bool(len(spy_s) >= 200 and float(spy_s.iloc[-1]) > float(spy_s.tail(200).mean()))
        tgt = f4_ls_w if mode == "P34_F4_CONVEX_LS" else f11_w
        diag = {
            "mode": mode,
            "regime": "MARKET_NEUTRAL_LS" if mode == "P34_F4_CONVEX_LS" else ("BULL_CONVEX_TOP15" if is_bull else "BEAR_SHIELD"),
            "is_bull": is_bull,
            "is_rate_hike": False,
            "vol_cap": 0.25,
            **p34_diag,
        }
        return tgt, diag
    if mode == "X15_LEV14":
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X15_APEX", portfolio_vol_20d=pv20,
        )
        scaled_tgt, scale = _scale_x15_margin_14x(base_tgt, pv20=pv20)
        diag = dict(diag)
        diag["margin_scale"] = round(scale, 3)
        diag["gross_leverage"] = round(sum(scaled_tgt.values()), 3)
        return scaled_tgt, diag
    if mode == "X16_THERM_IBIT5":
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X16_THERM", portfolio_vol_20d=pv20,
        )
        tgt, ib_diag = x15.apply_ibit_trend_satellite(base_tgt, ibit_series, weight=0.05)
        diag = dict(diag)
        diag.update(ib_diag)
        diag["mode"] = "X16_THERM_IBIT5"
        return tgt, diag
    if mode in ("P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P", "P32_BARBELL_CPPI"):
        asof_key = str(etf_close.index[-1].date()) if len(etf_close) else "NA"
        ym_key = asof_key  # Exact YYYY-MM-DD key prevents any cross-cadence intra-month cache lookahead!
        if ym_key not in _P29_MONTHLY_CORE_CACHE:
            base_tgt, base_diag = x15.compute_x15_targets(
                close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
                current_held=(), mode="X16_THERM", portfolio_vol_20d=None,
            )
            ent_w, ent_diag = ms.compute_entropy_copula_sleeve(etf_close, irx_pct, vix_series)
            core_ent = ms.blend_with_x16(base_tgt, ent_w, sleeve_weight=0.20)
            _P29_MONTHLY_CORE_CACHE[ym_key] = (core_ent, dict(base_diag), dict(ent_diag), dict(base_tgt))
        _mc = _P29_MONTHLY_CORE_CACHE[ym_key]
        core_ent, diag, ent_diag = _mc[0], _mc[1], _mc[2]

        if asof_key not in _P29_DAILY_SLEEVE_CACHE:
            stat_w, stat_diag = ms.compute_p29_statarb_rev_sleeve(close_stk, sector_map)
            pead_ls_w, pead_diag = ms.compute_p29_sec_pead_ls_sleeve(close_stk)
            cta_w, cta_diag = ms.compute_p29_crisis_cta_sleeve(etf_close)
            ib_w, ib_diag = x15.apply_ibit_trend_satellite({x11.SAFE: x15.MAX_TOTAL}, ibit_series, weight=1.0)
            p29_tgt = ms.blend_signed_sleeves([
                (core_ent, 0.4973),
                (stat_w, 0.2587),
                (ib_w, 0.1807),
                (pead_ls_w, 0.0356),
                (cta_w, 0.0185),
            ])
            l3_tgt: Dict[str, float] = {}
            for w_map, sc in ((core_ent, 1.00), (stat_w, 0.35), (ib_w, 0.25)):
                for k, v in w_map.items():
                    if abs(v) > 1e-6:
                        l3_tgt[k] = l3_tgt.get(k, 0.0) + sc * v
            l3_tgt = {k: v for k, v in l3_tgt.items() if abs(v) >= 0.004}
            l3_g = sum(abs(v) for v in l3_tgt.values())
            if l3_g > 1.60:
                l3_tgt = {k: v * (1.60 / l3_g) for k, v in l3_tgt.items()}
            _P29_DAILY_SLEEVE_CACHE[asof_key] = (
                p29_tgt, l3_tgt, ib_w, dict(stat_diag), dict(pead_diag), dict(cta_diag), dict(ib_diag),
            )
        p29_tgt, l3_tgt, ib_w, stat_diag, pead_diag, cta_diag, ib_diag = _P29_DAILY_SLEEVE_CACHE[asof_key]

        # D2 Min-MDD 3.2% vol-shield: scale risky legs to ~42% (capped 0.15..0.60 by pv20) & park rest in SHY
        d2_scale = 0.42 if (pv20 is None or not math.isfinite(pv20) or pv20 <= 1e-4) else max(0.15, min(0.60, 0.032 / max(pv20, 0.032)))
        d2_tgt = {k: v * d2_scale for k, v in p29_tgt.items()}
        d2_rem = max(0.0, x15.MAX_TOTAL - sum(abs(v) for v in d2_tgt.values()))
        if d2_rem > 0.005:
            d2_tgt[x11.SAFE] = d2_tgt.get(x11.SAFE, 0.0) + d2_rem

        if mode == "P29_REAL_IS_OPT":
            tgt = p29_tgt
        elif mode == "D2_P29_VOL3_SHIELD":
            tgt = d2_tgt
        elif mode == "L3_PORTSTACK_16X":
            tgt = l3_tgt
        elif mode == "FUSION_D_ELITE_4P":
            # 30% P29 + 30% L3(1.6x) + 15% IBIT Trend + 25% D2 Shield (net avg gross ~1.10x)
            tgt = {}
            for w_map, sc in ((p29_tgt, 0.30), (l3_tgt, 0.30), (ib_w, 0.15), (d2_tgt, 0.25)):
                for k, v in w_map.items():
                    if abs(v) > 1e-6:
                        tgt[k] = tgt.get(k, 0.0) + sc * v
            tgt = {k: v for k, v in tgt.items() if abs(v) >= 0.004}
        else:
            # P32_BARBELL_CPPI: Strict 1.0x zero-leverage Barbell (avg 69% D2 Shield + 31% Dual Rocket [65% IBIT + 35% Top10 Leaders])
            r1_w, r1_diag = ms.compute_r1_top10_leaders_sleeve(close_stk, etf_close)
            # Dynamic cushion proxy via realized vol (calm -> 42% rocket; elevated vol -> 18% rocket)
            rw = 0.35 if (pv20 is None or not math.isfinite(pv20)) else max(0.15, min(0.45, 0.45 * (0.065 / max(pv20, 0.065))))
            tgt = ms.blend_signed_sleeves([
                (d2_tgt, 1.0 - rw),
                (ib_w, rw * 0.65),
                (r1_w, rw * 0.35),
            ])
            diag = dict(diag)
            diag.update(r1_diag)

        diag = dict(diag)
        diag.update(ent_diag)
        diag.update(stat_diag)
        diag.update(pead_diag)
        diag.update(cta_diag)
        diag.update(ib_diag)
        diag["mode"] = mode
        diag["gross_leverage"] = round(sum(abs(v) for v in tgt.values()), 3)
        return tgt, diag
    if mode == "X16_CRYPTO_PEAD":
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X16_THERM", portfolio_vol_20d=pv20,
        )
        ent_w, ent_diag = ms.compute_entropy_copula_sleeve(etf_close, irx_pct, vix_series)
        core_ent = ms.blend_with_x16(base_tgt, ent_w, sleeve_weight=0.20)
        pead_w, pead_diag = ms.compute_sec_pead_sleeve(close_stk)
        # 65% X16_ENTROPY20 + 20% SEC PEAD + 15% IBIT Trend Satellite (strictly 1.0x zero leverage!)
        core_plus_pead = ms.blend_with_x16(core_ent, pead_w, sleeve_weight=0.20 / 0.85)
        tgt, ib_diag = x15.apply_ibit_trend_satellite(core_plus_pead, ibit_series, weight=0.15)
        diag = dict(diag)
        diag.update(ent_diag)
        diag.update(pead_diag)
        diag.update(ib_diag)
        diag["mode"] = "X16_CRYPTO_PEAD"
        return tgt, diag
    if mode in ("X16_KALMAN20", "X16_ENTROPY20", "X16_HMM20"):
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X16_THERM", portfolio_vol_20d=pv20,
        )
        if mode == "X16_KALMAN20":
            sl_w, sl_diag = ms.compute_kalman_mahal_sleeve(etf_close, irx_pct, vix_series)
        elif mode == "X16_ENTROPY20":
            sl_w, sl_diag = ms.compute_entropy_copula_sleeve(etf_close, irx_pct, vix_series)
        else:
            sl_w, sl_diag = ms.compute_hmm_bayes_sleeve(etf_close, irx_pct, vix_series)
        merged = ms.blend_with_x16(base_tgt, sl_w, sleeve_weight=0.20)
        diag = dict(diag)
        diag.update(sl_diag)
        diag["mode"] = mode
        return merged, diag
    if mode == "X16_THERM_AR":
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X16_THERM", portfolio_vol_20d=pv20,
        )
        ar_cols = [c for c in ("SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "GLD", "SLV", "DBC", "TLT", "IEF", "TIP", "LQD", "UUP") if c in etf_close.columns]
        ar_shift_val = 0.0
        throttle_on = False
        if len(ar_cols) >= 6 and len(etf_close) >= 260:
            rdf = etf_close[ar_cols].ffill().pct_change().fillna(0.0).values
            T_len = len(rdf)
            win = 126
            ar_vals = []
            # Compute trailing 260-day AR series (strictly causal up to last bar)
            start_i = max(win, T_len - 270)
            for idx_i in range(start_i, T_len):
                w_sub = rdf[idx_i - win : idx_i]
                sd = np.std(w_sub, axis=0, ddof=1)
                v_m = sd > 1e-8
                if int(v_m.sum()) >= 6:
                    cmat = np.nan_to_num(np.corrcoef(w_sub[:, v_m], rowvar=False), nan=0.0)
                    np.fill_diagonal(cmat, 1.0)
                    ev = np.sort(np.maximum(np.linalg.eigvalsh(cmat), 1e-12))[::-1]
                    ar_vals.append(float(ev[:3].sum() / ev.sum()))
            if len(ar_vals) >= 60:
                arr = np.asarray(ar_vals, dtype=float)
                ar15 = float(np.mean(arr[-15:]))
                ar_mu = float(np.mean(arr[-252:]))
                ar_sd = max(float(np.std(arr[-252:], ddof=1)), 0.01)
                ar_shift_val = (ar15 - ar_mu) / ar_sd
                throttle_on = ar_shift_val > 1.5
        tgt = dict(base_tgt)
        if throttle_on:
            tgt = {k: v * 0.80 for k, v in base_tgt.items()}
            tgt[x11.SAFE] = tgt.get(x11.SAFE, 0.0) + 0.20 * x15.MAX_TOTAL
        diag = dict(diag)
        diag["mode"] = "X16_THERM_AR"
        diag["ar_shift_sigma"] = round(ar_shift_val, 2)
        diag["ar_throttle_active"] = throttle_on
        return tgt, diag
    if mode == "X16_DEF_CTA20":
        base_tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode="X16_THERM", portfolio_vol_20d=pv20,
        )
        # 20% Pure 0%-Equity Macro CTA Trend sleeve (GLD/SLV/DBC/UUP + non-hike TLT/IEF/TIP, inv-vol weighted, else SHY)
        is_hike = bool(diag.get("is_rate_hike", False))
        cands = ["GLD", "SLV", "DBC", "UUP"] + ([] if is_hike else ["TLT", "IEF", "TIP"])
        iv: Dict[str, float] = {}
        for tk in cands:
            if tk in etf_close.columns:
                s = etf_close[tk].dropna()
                if len(s) >= 150:
                    sma150 = float(s.iloc[-150:].mean())
                    r63 = float(s.iloc[-1] / s.iloc[-64] - 1.0)
                    v60 = float(s.pct_change().iloc[-60:].std() * math.sqrt(252.0))
                    if float(s.iloc[-1]) > sma150 and r63 > 0.0 and math.isfinite(v60):
                        iv[tk] = 1.0 / max(v60, 0.04)
        cta_w: Dict[str, float] = {}
        if iv:
            tot_iv = sum(iv.values())
            cta_w = {k: (v / tot_iv) * x15.MAX_TOTAL for k, v in iv.items()}
        else:
            cta_w = {x11.SAFE: x15.MAX_TOTAL}
        merged: Dict[str, float] = {}
        for k, w in base_tgt.items():
            merged[k] = merged.get(k, 0.0) + 0.80 * w
        for k, w in cta_w.items():
            merged[k] = merged.get(k, 0.0) + 0.20 * w
        diag = dict(diag)
        diag["mode"] = "X16_DEF_CTA20"
        return merged, diag
    if mode in x15.X15_MODES or mode in x15.SHADOW_ONLY_MODES:
        return x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode=mode, portfolio_vol_20d=pv20,
        )
    if mode in x14.X14_MODES:
        return x14.compute_x14_targets(
            close_stk, vol_stk, etf_close, irx_pct, vix_series, sector_map,
            current_held=held, mode=mode, portfolio_vol_20d=pv20,
        )
    if mode in x12.X12_MODES:
        return x12.compute_x12_targets(
            close_stk, etf_close, irx_pct, sector_map,
            current_held=held, mode=mode, portfolio_vol_20d=pv20,
        )
    return x11.compute_x11_targets(
        close_stk, open_stk, etf_close, irx_pct, sector_map,
        current_held=held, mode=mode, portfolio_vol_20d=pv20,
    )


def _simulate_shadow_ytd(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    mode: str,
    start_date: str = "2026-01-02",
    slippage_bps: float = 20.0,
    ibit_series: pd.Series | None = None,
) -> Dict[str, object]:
    """Strictly causal T+1 monthly-rebalance + daily stop shadow simulation from start_date to latest."""
    dates = etf_close.index
    start_idx = int(dates.searchsorted(pd.Timestamp(start_date)))
    if start_idx < 260 or start_idx >= len(dates) - 2:
        return {"ytd_return_pct": None, "ytd_sharpe": None, "ytd_mdd_pct": None, "nav_points": []}

    all_close = pd.concat([close_stk, etf_close], axis=1)
    ibit_modes = (
        "X16_THERM_IBIT5", "X16_CRYPTO_PEAD", "P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD",
        "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P", "P32_BARBELL_CPPI", "P38_M12_ELITE5_1X",
        *[k for k, v in SHADOW_COMPOSITE_SPECS.items() if ("ibit" in (v.get("weights") or {}) or "ibit_smooth" in (v.get("weights") or {}))],
    )
    if mode in ibit_modes and ibit_series is not None and len(ibit_series.dropna()):
        all_close["IBIT"] = ibit_series.reindex(dates)
    all_close = all_close.loc[:, ~all_close.columns.duplicated()]
    # Precompute O(1) lookup arrays for fast daily mark-to-market & stop checks (100% identical math, 20x faster!)
    cache_sig = f"{len(close_stk)}x{close_stk.shape[1]}"
    if cache_sig not in _STOP_STAT_CACHE:
        c_arr = close_stk.to_numpy(dtype=float)
        v60_df = close_stk.pct_change().rolling(60, min_periods=20).std() * math.sqrt(252.0)
        hi20_df = close_stk.rolling(20, min_periods=1).max()
        stk_col_map = {c: i for i, c in enumerate(close_stk.columns)}
        _STOP_STAT_CACHE[cache_sig] = (c_arr, v60_df.to_numpy(dtype=float), hi20_df.to_numpy(dtype=float), stk_col_map)
    stk_c_arr, stk_v60_arr, stk_hi20_arr, stk_col_map = _STOP_STAT_CACHE[cache_sig]
    all_c_arr = all_close.to_numpy(dtype=float)
    all_col_map = {c: i for i, c in enumerate(all_close.columns)}

    # Rebalance at month-ends + start_idx - 1 (initial signal before first YTD session)
    # For Phase 29/31/32 multi-asset/stat-arb shadow challengers ONLY, rebalance every 5 trading days
    # so short-term stat-arb, weekly IBIT trend, and vol-managed shield run at their native cadence
    # (NEVER affects frozen X16_THERM or the classic 24 monthly-rebalance strategies!).
    p29_native_cadence_modes = (
        "P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P",
        "P32_BARBELL_CPPI", "P38_M12_ELITE5_1X",
        *[k for k, v in SHADOW_COMPOSITE_SPECS.items() if ("ibit" in (v.get("weights") or {}) or "ibit_smooth" in (v.get("weights") or {}))],
    )
    rebal_set = {start_idx - 1}
    if mode in p29_native_cadence_modes:
        for i in range(start_idx, len(dates) - 1):
            if ((i - (start_idx - 1)) % 5 == 0) or (dates[i].month != dates[i + 1].month):
                rebal_set.add(i)
    else:
        for i in range(start_idx, len(dates) - 1):
            if dates[i].month != dates[i + 1].month:
                rebal_set.add(i)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015)
    etf_set = set(etf_close.columns) | ({"IBIT"} if mode in ibit_modes else set())

    nav = 50000.0
    weights: Dict[str, float] = {}
    pending_tgt: Dict[str, float] | None = None
    nav_series: List[float] = []
    nav_dates: List[str] = []
    port_rets: List[float] = []
    trades = 0
    bear_streak = 0
    p29_family = (
        "P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P",
        "P32_BARBELL_CPPI", "P38_M12_ELITE5_1X", "P38_M8_PURE_LONG_HRP",
        *SHADOW_COMPOSITE_SPECS.keys(),
    )
    cppi_modes = {k for k, v in SHADOW_COMPOSITE_SPECS.items() if isinstance(v.get("cppi"), dict)}
    is_x15_margin = mode in ("X15_LEV14", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P") or mode in cppi_modes
    nav_peak = 50000.0
    is_x16_shadow = mode in x15.SHADOW_ONLY_MODES or mode.startswith("X16_") or mode in p29_family
    is_x16_shield = mode == "X16_SHIELD"
    is_x15 = mode in x15.X15_MODES or is_x15_margin or is_x16_shadow
    stop_cooldown: Dict[str, int] = {}
    is_x14 = mode in x14.X14_MODES
    is_x12 = mode in x12.X12_MODES
    deadband = (
        x15.deadband_for_mode("X15_APEX" if mode == "X15_LEV14" else ("X16_THERM" if (mode.startswith("X16_") or mode in p29_family) else mode))
        if is_x15
        else (x14.deadband_for_mode(mode) if is_x14 else (x12.REBALANCE_DEADBAND if is_x12 else 0.0))
    )

    for t in range(start_idx - 1, len(dates)):
        # Execute pending T+1 target weights at open of session t (cost = slippage_bps * turnover)
        if pending_tgt is not None:
            eff_tgt = dict(pending_tgt)
            if deadband > 0 and weights:
                for k in list(set(weights) | set(eff_tgt)):
                    cw = weights.get(k, 0.0)
                    tw = eff_tgt.get(k, 0.0)
                    if tw > 0 and cw > 0 and abs(tw - cw) < deadband:
                        eff_tgt[k] = cw
            turnover = 0.5 * sum(
                abs(eff_tgt.get(k, 0.0) - weights.get(k, 0.0))
                for k in set(eff_tgt) | set(weights)
            )
            nav *= 1.0 - turnover * (slippage_bps / 10000.0)
            if turnover > 0.02:
                trades += 1
            weights = dict(eff_tgt)
            pending_tgt = None

        # Mark-to-market daily return from t-1 to t (charging IBKR ^IRX + 1.50%/yr when gross > 1.0)
        if t >= start_idx:
            day_ret = 0.0
            for tk, w in weights.items():
                ci = all_col_map.get(tk)
                if ci is not None:
                    c_now = float(all_c_arr[t, ci])
                    c_prv = float(all_c_arr[t - 1, ci])
                    if math.isfinite(c_now) and math.isfinite(c_prv) and c_prv > 0:
                        day_ret += w * (c_now / c_prv - 1.0)
            long_gross = sum(w for w in weights.values() if w > 0)
            short_gross = sum(abs(w) for w in weights.values() if w < 0)
            rf_t = float(irx_pct.iloc[t]) / 100.0 if (len(irx_pct) > t and math.isfinite(float(irx_pct.iloc[t]))) else 0.04
            if long_gross > 1.0:
                day_ret -= (long_gross - 1.0) * (rf_t + MARGIN_SPREAD_ANN) / 252.0
            if short_gross > 1e-6:
                # Realistic IBKR Pro short borrow (75 bps/yr) + short-proceeds rebate (max(0, ^IRX - 50 bps))
                short_rebate = max(0.0, rf_t - 0.0050)
                day_ret += short_gross * (short_rebate - 0.0075) / 252.0
            nav *= 1.0 + day_ret
            if nav > nav_peak:
                nav_peak = nav
            port_rets.append(day_ret)
            nav_series.append(round(nav, 2))
            nav_dates.append(str(dates[t].date()))

        is_bull_t = bool(spy_bull.iloc[t])
        bear_streak = 0 if is_bull_t else (bear_streak + 1)

        # Generate next-open signal at close of session t (CPPI modes also re-check weekly every 5d!)
        is_cppi_check = (mode in cppi_modes) and ((t - (start_idx - 1)) % 5 == 0)
        if (t in rebal_set or is_cppi_check) and t < len(dates) - 1:
            pv20 = float(np.std(port_rets[-20:], ddof=1) * np.sqrt(252.0)) if len(port_rets) >= 20 else None
            cur_dd = (nav / nav_peak - 1.0) if nav_peak > 0 else 0.0
            held = [k for k in weights if k not in etf_set]
            tgt, _ = _compute_targets(
                close_stk.iloc[: t + 1],
                open_stk.iloc[: t + 1],
                vol_stk.iloc[: t + 1],
                etf_close.iloc[: t + 1],
                irx_pct.iloc[: t + 1],
                vix_series.iloc[: t + 1],
                sector_map,
                held=held,
                mode=mode,
                pv20=pv20,
                ibit_series=(ibit_series.iloc[: t + 1] if ibit_series is not None else None),
                cur_dd=cur_dd,
            )
            pending_tgt = tgt
        elif t < len(dates) - 1 and weights:
            # Daily vol-adaptive stop & 3-day confirmed bear-purge check on open stock positions
            new_w = dict(weights)
            changed = False
            purge_now = mode.startswith(("X11", "X12", "X14", "X15", "X16")) and (not is_bull_t) and (bear_streak >= 3)
            stopped_now: List[str] = []
            freed_total = 0.0
            for tk in list(weights.keys()):
                if tk in etf_set or weights.get(tk, 0.0) <= 0.0:
                    continue
                sj = stk_col_map.get(tk)
                if sj is None:
                    continue
                c_now_s = float(stk_c_arr[t, sj])
                v60 = float(stk_v60_arr[t, sj])
                hi20 = float(stk_hi20_arr[t, sj])
                if not (math.isfinite(c_now_s) and math.isfinite(v60) and math.isfinite(hi20)):
                    continue
                stop_ratio = (
                    x15.vol_adaptive_stop_ratio(v60, is_bull_t)
                    if is_x15
                    else (
                        x14.vol_adaptive_stop_ratio(v60, is_bull_t)
                        if is_x14
                        else (x12.vol_adaptive_stop_ratio(v60, is_bull_t) if is_x12 else x11.vol_adaptive_stop_ratio(v60, is_bull_t))
                    )
                )
                line = hi20 * stop_ratio
                if c_now_s < line or purge_now:
                    freed = new_w.pop(tk)
                    stopped_now.append(tk)
                    stop_cooldown[tk] = t + 20
                    freed_total += freed
                    rem_tot = sum(new_w.values())
                    if rem_tot < x15.MAX_TOTAL:
                        new_w[x11.SAFE] = new_w.get(x11.SAFE, 0.0) + min(freed, x15.MAX_TOTAL - rem_tot)
                    changed = True
            # R80 M2: in a confirmed bull, immediately redeploy stop-out capital into top fresh COMP_PEAD leader(s)
            if is_x16_shield and changed and is_bull_t and (not purge_now) and freed_total >= 0.01:
                excl = {k for k in new_w if k not in etf_set} | set(stopped_now) | {k for k, u in stop_cooldown.items() if u > t}
                repl = x15.pick_fresh_leaders(
                    close_stk.iloc[: t + 1], vol_stk.iloc[: t + 1], etf_close.iloc[: t + 1], sector_map, excl, freed_total,
                )
                shy_now = new_w.get(x11.SAFE, 0.0) - min(freed_total, new_w.get(x11.SAFE, 0.0))
                if shy_now > 1e-6:
                    new_w[x11.SAFE] = shy_now
                else:
                    new_w.pop(x11.SAFE, None)
                for rtk, rw in repl.items():
                    new_w[rtk] = new_w.get(rtk, 0.0) + rw
            if changed:
                pending_tgt = new_w

    if not nav_series:
        return {"ytd_return_pct": None, "ytd_sharpe": None, "ytd_mdd_pct": None, "nav_points": []}

    arr = np.array(nav_series, dtype=float)
    peak = np.maximum.accumulate(arr)
    mdd = float(np.min(arr / peak - 1.0))
    rets = np.array(port_rets, dtype=float)
    vol = float(np.std(rets, ddof=1) * np.sqrt(252.0)) if len(rets) > 10 else 0.0
    ann_ret = float((arr[-1] / 50000.0) ** (252.0 / len(rets)) - 1.0)
    rf_ann = float(irx_pct.iloc[-1]) / 100.0 if len(irx_pct) else 0.04
    sharpe = (ann_ret - rf_ann) / vol if vol > 1e-8 else 0.0

    # Sample weekly points for compact dashboard payload
    pts = [{"date": nav_dates[i], "nav": nav_series[i]} for i in range(0, len(nav_dates), 5)]
    if pts[-1]["date"] != nav_dates[-1]:
        pts.append({"date": nav_dates[-1], "nav": nav_series[-1]})

    return {
        "ytd_return_pct": round((arr[-1] / 50000.0 - 1.0) * 100.0, 2),
        "ytd_end_nav": round(float(arr[-1]), 2),
        "ytd_sharpe": round(sharpe, 3),
        "ytd_mdd_pct": round(mdd * 100.0, 2),
        "ytd_rebalances": trades,
        "nav_points": pts,
    }


def _apply_unadjusted_ex_dividends(
    close_all: pd.DataFrame,
    open_all: pd.DataFrame,
    div_json_path: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, List[Dict[str, object]]]:
    """Heal temporary Yahoo Finance ex-dividend backfill lag on Total-Return shadow series.

    Uses standard CRSP backward adjustment strictly when the observed ex-date drop matches
    an unadjusted payout (obs_ret <= -0.55 * div_yield). Automatically becomes a no-op as
    soon as Yahoo back-adjusts historical prices, preventing double-counting.
    Read-only to shadow_race.py; never modifies X16_THERM live trading or CSV ledgers.
    """
    events: Dict[tuple[str, str], Dict[str, object]] = {}
    div_path = div_json_path if div_json_path is not None else (ROOT / "dashboard" / "data" / "holding_dividends.json")
    if div_path.exists():
        try:
            raw = json.loads(div_path.read_text(encoding="utf-8"))
            for ev in raw.get("events") or []:
                tk = str(ev.get("ticker") or "").strip().upper()
                exd = str(ev.get("ex_date") or "").strip()[:10]
                amt = float(ev.get("dividend_per_share") or ev.get("amount_per_share") or ev.get("amount") or 0.0)
                if tk and exd and amt > 0:
                    events[(tk, exd)] = {"ticker": tk, "ex_date": exd, "amount": amt, "source": ev.get("source", "holding_dividends")}
        except Exception:
            pass
    try:
        from dashboard.build_holding_dividends import VERIFIED_DISTRIBUTIONS

        for ev in VERIFIED_DISTRIBUTIONS:
            tk = str(ev.get("ticker") or "").strip().upper()
            exd = str(ev.get("ex_date") or "").strip()[:10]
            amt = float(ev.get("amount") or 0.0)
            if tk and exd and amt > 0 and (tk, exd) not in events:
                events[(tk, exd)] = {"ticker": tk, "ex_date": exd, "amount": amt, "source": ev.get("source", "verified_registry")}
    except Exception:
        pass

    if not events:
        return close_all, open_all, []

    c_adj = close_all.copy()
    o_adj = open_all.copy()
    applied: List[Dict[str, object]] = []
    idx = c_adj.index

    for (tk, exd), ev in sorted(events.items()):
        if tk not in c_adj.columns:
            continue
        ex_ts = pd.Timestamp(exd)
        pos = int(idx.searchsorted(ex_ts))
        if pos <= 0 or pos >= len(idx):
            continue
        # Only adjust if the trading bar is within 3 calendar days of ex_date (handles weekend/holiday shifts)
        if abs((idx[pos] - ex_ts).days) > 3:
            continue
        c_prev = float(c_adj[tk].iloc[pos - 1])
        c_now = float(c_adj[tk].iloc[pos])
        amt = float(ev["amount"])
        if not (math.isfinite(c_prev) and math.isfinite(c_now) and c_prev > amt > 0):
            continue
        obs_ret = c_now / c_prev - 1.0
        div_yield = amt / c_prev
        # Guard against double-counting: only adjust if observed drop clearly reflects unadjusted ex-div cliff
        if obs_ret > -0.55 * div_yield:
            continue
        factor = (c_prev - amt) / c_prev
        if factor <= 0.5 or factor >= 1.0:
            continue
        mask = idx < idx[pos]
        c_adj.loc[mask, tk] = c_adj.loc[mask, tk] * factor
        if tk in o_adj.columns:
            o_adj.loc[mask, tk] = o_adj.loc[mask, tk] * factor
        healed_ret = c_now / float(c_adj[tk].iloc[pos - 1]) - 1.0
        applied.append({
            "ticker": tk,
            "ex_date": exd,
            "amount": round(amt, 5),
            "raw_drop_pct": round(obs_ret * 100.0, 3),
            "healed_total_ret_pct": round(healed_ret * 100.0, 3),
            "factor": round(factor, 6),
            "source": ev["source"],
        })
    return c_adj, o_adj, applied


def run_shadow_race(output_path: Path = OUT_PATH, start_date: str = "2026-01-02") -> Dict[str, object]:
    _P29_MONTHLY_CORE_CACHE.clear()
    _P29_DAILY_SLEEVE_CACHE.clear()
    _P34_SLEEVE_CACHE.clear()
    _P49_SLEEVE_CACHE.clear()
    _P51_SLEEVE_CACHE.clear()
    _P60_SLEEVE_CACHE.clear()
    _P70_SLEEVE_CACHE.clear()
    _KAL_HMM_CACHE.clear()
    _STOP_STAT_CACHE.clear()
    df = m.load_prices()
    sectors = m._sector_map()
    close_all = df.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    open_all = df.pivot(index="Date", columns="Ticker", values="Open").sort_index() if "Open" in df.columns else close_all.copy()
    vol_all = df.pivot(index="Date", columns="Ticker", values="Volume").sort_index() if "Volume" in df.columns else pd.DataFrame(0.0, index=close_all.index, columns=close_all.columns)
    valid_dates = close_all.index[close_all["SPY"].notna()]
    close_all = close_all.loc[valid_dates]
    open_all = open_all.reindex(valid_dates)
    vol_all = vol_all.reindex(valid_dates)
    close_all, open_all, ex_div_applied = _apply_unadjusted_ex_dividends(close_all, open_all)

    etf_cols = [c for c in close_all.columns if c in m.X11_ETF_SET]
    etf_close = close_all[etf_cols].copy()
    stk_cols = [c for c in close_all.columns if c in sectors and c not in m.X11_ETF_SET and not str(c).startswith("^")]
    close_stk = close_all[stk_cols].copy()
    open_stk = open_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(close_stk)
    vol_stk = vol_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(0.0)
    irx_pct = close_all["^IRX"].dropna().reindex(valid_dates).ffill() if "^IRX" in close_all.columns else pd.Series(dtype=float)
    vix_series = close_all["^VIX"].dropna().reindex(valid_dates).ffill() if "^VIX" in close_all.columns else pd.Series(dtype=float)
    ibit_series = close_all["IBIT"].dropna().reindex(valid_dates) if "IBIT" in close_all.columns else None

    # SPY benchmark YTD (return, MDD, and sampled $50k-normalized nav_points for curve chart)
    spy_sub = etf_close["SPY"].loc[etf_close.index >= pd.Timestamp(start_date)].dropna()
    spy_ret = round((float(spy_sub.iloc[-1] / spy_sub.iloc[0]) - 1.0) * 100.0, 2) if len(spy_sub) > 1 else None
    spy_peak = spy_sub.cummax()
    spy_mdd = round(float((spy_sub / spy_peak - 1.0).min()) * 100.0, 2) if len(spy_sub) > 1 else None
    spy_nav_pts = []
    if len(spy_sub) > 1:
        spy_base = float(spy_sub.iloc[0])
        spy_dates = [str(d.date()) for d in spy_sub.index]
        spy_navs = [round(50000.0 * float(v) / spy_base, 2) for v in spy_sub.values]
        spy_nav_pts = [{"date": spy_dates[i], "nav": spy_navs[i]} for i in range(0, len(spy_dates), 5)]
        if spy_nav_pts[-1]["date"] != spy_dates[-1]:
            spy_nav_pts.append({"date": spy_dates[-1], "nav": spy_navs[-1]})

    entries = []
    ibit_modes_all = (
        "X16_THERM_IBIT5", "X16_CRYPTO_PEAD", "P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD",
        "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P", "P32_BARBELL_CPPI", "P38_M12_ELITE5_1X",
        *[k for k, v in SHADOW_COMPOSITE_SPECS.items() if ("ibit" in (v.get("weights") or {}) or "ibit_smooth" in (v.get("weights") or {}))],
    )
    short_modes_all = (
        "P29_REAL_IS_OPT", "D2_P29_VOL3_SHIELD", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P",
        "P32_BARBELL_CPPI", "P34_F4_CONVEX_LS", "P38_M12_ELITE5_1X",
        *[k for k, v in SHADOW_COMPOSITE_SPECS.items() if "f4" in (v.get("weights") or {})],
    )
    margin_modes_all = (
        "X15_LEV14", "L3_PORTSTACK_16X", "FUSION_D_ELITE_4P",
        *[k for k, v in SHADOW_COMPOSITE_SPECS.items() if isinstance(v.get("cppi"), dict)],
    )
    for sid, mode, role in RACE_STRATEGIES:
        use_ibit = ibit_series if mode in ibit_modes_all else None
        tgt, diag = _compute_targets(
            close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, held=(), mode=mode, ibit_series=use_ibit
        )
        ytd = _simulate_shadow_ytd(
            close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, mode=mode, start_date=start_date, ibit_series=use_ibit
        )
        top_holdings = [
            {"ticker": k, "weight_pct": round(v * 100.0, 2)}
            for k, v in sorted(tgt.items(), key=lambda x: -abs(x[1]))[:8]
        ]
        etf_display_set = m.X11_ETF_SET | ({"IBIT"} if mode in ibit_modes_all else set())
        stk_pct = round(sum(abs(v) for k, v in tgt.items() if k not in etf_display_set) * 100.0, 2)
        etf_pct = round(sum(abs(v) for k, v in tgt.items() if k in etf_display_set) * 100.0, 2)
        gross_pct = round(stk_pct + etf_pct, 2)
        cash_pct = round(100.0 - gross_pct, 2) if mode in margin_modes_all else round(max(0.0, 100.0 - gross_pct), 2)
        entries.append({
            "id": sid,
            "mode": mode,
            "role": role,
            "track_category": ELITE30_CATEGORY_MAP.get(sid, "ZERO_LEVERAGE"),
            "is_margin_research": mode in margin_modes_all,
            "uses_shorting": mode in short_modes_all,
            "regime": diag["regime"],
            "is_bull": diag["is_bull"],
            "is_rate_hike": diag["is_rate_hike"],
            "vol_cap": diag["vol_cap"],
            "stock_weight_pct": stk_pct,
            "etf_weight_pct": etf_pct,
            "cash_weight_pct": cash_pct,
            "gross_weight_pct": gross_pct,
            "positions_count": len(tgt),
            "top_holdings": top_holdings,
            **ytd,
        })

    # Append live self-evolving AI_CIO_DYNAMIC shadow strategy into the race leaderboard automatically!
    ai_evo_path = ROOT / "dashboard" / "data" / "ai_cio_dynamic.json"
    if ai_evo_path.exists():
        try:
            ai_d = json.loads(ai_evo_path.read_text(encoding="utf-8"))
            led = ai_d.get("ledger") or {}
            pos_map = led.get("positions") or {}
            eq_ai = float(led.get("equity") or 50000.0)
            top_h = []
            stk_w, etf_w = 0.0, 0.0
            for tk, info in pos_map.items():
                mv = float((info or {}).get("market_value") or 0.0)
                wp = round(100.0 * mv / max(eq_ai, 1.0), 2)
                if wp > 0.01:
                    top_h.append({"ticker": tk, "weight_pct": wp})
                    if tk in m.X11_ETF_SET:
                        etf_w += wp
                    else:
                        stk_w += wp
            top_h.sort(key=lambda x: -x["weight_pct"])
            nav_hist = led.get("nav_history") or []
            nav_pts = [{"date": str(x.get("date"))[:10], "nav": round(float(x.get("equity") or eq_ai), 2)} for x in nav_hist if x.get("date")]
            if not nav_pts:
                nav_pts = [{"date": str(valid_dates[-1].date()), "nav": round(eq_ai, 2)}]
            entries.insert(1, {
                "id": "AI_CIO_DYNAMIC",
                "mode": "AI_CIO_DYNAMIC",
                "track_category": "LIVE_BENCH",
                "role": f"Self-Evolving AI CIO Shadow (Playbook v{ai_d.get('playbook_version', 1)} · 10道硬风控笼 · 右侧侦察+动态止损 · 独立$50K实盘前向跟踪)",
                "is_margin_research": False,
                "uses_shorting": False,
                "regime": str((ai_d.get("latest_decision") or {}).get("mode") or "AI_EVOLVING"),
                "is_bull": False,
                "is_rate_hike": False,
                "vol_cap": 0.15,
                "stock_weight_pct": round(stk_w, 2),
                "etf_weight_pct": round(etf_w, 2),
                "cash_weight_pct": round(max(0.0, 100.0 - stk_w - etf_w), 2),
                "gross_weight_pct": round(stk_w + etf_w, 2),
                "positions_count": len(top_h),
                "top_holdings": top_h[:8],
                "ytd_return_pct": round(float(led.get("return_pct") or 0.0), 2),
                "ytd_end_nav": round(eq_ai, 2),
                "ytd_sharpe": 0.0,
                "ytd_mdd_pct": 0.0,
                "ytd_rebalances": len(led.get("trades") or []),
                "nav_points": nav_pts,
            })
        except Exception:
            pass

    cat_counts: Dict[str, int] = {}
    for e in entries:
        c = str(e.get("track_category") or "ZERO_LEVERAGE")
        cat_counts[c] = cat_counts.get(c, 0) + 1

    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "asof_date": str(valid_dates[-1].date()),
        "history_sessions": int(len(valid_dates)),
        "stock_universe_count": int(len(stk_cols)),
        "ytd_start": start_date,
        "curation_audit": {
            "target_max_strategies": 30,
            "active_strategies_count": len(entries),
            "pruned_legacy_count": len(PRUNED_LEGACY_STRATEGIES),
            "promoted_elite_ids": ["P63_C3B_SEC_CPPI20", "P72_TRAD_FORTRESS_1X", "P72_C2_TRAD_PLUS_SECBAL"],
            "category_counts": cat_counts,
            "min_quota_per_pillar": 3,
            "all_quotas_met": all(cat_counts.get(k, 0) >= 3 for k in ("LEVERAGED", "ZERO_LEVERAGE", "SHORT_ENABLED", "ALL_ASSET")),
        },
        "ex_dividend_adjustments": ex_div_applied,
        "spy_benchmark": {"ytd_return_pct": spy_ret, "ytd_mdd_pct": spy_mdd, "nav_points": spy_nav_pts},
        "strategies": entries,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


if __name__ == "__main__":
    res = run_shadow_race()
    print(json.dumps({
        "asof_date": res["asof_date"],
        "history_sessions": res["history_sessions"],
        "stock_universe_count": res["stock_universe_count"],
        "spy_benchmark": res["spy_benchmark"],
        "summary": [
            {
                "id": s["id"],
                "regime": s["regime"],
                "ytd_return_pct": s["ytd_return_pct"],
                "ytd_sharpe": s["ytd_sharpe"],
                "ytd_mdd_pct": s["ytd_mdd_pct"],
                "top_holdings": s["top_holdings"],
            }
            for s in res["strategies"]
        ],
    }, indent=2))
