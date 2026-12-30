#!/usr/bin/env python3
"""Physically Isolated Multi-Account Alpaca Paper Executor & 3-Account Live Arena.

Runs TWO additional free Alpaca Paper sub-accounts side-by-side against our frozen
Account #1 (`PA3FUT9ER` / `X16_THERM`), WITHOUT EVER modifying `broker_executor.py`,
`x15_engine.py`, or any `mom_stop12_5_*.csv` production ledgers!

3-Account Live Alpaca Paper Architecture:
  - Account #1 (FROZEN · PA3FUT9ER)         : X16_THERM (read-only from dashboard/data/broker_paper.json)
  - Account #2 (ALPACA_PAPER_ACCT2_KEY/SEC) : 🚀 林奇/欧奈尔 GARP 成长 Top-15 (10Y CAGR +23.4% #1 Return · Monthly)
  - Account #3 (ALPACA_PAPER_ACCT3_KEY/SEC) : 🔥 芒格超级回购食人族 Top-20 (10Y CAGR +23.1% #2 Return · Quarterly)

Triple Physical Safety Locks:
  1. Uses `AlpacaPaperAdapter` -> hardcoded `https://paper-api.alpaca.markets` + strict `PK` paper-key prefix.
  2. Account-ID Collision Guard -> refuses to execute if Acct #2 or Acct #3 resolves to Account #1's account_id
     or to each other's account_id!
  3. Full Institutional Guardrails -> Market-hours gate, SPY -3% Macro Shock BUY Pause, Sell-Before-Buy,
     Integer Shares only, Marketable Limit Orders (+0.30% BUY / -0.50% SELL), Gap-Up +3% / Gap-Down -7% Collar,
     and automatic -15% GTC catastrophic hard stop-loss on every held stock!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from brokers.alpaca_paper import AlpacaPaperAdapter
from brokers.base import BrokerAdapter

DATA_DIR = ROOT / "dashboard" / "data"
BROKER1_JSON = DATA_DIR / "broker_paper.json"
BROKER1_HIST = DATA_DIR / "broker_paper_history.json"
LYNCH_JSON = DATA_DIR / "lynch_garp_live.json"
CANNIBAL_JSON = DATA_DIR / "munger_cannibals_live.json"
EW6_JSON = DATA_DIR / "ew6_allweather_execution_sheet.json"
MINCORR_JSON = DATA_DIR / "min_corr_alpha_live.json"
GREENBLATT_JSON = DATA_DIR / "greenblatt_magic_live.json"
STATE_JSON = DATA_DIR / "multi_school_broker_state.json"
ARENA_OUT_JSON = DATA_DIR / "multi_school_broker_arena.json"
ARENA_HIST_JSON = DATA_DIR / "multi_school_broker_history.json"
NO_STOP_DEFENSIVE_ETFS = {"BIL", "SHY", "SGOV", "IEF", "TIP", "UUP"}

MACRO_SPY_DROP_LIMIT = -0.03
BUY_GAP_UP_MAX = 0.03
BUY_GAP_DOWN_MIN = -0.07
BUY_LIMIT_BUF = 0.003
SELL_LIMIT_BUF = 0.005
HARD_STOP_PCT = 0.15
REBAL_DIFF_THRESHOLD_PCT = 0.015  # Ignore tiny weight drifts < 1.5% on rebalance day

SUBACCOUNT_SPECS = [
    {
        "slot": "ACCT2_LYNCH_GARP",
        "slot_num": 2,
        "school_id": "SCHOOL_LYNCH_GARP_GROWTH",
        "name_zh": "🚀 林奇 / 欧奈尔 GARP 成长 Top-15",
        "role_zh": "全流派最高收益 · 成长进攻户（10Y 年化 +23.4% / 2026 YTD +49.8%）",
        "cadence_zh": "月度调仓 (≥25天)",
        "rebal_min_days": 25,
        "target_file": LYNCH_JSON,
        "target_key": "top15_holdings",
        "key_envs": ("ALPACA_PAPER_ACCT2_KEY", "ALPACA_PAPER_ACCT2_API_KEY", "ALPACA_PAPER_2_API_KEY"),
        "sec_envs": ("ALPACA_PAPER_ACCT2_SECRET", "ALPACA_PAPER_ACCT2_SECRET_KEY", "ALPACA_PAPER_2_SECRET_KEY"),
        "hist_10y_cagr_pct": 23.4,
        "hist_10y_sharpe": 0.851,
        "hist_oos_sharpe": 0.967,
    },
    {
        "slot": "ACCT3_MUNGER_CANNIBAL",
        "slot_num": 3,
        "school_id": "SCHOOL_SHAREHOLDER_CANNIBAL",
        "name_zh": "🔥 芒格超级回购食人族 Top-20",
        "role_zh": "最高收益价值流派 · 超级回购缩股户（10Y 年化 +23.1% / 10Y 夏普 0.973）",
        "cadence_zh": "季度低换手 (≥65天)",
        "rebal_min_days": 65,
        "target_file": CANNIBAL_JSON,
        "target_key": "top20_holdings",
        "key_envs": ("ALPACA_PAPER_ACCT3_KEY", "ALPACA_PAPER_ACCT3_API_KEY", "ALPACA_PAPER_3_API_KEY"),
        "sec_envs": ("ALPACA_PAPER_ACCT3_SECRET", "ALPACA_PAPER_ACCT3_SECRET_KEY", "ALPACA_PAPER_3_SECRET_KEY"),
        "hist_10y_cagr_pct": 23.1,
        "hist_10y_sharpe": 0.973,
        "hist_oos_sharpe": 0.726,
    },
    {
        "slot": "ACCT4_EW6_ALLWEATHER",
        "slot_num": 4,
        "school_id": "M95_EW6_VOLMGD_0PARAM_1X",
        "name_zh": "🛡️ 零参数 1/6 波动率全天候",
        "role_zh": "全天候防弹母组合（10Y 夏普 1.419 / 10/10 胜年 / 最大回撤 -8.6% / 三连危机 -12.0%）",
        "cadence_zh": "月度全天候再平衡 (≥25天)",
        "rebal_min_days": 25,
        "target_file": EW6_JSON,
        "target_key": "consolidated_orders",
        "key_envs": ("ALPACA_PAPER_ACCT4_KEY", "ALPACA_PAPER_ACCT4_API_KEY", "ALPACA_PAPER_4_API_KEY"),
        "sec_envs": ("ALPACA_PAPER_ACCT4_SECRET", "ALPACA_PAPER_ACCT4_SECRET_KEY", "ALPACA_PAPER_4_SECRET_KEY"),
        "hist_10y_cagr_pct": 13.8,
        "hist_10y_sharpe": 1.419,
        "hist_oos_sharpe": 1.182,
    },
    {
        "slot": "ACCT5_MIN_CORR_ALPHA",
        "slot_num": 5,
        "school_id": "SCHOOL_MIN_CORR_ALPHA",
        "name_zh": "🧬 马科维茨最小相关 15 强",
        "role_zh": "纯股票 0 择时 10Y 夏普总冠军（10Y 夏普 1.192 / 年化 +27.2% / 2022 仅 -4.8%）",
        "cadence_zh": "月度去相关调仓 (≥25天)",
        "rebal_min_days": 25,
        "target_file": MINCORR_JSON,
        "target_key": "top15_holdings",
        "key_envs": ("ALPACA_PAPER_ACCT5_KEY", "ALPACA_PAPER_ACCT5_API_KEY", "ALPACA_PAPER_5_API_KEY"),
        "sec_envs": ("ALPACA_PAPER_ACCT5_SECRET", "ALPACA_PAPER_ACCT5_SECRET_KEY", "ALPACA_PAPER_5_SECRET_KEY"),
        "hist_10y_cagr_pct": 27.2,
        "hist_10y_sharpe": 1.192,
        "hist_oos_sharpe": 0.980,
    },
    {
        "slot": "ACCT6_GREENBLATT_MAGIC",
        "slot_num": 6,
        "school_id": "SCHOOL_GREENBLATT_MAGIC",
        "name_zh": "🪄 格林布拉特神奇公式 Top-20",
        "role_zh": "传统价值总冠军 · 税后第一（10Y 年化 +27.0% / 夏普 1.123 / 与 X16 相关仅 +0.30）",
        "cadence_zh": "季度低换手 (≥65天)",
        "rebal_min_days": 65,
        "target_file": GREENBLATT_JSON,
        "target_key": "top20_holdings",
        "key_envs": ("ALPACA_PAPER_ACCT6_KEY", "ALPACA_PAPER_ACCT6_API_KEY", "ALPACA_PAPER_6_API_KEY"),
        "sec_envs": ("ALPACA_PAPER_ACCT6_SECRET", "ALPACA_PAPER_ACCT6_SECRET_KEY", "ALPACA_PAPER_6_SECRET_KEY"),
        "hist_10y_cagr_pct": 27.0,
        "hist_10y_sharpe": 1.123,
        "hist_oos_sharpe": 0.952,
    },
]


def _resolve_env(names: Tuple[str, ...]) -> str:
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _cid(slot: str, date_str: str, side: str, sym: str, qty: int) -> str:
    raw = f"ms-{slot}-{date_str}-{side}-{sym}-{qty}"
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return f"ms{slot[:6].lower()}-{date_str.replace('-', '')}-{side[:1].lower()}-{sym}-{h}"[:48]


def _load_targets(spec: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    data = _load_json(spec["target_file"], {})
    rows = data.get(spec["target_key"]) or []
    asof = str(data.get("asof_date") or "")
    out = []
    for r in rows:
        tk = str(r.get("ticker", "")).strip().upper()
        wt = float(r.get("weight_pct", 0.0)) / 100.0
        px = float(r.get("close_usd", 0.0) or 0.0)
        if tk and wt > 0.005:
            out.append({"ticker": tk, "weight": wt, "ref_close": px, "sector": str(r.get("sector", ""))})
    return out, asof


def _needs_rebalance(
    positions: Dict[str, Any],
    last_rebal_date: Optional[str],
    today_str: str,
    rebal_min_days: int,
    force_rebal: bool = False,
) -> Tuple[bool, str]:
    if force_rebal:
        return True, "FORCED_REBALANCE"
    if len(positions) == 0:
        return True, "INITIAL_BUILD_EMPTY_ACCOUNT"
    if not last_rebal_date:
        return True, "FIRST_RECORDED_REBALANCE"
    try:
        d0 = datetime.strptime(last_rebal_date, "%Y-%m-%d").date()
        d1 = datetime.strptime(today_str, "%Y-%m-%d").date()
        elapsed = (d1 - d0).days
        if elapsed >= rebal_min_days:
            return True, f"SCHEDULED_CADENCE_{elapsed}D"
        return False, f"HOLDING_WINDOW_{elapsed}D_OF_{rebal_min_days}D"
    except Exception:
        return False, "DATE_PARSE_HOLD"


def _sync_protective_stops(
    adapter: BrokerAdapter,
    slot: str,
    today_str: str,
    positions: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Ensure every held individual stock has an active -15% GTC stop-loss order."""
    actions: List[Dict[str, Any]] = []
    open_orders = adapter.get_open_orders()
    stops_by_sym: Dict[str, List[Dict[str, Any]]] = {}
    for o in open_orders:
        if o.get("side") == "SELL" and o.get("order_type") == "STOP":
            stops_by_sym.setdefault(str(o.get("symbol", "")).upper(), []).append(o)

    for sym, pos in positions.items():
        if pos.qty <= 0 or pos.avg_entry_price <= 0:
            continue
        if str(sym).upper() in NO_STOP_DEFENSIVE_ETFS:
            continue
        target_stop = round(pos.avg_entry_price * (1.0 - HARD_STOP_PCT), 2)
        existing = stops_by_sym.get(sym, [])
        ok_match = False
        for ex in existing:
            ex_sp = float(ex.get("stop_price") or 0.0)
            ex_qty = int(ex.get("qty") or 0)
            if ex_qty == pos.qty and target_stop > 0 and abs(ex_sp - target_stop) / target_stop <= 0.02:
                ok_match = True
                break
        if ok_match:
            continue
        for ex in existing:
            try:
                adapter.cancel_order(str(ex.get("order_id", "")))
            except Exception:
                pass
        try:
            res = adapter.submit_stop_order(
                symbol=sym,
                side="sell",
                qty=pos.qty,
                stop_price=target_stop,
                client_order_id=_cid(slot, today_str, "STP", sym, pos.qty),
                time_in_force="gtc",
            )
            actions.append({"action": "SUBMIT_STOP", "symbol": sym, "qty": pos.qty, "stop_price": target_stop, "status": res.status})
        except Exception as e:
            actions.append({"action": "STOP_ERR", "symbol": sym, "error": str(e)[:120]})
    return actions


