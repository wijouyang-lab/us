"""X12 Multi-Engine Production Signal & Risk Engine (Paper Only).

Strictly causal, 1.0x zero-leverage, $0 free data (yfinance), pure NumPy/Pandas (zero sklearn).
Ported 1:1 from the local 20Y research harness (Rounds 51-57, research_r49/*.py) so that live
targets reproduce the backtested signal exactly (see tests/test_x12_engine.py parity checks).

Engines
  - COMP_A   : cross-sectional rank-sum of 35% VCP coil + 30% Clenow R^2 trend + 35% sector-neutral
               idiosyncratic momentum / IVOL, rank-buffered (hold_rank), correlation-penalized inverse-vol.
  - BAB_QUAL : low beta252 + low downside vol + FIP252 + 52w-high proximity (stocks > SMA200).
  - CTA_V3   : always-on bucketed cross-asset trend (Metals GLD/SLV, Rates TLT/IEF/TIP, USD UUP,
               Commodities DBC), #1 positive-trend asset per bucket, 1/vol60 weights, idle -> SHY.
               TLT/IEF banned in rate-hike regime.

Modes (verified 20Y 2006-12-07..2026-12-07, $50K integer-share, T+1 open, VIX-tiered slippage,
-0.55%/yr div tax, -2.0%/yr stock survivorship haircut, rf=^IRX; DSR counts N=314 trials):
  - X12_GROWTH : 65% COMP_A(15 names) + 35% CTA_V3   TORT ExSh 1.073 / CleanPIT 0.847 / MDD -11.48%
  - X12_APEX   : 45% COMP_A(15 names) + 55% CTA_V3   TORT ExSh 1.114 / CleanPIT 0.902 / MDD  -8.56%
  - X12_PIT    : 45% [65% COMP_A(10) + 35% BAB_QUAL(8)] + 55% CTA_V3
                                                     TORT ExSh 1.054 / CleanPIT 0.947 / MDD  -8.88%
Bear regime (SPY +-1.5% SMA200 hysteresis): 98% SHY routed 60%/65% into positive-trend havens.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import x11_apex_engine as x11

SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_SINGLE_STOCK = 0.10
MAX_SECTOR = 0.25
PRUNE_FLOOR = 0.008
AW_HAVENS = ["GLD", "IEF", "TLT", "TIP", "UUP", "DBC"]
AW_HAVENS_NOBOND = ["GLD", "TIP", "UUP", "DBC"]
CTA_BUCKETS_NORM = {"metals": ["GLD", "SLV"], "rates": ["TLT", "IEF", "TIP"], "usd": ["UUP"], "comm": ["DBC"]}
CTA_BUCKETS_HIKE = {"metals": ["GLD", "SLV"], "rates": ["TIP"], "usd": ["UUP"], "comm": ["DBC"]}
GICS_TO_ETF = x11.GICS_TO_ETF

X12_MODES = ("X12_GROWTH", "X12_APEX", "X12_PIT")

# Per-mode configuration (exactly the research specs that were red-teamed)
MODE_CFG: Dict[str, Dict[str, float]] = {
    "X12_GROWTH": {"cta_w": 0.35, "bab_w": 0.0, "comp_n": 15, "comp_hr": 45, "bab_n": 8, "bab_hr": 30},
    "X12_APEX": {"cta_w": 0.55, "bab_w": 0.0, "comp_n": 15, "comp_hr": 45, "bab_n": 8, "bab_hr": 30},
    "X12_PIT": {"cta_w": 0.55, "bab_w": 0.35, "comp_n": 10, "comp_hr": 35, "bab_n": 8, "bab_hr": 30},
}

# Execution parameters used in the research harness (consumed by mom_stop12_5.py / shadow_race.py)
STOP_BULL_K = 1.15
STOP_BULL_CLIP = (0.14, 0.28)
STOP_BEAR_K = 0.75
STOP_BEAR_CLIP = (0.10, 0.20)
REBALANCE_DEADBAND = 0.02
VOL_CAP_NORM = 0.13
VOL_CAP_HIKE = 0.12


def vol_adaptive_stop_ratio(vol60_ann: float, is_bull: bool) -> float:
    """X12 trailing stop line ratio vs 20-session closing high."""
    v = float(vol60_ann) if (vol60_ann is not None and np.isfinite(vol60_ann) and vol60_ann > 0) else 0.24
    if is_bull:
        dist = float(np.clip(STOP_BULL_K * v, *STOP_BULL_CLIP))
    else:
        dist = float(np.clip(STOP_BEAR_K * v, *STOP_BEAR_CLIP))
    return 1.0 - dist


# ----------------------------------------------------------------------------
# Feature helpers (identical formulas to research_r49/backtest_harness.py & r51-r56)
# ----------------------------------------------------------------------------
def _cs_pct(row: pd.Series) -> np.ndarray:
    return row.rank(pct=True).values.astype(np.float64)


def _clenow_last(log_c: np.ndarray, w: int) -> np.ndarray:
    """Annualized log-OLS slope * R^2 on the last `w` rows (NaN unless the full window is finite)."""
    T, N = log_c.shape
    out = np.full(N, np.nan, dtype=np.float64)
    if T < w:
        return out
    win = log_c[T - w : T]
    valid = np.all(np.isfinite(win), axis=0)
    if not np.any(valid):
        return out
    x = np.arange(w, dtype=np.float64)
    xm = x - x.mean()
    sxx = float(np.sum(xm ** 2))
    y = win[:, valid]
    ym = y - y.mean(axis=0, keepdims=True)
    sxy = xm @ ym
    syy = np.sum(ym ** 2, axis=0)
    slope = sxy / sxx
    r2 = np.where(syy > 1e-12, (sxy ** 2) / (sxx * syy), 0.0)
    out[valid] = np.clip(np.exp(slope * 252.0) - 1.0, -0.9, 5.0) * r2
    return out


def _sector_etf_for(tk: str, sector_map: Dict[str, str], etf_cols: Sequence[str]) -> str:
    e = GICS_TO_ETF.get(sector_map.get(tk, "Other"), "SPY")
    return e if e in etf_cols else "SPY"


class X12Features:
    """Last-bar strictly causal feature snapshot built from full price history up to signal date."""

    def __init__(self, close_stk: pd.DataFrame, etf_close: pd.DataFrame, sector_map: Dict[str, str]):
        c = close_stk.astype("float64")
        ec = etf_close.astype("float64")
        self.close_stk = c
        self.etf_close = ec
        self.sector_map = sector_map
        self.stk_cols = list(c.columns)
        n = len(self.stk_cols)

        ret1 = c.pct_change()
        vol60 = ret1.rolling(60, min_periods=45).std() * np.sqrt(252.0)
        down_vol60 = ret1.clip(upper=0.0).rolling(60, min_periods=45).std() * np.sqrt(252.0)
        sma150 = c.rolling(150, min_periods=120).mean()
        sma200 = c.rolling(200, min_periods=180).mean()
        hi252 = c.rolling(252, min_periods=200).max()
        r126 = c / c.shift(126) - 1.0
        r252 = c / c.shift(252) - 1.0
        vol15 = ret1.rolling(15, min_periods=12).std() * np.sqrt(252.0)

        self.c0 = c.iloc[-1].values
        self.vol60 = vol60.iloc[-1].values
        self.sma150 = sma150.iloc[-1].values
        self.sma200 = sma200.iloc[-1].values
        self.r126 = r126.iloc[-1].values
        self.r252 = r252.iloc[-1].values

        # Clenow R^2 (90d + 180d)
        log_c = np.log(c.where(c > 0)).values
        clenow_blend = 0.5 * _clenow_last(log_c, 90) + 0.5 * _clenow_last(log_c, 180)

        # Sector-neutral idiosyncratic momentum / IVOL
        etf_r1 = ec.pct_change()
        sec_etf = [_sector_etf_for(tk, sector_map, list(ec.columns)) for tk in self.stk_cols]
        sec_r_mat = np.column_stack([etf_r1[e].fillna(0.0).values for e in sec_etf]) if n else np.zeros((len(c), 0))
        sec_r_df = pd.DataFrame(sec_r_mat, index=c.index, columns=c.columns)
        rs_df = pd.DataFrame(ret1.clip(-0.35, 0.35).fillna(0.0).values, index=c.index, columns=c.columns)
        mean_sec = sec_r_df.rolling(126, min_periods=90).mean()
        var_sec = sec_r_df.rolling(126, min_periods=90).var().clip(lower=1e-8)
        beta_sec = (
            (rs_df * sec_r_df).rolling(126, min_periods=90).mean() - rs_df.rolling(126, min_periods=90).mean() * mean_sec
        ).div(var_sec).clip(-0.5, 3.0)
        eps_sec = rs_df - beta_sec.shift(1) * sec_r_df
        ivol60 = eps_sec.rolling(60, min_periods=45).std() * np.sqrt(252.0)
        idio_ret126 = eps_sec.rolling(126, min_periods=90).sum() - eps_sec.rolling(15, min_periods=10).sum()
        idio_sharpe = (idio_ret126 / ivol60.clip(lower=0.06)).iloc[-1].values

        vcp_ratio = (vol15 / vol60.clip(lower=0.06)).iloc[-1].values

        # COMP_A composite (cross-sectional percentile ranks at the signal bar)
        v60c = np.maximum(np.where(np.isfinite(self.vol60), self.vol60, np.nan), 0.08)
        prox252 = self.c0 / np.maximum(hi252.iloc[-1].values, 1e-6)
        s_vcp = (self.r126 / v60c) * prox252 / np.maximum(vcp_ratio, 0.4)
        s_clenow = clenow_blend / v60c
        idx = c.columns
        rk_vcp = _cs_pct(pd.Series(s_vcp, index=idx))
        rk_clenow = _cs_pct(pd.Series(s_clenow, index=idx))
        rk_idio = _cs_pct(pd.Series(idio_sharpe, index=idx))
        self.comp_a = 0.35 * rk_vcp + 0.30 * rk_clenow + 0.35 * rk_idio
        with np.errstate(invalid="ignore"):
            self.base_ok = (
                np.isfinite(self.c0) & np.isfinite(self.sma150) & (self.c0 > self.sma150)
                & np.isfinite(self.vol60) & (self.vol60 > 0.08) & np.isfinite(self.r126) & (self.r126 > 0.05)
            )

        # BAB_QUAL (low beta252 + low downside vol + FIP252 + 52w-high proximity)
        ret_s = ret1.clip(-0.35, 0.35)
        if "SPY" in ec.columns:
            r_m = ec["SPY"].pct_change().fillna(0.0).reindex(c.index).fillna(0.0)
        else:
            r_m = pd.Series(0.0, index=c.index)
        var_m = r_m.rolling(252, min_periods=180).var().clip(lower=1e-8)
        mean_m = r_m.rolling(252, min_periods=180).mean()
        beta252 = (
            ret_s.mul(r_m, axis=0).rolling(252, min_periods=180).mean()
            - ret_s.rolling(252, min_periods=180).mean().mul(mean_m, axis=0)
        ).div(var_m, axis=0).clip(0.15, 2.5)
        fip252 = (ret_s > 0).astype(float).rolling(252, min_periods=180).mean()
        rk_low_beta = _cs_pct(1.0 / beta252.iloc[-1])
        rk_fip252 = _cs_pct(fip252.iloc[-1])
        rk_prox = _cs_pct(pd.Series(prox252, index=idx))
        rk_low_dv = _cs_pct(1.0 / down_vol60.clip(lower=0.06).iloc[-1])
        self.bab_score = 0.35 * rk_low_beta + 0.25 * rk_low_dv + 0.20 * rk_fip252 + 0.20 * rk_prox
        with np.errstate(invalid="ignore"):
            self.bab_ok = (
                np.isfinite(self.c0) & np.isfinite(self.sma200) & (self.c0 > self.sma200)
                & np.isfinite(self.r252) & (self.r252 > 0.02) & np.isfinite(self.vol60) & (self.vol60 > 0.06)
            )

        # Trailing 60-session daily returns (NaN -> 0) for correlation-penalized weighting
        self.ret60 = c.pct_change().fillna(0.0).iloc[-60:]
        self.n_bars = len(c)

        # ETF trend snapshot
        self.etf_vol60 = (etf_r1.rolling(60, min_periods=45).std() * np.sqrt(252.0)).iloc[-1]
        self.etf_sma150 = ec.rolling(150, min_periods=120).mean().iloc[-1]
        self.etf_c0 = ec.iloc[-1]
        self.etf_c63 = ec.iloc[-64] if len(ec) >= 64 else pd.Series(np.nan, index=ec.columns)
        self.etf_r63 = (ec / ec.shift(63) - 1.0).iloc[-1]
        self.etf_r126 = (ec / ec.shift(126) - 1.0).iloc[-1]
        self.etf_r252 = (ec / ec.shift(252) - 1.0).iloc[-1]


def _rank_buffer_select(cands: List[Tuple[str, float, float]], held: Iterable[str], hold_rank: int, max_names: int):
    cands.sort(key=lambda x: x[1], reverse=True)
    held_set = set(held)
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


def _inv_vol_alloc(chosen, total: float = MAX_TOTAL) -> Dict[str, float]:
    if not chosen:
        return {SAFE: total}
    ivs = np.array([1.0 / max(v, 0.08) for _, _, v in chosen], dtype=float)
    ws = ivs / ivs.sum() * total
    return {tk: float(w) for (tk, _, _), w in zip(chosen, ws)}


def corr_penalized_alloc(f: X12Features, chosen, total: float = MAX_TOTAL) -> Dict[str, float]:
    """Weight by 1 / (vol60 * sqrt(0.35 + avg pairwise co-movement over 60d))."""
    if not chosen:
        return {SAFE: total}
    if len(chosen) <= 2 or f.n_bars < 66:
        return _inv_vol_alloc(chosen, total=total)
    tks = [x[0] for x in chosen]
    vols = np.array([max(x[2], 0.08) for x in chosen], dtype=float)
    R = f.ret60[tks].values
    std = np.std(R, axis=0, ddof=1)
    valid = std > 1e-6
    corr_pen = np.ones(len(tks), dtype=float)
    if valid.sum() >= 3:
        Rn = R[:, valid] / std[valid]
        C = (Rn.T @ Rn) / max(len(R) - 1, 1)
        np.fill_diagonal(C, 0.0)
        avg_c = np.clip(C.sum(axis=1) / max(valid.sum() - 1, 1), 0.05, 0.95)
        corr_pen[valid] = np.sqrt(0.35 + avg_c)
    raw_w = 1.0 / (vols * corr_pen)
    ws = raw_w / raw_w.sum() * total
    return {tk: float(w) for tk, w in zip(tks, ws)}


def sleeve_comp_a(f: X12Features, held: Iterable[str], max_names: int, hold_rank: int) -> Dict[str, float]:
    sc = f.comp_a
    v = f.vol60
    with np.errstate(invalid="ignore"):
        ok = f.base_ok & np.isfinite(sc) & np.isfinite(v) & (v > 0.08)
    cands = [(f.stk_cols[j], float(sc[j]), float(v[j])) for j in np.where(ok)[0]]
    return corr_penalized_alloc(f, _rank_buffer_select(cands, held, hold_rank, max_names))


def sleeve_bab_qual(f: X12Features, held: Iterable[str], max_names: int, hold_rank: int) -> Dict[str, float]:
    sc = f.bab_score
    v = f.vol60
    ok = f.bab_ok & np.isfinite(sc) & np.isfinite(v)
    cands = [(f.stk_cols[j], float(sc[j]), float(v[j])) for j in np.where(ok)[0]]
    return corr_penalized_alloc(f, _rank_buffer_select(cands, held, hold_rank, max_names))


def sleeve_cta_v3(f: X12Features, is_hike: bool) -> Dict[str, float]:
    buckets = CTA_BUCKETS_HIKE if is_hike else CTA_BUCKETS_NORM
    chosen: List[Tuple[str, float]] = []
    for _, tks in buckets.items():
        best_tk, best_sc, best_v = None, -1e9, 0.10
        for tk in tks:
            if tk not in f.etf_close.columns:
                continue
            vals = [float(f.etf_c0[tk]), float(f.etf_sma150[tk]), float(f.etf_vol60[tk]),
                    float(f.etf_r63[tk]), float(f.etf_r126[tk]), float(f.etf_r252[tk])]
            c0, s150, v, r63, r126, r252 = vals
            if not all(np.isfinite(x) for x in vals) or v <= 0.02:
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
    active_frac = min(1.0, len(chosen) / 2.0) * MAX_TOTAL
    tot_iv = sum(x[1] for x in chosen)
    out = {tk: float(active_frac * (iv / tot_iv)) for tk, iv in chosen}
    rem = MAX_TOTAL - sum(out.values())
    if rem > 1e-4:
        out[SAFE] = out.get(SAFE, 0.0) + rem
    return out


def _blend(items: Sequence[Tuple[float, Dict[str, float]]]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for w, d in items:
        if w <= 0:
            continue
        for k, v in d.items():
            out[k] = out.get(k, 0.0) + w * float(v)
    return out


def apply_caps_and_havens(
    f: X12Features,
    raw: Dict[str, float],
    is_hike: bool,
    port_vol_20d: Optional[float],
    prune_floor: float = PRUNE_FLOOR,
    vol_cap_norm: float = VOL_CAP_NORM,
    vol_cap_hike: float = VOL_CAP_HIKE,
    haven_norm: float = 0.60,
    haven_hike: float = 0.65,
) -> Dict[str, float]:
    """Prune -> 10% stock / 25% sector caps -> causal VolCap -> All-Weather haven routing."""
    stock_set = set(f.stk_cols)
    sector_map = f.sector_map
    kept = {k: v for k, v in raw.items() if k == SAFE or v >= prune_floor}
    tot = sum(kept.values())
    out = {k: v / tot * MAX_TOTAL for k, v in kept.items()} if tot > 0 else {SAFE: MAX_TOTAL}

    for _ in range(8):
        changed, excess = False, 0.0
        cap_stks, cap_secs = set(), set()
        for k in list(out.keys()):
            if k in stock_set and out[k] > MAX_SINGLE_STOCK + 1e-7:
                excess += out[k] - MAX_SINGLE_STOCK
                out[k] = MAX_SINGLE_STOCK
                cap_stks.add(k)
                changed = True
        sec_sums: Dict[str, float] = {}
        for k, w in out.items():
            if k in stock_set and w > 0:
                s = sector_map.get(k, "Other")
                sec_sums[s] = sec_sums.get(s, 0.0) + w
        for s, sw in sec_sums.items():
            if sw > MAX_SECTOR + 1e-7:
                scl = MAX_SECTOR / sw
                excess += sw - MAX_SECTOR
                cap_secs.add(s)
                for k in list(out.keys()):
                    if k in stock_set and sector_map.get(k, "Other") == s:
                        out[k] *= scl
                changed = True
        if not changed or excess <= 1e-7:
            break
        sec_sums = {}
        for k, w in out.items():
            if k in stock_set and w > 0:
                s = sector_map.get(k, "Other")
                sec_sums[s] = sec_sums.get(s, 0.0) + w
        elig = [
            k for k, w in out.items()
            if k in stock_set and w > 0 and k not in cap_stks
            and sector_map.get(k, "Other") not in cap_secs
            and (MAX_SINGLE_STOCK - w) > 1e-5
            and (MAX_SECTOR - sec_sums.get(sector_map.get(k, "Other"), 0.0)) > 1e-5
        ]
        es = sum(out[k] for k in elig)
        if es > 1e-7:
            for k in elig:
                out[k] += excess * (out[k] / es)
        else:
            out[SAFE] = out.get(SAFE, 0.0) + excess
            break

    vcap = vol_cap_hike if is_hike else vol_cap_norm
    if port_vol_20d is not None and np.isfinite(port_vol_20d) and port_vol_20d > vcap:
        scl = max(0.35, vcap / float(port_vol_20d))
        nt: Dict[str, float] = {}
        for k, v in out.items():
            nt[k] = (nt.get(k, 0.0) + v) if k == SAFE else (v * scl)
        nt[SAFE] = nt.get(SAFE, 0.0) + max(0.0, MAX_TOTAL - sum(nt.values()))
        out = nt

    h_frac = haven_hike if is_hike else haven_norm
    shy_w = out.get(SAFE, 0.0)
    if shy_w >= 0.06 and h_frac > 0:
        pool = AW_HAVENS_NOBOND if is_hike else AW_HAVENS
        elig_h = []
        for tk in pool:
            if tk not in f.etf_close.columns:
                continue
            c0, c63 = float(f.etf_c0[tk]), float(f.etf_c63[tk])
            s150, v = float(f.etf_sma150[tk]), float(f.etf_vol60[tk])
            if np.isfinite(c0) and np.isfinite(c63) and np.isfinite(s150) and np.isfinite(v) and v > 0.02:
                if c0 > s150 and c0 > c63:
                    elig_h.append((tk, 1.0 / max(v, 0.04)))
        if elig_h:
            alloc = shy_w * h_frac
            out[SAFE] = shy_w - alloc
            tot_iv = sum(x[1] for x in elig_h)
            for tk, iv in elig_h:
                out[tk] = out.get(tk, 0.0) + alloc * (iv / tot_iv)
    return out


def compute_x12_targets(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    sector_map: Dict[str, str],
    current_held: Iterable[str] = (),
    mode: str = "X12_GROWTH",
    portfolio_vol_20d: Optional[float] = None,
    is_bull: Optional[bool] = None,
    is_hike: Optional[bool] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Compute final X12 target weights (sum == 0.98) and regime diagnostics at the last bar."""
    if mode not in MODE_CFG:
        raise ValueError(f"unknown X12 mode: {mode}")
    cfg = MODE_CFG[mode]
    if is_bull is None:
        is_bull = bool(x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).iloc[-1])
    if is_hike is None:
        tlt = etf_close["TLT"] if "TLT" in etf_close.columns else etf_close["SHY"]
        is_hike = bool(x11.compute_rate_hike_regime(irx_pct, tlt))
    held = [str(h) for h in current_held]
    f = X12Features(close_stk, etf_close, sector_map)

    if not is_bull:
        tgt = apply_caps_and_havens(f, {SAFE: MAX_TOTAL}, is_hike, None)
    else:
        d_eq = sleeve_comp_a(f, held, int(cfg["comp_n"]), int(cfg["comp_hr"]))
        if cfg["bab_w"] > 0:
            d_bab = sleeve_bab_qual(f, held, int(cfg["bab_n"]), int(cfg["bab_hr"]))
            d_eq = _blend([(1.0 - cfg["bab_w"], d_eq), (cfg["bab_w"], d_bab)])
        d_eq_capped = apply_caps_and_havens(f, d_eq, is_hike, portfolio_vol_20d)
        d_cta = sleeve_cta_v3(f, is_hike)
        tgt = _blend([(1.0 - cfg["cta_w"], d_eq_capped), (cfg["cta_w"], d_cta)])

    tgt = {k: float(v) for k, v in tgt.items() if np.isfinite(v) and v > 1e-9}
    diag = {
        "mode": mode,
        "regime": ("BULL_RATE_HIKE" if is_hike else "BULL_NORMAL") if is_bull else "BEAR_DEFENSIVE",
        "is_bull": bool(is_bull),
        "is_rate_hike": bool(is_hike),
        "vol_cap": VOL_CAP_HIKE if is_hike else VOL_CAP_NORM,
        "cta_weight": cfg["cta_w"] if is_bull else 0.0,
        "total_weight": round(sum(tgt.values()), 6),
    }
    return tgt, diag
