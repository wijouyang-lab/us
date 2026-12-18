"""Unit tests for Phase 27: Partial-Fill Order Chase State Machine & AST Lookahead Quant Guard."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import broker_executor as be
from brokers.base import AccountInfo, BrokerAdapter, BrokerPosition, LiveQuote, OrderResult
from scripts.quant_guard_auditor import run_quant_guard_audit, scan_file_ast_lookahead


class _ChaseMockAdapter(BrokerAdapter):
    broker_name = "mock_chase_paper"
    is_paper = True

    def __init__(self, open_orders_seq: List[List[Dict[str, object]]], quotes: Dict[str, LiveQuote]):
        self._open_seq = list(open_orders_seq)
        self._quotes = quotes
        self.canceled: List[str] = []
        self.submitted: List[OrderResult] = []
        self._oid = 100

    def is_market_open(self) -> bool:
        return True

    def get_account(self) -> AccountInfo:
        return AccountInfo(self.broker_name, True, "MOCK", "ACTIVE", 50000.0, 20000.0, 20000.0, 50000.0)

    def get_positions(self) -> Dict[str, BrokerPosition]:
        return {}

    def get_open_orders(self) -> List[Dict[str, object]]:
        if self._open_seq:
            return self._open_seq.pop(0)
        return []

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        return []

    def get_quote(self, symbol: str) -> LiveQuote:
        return self._quotes[symbol]

    def cancel_order(self, order_id: str) -> None:
        self.canceled.append(order_id)

    def submit_limit_order(
        self, symbol: str, side: str, qty: int, limit_price: float, client_order_id: str, time_in_force: str = "day"
    ) -> OrderResult:
        self._oid += 1
        res = OrderResult(
            order_id=f"ORD-{self._oid}",
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            qty=qty,
            order_type="LIMIT",
            limit_price=limit_price,
            stop_price=None,
            status="NEW",
        )
        self.submitted.append(res)
        return res

    def submit_stop_order(self, symbol, side, qty, stop_price, client_order_id, time_in_force="gtc"):
        raise NotImplementedError


def test_partial_fill_buy_chase_reprices_exact_unfilled_remainder():
    """Partially filled BUY (40/100sh filled) cancels stale order and chases exact 60sh remainder."""
    adapter = _ChaseMockAdapter(
        open_orders_seq=[
            [{
                "order_id": "ORD-1",
                "symbol": "UUP",
                "side": "BUY",
                "qty": 100,
                "filled_qty": 40,
                "order_type": "LIMIT",
                "limit_price": 30.10,
                "status": "PARTIALLY_FILLED",
            }],
            [],  # Filled after round 1
        ],
        quotes={"UUP": LiveQuote("UUP", price=30.25, prev_close=30.00)},
    )
    coids: set = set()
    acts = be.chase_unfilled_limit_orders(
        adapter=adapter,
        tracked_order_ids=["ORD-1"],
        side="BUY",
        today_ny="2026-12-18",
        ref_prices={"UUP": 30.00},
        todays_coids=coids,
        max_rounds=2,
        poll_sec=0.0,
    )
    assert adapter.canceled == ["ORD-1"]
    assert len(adapter.submitted) == 1
    assert adapter.submitted[0].qty == 60
    assert adapter.submitted[0].limit_price == round(30.25 * 1.003, 2)
    assert acts[0]["status"] == "PARTIAL_FILL_CHASED"
    assert acts[0]["filled_qty_before"] == 40


def test_buy_chase_blocks_when_price_breaches_gap_collar():
    """Chase MUST NEVER violate the +3.0% gap-up collar when re-pricing a BUY."""
    adapter = _ChaseMockAdapter(
        open_orders_seq=[
            [{
                "order_id": "ORD-2",
                "symbol": "NVDA",
                "side": "BUY",
                "qty": 50,
                "filled_qty": 0,
                "order_type": "LIMIT",
                "limit_price": 140.40,
                "status": "NEW",
            }],
        ],
        quotes={"NVDA": LiveQuote("NVDA", price=146.00, prev_close=140.00)},  # +4.28% > +3% collar!
    )
    acts = be.chase_unfilled_limit_orders(
        adapter=adapter,
        tracked_order_ids=["ORD-2"],
        side="BUY",
        today_ny="2026-12-18",
        ref_prices={"NVDA": 140.00},
        todays_coids=set(),
        max_rounds=1,
        poll_sec=0.0,
    )
    assert adapter.canceled == []
    assert adapter.submitted == []
    assert acts[0]["status"] == "CHASE_BLOCKED_GUARDRAIL"


def test_ast_lookahead_linter_catches_all_critical_bugs(tmp_path: Path):
    """AST scanner must mechanically catch shift(-1), rolling(center=True), and yf.Ticker().info."""
    bad = tmp_path / "leaky_strategy.py"
    bad.write_text(
        "import yfinance as yf\n"
        "def bad(df):\n"
        "    a = df.shift(-1)\n"
        "    b = df.rolling(20, center=True).mean()\n"
        "    c = yf.Ticker('SPY').info\n"
        "    return a, b, c\n",
        encoding="utf-8",
    )
    findings = scan_file_ast_lookahead(bad, repo=tmp_path)
    rules = {f["rule"] for f in findings}
    assert "NEGATIVE_SHIFT" in rules
    assert "CENTERED_ROLLING" in rules
    assert "YFINANCE_STATIC_INFO" in rules


def test_production_repo_passes_quant_guard_audit():
    """All 9 live strategy/execution modules in the repo must pass AST lookahead audit with 0 criticals."""
    res = run_quant_guard_audit(write_json=False)
    assert res["passed"] is True
    assert res["critical_findings"] == 0
    assert res["ast_scanned_files"] >= 9
    assert res["factor_ic_decay"]["available"] is True
