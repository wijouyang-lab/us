#!/usr/bin/env python3
"""8-Scenario Pre-Live Chaos Engineering & Fault-Injection Drill (Strictly Offline / Zero Production Writes).

Exercises the REAL broker_executor, kill_switch, AlpacaPaperAdapter, and IBKRPaperAdapter code paths
under 8 severe real-world failure modes and writes dashboard/data/chaos_drill.json for audit transparency.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import broker_executor as be
from brokers.alpaca_paper import AlpacaPaperAdapter
from brokers.base import AccountInfo, BrokerAdapter, BrokerPosition, LiveQuote, OrderResult
from brokers.ibkr_paper import IBKRPaperAdapter
from brokers.kill_switch import KillSwitchConfig

OUT_JSON = ROOT / "dashboard" / "data" / "chaos_drill.json"


class _ChaosBroker(BrokerAdapter):
    broker_name = "chaos_mock_paper"
    is_paper = True

    def __init__(
        self,
        cash: float = 50000.0,
        positions: Optional[Dict[str, BrokerPosition]] = None,
        quotes: Optional[Dict[str, LiveQuote]] = None,
        open_orders: Optional[List[Dict[str, object]]] = None,
        fail_buy_with_503: bool = False,
    ) -> None:
        self._cash = float(cash)
        self._positions = dict(positions or {})
        self._quotes = dict(quotes or {})
        self._open_orders = list(open_orders or [])
        self._recent: List[Dict[str, object]] = []
        self.submitted: List[OrderResult] = []
        self.canceled: List[str] = []
        self.fail_buy_with_503 = fail_buy_with_503
        self._seq = 0

    def is_market_open(self) -> bool:
        return True

    def get_account(self) -> AccountInfo:
        mv = sum(p.market_value for p in self._positions.values())
        eq = self._cash + mv
        return AccountInfo(
            broker=self.broker_name,
            account_id="PA_CHAOS_001",
            status="ACTIVE",
            cash=self._cash,
            buying_power=self._cash,
            equity=eq,
            portfolio_value=eq,
            is_paper=True,
        )

    def get_positions(self) -> Dict[str, BrokerPosition]:
        return dict(self._positions)

    def get_open_orders(self) -> List[Dict[str, object]]:
        return list(self._open_orders)

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        return list(self._recent[-limit:])

    def get_quote(self, symbol: str) -> LiveQuote:
        return self._quotes[symbol.upper()]

    def cancel_order(self, order_id: str) -> None:
        self.canceled.append(order_id)
        self._open_orders = [o for o in self._open_orders if o.get("order_id") != order_id]

    def submit_limit_order(
        self, symbol: str, side: str, qty: int, limit_price: float,
        client_order_id: str, time_in_force: str = "day",
    ) -> OrderResult:
        if side.upper() == "BUY" and self.fail_buy_with_503:
            raise RuntimeError("HTTP 503 Service Unavailable (simulated Alpaca outage)")
        self._seq += 1
        oid = f"CH-{self._seq}"
        px = self._quotes[symbol].price
        if side.upper() == "BUY":
            self._cash -= qty * px
            self._positions[symbol] = BrokerPosition(symbol, qty, px, px, qty * px, 0.0, 0.0)
        else:
            pos = self._positions.pop(symbol, None)
            if pos:
                self._cash += qty * px
        rec = {
            "order_id": oid, "client_order_id": client_order_id, "symbol": symbol,
            "side": side.upper(), "qty": qty, "filled_qty": qty, "filled_avg_price": px,
            "order_type": "LIMIT", "limit_price": limit_price, "stop_price": None,
            "status": "FILLED", "created_at": "2026-12-17T14:40:00Z",
        }
        self._recent.append(rec)
        res = OrderResult(oid, client_order_id, symbol, side.upper(), qty, "LIMIT", limit_price, None, "FILLED", qty, px)
        self.submitted.append(res)
        return res

    def submit_stop_order(
        self, symbol: str, side: str, qty: int, stop_price: float,
        client_order_id: str, time_in_force: str = "gtc",
    ) -> OrderResult:
        self._seq += 1
        oid = f"CH-STP-{self._seq}"
        rec = {
            "order_id": oid, "client_order_id": client_order_id, "symbol": symbol,
            "side": "SELL", "qty": qty, "filled_qty": 0, "filled_avg_price": None,
            "order_type": "STOP", "limit_price": None, "stop_price": stop_price,
            "status": "NEW", "created_at": "2026-12-17T14:40:05Z",
        }
        self._open_orders.append(rec)
        self._recent.append(rec)
        res = OrderResult(oid, client_order_id, symbol, "SELL", qty, "STOP", None, stop_price, "NEW", 0, None)
        self.submitted.append(res)
        return res

    def submit_moc_order(self, symbol: str, side: str, qty: int, client_order_id: str) -> OrderResult:
        return self.submit_limit_order(symbol, side, qty, self._quotes[symbol].price, client_order_id, "cls")


def _mk_sandbox() -> Path:
    base = ROOT / ".pytest_tmp" / "chaos_drill"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def _write_clean_price_history(path: Path) -> None:
    rows = []
    for dt in ("2026-12-15", "2026-12-16"):
        for tk, px in (("SPY", 600.0), ("UUP", 30.0), ("SHY", 82.0), ("^IRX", 4.2), ("GLD", 240.0), ("TLT", 92.0), ("IEF", 95.0), ("NVDA", 140.0)):
            rows.append({"Date": dt, "Ticker": tk, "Close": px})
    pd.DataFrame(rows).to_csv(path, index=False)


def run_chaos_drill(out_path: Optional[Path] = OUT_JSON) -> Dict[str, object]:
    scenarios: List[Dict[str, object]] = []
    now_open = datetime(2026, 12, 17, 14, 40, tzinfo=timezone.utc)  # 09:40 ET
    now_chop = datetime(2026, 12, 17, 14, 32, tzinfo=timezone.utc)  # 09:32 ET

    # 1. Duplicate Webhook Fire (3s apart) -> Idempotency blocks 2nd submission
    try:
        d = _mk_sandbox()
        pend, pos, out = d / "pend.csv", d / "pos.csv", d / "out.json"
        pd.DataFrame([{"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "NVDA", "side": "BUY", "target_weight": 0.20, "reference_price": 140.0, "status": "PENDING_NEXT_OPEN"}]).to_csv(pend, index=False)
        brk = _ChaosBroker(quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "NVDA": LiveQuote("NVDA", 140.5, 140.0)})
        be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=now_open, settle_wait_sec=0)
        n1 = len(brk.submitted)
        be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=datetime(2026, 12, 17, 14, 40, 3, tzinfo=timezone.utc), settle_wait_sec=0)
        ok = (n1 == 2) and (len(brk.submitted) == n1)  # 1 BUY + 1 GTC STOP, 0 duplicates on 2nd fire
        scenarios.append({"id": "duplicate_webhook_idempotency", "title_zh": "1. 外部触发 3 秒重复脉冲防重单", "passed": ok, "detail": f"首次提交 {n1} 笔（买入+止损），3 秒后二次脉冲提交 0 笔重复单"})
    except Exception as e:
        scenarios.append({"id": "duplicate_webhook_idempotency", "title_zh": "1. 外部触发 3 秒重复脉冲防重单", "passed": False, "detail": str(e)})

    # 2. Unadjusted Split Dirty Jump (+52% single-day jump) -> Kill Switch halts all trading
    try:
        d = _mk_sandbox()
        pend, pos, out, px_csv = d / "pend.csv", d / "pos.csv", d / "out.json", d / "px.csv"
        _write_clean_price_history(px_csv)
        pd.DataFrame([{"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "NVDA", "side": "BUY", "target_weight": 0.20, "reference_price": 140.0, "status": "PENDING_NEXT_OPEN"}]).to_csv(pend, index=False)
        brk = _ChaosBroker(quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "NVDA": LiveQuote("NVDA", 213.0, 140.0)})  # +52.1%
        snap = be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, price_history_csv=px_csv, now_utc=now_open, settle_wait_sec=0)
        ok = bool(snap["kill_switch"]["triggered"]) and len(brk.submitted) == 0
        scenarios.append({"id": "dirty_split_jump_kill_switch", "title_zh": "2. 拆股未复权脏数据 (+52% 跳变) 熔断", "passed": ok, "detail": "Kill Switch 瞬间截获 >45% 异常跳变，中止全部下单（0 笔成交）"})
    except Exception as e:
        scenarios.append({"id": "dirty_split_jump_kill_switch", "title_zh": "2. 拆股未复权脏数据 (+52% 跳变) 熔断", "passed": False, "detail": str(e)})

    # 3. Broker HTTP 503 Outage mid-BUY (after SELL succeeds) -> Raises cleanly without corrupting cash/over-buying
    try:
        d = _mk_sandbox()
        pend, pos, out = d / "pend.csv", d / "pos.csv", d / "out.json"
        pd.DataFrame([
            {"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "OLDX", "side": "SELL", "target_weight": 0.0, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
            {"order_id": "2", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "NVDA", "side": "BUY", "target_weight": 0.25, "reference_price": 140.0, "status": "PENDING_NEXT_OPEN"},
        ]).to_csv(pend, index=False)
        brk = _ChaosBroker(
            cash=30000.0,
            positions={"OLDX": BrokerPosition("OLDX", 100, 100.0, 100.0, 10000.0, 0.0, 0.0)},
            quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "OLDX": LiveQuote("OLDX", 100.0, 100.0), "NVDA": LiveQuote("NVDA", 140.0, 140.0)},
            fail_buy_with_503=True,
        )
        caught_503 = False
        try:
            be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=now_open, settle_wait_sec=0)
        except RuntimeError as ex:
            caught_503 = "503" in str(ex)
        # SELL succeeded safely (funds in cash), BUY aborted cleanly on 503 with zero over-leverage
        ok = caught_503 and len([o for o in brk.submitted if o.side == "SELL"]) == 1 and len([o for o in brk.submitted if o.side == "BUY"]) == 0
        scenarios.append({"id": "network_503_mid_execution", "title_zh": "3. 卖后买前券商 503 断网保护", "passed": ok, "detail": "先卖后买顺序已收回现金，遇 503 立即安全中断，绝无裸杠杆超买"})
    except Exception as e:
        scenarios.append({"id": "network_503_mid_execution", "title_zh": "3. 卖后买前券商 503 断网保护", "passed": False, "detail": str(e)})

    # 4. Partial Fill / Qty Mismatch on GTC Hard Stop -> Auto cancel-old & replace-new (both stock & non-cash ETF)
    try:
        d = _mk_sandbox()
        pend, pos, out = d / "pend.csv", d / "pos.csv", d / "out.json"
        pd.DataFrame([
            {"ticker": "NVDA", "weight_pct": 18.0, "last_price": 140.0, "status": "OPEN"},
            {"ticker": "UUP", "weight_pct": 40.0, "last_price": 30.0, "status": "OPEN"},
        ]).to_csv(pos, index=False)
        brk = _ChaosBroker(
            cash=20000.0,
            positions={
                "NVDA": BrokerPosition("NVDA", 65, 140.0, 140.0, 9100.0, 0.0, 0.0),
                "UUP": BrokerPosition("UUP", 650, 30.0, 30.0, 19500.0, 0.0, 0.0),
            },
            open_orders=[{"order_id": "STALE-NVDA-100", "symbol": "NVDA", "side": "SELL", "order_type": "STOP", "qty": 100, "stop_price": 110.0}],
            quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "NVDA": LiveQuote("NVDA", 140.0, 140.0), "UUP": LiveQuote("UUP", 30.0, 30.0)},
        )
        be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=now_open, settle_wait_sec=0)
        stps = {o.symbol: o for o in brk.submitted if o.order_type == "STOP"}
        ok = ("STALE-NVDA-100" in brk.canceled) and stps["NVDA"].qty == 65 and stps["UUP"].qty == 650 and abs(stps["UUP"].stop_price - 27.0) < 1e-6
        scenarios.append({"id": "partial_fill_stop_qty_reconcile", "title_zh": "4. 部分成交止损股数错配自动撤旧挂新", "passed": ok, "detail": "旧 100 股错配止损单已自动撤销，重挂 NVDA 65 股 (-15%) 与 UUP 650 股 (-10%)"})
    except Exception as e:
        scenarios.append({"id": "partial_fill_stop_qty_reconcile", "title_zh": "4. 部分成交止损股数错配自动撤旧挂新", "passed": False, "detail": str(e)})

    # 5. Macro Shock (SPY -4.2%, VIX 45) -> SELLs run, ALL BUYs blocked
    try:
        d = _mk_sandbox()
        pend, pos, out = d / "pend.csv", d / "pos.csv", d / "out.json"
        pd.DataFrame([
            {"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "OLDX", "side": "SELL", "target_weight": 0.0, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
            {"order_id": "2", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "NVDA", "side": "BUY", "target_weight": 0.20, "reference_price": 140.0, "status": "PENDING_NEXT_OPEN"},
        ]).to_csv(pend, index=False)
        brk = _ChaosBroker(
            cash=30000.0,
            positions={"OLDX": BrokerPosition("OLDX", 100, 100.0, 96.0, 9600.0, -400.0, -0.04)},
            quotes={"SPY": LiveQuote("SPY", 574.8, 600.0), "^VIX": LiveQuote("^VIX", 45.0, 22.0), "OLDX": LiveQuote("OLDX", 96.0, 100.0), "NVDA": LiveQuote("NVDA", 136.0, 140.0)},
        )
        snap = be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=now_open, settle_wait_sec=0)
        ok = bool(snap["guardrails"]["macro_shock_active"]) and [o.symbol for o in brk.submitted] == ["OLDX"]
        scenarios.append({"id": "macro_shock_vix45_spy_crash", "title_zh": "5. 极端恐慌 (SPY -4.2% / VIX 45) 只卖不买", "passed": ok, "detail": "宏观熔断自动放行防御卖出，100% 拦截高危新买单"})
    except Exception as e:
        scenarios.append({"id": "macro_shock_vix45_spy_crash", "title_zh": "5. 极端恐慌 (SPY -4.2% / VIX 45) 只卖不买", "passed": False, "detail": str(e)})

    # 6. Opening-Bell Chop Window (09:32 ET) -> Defers execution cleanly
    try:
        d = _mk_sandbox()
        pend, pos, out = d / "pend.csv", d / "pos.csv", d / "out.json"
        pd.DataFrame([{"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "UUP", "side": "BUY", "target_weight": 0.50, "reference_price": 30.0, "status": "PENDING_NEXT_OPEN"}]).to_csv(pend, index=False)
        brk = _ChaosBroker(quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "UUP": LiveQuote("UUP", 30.0, 30.0)})
        snap = be.run_broker_cycle(brk, pending_csv=pend, positions_csv=pos, output_json=out, now_utc=now_chop, settle_wait_sec=0)
        ok = len(brk.submitted) == 0 and any(a.get("action") == "SKIP_OPEN_VOLATILITY_WINDOW" for a in snap["last_run_actions"])
        scenarios.append({"id": "open_chop_window_deferral", "title_zh": "6. 开盘前 5 分钟高滑点窗口拦截", "passed": ok, "detail": "09:32 ET 自动顺延，避开开盘宽点差高滑点区"})
    except Exception as e:
        scenarios.append({"id": "open_chop_window_deferral", "title_zh": "6. 开盘前 5 分钟高滑点窗口拦截", "passed": False, "detail": str(e)})

    # 7. Equity Drift > 1.5% (CSV $50,000 vs Broker $48,800 = 2.4% drift) -> Kill Switch halts
    try:
        d = _mk_sandbox()
        pend, pos, out, px_csv, meta_p = d / "pend.csv", d / "pos.csv", d / "out.json", d / "px.csv", d / "meta.json"
        _write_clean_price_history(px_csv)
        meta_p.write_text(json.dumps({"equity": 50000.0}), encoding="utf-8")
        pd.DataFrame([{"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-16", "eligible_execution_date": "2026-12-17", "ticker": "UUP", "side": "BUY", "target_weight": 0.50, "reference_price": 30.0, "status": "PENDING_NEXT_OPEN"}]).to_csv(pend, index=False)
        brk = _ChaosBroker(cash=48800.0, quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 17.0, 17.0), "UUP": LiveQuote("UUP", 30.0, 30.0)})
        snap = be.run_broker_cycle(
            brk, pending_csv=pend, positions_csv=pos, output_json=out,
            price_history_csv=px_csv, meta_json=meta_p, now_utc=now_open, settle_wait_sec=0,
            kill_switch_config=KillSwitchConfig(max_equity_drift_pct=0.015),
        )
        ok = bool(snap["kill_switch"]["triggered"]) and len(brk.submitted) == 0
        scenarios.append({"id": "equity_drift_kill_switch", "title_zh": "7. 双账本净值漂移 >1.5% 强制叫停", "passed": ok, "detail": "模拟 2.4% 净值漂移即刻触发账户熔断，阻止错账下单"})
    except Exception as e:
        scenarios.append({"id": "equity_drift_kill_switch", "title_zh": "7. 双账本净值漂移 >1.5% 强制叫停", "passed": False, "detail": str(e)})

    # 8. Live Credential / Live Account / Remote Gateway Physical Lock
    try:
        blk_alpaca = blk_ibkr_u = blk_ibkr_gw = False
        try:
            AlpacaPaperAdapter(api_key="AKLIVEKEY99999", secret_key="sec")
        except RuntimeError as ex:
            blk_alpaca = "SAFETY_BLOCK" in str(ex)
        try:
            IBKRPaperAdapter(account_id="U1234567")
        except RuntimeError as ex:
            blk_ibkr_u = "SAFETY_BLOCK" in str(ex)
        try:
            IBKRPaperAdapter(account_id="DU1234567", gateway_url="https://evil.example.com:5000")
        except RuntimeError as ex:
            blk_ibkr_gw = "SAFETY_BLOCK" in str(ex)
        ok = blk_alpaca and blk_ibkr_u and blk_ibkr_gw
        scenarios.append({"id": "live_account_physical_lock", "title_zh": "8. 实盘密钥 (AK/U账号) 与外网网关三重物理锁", "passed": ok, "detail": "Alpaca AK 实盘密钥、IBKR U 实盘账号及非本地网关全部硬拦截"})
    except Exception as e:
        scenarios.append({"id": "live_account_physical_lock", "title_zh": "8. 实盘密钥 (AK/U账号) 与外网网关三重物理锁", "passed": False, "detail": str(e)})

    passed_n = sum(1 for s in scenarios if s["passed"])
    report = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "passed": passed_n == len(scenarios),
        "passed_count": passed_n,
        "total_count": len(scenarios),
        "scenarios": scenarios,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run 8-scenario pre-live Chaos Engineering Drill")
    ap.add_argument("--no-write", action="store_true", help="Run drill without writing dashboard/data/chaos_drill.json")
    args = ap.parse_args(argv)
    rep = run_chaos_drill(out_path=None if args.no_write else OUT_JSON)
    print(f"=== CHAOS DRILL: {rep['passed_count']}/{rep['total_count']} PASS ===")
    for s in rep["scenarios"]:
        print(f"  [{'PASS' if s['passed'] else 'FAIL'}] {s['title_zh']} — {s['detail']}")
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
