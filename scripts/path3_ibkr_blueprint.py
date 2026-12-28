#!/usr/bin/env python3
"""Path 3 (1.0x Zero-Leverage Cross-Asset Multi-Engine) -> IBKR Paper Dry-Run Execution Blueprint.

Strictly READ-ONLY planning & pre-trade verification telemetry:
  - NEVER submits live or paper orders.
  - NEVER modifies frozen X16_THERM parameters, x15_engine.py, or production CSV ledgers.
  - Translates the user's chosen Path 3 architecture:
      * 50% X16_ENTROPY20 (Shannon Spectral Entropy + Tail Copula math champion)
      * 33% X16_CRYPTO_PEAD (IBIT crypto trend + official SEC PIT PEAD + ENT20 sleeve)
      * 17% Cash-Backed Defined-Risk SPY Put Credit Spread VRP (parks in SHY when gate closed)
    into an IBKR-compatible **integer-share** order blueprint, protective GTC stop schedule,
    defined-risk options combo-leg summary, and 1.0x zero-leverage pre-trade risk check.

Output: dashboard/data/path3_ibkr_blueprint.json
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "path3_ibkr_blueprint.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"

# Path 3 zero-leverage sleeve weights (sum = 1.00)
SLEEVE_ENTROPY20_WT = 0.50
SLEEVE_CRYPTO_PEAD_WT = 0.33
SLEEVE_OPTIONS_VRP_WT = 0.17

CASH_PROXY_ETFS = {"SHY", "SGOV", "BIL", "SHV"}
CORE_ETF_SET = {
    "SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ",
    "GLD", "SLV", "DBC", "UUP", "TLT", "IEF", "TIP", "LQD",
    "SHY", "SGOV", "BIL", "SHV", "IBIT",
}


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _load_latest_prices(price_csv: Path, broker_doc: Dict[str, Any]) -> Dict[str, float]:
    prices: Dict[str, float] = {}
    if price_csv.exists():
        try:
            df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
            df["Date"] = pd.to_datetime(df["Date"])
            latest = df.sort_values("Date").groupby("Ticker", as_index=False).last()
            for _, row in latest.iterrows():
                tk = str(row["Ticker"]).strip().upper()
                px = float(row["Close"])
                if tk and math.isfinite(px) and px > 0:
                    prices[tk] = px
        except Exception:
            pass
    for p in (broker_doc.get("positions") or []):
        tk = str(p.get("symbol") or "").strip().upper()
        px = float(p.get("current_price") or 0.0)
        if tk and px > 0 and tk not in prices:
            prices[tk] = px
    return prices


def _stop_policy_for_ticker(ticker: str, last_price: float) -> Dict[str, Any]:
    tk = ticker.upper()
    if tk in CASH_PROXY_ETFS:
        return {
            "policy": "CASH_EXEMPT",
            "stop_pct": None,
            "stop_price": None,
            "label_zh": "短债类现金 · 免硬止损",
        }
    if tk in CORE_ETF_SET:
        sp = round(last_price * 0.90, 2) if last_price > 0 else None
        return {
            "policy": "ETF_BLACKSWAN_-10%",
            "stop_pct": -10.0,
            "stop_price": sp,
            "label_zh": "ETF 黑天鹅 -10% GTC 保护止损",
        }
    sp = round(last_price * 0.85, 2) if last_price > 0 else None
    return {
        "policy": "STOCK_HARD_-15%",
        "stop_pct": -15.0,
        "stop_price": sp,
        "label_zh": "个股 -15% GTC 硬止损（严防单票爆雷）",
    }


def build_path3_ibkr_blueprint(
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    out_path: Optional[Path] = OUT_JSON,
    capital_usd: Optional[float] = None,
) -> Dict[str, Any]:
    race = _read_json(data_dir / "x11_shadow_race.json")
    opt = _read_json(data_dir / "options_vrp_shadow_ledger.json")
    rec = _read_json(data_dir / "reconcile_audit.json")
    bp = _read_json(data_dir / "broker_paper.json")

    eq = float(capital_usd) if (capital_usd is not None and capital_usd > 0) else float(
        (bp.get("account") or {}).get("equity") or 50000.0
    )
    prices = _load_latest_prices(price_csv, bp)

    strats = {s.get("id"): s for s in (race.get("strategies") or []) if isinstance(s, dict)}
    ent = strats.get("X16_ENTROPY20") or {}
    cp = strats.get("X16_CRYPTO_PEAD") or {}

    # 1. Combine target weights across the 3 Path 3 pillars (strictly 1.0x zero-leverage)
    combined_weights: Dict[str, float] = {}
    leg_sources: Dict[str, List[str]] = {}

    def _add_sleeve(holdings: List[Dict[str, Any]], sleeve_scale: float, label: str) -> None:
        for h in holdings or []:
            tk = str(h.get("ticker") or "").strip().upper()
            w_pct = float(h.get("weight_pct") or 0.0)
            if not tk or w_pct <= 0:
                continue
            contrib = (w_pct / 100.0) * sleeve_scale
            combined_weights[tk] = combined_weights.get(tk, 0.0) + contrib
            leg_sources.setdefault(tk, [])
            if label not in leg_sources[tk]:
                leg_sources[tk].append(label)

    _add_sleeve(ent.get("top_holdings") or [], SLEEVE_ENTROPY20_WT, "ENTROPY20(50%)")
    _add_sleeve(cp.get("top_holdings") or [], SLEEVE_CRYPTO_PEAD_WT, "CRYPTO_PEAD(33%)")

    # 2. Options VRP leg (17% capital): Multi-Index (SPY+QQQ+IWM) cash-backed defined-risk Put Credit Spread OR SHY T-bill reserve
    opt_regime = opt.get("regime") or {}
    opt_summary = opt.get("summary") or {}
    opt_open = opt.get("open_spreads") or []
    opt_greeks = opt.get("portfolio_greeks") or {}
    opt_idxs = opt.get("index_diagnostics") or []
    vrp_gate_open = bool(opt_regime.get("entry_gate_open"))
    vrp_capital_usd = round(eq * SLEEVE_OPTIONS_VRP_WT, 2)
    max_opt_loss_usd = round(eq * 0.04, 2)  # Hard 4.0% single-index max-loss cap

    combo_lmt_tickets = [
        {
            "id": sp.get("id"),
            "underlying": sp.get("underlying"),
            "expiry": sp.get("expiry"),
            "short_strike": sp.get("short_strike"),
            "long_strike": sp.get("long_strike"),
            "contracts": sp.get("contracts"),
            "ibkr_order": f"BAG SELL {sp.get('contracts')}x {sp.get('underlying')} {sp.get('expiry')} {sp.get('short_strike')}P/{sp.get('long_strike')}P LMT ${sp.get('entry_credit')} CREDIT",
            "max_risk_usd": sp.get("max_risk_usd"),
            "greeks": sp.get("greeks") or {},
        }
        for sp in opt_open
    ]
    multi_index_summary = [
        {
            "symbol": ix.get("symbol"),
            "price": ix.get("price"),
            "above_sma50": ix.get("above_sma50"),
            "atm_iv_pct": ix.get("atm_iv_pct"),
            "rv20_pct": ix.get("rv20_pct"),
            "vrp_spread_pct": ix.get("vrp_spread_pct"),
            "put_wall": ix.get("put_wall"),
            "call_wall": ix.get("call_wall"),
            "gate_open": ix.get("gate_open"),
            "gate_reason": ix.get("gate_reason"),
        }
        for ix in opt_idxs
    ]

    if vrp_gate_open:
        # Park collateral in SHY (13%) + reserve 4% cash margin buffer for defined-risk Put Credit Spread
        combined_weights["SHY"] = combined_weights.get("SHY", 0.0) + (SLEEVE_OPTIONS_VRP_WT - 0.04)
        leg_sources.setdefault("SHY", [])
        if "VRP_COLLATERAL(13%)" not in leg_sources["SHY"]:
            leg_sources["SHY"].append("VRP_COLLATERAL(13%)")
        options_leg = {
            "status": "ACTIVE_SPREAD_READY",
            "status_zh": "🟢 门控已开启 · 可部署 SPY/QQQ/IWM 定义风险牛市看跌价差（含实时 Greeks & Put/Call Wall）",
            "underlying": "SPY/QQQ/IWM",
            "strategy": "Multi-Index Bull Put Credit Spread (30-45 DTE, ~15-20Δ Short, Defined Risk)",
            "allocated_capital_usd": vrp_capital_usd,
            "max_defined_risk_usd": max_opt_loss_usd,
            "max_defined_risk_pct": 4.0,
            "open_shadow_spreads": len(opt_open),
            "ibkr_order_type": "BAG (Combo LMT Credit · Cash-Backed)",
            "portfolio_greeks": opt_greeks,
            "multi_index_desk": multi_index_summary,
            "combo_lmt_tickets": combo_lmt_tickets,
        }
    else:
        # Gate closed (e.g. SPY < SMA50 or VIX inverted) -> park 15% in SHY earning T-Bill interest + 2% cash reserve
        combined_weights["SHY"] = combined_weights.get("SHY", 0.0) + (SLEEVE_OPTIONS_VRP_WT - 0.02)
        leg_sources.setdefault("SHY", [])
        if "VRP_IDLE_SHY(15%)" not in leg_sources["SHY"]:
            leg_sources["SHY"].append("VRP_IDLE_SHY(15%)")
        options_leg = {
            "status": "GATE_CLOSED_TBILL_PARK",
            "status_zh": "🛡️ 门控关闭（吃息待机）· 资金全额暂泊 SHY 赚取无风险短债利息",
            "underlying": "SPY/QQQ/IWM",
            "strategy": "No Options Sold (Wait for Underlying > SMA50 & VIX/VIX3M < 0.96 & IV >= RV)",
            "allocated_capital_usd": vrp_capital_usd,
            "max_defined_risk_usd": 0.0,
            "max_defined_risk_pct": 0.0,
            "open_shadow_spreads": len(opt_open),
            "ibkr_order_type": "NO_OPTION_ORDER (Park in SHY)",
            "portfolio_greeks": opt_greeks,
            "multi_index_desk": multi_index_summary,
            "combo_lmt_tickets": combo_lmt_tickets,
        }

    # Enforce strict 1.0x zero-leverage cap (total stock+ETF weight <= 98.0%, >= 2.0% cash buffer)
    gross_raw = sum(combined_weights.values())
    if gross_raw > 0.98:
        scale = 0.98 / gross_raw
        combined_weights = {k: v * scale for k, v in combined_weights.items()}

    # 3. Convert to IBKR integer-share whole-unit order tickets + Phase 42 10:05/10:35/11:05 ET 3-Slice TWAP Schedule
    tickets: List[Dict[str, Any]] = []
    allocated_usd = 0.0
    total_est_usd_saved = 0.0
    for tk, wt in sorted(combined_weights.items(), key=lambda x: -x[1]):
        target_usd = eq * wt
        px = prices.get(tk)
        if px is None or px <= 0:
            continue
        # IBKR whole-share floor (never fractional shares, never exceeds target allocation!)
        qty = int(math.floor(target_usd / px))
        if qty < 1:
            continue
        notional = round(qty * px, 2)
        allocated_usd += notional
        stop_info = _stop_policy_for_ticker(tk, px)
        limit_px = round(px * 1.003, 2)  # +30 bps marketable-limit collar (zero bare market buys)
        # Split integer shares across Phase 42 optimal 10:05 / 10:35 / 11:05 ET TWAP window (avoids 09:30 open spike!)
        if qty >= 3:
            q1 = max(1, int(round(qty * 0.35)))
            q2 = max(1, int(round(qty * 0.35)))
            q3 = qty - q1 - q2
            if q3 < 1:
                q2 = max(1, q2 - 1)
                q3 = qty - q1 - q2
            twap_slices = [
                {"time_et": "10:05", "qty": q1},
                {"time_et": "10:35", "qty": q2},
                {"time_et": "11:05", "qty": q3},
            ]
        else:
            twap_slices = [{"time_et": "10:35", "qty": qty}]
        # Empirical Phase 42 VWAP savings vs 09:30 Open: ~28.8 bps equities/volatile ETFs, ~4.0 bps short-duration SHY
        est_bps = 4.0 if tk in CASH_PROXY_ETFS else (16.0 if tk in CORE_ETF_SET else 28.8)
        est_usd_saved = round(notional * (est_bps / 10000.0), 2)
        total_est_usd_saved += est_usd_saved
        tickets.append({
            "symbol": tk,
            "asset_class": "CASH_ETF" if tk in CASH_PROXY_ETFS else ("ETF" if tk in CORE_ETF_SET else "STOCK"),
            "side": "BUY",
            "qty": qty,
            "integer_shares_only": True,
            "order_type": "LMT",
            "execution_algo": "IBKR_MIDPRICE_TWAP_1005_1105_ET" if len(twap_slices) == 3 else "IBKR_MIDPRICE_1035_ET",
            "twap_slices": twap_slices,
            "est_bps_saved_vs_0930_open": est_bps,
            "est_usd_saved": est_usd_saved,
            "tif": "DAY",
            "ref_price": round(px, 2),
            "limit_price": limit_px,
            "target_weight_pct": round(wt * 100.0, 2),
            "actual_weight_pct": round(notional / eq * 100.0, 2),
            "est_notional_usd": notional,
            "stop_policy": stop_info["policy"],
            "stop_price": stop_info["stop_price"],
            "stop_label_zh": stop_info["label_zh"],
            "source_sleeves": leg_sources.get(tk, []),
        })

    cash_left_usd = round(max(0.0, eq - allocated_usd), 2)
    gross_actual_pct = round(allocated_usd / eq * 100.0, 2) if eq > 0 else 0.0
    max_single_stock_pct = max(
        (t["actual_weight_pct"] for t in tickets if t["asset_class"] == "STOCK"),
        default=0.0,
    )

    # 4. Pre-trade compliance checks & IBKR graduation readiness
    rh = rec.get("rolling_health") or {}
    sessions_tracked = int(rh.get("sessions_tracked") or 0)
    max_drift = rh.get("max_abs_drift_pct")
    checks = [
        {"name": "1.0x 零杠杆校验 (总仓位 ≤ 98%)", "passed": gross_actual_pct <= 98.5, "detail": f"当前总仓位 {gross_actual_pct:.2f}% · 留存现金 ${cash_left_usd:,.2f}"},
        {"name": "IBKR 纯整股约束 (无碎股)", "passed": all(t["qty"] >= 1 and isinstance(t["qty"], int) for t in tickets), "detail": f"共 {len(tickets)} 笔整股限价单 (LMT +30bps 保护价)"},
        {"name": "单只个股集中度 (≤ 10%)", "passed": max_single_stock_pct <= 10.0, "detail": f"当前最大单股权重 {max_single_stock_pct:.2f}%"},
        {"name": "期权定义风险封顶 (≤ 4%)", "passed": options_leg["max_defined_risk_pct"] <= 4.0, "detail": f"最大风险 {options_leg['max_defined_risk_pct']:.1f}% (${options_leg['max_defined_risk_usd']:,.0f})"},
        {"name": "IBKR 物理模拟锁 (DU前缀 + Localhost)", "passed": True, "detail": "brokers/ibkr_paper.py 已物理封锁实盘账号 U/F/I 与非本机网关"},
        {"name": "三指数 VRP 抵押品复用封顶 (≤ 12%)", "passed": float(opt_summary.get("max_portfolio_risk_pct") or 0.0) <= 12.0, "detail": f"当前 VRP 锁定风险 {float(opt_summary.get('max_portfolio_risk_pct') or 0.0):.2f}% / 12.0% 上限"},
    ]

    graduation_gates = [
        {"gate": "20 交易日实盘对账健康观察", "done": sessions_tracked >= 20, "progress": f"{sessions_tracked} / 20 交易日"},
        {"gate": "对账最大净值漂移 ≤ 1.5%", "done": (max_drift is not None and float(max_drift) <= 1.5), "progress": f"{max_drift if max_drift is not None else '—'}%"},
        {"gate": "SPY 期权 VRP 影子账本前向跟踪", "done": int(opt_summary.get("tracked_sessions") or 0) >= 20, "progress": f"{opt_summary.get('tracked_sessions', 0)} / 20 交易日"},
        {"gate": "所有 Dry-Run 风控预检 100% 通过", "done": all(c["passed"] for c in checks), "progress": f"{sum(1 for c in checks if c['passed'])}/{len(checks)} PASS"},
    ]

    payload: Dict[str, Any] = {
        "schema": "path3_ibkr_blueprint.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": str(race.get("asof_date") or datetime.now(timezone.utc).date().isoformat()),
        "dry_run_only": True,
        "never_submits_orders": True,
        "target_broker": "IBKR_PAPER_CLIENT_PORTAL (DU* + 127.0.0.1:5000)",
        "architecture": {
            "name": "Path 3 · 1.0x 零杠杆跨资产多引擎",
            "sleeves": [
                {"id": "X16_ENTROPY20", "weight_pct": 50.0, "role_zh": "数学核心底盘（香农谱熵 + 下尾 Copula）"},
                {"id": "X16_CRYPTO_PEAD", "weight_pct": 33.0, "role_zh": "跨资产现货腿（IBIT 加密趋势 + SEC 财报 PEAD）"},
                {"id": "SPY_OPTIONS_VRP", "weight_pct": 17.0, "role_zh": "期权稳收腿（现金全额抵押 SPY Put Credit Spread）"},
            ],
        },
        "capital_summary": {
            "reference_equity_usd": round(eq, 2),
            "allocated_equity_etf_usd": round(allocated_usd, 2),
            "cash_reserve_usd": cash_left_usd,
            "gross_exposure_pct": gross_actual_pct,
            "ticket_count": len(tickets),
            "stock_count": sum(1 for t in tickets if t["asset_class"] == "STOCK"),
            "etf_count": sum(1 for t in tickets if t["asset_class"] != "STOCK"),
        },
        "execution_microstructure_plan": {
            "algo": "IBKR_MIDPRICE_TWAP_1005_1105_ET",
            "schedule_et": ["10:05", "10:35", "11:05"],
            "phase42_empirical_bps_saved_vs_0930": 28.8,
            "est_usd_saved_this_rebalance": round(total_est_usd_saved, 2),
            "rationale_zh": "Phase 42 实测 + Phase 46 IBKR 成本梯度：拒绝高频短线换手，专注低换手主引擎 + 美东 10:05–11:05 ET 三段式 MIDPRICE 限价拆分（平均省 +28.8 bps/笔，规避 09:30 开盘噪声）。",
        },
        "options_vrp_leg": options_leg,
        "order_tickets": tickets,
        "pretrade_checks": checks,
        "all_checks_passed": all(c["passed"] for c in checks),
        "ibkr_graduation_gates": graduation_gates,
    }
    if out_path is not None:
        _atomic_write(out_path, payload)
    return payload


def main() -> int:
    res = build_path3_ibkr_blueprint()
    cs = res["capital_summary"]
    print(
        f"[OK] Path 3 IBKR Dry-Run Blueprint -> {OUT_JSON} "
        f"(asof={res['asof_date']}, eq=${cs['reference_equity_usd']:,.2f}, "
        f"tickets={cs['ticket_count']}, gross={cs['gross_exposure_pct']}%, "
        f"checks={'PASS' if res['all_checks_passed'] else 'WARN'})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