def run_subaccount(
    spec: Dict[str, Any],
    mode: str,
    today_str: str,
    state: Dict[str, Any],
    forbidden_account_ids: set,
    force_rebal: bool = False,
    adapter_override: Optional[BrokerAdapter] = None,
) -> Dict[str, Any]:
    slot = spec["slot"]
    targets, target_asof = _load_targets(spec)
    slot_state = state.setdefault(slot, {})
    base_card = {
        "slot": slot,
        "slot_num": spec["slot_num"],
        "school_id": spec["school_id"],
        "name_zh": spec["name_zh"],
        "role_zh": spec["role_zh"],
        "cadence_zh": spec["cadence_zh"],
        "hist_10y_cagr_pct": spec["hist_10y_cagr_pct"],
        "hist_10y_sharpe": spec["hist_10y_sharpe"],
        "hist_oos_sharpe": spec["hist_oos_sharpe"],
        "target_asof": target_asof,
        "target_count": len(targets),
        "target_top5": [t["ticker"] for t in targets[:5]],
        "last_rebalance_date": slot_state.get("last_rebalance_date"),
    }

    if adapter_override is not None:
        adapter = adapter_override
    else:
        api_key = _resolve_env(spec["key_envs"])
        secret_key = _resolve_env(spec["sec_envs"])
        if not api_key or not secret_key:
            return {
                **base_card,
                "status": "AWAITING_SECRETS",
                "status_zh": "⏳ 等待 GitHub Secrets 接入",
                "expected_secrets": [spec["key_envs"][0], spec["sec_envs"][0]],
                "account_id": "NOT_CONFIGURED",
                "equity_usd": None,
                "cash_usd": None,
                "initial_equity_usd": slot_state.get("initial_equity_usd", 50000.0),
                "return_pct": None,
                "positions_count": 0,
                "positions": [],
                "execution_note_zh": f"请在 GitHub Secrets 添加 {spec['key_envs'][0]} 与 {spec['sec_envs'][0]}（PK 开头纸盘密钥）即可自动实盘下单。",
            }
        try:
            adapter = AlpacaPaperAdapter(api_key=api_key, secret_key=secret_key)
        except Exception as e:
            return {
                **base_card,
                "status": "SAFETY_REJECTED",
                "status_zh": "🚨 密钥安全校验未通过",
                "account_id": "BLOCKED",
                "equity_usd": None,
                "return_pct": None,
                "positions_count": 0,
                "positions": [],
                "execution_note_zh": str(e)[:200],
            }

    if not getattr(adapter, "is_paper", False):
        raise RuntimeError(f"SAFETY_BLOCK: Adapter for {slot} is NOT paper-only!")

    # Enforce 1x Zero-Margin at the broker level (Alpaca Paper PATCH /v2/account/configurations -> max_margin_multiplier="1")
    # so Buying Power strictly equals available cash (0 margin leverage!)
    if hasattr(adapter, "_req") and hasattr(adapter, "_trading_url"):
        try:
            cfg = adapter._req("GET", f"{adapter._trading_url}/v2/account/configurations") or {}
            if str(cfg.get("max_margin_multiplier", "")) != "1":
                adapter._req(
                    "PATCH",
                    f"{adapter._trading_url}/v2/account/configurations",
                    json_body={"max_margin_multiplier": "1"},
                )
        except Exception:
            pass

    acct = adapter.get_account()
    # Physical Safety Lock #2: Account-ID collision guard against frozen Account #1 (`PA3FUT9ER`) or duplicate keys!
    if acct.account_id in forbidden_account_ids:
        return {
            **base_card,
            "status": "SAFETY_COLLISION_BLOCKED",
            "status_zh": "🚨 账户冲突拦截（与主账户重复）",
            "account_id": acct.account_id,
            "equity_usd": round(acct.equity, 2),
            "cash_usd": round(acct.cash, 2),
            "return_pct": None,
            "positions_count": 0,
            "positions": [],
            "execution_note_zh": f"检测到账户号 {acct.account_id} 与 1 号冻结账户或另一子账户相同！为防污染 X16_THERM 实盘，已强制拦截下单，请检查独立子账户的 PK 密钥。",
        }
    forbidden_account_ids.add(acct.account_id)

    if "initial_equity_usd" not in slot_state or not slot_state.get("initial_equity_usd"):
        slot_state["initial_equity_usd"] = round(acct.equity, 2)
        slot_state["inception_date"] = today_str
    init_eq = float(slot_state["initial_equity_usd"])

    positions = adapter.get_positions()
    orders_log: List[Dict[str, Any]] = []
    rebal_reason = "SYNC_ONLY"
    market_open = adapter.is_market_open()

    if mode == "execute" and not market_open:
        rebal_reason = "MARKET_CLOSED_SYNC_ONLY"
    elif mode == "execute" and market_open and targets:
        do_rebal, rebal_reason = _needs_rebalance(
            positions, slot_state.get("last_rebalance_date"), today_str, spec["rebal_min_days"], force_rebal
        )
        # Check SPY macro shock guardrail before any BUYs
        macro_buy_pause = False
        try:
            q_spy = adapter.get_quote("SPY")
            if q_spy and q_spy.prev_close and q_spy.prev_close > 0:
                spy_chg = q_spy.price / q_spy.prev_close - 1.0
                if spy_chg <= MACRO_SPY_DROP_LIMIT:
                    macro_buy_pause = True
                    orders_log.append({"action": "MACRO_PAUSE", "spy_chg_pct": round(spy_chg * 100.0, 2)})
        except Exception:
            pass

        if do_rebal:
            # Cancel existing open orders before rebalancing
            for oo in adapter.get_open_orders():
                try:
                    adapter.cancel_order(str(oo.get("order_id", "")))
                except Exception:
                    pass
            target_map = {t["ticker"]: t for t in targets}
            eq = acct.equity

            # Phase 1: SELLS first (positions no longer in target OR materially overweight)
            for sym, pos in list(positions.items()):
                if pos.qty <= 0:
                    continue
                if sym not in target_map:
                    sell_qty = pos.qty
                else:
                    q_s = adapter.get_quote(sym)
                    tgt_qty = int(math.floor((eq * target_map[sym]["weight"]) / max(q_s.price, 0.01)))
                    diff_w = abs(pos.qty - tgt_qty) * q_s.price / max(eq, 1.0)
                    sell_qty = max(0, pos.qty - tgt_qty) if diff_w >= REBAL_DIFF_THRESHOLD_PCT else 0
                if sell_qty >= 1:
                    try:
                        q_s = adapter.get_quote(sym)
                        lp = round(q_s.price * (1.0 - SELL_LIMIT_BUF), 2)
                        res = adapter.submit_limit_order(
                            symbol=sym, side="sell", qty=sell_qty, limit_price=lp,
                            client_order_id=_cid(slot, today_str, "SELL", sym, sell_qty),
                        )
                        orders_log.append({"action": "SELL", "symbol": sym, "qty": sell_qty, "limit_price": lp, "status": res.status})
                    except Exception as e:
                        orders_log.append({"action": "SELL_ERR", "symbol": sym, "error": str(e)[:120]})

            if orders_log:
                time.sleep(2.0)
                acct = adapter.get_account()
                positions = adapter.get_positions()

            # Phase 2: BUYS (respecting macro pause, gap-up/gap-down collar, integer shares, cash safety)
            if not macro_buy_pause:
                avail_cash = max(0.0, acct.cash * 0.985)
                for t in targets:
                    sym = t["ticker"]
                    try:
                        q_b = adapter.get_quote(sym)
                    except Exception as e:
                        orders_log.append({"action": "QUOTE_SKIP", "symbol": sym, "error": str(e)[:100]})
                        continue
                    ref_c = t["ref_close"] if t["ref_close"] > 0 else (q_b.prev_close or q_b.price)
                    gap = (q_b.price / ref_c - 1.0) if ref_c > 0 else 0.0
                    if gap > BUY_GAP_UP_MAX:
                        orders_log.append({"action": "SKIP_GAP_UP", "symbol": sym, "gap_pct": round(gap * 100.0, 2)})
                        continue
                    if gap < BUY_GAP_DOWN_MIN:
                        orders_log.append({"action": "SKIP_GAP_DOWN", "symbol": sym, "gap_pct": round(gap * 100.0, 2)})
                        continue

                    cur_qty = positions[sym].qty if sym in positions else 0
                    tgt_qty = int(math.floor((acct.equity * t["weight"]) / max(q_b.price, 0.01)))
                    buy_qty = tgt_qty - cur_qty
                    diff_w = abs(buy_qty) * q_b.price / max(acct.equity, 1.0)
                    if buy_qty < 1 or (cur_qty > 0 and diff_w < REBAL_DIFF_THRESHOLD_PCT):
                        continue
                    max_afford = int(math.floor(avail_cash / max(q_b.price * (1.0 + BUY_LIMIT_BUF), 0.01)))
                    buy_qty = min(buy_qty, max_afford)
                    if buy_qty < 1:
                        continue
                    lp = round(min(q_b.price * (1.0 + BUY_LIMIT_BUF), ref_c * (1.0 + BUY_GAP_UP_MAX)), 2)
                    try:
                        res = adapter.submit_limit_order(
                            symbol=sym, side="buy", qty=buy_qty, limit_price=lp,
                            client_order_id=_cid(slot, today_str, "BUY", sym, buy_qty),
                        )
                        avail_cash -= buy_qty * lp
                        orders_log.append({"action": "BUY", "symbol": sym, "qty": buy_qty, "limit_price": lp, "status": res.status})
                    except Exception as e:
                        orders_log.append({"action": "BUY_ERR", "symbol": sym, "error": str(e)[:120]})

            slot_state["last_rebalance_date"] = today_str
            time.sleep(2.0)
            acct = adapter.get_account()
            positions = adapter.get_positions()

        # Always ensure -15% GTC hard stops on held positions when market is open
        stop_logs = _sync_protective_stops(adapter, slot, today_str, positions)
        orders_log.extend(stop_logs)
    elif mode == "sync_only" and positions:
        # Self-healing safety net: if any held individual stock missed its -15% GTC stop
        # (e.g., limit buy filled >2s after execute), automatically backfill the GTC stop!
        try:
            stop_logs = _sync_protective_stops(adapter, slot, today_str, positions)
            orders_log.extend(stop_logs)
        except Exception as e:
            orders_log.append({"action": "STOP_SYNC_WARN", "error": str(e)[:120]})

    # Fetch active open orders (for GTC stop prices) and recent orders (for 6-account trade history UI)
    try:
        open_orders = adapter.get_open_orders() or []
    except Exception:
        open_orders = []
    try:
        recent_orders = adapter.get_recent_orders(limit=15) or []
    except Exception:
        recent_orders = []

    stop_by_sym: Dict[str, float] = {}
    for oo in open_orders:
        if str(oo.get("side", "")).upper() == "SELL" and str(oo.get("order_type", "")).upper() == "STOP":
            sp_val = float(oo.get("stop_price") or 0.0)
            sym_u = str(oo.get("symbol", "")).upper()
            if sym_u and sp_val > 0 and sp_val > stop_by_sym.get(sym_u, 0.0):
                stop_by_sym[sym_u] = round(sp_val, 2)

    pos_list = sorted(
        [
            {
                "symbol": p.symbol,
                "qty": p.qty,
                "avg_entry": round(p.avg_entry_price, 2),
                "avg_entry_price": round(p.avg_entry_price, 2),
                "price": round(p.current_price, 2),
                "current_price": round(p.current_price, 2),
                "market_value": round(p.market_value, 2),
                "weight_pct": round(p.market_value / max(acct.equity, 1.0) * 100.0, 2),
                "unrealized_pl": round(p.unrealized_pl, 2),
                "unrealized_plpc": round(p.unrealized_plpc * 100.0, 2),
                "unrealized_plpc_pct": round(p.unrealized_plpc * 100.0, 2),
                "open_stop_price": stop_by_sym.get(p.symbol.upper()),
                "stop_cushion_pct": (
                    round((p.current_price - stop_by_sym[p.symbol.upper()]) / p.current_price * 100.0, 2)
                    if (p.symbol.upper() in stop_by_sym and p.current_price > 0)
                    else None
                ),
                "is_cash_proxy": p.symbol.upper() in {"SHY", "SGOV", "BIL", "SHV"},
                "is_etf": p.symbol.upper() in NO_STOP_DEFENSIVE_ETFS,
            }
            for p in positions.values()
        ],
        key=lambda x: -x["market_value"],
    )
    ret_pct = round((acct.equity / max(init_eq, 1.0) - 1.0) * 100.0, 2)
    cash_pct = round(acct.cash / max(acct.equity, 1.0) * 100.0, 1)
    return {
        **base_card,
        "status": "CONNECTED_LIVE",
        "status_zh": "🟢 Alpaca 纸盘实盘联机",
        "account_id": acct.account_id,
        "inception_date": slot_state.get("inception_date", today_str),
        "last_rebalance_date": slot_state.get("last_rebalance_date"),
        "rebal_reason": rebal_reason,
        "market_open": market_open,
        "initial_equity_usd": round(init_eq, 2),
        "equity_usd": round(acct.equity, 2),
        "cash_usd": round(acct.cash, 2),
        "buying_power_usd": round(acct.buying_power, 2),
        "cash_pct": cash_pct,
        "return_pct": ret_pct,
        "positions_count": len(pos_list),
        "positions": pos_list,
        "open_orders": open_orders[:25],
        "recent_orders": recent_orders[:15],
        "recent_actions": orders_log[-10:],
        "execution_note_zh": f"独立纸盘账户 {acct.account_id} · 严格 1.0x 整数股 + -15% GTC 硬止损（本次模式: {mode} / {rebal_reason}）",
    }


