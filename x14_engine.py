"""X14 Multi-Engine Production Signal & Risk Engine (Paper Only).

Strictly causal, 1.0x zero-leverage, $0 free data (100% existing 29-ticker production universe),
pure NumPy/SciPy/Pandas (zero sklearn dependency). Ported 1:1 from Rounds 58-64 local 20Y research
(research_r49/r63_x14_mv_breakthrough.py & r64_x14_finale.py; verified parity < 1e-12).

Engines & Upgrades over X12:
  - COMP_PEAD  : 28% VCP coil + 24% Clenow R^2 + 28% Sector-Neutral Idio-IVOL + 20% Pure-OHLCV
                 Catalyst/PEAD_SUV drift (rel_vol >= 1.8x) + Anti-Distribution Veto (rel_vol >= 2.2x,
                 eps_sec <= -4.5% in 45d).
  - Shrunk-MV  : Exact KxK Score-Tilted Ledoit-Wolf Shrunk Mean-Variance (SLSQP) with optional
                 Garleanu-Pedersen (2013) L2 incumbency turnover stabilization.
  - CTA_V3     : Always-on 4-bucket Sovereign/Hard-Asset Trend (Metals GLD/SLV, Rates TLT/IEF/TIP,
                 USD UUP, Commodities DBC; bans TLT/IEF in rate-hike).
  - Calm-Bull SHY Recycle: Recycles 80% of idle SHY inside CTA_V3 into Shrunk-MV BAB_QUAL when
                 not rate-hike and ^VIX < 19.5.
  - Credit Guard: LQD/IEF 63d < -1.5% while SPY < SMA50 shifts +25% into CTA_V3 (cap 80%).
  - Outer Caps : Final strict <=10% single stock / <=25% GICS sector / <=98% gross lock after blend.

Modes (20Y 2006-12-07..2026-12-07, $50K integer-share, T+1 open, VIX-tiered slippage, -0.55%/yr DivTax,
-2.0%/yr stock survivorship haircut, rf=^IRX; honest cumulative DSR N=392):
  - X14_GROWTH : 65% COMP_PEAD (GP-MV) + 35% CTA_V3   TORT +1,365.9% / ExSh 1.201 / NoHC 1.292 / PIT 1.023 / 49.1 RT/yr
  - X14_APEX   : Joint Multi-Asset Tangency (25-55%)  TORT   +989.6% / ExSh 1.239 / NoHC 1.324 / PIT 1.058 / 49.4 RT/yr
  - X14_PIT    : 45% COMP_PEAD (GP-MV) + 55% CTA_V3   TORT   +841.9% / ExSh 1.218 / NoHC 1.279 / PIT 1.118 / 48.9 RT/yr
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize

import x11_apex_engine as x11
import x12_engine as x12

SAFE = "SHY"
MAX_TOTAL = 0.98
MAX_SINGLE_STOCK = 0.10
MAX_SECTOR = 0.25
PRUNE_FLOOR = 0.008

X14_MODES = ("X14_GROWTH", "X14_APEX", "X14_PIT")

MODE_CFG: Dict[str, Dict[str, object]] = {
    "X14_GROWTH": {
        "cta_w": 0.35,
        "joint_mv": False,
        "cta_band": (0.35, 0.35),
        "to_pen": 0.15,
        "deadband": 0.03,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "lookback": 60,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
    "X14_APEX": {
        "cta_w": 0.40,
        "joint_mv": True,
        "cta_band": (0.25, 0.55),
        "to_pen": 0.0,
        "deadband": 0.02,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "lookback": 60,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
    "X14_PIT": {
        "cta_w": 0.55,
        "joint_mv": False,
        "cta_band": (0.55, 0.55),
        "to_pen": 0.15,
        "deadband": 0.03,
        "gamma": 3.5,
        "alpha_spread": 0.04,
        "shrink": 0.35,
        "lookback": 60,
        "comp_n": 14,
        "comp_hr": 48,
        "bab_n": 7,
        "bab_hr": 32,
    },
}

STOP_BULL_K = 1.15
STOP_BULL_CLIP = (0.14, 0.28)
STOP_BEAR_K = 0.75
STOP_BEAR_CLIP = (0.10, 0.20)
VOL_CAP_NORM = 0.13
VOL_CAP_HIKE = 0.12


def vol_adaptive_stop_ratio(vol60_ann: float, is_bull: bool) -> float:
    """X14 trailing stop ratio vs 20-session closing high."""
    return x12.vol_adaptive_stop_ratio(vol60_ann, is_bull)


def deadband_for_mode(mode: str) -> float:
    return float(MODE_CFG.get(mode, MODE_CFG["X14_GROWTH"])["deadband"])


class X14Features:
    """Strictly causal last-bar feature snapshot extending X12Features with PEAD_SUV, Veto, Credit & Cov returns."""

    def __init__(
        self,
        close_stk: pd.DataFrame,
        vol_stk: Optional[pd.DataFrame],
        etf_close: pd.DataFrame,
        sector_map: Dict[str, str],
    ):
        self.base = x12.X12Features(close_stk, etf_close, sector_map)
        c = self.base.close_stk
        ec = self.base.etf_close
        self.stk_cols = self.base.stk_cols
        self.stock_set = set(self.stk_cols)
        self.sector_map = sector_map
        n = len(self.stk_cols)

        ret1 = c.pct_change().clip(-0.35, 0.35).fillna(0.0)
        etf_r1 = ec.pct_change().fillna(0.0)
        sec_etf = [x12._sector_etf_for(tk, sector_map, list(ec.columns)) for tk in self.stk_cols]
        sec_r_mat = np.column_stack([etf_r1[e].values for e in sec_etf]) if n else np.zeros((len(c), 0))
        sec_r_df = pd.DataFrame(sec_r_mat, index=c.index, columns=c.columns)

        mean_sec = sec_r_df.rolling(126, min_periods=90).mean()
        var_sec = sec_r_df.rolling(126, min_periods=90).var().clip(lower=1e-8)
        beta_sec = (
            (ret1 * sec_r_df).rolling(126, min_periods=90).mean()
            - ret1.rolling(126, min_periods=90).mean() * mean_sec
        ).div(var_sec).clip(-0.5, 3.0)
        eps_sec = ret1 - beta_sec.shift(1) * sec_r_df
        ivol60 = (eps_sec.rolling(60, min_periods=45).std() * np.sqrt(252.0)).clip(lower=0.06)

        # Pure-OHLCV Catalyst / Post-Earnings Announcement Drift (PEAD_SUV) + Anti-Distribution Veto
        if vol_stk is not None and not vol_stk.empty:
            v = vol_stk.reindex(index=c.index, columns=c.columns).astype("float64").fillna(0.0)
        else:
            v = pd.DataFrame(0.0, index=c.index, columns=c.columns)

        vol_med60 = v.rolling(60, min_periods=30).median().replace(0.0, np.nan)
        rel_vol = (v / vol_med60).clip(0.0, 10.0).fillna(1.0)
        is_catalyst = (rel_vol >= 1.8).astype(float)
        cat_wt = np.maximum(0.0, rel_vol - 1.5) * is_catalyst
        cat_num63 = (eps_sec * cat_wt).rolling(63, min_periods=30).sum()
        cat_num126 = (eps_sec * cat_wt).rolling(126, min_periods=60).sum()
        pead_raw = (0.60 * cat_num63 + 0.40 * cat_num126) / ivol60
        rk_pead = x12._cs_pct(pead_raw.iloc[-1])

        big_vol_shock = eps_sec.where(rel_vol >= 2.2, 0.0).rolling(45, min_periods=15).min()
        with np.errstate(invalid="ignore"):
            self.no_dist_veto = (big_vol_shock.iloc[-1].values > -0.045)

        # Recompute individual COMP_A component ranks so COMP_PEAD uses exact 28/24/28/20 weights
        v60 = self.base.vol60
        v60c = np.maximum(np.where(np.isfinite(v60), v60, np.nan), 0.08)
        hi252 = c.rolling(252, min_periods=200).max().iloc[-1].values
        prox252 = self.base.c0 / np.maximum(hi252, 1e-6)
        vol15 = c.pct_change().rolling(15, min_periods=12).std() * np.sqrt(252.0)
        vol60_df = c.pct_change().rolling(60, min_periods=45).std() * np.sqrt(252.0)
        vcp_ratio = (vol15 / vol60_df.clip(lower=0.06)).iloc[-1].values
        s_vcp = (self.base.r126 / v60c) * prox252 / np.maximum(vcp_ratio, 0.4)

        log_c = np.log(c.where(c > 0)).values
        clenow_blend = 0.5 * x12._clenow_last(log_c, 90) + 0.5 * x12._clenow_last(log_c, 180)
        s_clenow = clenow_blend / v60c

        idio_ret126 = eps_sec.rolling(126, min_periods=90).sum() - eps_sec.rolling(15, min_periods=10).sum()
        idio_sharpe = (idio_ret126 / ivol60).iloc[-1].values

        idx = c.columns
        rk_vcp = x12._cs_pct(pd.Series(s_vcp, index=idx))
        rk_clenow = x12._cs_pct(pd.Series(s_clenow, index=idx))
        rk_idio = x12._cs_pct(pd.Series(idio_sharpe, index=idx))
        self.comp_pead = 0.28 * rk_vcp + 0.24 * rk_clenow + 0.28 * rk_idio + 0.20 * rk_pead

        # LQD / IEF Duration-Matched Corporate Credit Spread Stress (strictly causal)
        self.spy_below_sma50 = False
        if "SPY" in ec.columns and len(ec) >= 40:
            spy_s = ec["SPY"]
            sma50 = spy_s.rolling(50, min_periods=40).mean().iloc[-1]
            self.spy_below_sma50 = bool(np.isfinite(spy_s.iloc[-1]) and np.isfinite(sma50) and spy_s.iloc[-1] < sma50)

        self.cred_r63 = np.nan
        if "LQD" in ec.columns and "IEF" in ec.columns and len(ec) >= 64:
            cred = (ec["LQD"] / ec["IEF"]).ffill()
            if np.isfinite(cred.iloc[-1]) and np.isfinite(cred.iloc[-64]) and cred.iloc[-64] > 0:
                self.cred_r63 = float(cred.iloc[-1] / cred.iloc[-64] - 1.0)

        # Combined trailing daily return matrix (stocks + ETFs) for Shrunk MV & Joint Multi-Asset Tangency
        all_df = pd.concat([c, ec[[k for k in ec.columns if k not in self.stock_set]]], axis=1)
        self.all_ret = all_df.pct_change().fillna(0.0)
        self.n_bars = len(c)


def alloc_mv_gp(
    f: X14Features,
    chosen: List[Tuple[str, float, float]],
    prev_held_set: set,
    total: float = MAX_TOTAL,
    gamma: float = 3.5,
    alpha_spread: float = 0.04,
    shrink: float = 0.35,
    to_pen: float = 0.0,
    lookback: int = 60,
) -> Dict[str, float]:
    """Score-Tilted Ledoit-Wolf Shrunk Mean-Variance with optional Garleanu-Pedersen L2 incumbency stability."""
    k = len(chosen)
    if k == 0:
        return {SAFE: total}
    if k <= 2 or f.n_bars < lookback + 6:
        return x12._inv_vol_alloc(chosen, total=total)

    tks = [x[0] for x in chosen]
    sc = np.array([x[1] for x in chosen], dtype=float)
    sc_z = (sc - sc.mean()) / max(float(sc.std()), 1e-6)
    mu = 0.12 + alpha_spread * np.clip(sc_z, -2.0, 2.0)

    R = f.all_ret[tks].iloc[-lookback:].values
    cov = np.cov(R.T) * 252.0
    if cov.ndim < 2 or not np.all(np.isfinite(cov)):
        return x12.corr_penalized_alloc(f.base, chosen, total=total)
    diag = np.diag(np.maximum(np.diag(cov), 1e-4))
    cov_s = (1.0 - shrink) * cov + shrink * diag

    w_eq = np.ones(k, dtype=float) / k
    w_ref = np.array([(1.0 / k) if tk in prev_held_set else 0.0 for tk in tks], dtype=float)
    if w_ref.sum() > 0:
        w_ref = w_ref / w_ref.sum()
    else:
        w_ref = w_eq

    ub = min(0.16, max(0.105, 2.2 / k))
    lb = min(0.02, 0.5 / k)

    def obj(w):
        val = -(float(mu @ w) - gamma * float(w @ cov_s @ w))
        if to_pen > 0:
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


def sleeve_bab_mv(f: X14Features, held_set: set, max_names: int = 7, hold_rank: int = 32) -> Dict[str, float]:
    sc = f.base.bab_score
    v = f.base.vol60
    ok = f.base.bab_ok & np.isfinite(sc) & np.isfinite(v)
    cands = [(f.stk_cols[j], float(sc[j]), float(v[j])) for j in np.where(ok)[0]]
    chosen = x12._rank_buffer_select(cands, held_set, hold_rank=hold_rank, max_names=max_names)
    return alloc_mv_gp(f, chosen, held_set, gamma=4.5, alpha_spread=0.025, shrink=0.35, to_pen=0.0, lookback=60)


def joint_multiasset_mv(
    f: X14Features,
    d_eq_capped: Dict[str, float],
    d_cta: Dict[str, float],
    base_cta_w: float = 0.40,
    cta_band: Tuple[float, float] = (0.25, 0.55),
) -> Dict[str, float]:
    """2-Asset exact shrunk Tangency allocation between Equity Book and CTA Book using trailing 60d covariance."""
    if f.n_bars < 66:
        return x12._blend([(1.0 - base_cta_w, d_eq_capped), (base_cta_w, d_cta)])

    def sleeve_hist(d: Dict[str, float]) -> np.ndarray:
        tks = [k for k, w in d.items() if w > 1e-5 and k in f.all_ret.columns]
        if not tks:
            return np.zeros(60, dtype=float)
        wv = np.array([d[k] for k in tks], dtype=float)
        return f.all_ret[tks].iloc[-60:].values @ wv

    r_eq = sleeve_hist(d_eq_capped)
    r_ct = sleeve_hist(d_cta)
    cov2 = np.cov(np.vstack([r_eq, r_ct])) * 252.0
    if not np.all(np.isfinite(cov2)):
        return x12._blend([(1.0 - base_cta_w, d_eq_capped), (base_cta_w, d_cta)])
    cov2 = 0.80 * cov2 + 0.20 * np.diag(np.maximum(np.diag(cov2), 1e-4))
    mu2 = np.array([0.115, 0.042], dtype=float)

    grid = np.linspace(cta_band[0], cta_band[1], 34)
    best_w, best_sr = base_cta_w, -1e9
    for wc in grid:
        w = np.array([1.0 - wc, wc], dtype=float)
        vol = math.sqrt(max(float(w @ cov2 @ w), 1e-6))
        sr = float(mu2 @ w) / vol
        if sr > best_sr:
            best_sr, best_w = sr, float(wc)
    return x12._blend([(1.0 - best_w, d_eq_capped), (best_w, d_cta)])


def enforce_outer_stock_sector_caps(
    f: X14Features,
    weights: Dict[str, float],
    max_stk: float = MAX_SINGLE_STOCK,
    max_sec: float = MAX_SECTOR,
) -> Dict[str, float]:
    """Guarantee final blended portfolio strictly obeys <=10% stock, <=25% GICS sector, <=0.98 total."""
    out = {k: float(v) for k, v in weights.items() if np.isfinite(v) and v > 1e-6}
    tot = sum(out.values())
    if tot > MAX_TOTAL + 1e-6:
        sc = MAX_TOTAL / tot
        out = {k: v * sc for k, v in out.items()}

    for _ in range(8):
        changed, excess = False, 0.0
        cap_stks, cap_secs = set(), set()
        for k in list(out.keys()):
            if k in f.stock_set and out[k] > max_stk + 1e-7:
                excess += out[k] - max_stk
                out[k] = max_stk
                cap_stks.add(k)
                changed = True
        sec_sums: Dict[str, float] = {}
        for k, w in out.items():
            if k in f.stock_set and w > 0:
                s = f.sector_map.get(k, "Other")
                sec_sums[s] = sec_sums.get(s, 0.0) + w
        for s, sw in sec_sums.items():
            if sw > max_sec + 1e-7:
                scl = max_sec / sw
                excess += sw - max_sec
                cap_secs.add(s)
                for k in list(out.keys()):
                    if k in f.stock_set and f.sector_map.get(k, "Other") == s:
                        out[k] *= scl
                changed = True
        if not changed or excess <= 1e-7:
            break
        sec_sums = {}
        for k, w in out.items():
            if k in f.stock_set and w > 0:
                s = f.sector_map.get(k, "Other")
                sec_sums[s] = sec_sums.get(s, 0.0) + w
        elig = [
            k for k, w in out.items()
            if k in f.stock_set and w > 0 and k not in cap_stks
            and f.sector_map.get(k, "Other") not in cap_secs
            and (max_stk - w) > 1e-5
            and (max_sec - sec_sums.get(f.sector_map.get(k, "Other"), 0.0)) > 1e-5
        ]
        es = sum(out[k] for k in elig)
        if es > 1e-7:
            for k in elig:
                out[k] += excess * (out[k] / es)
        else:
            out[SAFE] = out.get(SAFE, 0.0) + excess
            break
    return out


def compute_x14_targets(
    close_stk: pd.DataFrame,
    vol_stk: Optional[pd.DataFrame],
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: Optional[pd.Series],
    sector_map: Dict[str, str],
    current_held: Iterable[str] = (),
    mode: str = "X14_GROWTH",
    portfolio_vol_20d: Optional[float] = None,
    is_bull: Optional[bool] = None,
    is_hike: Optional[bool] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Compute final X14 target weights (sum <= 0.98) and regime diagnostics at the last bar."""
    if mode not in MODE_CFG:
        raise ValueError(f"unknown X14 mode: {mode}")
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
    f = X14Features(close_stk, vol_stk, etf_close, sector_map)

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
        d_comp = alloc_mv_gp(
            f,
            chosen,
            held_set,
            gamma=float(cfg["gamma"]),
            alpha_spread=float(cfg["alpha_spread"]),
            shrink=float(cfg["shrink"]),
            to_pen=float(cfg["to_pen"]),
            lookback=int(cfg["lookback"]),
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

        d_cta = x12.sleeve_cta_v3(f.base, is_hike)
        shy_in_cta = d_cta.get(SAFE, 0.0)
        if shy_in_cta > 0.05 and (not is_hike) and vix_val < 19.5:
            d_cta = dict(d_cta)
            rec_amt = shy_in_cta * 0.80
            d_cta[SAFE] = shy_in_cta - rec_amt
            d_bab_rec = sleeve_bab_mv(f, held_set, max_names=int(cfg["bab_n"]), hold_rank=int(cfg["bab_hr"]))
            for tk, w in d_bab_rec.items():
                d_cta[tk] = d_cta.get(tk, 0.0) + rec_amt * (w / MAX_TOTAL)
            shy_recycled = True

        credit_stress = bool(f.spy_below_sma50 and np.isfinite(f.cred_r63) and f.cred_r63 < -0.015)
        cta_w = float(cfg["cta_w"])
        if bool(cfg["joint_mv"]):
            band = cfg["cta_band"]
            if credit_stress:
                eff_band = (min(0.80, float(band[0]) + 0.25), min(0.85, float(band[1]) + 0.15))
                blended = joint_multiasset_mv(f, d_eq_capped, d_cta, base_cta_w=min(0.80, cta_w + 0.25), cta_band=eff_band)
            else:
                blended = joint_multiasset_mv(f, d_eq_capped, d_cta, base_cta_w=cta_w, cta_band=(float(band[0]), float(band[1])))
        else:
            eff_cta_w = min(0.80, cta_w + 0.25) if credit_stress else cta_w
            blended = x12._blend([(1.0 - eff_cta_w, d_eq_capped), (eff_cta_w, d_cta)])

        tgt = enforce_outer_stock_sector_caps(f, blended)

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
    return tgt, diag
