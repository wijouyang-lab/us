"""Physically paper-locked Interactive Brokers (IBKR) Client Portal Gateway adapter.

SAFETY GUARANTEES (triple physical lock against ever touching real money):
  1. Gateway URL MUST be localhost-only (127.0.0.1 or localhost) — never arbitrary remote hosts.
  2. Account ID MUST start with 'DU' (IBKR Demo / Paper Trading prefix); live 'U'/'F'/'I' accounts
     are rejected immediately with SAFETY_BLOCK.
  3. Integer shares ONLY (int(qty) >= 1) and zero-extra-dependency HTTP via `requests`
     (talks directly to IBKR's official Client Portal Web API Gateway, default https://127.0.0.1:5000/v1/api).
"""
from __future__ import annotations

import math
import os
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests

from brokers.alpaca_paper import _fallback_yfinance_quote, _safe_float
from brokers.base import (
    AccountInfo,
    BrokerAdapter,
    BrokerPosition,
    LiveQuote,
    OrderResult,
)

DEFAULT_GATEWAY_URL = "https://127.0.0.1:5000/v1/api"
NY_TZ = ZoneInfo("America/New_York")
_NUM_RE = re.compile(r"[-+]?\d*\.?\d+")


def _ibkr_num(v, default: Optional[float] = None) -> Optional[float]:
    """Parse IBKR snapshot/summary numeric fields (handles strings like 'C123.45', 'H81.30', or {'amount': 50000})."""
    if v is None:
        return default
    if isinstance(v, dict):
        for k in ("amount", "value", "val"):
            if k in v:
                return _ibkr_num(v[k], default)
        return default
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else default
    s = str(v).strip().replace(",", "")
    if not s:
        return default
    m = _NUM_RE.search(s)
    if not m:
        return default
    return _safe_float(m.group(0), default)


def _validate_localhost_url(url: str) -> str:
    clean = (url or "").strip().rstrip("/")
    parsed = urlparse(clean)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost"):
        raise RuntimeError(
            f"SAFETY_BLOCK: Refusing non-localhost IBKR gateway URL '{url}'. "
            "IBKR Client Portal Gateway must run on 127.0.0.1 or localhost."
        )
    return clean


def _validate_paper_account_id(account_id: str) -> str:
    acct = (account_id or "").strip().upper()
    if not acct:
        raise ValueError("Missing IBKR_PAPER_ACCOUNT_ID")
    # IBKR Paper Trading accounts ALWAYS begin with 'DU' (Live accounts begin with 'U', 'F', or 'I').
    if not acct.startswith("DU"):
        raise RuntimeError(
            f"SAFETY_BLOCK: Refusing non-paper IBKR account '{acct}'! "
            "Only IBKR Paper Trading account IDs starting with 'DU' are allowed."
        )
    return acct


