"""X15 Multi-Engine Production Signal & Risk Engine (Paper Only).

Strictly causal, 1.0x zero-leverage, $0 free data (100% existing 29-ticker production universe),
pure NumPy/SciPy/Pandas (zero sklearn dependency). Ported 1:1 from Rounds 65-75 local 20Y research
(research_r49/r71_joint_barra_bab_and_cta_minvar.py, r74_har_multihorizon_x15_frontier.py,
and r75_x15_3asset_tangency_and_final_audit.py; verified parity < 1e-12).

Upgrades over X14:
  - Barra 10-GICS-Sector Factor Prior + Asymmetric Downside Semi-Covariance:
      Replaces diagonal-shrunk symmetric covariance (which penalized positive PEAD earnings jumps and
      underestimated systematic sector/market co-crash beta by 35%) with 85% Downside Semi-Covariance
      shrunk toward a 10-GICS-Sector ETF Factor Risk Model (`B_sec @ SemiCov_ETF @ B_sec^T + D_idio`).
  - CTA_V3 Shrunk Minimum-Variance (`sleeve_cta_minvar`):
      Preserves CTA_V3's whipsaw-free SMA150 + 63/126/252d bucket entry rules while replacing naive 1/vol
      weighting across passing sovereign buckets with 60d Shrunk Minimum-Variance.
  - Multi-Horizon Cross-Asset Tangency (`50% 40d + 50% 126d` or Corsi HAR `21d/63d/189d`):
      Combines fast shock covariance with stable macro-regime correlation in 2x2 Equity-CTA Tangency.

Modes (20Y 2006-12-07..2026-12-07, $50K integer-share, T+1 open, VIX 20/40/80/100 bps slippage,
-0.55%/yr DivTax, -2.0%/yr stock survivorship haircut, rf=^IRX; honest cumulative DSR N=531):
  - X15_APEX   (R75 P0_A8_EXACT)   : TORT +1,039.6% ($569,800) / ExSh 1.270 / NoHC 1.355 / Gross 1.594 / PIT 1.067 / 49.5 RT/yr
  - X15_GROWTH (R71 GROWTH_BARRA)  : TORT +1,537.2% ($818,607) / ExSh 1.245 / NoHC 1.338 / Gross ~1.57 / PIT 1.025 / 49.1 RT/yr
  - X15_HAR3   (R74 H3_ALL_HAR3)   : TORT +1,029.6% ($564,804) / ExSh 1.263 / NoHC 1.348 / Gross 1.586 / PIT 1.064 / 49.5 RT/yr
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize

import x11_apex_engine as x11
import x12_engine as x12
import x14_engine as x14

SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_SINGLE_STOCK = 0.10
MAX_SECTOR = 0.25
PRUNE_FLOOR = 0.008

X15_MODES = ("X15_APEX", "X15_GROWTH", "X15_HAR3")

SC_60: Tuple[Tuple[float, int], ...] = ((1.0, 60),)
SC_40_126: Tuple[Tuple[float, int], ...] = ((0.50, 40), (0.50, 126))
SC_HAR3: Tuple[Tuple[float, int], ...] = ((0.25, 21), (0.35, 63), (0.40, 189))

MODE_CFG: Dict[str, Dict[str, object]] = {
    "X15_APEX": {
        "eq_scales": SC_60,
        "cta_scales": SC_60,
        "joint_scales": SC_40_126,
        "downside_wt": 0.85,
        "ewma_hl": 0,
        "beta_win_126": True,
        "cta_minvar": True,
        "joint_mv": True,
        "cta_w": 0.40,
        "cta_band": (0.25, 0.55),
        "to_pen": 0.0,
        "deadband": 0.02,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
    "X15_GROWTH": {
        "eq_scales": SC_60,
        "cta_scales": SC_60,
        "joint_scales": SC_40_126,
        "downside_wt": 0.75,
        "ewma_hl": 30,
        "beta_win_126": False,
        "cta_minvar": False,
        "joint_mv": False,
        "cta_w": 0.35,
        "cta_band": (0.35, 0.35),
        "to_pen": 0.15,
        "deadband": 0.03,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
    "X15_HAR3": {
        "eq_scales": SC_HAR3,
        "cta_scales": SC_HAR3,
        "joint_scales": SC_HAR3,
        "downside_wt": 0.85,
        "ewma_hl": 0,
        "beta_win_126": True,
        "cta_minvar": True,
        "joint_mv": True,
        "cta_w": 0.40,
        "cta_band": (0.25, 0.55),
        "to_pen": 0.0,
        "deadband": 0.02,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
}

# Shadow-only research challengers (R80 X16_SHIELD, R82/R85 X16_THERM, R86/R88 X16_THERM_IBIT5):
# NOT in X15_MODES, so live production engine can never run them.
MODE_CFG["X16_SHIELD"] = {**MODE_CFG["X15_APEX"], "breadth_shield": True}
MODE_CFG["X16_THERM"] = {**MODE_CFG["X15_APEX"], "regime_therm": True}
MODE_CFG["X16_THERM_IBIT5"] = {**MODE_CFG["X15_APEX"], "regime_therm": True, "ibit_satellite_w": 0.05}
SHADOW_ONLY_MODES = ("X16_SHIELD", "X16_THERM", "X16_THERM_IBIT5")
BREADTH_SHIELD_MIN = 0.32      # % of S&P 500 stocks above SMA50 below which breadth top-divergence fires
BREADTH_SHIELD_BAND = (0.55, 0.72)
BREADTH_SHIELD_BASE_CTA = 0.65
POLLET_WILSON_CORR_THRESH = 0.45  # R85 macro lockstep crisis gate: Var(SPY,20d)/Mean(Var(stk,20d)) 10d avg > 0.45

VOL_CAP_NORM = 0.13
VOL_CAP_HIKE = 0.12


def vol_adaptive_stop_ratio(vol60_ann: float, is_bull: bool) -> float:
    """X15 trailing stop ratio vs 20-session closing high."""
    return x12.vol_adaptive_stop_ratio(vol60_ann, is_bull)


def deadband_for_mode(mode: str) -> float:
    return float(MODE_CFG.get(mode, MODE_CFG["X15_APEX"])["deadband"])


def breadth_shield_state(close_stk: pd.DataFrame, etf_close: pd.DataFrame) -> Tuple[bool, float, bool]:
    """R80 leading bull->bear top-divergence: (fires, breadth50, credit_above_sma100), causal at last bar."""
    breadth50 = 0.5
    if len(close_stk) >= 50:
        last = close_stk.iloc[-1]
        sma50 = close_stk.tail(50).mean()
        valid = last.notna() & sma50.notna()
        if int(valid.sum()) >= 50:
            breadth50 = float((last[valid] > sma50[valid]).mean())
    cred_ok = True
    if {"LQD", "IEF"}.issubset(etf_close.columns):
        cred = (etf_close["LQD"] / etf_close["IEF"]).replace([np.inf, -np.inf], np.nan).dropna()
        if len(cred) >= 60:
            cred_ok = bool(cred.iloc[-1] > cred.tail(100).mean())
    return bool(breadth50 < BREADTH_SHIELD_MIN and not cred_ok), round(breadth50, 4), cred_ok


def compute_regime_thermometer_5f(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: Optional[pd.Series],
) -> Tuple[float, Dict[str, float]]:
    """R82 5-Factor Equal-Weighted Bidirectional Regime Risk Thermometer S in [0, 1] (strictly causal at last bar).

    5 orthogonal production-native dimensions (20% each):
      1. Internal breadth (breadth50 + 63d Net New Highs - Lows 10d EMA)
      2. Credit stress (LQD/IEF 63d return)
      3. Volatility regime (^VIX / SMA60(^VIX))
      4. Institutional defensive sector rotation ((XLU+XLP+XLV) / (XLY+XLK+XLI) 63d)
      5. Commodity-to-Gold macro growth proxy (DBC / GLD 63d)
    """
    breadth50 = 0.5
    if len(close_stk) >= 50:
        last = close_stk.iloc[-1]
        sma50 = close_stk.tail(50).mean()
        valid = last.notna() & sma50.notna()
        if int(valid.sum()) >= 50:
            breadth50 = float((last[valid] > sma50[valid]).mean())

    nh_nl = 0.0
    if len(close_stk) >= 80:
        sub = close_stk.tail(85)
        hi63 = sub.rolling(63, min_periods=45).max().shift(1)
        lo63 = sub.rolling(63, min_periods=45).min().shift(1)
        v = sub.notna() & hi63.notna() & lo63.notna()
        cnt = v.sum(axis=1).clip(lower=1)
        nh = ((sub >= hi63) & v).sum(axis=1) / cnt
        nl = ((sub <= lo63) & v).sum(axis=1) / cnt
        ema = (nh - nl).ewm(span=10, adjust=False).mean()
        if np.isfinite(float(ema.iloc[-1])):
            nh_nl = float(ema.iloc[-1])
    f_int = 0.5 * float(np.clip((0.68 - breadth50) / 0.43, 0.0, 1.0)) + 0.5 * float(np.clip((0.04 - nh_nl) / 0.12, 0.0, 1.0))

    cred_r63 = 0.0
    if {"LQD", "IEF"}.issubset(etf_close.columns):
        cred = (etf_close["LQD"] / etf_close["IEF"]).replace([np.inf, -np.inf], np.nan).dropna()
        if len(cred) >= 64 and float(cred.iloc[-64]) > 0:
            cred_r63 = float(cred.iloc[-1] / cred.iloc[-64] - 1.0)
    f_cred = float(np.clip((0.015 - cred_r63) / 0.045, 0.0, 1.0))

    vix_rel60 = 1.0
    if vix_series is not None:
        vc = vix_series.dropna()
        if len(vc) >= 25:
            m60 = max(float(vc.tail(60).mean()), 10.0)
            vix_rel60 = float(vc.iloc[-1]) / m60
    f_vix = float(np.clip((vix_rel60 - 0.85) / 0.40, 0.0, 1.0))

    def_rot63 = 0.0
    req_sec = {"XLU", "XLP", "XLV", "XLY", "XLK", "XLI"}
    if req_sec.issubset(etf_close.columns) and len(etf_close) >= 65:
        sub_e = etf_close[list(req_sec)].tail(70).ffill()
        def_r = (sub_e["XLU"].pct_change().fillna(0.0) + sub_e["XLP"].pct_change().fillna(0.0) + sub_e["XLV"].pct_change().fillna(0.0)) / 3.0
        cyc_r = (sub_e["XLY"].pct_change().fillna(0.0) + sub_e["XLK"].pct_change().fillna(0.0) + sub_e["XLI"].pct_change().fillna(0.0)) / 3.0
        rel = (1.0 + def_r).cumprod() / (1.0 + cyc_r).cumprod().clip(lower=1e-6)
        if len(rel) >= 64 and float(rel.iloc[-64]) > 0:
            def_rot63 = float(rel.iloc[-1] / rel.iloc[-64] - 1.0)
    f_def = float(np.clip((def_rot63 + 0.04) / 0.10, 0.0, 1.0))

    dbc_gld63 = 0.0
    if {"DBC", "GLD"}.issubset(etf_close.columns):
        cg = (etf_close["DBC"] / etf_close["GLD"]).replace([np.inf, -np.inf], np.nan).dropna()
        if len(cg) >= 64 and float(cg.iloc[-64]) > 0:
            dbc_gld63 = float(cg.iloc[-1] / cg.iloc[-64] - 1.0)
    f_com = float(np.clip((0.02 - dbc_gld63) / 0.12, 0.0, 1.0))

    risk_5f = round(0.20 * (f_int + f_cred + f_vix + f_def + f_com), 4)
    imp_corr = compute_implied_stock_correlation(close_stk, etf_close)
    return risk_5f, {
        "risk_5f": risk_5f,
        "breadth50": round(breadth50, 4),
        "nh_nl_ema10": round(nh_nl, 4),
        "cred_r63": round(cred_r63, 4),
        "vix_rel60": round(vix_rel60, 4),
        "def_rot63": round(def_rot63, 4),
        "dbc_gld63": round(dbc_gld63, 4),
        "implied_corr_10d": imp_corr,
        "corr_gate_active": bool(imp_corr > POLLET_WILSON_CORR_THRESH),
    }


def compute_implied_stock_correlation(close_stk: pd.DataFrame, etf_close: pd.DataFrame) -> float:
    """R85 Pollet-Wilson (2010 JF) implied average stock correlation: 10d mean of Var(SPY,20d)/Mean(Var(stk,20d))."""
    if "SPY" not in etf_close.columns or len(etf_close) < 30 or len(close_stk) < 30 or close_stk.shape[1] < 20:
        return 0.25
    spy_r = etf_close["SPY"].tail(45).pct_change().dropna()
    stk_r = close_stk.reindex(spy_r.index).pct_change().clip(-0.35, 0.35)
    spy_var20 = spy_r.rolling(20, min_periods=15).var()
    stk_var20 = stk_r.rolling(20, min_periods=15).var()
    avg_stk_var = stk_var20.mean(axis=1)
    ratio = (spy_var20 / avg_stk_var.clip(lower=1e-8)).clip(0.0, 1.0).dropna()
    if len(ratio) < 5:
        return 0.25
    val = float(ratio.tail(10).mean())
    return round(val, 4) if np.isfinite(val) else 0.25


def apply_ibit_trend_satellite(
    base_tgt: Dict[str, float],
    ibit_close: Optional[pd.Series],
    weight: float = 0.05,
    sma_window: int = 100,
    mom_window: int = 63,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """R86/R88 Shadow-Only Trend-Gated Spot Bitcoin ETF (IBIT) Satellite (strictly causal at last bar).

    Allocates `weight` (default 5%) to IBIT funded pro-rata from `base_tgt` ONLY when:
      - IBIT has >= 100 valid sessions, AND
      - IBIT Close > SMA(100), AND
      - IBIT 63-session return > 0.
    Otherwise leaves `base_tgt` 100% unchanged (0% IBIT — automatic crypto-winter protection).
    """
    diag: Dict[str, object] = {"ibit_gate_on": False, "ibit_weight": 0.0, "ibit_vs_sma100_pct": None, "ibit_r63_pct": None}
    if ibit_close is None or weight <= 0.0:
        return dict(base_tgt), diag
    s = ibit_close.dropna()
    if len(s) < max(sma_window, mom_window + 1):
        return dict(base_tgt), diag
    c0 = float(s.iloc[-1])
    sma = float(s.tail(sma_window).mean())
    c_prev = float(s.iloc[-(mom_window + 1)])
    if not (c0 > 0 and sma > 0 and c_prev > 0 and np.isfinite(c0) and np.isfinite(sma) and np.isfinite(c_prev)):
        return dict(base_tgt), diag
    vs_sma = c0 / sma - 1.0
    r63 = c0 / c_prev - 1.0
    diag["ibit_vs_sma100_pct"] = round(vs_sma * 100.0, 2)
    diag["ibit_r63_pct"] = round(r63 * 100.0, 2)
    if not (c0 > sma and r63 > 0.0):
        return dict(base_tgt), diag

    tot = sum(v for v in base_tgt.values() if np.isfinite(v) and v > 0)
    if tot <= 1e-6:
        out = {"IBIT": float(weight)}
    else:
        scale = max(0.0, (tot - weight) / tot)
        out = {k: float(v * scale) for k, v in base_tgt.items() if np.isfinite(v) and v > 1e-9}
        out["IBIT"] = out.get("IBIT", 0.0) + float(weight)
    diag["ibit_gate_on"] = True
    diag["ibit_weight"] = round(float(weight), 4)
    return out, diag


def pick_fresh_leaders(
    close_stk: pd.DataFrame,
    vol_stk: Optional[pd.DataFrame],
    etf_close: pd.DataFrame,
    sector_map: Dict[str, str],
    exclude: Iterable[str],
    freed_w: float,
) -> Dict[str, float]:
    """R80 M2: redeploy bull-market stop-out capital into the top fresh COMP_PEAD leader(s) (<=9% each)."""
    f = x14.X14Features(close_stk, vol_stk, etf_close, sector_map)
    sc = f.comp_pead
    v = f.base.vol60
    excl = {str(x) for x in exclude}
    with np.errstate(invalid="ignore"):
        ok = f.base.base_ok & f.no_dist_veto & np.isfinite(sc) & np.isfinite(v) & (v > 0.08)
    cands = sorted(
        [(f.stk_cols[j], float(sc[j])) for j in np.where(ok)[0] if f.stk_cols[j] not in excl],
        key=lambda x: -x[1],
    )
    if not cands or freed_w <= 0:
        return {SAFE: max(freed_w, 0.0)}
    n_pick = 2 if (freed_w > 0.10 and len(cands) >= 2) else 1
    each = min(0.09, freed_w / n_pick)
    out = {tk: each for tk, _ in cands[:n_pick]}
    rem = freed_w - each * n_pick
    if rem > 1e-4:
        out[SAFE] = rem
    return out


def _cov_semicov(R: np.ndarray, downside_wt: float = 0.85, ewma_halflife: int = 0) -> np.ndarray:
    """Compute (1 - downside_wt)*FullCov + downside_wt*DownsideSemiCov with optional EWMA recency weights."""
    n = R.shape[0]
    if ewma_halflife > 0:
        lam = math.exp(-math.log(2.0) / ewma_halflife)
        w = np.array([lam ** (n - 1 - i) for i in range(n)], dtype=float)
        w = w / w.sum()
        mu = w @ R
        Rc = R - mu[None, :]
        cov_full = (Rc.T * w[None, :]) @ Rc * 252.0
        R_dn = np.minimum(R, 0.0)
        cov_down = (R_dn.T * w[None, :]) @ R_dn * 2.0 * 252.0
    else:
        cov_full = np.cov(R.T) * 252.0
        R_dn = np.minimum(R, 0.0)
        cov_down = (R_dn.T @ R_dn) / max(n - 1, 1) * 2.0 * 252.0
    return (1.0 - downside_wt) * cov_full + downside_wt * cov_down


def _multihorizon_cov(
    all_ret: pd.DataFrame,
    tks: List[str],
    scales: Tuple[Tuple[float, int], ...],
    downside_wt: float = 0.0,
    ewma_hl: int = 0,
) -> Optional[np.ndarray]:
    """Weighted blend of sample or downside semi-covariances across trailing horizons (strictly causal)."""
    k = len(tks)
    n_bars = len(all_ret)
    acc = np.zeros((k, k), dtype=float)
    w_sum = 0.0
    for wt, win in scales:
        if n_bars < win + 3:
            continue
        R = all_ret[tks].iloc[-win:].values
        c = _cov_semicov(R, downside_wt=downside_wt, ewma_halflife=ewma_hl) if downside_wt > 0 else (np.cov(R.T) * 252.0)
        if c.ndim < 2:
            c = np.array([[float(c)]])
        if c.shape == (k, k) and np.all(np.isfinite(c)):
            acc += wt * c
            w_sum += wt
    if w_sum <= 1e-8:
        return None
    return acc / w_sum


def alloc_barra_semicov(
    f: x14.X14Features,
    chosen: List[Tuple[str, float, float]],
    prev_held_set: set,
    scales: Tuple[Tuple[float, int], ...] = SC_60,
    total: float = MAX_TOTAL,
    gamma: float = 3.5,
    alpha_spread: float = 0.04,
    shrink: float = 0.35,
    downside_wt: float = 0.85,
    ewma_hl: int = 0,
    beta_win_126: bool = True,
    to_pen: float = 0.0,
) -> Dict[str, float]:
    """10-GICS-Sector Barra Factor Prior + Asymmetric Downside Semi-Covariance Mean-Variance Optimizer."""
    k = len(chosen)
    if k == 0:
        return {SAFE: total}
    if k <= 2 or f.n_bars < 67:
        return x12._inv_vol_alloc(chosen, total=total)

    tks = [x[0] for x in chosen]
    if any(tk not in f.all_ret.columns for tk in tks):
        return x12.corr_penalized_alloc(f.base, chosen, total=total)

    sc = np.array([x[1] for x in chosen], dtype=float)
    sc_z = (sc - sc.mean()) / max(float(sc.std()), 1e-6)
    mu = 0.12 + alpha_spread * np.clip(sc_z, -2.0, 2.0)

    cov = _multihorizon_cov(f.all_ret, tks, scales=scales, downside_wt=downside_wt, ewma_hl=ewma_hl)
    if cov is None or not np.all(np.isfinite(cov)):
        return x12.corr_penalized_alloc(f.base, chosen, total=total)

    var_vec = np.maximum(np.diag(cov), 1e-4)
    etf_cols = list(f.base.etf_close.columns)
    sec_etfs = [x12._sector_etf_for(tk, f.sector_map, etf_cols) for tk in tks]
    uniq_secs = sorted(set(sec_etfs))
    valid_secs = [s for s in uniq_secs if s in f.all_ret.columns]

    if len(valid_secs) == len(uniq_secs) and len(valid_secs) > 0:
        cov_sec = _multihorizon_cov(f.all_ret, uniq_secs, scales=scales, downside_wt=downside_wt, ewma_hl=ewma_hl)
    else:
        cov_sec = None

    if cov_sec is None or not np.all(np.isfinite(cov_sec)):
        target = np.diag(var_vec)
    else:
        bwin = (126 if f.n_bars >= 131 else 60) if beta_win_126 else 60
        R_b = f.all_ret[tks].iloc[-bwin:].values
        R_sb = f.all_ret[uniq_secs].iloc[-bwin:].values
        B = np.zeros((k, len(uniq_secs)), dtype=float)
        sec_pos = {s: idx for idx, s in enumerate(uniq_secs)}
        for i in range(k):
            m_idx = sec_pos[sec_etfs[i]]
            rs, rm = R_b[:, i], R_sb[:, m_idx]
            vm = float(np.var(rm, ddof=1))
            beta_i = float(np.cov(rs, rm)[0, 1] / vm) if vm > 1e-8 else 1.0
            B[i, m_idx] = float(np.clip(beta_i, 0.2, 2.2))
        sys_cov = B @ cov_sec @ B.T
        idio_var = np.maximum(var_vec - np.diag(sys_cov), 0.15 * var_vec)
        target = sys_cov + np.diag(idio_var)

    cov_s = (1.0 - shrink) * cov + shrink * target

    w_eq = np.ones(k, dtype=float) / k
    w_ref = np.array([(1.0 / k) if tk in prev_held_set else 0.0 for tk in tks], dtype=float)
    w_ref = (w_ref / w_ref.sum()) if w_ref.sum() > 0 else w_eq

    ub = min(0.16, max(0.105, 2.2 / k))
    lb = min(0.02, 0.5 / k)

    def obj(w: np.ndarray) -> float:
        val = -(float(mu @ w) - gamma * float(w @ cov_s @ w))
        if to_pen > 0.0:
            val += to_pen * float(np.sum((w - w_ref) ** 2))
        return val

    res = minimize(
        obj,
        w_eq,
        method="SLSQP",
        bounds=[(lb, ub)] * k,
        constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
        options={"maxiter": 60, "ftol": 1e-8},
    )
    ws = res.x if (res.success and np.all(np.isfinite(res.x)) and np.sum(res.x) > 0) else w_eq
    ws = np.clip(ws, 0.0, 1.0)
    ws = ws / ws.sum() * total
    return {tk: float(w) for tk, w in zip(tks, ws)}


def sleeve_cta_minvar(
    f: x14.X14Features,
    is_hike: bool,
    scales: Tuple[Tuple[float, int], ...] = SC_60,
) -> Dict[str, float]:
    """Exact CTA_V3 bucket entry filter + Multi-Horizon Shrunk Minimum-Variance across passing bucket winners."""
    buckets = x12.CTA_BUCKETS_HIKE if is_hike else x12.CTA_BUCKETS_NORM
    chosen: List[Tuple[str, float]] = []
    ec = f.base.etf_close
    for _, tks in buckets.items():
        best_tk, best_sc, best_v = None, -1e9, 0.10
        for tk in tks:
            if tk not in ec.columns:
                continue
            c0 = float(ec[tk].iloc[-1])
            s150 = float(f.base.etf_sma150[tk])
            v = float(f.base.etf_vol60[tk])
            r63 = float(f.base.etf_r63[tk])
            r126 = float(f.base.etf_r126[tk])
            r252 = float(f.base.etf_r252[tk])
            if not all(np.isfinite(x) for x in (c0, s150, v, r63, r126, r252)) or v <= 0.02:
                continue
            tsm = 0.25 * r63 + 0.45 * r126 + 0.30 * r252
            if c0 > s150 and tsm > 0.0 and r126 > 0.0:
                sc = tsm / max(v, 0.04)
                if sc > best_sc:
                    best_tk, best_sc, best_v = tk, sc, max(v, 0.04)
        if best_tk is not None:
            chosen.append((best_tk, 1.0 / best_v))

    if not chosen:
        return {SAFE: MAX_TOTAL}
    k = len(chosen)
    active_frac = min(1.0, k / 2.0) * MAX_TOTAL
    if k == 1 or f.n_bars < 67:
        tot_iv = sum(x[1] for x in chosen)
        out = {tk: float(active_frac * (iv / tot_iv)) for tk, iv in chosen}
    else:
        tks = [x[0] for x in chosen]
        cov = _multihorizon_cov(f.all_ret, tks, scales=scales, downside_wt=0.0, ewma_hl=0)
        if cov is None or not np.all(np.isfinite(cov)):
            tot_iv = sum(x[1] for x in chosen)
            out = {tk: float(active_frac * (iv / tot_iv)) for tk, iv in chosen}
        else:
            cov_s = 0.75 * cov + 0.25 * np.diag(np.maximum(np.diag(cov), 1e-4))
            w0 = np.ones(k, dtype=float) / k
            res = minimize(
                lambda w: float(w @ cov_s @ w),
                w0,
                method="SLSQP",
                bounds=[(0.08, 0.70)] * k,
                constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
                options={"maxiter": 40, "ftol": 1e-8},
            )
            ws = res.x if (res.success and np.all(np.isfinite(res.x)) and np.sum(res.x) > 0) else w0
            ws = np.clip(ws, 0.0, 1.0)
            ws = ws / ws.sum()
            out = {tk: float(active_frac * w) for tk, w in zip(tks, ws)}

    rem = MAX_TOTAL - sum(out.values())
    if rem > 1e-4:
        out[SAFE] = out.get(SAFE, 0.0) + rem
    return out


def joint_multihorizon_tangency(
    f: x14.X14Features,
    d_eq_capped: Dict[str, float],
    d_cta: Dict[str, float],
    scales: Tuple[Tuple[float, int], ...] = SC_40_126,
    base_cta_w: float = 0.40,
    cta_band: Tuple[float, float] = (0.25, 0.55),
) -> Dict[str, float]:
    """2-Asset Multi-Horizon / HAR Shrunk Tangency between Equity Book and CTA Book."""
    def sleeve_hist(d: Dict[str, float], win: int) -> np.ndarray:
        tks = [k for k, w in d.items() if w > 1e-5 and k in f.all_ret.columns]
        if not tks:
            return np.zeros(win, dtype=float)
        wv = np.array([d[k] for k in tks], dtype=float)
        return f.all_ret[tks].iloc[-win:].values @ wv

    cov2 = np.zeros((2, 2), dtype=float)
    w_sum = 0.0
    for wt, win in scales:
        if f.n_bars < win + 3:
            continue
        c = np.cov(np.vstack([sleeve_hist(d_eq_capped, win), sleeve_hist(d_cta, win)])) * 252.0
        if c.shape == (2, 2) and np.all(np.isfinite(c)):
            cov2 += wt * c
            w_sum += wt
    if w_sum <= 1e-8:
        return x12._blend([(1.0 - base_cta_w, d_eq_capped), (base_cta_w, d_cta)])
    cov2 = cov2 / w_sum
    cov2 = 0.80 * cov2 + 0.20 * np.diag(np.maximum(np.diag(cov2), 1e-4))
    mu2 = np.array([0.115, 0.042], dtype=float)

    grid = np.linspace(cta_band[0], cta_band[1], 41)
    best_w, best_sr = base_cta_w, -1e9
    for wc in grid:
        w = np.array([1.0 - wc, wc], dtype=float)
        vol = math.sqrt(max(float(w @ cov2 @ w), 1e-6))
        sr = float(mu2 @ w) / vol
        if sr > best_sr:
            best_sr, best_w = sr, float(wc)
    return x12._blend([(1.0 - best_w, d_eq_capped), (best_w, d_cta)])


def compute_x15_targets(
    close_stk: pd.DataFrame,
    vol_stk: Optional[pd.DataFrame],
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: Optional[pd.Series],
    sector_map: Dict[str, str],
    current_held: Iterable[str] = (),
    mode: str = "X15_APEX",
    portfolio_vol_20d: Optional[float] = None,
    is_bull: Optional[bool] = None,
    is_hike: Optional[bool] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Compute final X15 target weights (sum <= 0.98) and regime diagnostics at the last bar."""
    if mode not in MODE_CFG:
        raise ValueError(f"unknown X15 mode: {mode}")
    cfg = MODE_CFG[mode]
    if is_bull is None:
        is_bull = bool(x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).iloc[-1])
    if is_hike is None:
        tlt = etf_close["TLT"] if "TLT" in etf_close.columns else etf_close["SHY"]
        is_hike = bool(x11.compute_rate_hike_regime(irx_pct, tlt))

    vix_val = 20.0
    if vix_series is not None and len(vix_series):
        v_clean = vix_series.dropna()
        if len(v_clean) and np.isfinite(float(v_clean.iloc[-1])):
            vix_val = float(v_clean.iloc[-1])

    held_set = {str(h) for h in current_held}
    f = x14.X14Features(close_stk, vol_stk, etf_close, sector_map)

    credit_stress = False
    shy_recycled = False
    if not is_bull:
        tgt = x12.apply_caps_and_havens(f.base, {SAFE: MAX_TOTAL}, is_hike, None, prune_floor=PRUNE_FLOOR)
    else:
        sc = f.comp_pead
        v = f.base.vol60
        with np.errstate(invalid="ignore"):
            ok = f.base.base_ok & f.no_dist_veto & np.isfinite(sc) & np.isfinite(v) & (v > 0.08)
        cands = [(f.stk_cols[j], float(sc[j]), float(v[j])) for j in np.where(ok)[0]]
        chosen = x12._rank_buffer_select(cands, held_set, hold_rank=int(cfg["comp_hr"]), max_names=int(cfg["comp_n"]))
        d_comp = alloc_barra_semicov(
            f,
            chosen,
            held_set,
            scales=cfg["eq_scales"],
            gamma=float(cfg["gamma"]),
            alpha_spread=float(cfg["alpha_spread"]),
            shrink=float(cfg["shrink"]),
            downside_wt=float(cfg["downside_wt"]),
            ewma_hl=int(cfg["ewma_hl"]),
            beta_win_126=bool(cfg["beta_win_126"]),
            to_pen=float(cfg["to_pen"]),
        )
        d_eq_capped = x12.apply_caps_and_havens(
            f.base,
            d_comp,
            is_hike,
            portfolio_vol_20d,
            prune_floor=PRUNE_FLOOR,
            vol_cap_norm=VOL_CAP_NORM,
            vol_cap_hike=VOL_CAP_HIKE,
        )

        if bool(cfg["cta_minvar"]):
            d_cta = sleeve_cta_minvar(f, is_hike, scales=cfg["cta_scales"])
        else:
            d_cta = x12.sleeve_cta_v3(f.base, is_hike)

        shy_in_cta = d_cta.get(SAFE, 0.0)
        if shy_in_cta > 0.05 and (not is_hike) and vix_val < 19.5:
            d_cta = dict(d_cta)
            rec_amt = shy_in_cta * 0.80
            d_cta[SAFE] = shy_in_cta - rec_amt
            sc_b = f.base.bab_score
            ok_b = f.base.bab_ok & np.isfinite(sc_b) & np.isfinite(v)
            cands_b = [(f.stk_cols[j], float(sc_b[j]), float(v[j])) for j in np.where(ok_b)[0]]
            chosen_b = x12._rank_buffer_select(cands_b, held_set, hold_rank=int(cfg["bab_hr"]), max_names=int(cfg["bab_n"]))
            d_bab_rec = alloc_barra_semicov(
                f,
                chosen_b,
                held_set,
                scales=cfg["eq_scales"],
                gamma=4.5,
                alpha_spread=0.025,
                shrink=float(cfg["shrink"]),
                downside_wt=float(cfg["downside_wt"]),
                ewma_hl=int(cfg["ewma_hl"]),
                beta_win_126=bool(cfg["beta_win_126"]),
                to_pen=0.0,
            )
            for tk, w in d_bab_rec.items():
                d_cta[tk] = d_cta.get(tk, 0.0) + rec_amt * (w / MAX_TOTAL)
            shy_recycled = True

        credit_stress = bool(f.spy_below_sma50 and np.isfinite(f.cred_r63) and f.cred_r63 < -0.015)
        cta_w = float(cfg["cta_w"])
        therm_diag: Optional[Dict[str, float]] = None
        if bool(cfg.get("breadth_shield", False)):
            shield_fire, breadth50_val, _ = breadth_shield_state(close_stk, etf_close)
            shield_active = bool(credit_stress or shield_fire)
        if bool(cfg.get("regime_therm", False)):
            risk_5f, therm_diag = compute_regime_thermometer_5f(close_stk, etf_close, vix_series)
        if bool(cfg["joint_mv"]):
            band = cfg["cta_band"]
            if bool(cfg.get("regime_therm", False)):
                if risk_5f < 0.30 and (not is_hike) and vix_val < 18.5:
                    lo_t, hi_t, base_t = 0.15, 0.40, 0.28
                else:
                    u = float(np.clip((risk_5f - 0.45) / 0.40, 0.0, 1.0))
                    lo_t, hi_t, base_t = 0.25 + 0.35 * u, 0.55 + 0.25 * u, 0.40 + 0.30 * u
                if therm_diag is not None and therm_diag.get("corr_gate_active", False):
                    lo_t = min(0.70, lo_t + 0.15)
                    hi_t = min(0.85, hi_t + 0.15)
                    base_t = min(0.75, base_t + 0.15)
                blended = joint_multihorizon_tangency(
                    f, d_eq_capped, d_cta, scales=cfg["joint_scales"],
                    base_cta_w=base_t, cta_band=(lo_t, hi_t),
                )
            elif bool(cfg.get("breadth_shield", False)) and shield_active:
                blended = joint_multihorizon_tangency(
                    f, d_eq_capped, d_cta, scales=cfg["joint_scales"],
                    base_cta_w=BREADTH_SHIELD_BASE_CTA, cta_band=BREADTH_SHIELD_BAND,
                )
            elif credit_stress:
                eff_band = (min(0.80, float(band[0]) + 0.25), min(0.85, float(band[1]) + 0.15))
                blended = joint_multihorizon_tangency(
                    f, d_eq_capped, d_cta, scales=cfg["joint_scales"],
                    base_cta_w=min(0.80, cta_w + 0.25), cta_band=eff_band,
                )
            else:
                blended = joint_multihorizon_tangency(
                    f, d_eq_capped, d_cta, scales=cfg["joint_scales"],
                    base_cta_w=cta_w, cta_band=(float(band[0]), float(band[1])),
                )
        else:
            eff_cta_w = min(0.80, cta_w + 0.25) if credit_stress else cta_w
            blended = x12._blend([(1.0 - eff_cta_w, d_eq_capped), (eff_cta_w, d_cta)])

        tgt = x14.enforce_outer_stock_sector_caps(f, blended)

    tgt = {k: float(v) for k, v in tgt.items() if np.isfinite(v) and v > 1e-9}
    diag = {
        "mode": mode,
        "regime": ("BULL_RATE_HIKE" if is_hike else "BULL_NORMAL") if is_bull else "BEAR_DEFENSIVE",
        "is_bull": bool(is_bull),
        "is_rate_hike": bool(is_hike),
        "credit_stress": bool(credit_stress),
        "shy_recycled_to_bab": bool(shy_recycled),
        "vix_latest": round(vix_val, 2),
        "vol_cap": VOL_CAP_HIKE if is_hike else VOL_CAP_NORM,
        "deadband": float(cfg["deadband"]),
        "total_weight": round(sum(tgt.values()), 6),
    }
    if bool(cfg.get("breadth_shield", False)) and is_bull:
        diag["breadth50"] = breadth50_val
        diag["breadth_shield_active"] = bool(shield_active)
    if bool(cfg.get("regime_therm", False)) and is_bull and therm_diag is not None:
        diag["regime_therm"] = therm_diag
    return tgt, diag
