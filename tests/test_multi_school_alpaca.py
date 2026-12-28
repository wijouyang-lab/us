"""Safety & logic tests for physically isolated Multi-Account Alpaca Paper Arena."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from brokers.base import AccountInfo, BrokerAdapter, BrokerPosition, LiveQuote, OrderResult
from scripts import multi_school_alpaca_executor as ms


class _FakePaperBroker(BrokerAdapter):
    broker_name = "alpaca_paper_fake"
    is_paper = True

    def __init__(self, account_id: str, equity: float = 50000.0, market_open: bool = True) -> None:
        self._aid = account_id
        self._eq = equity
        self._cash = equity
        self._open = market_open
        self._pos: Dict[str, BrokerPosition] = {}
        self.submitted: List[Dict[str, Any]] = []

    def is_market_open(self) -> bool:
        return self._open

    def get_account(self) -> AccountInfo:
        return AccountInfo(
            broker=self.broker_name, is_paper=True, account_id=self._aid, status="ACTIVE",
            equity=self._eq, cash=self._cash, buying_power=self._cash, portfolio_value=self._eq, trading_blocked=False,
        )

    def get_positions(self) -> Dict[str, BrokerPosition]:
        return dict(self._pos)

    def get_open_orders(self) -> List[Dict[str, object]]:
        return []

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        return []

    def get_quote(self, symbol: str) -> LiveQuote:
        return LiveQuote(symbol=symbol, price=100.0, prev_close=100.0, bid=99.95, ask=100.05, source="fake")

    def cancel_order(self, order_id: str) -> None:
        return None

    def submit_limit_order(self, symbol: str, side: str, qty: int, limit_price: float, client_order_id: str, time_in_force: str = "day") -> OrderResult:
        self.submitted.append({"type": "LIMIT", "side": side, "symbol": symbol, "qty": qty, "limit_price": limit_price})
        if side.lower() == "buy":
            self._cash -= qty * limit_price
            self._pos[symbol] = BrokerPosition(symbol=symbol, qty=qty, avg_entry_price=limit_price, current_price=limit_price, market_value=qty * limit_price, unrealized_pl=0.0, unrealized_plpc=0.0)
        return OrderResult(order_id="oid1", client_order_id=client_order_id, symbol=symbol, side=side.upper(), qty=qty, order_type="LIMIT", limit_price=limit_price, stop_price=None, status="FILLED", filled_qty=qty, filled_avg_price=limit_price)

    def submit_stop_order(self, symbol: str, side: str, qty: int, stop_price: float, client_order_id: str, time_in_force: str = "gtc") -> OrderResult:
        self.submitted.append({"type": "STOP", "side": side, "symbol": symbol, "qty": qty, "stop_price": stop_price})
        return OrderResult(order_id="stp1", client_order_id=client_order_id, symbol=symbol, side="SELL", qty=qty, order_type="STOP", limit_price=None, stop_price=stop_price, status="NEW", filled_qty=0, filled_avg_price=None)


def test_collision_guard_blocks_account1_key(tmp_path: Path) -> None:
    tgt = tmp_path / "t.json"
    tgt.write_text(json.dumps({"asof_date": "2026-12-24", "top15_holdings": [{"ticker": "NVDA", "weight_pct": 10.0, "close_usd": 100.0}]}), encoding="utf-8")
    spec = {**ms.SUBACCOUNT_SPECS[0], "target_file": tgt}
    fake = _FakePaperBroker("PA3FUT9ER")
    res = ms.run_subaccount(spec, "execute", "2026-12-28", {}, {"PA3FUT9ER"}, adapter_override=fake)
    assert res["status"] == "SAFETY_COLLISION_BLOCKED"
    assert len(fake.submitted) == 0


def test_initial_build_and_cadence_hold(tmp_path: Path) -> None:
    tgt = tmp_path / "t.json"
    tgt.write_text(json.dumps({
        "asof_date": "2026-12-24",
        "top15_holdings": [
            {"ticker": "AAPL", "weight_pct": 20.0, "close_usd": 100.0},
            {"ticker": "MSFT", "weight_pct": 20.0, "close_usd": 100.0},
        ],
    }), encoding="utf-8")
    spec = {**ms.SUBACCOUNT_SPECS[0], "target_file": tgt}
    fake = _FakePaperBroker("PA3ACCT2TEST", equity=50000.0)
    state: Dict[str, Any] = {}
    res1 = ms.run_subaccount(spec, "execute", "2026-12-28", state, {"PA3FUT9ER"}, adapter_override=fake)
    assert res1["status"] == "CONNECTED_LIVE"
    assert res1["positions_count"] == 2
    assert any(o["type"] == "STOP" and abs(o["stop_price"] - 85.26) <= 0.02 for o in fake.submitted)

    # 3 days later -> should HOLD within 25-day cadence without churning buys
    buys_before = sum(1 for o in fake.submitted if o["side"] == "buy")
    res2 = ms.run_subaccount(spec, "execute", "2026-12-31", state, {"PA3FUT9ER"}, adapter_override=fake)
    assert "HOLDING_WINDOW" in res2["rebal_reason"]
    assert sum(1 for o in fake.submitted if o["side"] == "buy") == buys_before


def test_missing_secrets_returns_graceful_awaiting_status(monkeypatch) -> None:
    for k in ms.SUBACCOUNT_SPECS[0]["key_envs"] + ms.SUBACCOUNT_SPECS[0]["sec_envs"]:
        monkeypatch.delenv(k, raising=False)
    res = ms.run_subaccount(ms.SUBACCOUNT_SPECS[0], "sync_only", "2026-12-28", {}, {"PA3FUT9ER"})
    assert res["status"] == "AWAITING_SECRETS"
