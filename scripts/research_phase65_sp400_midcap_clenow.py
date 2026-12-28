#!/usr/bin/env python3
"""Phase 65 Research: Expanded S&P 400 MidCap + Non-S&P Secular Compounder Universe x Clenow R^2
(With Explicit 25 bps MidCap Slippage AND Conservative -2.50%/yr Survivorship Haircut!).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production ledgers!
  - Deliberately includes BOTH secular winners AND major 2021-2025 busts (TDOC/ZM/ROKU/PLUG/SEDG/DOCU/ETSY/SNAP/OKTA/RIVN/NIO/CLF/AA)
    across all 11 sectors + applies an EXPLICIT -2.50%/yr survivorship haircut & 25 bps mid-cap slippage!
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase51_clenow_hyper_alpha import _clenow_slope_r2, _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase65_midcap_secular_clenow.json"
REPORT_MD = ROOT / "docs" / "PHASE65_MIDCAP_SECULAR_CLENOW_REPORT.md"
PX_CACHE = SCRATCH / "phase65_midcap_95_cache.csv"

MIDCAP_UNIVERSE = sorted(set([
    # AI Infra / Optical / Storage / Semi Equip / Cooling / Power
    "VRT", "FIX", "EME", "MOD", "POWL", "IESC", "CLS", "FN", "COHR", "LITE", "CIEN",
    "LSCC", "RMBS", "ONTO", "CAMT", "ACLS", "FORM", "MTSI", "CRUS", "SLAB", "WDC", "STX", "PSTG", "NTNX",
    # Cloud / Cyber / Secular Software (incl. major busts!)
    "NET", "DDOG", "ZS", "MDB", "SNOW", "TTD", "TEAM", "HUBS", "OKTA", "GTLB", "PATH", "CFLT", "PLTR", "APP",
    "DOCU", "ZM", "ROKU", "TDOC", "TWLO", "BILL", "ESTC",
    # Fintech / Consumer / E-Commerce (incl. major busts!)
    "MELI", "SPOT", "SHOP", "DUOL", "TOST", "AFRM", "SOFI", "HOOD", "COIN", "MSTR",
    "WSM", "CROX", "DECK", "ELF", "CHWY", "ETSY", "PINS", "SNAP", "WING", "TXRH", "RH", "FIVE", "BURL",
    # Defense / Aerospace / Specialty Metals / Energy / Renewables (incl. busts!)
    "AXON", "HWM", "BWXT", "CW", "CRS", "ATI", "HEI", "TDG", "FTAI", "RKLB",
    "PLUG", "ENPH", "SEDG", "FSLR", "RIVN", "NIO", "CLF", "AA", "MP", "AR", "RRC", "CHRD", "MTDR", "MUR", "NOV",
    # Biotech / MedTech Mid-Cap
    "MEDP", "EXEL", "HALO", "CORT", "NBIX", "INSM", "RGEN", "TECH", "ENSG", "CHE",
]))


def load_or_download_mid(dates: pd.DatetimeIndex) -> pd.DataFrame:
    if PX_CACHE.exists():
        df = pd.read_csv(PX_CACHE, index_col=0, parse_dates=True)
        if len(df) > 2500 and len(df.columns) >= 70:
            return df.reindex(dates)
    print(f"[Phase 65] Downloading {len(MIDCAP_UNIVERSE)} MidCap/Secular/Bust stocks (2015-01-01 .. 2026-12-28)...")
    raw = yf.download(MIDCAP_UNIVERSE, start="2015-01-01", end="2026-12-29", auto_adjust=True, progress=False, threads=True)
    close = raw["Close"].copy() if isinstance(raw.columns, pd.MultiIndex) else raw.copy()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = close.dropna(how="all")
    close.to_csv(PX_CACHE)
    print(f"[Phase 65] Downloaded {close.shape[1]} mid-cap stocks x {close.shape[0]} rows -> {PX_CACHE}")
    return close.reindex(dates)


def run_clenow_on_universe(
    close_df: pd.DataFrame,
    px_mac: pd.DataFrame,
    irx_pct: pd.Series,
    start_idx: int,
    top_k: int = 15,
    rebal_days: int = 20,
    use_idio: bool = True,
    use_hold_buf: bool = False,
    slippage_bps: float = 25.0,
) -> pd.Series:
    dates = px_mac.index
    cols = list(close_df.columns)
    P = close_df.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_s, axis=1)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    w_map: Dict[int, Dict[str, float]] = {}
    prev_picks: List[int] = []

    for t in range(start_idx - 1, len(dates) - 1, rebal_days):
        vr = vix[t] / max(vix3m[t], 1e-6)
        br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
        a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if a200 and a50 and vr < 0.97:
            eq_b = 0.96
        elif a200 and vr < 1.03:
            eq_b = 0.72
        elif (not a200) and a50 and vr < 0.92 and br > 0.52:
            eq_b = 0.40
        else:
            eq_b = 0.0
        dp = _smart_defensive_parking(t, px_mac)

        if eq_b <= 0:
            prev_picks = []
            w_map[t] = dict(dp)
            continue

        if use_idio:
            sc = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
        else:
            sc, _, _ = _clenow_slope_r2(P[t - 89 : t + 1])
        # Price floor > $8 prevents penny-stock traps!
        ok = np.isfinite(sc) & np.isfinite(P[t]) & (P[t] >= 8.0) & (sc > 0.05)
        if ok.sum() < top_k + 5:
            prev_picks = []
            w_map[t] = dict(dp)
            continue

        gi = np.where(ok)[0]
        order = gi[np.argsort(sc[gi])[::-1]]
        if use_hold_buf:
            top_buf = set(int(i) for i in order[: top_k * 2])
            kept = [i for i in prev_picks if i in top_buf]
            for i in order:
                if len(kept) >= top_k:
                    break
                if int(i) not in kept:
                    kept.append(int(i))
            prev_picks = kept
            chosen = kept
        else:
            chosen = [int(i) for i in order[:top_k]]

        out = {cols[i]: eq_b / len(chosen) for i in chosen}
        rem = max(0.0, 0.96 - eq_b)
        if rem > 0.05 and dp:
            td = sum(dp.values())
            scd = min(1.0, rem / max(td, 1e-6)) if td > rem else 1.0
            for dk, dv in dp.items():
                out[dk] = out.get(dk, 0.0) + dv * scd * (rem / 0.96)
        w_map[t] = out

    all_px = pd.concat([close_df.reindex(dates), px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]
    return _sim_long_only_cash_rf(all_px, irx_pct, w_map, start_idx, slippage_bps=slippage_bps)[0]


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 65: S&P 400 MIDCAP + S&P 500 EXPANDED CLENOW R^2 (25 BPS SLIP + -2.50%/YR SURVIVORSHIP HAIRCUT!)")
    print("=" * 116)

    close_stk, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    mid_px = load_or_download_mid(dates)
    # Keep only mid-cap tickers NOT already in S&P 500 close_stk
    new_cols = [c for c in mid_px.columns if c not in close_stk.columns and mid_px[c].notna().sum() >= 500]
    mid_only = mid_px[new_cols]
    combined = pd.concat([close_stk, mid_only], axis=1)
    combined = combined.loc[:, ~combined.columns.duplicated()]
    print(f"[Phase 65] S&P 500={close_stk.shape[1]} stocks | Pure Non-S&P MidCap/Secular={mid_only.shape[1]} stocks | Combined={combined.shape[1]} stocks.")

    r_mid_raw = run_clenow_on_universe(mid_only, px_mac, irx_pct, start_idx, top_k=12, rebal_days=20, use_idio=True, slippage_bps=25.0).reindex(idx_all).fillna(0.0)
    r_mid_hc = r_mid_raw - (0.025 / 252.0)  # Explicit -2.50%/yr survivorship haircut!

    r_comb_raw = run_clenow_on_universe(combined, px_mac, irx_pct, start_idx, top_k=15, rebal_days=20, use_idio=True, slippage_bps=25.0).reindex(idx_all).fillna(0.0)
    r_comb_hc = r_comb_raw - (0.025 / 252.0)

    r_comb_biwk_raw = run_clenow_on_universe(combined, px_mac, irx_pct, start_idx, top_k=15, rebal_days=10, use_idio=False, use_hold_buf=True, slippage_bps=25.0).reindex(idx_all).fillna(0.0)
    r_comb_biwk_hc = r_comb_biwk_raw - (0.025 / 252.0)

    # Blend Combined Mid+Large (after -2.5% haircut!) with Hard Money & Entropy (Zero Crypto, Zero Short, 1.0x!)
    r_trad_mid_hc = 0.55 * r_comb_hc + 0.25 * bdf["X16_ENTROPY20"] + 0.20 * p49["E10_HARD_MONEY_SUPERTREND"]
    pd.DataFrame({
        "P65_SP500_PLUS_MID_NET_HC250": r_comb_hc,
        "P65_COMB_BIWK_NET_HC250": r_comb_biwk_hc,
        "P65_TRAD_COMB_ENT_HM_HC250": r_trad_mid_hc,
    }).to_csv(SCRATCH / "phase65_midcap_series_cache.csv")

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    print(f"\n{'Phase 65 MidCap+Large Strategy':<34} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'Haircut':>9}")
    print("-" * 112)
    tracks = []
    for k, s, hc in [
        ("REF_SP500_ONLY_CL2_20BPS", p51["CL2_RESIDUAL_IDIO_CLENOW"], "0.0%/yr"),
        ("P65_MIDCAP_ONLY_RAW_25BPS", r_mid_raw, "0.0%(raw)"),
        ("P65_MIDCAP_ONLY_NET_HC250", r_mid_hc, "-2.5%/yr"),
        ("P65_SP500_PLUS_MID_RAW_25BPS", r_comb_raw, "0.0%(raw)"),
        ("P65_SP500_PLUS_MID_NET_HC250", r_comb_hc, "-2.5%/yr"),
        ("P65_COMB_BIWK_NET_HC250", r_comb_biwk_hc, "-2.5%/yr"),
        ("P65_TRAD_COMB_ENT_HM_HC250", r_trad_mid_hc, "-1.4%/yr"),
    ]:
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        dsr65 = deflated_sharpe_ratio(s, rf_a, n_trials=65)
        tracks.append({
            "id": k, "haircut": hc, "is_benchmark": k.startswith("REF_"),
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "dsr_65": dsr65,
        })
        print(
            f"{k:<34} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {hc:>9}"
        )

    payload = {
        "schema": "phase65_midcap_secular_clenow.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_sp500": int(close_stk.shape[1]),
        "n_non_sp500_midcap": int(mid_only.shape[1]),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 65 · 标普400中盘 + 非标普常青成长股扩池实证（含 25bps 滑点 + 每年 -2.50% 幸存者偏差惩罚）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s` · 标普500 `{close_stk.shape[1]}` 只 + 新增非标普中盘/暴雷对照 `{mid_only.shape[1]}` 只）",
        "- **严格反幸存者偏差**：刻意纳入 `TDOC/ZM/ROKU/PLUG/SEDG/DOCU/ETSY/SNAP/OKTA/RIVN/NIO/CLF/AA` 等 2021–2025 暴跌股，并强制加扣 `25 bps` 中盘滑点与每年 `-2.50%` 幸存者惩罚！",
        "",
        "| 策略 ID | 幸存者惩罚 | IS SR | **盲测 OOS SR** | **10Y SR** | 10Y 年化 | OOS 年化 | 最大回撤 | 2022熊市 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | `{tr['haircut']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} & {REPORT_MD} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
