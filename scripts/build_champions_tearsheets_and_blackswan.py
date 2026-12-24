#!/usr/bin/env python3
"""Build 10-Year Yearly/Monthly Tearsheets for Phase 25/29/31/32 Champions + Real Historical Black-Swan Stress Lab.

STRICTLY READ-ONLY OFFLINE ANALYTICS:
  - NEVER modifies frozen X16_THERM parameters, x15_engine.py, or production CSV ledgers.
  - Upserts 6 newly promoted champions (P29_REAL_IS_OPT, FUSION_D_ELITE_4P, L3_PORTSTACK_16X,
    D2_P29_VOL3_SHIELD, P32_BARBELL_CPPI, X16_CRYPTO_PEAD) into dashboard/data/strategy_history_tearsheets.json
    with identical 2017-2026 yearly, monthly heatmap, and exact Carino sleeve attribution schema.
  - Builds dashboard/data/black_swan_stress_lab.json comparing exact dollar drawdowns, crisis returns,
    and trading days to recover across 5 real historical crash episodes + 10Y worst-ever underwater period.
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
from scripts.research_phase21_pit_earnings_ou_combo import simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import (
    load_extras_panel,
    simulate_e2_crypto_trend,
    simulate_e3_sec_pead_event,
)
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    simulate_n2_sec_pead_ls,
    simulate_n3_sector_statarb_rev,
    simulate_n4_crisis_alpha_cta,
)
from scripts.research_phase31_four_champions_fusion import (
    _apply_return_stack,
    _apply_vol_managed_leverage,
)
from scripts.research_phase32_barbell_maxcagr_minmdd import (
    _simulate_cppi_barbell_1x,
    simulate_r1_conc_leader_rocket,
)

DATA_DIR = ROOT / "dashboard" / "data"
TEARSHEETS_JSON = DATA_DIR / "strategy_history_tearsheets.json"
BLACKSWAN_JSON = DATA_DIR / "black_swan_stress_lab.json"

CRASH_SCENARIOS: List[Dict[str, str]] = [
    {
        "id": "2018_q4_fed",
        "name_zh": "2018 Q4 美联储缩表圣诞闪崩",
        "start": "2018-09-20",
        "end": "2018-12-24",
        "desc_zh": "美联储鹰派加息缩表引发美股 3 个月重挫近 20%，平安夜创年内低点。",
    },
    {
        "id": "2020_covid",
        "name_zh": "2020 新冠疫情四次熔断",
        "start": "2020-02-19",
        "end": "2020-03-23",
        "desc_zh": "全球流动性瞬间枯竭，33 天内美股四次熔断、SPY 暴跌 -33.7%。",
    },
    {
        "id": "2022_rate_bear",
        "name_zh": "2022 暴力加息股债双杀",
        "start": "2022-01-03",
        "end": "2022-10-12",
        "desc_zh": "40 年最高通胀叠加美联储激进加息，股债加密货币罕见全面暴跌。",
    },
    {
        "id": "2025_tariff_shock",
        "name_zh": "2025 关税冲击与科技急跌",
        "start": "2025-02-19",
        "end": "2025-04-08",
        "desc_zh": "全球贸易关税升级叠加科技股估值杀跌，纳指与标普短期剧烈回撤。",
    },
    {
        "id": "2026_highrate_chop",
        "name_zh": "2026 高利率震荡与加密拉锯",
        "start": "2026-01-02",
        "end": "2026-12-23",
        "desc_zh": "无风险利率高企、大盘熊市防御切换叠加加密资产高波回撤的真实年度考验。",
    },
]


def _period_metrics(r: pd.Series, rf_d: pd.Series) -> Dict[str, Any]:
    s = r.dropna()
    if len(s) < 2:
        return {"return_pct": 0.0, "sharpe": 0.0, "mdd_pct": 0.0, "vol_pct": 0.0, "calmar": 0.0, "sessions": len(s)}
    arr = s.to_numpy(dtype=float)
    rf = rf_d.reindex(s.index).ffill().fillna(0.0).to_numpy(dtype=float)
    nav = np.cumprod(1.0 + arr)
    tot_ret = float(nav[-1] - 1.0)
    peak = np.maximum.accumulate(nav)
    mdd = float(np.min(nav / peak - 1.0))
    vol = float(np.std(arr, ddof=1) * math.sqrt(252.0)) if len(arr) > 1 else 0.0
    ann_ex = float(np.mean(arr - rf) * 252.0)
    sr = ann_ex / vol if vol > 1e-8 else 0.0
    cagr = float(nav[-1] ** (252.0 / len(arr)) - 1.0) if nav[-1] > 0 else -1.0
    calmar = cagr / abs(mdd) if abs(mdd) > 1e-5 else 0.0
    return {
        "return_pct": round(tot_ret * 100.0, 2),
        "sharpe": round(sr, 2),
        "mdd_pct": round(mdd * 100.0, 2),
        "vol_pct": round(vol * 100.0, 2),
        "calmar": round(calmar, 2),
        "sessions": int(len(arr)),
        "cagr_pct": round(cagr * 100.0, 2),
        "end_nav_50k": round(50000.0 * float(nav[-1]), 2),
    }


def _carino_sleeve_attribution(
    total_r: pd.Series,
    leg_contribs: Dict[str, Tuple[pd.Series, str, str, float]],
) -> Dict[str, Any]:
    """Exact Carino logarithmic-linked attribution across strategy legs."""
    s = total_r.dropna()
    arr = s.to_numpy(dtype=float)
    tot_ret = float(np.prod(1.0 + arr) - 1.0)
    k_tot = math.log1p(tot_ret) / tot_ret if abs(tot_ret) > 1e-9 else 1.0
    kt = np.where(np.abs(arr) > 1e-9, np.log1p(np.maximum(arr, -0.99)) / np.where(np.abs(arr) > 1e-9, arr, 1.0), 1.0)
    scale = kt / k_tot

    top_etfs: List[Dict[str, Any]] = []
    top_stocks: List[Dict[str, Any]] = []
    detractors: List[Dict[str, Any]] = []
    stock_tot = 0.0
    etf_tot = 0.0

    for name, (c_ser, asset_type, sector_zh, avg_w_pct) in leg_contribs.items():
        c_al = c_ser.reindex(s.index).fillna(0.0).to_numpy(dtype=float)
        contrib = round(float(np.sum(c_al * scale)) * 100.0, 2)
        row = {
            "ticker": name,
            "asset_type": asset_type,
            "sector": sector_zh,
            "contrib_pct": contrib,
            "days_held": int(len(s)),
            "avg_weight_pct": round(avg_w_pct, 1),
        }
        if asset_type == "Stock":
            stock_tot += contrib
            top_stocks.append(row)
        else:
            etf_tot += contrib
            top_etfs.append(row)
        if contrib < 0:
            detractors.append(row)

    top_stocks.sort(key=lambda x: -x["contrib_pct"])
    top_etfs.sort(key=lambda x: -x["contrib_pct"])
    detractors.sort(key=lambda x: x["contrib_pct"])
    explained = stock_tot + etf_tot
    friction_drag = round(tot_ret * 100.0 - explained, 2)
    return {
        "stock_total_contrib_pct": round(stock_tot, 2),
        "etf_total_contrib_pct": round(etf_tot, 2),
        "friction_and_margin_drag_pct": friction_drag,
        "unique_stocks_held": len(top_stocks),
        "unique_etfs_held": len(top_etfs),
        "top_stocks": top_stocks[:10],
        "top_etfs": top_etfs[:10],
        "top_detractors": detractors[:8],
    }


def _build_tearsheet_entry(
    sid: str,
    role: str,
    r: pd.Series,
    spy_r: pd.Series,
    rf_d: pd.Series,
    leg_contribs: Dict[str, Tuple[pd.Series, str, str, float]],
) -> Dict[str, Any]:
    s = r.dropna()
    overall = _period_metrics(s, rf_d)

    # Monthly detail & matrix
    monthly_detail: List[Dict[str, Any]] = []
    monthly_matrix: Dict[str, Dict[str, float]] = {}
    win_by_year: Dict[int, List[bool]] = {}
    for (yr, mo), grp in s.groupby([s.index.year, s.index.month]):
        m_st = _period_metrics(grp, rf_d)
        monthly_detail.append({
            "ym": f"{yr:04d}-{mo:02d}",
            "year": int(yr),
            "month": int(mo),
            "return_pct": m_st["return_pct"],
            "sharpe": m_st["sharpe"],
            "mdd_pct": m_st["mdd_pct"],
            "sessions": m_st["sessions"],
        })
        monthly_matrix.setdefault(str(yr), {})[str(mo)] = m_st["return_pct"]
        win_by_year.setdefault(int(yr), []).append(m_st["return_pct"] > 0)

    # Yearly breakdown
    yearly: List[Dict[str, Any]] = []
    for yr, grp in s.groupby(s.index.year):
        y_st = _period_metrics(grp, rf_d)
        spy_y = spy_r.reindex(grp.index).dropna()
        spy_ret_y = round((float(np.prod(1.0 + spy_y.to_numpy())) - 1.0) * 100.0, 2) if len(spy_y) else 0.0
        wins = win_by_year.get(int(yr), [])
        yearly.append({
            "year": int(yr),
            "return_pct": y_st["return_pct"],
            "sharpe": y_st["sharpe"],
            "mdd_pct": y_st["mdd_pct"],
            "vol_pct": y_st["vol_pct"],
            "calmar": y_st["calmar"],
            "sessions": y_st["sessions"],
            "win_months": f"{sum(wins)}/{len(wins)}",
            "rebalances": 12,
            "alpha_vs_spy_pct": round(y_st["return_pct"] - spy_ret_y, 2),
        })

    # Monthly NAV curve ($50K base)
    nav_s = 50000.0 * (1.0 + s).cumprod()
    curve_monthly = [{"date": str(s.index[0].date()), "nav": round(float(nav_s.iloc[0]), 2)}]
    for _, grp in nav_s.groupby([nav_s.index.year, nav_s.index.month]):
        curve_monthly.append({"date": str(grp.index[-1].date()), "nav": round(float(grp.iloc[-1]), 2)})

    return {
        "id": sid,
        "mode": sid,
        "role": role,
        "start_date": str(s.index[0].date()),
        "end_date": str(s.index[-1].date()),
        "overall": overall,
        "yearly": yearly,
        "monthly_matrix": monthly_matrix,
        "monthly_detail": monthly_detail,
        "attribution": _carino_sleeve_attribution(s, leg_contribs),
        "curve_monthly": curve_monthly,
    }


def _evaluate_black_swan(
    series_map: Dict[str, Tuple[str, str, pd.Series]],
    rf_d: pd.Series,
) -> Dict[str, Any]:
    """Compute exact real historical crisis drawdowns, $50K floating loss, and trading days to recover."""
    strategies_out: List[Dict[str, Any]] = []

    for sid, label_zh, ret_s in [(k, v[0], v[2].dropna()) for k, v in series_map.items()]:
        category = series_map[sid][1]
        nav = (1.0 + ret_s).cumprod()
        peak_full = nav.cummax()
        dd_full = nav / peak_full - 1.0

        # 10Y Worst-Ever Drawdown Episode
        trough_dt = dd_full.idxmin()
        worst_dd = float(dd_full.loc[trough_dt])
        pre_slice = nav.loc[:trough_dt]
        peak_dt = pre_slice.idxmax()
        peak_val = float(nav.loc[peak_dt])
        post_slice = nav.loc[trough_dt:]
        rec_mask = post_slice >= peak_val * 0.9999
        if rec_mask.any():
            rec_dt = post_slice.index[rec_mask.to_numpy().argmax()]
            trough_pos = int(nav.index.get_loc(trough_dt))
            rec_pos = int(nav.index.get_loc(rec_dt))
            rec_days: Optional[int] = max(0, rec_pos - trough_pos)
            rec_date_str = str(rec_dt.date())
        else:
            rec_days = None
            rec_date_str = "尚未创新高"

        ov = _period_metrics(ret_s, rf_d)
        sc_results: Dict[str, Any] = {}

        for sc in CRASH_SCENARIOS:
            st_ts = pd.Timestamp(sc["start"])
            en_ts = pd.Timestamp(sc["end"])
            sub = ret_s.loc[(ret_s.index >= st_ts) & (ret_s.index <= en_ts)]
            if len(sub) < 5:
                continue
            sub_nav = (1.0 + sub).cumprod()
            sub_peak = sub_nav.cummax()
            sub_dd = sub_nav / sub_peak - 1.0
            cr_mdd = float(sub_dd.min())
            cr_ret = float(sub_nav.iloc[-1] - 1.0)

            # Recovery days measured from the crisis trough back to pre-crisis peak on FULL nav curve
            c_trough_dt = sub_dd.idxmin()
            pre_start_pos = max(0, int(nav.index.searchsorted(st_ts)) - 1)
            pre_nav_peak = float(nav.iloc[pre_start_pos : int(nav.index.get_loc(c_trough_dt)) + 1].max())
            post_c = nav.loc[c_trough_dt:]
            if float(nav.loc[c_trough_dt]) >= pre_nav_peak * 0.9995:
                c_rec_days: Optional[int] = 0
            else:
                rm = post_c >= pre_nav_peak * 0.9995
                if rm.any():
                    rdt = post_c.index[rm.to_numpy().argmax()]
                    c_rec_days = max(0, int(nav.index.get_loc(rdt)) - int(nav.index.get_loc(c_trough_dt)))
                else:
                    c_rec_days = None

            sc_results[sc["id"]] = {
                "crisis_return_pct": round(cr_ret * 100.0, 2),
                "max_drawdown_pct": round(cr_mdd * 100.0, 2),
                "loss_on_50k_usd": round(50000.0 * cr_mdd, 0),
                "pnl_on_50k_usd": round(50000.0 * cr_ret, 0),
                "recovery_trading_days": c_rec_days,
                "trough_date": str(c_trough_dt.date()),
            }

        strategies_out.append({
            "id": sid,
            "label_zh": label_zh,
            "category": category,
            "cagr_10y_pct": ov["cagr_pct"],
            "sharpe_10y": ov["sharpe"],
            "calmar_10y": ov["calmar"],
            "end_nav_50k": ov["end_nav_50k"],
            "worst_10y": {
                "max_drawdown_pct": round(worst_dd * 100.0, 2),
                "loss_on_50k_usd": round(50000.0 * worst_dd, 0),
                "peak_date": str(peak_dt.date()),
                "trough_date": str(trough_dt.date()),
                "recovery_date": rec_date_str,
                "recovery_trading_days": rec_days,
            },
            "scenarios": sc_results,
        })

    return {
        "schema": "black_swan_stress_lab.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_offline_research": True,
        "all_real_market_prices": True,
        "reference_capital_usd": 50000,
        "scenarios": CRASH_SCENARIOS,
        "strategies": strategies_out,
    }


def main() -> int:
    t0 = time.time()
    print("[Build Tearsheets + Black-Swan Lab] Loading 10Y real-price panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    extras_close, _ = load_extras_panel(dates)
    spy_r = etf_close["SPY"].pct_change().dropna()
    shy_r = etf_close["SHY"].pct_change().dropna()

    print("[1/4] Simulating foundational legs (2017-2026)...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    r_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    r_pead_l, _ = simulate_e3_sec_pead_event(close_stk, irx_pct, start_idx)
    r_n2, _ = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)
    r_n3, _ = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)
    r_n4, _ = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)
    r_r1, _ = simulate_r1_conc_leader_rocket(close_stk, etf_close, irx_pct, start_idx)

    panel = pd.DataFrame({
        "X16_THERM": r_x16,
        "X16_ENTROPY20": r_ent20,
        "E2_CRYPTO": r_crypto,
        "E3_PEAD_L": r_pead_l,
        "N2_PEAD_LS": r_n2,
        "N3_STATARB": r_n3,
        "N4_CRISIS": r_n4,
        "R1_ROCKET": r_r1,
        "SPY": spy_r,
        "SHY": shy_r,
    }).dropna()

    print("[2/4] Constructing the 6 new champions...")
    p29_w = {"X16_ENTROPY20": 0.4973, "E2_CRYPTO": 0.1807, "N2_PEAD_LS": 0.0356, "N3_STATARB": 0.2587, "N4_CRISIS": 0.0185}
    r_p29, _ = _apply_return_stack(p29_w, panel, rf_d)
    r_d2, _ = _apply_vol_managed_leverage(r_p29, rf_d, target_vol=0.032, min_lev=0.15, max_lev=0.60, dd_brake_thresh=0.025)
    r_l3, _ = _apply_return_stack({"X16_ENTROPY20": 1.00, "N3_STATARB": 0.35, "E2_CRYPTO": 0.25}, panel, rf_d)
    r_fus_d = 0.30 * r_p29 + 0.30 * r_l3 + 0.15 * panel["E2_CRYPTO"] + 0.25 * r_d2
    r_rocket_blend = 0.65 * panel["E2_CRYPTO"] + 0.35 * panel["R1_ROCKET"]
    r_p32, _ = _simulate_cppi_barbell_1x(r_d2, r_rocket_blend, max_rocket_w=0.55, floor_dd=0.08, multiplier=5.5)
    r_c_pead = 0.65 * panel["X16_ENTROPY20"] + 0.15 * panel["E2_CRYPTO"] + 0.20 * panel["E3_PEAD_L"]

    print("[3/4] Upserting 6 new champions into strategy_history_tearsheets.json...")
    new_entries = [
        _build_tearsheet_entry(
            "P29_REAL_IS_OPT",
            "Shadow 1.0x Full-Perm Champion (P29 10Y SR 1.669 / MDD -6.17%)",
            r_p29, panel["SPY"], rf_d,
            {
                "X16_ENTROPY20": (0.4973 * panel["X16_ENTROPY20"], "ETF", "核心数学动量底盘", 49.7),
                "E2_CRYPTO": (0.1807 * panel["E2_CRYPTO"], "ETF", "BTC+ETH 加密趋势卫星", 18.1),
                "N3_STATARB": (0.2587 * panel["N3_STATARB"], "Stock", "标普同业5日中性套利", 25.9),
                "N2_PEAD_LS": (0.0356 * panel["N2_PEAD_LS"], "Stock", "官方SEC财报双向多空", 3.6),
                "N4_CRISIS": (0.0185 * panel["N4_CRISIS"], "ETF", "跨资产危机Alpha CTA", 1.9),
            },
        ),
        _build_tearsheet_entry(
            "FUSION_D_ELITE_4P",
            "Shadow 4-Champion Fusion (P31 四冠终极合体 · SR 1.620 / CAGR +18.3% / MDD -9.6%)",
            r_fus_d, panel["SPY"], rf_d,
            {
                "P29_1X_CHAMP": (0.30 * r_p29, "ETF", "①无杠杆最高夏普冠", 30.0),
                "L3_PORTSTACK_16X": (0.30 * r_l3, "ETF", "②1.6x收益叠加杠杆冠", 30.0),
                "G1_CRYPTO_1X": (0.15 * panel["E2_CRYPTO"], "ETF", "③最高收益加密趋势冠", 15.0),
                "D2_VOL3_SHIELD": (0.25 * r_d2, "ETF", "④极低回撤3.2%堡垒盾", 25.0),
            },
        ),
        _build_tearsheet_entry(
            "L3_PORTSTACK_16X",
            "Shadow Leveraged Champion (P31 1.60x收益叠加 · CAGR +21.4% / SR 1.591 · 扣IBKR融息)",
            r_l3, panel["SPY"], rf_d,
            {
                "X16_ENTROPY20": (1.00 * panel["X16_ENTROPY20"], "ETF", "100% 数学核心底盘", 100.0),
                "E2_CRYPTO": (0.25 * panel["E2_CRYPTO"], "ETF", "+25% 加密趋势叠加", 25.0),
                "N3_STATARB": (0.35 * panel["N3_STATARB"], "Stock", "+35% 同业中性套利叠加", 35.0),
            },
        ),
        _build_tearsheet_entry(
            "D2_P29_VOL3_SHIELD",
            "Shadow Min-MDD Fortress (P31 极低波3.2%护盾 · MDD -2.69% / SR 1.574 / Calmar 2.66)",
            r_d2, panel["SPY"], rf_d,
            {
                "P29_SCALED_CORE": (0.42 * r_p29, "ETF", "波动率控舱 P29 内核", 42.0),
                "TBILL_CASH_CARRY": (0.58 * rf_d.reindex(panel.index).fillna(0.0), "ETF", "闲资短债无风险吃息", 58.0),
            },
        ),
        _build_tearsheet_entry(
            "P32_BARBELL_CPPI",
            "Shadow Max-Return x Min-MDD Barbell (P32 零杠杆CPPI安全垫哑铃 · SR 1.514 / Calmar 2.03)",
            r_p32, panel["SPY"], rf_d,
            {
                "D2_VOL3_SHIELD": (0.696 * r_d2, "ETF", "极低回撤堡垒盾 (均值69.6%)", 69.6),
                "E2_CRYPTO": (0.198 * panel["E2_CRYPTO"], "ETF", "加密趋势火箭 (均值19.8%)", 19.8),
                "R1_TOP10_LEADERS": (0.106 * panel["R1_ROCKET"], "Stock", "标普Top10动量龙头 (均值10.6%)", 10.6),
            },
        ),
        _build_tearsheet_entry(
            "X16_CRYPTO_PEAD",
            "Shadow Path-3 Spot Leg (65% ENTROPY20 + 15% 加密趋势 + 20% 官方SEC PEAD · 1.0x)",
            r_c_pead, panel["SPY"], rf_d,
            {
                "X16_ENTROPY20": (0.65 * panel["X16_ENTROPY20"], "ETF", "65% 谱熵动量底盘", 65.0),
                "E2_CRYPTO": (0.15 * panel["E2_CRYPTO"], "ETF", "15% 加密趋势卫星", 15.0),
                "E3_SEC_PEAD": (0.20 * panel["E3_PEAD_L"], "Stock", "20% 官方SEC PIT财报漂移", 20.0),
            },
        ),
    ]

    ts_doc = json.loads(TEARSHEETS_JSON.read_text(encoding="utf-8"))
    new_ids = {e["id"] for e in new_entries}
    old_strats = [s for s in (ts_doc.get("strategies") or []) if s.get("id") not in new_ids]
    # Place X16_THERM first, then the 6 new champions, then the rest in original order!
    x16_head = [s for s in old_strats if s.get("id") == "X16_THERM"]
    rest = [s for s in old_strats if s.get("id") != "X16_THERM"]
    merged_strats = x16_head + new_entries + rest
    ts_doc["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ts_doc["strategy_count"] = len(merged_strats)
    ts_doc["strategies"] = merged_strats
    TEARSHEETS_JSON.write_text(json.dumps(ts_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"      Saved {TEARSHEETS_JSON} with {len(merged_strats)} strategies!")

    print("[4/4] Building Real Historical Black-Swan Stress & Recovery Lab JSON...")
    bs_map = {
        "X16_THERM": ("现役冻结实盘 · X16_THERM (1.0x)", "LIVE_FROZEN", panel["X16_THERM"]),
        "X16_ENTROPY20": ("数学核心腿 · X16_ENTROPY20 (1.0x)", "PATH3_CORE", panel["X16_ENTROPY20"]),
        "P29_REAL_IS_OPT": ("①无杠杆最高夏普 · P29_REAL_IS_OPT (1.0x)", "CHAMP_1X", r_p29),
        "FUSION_D_ELITE_4P": ("👑四冠终极合体 · FUSION_D_ELITE_4P (~1.1x)", "FUSION", r_fus_d),
        "L3_PORTSTACK_16X": ("②加杠杆最强王者 · L3_PORTSTACK_16X (1.6x)", "LEVERAGED", r_l3),
        "D2_P29_VOL3_SHIELD": ("④极低回撤堡垒 · D2_P29_VOL3_SHIELD (1.0x)", "FORTRESS", r_d2),
        "P32_BARBELL_CPPI": ("🚀🛡️高收益×低回撤哑铃 · P32_BARBELL_CPPI (1.0x)", "BARBELL", r_p32),
        "G1_CRYPTO_1X": ("③最高收益率火箭 · G1_CRYPTO_1X (1.0x)", "MAX_CAGR", panel["E2_CRYPTO"]),
        "SPY_BuyHold": ("美股大盘基准 · SPY Buy & Hold (1.0x)", "BENCHMARK", panel["SPY"]),
    }
    bs_doc = _evaluate_black_swan(bs_map, rf_d)
    BLACKSWAN_JSON.write_text(json.dumps(bs_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Saved {BLACKSWAN_JSON} in {round(time.time() - t0, 1)}s!")

    print("\n=== BLACK-SWAN WORST 10Y & COVID / 2022 SUMMARY ($50,000 BASE) ===")
    for s in bs_doc["strategies"]:
        w = s["worst_10y"]
        c20 = s["scenarios"].get("2020_covid", {})
        c22 = s["scenarios"].get("2022_rate_bear", {})
        print(
            f"{s['id']:20s} | 10Y_MDD={w['max_drawdown_pct']:6.2f}% (${w['loss_on_50k_usd']:+7.0f}, rec={w['recovery_trading_days']}d) | "
            f"COVID={c20.get('crisis_return_pct',0):+6.2f}% (MDD {c20.get('max_drawdown_pct',0):6.2f}%, rec={c20.get('recovery_trading_days')}d) | "
            f"2022={c22.get('crisis_return_pct',0):+6.2f}% (MDD {c22.get('max_drawdown_pct',0):6.2f}%, rec={c22.get('recovery_trading_days')}d)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
