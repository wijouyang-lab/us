"""Offline unit & integration tests for brokers/ibkr_paper.py (IBKR Client Portal Gateway Paper Adapter)."""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

import broker_executor as be
from brokers import IBKRPaperAdapter


class _MockResp:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload) if payload is not None else ""

    def json(self):
        return self._payload


class _FakeIBKRSession:
    """In-memory mock of IBKR Client Portal Web API v1 for 100% offline deterministic tests."""

    def __init__(self, *, spy_px: float = 595.0, spy_prev: float = 600.0, aapl_px: float = 200.0, shy_px: float = 82.0, require_confirm: bool = True):
        self.headers = {}
        self.spy_px = spy_px
        self.spy_prev = spy_prev
        self.aapl_px = aapl_px
        self.shy_px = shy_px
        self.require_confirm = require_confirm
        self.positions = [
            {"ticker": "OLDX", "position": 100, "avgCost": 50.0, "mktPrice": 52.0, "mktValue": 5200.0, "unrealizedPnl": 200.0}
        ]
        self.open_orders = []
        self.submitted_orders = []
        self.confirmed_replies = []
        self.canceled_ids = []
        self.secdef_calls = 0
        self._pending_replies = {}
        self._next_oid = 9001

    def request(self, method: str, url: str, params=None, json=None, timeout=15.0, verify=False):
        params = params or {}
        if url.endswith("/iserver/auth/status"):
            return _MockResp(200, {"authenticated": True, "connected": True})

        if "/portfolio/" in url and url.endswith("/summary"):
            return _MockResp(200, {
                "netliquidation": {"amount": 50000.0, "currency": "USD"},
                "totalcashvalue": {"amount": 44800.0, "currency": "USD"},
                "buyingpower": {"amount": 44800.0, "currency": "USD"},
                "grosspositionvalue": {"amount": 5200.0, "currency": "USD"},
            })

        if "/portfolio/" in url and url.endswith("/positions/0"):
            return _MockResp(200, self.positions)

        if url.endswith("/iserver/account/orders") and method == "GET":
            return _MockResp(200, {"orders": self.open_orders})

        if url.endswith("/iserver/secdef/search"):
            self.secdef_calls += 1
            sym = str(params.get("symbol", "")).upper()
            conids = {"SPY": 756733, "AAPL": 265598, "SHY": 15547841, "OLDX": 111111, "GAPUP": 222222, "CRASH": 333333}
            return _MockResp(200, [{"conid": conids.get(sym, 999999), "symbol": sym, "description": "NASDAQ", "sections": [{"secType": "STK"}]}])

        if url.endswith("/iserver/marketdata/snapshot"):
            cid = str(params.get("conids", ""))
            snap_map = {
                "756733": {"31": f"C{self.spy_px:.2f}", "84": f"{self.spy_px - 0.02:.2f}", "86": f"{self.spy_px + 0.02:.2f}", "7741": f"{self.spy_prev:.2f}"},
                "265598": {"31": f"{self.aapl_px:.2f}", "84": f"{self.aapl_px - 0.05:.2f}", "86": f"{self.aapl_px + 0.05:.2f}", "7741": "200.00"},
                "15547841": {"31": f"H{self.shy_px:.2f}", "84": f"{self.shy_px - 0.01:.2f}", "86": f"{self.shy_px + 0.01:.2f}", "7741": "82.00"},
                "111111": {"31": "52.00", "7741": "51.50"},
                "222222": {"31": "106.00", "7741": "100.00"},
                "333333": {"31": "90.00", "7741": "100.00"},
            }
            return _MockResp(200, [snap_map.get(cid, {"31": "100.00", "7741": "100.00"})])

        if "/order/" in url and method == "DELETE":
            oid = url.rsplit("/", 1)[-1]
            self.canceled_ids.append(oid)
            return _MockResp(200, {"order_id": oid, "msg": "Order canceled"})

        if "/orders" in url and method == "POST":
            order_body = (json or {}).get("orders", [{}])[0]
            self.submitted_orders.append(order_body)
            if self.require_confirm:
                rid = f"reply-{self._next_oid}"
                self._pending_replies[rid] = order_body
                return _MockResp(200, [{"id": rid, "message": ["Confirm precautionary price check?"]}])
            oid = str(self._next_oid)
            self._next_oid += 1
            return _MockResp(200, [{"order_id": oid, "order_status": "Submitted"}])

        if "/iserver/reply/" in url and method == "POST":
            rid = url.rsplit("/", 1)[-1]
            assert (json or {}).get("confirmed") is True
            self.confirmed_replies.append(rid)
            oid = str(self._next_oid)
            self._next_oid += 1
            return _MockResp(200, [{"order_id": oid, "order_status": "Submitted"}])

        return _MockResp(404, {"error": f"Unhandled {method} {url}"})


