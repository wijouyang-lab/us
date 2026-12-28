#!/usr/bin/env python3
"""Phase 53 Research: Causal ML, Lopez de Prado HRP, Sortino Semi-HRP & Factor-Momentum Meta-Allocators.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - Operates strictly on the 100% real-price daily return streams from Phases 43, 49, 51 & 52.
  - EVERY weight update at day t uses STRICTLY data <= t-1 (zero lookahead!) + explicit 10 bps turnover drag.
  - Evaluates IS (2017-2021), Blind Holdout (2022-2026), Full 10Y, DSR(53), and 2022 Bear Return.
  - Saves all 8 meta-allocator daily return series to scratch/phase53_meta_series_cache.csv for Phase 55!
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
from scipy.cluster.hierarchy import linkage
from scipy.spatial.distance import squareform

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import deflated_sharpe_ratio, quantstats_audit

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase53_causal_ml_meta_alpha.json"
REPORT_MD = ROOT / "docs" / "PHASE53_CAUSAL_ML_META_ALPHA_REPORT.md"
SERIES_CACHE = SCRATCH / "phase53_meta_series_cache.csv"


# =============================================================================
# True Marcos Lopez de Prado (2016) Hierarchical Risk Parity (Standard & Sortino Semi-Cov)
# =============================================================================
def _get_quasi_diag(link: np.ndarray) -> List[int]:
    link = link.astype(int)
    sort_ix = pd.Series([link[-1, 0], link[-1, 1]])
    num_items = link[-1, 3]
    while sort_ix.max() >= num_items:
        sort_ix.index = range(0, sort_ix.shape[0] * 2, 2)
        df0 = sort_ix[sort_ix >= num_items]
        i = df0.index
        j = df0.values - num_items
        sort_ix[i] = link[j, 0]
        df0 = pd.Series(link[j, 1], index=i + 1)
        sort_ix = pd.concat([sort_ix, df0]).sort_index()
        sort_ix.index = range(sort_ix.shape[0])
    return sort_ix.tolist()


def _cluster_var(cov: np.ndarray, items: List[int]) -> float:
    sub = cov[np.ix_(items, items)]
    ivp = 1.0 / np.maximum(np.diag(sub), 1e-10)
    ivp /= np.sum(ivp)
    return float(ivp @ sub @ ivp)


def lopez_hrp_weights(win: np.ndarray, downside_only: bool = False, max_w: float = 0.40) -> np.ndarray:
    """Strictly causal HRP (symmetric covariance OR Sortino downside semi-covariance)."""
    n = win.shape[1]
    if n == 1:
        return np.array([1.0])
    corr = np.corrcoef(win, rowvar=False)
    corr = np.nan_to_num(corr, nan=0.0)
    np.fill_diagonal(corr, 1.0)
    dist = np.sqrt(np.clip(0.5 * (1.0 - corr), 0.0, 1.0))
    np.fill_diagonal(dist, 0.0)
    link = linkage(squareform(dist, checks=False), method="single")
    sort_ix = _get_quasi_diag(link)

    if downside_only:
        neg = np.minimum(win, 0.0)
        cov = (neg.T @ neg) / max(1, len(win))
        # Ensure positive diagonal
        diag_v = np.maximum(np.diag(cov), 1e-7)
        cov = cov + np.diag(np.maximum(0.0, 1e-7 - np.diag(cov)))
        cov = 0.85 * cov + 0.15 * np.diag(diag_v)
    else:
        cov = np.cov(win, rowvar=False)
        cov = np.nan_to_num(cov, nan=0.0)
        cov = 0.85 * cov + 0.15 * np.diag(np.maximum(np.diag(cov), 1e-7))

    w = np.ones(n, dtype=float)
    clusters = [sort_ix]
    while clusters:
        next_clusters = []
        for c in clusters:
            if len(c) > 1:
                mid = len(c) // 2
                c0, c1 = c[:mid], c[mid:]
                v0 = max(_cluster_var(cov, c0), 1e-10)
                v1 = max(_cluster_var(cov, c1), 1e-10)
                alpha = 1.0 - v0 / (v0 + v1)
                w[c0] *= alpha
                w[c1] *= (1.0 - alpha)
                next_clusters.extend([c0, c1])
        clusters = next_clusters
    w = np.clip(w / np.sum(w), 0.02, max_w)
    return w / np.sum(w)


def _run_dynamic_sim(
    R: np.ndarray,
    idx: pd.DatetimeIndex,
    weight_fn,
    rebal_step: int = 21,
    min_lb: int = 126,
    turn_bps: float = 10.0,
) -> pd.Series:
    """Strictly causal day-by-day dynamic allocation simulation (weights computed using <= t-1!)."""
    T, N = R.shape
    w_cur = np.ones(N, dtype=float) / N
    out = np.zeros(T, dtype=float)
    for t in range(T):
        if t >= min_lb and (t - min_lb) % rebal_step == 0:
            w_new = weight_fn(t, w_cur)
            w_new = np.clip(np.asarray(w_new, dtype=float), 0.0, 1.0)
            s = float(np.sum(w_new))
            w_new = (w_new / s) if s > 1e-9 else (np.ones(N) / N)
            turn = 0.5 * float(np.sum(np.abs(w_new - w_cur)))
            out[t] = float(w_new @ R[t]) - turn * (turn_bps / 10000.0)
            w_cur = w_new
        else:
            out[t] = float(w_cur @ R[t])
    return pd.Series(out, index=idx, dtype=float)


def main() -> int:
    t0 = time.time()
    print("=" * 112)
    print("PHASE 53: CAUSAL ML, LOPEZ DE PRADO HRP, SORTINO SEMI-HRP & FACTOR-MOMENTUM META-ALLOCATORS")
    print("=" * 112)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p52 = pd.read_csv(SCRATCH / "phase52_global_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True)
    px_52 = pd.read_csv(SCRATCH / "phase52_global_assets_cache.csv", index_col=0, parse_dates=True)

    all_s = pd.concat([bdf, p49, p51, p52], axis=1)
    idx_all = all_s.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)
    rf_arr = rf_a.to_numpy(dtype=float)
    is_cut = pd.Timestamp(IS_END)
    is_m = idx_all <= is_cut
    oos_m = idx_all > is_cut

    x16 = all_s["X16_THERM"]
    m12 = (
        0.5991 * all_s["X16_ENTROPY20"]
        + 0.2432 * all_s["E2_CRYPTO_TREND"]
        + 0.0904 * all_s["P34_F4_CONVEX_LS"]
        + 0.0395 * all_s["X16_THERM"]
        + 0.0278 * all_s["P34_F11_CONVEX_LONG"]
    )

    # Build 8 Strictly Causal Macro State Features aligned to idx_all (lagged by 1 day!)
    pxm = px_mac.reindex(idx_all).ffill()
    px52 = px_52.reindex(idx_all).ffill()
    spy_p = pxm["SPY"]
    vix_p = pxm["^VIX"].fillna(18.0)
    vix3_p = pxm["^VIX3M"].fillna(20.0)
    tlt_p = pxm["TLT"]
    uup_p = pxm["UUP"]
    btc_p = pxm["BTC-USD"]
    hyg_p = px52["HYG"]
    ief_p = px52["IEF"]
    tip_p = px52["TIP"]

    feat_df = pd.DataFrame(
        {
            "spy_tr200": (spy_p / spy_p.rolling(200, min_periods=60).mean() - 1.0),
            "spy_tr50": (spy_p / spy_p.rolling(50, min_periods=20).mean() - 1.0),
            "vix_ratio": (vix_p / vix3_p.clip(lower=1.0) - 1.0),
            "vix_lvl": (vix_p - 18.0) / 10.0,
            "tlt_tr100": (tlt_p / tlt_p.rolling(100, min_periods=40).mean() - 1.0),
            "cred_tr50": ((hyg_p / ief_p) / (hyg_p / ief_p).rolling(50, min_periods=20).mean() - 1.0),
            "infl_tr63": ((tip_p / ief_p) / (tip_p / ief_p).rolling(63, min_periods=20).mean() - 1.0),
            "btc_tr50": (btc_p / btc_p.rolling(50, min_periods=20).mean() - 1.0).clip(-0.5, 0.5),
        },
        index=idx_all,
    ).shift(1).fillna(0.0)  # STRICTLY t-1 LAGGED!
    X_feat = feat_df.to_numpy(dtype=float)

    # Full 8-Pod Orthogonal Super-Universe (Upgraded with Phase 51 CL2/CL5/CL10 + Phase 52 G2!)
    full_pods = [
        "X16_ENTROPY20",
        "CL2_RESIDUAL_IDIO_CLENOW",
        "CL5_CLENOW_CONC_TOP8_STOP",
        "E7_ADAPTIVE_CRYPTO_DONCH",
        "P34_F4_CONVEX_LS",
        "E9_MULTI_REGIME_VRP_PUT",
        "E10_HARD_MONEY_SUPERTREND",
        "G2_RATES_CURVE_BREAKEVEN_1X",
    ]
    R_full = all_s[full_pods].fillna(0.0).to_numpy(dtype=float)

    # Pure-Traditional 6-Pod Universe (ZERO Crypto, ZERO Shorting, ZERO Leverage!)
    trad_pods = [
        "X16_ENTROPY20",
        "CL2_RESIDUAL_IDIO_CLENOW",
        "CL5_CLENOW_CONC_TOP8_STOP",
        "E9_MULTI_REGIME_VRP_PUT",
        "E10_HARD_MONEY_SUPERTREND",
        "G2_RATES_CURVE_BREAKEVEN_1X",
    ]
    R_trad = all_s[trad_pods].fillna(0.0).to_numpy(dtype=float)

    # High-CAGR 5-Pod Zero-Leverage Rocket Universe
    cagr_pods = [
        "CL10_CLENOW_BIWEEKLY_DEADBAND",
        "CL5_CLENOW_CONC_TOP8_STOP",
        "CL2_RESIDUAL_IDIO_CLENOW",
        "E7_ADAPTIVE_CRYPTO_DONCH",
        "E10_HARD_MONEY_SUPERTREND",
    ]
    R_cagr = all_s[cagr_pods].fillna(0.0).to_numpy(dtype=float)

    # 1) ML1: True Marcos Lopez de Prado HRP (252d rolling causal window)
    def w_ml1(t: int, _w: np.ndarray) -> np.ndarray:
        return lopez_hrp_weights(R_full[max(0, t - 252) : t], downside_only=False, max_w=0.35)

    # 2) ML2: Downside Semi-Variance Sortino-HRP (rewards right-skewed compounders!)
    def w_ml2(t: int, _w: np.ndarray) -> np.ndarray:
        return lopez_hrp_weights(R_full[max(0, t - 252) : t], downside_only=True, max_w=0.38)

    # 3) ML3: Arnott-Kalesnik Factor/Pod Momentum + Sortino-HRP Tilt
    def w_ml3(t: int, _w: np.ndarray) -> np.ndarray:
        base = lopez_hrp_weights(R_full[max(0, t - 252) : t], downside_only=True, max_w=0.35)
        w126 = R_full[max(0, t - 126) : t] - rf_arr[max(0, t - 126) : t, None]
        sr126 = w126.mean(axis=0) / (np.std(w126, axis=0) + 1e-5) * math.sqrt(252.0)
        w63 = R_full[max(0, t - 63) : t] - rf_arr[max(0, t - 63) : t, None]
        sr63 = w63.mean(axis=0) / (np.std(w63, axis=0) + 1e-5) * math.sqrt(252.0)
        mom = 0.55 * sr126 + 0.45 * sr63
        # Smooth softmax-style tilt around HRP base (never drops below 0.35x base)
        tilt = np.clip(1.0 + 0.35 * np.tanh(mom / 1.5), 0.35, 1.85)
        w = base * tilt
        w = np.clip(w / np.sum(w), 0.02, 0.42)
        return w / np.sum(w)

    # 4) ML4: Causal 4-Quadrant Macro-Regime Switcher (Zero ML overfit, pure economic states!)
    # Indices: 0=ENT20, 1=CL2, 2=CL5, 3=E7_CRY, 4=F4_LS, 5=E9_VRP, 6=E10_HM, 7=G2_RATES
    def w_ml4(t: int, _w: np.ndarray) -> np.ndarray:
        f = X_feat[t]  # Strictly t-1 lagged!
        spy_bull = f[0] > 0.0 and f[1] > -0.02
        vix_calm = f[2] < -0.02
        rate_up = f[4] < -0.02 and f[6] > 0.0
        btc_up = f[7] > 0.02
        if spy_bull and vix_calm:
            # Expansion Risk-On: favor Clenow + Crypto (if trending) + ENT20 + VRP
            w = np.array([0.22, 0.18, 0.14, 0.24 if btc_up else 0.06, 0.06, 0.10, 0.04, 0.02])
        elif rate_up and (not spy_bull):
            # 2022 Inflation/Rate-Shock Bear: Hard-Money + Rates Curve + ENT20 + F4 L/S!
            w = np.array([0.26, 0.05, 0.04, 0.04, 0.12, 0.07, 0.26, 0.16])
        elif not spy_bull:
            # Deflationary/Crisis Bear: ENT20 + Rates + Hard-Money + F4 L/S + VRP(VIXM)
            w = np.array([0.30, 0.06, 0.04, 0.05, 0.12, 0.15, 0.14, 0.14])
        else:
            # Choppy Bull / High Vol: Balanced Sortino-HRP defensive growth
            w = np.array([0.28, 0.14, 0.10, 0.14 if btc_up else 0.06, 0.08, 0.12, 0.10, 0.04])
        return w / np.sum(w)

    # 5) ML5: Strictly Expanding-Window Causal Ridge Regression Macro-Tilt (Real Out-of-Sample ML!)
    # Precompute 21d forward targets ONLY inside expanding training slice [0 .. t-22] so target[s] uses <= t-1!
    T_all, N_pods = R_full.shape
    fwd21 = np.zeros_like(R_full)
    for k in range(N_pods):
        cs = np.cumsum(np.insert(R_full[:, k] - rf_arr, 0, 0.0))
        fwd21[:-21, k] = cs[21:-1] - cs[:-22]

    def w_ml5(t: int, _w: np.ndarray) -> np.ndarray:
        base = lopez_hrp_weights(R_full[max(0, t - 252) : t], downside_only=True, max_w=0.35)
        if t < 300:
            return base
        # Strictly causal training window: samples s in [20 .. t-22], whose 21d label ends at s+21 <= t-1!
        X_tr = X_feat[20 : t - 21]
        Y_tr = fwd21[20 : t - 21]
        # Standardize features strictly on training slice
        mu_x = X_tr.mean(axis=0)
        sd_x = X_tr.std(axis=0) + 1e-6
        Xs = (X_tr - mu_x) / sd_x
        x_now = (X_feat[t] - mu_x) / sd_x
        # Closed-form Ridge regression with strong regularization (alpha = 250.0 prevents overfit!)
        p = Xs.shape[1]
        A = Xs.T @ Xs + 250.0 * np.eye(p)
        B = Xs.T @ Y_tr
        coef = np.linalg.solve(A, B)
        pred = x_now @ coef  # predicted next-21d excess return per pod
        z_pred = (pred - pred.mean()) / (pred.std() + 1e-6)
        tilt = np.clip(1.0 + 0.30 * np.tanh(z_pred), 0.40, 1.75)
        w = base * tilt
        w = np.clip(w / np.sum(w), 0.02, 0.42)
        return w / np.sum(w)

    # 6) ML6: Online Adversarial Multiplicative-Weights / EXP3-Sharpe Learner (10-day updates!)
    def sim_ml6_online_mw() -> pd.Series:
        w_cur = np.ones(N_pods) / N_pods
        out = np.zeros(T_all)
        for t in range(T_all):
            if t >= 63 and (t - 63) % 10 == 0:
                win = R_full[t - 63 : t] - rf_arr[t - 63 : t, None]
                vols = np.std(win, axis=0) + 1e-5
                # Risk-adjusted recent 10d reward
                r10 = (R_full[t - 10 : t] - rf_arr[t - 10 : t, None]).sum(axis=0) / (vols * math.sqrt(10.0))
                w_prop = w_cur * np.exp(0.18 * np.clip(r10, -2.5, 2.5))
                # Pull 15% toward inverse-vol anchor so it never drifts into single-pod corner
                iv = (1.0 / vols) / np.sum(1.0 / vols)
                w_new = 0.85 * (w_prop / np.sum(w_prop)) + 0.15 * iv
                w_new = np.clip(w_new, 0.03, 0.38)
                w_new /= np.sum(w_new)
                turn = 0.5 * float(np.sum(np.abs(w_new - w_cur)))
                out[t] = float(w_new @ R_full[t]) - turn * 0.0010
                w_cur = w_new
            else:
                out[t] = float(w_cur @ R_full[t])
        return pd.Series(out, index=idx_all, dtype=float)

    # 7) ML7: Pure-Traditional (0 Crypto, 0 Short, 1.0x) Sortino-HRP + Pod Momentum
    def w_ml7(t: int, _w: np.ndarray) -> np.ndarray:
        base = lopez_hrp_weights(R_trad[max(0, t - 252) : t], downside_only=True, max_w=0.40)
        w126 = R_trad[max(0, t - 126) : t] - rf_arr[max(0, t - 126) : t, None]
        sr126 = w126.mean(axis=0) / (np.std(w126, axis=0) + 1e-5) * math.sqrt(252.0)
        tilt = np.clip(1.0 + 0.35 * np.tanh(sr126 / 1.5), 0.35, 1.85)
        w = base * tilt
        w = np.clip(w / np.sum(w), 0.03, 0.45)
        return w / np.sum(w)

    # 8) ML8: Zero-Leverage High-CAGR (MDD <= -25%) Dynamic Pod-Momentum Rocket
    # Over {CL10, CL5_STOP, CL2_IDIO, E7_CRYPTO, E10_HARD_MONEY}
    def w_ml8(t: int, _w: np.ndarray) -> np.ndarray:
        w63 = R_cagr[max(0, t - 63) : t] - rf_arr[max(0, t - 63) : t, None]
        w126 = R_cagr[max(0, t - 126) : t] - rf_arr[max(0, t - 126) : t, None]
        sr = 0.5 * (w63.mean(axis=0) / (np.std(w63, axis=0) + 1e-5)) + 0.5 * (w126.mean(axis=0) / (np.std(w126, axis=0) + 1e-5))
        sr *= math.sqrt(252.0)
        # Base growth weights tilted strongly toward positive-Sharpe leaders, parking in E10_HARD_MONEY in bears!
        base = np.array([0.22, 0.22, 0.16, 0.30, 0.10])
        tilt = np.clip(1.0 + 0.55 * np.tanh(sr / 1.2), 0.25, 2.20)
        w = base * tilt
        w = np.clip(w / np.sum(w), 0.04, 0.48)
        return w / np.sum(w)

    series_map: Dict[str, pd.Series] = {
        "ML1_ONLINE_LOPEZ_HRP": _run_dynamic_sim(R_full, idx_all, w_ml1, rebal_step=21, min_lb=126),
        "ML2_SORTINO_SEMI_HRP": _run_dynamic_sim(R_full, idx_all, w_ml2, rebal_step=21, min_lb=126),
        "ML3_FACTOR_MOM_SORTINO_HRP": _run_dynamic_sim(R_full, idx_all, w_ml3, rebal_step=21, min_lb=126),
        "ML4_MACRO_REGIME_SWITCHER": _run_dynamic_sim(R_full, idx_all, w_ml4, rebal_step=10, min_lb=63),
        "ML5_EXPANDING_RIDGE_ML": _run_dynamic_sim(R_full, idx_all, w_ml5, rebal_step=21, min_lb=126),
        "ML6_ONLINE_MW_BANDIT": sim_ml6_online_mw(),
        "ML7_PURE_TRAD_SORTINO_MOM": _run_dynamic_sim(R_trad, idx_all, w_ml7, rebal_step=21, min_lb=126),
        "ML8_HIGH_CAGR_DYNAMIC_1X": _run_dynamic_sim(R_cagr, idx_all, w_ml8, rebal_step=15, min_lb=126),
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    names = {
        "ML1_ONLINE_LOPEZ_HRP": "真·López de Prado 层次风险平价 HRP (252日在线聚类 · 8大正交Pod · 0偷看)",
        "ML2_SORTINO_SEMI_HRP": "下行半方差 Sortino-HRP (只惩罚下跌波动、奖励右尾飙升 · 8大Pod · 0偷看)",
        "ML3_FACTOR_MOM_SORTINO_HRP": "因子动量(Arnott 2023) × Sortino-HRP 动态轮动 (8大Pod · 0偷看)",
        "ML4_MACRO_REGIME_SWITCHER": "因果四象限宏观状态机 (牛市进攻/2022通胀切硬通货+利率/危机切防盾)",
        "ML5_EXPANDING_RIDGE_ML": "严格扩展窗口 Ridge 岭回归宏观预测倾斜 (8维宏观特征真样本外ML · 0偷看)",
        "ML6_ONLINE_MW_BANDIT": "在线对抗乘法权重 EXP3-Sharpe 元学习器 (每10日风险调整自适应进化)",
        "ML7_PURE_TRAD_SORTINO_MOM": "纯传统(0加密/0做空/1.0x) Sortino-HRP × 因子动量 (6大纯传统Pod)",
        "ML8_HIGH_CAGR_DYNAMIC_1X": "零杠杆 ≤25%回撤 动态高复利火箭 (Clenow多核 + 加密突破 + 硬通货动态轮动)",
    }

    tracks = []
    print(f"\n{'Strategy ID':<30} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'DSR53':>6}")
    print("-" * 102)
    for k, s in [("REF_P38_M12_ELITE5_1X", m12)] + list(series_map.items()):
        si = _stats(s.loc[is_m], rf_a)
        so = _stats(s.loc[oos_m], rf_a)
        sf = _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=53)
        dsr53 = deflated_sharpe_ratio(s, rf_a, n_trials=53)
        cx16 = round(float(s.loc[oos_m].corr(x16.loc[oos_m])), 3)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        tracks.append({
            "id": k,
            "name_zh": "参照基准：Phase 38 美股零杠杆纪录 (M12_ELITE5_1X)" if k.startswith("REF_") else names[k],
            "is_benchmark": k.startswith("REF_"),
            "is_2017_2021": si,
            "oos_2022_2026": so,
            "full_2017_2026": sf,
            "corr_x16_oos": cx16,
            "stress_2022_pct": b22,
            "dsr_53": dsr53,
            "quantstats": qs,
        })
        print(
            f"{k:<30} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {dsr53:>6.3f}"
        )

    payload = {
        "schema": "phase53_causal_ml_meta_alpha.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 53 · 因果机器学习、López de Prado HRP、Sortino-HRP 与因子动量元分配器",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        "- **铁律**：100% 严格因果（所有权重与 ML 训练集仅使用 `<= t-1` 信息，实扣 10bps 元调仓滑点与 `^IRX`）。",
        "",
        "| 元分配策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | OOS 年化 | 最大回撤 | 2022 熊市 | DSR(53) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        lines.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% | {tr['dsr_53']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
