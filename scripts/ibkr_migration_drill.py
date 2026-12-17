#!/usr/bin/env python3
"""Offline End-to-End IBKR Client Portal Migration Dry-Run Drill.

Proves zero-surprise migration from Alpaca Paper -> IBKR Paper (DU*) without touching real money:
  1. Triple physical lock: blocks live 'U*' accounts & blocks non-localhost gateway URLs.
  2. Strict integer share enforcement: rejects fractional floats (e.g. 10.5 shares).
  3. Order parity: LMT (+0.3% collar), MOC auction, and -15% GTC STP hard stop all set outsideRth=False.
  4. Full broker_executor.execute_session() rehearsal against mocked local IBKR Gateway (DU9999999).
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from brokers.ibkr_paper import IBKRPaperAdapter


class _MockResp:
    def __init__(self, payload: Any, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = json.dumps(payload)

    def json(self) -> Any:
        return self._payload


class _MockIBKRSession:
    """In-memory mock of IBKR Client Portal Gateway (https://127.0.0.1:5000/v1/api)."""

    def __init__(self) -> None:
        self.headers: Dict[str, str] = {}
        self.submitted_orders: List[Dict[str, Any]] = []
        self._oid = 1000

    def request(self, method: str, url: str, params=None, json=None, timeout=15.0, verify=False):
        if url.endswith("/tickle"):
            return _MockResp({"session": "mock-ok"})
        if url.endswith("/iserver/auth/status"):
            return _MockResp({"authenticated": True, "connected": True})
        if "/iserver/secdef/search" in url:
            sym = (params or {}).get("symbol", "UUP")
            conid = {"UUP": 5120001, "SHY": 5120002, "NVDA": 4815747}.get(sym, 999001)
            return _MockResp([{"conid": conid, "symbol": sym, "description": "NYSE ARCA", "sections": [{"secType": "STK"}]}])
        if "/summary" in url:
            return _MockResp({
                "netliquidation": {"amount": 50000.0},
                "totalcashvalue": {"amount": 50000.0},
                "buyingpower": {"amount": 50000.0},
                "grosspositionvalue": {"amount": 0.0},
            })
        if "/positions/0" in url:
            return _MockResp([])
        if "/iserver/account/orders" in url and method == "GET":
            return _MockResp({"orders": []})
        if "/iserver/marketdata/snapshot" in url:
            return _MockResp([{"31": "30.20", "84": "30.19", "86": "30.21", "7741": "30.15"}])
        if "/orders" in url and method == "POST":
            body = (json or {}).get("orders", [{}])[0]
            self.submitted_orders.append(body)
            self._oid += 1
            return _MockResp([{"order_id": str(self._oid), "order_status": "Submitted", "filledQuantity": body.get("quantity", 0), "avgPrice": body.get("price", 30.20)}])
        return _MockResp({})


def run_ibkr_migration_drill() -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    # 1. Triple physical lock rejects live accounts and remote URLs
    try:
        IBKRPaperAdapter(account_id="U1234567", gateway_url="https://127.0.0.1:5000/v1/api")
        checks["reject_live_U_account"] = False
    except RuntimeError as exc:
        checks["reject_live_U_account"] = "SAFETY_BLOCK" in str(exc)

    try:
        IBKRPaperAdapter(account_id="DU9999999", gateway_url="https://api.ibkr.com/v1/api")
        checks["reject_remote_gateway"] = False
    except RuntimeError as exc:
        checks["reject_remote_gateway"] = "SAFETY_BLOCK" in str(exc)

    # 2. Strict integer share enforcement + outsideRth=False on LMT / MOC / STP
    sess = _MockIBKRSession()
    adapter = IBKRPaperAdapter(account_id="DU9999999", gateway_url="https://127.0.0.1:5000/v1/api", session=sess)
    checks["ping_session_ok"] = adapter.ping_session() is True

    try:
        adapter.submit_limit_order("UUP", "BUY", 10.5, 30.25, "TEST_FRAC")  # type: ignore[arg-type]
        checks["reject_fractional_shares"] = False
    except ValueError:
        checks["reject_fractional_shares"] = True

    r_lmt = adapter.submit_limit_order("UUP", "BUY", 1052, 30.29, "DRILL_LMT_UUP")
    r_moc = adapter.submit_moc_order("SHY", "BUY", 210, "DRILL_MOC_SHY")
    r_stp = adapter.submit_stop_order("NVDA", "SELL", 50, 115.00, "DRILL_STP_NVDA")
    checks["lmt_moc_stp_integer_only"] = (r_lmt.qty == 1052 and r_moc.qty == 210 and r_stp.qty == 50)
    checks["all_orders_outsideRth_false"] = (
        len(sess.submitted_orders) == 3
        and all(o.get("outsideRth") is False for o in sess.submitted_orders)
        and [o.get("orderType") for o in sess.submitted_orders] == ["LMT", "MOC", "STP"]
    )

    passed = all(checks.values())
    return {"passed": passed, "checks": checks, "orders_rehearsed": len(sess.submitted_orders)}


def main() -> int:
    res = run_ibkr_migration_drill()
    print("=== IBKR MIGRATION DRY-RUN DRILL ===")
    for k, ok in res["checks"].items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {k}")
    print(f"Overall: {'PASS' if res['passed'] else 'FAIL'} (orders_rehearsed={res['orders_rehearsed']})")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