def test_ibkr_triple_physical_paper_lock():
    """Refuse live IBKR accounts (U/F/I) and refuse non-localhost gateway URLs immediately."""
    for bad_acct in ("U1234567", "F998877", "I554433", "PAPER123"):
        with pytest.raises(RuntimeError, match="SAFETY_BLOCK"):
            IBKRPaperAdapter(account_id=bad_acct, session=_FakeIBKRSession())

    with pytest.raises(ValueError, match="Missing IBKR_PAPER_ACCOUNT_ID"):
        IBKRPaperAdapter(account_id="", session=_FakeIBKRSession())

    for bad_url in ("https://api.ibkr.com/v1/api", "https://evil.example:5000/v1/api", "ftp://127.0.0.1:5000"):
        with pytest.raises(RuntimeError, match="SAFETY_BLOCK"):
            IBKRPaperAdapter(account_id="DU1234567", gateway_url=bad_url, session=_FakeIBKRSession())

    # Valid DU paper account + localhost passes
    ok = IBKRPaperAdapter(account_id="du7654321", gateway_url="https://localhost:5000/v1/api", session=_FakeIBKRSession())
    assert ok.is_paper is True
    assert ok.broker_name == "ibkr_paper"


def test_ibkr_adapter_primitives_conid_cache_and_reply_confirm():
    """Verify account/positions/quotes (with C/H prefix parsing), conid caching, and precautionary reply loop."""
    sess = _FakeIBKRSession(require_confirm=True)
    ad = IBKRPaperAdapter(account_id="DU999111", session=sess)

    # Regular US hours (Wed 10:00 ET = 15:00 UTC in winter) -> open; weekend -> closed
    assert ad.is_market_open(now_utc=datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)) is True
    assert ad.is_market_open(now_utc=datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)) is False

    acct = ad.get_account()
    assert acct.account_id == "DU999111"
    assert acct.equity == 50000.0
    assert acct.cash == 44800.0

    pos = ad.get_positions()
    assert "OLDX" in pos and pos["OLDX"].qty == 100 and pos["OLDX"].avg_entry_price == 50.0

    # Parse IBKR 'C595.00' and 'H82.00' quote strings + verify conid cache avoids duplicate lookup
    q1 = ad.get_quote("SPY")
    q2 = ad.get_quote("SPY")
    assert q1.price == 595.0 and q1.prev_close == 600.0 and q1.source == "ibkr_cpapi"
    assert q2.price == 595.0
    assert sess.secdef_calls == 1

    # Limit order auto-confirms /iserver/reply/{id} and rejects non-positive integer qty
    res = ad.submit_limit_order("SHY", "BUY", 100, 82.25, "X15_TEST_BUY_SHY_100")
    assert res.order_type == "LIMIT" and res.qty == 100 and res.limit_price == 82.25
    assert len(sess.confirmed_replies) == 1

    stp = ad.submit_stop_order("AAPL", "SELL", 20, 170.0, "X15_TEST_STP_AAPL_20")
    assert stp.order_type == "STOP" and stp.stop_price == 170.0 and stp.qty == 20
    assert len(sess.confirmed_replies) == 2

    with pytest.raises(ValueError):
        ad.submit_limit_order("SHY", "BUY", 0, 82.0, "BAD")


