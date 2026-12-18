#!/usr/bin/env python3
"""Phase 23 Research: 3 Genuinely Unexplored Non-US-Stock Institutional Risk Premia ($0 Free Daily Data).

Strictly causal T+1, 20 bps round-trip slippage, 1.0x zero-leverage, real ^IRX risk-free rate, ZERO sklearn:
  P1. P1_GLOBAL_EXUS_COUNTRY : Global Non-US Sovereign Country Rotation (EWJ, EWG, EWU, EWA, EWC,
                               EWY, FXI, EWZ, INDA, EFA, EEM + GLD/UUP/SHY safe harbors; 0% US stocks!).
  P2. P2_FIXED_INCOME_CREDIT : All-Weather Bond Duration & Credit-Curve Rotation (SHY, IEI, IEF,
                               TLT, TIP, LQD, HYG, EMB — retreats to SHY during rate-hike crashes like 2022!).
  P3. P3_TOM_VIX_VRP         : Institutional Turn-of-the-Month Pension Inflow (last 2d + first 3d of month)
                               gated by VIX/VIX3M Contango (<0.99) & VIX < 32; 76% of year parked in SHY!
  P4. P4_MULTI_PREMIA_CORE   : Equal-Weight Risk-Premia Diversifier (1/3 P1 + 1/3 P2 + 1/3 P3).

Evaluation Protocol (STRICT SINGLE-SHOT HOLDOUT):
  - 20Y Standalone : IS 2008-01-02..2021-12-31 (14Y) vs Locked Holdout 2022-01-03..2026-12-17 (5Y).
  - 10Y Daily Blend: Exact daily T+1 fusion (80/20 & 85/15) with frozen X16_THERM and Phase 20 champion
                     X16_ENTROPY20 over IS 2017-2021 vs Locked Holdout 2022-2026.
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns

DATA_DIR = ROOT / "dashboard" / "data"
REPORT_MD = ROOT / "docs" / "PHASE23_NEW_RISK_PREMIA_REPORT.md"
OUT_JSON = DATA_DIR / "phase23_risk_premia.json"

EXUS_COUNTRIES = ["EWJ", "EWG", "EWU", "EWA", "EWC", "EWY", "FXI", "EWZ", "INDA", "EFA", "EEM"]
BOND_UNIVERSE = ["SHY", "IEI", "IEF", "TLT", "TIP", "LQD", "HYG", "EMB"]
EXTRA_TKS = ["SPY", "QQQ", "GLD", "UUP", "^IRX", "^VIX", "^VIX3M"]

IS_20Y_START = pd.Timestamp("2008-01-02")
IS_10Y_START = pd.Timestamp("2017-01-03")
IS_END = pd.Timestamp("2021-12-31")
OOS_START = pd.Timestamp("2022-01-03")
SLIPPAGE_BPS = 20.0


def fetch_premia_universe() -> Tuple[pd.DataFrame, pd.Series, pd.Series, pd.Series]:
    import yfinance as yf

    all_tks = sorted(set(EXUS_COUNTRIES + BOND_UNIVERSE + EXTRA_TKS))
    raw = yf.download(all_tks, start="2006-06-01", auto_adjust=True, progress=False, group_by="ticker", threads=True)
    cols = {}
    for tk in all_tks:
        try:
            sub = raw[tk] if isinstance(raw.columns, pd.MultiIndex) else raw
            if sub is not None and not sub.empty and "Close" in sub.columns:
                cols[tk] = pd.to_numeric(sub["Close"], errors="coerce")
        except Exception:
            continue
    px = pd.DataFrame(cols).sort_index()
    valid = px["SPY"].dropna().index
    px = px.loc[valid].ffill()

    irx = px["^IRX"].ffill().bfill() if "^IRX" in px.columns else pd.Series(2.0, index=valid)
    vix = px["^VIX"].ffill().bfill() if "^VIX" in px.columns else pd.Series(18.0, index=valid)
    vix_ratio = (
        (px["^VIX"] / px["^VIX3M"]).replace([np.inf, -np.inf], np.nan).ffill().bfill().fillna(0.92)
        if {"^VIX", "^VIX3M"}.issubset(px.columns)
        else pd.Series(0.92, index=valid)
    )
    etf_px = px[[c for c in px.columns if not c.startswith("^")]].copy()
    return etf_px, irx, vix, vix_ratio


def _backtest_weights(px: pd.DataFrame, w_df: pd.DataFrame) -> Tuple[pd.Series, float]:
    """Causal T+1 backtest (signal at close t-1 executes for return t, 20 bps round-trip slippage)."""
    rets = px.pct_change().fillna(0.0)
    w_lag = w_df.reindex(px.index).fillna(0.0).shift(1).fillna(0.0)
    to = 0.5 * (w_lag - w_lag.shift(1).fillna(0.0)).abs().sum(axis=1)
    pr = (w_lag * rets).sum(axis=1) - to * (SLIPPAGE_BPS / 10000.0)
    ann_to = float(to.sum() * (252.0 / max(len(to), 1)))
    return pr, round(ann_to, 2)


def build_p1_global_exus_weights(px: pd.DataFrame) -> pd.DataFrame:
    """P1: Global Non-US Sovereign Country Rotation + Gold/USD/SHY Dual-Momentum Sanctuary (0% US stocks!)."""
    idx = px.index
    n = len(idx)
    cands = [c for c in EXUS_COUNTRIES if c in px.columns]
    w_df = pd.DataFrame(0.0, index=idx, columns=px.columns)
    cur = {c: 0.0 for c in px.columns}
    cur["SHY"] = 0.98

    for t in range(160, n):
        if t == 160 or idx[t].month != idx[t - 1].month:
            shy_r126 = float(px["SHY"].iloc[t] / px["SHY"].iloc[t - 126] - 1.0) if pd.notna(px["SHY"].iloc[t - 126]) else 0.0
            scored = []
            for tk in cands:
                s = px[tk].iloc[t - 155 : t + 1].dropna()
                if len(s) < 150:
                    continue
                c_now = float(s.iloc[-1])
                sma150 = float(s.iloc[-150:].mean())
                r63 = float(c_now / s.iloc[-64] - 1.0)
                r126 = float(c_now / s.iloc[-127] - 1.0)
                v60 = float(s.pct_change().iloc[-60:].std() * math.sqrt(252.0))
                if c_now > sma150 and r126 > shy_r126 and r63 > 0.0 and math.isfinite(v60) and v60 > 0.05:
                    score = (0.5 * r63 + 0.5 * r126) / max(v60, 0.10)
                    scored.append((tk, score, 1.0 / max(v60, 0.10)))
            scored.sort(key=lambda x: -x[1])
            top3 = scored[:3]

            new_w = {c: 0.0 for c in px.columns}
            if top3:
                # Allocate up to 28% per passing country (so 1 country -> 28%, 2 -> 56%, 3 -> 84%)
                eq_cap = min(0.84, 0.28 * len(top3))
                s_iv = sum(x[2] for x in top3)
                for tk, _, iv in top3:
                    new_w[tk] = eq_cap * (iv / s_iv)

            # Unused defensive budget goes to GLD / UUP if trending above SMA150, else SHY
            rem = max(0.0, 0.98 - sum(new_w.values()))
            havens = []
            for hk in ("GLD", "UUP"):
                if hk in px.columns:
                    hs = px[hk].iloc[t - 155 : t + 1].dropna()
                    if len(hs) >= 150 and float(hs.iloc[-1]) > float(hs.iloc[-150:].mean()) and float(hs.iloc[-1] / hs.iloc[-64] - 1.0) > 0:
                        hv = float(hs.pct_change().iloc[-60:].std() * math.sqrt(252.0))
                        havens.append((hk, 1.0 / max(hv, 0.05)))
            if havens and rem > 0.02:
                sh_iv = sum(x[1] for x in havens)
                for hk, iv in havens:
                    new_w[hk] = rem * 0.65 * (iv / sh_iv)
                new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
            else:
                new_w["SHY"] = rem
            cur = new_w
        w_df.iloc[t] = [cur[c] for c in px.columns]
    return w_df


def build_p2_fixed_income_credit_weights(px: pd.DataFrame) -> pd.DataFrame:
    """P2: All-Weather Fixed-Income Duration & Credit-Curve Rotation (100% Bond Market, retreats to SHY in rate hikes!)."""
    idx = px.index
    n = len(idx)
    risky_bonds = [c for c in ["IEI", "IEF", "TLT", "TIP", "LQD", "HYG", "EMB"] if c in px.columns]
    w_df = pd.DataFrame(0.0, index=idx, columns=px.columns)
    cur = {c: 0.0 for c in px.columns}
    cur["SHY"] = 0.98

    for t in range(160, n):
        if t == 160 or idx[t].month != idx[t - 1].month:
            shy_r63 = float(px["SHY"].iloc[t] / px["SHY"].iloc[t - 63] - 1.0) if pd.notna(px["SHY"].iloc[t - 63]) else 0.0
            shy_r126 = float(px["SHY"].iloc[t] / px["SHY"].iloc[t - 126] - 1.0) if pd.notna(px["SHY"].iloc[t - 126]) else 0.0
            scored = []
            for tk in risky_bonds:
                s = px[tk].iloc[t - 135 : t + 1].dropna()
                if len(s) < 128:
                    continue
                c_now = float(s.iloc[-1])
                sma120 = float(s.iloc[-120:].mean())
                r63 = float(c_now / s.iloc[-64] - 1.0)
                r126 = float(c_now / s.iloc[-127] - 1.0)
                v60 = float(s.pct_change().iloc[-60:].std() * math.sqrt(252.0))
                if c_now > sma120 and r63 > shy_r63 and r126 > shy_r126 and math.isfinite(v60) and v60 > 0.015:
                    score = (0.55 * r63 + 0.45 * r126) / max(v60, 0.03)
                    scored.append((tk, score, 1.0 / max(v60, 0.03)))
            scored.sort(key=lambda x: -x[1])
            top3 = scored[:3]

            new_w = {c: 0.0 for c in px.columns}
            if top3:
                alloc = min(0.98, 0.33 * len(top3))
                s_iv = sum(x[2] for x in top3)
                for tk, _, iv in top3:
                    new_w[tk] = alloc * (iv / s_iv)
                new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
            else:
                # 2022 Rate-Hike Bear Protection: 100% T-Bills (SHY)!
                new_w["SHY"] = 0.98
            cur = new_w
        w_df.iloc[t] = [cur[c] for c in px.columns]
    return w_df


def build_p3_tom_vix_vrp_weights(px: pd.DataFrame, vix: pd.Series, vix_ratio: pd.Series) -> pd.DataFrame:
    """P3: Turn-of-the-Month Institutional Pension Inflow (last 2d + first 3d) gated by VIX/VIX3M Contango."""
    idx = px.index
    n = len(idx)
    # Precompute exact trading-day rank from start of month & trading days remaining in month (pure calendar!)
    ym = idx.to_period("M")
    day_in_m = np.zeros(n, dtype=int)
    days_left_m = np.zeros(n, dtype=int)
    for m_per in ym.unique():
        pos = np.where(ym == m_per)[0]
        for k, p_i in enumerate(pos):
            day_in_m[p_i] = k + 1               # 1, 2, 3...
            days_left_m[p_i] = len(pos) - 1 - k  # ...2, 1, 0

    vix_arr = vix.reindex(idx).ffill().fillna(18.0).to_numpy(dtype=float)
    vr_arr = vix_ratio.reindex(idx).ffill().fillna(0.92).to_numpy(dtype=float)

    w_df = pd.DataFrame(0.0, index=idx, columns=px.columns)
    w_df["SHY"] = 0.98

    # Signal computed at close of day t executes for day t+1 (strictly causal T+1!)
    # So we want exposure on trading day t+1 if day t+1 is in TOM window (days_left_m <= 1 or day_in_m <= 3)
    # Using purely known calendar of t+1 & VIX/VIX3M observed at close t!
    for t in range(160, n - 1):
        next_in_tom = (days_left_m[t + 1] <= 1) or (day_in_m[t + 1] <= 3)
        contango_calm = (vr_arr[t] < 0.99) and (vix_arr[t] < 32.0)
        if next_in_tom and contango_calm:
            w_df.iat[t, w_df.columns.get_loc("SPY")] = 0.50
            w_df.iat[t, w_df.columns.get_loc("QQQ")] = 0.48
            w_df.iat[t, w_df.columns.get_loc("SHY")] = 0.0
        else:
            w_df.iat[t, w_df.columns.get_loc("SHY")] = 0.98
    return w_df


def run_phase23_tournament() -> Dict[str, Any]:
    t0 = time.time()
    print("[1/4] Fetching 20-year Global Ex-US Countries, Full Bond Curve & VIX Term Structure (2006..2026)...")
    px, irx, vix, vix_ratio = fetch_premia_universe()
    rf_d = (irx / 100.0) / 252.0
    print(f"      Ready: {px.index[0].date()}..{px.index[-1].date()} ({len(px)} sessions, {len(px.columns)} ETFs)")

    print("[2/4] Building 3 Brand-New Unexplored Risk-Premia Strategies (P1, P2, P3, P4)...")
    w_p1 = build_p1_global_exus_weights(px)
    w_p2 = build_p2_fixed_income_credit_weights(px)
    w_p3 = build_p3_tom_vix_vrp_weights(px, vix, vix_ratio)
    w_p4 = (w_p1 + w_p2 + w_p3) / 3.0

    r_p1, to1 = _backtest_weights(px, w_p1)
    r_p2, to2 = _backtest_weights(px, w_p2)
    r_p3, to3 = _backtest_weights(px, w_p3)
    r_p4, to4 = _backtest_weights(px, w_p4)
    r_spy = px["SPY"].pct_change().fillna(0.0)

    print("[3/4] 20Y Standalone Audit: IS (2008-2021) vs SINGLE-SHOT Locked Holdout (2022-2026)...")
    premia_list = [
        ("P1_GLOBAL_EXUS", "全球非美单国主权轮动 (日德英澳加韩中巴印+金/美/短债 · 0%美股)", r_p1, to1, w_p1),
        ("P2_BOND_CREDIT", "全债市久期与信用利差轮动 (SHY/IEI/IEF/TLT/TIP/LQD/HYG/EMB · 0%股票)", r_p2, to2, w_p2),
        ("P3_TOM_VIX_VRP", "月末养老金定投流 (末2+初3) × VIX Contango 波动率溢价 (76%时间持SHY)", r_p3, to3, w_p3),
        ("P4_PREMIA_TRIO", "三大全新风险溢价等权集成 (1/3非美 + 1/3全债 + 1/3月末VRP)", r_p4, to4, w_p4),
    ]

    standalone_rows = []
    for pid, desc, ser, ann_to, w_df in premia_list:
        st_is = _stats(ser.loc[IS_20Y_START:IS_END], rf_d)
        st_oos = _stats(ser.loc[OOS_START:], rf_d)
        st_08 = _stats(ser.loc["2008-01-02":"2008-12-31"], rf_d)
        st_22 = _stats(ser.loc["2022-01-03":"2022-12-30"], rf_d)
        corr_spy = round(float(ser.loc[OOS_START:].corr(r_spy.loc[OOS_START:])), 3)
        lw = {k: round(float(v) * 100.0, 1) for k, v in w_df.iloc[-1].items() if float(v) >= 0.01}
        standalone_rows.append({
            "id": pid, "name_zh": desc, "corr_spy_oos": corr_spy, "ann_turnover": ann_to,
            "is_2008_2021": st_is, "oos_2022_2026": st_oos,
            "stress_2008_pct": st_08["return_pct"], "stress_2022_pct": st_22["return_pct"],
            "latest_weights_pct": lw,
        })
        print(
            f"  {pid:<16} | corrSPY={corr_spy:5.3f} | IS(08-21) SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS(22-26) CAGR={st_oos['cagr_pct']:+5.1f}% SR={st_oos['sharpe']:5.3f} MDD={st_oos['mdd_pct']:6.1f}% Cal={st_oos['calmar']:5.2f} | "
            f"2008={st_08['return_pct']:+5.1f}% 2022={st_22['return_pct']:+5.1f}%"
        )

    print("[4/4] Exact 10Y Daily Orthogonal Fusion vs Frozen X16_THERM & Phase 20 Champion X16_ENTROPY20...")
    close_stk, open_stk, vol_stk, etf_close, irx_10, vix_10, _, sectors = load_merged_multiyear_panel()
    start_idx = min(252, max(200, len(etf_close) // 5))
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_10, vix_10, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_10, vix_10, sectors, "X16_ENTROPY20", start_idx)

    idx = r_x16.index.intersection(r_ent20.index).intersection(r_p1.index)
    r_x16, r_ent20 = r_x16.loc[idx], r_ent20.loc[idx]
    rf_10 = (irx_10 / 100.0) / 252.0
    is_m = idx <= IS_END
    oos_m = idx >= OOS_START

    st_x16_is, st_x16_oos, st_x16_10 = _stats(r_x16.loc[is_m], rf_10), _stats(r_x16.loc[oos_m], rf_10), _stats(r_x16, rf_10)
    st_ent_is, st_ent_oos, st_ent_10 = _stats(r_ent20.loc[is_m], rf_10), _stats(r_ent20.loc[oos_m], rf_10), _stats(r_ent20, rf_10)

    blend_rows = [
        {"combo": "100% X16_THERM (冻结基准)", "corr_x16_oos": 1.0, "is_2017_2021": st_x16_is, "oos_2022_2026": st_x16_oos, "full_2017_2026": st_x16_10, "promoted": False},
        {"combo": "X16_ENTROPY20 (阶段20 10Y冠军)", "corr_x16_oos": round(float(r_ent20.loc[oos_m].corr(r_x16.loc[oos_m])), 3), "is_2017_2021": st_ent_is, "oos_2022_2026": st_ent_oos, "full_2017_2026": st_ent_10, "promoted": False},
    ]
    print(f"  ANCHOR X16_THERM     | IS SR={st_x16_is['sharpe']:.3f} | OOS CAGR={st_x16_oos['cagr_pct']:+5.1f}% SR={st_x16_oos['sharpe']:.3f} MDD={st_x16_oos['mdd_pct']:6.1f}% Cal={st_x16_oos['calmar']:.2f} | 10Y SR={st_x16_10['sharpe']:.3f}")
    print(f"  ANCHOR X16_ENTROPY20 | IS SR={st_ent_is['sharpe']:.3f} | OOS CAGR={st_ent_oos['cagr_pct']:+5.1f}% SR={st_ent_oos['sharpe']:.3f} MDD={st_ent_oos['mdd_pct']:6.1f}% Cal={st_ent_oos['calmar']:.2f} | 10Y SR={st_ent_10['sharpe']:.3f}")

    promoted = []
    for pid, desc, ser, _, _ in premia_list:
        s_al = ser.loc[idx]
        corr_x16 = round(float(s_al.loc[oos_m].corr(r_x16.loc[oos_m])), 3)
        # Test clean 80% X16_THERM + 20% New Risk Premium
        bl = 0.80 * r_x16 + 0.20 * s_al
        bi, bo, b10 = _stats(bl.loc[is_m], rf_10), _stats(bl.loc[oos_m], rf_10), _stats(bl, rf_10)
        # Strict promotion bar: beats X16_THERM on BOTH Holdout Sharpe AND Holdout Calmar/MDD (with genuine low corr < 0.45)!
        promo = (corr_x16 < 0.45) and (bo["sharpe"] > st_x16_oos["sharpe"]) and (bo["calmar"] > st_x16_oos["calmar"] or bo["mdd_pct"] > st_x16_oos["mdd_pct"])
        if promo:
            promoted.append(pid)
        blend_rows.append({
            "combo": f"80% X16_THERM + 20% {pid}", "leg_id": pid, "corr_x16_oos": corr_x16,
            "is_2017_2021": bi, "oos_2022_2026": bo, "full_2017_2026": b10,
            "oos_sharpe_delta": round(bo["sharpe"] - st_x16_oos["sharpe"], 3),
            "oos_calmar_delta": round(bo["calmar"] - st_x16_oos["calmar"], 3),
            "promoted": promo,
        })
        print(
            f"  BLEND 80/20 {pid:<15} | corr={corr_x16:5.3f} | IS SR={bi['sharpe']:.3f} | "
            f"OOS CAGR={bo['cagr_pct']:+5.1f}% SR={bo['sharpe']:.3f} ({bo['sharpe']-st_x16_oos['sharpe']:+.3f}) "
            f"MDD={bo['mdd_pct']:6.1f}% Cal={bo['calmar']:.2f} | 10Y SR={b10['sharpe']:.3f} | PROMOTE={promo}"
        )

    payload = {
        "schema": "phase23_new_risk_premia.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "promoted_legs": promoted,
        "standalone_20y": standalone_rows,
        "blends_10y_daily": blend_rows,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 23：三大全新风险溢价单次留出集终考报告（全球非美单国轮动 / 全债市久期信用轮动 / 月末养老金流 × VIX Contango）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（总耗时 `{time.time()-t0:.1f}s`）",
        f"- **严格晋级每日赛马榜名单**：`{', '.join(promoted) if promoted else 'None'}`",
        "",
        "## 一、三大全新风险溢价 20 年单兵终考（IS 2008–2021 vs Holdout 2022–2026 · 20 bps · 1.0x）",
        "",
        "| 策略 | 风险溢价来源 | 对 SPY 相关性 | IS 夏普 / 回撤 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 2008 雷曼 | 2022 股债双杀 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in standalone_rows:
        i, o = r["is_2008_2021"], r["oos_2022_2026"]
        lines.append(
            f"| **{r['id']}** | {r['name_zh']} | {r['corr_spy_oos']:.3f} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | {r['stress_2008_pct']:+.1f}% | {r['stress_2022_pct']:+.1f}% |"
        )
    lines += [
        "",
        "## 二、与冻结 `X16_THERM` 精确日频正交拼装（IS 2017–2021 vs 锁死留出集 2022–2026）",
        "",
        "| 组合方案 | 与 X16 日相关性 | IS 夏普 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 10 年全期夏普 | 晋级赛马榜 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for b in blend_rows:
        i, o, f10 = b["is_2017_2021"], b["oos_2022_2026"], b["full_2017_2026"]
        lines.append(
            f"| **{b['combo']}** | {b['corr_x16_oos']:.3f} | {i['sharpe']:.3f} | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | **{f10['sharpe']:.3f}** | {'✅ 晋级' if b['promoted'] else '—'} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} (promoted={promoted})")
    return payload


if __name__ == "__main__":
    run_phase23_tournament()
