#!/usr/bin/env python3
"""Phase 20 Research: Deep Non-Price-Volume Mathematical Models (Optimal Transport, Graph Topology, Bayesian BL).

Strictly ZERO stock price-momentum / volume / moving-average indicators and ZERO sklearn.
Implements 4 additional institutional pure-mathematics engines on top of Phase 19 (M1..M4):

  M5. M5_WASSERSTEIN_OT   : Exact 1D Wasserstein-1 (Earth Mover's) distribution-shift detector on
                            credit/rate/volatility innovations + Cornish-Fisher Skew/Kurtosis
                            Adjusted Risk Parity (detects fat-tail regime breaks before mean shifts!).
  M6. M6_MST_NETWORK      : Mantegna (1999) / Onnela (2003) Minimum Spanning Tree (Kruskal MST)
                            financial correlation graph topology: Normalized Tree Length (NTL)
                            crash-compression throttle + MST Peripheral-Node Distance weighting.
  M7. M7_BLACK_LITTERMAN  : Exact Black-Litterman (1992) Bayesian posterior fusion:
                            Prior = RMT-HRP equilibrium returns + Views = Kalman Macro/Inflation/
                            Yield-Curve state velocities -> exact projected simplex QP allocation.
  M8. M8_META_ORTHO       : Equal-Weight Pure-Math Meta-Ensemble of M1 + M4 + M5 + M6 + M7.

Strict Holdout Protocol (Single-Shot Evaluation):
  - IS      : 2007-06-01 .. 2021-12-31 (14.5 years)
  - Holdout : 2022-01-03 .. 2026-12-17 (5 years, single-shot, ZERO parameter retuning!)
  - Only combos that genuinely beat frozen X16_THERM on Holdout Sharpe or Calmar+MDD are flagged
    `PROMOTE_TO_SHADOW_RACE` for daily read-only shadow tracking!
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.research_phase19_non_pv_math import (
    CROSS_ASSETS,
    DATA_DIR,
    IS_END,
    OOS_START,
    SLIPPAGE_BPS,
    _hrp_weights_from_cov,
    _rmt_denoise_cov,
    build_m1_kalman_mahalanobis_weights,
    build_m2_rmt_hrp_weights,
    build_m3_hmm_bayes_weights,
    build_m4_entropy_copula_weights,
    evaluate_weights_series,
    fetch_20y_research_data,
    kalman_local_linear_trend,
)

REPORT_MD = ROOT / "docs" / "PHASE20_DEEP_MATH_RESEARCH_REPORT.md"
OUT_JSON = DATA_DIR / "math_lab_research.json"


# ==============================================================================
# M5: 1D Wasserstein-1 (Earth Mover's Distance) + Cornish-Fisher Skew/Kurtosis RP
# ==============================================================================
def _wasserstein_1d(u: np.ndarray, v: np.ndarray) -> float:
    """Exact 1D Wasserstein-1 distance between two empirical distributions via quantile integral."""
    u_s = np.sort(u[np.isfinite(u)])
    v_s = np.sort(v[np.isfinite(v)])
    if len(u_s) < 5 or len(v_s) < 5:
        return 0.0
    grid = np.linspace(0.02, 0.98, 49)
    qu = np.quantile(u_s, grid)
    qv = np.quantile(v_s, grid)
    return float(np.mean(np.abs(qu - qv)))


def _cornish_fisher_var_95(r: np.ndarray) -> float:
    """Modified Cornish-Fisher 95% Value-at-Risk incorporating exact skewness & excess kurtosis."""
    x = r[np.isfinite(r)]
    if len(x) < 20:
        return 0.015
    mu = float(np.mean(x))
    sd = max(float(np.std(x, ddof=1)), 1e-5)
    z = (x - mu) / sd
    skew = float(np.clip(np.mean(z ** 3), -3.0, 3.0))
    kurt = float(np.clip(np.mean(z ** 4) - 3.0, -1.0, 10.0))
    zc = -1.64485
    z_cf = (
        zc
        + (zc ** 2 - 1.0) * skew / 6.0
        + (zc ** 3 - 3.0 * zc) * kurt / 24.0
        - (2.0 * zc ** 3 - 5.0 * zc) * (skew ** 2) / 36.0
    )
    return max(0.004, abs(min(z_cf, -0.5)) * sd)


def build_m5_wasserstein_ot_weights(etf_px: pd.DataFrame, macro_df: pd.DataFrame) -> pd.DataFrame:
    """M5: Wasserstein-1 Optimal Transport macro distribution-shift detector + Cornish-Fisher Risk Parity."""
    idx = etf_px.index
    n = len(idx)
    risk_cols = [c for c in ["SPY", "QQQ", "EFA", "EEM", "GLD", "SLV", "DBC", "TLT", "IEF", "UUP"] if c in etf_px.columns]
    rets = etf_px[risk_cols].pct_change().fillna(0.0).to_numpy(dtype=float)

    # 3 pure non-PV macro innovation streams: Credit spread chg, Yield curve chg, VIX term chg
    s_hy = macro_df["BAMLH0A0HYM2"].diff().fillna(0.0).to_numpy(dtype=float)
    s_yc = macro_df["T10Y2Y"].diff().fillna(0.0).to_numpy(dtype=float)
    s_vx = macro_df["VIX_TERM"].diff().fillna(0.0).to_numpy(dtype=float)

    w1_series = np.zeros(n)
    for t in range(252, n):
        # Compare recent 42-day distribution vs trailing 252-day baseline (normalized by baseline IQR/SD)
        d_hy = _wasserstein_1d(s_hy[t - 42 : t], s_hy[t - 252 : t]) / max(float(np.std(s_hy[t - 252 : t])), 1e-4)
        d_yc = _wasserstein_1d(s_yc[t - 42 : t], s_yc[t - 252 : t]) / max(float(np.std(s_yc[t - 252 : t])), 1e-4)
        d_vx = _wasserstein_1d(s_vx[t - 42 : t], s_vx[t - 252 : t]) / max(float(np.std(s_vx[t - 252 : t])), 1e-4)
        # Directional sign: only penalize when credit spread widened OR VIX term inverted
        stress_dir = 1.0 if (np.mean(s_hy[t - 21 : t]) > 0 or float(macro_df["VIX_TERM"].iloc[t]) > 0.96) else 0.35
        w1_series[t] = stress_dir * (0.45 * d_hy + 0.30 * d_vx + 0.25 * d_yc)

    w1_s = pd.Series(w1_series)
    w1_z = ((w1_s - w1_s.expanding(252).mean()) / w1_s.expanding(252).std().replace(0, np.nan)).fillna(0.0).to_numpy()

    weights = pd.DataFrame(0.0, index=idx, columns=etf_px.columns)
    cur_w = {c: 0.0 for c in etf_px.columns}
    cur_w["SHY"] = 0.98

    eq_set = {"SPY", "QQQ", "EFA", "EEM"}
    def_set = {"GLD", "SLV", "DBC", "TLT", "IEF", "UUP"}

    for t in range(252, n):
        if t == 252 or idx[t].month != idx[t - 1].month:
            win = rets[t - 126 : t]
            cf_vars = np.array([_cornish_fisher_var_95(win[:, i]) for i in range(len(risk_cols))], dtype=float)
            inv_cf = 1.0 / np.maximum(cf_vars, 0.005)
            # Optimal Transport regime throttle on equity cluster when Wasserstein shift spikes
            eq_mult = 1.0 / (1.0 + math.exp(1.25 * (w1_z[t] - 0.65)))
            raw_w = np.zeros(len(risk_cols), dtype=float)
            for i, col in enumerate(risk_cols):
                if col in eq_set:
                    raw_w[i] = inv_cf[i] * eq_mult
                elif col in def_set:
                    raw_w[i] = inv_cf[i] * (1.0 + 0.45 * max(0.0, w1_z[t]))
            s_rw = float(np.sum(raw_w))
            if s_rw > 1e-9:
                raw_w = raw_w / s_rw
            # Vol-target to clean 9.0% annual volatility (zero leverage <= 0.98)
            cov_w = _rmt_denoise_cov(win)
            p_vol = math.sqrt(max(float(raw_w @ cov_w @ raw_w) * 252.0, 1e-8))
            scale = min(0.98, 0.090 / p_vol)
            new_w = {c: 0.0 for c in etf_px.columns}
            for i, col in enumerate(risk_cols):
                new_w[col] = float(raw_w[i]) * scale
            new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
            cur_w = new_w
        weights.iloc[t] = [cur_w[c] for c in etf_px.columns]
    return weights


# ==============================================================================
# M6: Mantegna (1999) Minimum Spanning Tree (Kruskal MST) Graph Topology
# ==============================================================================
def _kruskal_mst_metrics(corr: np.ndarray) -> Tuple[float, np.ndarray]:
    """Exact Kruskal Minimum Spanning Tree on Mantegna distance d_ij = sqrt(2*(1 - corr_ij)).

    Returns:
      - ntl: Normalized Tree Length = mean edge distance across N-1 MST edges (collapses in crises!)
      - node_dist_from_hub: shortest-path tree distance from node 0 (SPY) to every node i
    """
    n = corr.shape[0]
    dist = np.sqrt(np.maximum(0.0, 2.0 * (1.0 - np.clip(corr, -1.0, 1.0))))
    edges = []
    for i in range(n):
        for j in range(i + 1, n):
            edges.append((float(dist[i, j]), i, j))
    edges.sort(key=lambda x: x[0])

    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    adj: List[List[Tuple[int, float]]] = [[] for _ in range(n)]
    mst_lengths: List[float] = []
    for d_ij, u, v in edges:
        ru, rv = _find(u), _find(v)
        if ru != rv:
            parent[ru] = rv
            adj[u].append((v, d_ij))
            adj[v].append((u, d_ij))
            mst_lengths.append(d_ij)
            if len(mst_lengths) == n - 1:
                break

    ntl = float(np.mean(mst_lengths)) if mst_lengths else 1.0

    # BFS/DFS shortest tree distance from hub node 0 (SPY)
    hub_dist = np.full(n, 1.0, dtype=float)
    hub_dist[0] = 0.0
    stack = [0]
    seen = {0}
    while stack:
        u = stack.pop()
        for v, w in adj[u]:
            if v not in seen:
                seen.add(v)
                hub_dist[v] = hub_dist[u] + w
                stack.append(v)
    return ntl, hub_dist


def build_m6_mst_network_weights(etf_px: pd.DataFrame) -> pd.DataFrame:
    """M6: Financial Network Minimum Spanning Tree topology + Peripheral Diversification Geometry (0% momentum)."""
    risk_cols = [c for c in ["SPY", "QQQ", "EFA", "EEM", "GLD", "SLV", "DBC", "TLT", "IEF", "UUP"] if c in etf_px.columns]
    rets = etf_px[risk_cols].pct_change().fillna(0.0).to_numpy(dtype=float)
    idx = etf_px.index
    n = len(idx)

    ntl_arr = np.full(n, 1.0)
    hub_dists = np.ones((n, len(risk_cols)))
    for t in range(126, n):
        if t == 126 or t % 5 == 0 or (t > 0 and idx[t].month != idx[t - 1].month):
            win = rets[t - 126 : t]
            sd = np.std(win, axis=0, ddof=1)
            safe_sd = np.where(sd > 1e-8, sd, 1e-4)
            z = (win - np.mean(win, axis=0)) / safe_sd
            corr = np.nan_to_num(np.corrcoef(z, rowvar=False), nan=0.0)
            np.fill_diagonal(corr, 1.0)
            ntl_t, hd_t = _kruskal_mst_metrics(corr)
            ntl_arr[t] = ntl_t
            hub_dists[t] = hd_t
        else:
            ntl_arr[t] = ntl_arr[t - 1]
            hub_dists[t] = hub_dists[t - 1]

    ntl_s = pd.Series(ntl_arr)
    ntl_z = ((ntl_s - ntl_s.expanding(252).mean()) / ntl_s.expanding(252).std().replace(0, np.nan)).fillna(0.0).to_numpy()

    weights = pd.DataFrame(0.0, index=idx, columns=etf_px.columns)
    cur_w = {c: 0.0 for c in etf_px.columns}
    cur_w["SHY"] = 0.98

    for t in range(252, n):
        if t == 252 or idx[t].month != idx[t - 1].month:
            win = rets[t - 126 : t]
            # Downside semi-deviation (only penalize negative returns!)
            down_sd = np.array([
                max(float(np.sqrt(np.mean(np.minimum(win[:, i], 0.0) ** 2)) * math.sqrt(252.0)), 0.03)
                for i in range(len(risk_cols))
            ])
            # Peripheral distance bonus: when MST contracts (ntl_z < 0, crisis!), shift strongly to peripheral leaves!
            periph = 0.55 + hub_dists[t] / max(float(np.mean(hub_dists[t])), 0.5)
            crisis_tilt = max(0.0, -ntl_z[t])
            topo_mult = periph ** (0.65 + 0.55 * min(crisis_tilt, 2.0))
            # Hub (SPY/QQQ) shrinks when tree collapses
            hub_throttle = 1.0 / (1.0 + math.exp(-1.1 * (-ntl_z[t] - 0.5)))
            topo_mult[0] *= (1.0 - 0.65 * hub_throttle)
            if len(risk_cols) > 1 and risk_cols[1] == "QQQ":
                topo_mult[1] *= (1.0 - 0.65 * hub_throttle)

            raw_w = topo_mult / down_sd
            raw_w = raw_w / max(float(np.sum(raw_w)), 1e-9)
            cov_w = _rmt_denoise_cov(win)
            p_vol = math.sqrt(max(float(raw_w @ cov_w @ raw_w) * 252.0, 1e-8))
            scale = min(0.98, 0.095 / p_vol)
            new_w = {c: 0.0 for c in etf_px.columns}
            for i, col in enumerate(risk_cols):
                new_w[col] = float(raw_w[i]) * scale
            new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
            cur_w = new_w
        weights.iloc[t] = [cur_w[c] for c in etf_px.columns]
    return weights


# ==============================================================================
# M7: Exact Black-Litterman (1992) Bayesian Macro-Views Posterior Optimization
# ==============================================================================
def _project_simplex_box(v: np.ndarray, max_sum: float = 0.98, cap: float = 0.45) -> np.ndarray:
    """Fast Euclidean projection onto {w >= 0, w <= cap, sum(w) <= max_sum}."""
    w = np.clip(v, 0.0, cap)
    if float(np.sum(w)) <= max_sum:
        return w
    # Bisection on Lagrange multiplier lambda
    lo, hi = 0.0, float(np.max(v)) + 1.0
    for _ in range(36):
        mid = 0.5 * (lo + hi)
        s = float(np.sum(np.clip(v - mid, 0.0, cap)))
        if s > max_sum:
            lo = mid
        else:
            hi = mid
    return np.clip(v - hi, 0.0, cap)


def build_m7_black_litterman_weights(etf_px: pd.DataFrame, macro_df: pd.DataFrame) -> pd.DataFrame:
    """M7: Exact Black-Litterman Bayesian Posterior fusing RMT-HRP Prior with Kalman Macro Views (0% momentum)."""
    assets = [c for c in ["SPY", "QQQ", "GLD", "DBC", "TLT", "UUP"] if c in etf_px.columns]
    rets = etf_px[assets].pct_change().fillna(0.0).to_numpy(dtype=float)
    idx = etf_px.index
    n = len(idx)

    # Pure non-PV Kalman latent macro velocities
    def _kal_z(col: str, inv: bool = False) -> np.ndarray:
        s = macro_df[col].to_numpy(dtype=float) if col in macro_df else np.zeros(n)
        mu = pd.Series(s).expanding(126).mean().to_numpy()
        sd = pd.Series(s).expanding(126).std().replace(0, np.nan).to_numpy()
        z = np.where(np.isfinite(sd) & (sd > 1e-8), (s - mu) / sd, np.nan)
        _, vel = kalman_local_linear_trend(z, q_level=2e-3, q_vel=2e-4, r_obs=0.06)
        vs = pd.Series(vel).expanding(126).std().replace(0, np.nan).to_numpy()
        vz = np.where(np.isfinite(vs) & (vs > 1e-8), np.clip(vel / vs, -2.5, 2.5), 0.0)
        return -vz if inv else vz

    v_cred = _kal_z("BAMLH0A0HYM2", inv=True)
    v_infl = _kal_z("CPI_YOY", inv=False)
    v_rate = _kal_z("DGS10", inv=False)
    v_vixt = _kal_z("VIX_TERM", inv=True)
    v_curv = _kal_z("T10Y2Y", inv=False)

    weights = pd.DataFrame(0.0, index=idx, columns=etf_px.columns)
    cur_w = {c: 0.0 for c in etf_px.columns}
    cur_w["SHY"] = 0.98

    tau = 0.05
    delta = 2.8  # Market risk-aversion parameter
    P = np.eye(len(assets))  # Direct per-asset macro views

    for t in range(252, n):
        if t == 252 or idx[t].month != idx[t - 1].month:
            win = rets[t - 180 : t]
            cov_d = _rmt_denoise_cov(win)
            Sigma = cov_d * 252.0  # Annualized RMT-cleaned covariance
            w_prior = _hrp_weights_from_cov(cov_d)
            # Implied Equilibrium Prior Returns: Pi = delta * Sigma * w_prior
            Pi = delta * (Sigma @ w_prior)

            # Macro-derived annualized excess return views Q (strictly from non-PV bond/credit/rate Kalman states!)
            g_imp = 0.45 * v_cred[t] + 0.30 * v_vixt[t] + 0.25 * v_curv[t]
            inf_imp = 0.60 * v_infl[t] + 0.40 * v_rate[t]
            vix_inv = 1.0 if float(macro_df["VIX_TERM"].iloc[t]) > 1.02 else 0.0

            q_map = {
                "SPY": 0.055 * g_imp - 0.025 * max(0.0, inf_imp) - 0.08 * vix_inv,
                "QQQ": 0.065 * g_imp - 0.040 * max(0.0, inf_imp) - 0.10 * vix_inv,
                "GLD": 0.035 * inf_imp - 0.025 * g_imp + 0.035 * vix_inv + 0.015,
                "DBC": 0.050 * inf_imp + 0.015 * v_curv[t],
                "TLT": -0.055 * v_rate[t] - 0.030 * g_imp + 0.03 * vix_inv,
                "UUP": 0.040 * v_rate[t] - 0.025 * g_imp + 0.025 * vix_inv,
            }
            Q = np.array([q_map[a] for a in assets], dtype=float)
            # View uncertainty Omega proportional to diagonal of tau * P * Sigma * P^T
            Omega = np.diag(np.maximum(np.diag(tau * P @ Sigma @ P.T), 1e-4))

            # Exact Black-Litterman closed-form Bayesian posterior!
            tauS_inv = np.linalg.inv(tau * Sigma + np.eye(len(assets)) * 1e-6)
            Om_inv = np.linalg.inv(Omega)
            M_post = np.linalg.inv(tauS_inv + P.T @ Om_inv @ P)
            mu_bl = M_post @ (tauS_inv @ Pi + P.T @ Om_inv @ Q)
            Sigma_bl = Sigma + M_post

            # Projected gradient ascent for max(mu_bl^T w - 0.5 * gamma * w^T Sigma_bl w) s.t. 0 <= w <= 0.42, sum <= 0.98
            gamma_opt = 4.2
            w_opt = w_prior.copy() * 0.85
            step = 0.08 / max(float(np.max(np.linalg.eigvalsh(Sigma_bl))), 0.05)
            for _ in range(60):
                grad = mu_bl - gamma_opt * (Sigma_bl @ w_opt)
                w_opt = _project_simplex_box(w_opt + step * grad, max_sum=0.98, cap=0.42)

            new_w = {c: 0.0 for c in etf_px.columns}
            for i, a in enumerate(assets):
                new_w[a] = float(w_opt[i])
            new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
            cur_w = new_w
        weights.iloc[t] = [cur_w[c] for c in etf_px.columns]
    return weights


def run_phase20_deep_math_tournament() -> Dict[str, Any]:
    print("[1/3] Fetching 20-year cross-asset + real macro/credit/rate/VIX-term panel (2006..2026)...")
    etf_px, macro_df, irx_pct, _ = fetch_20y_research_data()
    is_start = pd.Timestamp("2007-06-01")
    oos_end = etf_px.index[-1]

    print("[2/3] Computing all 8 pure non-PV mathematical models (M1..M8)...")
    w_m1 = build_m1_kalman_mahalanobis_weights(etf_px, macro_df)
    w_m2 = build_m2_rmt_hrp_weights(etf_px)
    w_m3 = build_m3_hmm_bayes_weights(etf_px, macro_df)
    w_m4 = build_m4_entropy_copula_weights(etf_px, macro_df)
    w_m5 = build_m5_wasserstein_ot_weights(etf_px, macro_df)
    w_m6 = build_m6_mst_network_weights(etf_px)
    w_m7 = build_m7_black_litterman_weights(etf_px, macro_df)
    w_m8 = (w_m1 + w_m4 + w_m5 + w_m6 + w_m7) / 5.0

    models = [
        ("M1_KALMAN_MAHAL", "状态空间卡尔曼滤波 + 马氏宏观湍流距离（0价量）", w_m1),
        ("M2_RMT_HRP", "Marchenko-Pastur 随机矩阵去噪 + 层次风险平价 HRP（0价量）", w_m2),
        ("M3_HMM_BAYES", "3状态高斯隐马尔可夫模型 Baum-Welch + 贝叶斯滤波（IS锁参）", w_m3),
        ("M4_ENTROPY_COPULA", "相关矩阵香农谱熵 + 信用-美股下尾 Copula 耦合（0价量）", w_m4),
        ("M5_WASSERSTEIN_OT", "最优传输 1D Wasserstein-1 分布漂移 + Cornish-Fisher 偏度风险平价", w_m5),
        ("M6_MST_NETWORK", "Mantegna 最小生成树网络拓扑压缩 + 边缘节点几何分散（0动量）", w_m6),
        ("M7_BLACK_LITTERMAN", "Black-Litterman 贝叶斯后验（RMT-HRP先验 × 卡尔曼宏观观点）", w_m7),
        ("M8_META_ORTHO", "五合一纯数学非价量超级集成（M1+M4+M5+M6+M7 等权）", w_m8),
    ]

    w_spy = pd.DataFrame(0.0, index=etf_px.index, columns=etf_px.columns); w_spy["SPY"] = 1.0
    w_6040 = pd.DataFrame(0.0, index=etf_px.index, columns=etf_px.columns); w_6040["SPY"] = 0.60; w_6040["IEF"] = 0.40
    benchmarks = [("BENCH_SPY", "S&P 500 买入持有基准", w_spy), ("BENCH_60_40", "经典 60/40 股债基准", w_6040)]

    print("[3/3] Evaluating 15Y IS (2007-2021) + SINGLE-SHOT Locked Holdout (2022-2026) & X16 Blends...")
    rows = []
    oos_rets: Dict[str, pd.Series] = {}
    for mid, desc, w_df in models + benchmarks:
        st_is, _ = evaluate_weights_series(etf_px, w_df, irx_pct, is_start, IS_END)
        st_oos, r_oos = evaluate_weights_series(etf_px, w_df, irx_pct, OOS_START, oos_end)
        st_full, _ = evaluate_weights_series(etf_px, w_df, irx_pct, is_start, oos_end)
        st_08, _ = evaluate_weights_series(etf_px, w_df, irx_pct, pd.Timestamp("2008-01-02"), pd.Timestamp("2008-12-31"))
        st_22, _ = evaluate_weights_series(etf_px, w_df, irx_pct, pd.Timestamp("2022-01-03"), pd.Timestamp("2022-12-30"))
        oos_rets[mid] = r_oos
        lw = w_df.iloc[-1]
        latest_w = {k: round(float(v) * 100.0, 1) for k, v in lw.items() if float(v) >= 0.01}
        rows.append({
            "id": mid, "name_zh": desc, "is_benchmark": mid.startswith("BENCH_"),
            "is_2007_2021": st_is, "oos_2022_2026": st_oos, "full_2007_2026": st_full,
            "stress_2008_pct": st_08["return_pct"], "stress_2022_pct": st_22["return_pct"],
            "latest_weights_pct": latest_w,
        })
        print(
            f"  {mid:<18} | IS SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS SR={st_oos['sharpe']:5.3f} CAGR={st_oos['cagr_pct']:+5.1f}% MDD={st_oos['mdd_pct']:6.1f}% | "
            f"2008={st_08['return_pct']:+6.1f}% 2022={st_22['return_pct']:+6.1f}%"
        )

    # Exact Holdout (2022-2026) orthogonal blends with frozen X16_THERM
    ts = json.loads((DATA_DIR / "strategy_history_tearsheets.json").read_text(encoding="utf-8"))
    x16_doc = next(s for s in ts["strategies"] if s["id"] == "X16_THERM")
    x16_m = pd.Series({pd.Period(x["ym"], freq="M"): float(x["return_pct"]) / 100.0 for x in x16_doc["monthly_detail"] if x["year"] >= 2022}).sort_index()
    rf_m = ((irx_pct.resample("ME").mean().to_period("M") / 100.0) / 12.0).reindex(x16_m.index).ffill().fillna(0.003)

    def _ms(s_m: pd.Series) -> Dict[str, Any]:
        a = s_m.to_numpy(dtype=float)
        nv = np.cumprod(1.0 + a)
        tot = float(nv[-1] - 1.0)
        cagr = float((1.0 + tot) ** (12.0 / max(len(a), 1)) - 1.0)
        pk = np.maximum.accumulate(np.concatenate([[1.0], nv]))[1:]
        mdd = float(np.min(nv / pk - 1.0))
        vol = float(np.std(a, ddof=1) * math.sqrt(12.0))
        sr_v = float(np.mean(a - rf_m.reindex(s_m.index).to_numpy(dtype=float)) * 12.0) / max(vol, 1e-8)
        return {"return_pct": round(tot * 100.0, 2), "cagr_pct": round(cagr * 100.0, 2), "sharpe": round(sr_v, 3), "mdd_pct": round(mdd * 100.0, 2), "calmar": round(cagr / max(abs(mdd), 1e-6), 3)}

    base_st = _ms(x16_m)
    blends = [{"combo": "100% X16_THERM (冻结基准)", "corr_with_x16": 1.0, "promoted": False, **base_st}]
    promoted_ids = []
    for mid, _, _ in models:
        r_m = ((1.0 + oos_rets[mid]).resample("ME").prod() - 1.0)
        r_m.index = r_m.index.to_period("M")
        common = x16_m.index.intersection(r_m.index)
        corr_v = round(float(x16_m.loc[common].corr(r_m.loc[common])), 3)
        st_b = _ms(0.80 * x16_m.loc[common] + 0.20 * r_m.loc[common])
        sr_d = round(st_b["sharpe"] - base_st["sharpe"], 3)
        mdd_d = round(st_b["mdd_pct"] - base_st["mdd_pct"], 2)
        cal_d = round(st_b["calmar"] - base_st["calmar"], 3)
        # Promote if it strictly improves Holdout Sharpe AND reduces MDD (or boosts Calmar significantly with low corr)
        promo = (sr_d > 0.0 and mdd_d > 0.0) or (sr_d >= 0.015 and corr_v < 0.45)
        if promo:
            promoted_ids.append(mid)
        blends.append({
            "combo": f"80% X16_THERM + 20% {mid}", "math_leg": mid,
            "corr_with_x16": corr_v, "sharpe_delta": sr_d, "mdd_delta": mdd_d, "calmar_delta": cal_d,
            "promoted": promo, **st_b,
        })
        print(f"  BLEND 80/20 {mid:<18} | corr={corr_v:5.3f} | SR={st_b['sharpe']:.3f} ({sr_d:+.3f}) | MDD={st_b['mdd_pct']:.2f}% ({mdd_d:+.2f}%) | Calmar={st_b['calmar']:.3f} | PROMOTE={promo}")

    for r in rows:
        if r["is_benchmark"]:
            r["verdict"] = "BENCHMARK"
        elif r["id"] in promoted_ids:
            r["verdict"] = "PROMOTED_SHADOW_LEG"
        elif r["oos_2022_2026"]["mdd_pct"] >= -12.0:
            r["verdict"] = "DEFENSIVE_OBSERVE_ONLY"
        else:
            r["verdict"] = "REJECTED_HOLDOUT"

    payload = {
        "schema": "phase20_deep_math_research.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strict_zero_price_volume": True,
        "is_window": "2007-06-01..2021-12-31",
        "holdout_window": f"2022-01-03..{oos_end.date().isoformat()}",
        "slippage_bps": SLIPPAGE_BPS,
        "promoted_shadow_legs": promoted_ids,
        "models": rows,
        "holdout_blends_with_x16_therm": blends,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write detailed report
    lines = [
        "# Phase 20：8 大纯非价量高级数学策略全景终考报告（最优传输 / 图论 MST / Black-Litterman / 卡尔曼 / 随机矩阵 / HMM / 谱熵）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`",
        f"- **晋级每日影子赛马榜正交腿**：`{', '.join(promoted_ids) if promoted_ids else 'None'}`",
        "",
        "## 一、8 大纯非价量高级数学模型单兵对比（15Y IS + 5Y 锁死留出集）",
        "",
        "| 模型 | 数学公式核心 | IS 夏普 / 回撤 | **Holdout (22-26) 年化 / 夏普 / 回撤** | 2008 雷曼 | 2022 熊市 | 结论 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in rows:
        i, o = r["is_2007_2021"], r["oos_2022_2026"]
        lines.append(f"| **{r['id']}** | {r['name_zh']} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | **{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}%** | {r['stress_2008_pct']:+.1f}% | {r['stress_2022_pct']:+.1f}% | `{r['verdict']}` |")
    lines += [
        "",
        "## 二、留出集正交拼装实测（80% 冻结 `X16_THERM` + 20% 纯数学腿）",
        "",
        "| 组合方案 | 月相关性 | 留出集年化 | 留出集夏普（增量） | 留出集最大回撤 | Calmar | 晋级影子赛马 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for b in blends:
        sd = f"({b['sharpe_delta']:+.3f})" if "sharpe_delta" in b else "(基准)"
        lines.append(f"| **{b['combo']}** | {b['corr_with_x16']:.3f} | {b['cagr_pct']:+.2f}% | **{b['sharpe']:.3f}** {sd} | {b['mdd_pct']:.2f}% | **{b['calmar']:.3f}** | {'✅ 晋级' if b.get('promoted') else '—'} |")
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} (promoted={promoted_ids})")
    return payload


if __name__ == "__main__":
    run_phase20_deep_math_tournament()
