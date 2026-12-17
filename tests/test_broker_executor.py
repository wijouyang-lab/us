"""Unit tests for pluggable broker adapter, Alpaca Paper physical locks, and 4 institutional guardrails."""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import pandas as pd
import pytest

import broker_executor as be
from brokers.alpaca_paper import PAPER_TRADING_BASE_URL, AlpacaPaperAdapter
from brokers.base import AccountInfo, BrokerAdapter, BrokerPosition, LiveQuote, OrderResult

ROOT = Path(__file__).resolve().parents[1]


class FakePaperBroker(BrokerAdapter):
    """Deterministic offline broker double for verifying broker-agnostic execution & guardrails."""

    broker_name = "fake_paper"
    is_paper = True

    def __init__(
        self,
        cash: float = 50000.0,
        positions: Dict[str, BrokerPosition] | None = None,
        quotes: Dict[str, LiveQuote] | None = None,
        market_open: bool = True,
        open_orders: List[Dict[str, object]] | None = None,
    ):
        self.cash = float(cash)
        self.positions: Dict[str, BrokerPosition] = dict(positions or {})
        self.quotes: Dict[str, LiveQuote] = dict(quotes or {})
        self._market_open = market_open
        self.open_orders: List[Dict[str, object]] = list(open_orders or [])
        self.recent_orders: List[Dict[str, object]] = []
        self.submitted: List[OrderResult] = []
        self.canceled: List[str] = []
        self._seq = 0

    def is_market_open(self) -> bool:
        return self._market_open

    def get_account(self) -> AccountInfo:
        mv = sum(p.market_value for p in self.positions.values())
        eq = self.cash + mv
        return AccountInfo(
            broker=self.broker_name,
            is_paper=self.is_paper,
            account_id="PA-TEST-001",
            status="ACTIVE",
            equity=eq,
            cash=self.cash,
            buying_power=self.cash,
            portfolio_value=eq,
        )

    def get_positions(self) -> Dict[str, BrokerPosition]:
        return dict(self.positions)

    def get_open_orders(self) -> List[Dict[str, object]]:
        return list(self.open_orders)

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        return list(self.recent_orders[:limit])

    def get_quote(self, symbol: str) -> LiveQuote:
        sym = symbol.upper()
        if sym not in self.quotes:
            raise RuntimeError(f"No mock quote for {sym}")
        return self.quotes[sym]

    def cancel_order(self, order_id: str) -> None:
        self.canceled.append(order_id)
        self.open_orders = [o for o in self.open_orders if o.get("order_id") != order_id]

    def submit_limit_order(
        self, symbol: str, side: str, qty: int, limit_price: float, client_order_id: str, time_in_force: str = "day"
    ) -> OrderResult:
        self._seq += 1
        oid = f"ORD-{self._seq}"
        sym = symbol.upper()
        side_u = side.upper()
        px = self.quotes[sym].price
        if side_u == "SELL":
            p = self.positions.pop(sym)
            rem = p.qty - qty
            self.cash += qty * px
            if rem > 0:
                self.positions[sym] = BrokerPosition(
                    symbol=sym, qty=rem, avg_entry_price=p.avg_entry_price,
                    current_price=px, market_value=rem * px, unrealized_pl=0.0, unrealized_plpc=0.0,
                )
        else:
            self.cash -= qty * px
            self.positions[sym] = BrokerPosition(
                symbol=sym, qty=qty, avg_entry_price=px,
                current_price=px, market_value=qty * px, unrealized_pl=0.0, unrealized_plpc=0.0,
            )
        res = OrderResult(
            order_id=oid, client_order_id=client_order_id, symbol=sym, side=side_u,
            qty=qty, order_type="LIMIT", limit_price=limit_price, stop_price=None,
            status="FILLED", filled_qty=qty, filled_avg_price=px,
        )
        self.submitted.append(res)
        self.recent_orders.insert(0, {
            "order_id": oid, "client_order_id": client_order_id, "created_at": "2026-12-10T14:40:00Z",
            "symbol": sym, "side": side_u, "qty": qty, "filled_qty": qty, "filled_avg_price": px,
            "order_type": "LIMIT", "limit_price": limit_price, "stop_price": None, "status": "FILLED",
        })
        return res

    def submit_stop_order(
        self, symbol: str, side: str, qty: int, stop_price: float, client_order_id: str, time_in_force: str = "gtc"
    ) -> OrderResult:
        self._seq += 1
        oid = f"STP-{self._seq}"
        res = OrderResult(
            order_id=oid, client_order_id=client_order_id, symbol=symbol.upper(), side="SELL",
            qty=qty, order_type="STOP", limit_price=None, stop_price=stop_price, status="NEW",
        )
        self.submitted.append(res)
        rec = {
            "order_id": oid, "client_order_id": client_order_id, "created_at": "2026-12-10T14:40:05Z",
            "symbol": symbol.upper(), "side": "SELL", "qty": qty, "filled_qty": 0, "filled_avg_price": None,
            "order_type": "STOP", "limit_price": None, "stop_price": stop_price, "status": "NEW",
        }
        self.open_orders.append(rec)
        self.recent_orders.insert(0, rec)
        return res