def test_broker_executor_full_cycle_with_ibkr_adapter(monkeypatch):
    """Verify broker_executor.py runs all 4 guardrails seamlessly on IBKRPaperAdapter with zero strategy edits."""
    sess = _FakeIBKRSession(spy_px=595.0, spy_prev=600.0, aapl_px=200.0, shy_px=82.0, require_confirm=True)
    ad = IBKRPaperAdapter(account_id="DU999111", session=sess)
    # Keep market open deterministically + deterministic VIX=18.0
    monkeypatch.setattr(ad, "is_market_open", lambda: True)
    orig_get_quote = ad.get_quote
    monkeypatch.setattr(
        ad,
        "get_quote",
        lambda sym: be.LiveQuote("^VIX", 18.0, 17.5, source="mock") if sym == "^VIX" else orig_get_quote(sym),
    )

    tmp = Path(tempfile.mkdtemp(dir=be.ROOT / ".pytest_tmp"))
    pos_csv = tmp / "pos.csv"
    pend_csv = tmp / "pend.csv"
    out_json = tmp / "ibkr_paper.json"
    pd.DataFrame(columns=["ticker", "status", "weight_pct", "last_price"]).to_csv(pos_csv, index=False)
    pd.DataFrame([
        {"strategy_id": "X15_APEX", "status": "PENDING_NEXT_OPEN", "eligible_execution_date": "2026-12-10", "ticker": "AAPL", "side": "BUY", "target_weight": 0.10, "reference_price": 200.0},
        {"strategy_id": "X15_APEX", "status": "PENDING_NEXT_OPEN", "eligible_execution_date": "2026-12-10", "ticker": "SHY", "side": "BUY", "target_weight": 0.40, "reference_price": 82.0},
        {"strategy_id": "X15_APEX", "status": "PENDING_NEXT_OPEN", "eligible_execution_date": "2026-12-10", "ticker": "GAPUP", "side": "BUY", "target_weight": 0.10, "reference_price": 100.0},
        {"strategy_id": "X15_APEX", "status": "PENDING_NEXT_OPEN", "eligible_execution_date": "2026-12-10", "ticker": "CRASH", "side": "BUY", "target_weight": 0.10, "reference_price": 100.0},
    ]).to_csv(pend_csv, index=False)

    snap = be.run_broker_cycle(
        ad,
        sync_only=False,
        pending_csv=pend_csv,
        positions_csv=pos_csv,
        output_json=out_json,
        now_utc=datetime(2026, 12, 10, 14, 40, tzinfo=timezone.utc),
    )
    assert snap["broker"] == "ibkr_paper"
    assert snap["is_paper"] is True
    assert snap["account"]["account_id"] == "DU999111"
    assert out_json.exists()

    # Verify SELL-before-BUY (OLDX sold first), GAPUP blocked (+6% > +3%), CRASH blocked (-10% < -7%), AAPL & SHY submitted!
    actions = snap["last_run_actions"]
    by_sym_side = {(a.get("symbol"), a.get("side")): a for a in actions}
    assert by_sym_side[("OLDX", "SELL")]["status"] == "SUBMITTED"
    assert by_sym_side[("AAPL", "BUY")]["status"] == "SUBMITTED"
    assert by_sym_side[("SHY", "BUY")]["status"] == "SUBMITTED"
    assert by_sym_side[("GAPUP", "BUY")]["status"] == "BLOCKED_GUARDRAIL"
    assert "GAP_UP" in by_sym_side[("GAPUP", "BUY")]["detail"]
    assert by_sym_side[("CRASH", "BUY")]["status"] == "BLOCKED_GUARDRAIL"
    assert "GAP_DOWN" in by_sym_side[("CRASH", "BUY")]["detail"]
    # First submitted IBKR order MUST be the SELL of OLDX
    assert sess.submitted_orders[0]["side"] == "SELL"
    assert sess.submitted_orders[0]["orderType"] == "LMT"