class IBKRPaperAdapter(BrokerAdapter):
    """Thin REST adapter for IBKR Client Portal Gateway (strictly paper-only DU accounts)."""

    broker_name = "ibkr_paper"
    is_paper = True

    def __init__(
        self,
        account_id: Optional[str] = None,
        gateway_url: Optional[str] = None,
        verify_ssl: bool = False,
        timeout: float = 15.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        raw_acct = account_id if account_id is not None else os.environ.get("IBKR_PAPER_ACCOUNT_ID", "")
        raw_url = gateway_url if gateway_url is not None else os.environ.get("IBKR_GATEWAY_URL", DEFAULT_GATEWAY_URL)
        self._account_id = _validate_paper_account_id(raw_acct)
        self._base_url = _validate_localhost_url(raw_url)
        self._verify_ssl = bool(verify_ssl)
        self._timeout = float(timeout)
        self._sess = session or requests.Session()
        self._sess.headers.update({"Accept": "application/json", "Content-Type": "application/json"})
        self._conid_cache: Dict[str, int] = {}

    def _req(self, method: str, path: str, params=None, json_body=None, retries: int = 2):
        url = f"{self._base_url}/{path.lstrip('/')}"
        last_exc: Optional[Exception] = None
        for attempt in range(max(1, int(retries))):
            try:
                resp = self._sess.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    timeout=self._timeout,
                    verify=self._verify_ssl,
                )
                if resp.status_code in (502, 503, 504) and attempt + 1 < retries:
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"IBKR Gateway {method} {path} failed ({resp.status_code}): {resp.text[:300]}")
                if not resp.text.strip():
                    return {}
                return resp.json()
            except RuntimeError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt + 1 >= retries:
                    raise
        raise RuntimeError(f"IBKR Gateway {method} {path} failed: {last_exc}")

    def ping_session(self) -> bool:
        """Keep IBKR Client Portal Gateway session alive via /tickle and verify auth status."""
        try:
            self._req("POST", "/tickle", retries=1)
            auth = self._req("GET", "/iserver/auth/status", retries=1) or {}
            return bool(auth.get("authenticated", False))
        except Exception:
            return False

    @staticmethod
    def _strict_int_qty(qty: object) -> int:
        """Enforce strict integer shares (IBKR rejects fractional shares on standard LMT/STP/MOC orders)."""
        if isinstance(qty, bool):
            raise ValueError(f"Invalid boolean qty: {qty}")
        if isinstance(qty, float):
            if not math.isfinite(qty) or not qty.is_integer():
                raise ValueError(f"Fractional share qty not supported on IBKR: {qty}")
        iqty = int(qty)
        if iqty < 1:
            raise ValueError(f"Integer share qty >= 1 required, got {qty}")
        return iqty

    def _resolve_conid(self, symbol: str) -> int:
        sym = symbol.strip().upper()
        if sym in self._conid_cache:
            return self._conid_cache[sym]
        rows = self._req("GET", "/iserver/secdef/search", params={"symbol": sym, "secType": "STK"}) or []
        if isinstance(rows, dict):
            rows = [rows]
        best_conid: Optional[int] = None
        for r in rows:
            if not isinstance(r, dict):
                continue
            cid = r.get("conid")
            if cid is None:
                continue
            r_sym = str(r.get("symbol") or "").upper()
            desc = str(r.get("description") or "").upper()
            sections = r.get("sections") or []
            has_stk = any(isinstance(s, dict) and str(s.get("secType") or "").upper() == "STK" for s in sections)
            if r_sym == sym and (has_stk or any(x in desc for x in ("NYSE", "NASDAQ", "ARCA", "BATS", "SMART")) or best_conid is None):
                best_conid = int(cid)
                if has_stk or any(x in desc for x in ("NYSE", "NASDAQ", "ARCA")):
                    break
        if best_conid is None and rows and isinstance(rows[0], dict) and rows[0].get("conid") is not None:
            best_conid = int(rows[0]["conid"])
        if best_conid is None:
            raise RuntimeError(f"IBKR could not resolve conid for symbol '{sym}'")
        self._conid_cache[sym] = best_conid
        return best_conid

    def is_market_open(self, now_utc: Optional[datetime] = None) -> bool:
        """Return True iff gateway session is authenticated and within US regular equity hours (09:30-16:00 ET)."""
        auth = self._req("GET", "/iserver/auth/status") or {}
        if not bool(auth.get("authenticated", False)):
            return False
        now_ny = (now_utc or datetime.now(timezone.utc)).astimezone(NY_TZ)
        if now_ny.weekday() >= 5:
            return False
        mins = now_ny.hour * 60 + now_ny.minute
        return (9 * 60 + 30) <= mins < (16 * 60)

    def get_account(self) -> AccountInfo:
        d = self._req("GET", f"/portfolio/{self._account_id}/summary") or {}
        eq = float(_ibkr_num(d.get("netliquidation"), 0.0) or 0.0)
        cash = float(_ibkr_num(d.get("totalcashvalue"), 0.0) or 0.0)
        bp = float(_ibkr_num(d.get("buyingpower"), cash) or 0.0)
        pv = float(_ibkr_num(d.get("grosspositionvalue"), max(0.0, eq - cash)) or 0.0)
        return AccountInfo(
            broker=self.broker_name,
            is_paper=True,
            account_id=self._account_id,
            status="ACTIVE",
            equity=eq,
            cash=cash,
            buying_power=bp,
            portfolio_value=pv,
            trading_blocked=False,
        )

    def get_positions(self) -> Dict[str, BrokerPosition]:
        rows = self._req("GET", f"/portfolio/{self._account_id}/positions/0") or []
        out: Dict[str, BrokerPosition] = {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            sym = str(r.get("ticker") or r.get("contractDesc") or "").strip().upper()
            if not sym:
                continue
            qty = int(round(_ibkr_num(r.get("position"), 0.0) or 0.0))
            if qty == 0:
                continue
            avg_px = float(_ibkr_num(r.get("avgCost") if r.get("avgCost") is not None else r.get("avgPrice"), 0.0) or 0.0)
            cur_px = float(_ibkr_num(r.get("mktPrice"), 0.0) or 0.0)
            mkt_val = float(_ibkr_num(r.get("mktValue"), qty * cur_px) or 0.0)
            unr_pl = float(_ibkr_num(r.get("unrealizedPnl"), 0.0) or 0.0)
            cost_basis = abs(qty * avg_px)
            unr_plpc = (unr_pl / cost_basis) if cost_basis > 1e-6 else 0.0
            out[sym] = BrokerPosition(
                symbol=sym,
                qty=qty,
                avg_entry_price=avg_px,
                current_price=cur_px,
                market_value=mkt_val,
                unrealized_pl=unr_pl,
                unrealized_plpc=unr_plpc,
            )
        return out

    @staticmethod
    def _normalize_order_dict(r: Dict[str, object]) -> Dict[str, object]:
        raw_status = str(r.get("status") or "").strip().upper()
        status_map = {
            "PRESUBMITTED": "NEW",
            "SUBMITTED": "OPEN",
            "FILLED": "FILLED",
            "CANCELLED": "CANCELED",
            "CANCELED": "CANCELED",
            "INACTIVE": "CANCELED",
        }
        raw_type = str(r.get("orderType") or r.get("origOrderType") or "").strip().upper()
        type_map = {"LMT": "LIMIT", "LIMIT": "LIMIT", "STP": "STOP", "STOP": "STOP", "MKT": "MARKET"}
        total_qty = int(round(_ibkr_num(r.get("totalSize") if r.get("totalSize") is not None else r.get("remainingQuantity"), 0.0) or 0.0))
        filled_qty = int(round(_ibkr_num(r.get("filledQuantity"), 0.0) or 0.0))
        if total_qty == 0 and filled_qty > 0:
            total_qty = filled_qty
        return {
            "order_id": str(r.get("orderId") or r.get("id") or ""),
            "client_order_id": str(r.get("order_ref") or r.get("cOID") or ""),
            "created_at": str(r.get("lastExecutionTime") or r.get("lastExecutionTime_r") or ""),
            "filled_at": str(r.get("lastExecutionTime") or "") if status_map.get(raw_status, raw_status) == "FILLED" else "",
            "symbol": str(r.get("ticker") or r.get("symbol") or "").strip().upper(),
            "side": str(r.get("side") or "").strip().upper(),
            "qty": total_qty,
            "filled_qty": filled_qty,
            "filled_avg_price": _ibkr_num(r.get("avgPrice")),
            "order_type": type_map.get(raw_type, raw_type),
            "limit_price": _ibkr_num(r.get("price")) if type_map.get(raw_type, raw_type) == "LIMIT" else None,
            "stop_price": _ibkr_num(r.get("auxPrice") if r.get("auxPrice") is not None else r.get("price")) if type_map.get(raw_type, raw_type) == "STOP" else None,
            "time_in_force": str(r.get("timeInForce") or r.get("tif") or "").strip().upper(),
            "status": status_map.get(raw_status, raw_status),
        }

    def get_open_orders(self) -> List[Dict[str, object]]:
        d = self._req("GET", "/iserver/account/orders") or {}
        rows = d.get("orders", []) if isinstance(d, dict) else (d if isinstance(d, list) else [])
        out = [self._normalize_order_dict(r) for r in rows if isinstance(r, dict)]
        return [o for o in out if o["status"] in ("NEW", "OPEN", "PARTIALLY_FILLED", "PENDING_SUBMIT")]

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        d = self._req("GET", "/iserver/account/orders") or {}
        rows = d.get("orders", []) if isinstance(d, dict) else (d if isinstance(d, list) else [])
        out = [self._normalize_order_dict(r) for r in rows if isinstance(r, dict)]
        return out[: int(limit)]

    def get_quote(self, symbol: str) -> LiveQuote:
        sym = symbol.strip().upper()
        if sym.startswith("^"):
            q = _fallback_yfinance_quote(sym)
            if q is not None:
                return q
            raise RuntimeError(f"Unable to fetch index quote for {sym}")
        try:
            conid = self._resolve_conid(sym)
            # IBKR Client Portal fields: 31=Last, 84=Bid, 86=Ask, 7741=Prior Close
            rows = self._req(
                "GET",
                "/iserver/marketdata/snapshot",
                params={"conids": str(conid), "fields": "31,84,86,7741"},
            ) or []
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                r = rows[0]
                last_px = _ibkr_num(r.get("31"))
                bid = _ibkr_num(r.get("84"))
                ask = _ibkr_num(r.get("86"))
                prev_c = _ibkr_num(r.get("7741"))
                px = last_px
                if px is None or px <= 0:
                    if bid and ask and bid > 0 and ask > 0:
                        px = 0.5 * (bid + ask)
                if px is not None and px > 0:
                    return LiveQuote(symbol=sym, price=px, prev_close=prev_c, bid=bid, ask=ask, source="ibkr_cpapi")
        except Exception:
            pass
        q = _fallback_yfinance_quote(sym)
        if q is not None:
            return q
        raise RuntimeError(f"Unable to fetch live quote for {sym}")

    def cancel_order(self, order_id: str) -> None:
        self._req("DELETE", f"/iserver/account/{self._account_id}/order/{order_id}")

    def _submit_order_with_confirm(self, order_body: Dict[str, object]) -> Dict[str, object]:
        """Submit order to IBKR Client Portal and auto-confirm precautionary reply prompts (max 3 rounds)."""
        resp = self._req("POST", f"/iserver/account/{self._account_id}/orders", json_body={"orders": [order_body]})
        for _ in range(3):
            item = resp[0] if (isinstance(resp, list) and resp) else (resp if isinstance(resp, dict) else {})
            if isinstance(item, dict) and item.get("order_id") is not None:
                return item
            if isinstance(item, dict) and item.get("id") and item.get("message"):
                resp = self._req("POST", f"/iserver/reply/{item['id']}", json_body={"confirmed": True})
                continue
            return item if isinstance(item, dict) else {}
        return resp[0] if (isinstance(resp, list) and resp and isinstance(resp[0], dict)) else {}

    def submit_limit_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        limit_price: float,
        client_order_id: str,
        time_in_force: str = "day",
    ) -> OrderResult:
        iqty = self._strict_int_qty(qty)
        side_u = side.strip().upper()
        if side_u not in ("BUY", "SELL"):
            raise ValueError(f"Invalid side: {side}")
        lp = round(float(limit_price), 2)
        if lp <= 0 or not math.isfinite(lp):
            raise ValueError(f"Invalid limit_price: {limit_price}")
        sym = symbol.strip().upper()
        conid = self._resolve_conid(sym)
        coid = str(client_order_id)[:48]
        order_body = {
            "acctId": self._account_id,
            "conid": conid,
            "orderType": "LMT",
            "side": side_u,
            "quantity": iqty,
            "price": lp,
            "tif": time_in_force.strip().upper(),
            "outsideRth": False,
            "cOID": coid,
        }
        d = self._submit_order_with_confirm(order_body)
        return OrderResult(
            order_id=str(d.get("order_id") or d.get("orderId") or ""),
            client_order_id=coid,
            symbol=sym,
            side=side_u,
            qty=iqty,
            order_type="LIMIT",
            limit_price=lp,
            stop_price=None,
            status=str(d.get("order_status") or d.get("status") or "SUBMITTED").upper(),
            filled_qty=int(round(_ibkr_num(d.get("filledQuantity"), 0.0) or 0.0)),
            filled_avg_price=_ibkr_num(d.get("avgPrice")),
        )

    def submit_moc_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        client_order_id: str,
    ) -> OrderResult:
        """Submit Market-On-Close (MOC) auction order (strict integer shares, RTH only)."""
        iqty = self._strict_int_qty(qty)
        side_u = side.strip().upper()
        if side_u not in ("BUY", "SELL"):
            raise ValueError(f"Invalid side: {side}")
        sym = symbol.strip().upper()
        conid = self._resolve_conid(sym)
        coid = str(client_order_id)[:48]
        order_body = {
            "acctId": self._account_id,
            "conid": conid,
            "orderType": "MOC",
            "side": side_u,
            "quantity": iqty,
            "tif": "DAY",
            "outsideRth": False,
            "cOID": coid,
        }
        d = self._submit_order_with_confirm(order_body)
        return OrderResult(
            order_id=str(d.get("order_id") or d.get("orderId") or ""),
            client_order_id=coid,
            symbol=sym,
            side=side_u,
            qty=iqty,
            order_type="MOC",
            limit_price=None,
            stop_price=None,
            status=str(d.get("order_status") or d.get("status") or "SUBMITTED").upper(),
            filled_qty=int(round(_ibkr_num(d.get("filledQuantity"), 0.0) or 0.0)),
            filled_avg_price=_ibkr_num(d.get("avgPrice")),
        )

    def submit_stop_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        stop_price: float,
        client_order_id: str,
        time_in_force: str = "gtc",
    ) -> OrderResult:
        iqty = self._strict_int_qty(qty)
        side_u = side.strip().upper()
        if side_u not in ("BUY", "SELL"):
            raise ValueError(f"Invalid side: {side}")
        sp = round(float(stop_price), 2)
        if sp <= 0 or not math.isfinite(sp):
            raise ValueError(f"Invalid stop_price: {stop_price}")
        sym = symbol.strip().upper()
        conid = self._resolve_conid(sym)
        coid = str(client_order_id)[:48]
        order_body = {
            "acctId": self._account_id,
            "conid": conid,
            "orderType": "STP",
            "side": side_u,
            "quantity": iqty,
            "price": sp,
            "tif": time_in_force.strip().upper(),
            "outsideRth": False,
            "cOID": coid,
        }
        d = self._submit_order_with_confirm(order_body)
        return OrderResult(
            order_id=str(d.get("order_id") or d.get("orderId") or ""),
            client_order_id=coid,
            symbol=sym,
            side=side_u,
            qty=iqty,
            order_type="STOP",
            limit_price=None,
            stop_price=sp,
            status=str(d.get("order_status") or d.get("status") or "SUBMITTED").upper(),
            filled_qty=int(round(_ibkr_num(d.get("filledQuantity"), 0.0) or 0.0)),
            filled_avg_price=_ibkr_num(d.get("avgPrice")),
        )