def _build_acct1_card() -> Tuple[Dict[str, Any], Optional[str]]:
    b1 = _load_json(BROKER1_JSON, {})
    acct_d = b1.get("account") or {}
    acct_id = str(acct_d.get("account_id") or "PA3FUT9ER")
    eq = float(acct_d.get("equity") or 0.0)
    cash = float(acct_d.get("cash") or 0.0)
    pos_raw = b1.get("positions") or []
    init_eq = 50000.0
    hist1 = _load_json(BROKER1_HIST, [])
    if isinstance(hist1, list) and hist1:
        try:
            init_eq = float(hist1[0].get("equity") or 50000.0)
        except Exception:
            pass
    ret_pct = round((eq / max(init_eq, 1.0) - 1.0) * 100.0, 2) if eq > 0 else None
    card = {
        "slot": "ACCT1_X16_THERM_LIVE",
        "slot_num": 1,
        "school_id": "OURS_X16_THERM_LIVE",
        "name_zh": "⚔️ 现役冻结量化 · X16_THERM",
        "role_zh": "1 号主冻结实盘基准（10Y 夏普 1.157 / 最大回撤 -8.8% / 2022 -0.1%）",
        "cadence_zh": "每日盘后 5 因子风控",
        "hist_10y_cagr_pct": 13.6,
        "hist_10y_sharpe": 1.157,
        "hist_oos_sharpe": 1.012,
        "status": "FROZEN_LIVE_BENCHMARK",
        "status_zh": "🔒 1号主户冻结运行中",
        "account_id": acct_id,
        "initial_equity_usd": round(init_eq, 2),
        "equity_usd": round(eq, 2) if eq > 0 else None,
        "cash_usd": round(cash, 2) if eq > 0 else None,
        "buying_power_usd": round(float(acct_d.get("buying_power") or 0.0), 2) if eq > 0 else None,
        "cash_pct": round(cash / max(eq, 1.0) * 100.0, 1) if eq > 0 else None,
        "return_pct": ret_pct,
        "positions_count": len(pos_raw),
        "positions": [
            {
                "symbol": str(p.get("symbol", "")),
                "qty": int(p.get("qty", 0)),
                "avg_entry_price": round(float(p.get("avg_entry_price", 0.0) or 0.0), 2),
                "price": round(float(p.get("current_price", 0.0) or 0.0), 2),
                "current_price": round(float(p.get("current_price", 0.0) or 0.0), 2),
                "market_value": round(float(p.get("market_value", 0.0) or 0.0), 2),
                "weight_pct": round(float(p.get("market_value", 0.0) or 0.0) / max(eq, 1.0) * 100.0, 1) if eq > 0 else 0.0,
                "unrealized_pl": round(float(p.get("unrealized_pl", 0.0) or 0.0), 2),
                "unrealized_plpc": round(float(p.get("unrealized_plpc", 0.0) or 0.0), 2),
                "unrealized_plpc_pct": round(float(p.get("unrealized_plpc", 0.0) or 0.0), 2),
                "open_stop_price": p.get("open_stop_price"),
                "stop_cushion_pct": p.get("stop_cushion_pct"),
                "is_cash_proxy": bool(p.get("is_cash_proxy", False)),
                "is_etf": bool(p.get("is_etf", False)),
            }
            for p in pos_raw
        ],
        "recent_orders": (b1.get("recent_orders") or [])[:15],
        "target_top5": [str(p.get("symbol", "")) for p in pos_raw[:5]],
        "execution_note_zh": f"1 号主账户 {acct_id} 由独立冻结引擎 broker_executor.py 维护，本多账户引擎严格只读绝不干预。",
    }
    return card, acct_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-Account Alpaca Paper Arena Executor (Physically Isolated)")
    parser.add_argument("--mode", choices=["execute", "sync_only"], default="sync_only")
    parser.add_argument("--force-rebalance", action="store_true")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    today_str = now_utc.strftime("%Y-%m-%d")
    state = _load_json(STATE_JSON, {})
    acct1_card, acct1_id = _build_acct1_card()
    forbidden_ids = {acct1_id} if acct1_id else set()

    cards = [acct1_card]
    for spec in SUBACCOUNT_SPECS:
        c = run_subaccount(spec, args.mode, today_str, state, forbidden_ids, force_rebal=args.force_rebalance)
        cards.append(c)
        print(
            f"  [Acct #{c['slot_num']}] {c['slot']:<22} | {c['status']:<20} | "
            f"ID={c.get('account_id')} | Eq={c.get('equity_usd')} | Pos={c.get('positions_count')} | {c.get('rebal_reason','')}"
        )

    STATE_JSON.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Append/update daily multi-account equity history snapshot
    hist = _load_json(ARENA_HIST_JSON, [])
    if not isinstance(hist, list):
        hist = []
    snap_row = {"date": today_str}
    for c in cards:
        if c.get("equity_usd") is not None:
            snap_row[c["slot"]] = c["equity_usd"]
            snap_row[c["slot"] + "_ret_pct"] = c.get("return_pct")
    if len(snap_row) > 1:
        if hist and hist[-1].get("date") == today_str:
            hist[-1] = snap_row
        else:
            hist.append(snap_row)
    hist = hist[-500:]
    ARENA_HIST_JSON.write_text(json.dumps(hist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    payload = {
        "schema": "multi_school_broker_arena.v1",
        "generated_at": now_utc.isoformat(),
        "asof_date": today_str,
        "mode": args.mode,
        "accounts": cards,
        "history_sessions": len(hist),
    }
    ARENA_OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Saved {len(cards)}-Account Alpaca Paper Arena -> {ARENA_OUT_JSON} ({len(cards)} accounts, {len(hist)} history points)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