def _mk_tmp() -> Path:
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def test_alpaca_paper_adapter_enforces_triple_physical_paper_lock():
    # Live keys ('AK...') must be rejected immediately
    with pytest.raises(RuntimeError, match="SAFETY_BLOCK"):
        AlpacaPaperAdapter(api_key="AKLIVEKEY12345", secret_key="secret")

    # Empty keys rejected
    with pytest.raises(ValueError, match="Missing"):
        AlpacaPaperAdapter(api_key="", secret_key="secret")

    # Paper key ('PK...') accepted and hardcoded to paper-api.alpaca.markets
    adp = AlpacaPaperAdapter(api_key="PKTESTKEY12345", secret_key="secret")
    assert adp.is_paper is True
    assert adp._trading_url == PAPER_TRADING_BASE_URL == "https://paper-api.alpaca.markets"

    # Executor rejects any non-paper adapter
    fake_live = FakePaperBroker()
    fake_live.is_paper = False
    with pytest.raises(RuntimeError, match="SAFETY_BLOCK"):
        be.run_broker_cycle(fake_live, settle_wait_sec=0)


def test_guardrails_block_gap_up_and_gap_down_and_attach_tiered_stops():
    d = _mk_tmp()
    pend = d / "pending.csv"
    pos = d / "pos.csv"
    out = d / "broker_paper.json"
    pd.DataFrame([
        {"order_id": "1", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "OKSTK", "side": "BUY", "target_weight": 0.10, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
        {"order_id": "2", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "GAPUP", "side": "BUY", "target_weight": 0.10, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
        {"order_id": "3", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "CRASH", "side": "BUY", "target_weight": 0.10, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
        {"order_id": "4", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "UUP", "side": "BUY", "target_weight": 0.45, "reference_price": 30.0, "status": "PENDING_NEXT_OPEN"},
        {"order_id": "5", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "SHY", "side": "BUY", "target_weight": 0.30, "reference_price": 82.0, "status": "PENDING_NEXT_OPEN"},
    ]).to_csv(pend, index=False)

    broker = FakePaperBroker(
        cash=50000.0,
        quotes={
            "SPY": LiveQuote("SPY", 725.0, 724.0),
            "^VIX": LiveQuote("^VIX", 18.5, 19.0),
            "OKSTK": LiveQuote("OKSTK", 101.0, 100.0),   # +1.0% -> ALLOWED (-15% stock GTC stop)
            "GAPUP": LiveQuote("GAPUP", 105.0, 100.0),   # +5.0% -> BLOCKED (> +3%)
            "CRASH": LiveQuote("CRASH", 91.0, 100.0),    # -9.0% -> BLOCKED (< -7%)
            "UUP": LiveQuote("UUP", 30.10, 30.0),        # +0.3% -> ALLOWED (-10% ETF black-swan GTC stop)
            "SHY": LiveQuote("SHY", 82.00, 82.0),        #  0.0% -> ALLOWED (cash-proxy short-Treasury EXEMPT)
        },
    )

    snap = be.run_broker_cycle(
        broker, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 10, 14, 40, tzinfo=timezone.utc), settle_wait_sec=0,
    )

    buys = [o for o in broker.submitted if o.side == "BUY"]
    stops = {o.symbol: o for o in broker.submitted if o.order_type == "STOP"}
    assert {o.symbol for o in buys} == {"OKSTK", "UUP", "SHY"}
    assert all(o.order_type == "LIMIT" and isinstance(o.qty, int) for o in buys)
    # Tiered crash stops: stock OKSTK gets -15%, non-cash ETF UUP gets -10%, cash-proxy SHY is exempt!
    assert set(stops.keys()) == {"OKSTK", "UUP"}
    assert abs(stops["OKSTK"].stop_price - round(101.0 * 0.85, 2)) < 1e-6
    assert abs(stops["UUP"].stop_price - round(30.10 * 0.90, 2)) < 1e-6
    assert snap["guardrails"]["etf_catastrophic_stop_pct"] == -10.0

    blocked = {a["symbol"]: a["detail"] for a in snap["last_run_actions"] if a["status"] == "BLOCKED_GUARDRAIL"}
    assert "GAP_UP_COLLAR" in blocked["GAPUP"]
    assert "GAP_DOWN_BLACKSWAN" in blocked["CRASH"]

    # Idempotency check: re-running same day must submit ZERO additional orders
    n_before = len(broker.submitted)
    be.run_broker_cycle(
        broker, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 10, 14, 45, tzinfo=timezone.utc), settle_wait_sec=0,
    )
    assert len(broker.submitted) == n_before


def test_macro_shock_pauses_buys_but_still_executes_sells_and_cancels_old_stops():
    d = _mk_tmp()
    pend = d / "pending.csv"
    pos = d / "pos.csv"
    out = d / "broker_paper.json"
    pd.DataFrame([
        {"order_id": "1", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "OLDSTK", "side": "SELL", "target_weight": 0.0, "reference_price": 100.0, "status": "PENDING_NEXT_OPEN"},
        {"order_id": "2", "strategy_id": "X15_APEX", "signal_date": "2026-12-09", "eligible_execution_date": "2026-12-10", "ticker": "NEWSTK", "side": "BUY", "target_weight": 0.20, "reference_price": 50.0, "status": "PENDING_NEXT_OPEN"},
    ]).to_csv(pend, index=False)

    broker = FakePaperBroker(
        cash=20000.0,
        positions={"OLDSTK": BrokerPosition("OLDSTK", 100, 100.0, 95.0, 9500.0, -500.0, -0.05)},
        open_orders=[{"order_id": "OLD-STP-1", "symbol": "OLDSTK", "side": "SELL", "order_type": "STOP"}],
        quotes={
            "SPY": LiveQuote("SPY", 695.0, 725.0),  # -4.14% -> MACRO SHOCK!
            "^VIX": LiveQuote("^VIX", 38.0, 22.0),
            "OLDSTK": LiveQuote("OLDSTK", 95.0, 100.0),
            "NEWSTK": LiveQuote("NEWSTK", 50.0, 50.0),
        },
    )

    snap = be.run_broker_cycle(
        broker, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 10, 14, 40, tzinfo=timezone.utc), settle_wait_sec=0,
    )
    assert snap["guardrails"]["macro_shock_active"] is True
    assert "OLD-STP-1" in broker.canceled
    assert [o.symbol for o in broker.submitted] == ["OLDSTK"]
    assert broker.submitted[0].side == "SELL"
    assert any(a.get("status") == "BLOCKED_MACRO_SHOCK" and a.get("symbol") == "NEWSTK" for a in snap["last_run_actions"])


def test_alpaca_paper_workflow_contract_and_isolation():
    wf = (ROOT / ".github" / "workflows" / "alpaca-paper.yml").read_text(encoding="utf-8")
    assert "ALPACA_PAPER_API_KEY" in wf
    assert "ALPACA_PAPER_SECRET_KEY" in wf
    assert "python broker_executor.py --broker alpaca_paper" in wf
    assert "dashboard/data/broker_paper.json" in wf
    assert "mom_stop12_5_pending_orders.csv" not in wf
    assert "brokerPaperWrap" in (ROOT / "index.html").read_text(encoding="utf-8")
    assert "broker_paper.json" in (ROOT / "dashboard" / "mom_stop12_5.js").read_text(encoding="utf-8")
