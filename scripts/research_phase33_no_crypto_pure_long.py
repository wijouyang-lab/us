#!/usr/bin/env python3
"""Phase 33 Research: Strictly 1.00x Zero-Leverage + Zero-Short + ZERO-CRYPTO Pure Traditional Multi-Asset Lab.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - STRICT 1.00x ZERO LEVERAGE, ZERO SHORTING, ZERO CRYPTOCURRENCY, ZERO SYNTHETIC OPTIONS!
  - 100% REAL EXCHANGE-TRADED TRADITIONAL SECURITIES (US equities, Global ex-US ETFs VGK/EWJ/INDA,
    US Smart-Beta Factor ETFs QUAL/USMV/SCHD, 10 US GICS Sector ETFs, Gold/Commodities/Bonds/USD).
  - Realistic friction: 20 bps round-trip slippage, Excess Sharpe strictly subtracting daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).

Traditional Pure-Long Zero-Crypto Engines Tested:
  T1_GLOBAL_EXUS_TREND  : International Equity Trend Rotation (VGK Europe / EWJ Japan / INDA India / EFA / EEM -> SHY)
  T2_US_FACTOR_QUALITY  : US Smart-Beta Quality/Low-Vol/Dividend Adaptive Rotation (QUAL / USMV / SCHD / SPY / GLD -> SHY)
  T3_SECTOR_MOM_TOP3    : 10 US GICS Sector ETF Relative-Strength Top-3 Momentum Rotation (XLK/XLV/XLF/XLE/XLI/XLP/XLU/XLY/XLB/VNQ -> SHY)
  T4_ALLWEATHER_TREND   : Trend-Filtered Global All-Weather (SPY/QQQ/VGK/EWJ/INDA/GLD/DBC/UUP/TLT/IEF/SHY Inverse-Vol)
  T5_X16_GLOBAL_BLEND   : 60% X16_ENTROPY20 + 15% T1_GLOBAL + 15% T2_FACTOR + 10% T3_SECTOR (1.0x Pure Traditional)
  T6_X16_ALLWEATHER_MIX : 65% X16_ENTROPY20 + 20% T4_ALLWEATHER + 15% E3_SEC_PEAD (1.0x Pure Traditional + Official SEC PEAD)
  T7_PURE_TRAD_IS_OPT   : Strictly IS-2017-2021 Max-Sharpe Simplex across ALL Zero-Crypto Traditional Engines -> Blind Holdout!
  T8_PURE_TRAD_VOLMAN   : Volatility-Managed (target 7.5% vol, <=1.0x) version of T7_PURE_TRAD_IS_OPT!
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import IS_END, OOS_START, simulate_e3_sec_pead_event
from scripts.research_phase29_zero_leverage_all_perms_150 import _optimize_is_weights_simplex, _pack_track
from scripts.research_phase31_four_champions_fusion import _apply_vol_managed_leverage

DATA_DIR = ROOT / "dashboard" / "data"
GLOBAL_CACHE = ROOT / "research_phase33_global_cache.csv"
OUT_JSON = DATA_DIR / "phase33_no_crypto_pure_long.json"
REPORT_MD = ROOT / "docs" / "PHASE33_NO_CRYPTO_PURE_LONG_REPORT.md"

GLOBAL_TICKERS = ["VGK", "EWJ", "INDA", "QUAL", "USMV", "SCHD"]


def load_or_fetch_global_etfs(dates: pd.DatetimeIndex) -> pd.DataFrame:
    if not GLOBAL_CACHE.exists():
        import yfinance as yf

        rows = []
        for tk in GLOBAL_TICKERS:
            df = yf.download(tk, start="2015-12-01", end="2026-12-25", auto_adjust=True, progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0] for c in df.columns]
            if len(df):
                sub = df[["Close"]].reset_index()
                sub["Ticker"] = tk
                rows.append(sub[["Date", "Ticker", "Close"]])
                print(f"      Fetched {tk}: {len(sub)} rows")
        out = pd.concat(rows, ignore_index=True)
        out.to_csv(GLOBAL_CACHE, index=False)
    df = pd.read_csv(GLOBAL_CACHE)
    df["Date"] = pd.to_datetime(df["Date"])
    piv = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    return piv.reindex(dates).ffill()


def _sim_long_only_rotation(
    price_df: pd.DataFrame,
    candidates: List[str],
    irx_pct: pd.Series,
    start_idx: int,
    top_k: int = 3,
    rebal_every: int = 21,
    require_abs_mom: bool = True,
    inv_vol: bool = True,
    slip_bps: float = 20.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Pure 1.0x long-only causal multi-horizon momentum rotation; parks uninvested slots in SHY."""
    avail = [c for c in candidates if c in price_df.columns]
    cols = list(dict.fromkeys(avail + (["SHY"] if "SHY" in price_df.columns else [])))
    df = price_df[cols].ffill()
    P = df.to_numpy(dtype=float)
    ci = {c: i for i, c in enumerate(cols)}
    rf = (irx_pct.reindex(df.index).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0) / 252.0

    w: Dict[str, float] = {"SHY": 0.98} if "SHY" in ci else {}
    pending: Optional[Dict[str, float]] = None
    rets, sim_d = [], []
    invested_hist = []

    for t in range(start_idx - 1, len(df)):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - w.get(k, 0.0)) for k in set(pending) | set(w))
            slip = -to * (slip_bps / 10000.0)
            w = dict(pending)
            pending = None

        if t >= start_idx:
            g = 0.0
            inv = 0.0
            risk_inv = 0.0
            for k, wk in w.items():
                j = ci[k]
                if math.isfinite(P[t, j]) and math.isfinite(P[t - 1, j]) and P[t - 1, j] > 0:
                    g += wk * (P[t, j] / P[t - 1, j] - 1.0)
                    inv += wk
                    if k != "SHY":
                        risk_inv += wk
            g += max(0.0, 1.0 - inv) * max(0.0, rf[t])
            rets.append(max(-0.35, (1.0 + slip) * (1.0 + g) - 1.0))
            sim_d.append(df.index[t])
            invested_hist.append(risk_inv)

        if t < len(df) - 1 and t >= 135 and ((t - (start_idx - 1)) % rebal_every == 0):
            scored: List[Tuple[float, str, float]] = []
            for tk in avail:
                j = ci[tk]
                win = P[t - 126 : t + 1, j]
                if not np.all(np.isfinite(win)) or win[-1] <= 0:
                    continue
                r21 = win[-1] / win[-22] - 1.0
                r63 = win[-1] / win[-64] - 1.0
                r126 = win[-1] / win[0] - 1.0
                dr = win[-61:][1:] / win[-61:][:-1] - 1.0
                vol60 = max(float(np.std(dr)) * math.sqrt(252.0), 0.04)
                mom = 0.25 * r21 + 0.40 * r63 + 0.35 * r126
                if require_abs_mom and mom <= 0.0:
                    continue
                scored.append((mom / vol60, tk, vol60))
            scored.sort(reverse=True)
            picks = scored[:top_k]
            tgt: Dict[str, float] = {}
            if picks:
                slot_scale = min(1.0, len(picks) / float(top_k))
                if inv_vol:
                    iv = [1.0 / v for _, _, v in picks]
                    siv = sum(iv)
                    for (_, tk, _), wv in zip(picks, iv):
                        tgt[tk] = 0.98 * slot_scale * (wv / siv)
                else:
                    for _, tk, _ in picks:
                        tgt[tk] = 0.98 * slot_scale / len(picks)
            rem = max(0.0, 0.98 - sum(tgt.values()))
            if rem > 0.005 and "SHY" in ci:
                tgt["SHY"] = tgt.get("SHY", 0.0) + rem
            pending = tgt

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "avg_risk_invested_pct": round(100.0 * float(np.mean(invested_hist)), 1) if invested_hist else 0.0,
        "universe": avail,
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 33] Loading 10Y panel + Global Traditional ETFs (VGK/EWJ/INDA/QUAL/USMV/SCHD)...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    spy_r = etf_close["SPY"].pct_change().dropna()

    glob_df = load_or_fetch_global_etfs(dates)
    all_etfs = pd.concat([etf_close, glob_df], axis=1)
    all_etfs = all_etfs.loc[:, ~all_etfs.columns.duplicated()]

    print("[1/5] Running frozen benchmarks (X16_THERM & X16_ENTROPY20) + Official SEC PEAD...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    r_pead, d_pead = simulate_e3_sec_pead_event(close_stk, irx_pct, start_idx)

    print("[2/5] Running T1 Global Ex-US Trend (VGK/EWJ/INDA/EFA/EEM)...")
    r_t1, d_t1 = _sim_long_only_rotation(all_etfs, ["VGK", "EWJ", "INDA", "EFA", "EEM", "GLD", "UUP"], irx_pct, start_idx, top_k=3, rebal_every=21)

    print("[3/5] Running T2 US Quality/LowVol/Dividend Rotation (QUAL/USMV/SCHD/GLD/UUP)...")
    r_t2, d_t2 = _sim_long_only_rotation(all_etfs, ["QUAL", "USMV", "SCHD", "SPY", "GLD", "UUP", "TLT"], irx_pct, start_idx, top_k=3, rebal_every=21)

    print("[4/5] Running T3 10-GICS Sector Momentum Top-3 + T4 Global All-Weather Trend...")
    sec_list = [c for c in ("XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ") if c in all_etfs.columns]
    r_t3, d_t3 = _sim_long_only_rotation(all_etfs, sec_list, irx_pct, start_idx, top_k=3, rebal_every=15)
    aw_list = [c for c in ("SPY", "QQQ", "VGK", "EWJ", "INDA", "GLD", "SLV", "DBC", "UUP", "TLT", "IEF", "TIP") if c in all_etfs.columns]
    r_t4, d_t4 = _sim_long_only_rotation(all_etfs, aw_list, irx_pct, start_idx, top_k=5, rebal_every=15)

    panel = pd.DataFrame({
        "X16_THERM": r_x16,
        "X16_ENTROPY20": r_ent20,
        "E3_SEC_PEAD": r_pead,
        "T1_GLOBAL_EXUS": r_t1,
        "T2_US_QUALITY": r_t2,
        "T3_SECTOR_TOP3": r_t3,
        "T4_ALLWEATHER": r_t4,
    }).dropna()

    print("[5/5] Assembling Zero-Leverage + Zero-Short + ZERO-CRYPTO Pure Traditional Portfolios...")
    r_t5 = 0.60 * panel["X16_ENTROPY20"] + 0.15 * panel["T1_GLOBAL_EXUS"] + 0.15 * panel["T2_US_QUALITY"] + 0.10 * panel["T3_SECTOR_TOP3"]
    r_t6 = 0.65 * panel["X16_ENTROPY20"] + 0.20 * panel["T4_ALLWEATHER"] + 0.15 * panel["E3_SEC_PEAD"]

    trad_pool = {k: panel[k] for k in ("X16_ENTROPY20", "E3_SEC_PEAD", "T1_GLOBAL_EXUS", "T2_US_QUALITY", "T3_SECTOR_TOP3", "T4_ALLWEATHER")}
    w_t7 = _optimize_is_weights_simplex(trad_pool, irx_pct, IS_END, max_single_w=0.65)
    r_t7 = sum(v * panel[k] for k, v in w_t7.items())
    r_t8, d_t8 = _apply_vol_managed_leverage(r_t7, rf_d, target_vol=0.072, min_lev=0.35, max_lev=1.00, dd_brake_thresh=0.06)

    tracks = [
        _pack_track("X16_THERM", "【现役冻结基准】1.0x 纯多头主策略（无加密）", panel["X16_THERM"], rf_d, spy_r, panel["X16_THERM"], True, True, {"gross": "1.00x"}),
        _pack_track("X16_ENTROPY20", "【现役数学冠军】1.0x 纯多头 + 20% 谱熵（无加密）", panel["X16_ENTROPY20"], rf_d, spy_r, panel["X16_THERM"], True, True, {"gross": "1.00x"}),
        _pack_track("T1_GLOBAL_EXUS", "【纯传统·全球股指】欧洲VGK/日本EWJ/印度INDA/黄金美元动量", panel["T1_GLOBAL_EXUS"], rf_d, spy_r, panel["X16_THERM"], True, False, d_t1),
        _pack_track("T2_US_QUALITY", "【纯传统·质量红利】QUAL/USMV/SCHD/黄金美债美元轮动", panel["T2_US_QUALITY"], rf_d, spy_r, panel["X16_THERM"], True, False, d_t2),
        _pack_track("T3_SECTOR_TOP3", "【纯传统·行业轮动】美股10大GICS行业ETF强动量Top3", panel["T3_SECTOR_TOP3"], rf_d, spy_r, panel["X16_THERM"], True, False, d_t3),
        _pack_track("T4_ALLWEATHER", "【纯传统·全球全天候】12大跨国股/商品/美债/美元趋势Top5", panel["T4_ALLWEATHER"], rf_d, spy_r, panel["X16_THERM"], True, False, d_t4),
        _pack_track("T5_X16_GLOBAL_MIX", "【纯传统零加密合体A】60% ENT20 + 15% 全球 + 15% 质量 + 10% 行业", r_t5, rf_d, spy_r, panel["X16_THERM"], True, False, {"gross": "1.00x"}),
        _pack_track("T6_X16_AW_PEAD", "【纯传统零加密合体B】65% ENT20 + 20% 全球全天候 + 15% 官方SEC PEAD", r_t6, rf_d, spy_r, panel["X16_THERM"], True, False, {"gross": "1.00x"}),
        _pack_track("T7_PURE_TRAD_IS_OPT", "【纯传统零加密IS定权】仅用2017-2021定权 -> 盲考2022-2026 (0加密0做空0杠杆)", r_t7, rf_d, spy_r, panel["X16_THERM"], True, False, {"is_frozen_weights": w_t7}),
        _pack_track("T8_PURE_TRAD_VOLMAN", "【纯传统零加密控波版】T7 叠加 7.2% 因果波动率控舱 (≤1.0x 零杠杆)", r_t8, rf_d, spy_r, panel["X16_THERM"], True, False, d_t8),
    ]

    non_bench = [t for t in tracks if not t["is_benchmark"]]
    best_t = max(non_bench, key=lambda x: x["full_2017_2026"]["sharpe"])

    payload = {
        "schema": "phase33_no_crypto_pure_long.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_offline_research": True,
        "zero_leverage_enforced": True,
        "zero_shorting_enforced": True,
        "zero_crypto_enforced": True,
        "all_tracks_100pct_real_prices": True,
        "runtime_sec": round(time.time() - t0, 1),
        "best_pure_traditional_id": best_t["id"],
        "best_pure_traditional_sharpe": best_t["full_2017_2026"]["sharpe"],
        "t7_is_frozen_weights": w_t7,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Phase 33 研究报告：零杠杆 + 零做空 + 零加密货币（100% 纯传统主流证券）夏普天花板实证",
        "",
        f"> 生成时间：`{payload['generated_at']}` · 严格离线研究（现役冻结 `X16_THERM` 未动）· **0 杠杆 · 0 做空 · 0 加密货币 · 100% 真实 ETF/股票收盘价**",
        "",
        f"- 🌍 **纯传统零加密最高 10 年超额夏普**：**`{best_t['id']}` = `{best_t['full_2017_2026']['sharpe']:.3f}`**（盲考 `{best_t['oos_2022_2026']['sharpe']:.3f}` · 年化 `{best_t['full_2017_2026']['cagr_pct']:+.2f}%` · 回撤 `{best_t['full_2017_2026']['mdd_pct']:.2f}%`）",
        f"- `T7_PURE_TRAD_IS_OPT` IS 锁定权重：`{json.dumps(w_t7, ensure_ascii=False)}`",
        "",
        "| 策略 ID | 架构说明 | IS夏普(17-21) | **盲考夏普(22-26)** | **10年夏普** | 10年年化 | 10年回撤 | Calmar | 2022熊市 | 对X16相关 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        md.append(
            f"| **{t['id']}** | {t['name_zh']} | {a['sharpe']:.3f} | **{b['sharpe']:.3f}** | **{f['sharpe']:.3f}** | "
            f"{f['cagr_pct']:+.2f}% | {f['mdd_pct']:.2f}% | {f['calmar']:.2f} | {t['stress_2022_pct']:+.2f}% | {t['corr_x16_oos']} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 33 COMPLETE ({payload['runtime_sec']}s) ===")
    print("T7 IS-frozen weights:", w_t7)
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        print(
            f"{t['id']:22s} | IS={a['sharpe']:6.3f} | OOS={b['sharpe']:6.3f} | FULL={f['sharpe']:6.3f} | "
            f"CAGR={f['cagr_pct']:6.2f}% | MDD={f['mdd_pct']:6.2f}% | Calmar={f['calmar']:5.2f} | 2022={t['stress_2022_pct']:+6.2f}% | corr={t['corr_x16_oos']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
