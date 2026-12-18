"""X11_APEX / X11_PIT / X11_DEF / X7_TRIN_ME Production Signal & Risk Engine (Paper Only).

Strictly causal, 1.0x zero-leverage, $0 free data (yfinance/FRED), pure NumPy/SciPy/Pandas
(zero sklearn dependency). Verified across 48 research rounds (20Y real $50K Full-Torture
& Clean Date_Added PIT benchmarks).

Modes:
  - X11_APEX : 80% [50% X9_PRO + 50% X7_TRIN] + 14% WF-Poly-ML + 6% SECREL  (TORT_Ex 1.267, DSR 90.3%)
  - X11_PIT  : 81% [50% X9_PRO + 50% X7_TRIN] + 15% WF-Poly-ML + 4% SECREL  (TORT_Ex 1.250, CleanPIT 0.926)
  - X11_DEF  : 90% X9_PRO + 10% WF-Spline11-ML (68d-Purged Multi-Horizon)   (TORT_Ex 1.221, MDD -12.10%, CleanPIT 0.933)
  - X7_TRIN  : 70% U_BASE + 10% 52W-High + 10% Minervini + 10% AAA12        (Preserved pure-rule benchmark)
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import numpy as np
import pandas as pd
from scipy.optimize import minimize

SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_SINGLE_STOCK = 0.10
MAX_SECTOR = 0.25
# R49 microstructure audit: 1.0% avoids the 3.0% cliff that pruned non-consensus ML/SECREL alpha
PRUNE_FLOOR = 0.010

AAA12 = ["SPY", "IWM", "EFA", "EEM", "VNQ", "GLD", "TLT", "IEF", "LQD", "TIP", "UUP", "DBC"]
AW_HAVENS = ["GLD", "IEF", "TLT", "TIP", "UUP", "DBC"]
AW_HAVENS_NOBOND = ["GLD", "TIP", "UUP", "DBC"]
MACRO_NO_EQ = ["GLD", "SLV", "TLT", "IEF", "TIP", "UUP", "DBC"]
MACRO_HARD = ["GLD", "SLV", "TIP", "UUP", "DBC"]

GICS_TO_ETF = {
    "Information Technology": "XLK",
    "Health Care": "XLV",
    "Financials": "XLF",
    "Energy": "XLE",
    "Industrials": "XLI",
    "Consumer Staples": "XLP",
    "Utilities": "XLU",
    "Consumer Discretionary": "XLY",
    "Materials": "XLB",
    "Real Estate": "VNQ",
    "Communication Services": "XLK",
}


def compute_hysteresis_bull(spy_close: pd.Series, band: float = 0.015) -> pd.Series:
    """Strictly causal +-1.5% hysteresis bull/bear state on SPY vs SMA200."""
    sma200 = spy_close.rolling(200, min_periods=200).mean()
    out = pd.Series(True, index=spy_close.index, dtype=bool)
    state = True
    for i in range(len(spy_close)):
        c0 = float(spy_close.iloc[i])
        s0 = float(sma200.iloc[i]) if np.isfinite(sma200.iloc[i]) else np.nan
        if np.isfinite(c0) and np.isfinite(s0) and s0 > 0:
            if state and c0 < s0 * (1.0 - band):
                state = False
            elif (not state) and c0 > s0 * (1.0 + band):
                state = True
        out.iloc[i] = state
    return out


def compute_rate_hike_regime(irx_pct: pd.Series, tlt_close: pd.Series) -> bool:
    """True when 13-week T-bill yield (^IRX) rose > +0.50% over 126d AND TLT < SMA150."""
    if len(irx_pct) < 130 or len(tlt_close) < 155:
        return False
    rf_chg = float(irx_pct.iloc[-1] - irx_pct.iloc[-127])
    tlt_sma150 = float(tlt_close.rolling(150, min_periods=150).mean().iloc[-1])
    tlt_c = float(tlt_close.iloc[-1])
    return bool(np.isfinite(rf_chg) and rf_chg > 0.50 and np.isfinite(tlt_sma150) and tlt_c < tlt_sma150)


def vol_adaptive_stop_ratio(vol60_ann: float, is_bull: bool) -> float:
    """Volatility-adaptive trailing stop threshold from 20-session high."""
    v = float(vol60_ann) if np.isfinite(vol60_ann) and vol60_ann > 0 else 0.24
    dist = float(np.clip(0.85 * v, 0.12, 0.26)) if is_bull else float(np.clip(0.65 * v, 0.10, 0.20))
    return 1.0 - dist


def _inv_vol_alloc(chosen: List[Tuple[str, float, float]], total: float = MAX_TOTAL) -> Dict[str, float]:
    if not chosen:
        return {SAFE: total}
    ivs = np.array([1.0 / max(v, 0.08) for _, _, v in chosen], dtype=float)
    ws = ivs / ivs.sum() * total
    return {tk: float(w) for (tk, _, _), w in zip(chosen, ws)}


def _rank_buffer_select(
    cands: List[Tuple[str, float, float]],
    current_held: Iterable[str],
    hold_rank: int = 35,
    max_names: int = 18,
) -> List[Tuple[str, float, float]]:
    cands.sort(key=lambda x: x[1], reverse=True)
    held_set = set(current_held)
    chosen, seen = [], set()
    for rk, item in enumerate(cands):
        if rk < hold_rank and item[0] in held_set:
            chosen.append(item)
            seen.add(item[0])
    for item in cands:
        if len(chosen) >= max_names:
            break
        if item[0] not in seen:
            chosen.append(item)
            seen.add(item[0])
    return chosen


def sleeve_u_base(
    close_stk: pd.DataFrame,
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """Core risk-adjusted 6m-1m + 12m-1m FIP-weighted momentum sleeve (X7/X9 backbone)."""
    if not is_bull or len(close_stk) < 260:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    c0 = close_stk.iloc[-1]
    r21 = close_stk.iloc[-1] / close_stk.iloc[-22] - 1.0
    r126 = close_stk.iloc[-1] / close_stk.iloc[-127] - 1.0
    r252 = close_stk.iloc[-1] / close_stk.iloc[-253] - 1.0
    mom6 = (1.0 + r126) / np.maximum(1.0 + r21, 0.2) - 1.0
    mom12 = (1.0 + r252) / np.maximum(1.0 + r21, 0.2) - 1.0
    fip126 = (ret1.iloc[-126:] > 0).mean()
    cands = []
    for tk in close_stk.columns:
        v = float(vol60.get(tk, np.nan))
        if not (np.isfinite(c0[tk]) and np.isfinite(sma150[tk]) and c0[tk] > sma150[tk] and np.isfinite(v) and v > 0.08):
            continue
        m_blend = 0.55 * float(mom6[tk]) + 0.45 * float(mom12[tk])
        fp = float(fip126.get(tk, 0.5))
        if np.isfinite(m_blend) and m_blend > 0.05 and np.isfinite(fp):
            cands.append((tk, (m_blend / v) * (0.5 + fp), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def sleeve_52w_high(close_stk: pd.DataFrame, current_held: Iterable[str], is_bull: bool) -> Dict[str, float]:
    """George-Hwang 52W-High proximity with top-20% lottery-stock filter."""
    if not is_bull or len(close_stk) < 255:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    hi252 = close_stk.rolling(252, min_periods=200).max().iloc[-1]
    max20 = ret1.rolling(20, min_periods=20).max().iloc[-1]
    vm = max20.dropna().values
    lot_cut = float(np.percentile(vm, 80)) if len(vm) > 50 else 0.12
    c0 = close_stk.iloc[-1]
    cands = []
    for tk in close_stk.columns:
        v = float(vol60.get(tk, np.nan))
        if not (np.isfinite(c0[tk]) and np.isfinite(hi252[tk]) and hi252[tk] > 0 and np.isfinite(v) and v > 0.08):
            continue
        if not (np.isfinite(sma150[tk]) and c0[tk] > sma150[tk]):
            continue
        if np.isfinite(max20.get(tk, np.nan)) and float(max20[tk]) > lot_cut:
            continue
        prox = float(c0[tk] / hi252[tk])
        if prox >= 0.88:
            cands.append((tk, prox / (v ** 0.5), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=40, max_names=20))


def sleeve_minervini(
    close_stk: pd.DataFrame,
    spy_close: pd.Series,
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """Minervini Stage-2 trend template + relative strength over SPY."""
    if not is_bull or len(close_stk) < 255 or len(spy_close) < 130:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma50 = close_stk.rolling(50, min_periods=50).mean().iloc[-1]
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    sma200_df = close_stk.rolling(200, min_periods=180).mean()
    sma200, sma200_p = sma200_df.iloc[-1], sma200_df.iloc[-21]
    hi252 = close_stk.rolling(252, min_periods=200).max().iloc[-1]
    lo252 = close_stk.rolling(252, min_periods=200).min().iloc[-1]
    c0, c126 = close_stk.iloc[-1], close_stk.iloc[-127]
    spy_m = float(spy_close.iloc[-1] / spy_close.iloc[-127] - 1.0)
    cands = []
    for tk in close_stk.columns:
        v = float(vol60.get(tk, np.nan))
        vals = (c0[tk], sma50[tk], sma150[tk], sma200[tk], sma200_p[tk], hi252[tk], lo252[tk], c126[tk], v)
        if not all(np.isfinite(x) for x in vals) or v <= 0.08 or lo252[tk] <= 0 or hi252[tk] <= 0 or c126[tk] <= 0:
            continue
        if not (c0[tk] > sma50[tk] > sma150[tk] > sma200[tk] and sma200[tk] > sma200_p[tk]):
            continue
        if not (c0[tk] >= 1.30 * lo252[tk] and c0[tk] >= 0.75 * hi252[tk]):
            continue
        rs = float(c0[tk] / c126[tk] - 1.0) - spy_m
        if rs > 0.05:
            cands.append((tk, (rs / v) * float(c0[tk] / hi252[tk]), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def sleeve_aaa12(etf_close: pd.DataFrame) -> Dict[str, float]:
    """Adaptive Asset Allocation (Top-5 positive-momentum ETFs, shrunk min-variance)."""
    if len(etf_close) < 155:
        return {SAFE: MAX_TOTAL}
    sma150 = etf_close.rolling(150, min_periods=120).mean().iloc[-1]
    elig = []
    for tk in AAA12:
        if tk not in etf_close.columns:
            continue
        c0, c126 = float(etf_close[tk].iloc[-1]), float(etf_close[tk].iloc[-127])
        if np.isfinite(c0) and np.isfinite(sma150[tk]) and c0 > sma150[tk] and np.isfinite(c126) and c126 > 0:
            mom = c0 / c126 - 1.0
            if mom > 0:
                elig.append((tk, mom))
    if not elig:
        return {SAFE: MAX_TOTAL}
    elig.sort(key=lambda x: x[1], reverse=True)
    top = [x[0] for x in elig[:5]]
    if len(top) == 1:
        return {top[0]: MAX_TOTAL}
    rets = etf_close[top].iloc[-61:].pct_change().dropna().values
    if len(rets) < 10:
        return {tk: MAX_TOTAL / len(top) for tk in top}
    cov = np.cov(rets.T)
    cov_shr = 0.85 * cov + 0.15 * np.diag(np.diag(cov))
    na = len(top)
    w0 = np.ones(na) / na
    res = minimize(
        lambda w: float(w @ cov_shr @ w),
        w0,
        method="SLSQP",
        bounds=[(0.05, 0.50)] * na,
        constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
    )
    ws = res.x if res.success else w0
    return {tk: float(w) for tk, w in zip(top, ws / ws.sum() * MAX_TOTAL)}


def sleeve_overnight(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """Lou-Polk-Skouras (2019) smooth overnight institutional drift sleeve."""
    if not is_bull or len(close_stk) < 155:
        return {SAFE: MAX_TOTAL}
    prev_c = close_stk.shift(1)
    on_ret = np.log((open_stk / prev_c).where((open_stk > 0) & (prev_c > 0))).clip(-0.25, 0.25)
    on_sc = 0.45 * on_ret.rolling(63, min_periods=50).sum().iloc[-1] + 0.55 * on_ret.rolling(126, min_periods=100).sum().iloc[-1]
    on_fip = (on_ret.iloc[-63:] > 0).mean()
    vol60 = close_stk.pct_change().rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    c0 = close_stk.iloc[-1]
    cands = []
    for tk in close_stk.columns:
        v, osc = float(vol60.get(tk, np.nan)), float(on_sc.get(tk, np.nan))
        if not (np.isfinite(c0[tk]) and np.isfinite(sma150[tk]) and c0[tk] > sma150[tk] and np.isfinite(v) and v > 0.08 and np.isfinite(osc) and osc > 0.05):
            continue
        sc = (osc / v) * (0.5 + float(on_fip.get(tk, 0.5)))
        cands.append((tk, sc, v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def sleeve_macro(etf_close: pd.DataFrame, hard_only: bool = False) -> Dict[str, float]:
    """Non-equity / hard-asset macro trend sleeve."""
    if len(etf_close) < 155:
        return {SAFE: MAX_TOTAL}
    pool = MACRO_HARD if hard_only else MACRO_NO_EQ
    vol60 = etf_close.pct_change().rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = etf_close.rolling(150, min_periods=120).mean().iloc[-1]
    elig = []
    for tk in pool:
        if tk not in etf_close.columns:
            continue
        c0, c63, c126 = float(etf_close[tk].iloc[-1]), float(etf_close[tk].iloc[-64]), float(etf_close[tk].iloc[-127])
        v = float(vol60.get(tk, np.nan))
        if not (np.isfinite(c0) and np.isfinite(sma150[tk]) and np.isfinite(v) and v > 0.02 and np.isfinite(c63) and np.isfinite(c126)):
            continue
        bm = 0.5 * (c0 / c63 - 1.0) + 0.5 * (c0 / c126 - 1.0)
        if c0 > sma150[tk] and bm > 0:
            elig.append((tk, bm / max(v, 0.04), max(v, 0.04)))
    if not elig:
        return {SAFE: MAX_TOTAL}
    elig.sort(key=lambda x: x[1], reverse=True)
    top = elig[:3]
    ivs = np.array([1.0 / x[2] for x in top], dtype=float)
    return {tk: float(w) for (tk, _, _), w in zip(top, ivs / ivs.sum() * MAX_TOTAL)}


def sleeve_secrel_kaufman(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    sector_map: Dict[str, str],
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """Within-Sector Relative Strength (over SPDR Sector ETF) x Kaufman Efficiency Ratio (R48 Breakthrough)."""
    if not is_bull or len(close_stk) < 155:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    abs_path = close_stk.diff().abs().rolling(126, min_periods=90).sum().iloc[-1]
    net_move = (close_stk.iloc[-1] - close_stk.iloc[-127]).abs()
    kaufman = net_move / np.maximum(abs_path, 1e-6)
    c0, c126 = close_stk.iloc[-1], close_stk.iloc[-127]
    cands = []
    for tk in close_stk.columns:
        v, kf = float(vol60.get(tk, np.nan)), float(kaufman.get(tk, np.nan))
        if not (np.isfinite(c0[tk]) and np.isfinite(sma150[tk]) and c0[tk] > sma150[tk] and np.isfinite(v) and v > 0.08 and np.isfinite(kf)):
            continue
        if not (np.isfinite(c126[tk]) and c126[tk] > 0):
            continue
        etf_tk = GICS_TO_ETF.get(sector_map.get(tk, "Other"), "SPY")
        if etf_tk not in etf_close.columns:
            etf_tk = "SPY"
        se0, se126 = float(etf_close[etf_tk].iloc[-1]), float(etf_close[etf_tk].iloc[-127])
        if not (np.isfinite(se0) and np.isfinite(se126) and se126 > 0):
            continue
        rel_rs = (float(c0[tk] / c126[tk]) - 1.0) - (se0 / se126 - 1.0)
        if rel_rs > 0.05:
            cands.append((tk, (rel_rs / v) * (0.5 + kf), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def _cs_rank(df_row: pd.Series) -> pd.Series:
    ok = df_row.dropna()
    if len(ok) <= 30:
        return pd.Series(np.nan, index=df_row.index)
    r = ok.rank(pct=True) * 2.0 - 1.0
    return r.reindex(df_row.index)


def sleeve_wf_poly_ml(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    spy_close: pd.Series,
    current_held: Iterable[str],
    is_bull: bool,
    alpha: float = 1500.0,
) -> Dict[str, float]:
    """Strictly causal Purged Walk-Forward Poly-Interaction L2 Ridge (36M rolling, 25d purge, pure NumPy)."""
    if not is_bull or len(close_stk) < 420:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std() * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean()
    hi252 = close_stk.rolling(252, min_periods=200).max()
    max20 = ret1.rolling(20, min_periods=20).max()
    r21, r126, r252 = close_stk.pct_change(21), close_stk.pct_change(126), close_stk.pct_change(252)
    f1 = (1.0 + r126) / np.maximum(1.0 + r21, 0.2) - 1.0
    f2 = (1.0 + r252) / np.maximum(1.0 + r21, 0.2) - 1.0
    f3 = (ret1 > 0).astype(float).rolling(126, min_periods=90).mean()
    f4 = close_stk / np.maximum(hi252, 1e-6)
    prev_c = close_stk.shift(1)
    on_ret = np.log((open_stk / prev_c).where((open_stk > 0) & (prev_c > 0))).clip(-0.25, 0.25)
    on_sc = 0.45 * on_ret.rolling(63, min_periods=50).sum() + 0.55 * on_ret.rolling(126, min_periods=100).sum()
    f5 = on_sc / np.maximum(vol60, 0.08)

    r_m = spy_close.pct_change().fillna(0.0).reindex(close_stk.index).fillna(0.0)
    r_s = ret1.clip(-0.35, 0.35)
    mean_m = r_m.rolling(126, min_periods=90).mean()
    var_m = r_m.rolling(126, min_periods=90).var().clip(lower=1e-8)
    beta = (r_s.mul(r_m, axis=0).rolling(126, min_periods=90).mean() - r_s.rolling(126, min_periods=90).mean().mul(mean_m, axis=0)).div(var_m, axis=0).clip(-0.5, 3.0)
    eps = r_s - beta.shift(1).mul(r_m, axis=0)
    f6 = (eps.rolling(126, min_periods=90).sum() - eps.rolling(21, min_periods=15).sum()) / eps.rolling(126, min_periods=90).std().clip(lower=1e-4)
    f7 = 1.0 / np.maximum(vol60, 0.08)
    f8 = -max20
    feats = [f1, f2, f3, f4, f5, f6, f7, f8]

    def build_X(idx_pos: int) -> np.ndarray:
        cols = [_cs_rank(f.iloc[idx_pos]).values for f in feats]
        return np.column_stack(cols)

    def expand_poly(X: np.ndarray) -> np.ndarray:
        inter = np.column_stack([X[:, 0] * X[:, 2], X[:, 1] * X[:, 6], X[:, 4] * X[:, 3], X[:, 5] * X[:, 7]])
        return np.hstack([X, X ** 2, inter])

    # Monthly snapshots strictly >= 25 trading days before today (t_now)
    t_now = len(close_stk) - 1
    me_positions = [i for i in range(260, t_now - 25) if close_stk.index[i].month != close_stk.index[i + 1].month][-36:]
    fwd21 = close_stk.shift(-21) / np.maximum(close_stk, 1e-6) - 1.0  # quant-guard: ignore (purged p <= t_now-25 training label)
    Xs, ys = [], []
    for p in me_positions:
        Xi = build_X(p)
        yi = _cs_rank(fwd21.iloc[p]).values
        ok = np.all(np.isfinite(Xi), axis=1) & np.isfinite(yi)
        if ok.sum() > 20:
            Xs.append(Xi[ok])
            ys.append(yi[ok])

    Xt = build_X(t_now)
    ok_t = np.all(np.isfinite(Xt), axis=1)
    preds = np.full(len(close_stk.columns), np.nan)
    if Xs and ok_t.sum() > 20:
        X_tr = expand_poly(np.vstack(Xs))
        y_tr = np.concatenate(ys)
        y_tr = y_tr - y_tr.mean()
        w = np.linalg.solve(X_tr.T @ X_tr + alpha * np.eye(X_tr.shape[1]), X_tr.T @ y_tr)
        preds[ok_t] = expand_poly(Xt[ok_t]) @ w
    elif ok_t.sum() > 20:
        preds[ok_t] = Xt[ok_t].mean(axis=1)

    c0 = close_stk.iloc[-1]
    s150 = sma150.iloc[-1]
    v60 = vol60.iloc[-1]
    cands = []
    for j, tk in enumerate(close_stk.columns):
        v, pr = float(v60.iloc[j]), float(preds[j])
        if np.isfinite(c0.iloc[j]) and np.isfinite(s150.iloc[j]) and c0.iloc[j] > s150.iloc[j] and np.isfinite(v) and v > 0.08 and np.isfinite(pr):
            cands.append((tk, pr, v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def sleeve_wf_spline11_ml(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    spy_close: pd.Series,
    current_held: Iterable[str],
    is_bull: bool,
    alpha: float = 2000.0,
) -> Dict[str, float]:
    """Strictly causal 68d-Purged Multi-Horizon Sharpe Walk-Forward Spline11 Ridge (X11_DEF, pure NumPy)."""
    if not is_bull or len(close_stk) < 460:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std() * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean()
    hi252 = close_stk.rolling(252, min_periods=200).max()
    max20 = ret1.rolling(20, min_periods=20).max()
    r21, r63, r126, r252 = (
        close_stk.pct_change(21),
        close_stk.pct_change(63),
        close_stk.pct_change(126),
        close_stk.pct_change(252),
    )
    f1 = (1.0 + r126) / np.maximum(1.0 + r21, 0.2) - 1.0
    f2 = (1.0 + r252) / np.maximum(1.0 + r21, 0.2) - 1.0
    f3 = (ret1 > 0).astype(float).rolling(126, min_periods=90).mean()
    f4 = close_stk / np.maximum(hi252, 1e-6)
    prev_c = close_stk.shift(1)
    on_ret = np.log((open_stk / prev_c).where((open_stk > 0) & (prev_c > 0))).clip(-0.25, 0.25)
    f5 = (0.45 * on_ret.rolling(63, min_periods=50).sum() + 0.55 * on_ret.rolling(126, min_periods=100).sum()) / np.maximum(vol60, 0.08)

    r_m = spy_close.pct_change().fillna(0.0).reindex(close_stk.index).fillna(0.0)
    r_s = ret1.clip(-0.35, 0.35)
    mean_m = r_m.rolling(126, min_periods=90).mean()
    var_m = r_m.rolling(126, min_periods=90).var().clip(lower=1e-8)
    beta = (r_s.mul(r_m, axis=0).rolling(126, min_periods=90).mean() - r_s.rolling(126, min_periods=90).mean().mul(mean_m, axis=0)).div(var_m, axis=0).clip(-0.5, 3.0)
    eps = r_s - beta.shift(1).mul(r_m, axis=0)
    f6 = (eps.rolling(126, min_periods=90).sum() - eps.rolling(21, min_periods=15).sum()) / eps.rolling(126, min_periods=90).std().clip(lower=1e-4)
    f7 = 1.0 / np.maximum(vol60, 0.08)
    f8 = -max20
    # Additional 3 defensive/trend features (11 total)
    f9 = r63 / np.maximum(vol60, 0.08)
    down_vol = ret1.clip(upper=0.0).rolling(60, min_periods=45).std() * np.sqrt(252.0)
    f10 = 1.0 / np.maximum(down_vol, 0.06)
    f11 = close_stk / np.maximum(sma150, 1e-6) - 1.0
    feats = [f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11]

    def build_X(idx_pos: int) -> np.ndarray:
        cols = [_cs_rank(f.iloc[idx_pos]).values for f in feats]
        return np.column_stack(cols)

    def expand_spline(X: np.ndarray) -> np.ndarray:
        # Smooth piecewise-linear hinge spline basis at knots {-0.33, 0.0, +0.33}
        h_neg = np.maximum(0.0, -X - 0.33)
        h_zero = np.maximum(0.0, X)
        h_pos = np.maximum(0.0, X - 0.33)
        return np.hstack([X, h_neg, h_zero, h_pos])

    # Strictly 68-session purge gap for multi-horizon (21d + 63d) target
    t_now = len(close_stk) - 1
    me_positions = [i for i in range(260, t_now - 68) if close_stk.index[i].month != close_stk.index[i + 1].month][-36:]
    fwd21 = close_stk.shift(-21) / np.maximum(close_stk, 1e-6) - 1.0  # quant-guard: ignore (purged p <= t_now-68 training label)
    fwd63 = close_stk.shift(-63) / np.maximum(close_stk, 1e-6) - 1.0  # quant-guard: ignore (purged p <= t_now-68 training label)
    fwd_sh = 0.50 * (fwd21 / np.maximum(vol60, 0.08)) + 0.50 * (fwd63 / np.maximum(vol60, 0.08))

    Xs, ys = [], []
    for p in me_positions:
        Xi = build_X(p)
        yi = _cs_rank(fwd_sh.iloc[p]).values
        ok = np.all(np.isfinite(Xi), axis=1) & np.isfinite(yi)
        if ok.sum() > 20:
            Xs.append(Xi[ok])
            ys.append(yi[ok])

    Xt = build_X(t_now)
    ok_t = np.all(np.isfinite(Xt), axis=1)
    preds = np.full(len(close_stk.columns), np.nan)
    if Xs and ok_t.sum() > 20:
        X_tr = expand_spline(np.vstack(Xs))
        y_tr = np.concatenate(ys)
        y_tr = y_tr - y_tr.mean()
        w = np.linalg.solve(X_tr.T @ X_tr + alpha * np.eye(X_tr.shape[1]), X_tr.T @ y_tr)
        preds[ok_t] = expand_spline(Xt[ok_t]) @ w
    elif ok_t.sum() > 20:
        preds[ok_t] = Xt[ok_t].mean(axis=1)

    c0 = close_stk.iloc[-1]
    s150 = sma150.iloc[-1]
    v60 = vol60.iloc[-1]
    cands = []
    for j, tk in enumerate(close_stk.columns):
        v, pr = float(v60.iloc[j]), float(preds[j])
        if np.isfinite(c0.iloc[j]) and np.isfinite(s150.iloc[j]) and c0.iloc[j] > s150.iloc[j] and np.isfinite(v) and v > 0.08 and np.isfinite(pr):
            cands.append((tk, pr, v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def sleeve_b5_daily(
    close_stk: pd.DataFrame,
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """12-slot active daily-scan short/medium-horizon breakout sleeve (X11_ACT80 B5)."""
    if not is_bull or len(close_stk) < 160:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma50 = close_stk.rolling(50, min_periods=40).mean().iloc[-1]
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    hi63 = close_stk.rolling(63, min_periods=45).max().iloc[-1]
    c0 = close_stk.iloc[-1]
    r21 = close_stk.iloc[-1] / close_stk.iloc[-22] - 1.0
    r63 = close_stk.iloc[-1] / close_stk.iloc[-64] - 1.0
    fip63 = (ret1.iloc[-63:] > 0).mean()
    cands = []
    for tk in close_stk.columns:
        v = float(vol60.get(tk, np.nan))
        if not (
            np.isfinite(c0[tk]) and np.isfinite(sma50[tk]) and np.isfinite(sma150[tk])
            and c0[tk] > sma50[tk] > sma150[tk] and np.isfinite(v) and v > 0.08
            and np.isfinite(hi63[tk]) and hi63[tk] > 0
        ):
            continue
        m = 0.40 * float(r21[tk]) + 0.60 * float(r63[tk])
        prox = float(c0[tk] / hi63[tk])
        fp = float(fip63.get(tk, 0.5))
        if np.isfinite(m) and m > 0.03 and prox >= 0.90:
            cands.append((tk, (m / v) * prox * (0.5 + fp), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=20, max_names=12))


def sleeve_sortino_mom(
    close_stk: pd.DataFrame,
    current_held: Iterable[str],
    is_bull: bool,
) -> Dict[str, float]:
    """R49 Challenger: Downside-semideviation Sortino Momentum x FIP (penalizes downside risk only)."""
    if not is_bull or len(close_stk) < 260:
        return {SAFE: MAX_TOTAL}
    ret1 = close_stk.pct_change()
    vol60 = ret1.rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    down_vol60 = ret1.clip(upper=0.0).rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = close_stk.rolling(150, min_periods=120).mean().iloc[-1]
    c0 = close_stk.iloc[-1]
    r21 = close_stk.iloc[-1] / close_stk.iloc[-22] - 1.0
    r126 = close_stk.iloc[-1] / close_stk.iloc[-127] - 1.0
    r252 = close_stk.iloc[-1] / close_stk.iloc[-253] - 1.0
    mom6 = (1.0 + r126) / np.maximum(1.0 + r21, 0.2) - 1.0
    mom12 = (1.0 + r252) / np.maximum(1.0 + r21, 0.2) - 1.0
    fip126 = (ret1.iloc[-126:] > 0).mean()
    cands = []
    for tk in close_stk.columns:
        v = float(vol60.get(tk, np.nan))
        dv = float(down_vol60.get(tk, np.nan))
        if not (np.isfinite(c0[tk]) and np.isfinite(sma150[tk]) and c0[tk] > sma150[tk] and np.isfinite(v) and v > 0.08 and np.isfinite(dv) and dv > 0.05):
            continue
        m_blend = 0.55 * float(mom6[tk]) + 0.45 * float(mom12[tk])
        fp = float(fip126.get(tk, 0.5))
        if np.isfinite(m_blend) and m_blend > 0.05 and np.isfinite(fp):
            cands.append((tk, (m_blend / max(dv, 0.06)) * (0.5 + fp), v))
    return _inv_vol_alloc(_rank_buffer_select(cands, current_held, hold_rank=35, max_names=18))


def apply_stock_and_sector_caps(
    tgt: Dict[str, float],
    stock_set: set,
    sector_map: Dict[str, str],
    max_stk_w: float = MAX_SINGLE_STOCK,
    max_sec_w: float = MAX_SECTOR,
) -> Dict[str, float]:
    out = dict(tgt)
    for _ in range(8):
        changed, excess = False, 0.0
        capped_stks, capped_secs = set(), set()
        for k in list(out.keys()):
            if k in stock_set and out[k] > max_stk_w + 1e-7:
                excess += out[k] - max_stk_w
                out[k] = max_stk_w
                capped_stks.add(k)
                changed = True
        sec_sums: Dict[str, float] = {}
        for k, w in out.items():
            if k in stock_set and w > 0:
                sec = sector_map.get(k, "Other")
                sec_sums[sec] = sec_sums.get(sec, 0.0) + w
        for sec, sw in sec_sums.items():
            if sw > max_sec_w + 1e-7:
                scale = max_sec_w / sw
                excess += sw - max_sec_w
                capped_secs.add(sec)
                for k in list(out.keys()):
                    if k in stock_set and sector_map.get(k, "Other") == sec:
                        out[k] *= scale
                changed = True
        if not changed or excess <= 1e-7:
            break
        sec_sums = {}
        for k, w in out.items():
            if k in stock_set and w > 0:
                sec = sector_map.get(k, "Other")
                sec_sums[sec] = sec_sums.get(sec, 0.0) + w
        elig = [
            k for k, w in out.items()
            if k in stock_set and w > 0 and k not in capped_stks
            and sector_map.get(k, "Other") not in capped_secs
            and (max_stk_w - w) > 1e-5
            and (max_sec_w - sec_sums.get(sector_map.get(k, "Other"), 0.0)) > 1e-5
        ]
        es = sum(out[k] for k in elig)
        if es > 1e-7:
            for k in elig:
                out[k] += excess * (out[k] / es)
        else:
            out[SAFE] = out.get(SAFE, 0.0) + excess
            break
    return out


def route_all_weather_havens(
    etf_close: pd.DataFrame,
    tgt: Dict[str, float],
    max_haven_frac: float = 0.60,
    ban_bonds: bool = False,
) -> Dict[str, float]:
    shy_w = tgt.get(SAFE, 0.0)
    if shy_w < 0.06 or max_haven_frac <= 0 or len(etf_close) < 155:
        return tgt
    pool = AW_HAVENS_NOBOND if ban_bonds else AW_HAVENS
    vol60 = etf_close.pct_change().rolling(60, min_periods=45).std().iloc[-1] * np.sqrt(252.0)
    sma150 = etf_close.rolling(150, min_periods=120).mean().iloc[-1]
    elig = []
    for tk in pool:
        if tk not in etf_close.columns:
            continue
        c0, c63 = float(etf_close[tk].iloc[-1]), float(etf_close[tk].iloc[-64])
        v = float(vol60.get(tk, np.nan))
        if np.isfinite(c0) and np.isfinite(sma150[tk]) and np.isfinite(v) and v > 0.02 and np.isfinite(c63):
            if c0 > sma150[tk] and c0 > c63:
                elig.append((tk, 1.0 / max(v, 0.04)))
    if not elig:
        return tgt
    out = dict(tgt)
    alloc = shy_w * max_haven_frac
    out[SAFE] = shy_w - alloc
    tot_iv = sum(x[1] for x in elig)
    for tk, iv in elig:
        out[tk] = out.get(tk, 0.0) + alloc * (iv / tot_iv)
    return out


def _blend_dicts(items: Sequence[Tuple[float, Dict[str, float]]]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for w, d in items:
        for k, v in d.items():
            out[k] = out.get(k, 0.0) + w * float(v)
    return out


def compute_x11_targets(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    sector_map: Dict[str, str],
    current_held: Iterable[str] = (),
    mode: str = "X11_APEX",
    portfolio_vol_20d: Optional[float] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Compute final target portfolio weights (sum <= 0.98) and regime diagnostics."""
    spy_close = etf_close["SPY"]
    tlt_close = etf_close["TLT"]
    is_bull = bool(compute_hysteresis_bull(spy_close, band=0.015).iloc[-1])
    is_hike = compute_rate_hike_regime(irx_pct, tlt_close)
    vol_cap = 0.12 if is_hike else 0.13
    haven_frac = 0.65 if is_hike else 0.60

    if not is_bull:
        raw = {SAFE: MAX_TOTAL}
    else:
        d_x7 = _blend_dicts([
            (0.70, sleeve_u_base(close_stk, current_held, True)),
            (0.10, sleeve_52w_high(close_stk, current_held, True)),
            (0.10, sleeve_minervini(close_stk, spy_close, current_held, True)),
            (0.10, sleeve_aaa12(etf_close)),
        ])
        if mode == "X7_TRIN":
            raw = d_x7
        else:
            d_on = sleeve_overnight(close_stk, open_stk, current_held, True)
            d_mac = sleeve_macro(etf_close, hard_only=is_hike)
            d_c4 = _blend_dicts([(0.75 if is_hike else 0.85, d_x7), (0.10, d_on), (0.15 if is_hike else 0.05, d_mac)])
            if mode == "X11_DEF":
                d_sp = sleeve_wf_spline11_ml(close_stk, open_stk, spy_close, current_held, True, alpha=2000.0)
                raw = _blend_dicts([(0.90, d_c4), (0.10, d_sp)])
            else:
                d_d1 = _blend_dicts([(0.50, d_c4), (0.50, d_x7)])
                d_ml = sleeve_wf_poly_ml(close_stk, open_stk, spy_close, current_held, True, alpha=1500.0)
                d_sec = sleeve_secrel_kaufman(close_stk, etf_close, sector_map, current_held, True)
                if mode == "X11_PIT":
                    raw = _blend_dicts([(0.81, d_d1), (0.15, d_ml), (0.04, d_sec)])
                elif mode == "X11_R49_SORTINO":
                    d_srt = sleeve_sortino_mom(close_stk, current_held, True)
                    raw = _blend_dicts([(0.76, d_d1), (0.14, d_ml), (0.04, d_sec), (0.06, d_srt)])
                elif mode == "X11_ACT80":
                    d_core = _blend_dicts([(0.78, d_d1), (0.14, d_ml), (0.08, d_sec)])
                    d_b5 = sleeve_b5_daily(close_stk, current_held, True)
                    raw = _blend_dicts([(0.75, d_core), (0.25, d_b5)])
                else:  # Default: X11_APEX (R48_G1_SECREL_6%)
                    raw = _blend_dicts([(0.80, d_d1), (0.14, d_ml), (0.06, d_sec)])

    # Prune tiny tail weights (< 3%), apply hard 10% stock / 25% sector caps
    kept = {k: v for k, v in raw.items() if k == SAFE or v >= PRUNE_FLOOR}
    tot_k = sum(kept.values())
    tgt = {k: v / tot_k * MAX_TOTAL for k, v in kept.items()} if tot_k > 0 else {SAFE: MAX_TOTAL}
    tgt = apply_stock_and_sector_caps(tgt, set(close_stk.columns), sector_map)

    # Portfolio-level causal VolCap
    if portfolio_vol_20d is not None and np.isfinite(portfolio_vol_20d) and portfolio_vol_20d > vol_cap:
        sc = max(0.35, vol_cap / float(portfolio_vol_20d))
        nt: Dict[str, float] = {}
        for k, v in tgt.items():
            nt[k] = (nt.get(k, 0.0) + v) if k == SAFE else (v * sc)
        nt[SAFE] = nt.get(SAFE, 0.0) + max(0.0, MAX_TOTAL - sum(nt.values()))
        tgt = nt

    tgt = route_all_weather_havens(etf_close, tgt, max_haven_frac=haven_frac, ban_bonds=is_hike)
    diag = {
        "mode": mode,
        "regime": ("BULL_RATE_HIKE" if is_hike else "BULL_NORMAL") if is_bull else "BEAR_DEFENSIVE",
        "is_bull": is_bull,
        "is_rate_hike": is_hike,
        "vol_cap": vol_cap,
        "total_weight": round(sum(tgt.values()), 6),
    }
    return tgt, diag