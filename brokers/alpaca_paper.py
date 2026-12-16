"""Physically paper-locked Alpaca Paper Trading adapter.

SAFETY GUARANTEES (triple physical lock against ever touching real money):
  1. Trading endpoint is HARDCODED to https://paper-api.alpaca.markets.
  2. API Key MUST start with 'PK' (Alpaca Paper Key prefix); live 'AK' keys are rejected immediately.
  3. Integer shares ONLY (int(qty) >= 1) for 100% parity with future IBKR migration.
"""
from __future__ import annotations

import math
import os
from typing import Dict, List, Optional

import requests

from brokers.base import (
    AccountInfo,
    BrokerAdapter,
    BrokerPosition,
    LiveQuote,
    OrderResult,
)

PAPER_TRADING_BASE_URL = "https://paper-api.alpaca.markets"
DATA_BASE_URL = "https://data.alpaca.markets"


def _safe_float(v, default: Optional[float] = None) -> Optional[float]:
    try:
        if v is None or v == "":
            return default
        f = float(v)
        return f if math.isfinite(f) else default
    except Exception:
        return default


def _fallback_yfinance_quote(symbol: str) -> Optional[LiveQuote]:
    """Free Yahoo Finance fallback when Alpaca IEX snapshot is unavailable (e.g. ^VIX or thin ETF)."""
    try:
        import yfinance as yf

        t = yf.Ticker(symbol)
        fi = getattr(t, "fast_info", None)
        px = _safe_float(fi.get("lastPrice") if hasattr(fi, "get") else getattr(fi, "last_price", None))
        prev = _safe_float(fi.get("previousClose") if hasattr(fi, "get") else getattr(fi, "previous_close", None))
        if px is not None and px > 0:
            return LiveQuote(symbol=symbol.upper(), price=px, prev_close=prev, source="yfinance_fast_info")
        hist = t.history(period="5d", interval="1d", auto_adjust=False)
        if hist is not None and len(hist) >= 1:
            px = _safe_float(hist["Close"].iloc[-1])
            prev = _safe_float(hist["Close"].iloc[-2]) if len(hist) >= 2 else px
            if px is not None and px > 0:
                return LiveQuote(symbol=symbol.upper(), price=px, prev_close=prev, source="yfinance_hist")
    except Exception:
        return None
    return None


class AlpacaPaperAdapter(BrokerAdapter):
    """Thin REST adapter for Alpaca Paper Trading (strictly paper-only)."""

    broker_name = "alpaca_paper"
    is_paper = True

    def __init__(
        self,
        api_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        timeout: float = 15.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        key = (api_key if api_key is not None else os.environ.get("ALPACA_PAPER_API_KEY", "")).strip()
        sec = (secret_key if secret_key is not None else os.environ.get("ALPACA_PAPER_SECRET_KEY", "")).strip()
        if not key or not sec:
            raise ValueError("Missing ALPACA_PAPER_API_KEY or ALPACA_PAPER_SECRET_KEY")
        # Physical safety lock #2: Alpaca paper keys ALWAYS begin with 'PK' (live keys start with 'AK').
        if not key.startswith("PK"):
            raise RuntimeError(
                "SAFETY_BLOCK: Refusing non-paper Alpaca key! Only Paper API keys starting with 'PK' are allowed."
            )
        self._trading_url = PAPER_TRADING_BASE_URL
        self._data_url = DATA_BASE_URL
        self._timeout = float(timeout)
        self._sess = session or requests.Session()
        self._sess.headers.update({
            "APCA-API-KEY-ID": key,
            "APCA-API-SECRET-KEY": sec,
            "Accept": "application/json",
            "Content-Type": "application/json",
        })

    def _req(self, method: str, url: str, params=None, json_body=None):
        resp = self._sess.request(method, url, params=params, json=json_body, timeout=self._timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"Alpaca API {method} {url} failed ({resp.status_code}): {resp.text[:300]}")
        if not resp.text.strip():
            return {}
        return resp.json()

    def is_market_open(self) -> bool:
        data = self._req("GET", f"{self._trading_url}/v2/clock")
        return bool(data.get("is_open", False))

    def get_account(self) -> AccountInfo:
        d = self._req("GET", f"{self._trading_url}/v2/account")
        return AccountInfo(
            broker=self.broker_name,
            is_paper=True,
            account_id=str(d.get("account_number") or d.get("id") or "PAPER"),
            status=str(d.get("status") or "UNKNOWN"),
            equity=float(_safe_float(d.get("equity"), 0.0) or 0.0),
            cash=float(_safe_float(d.get("cash"), 0.0) or 0.0),
            buying_power=float(_safe_float(d.get("buying_power"), 0.0) or 0.0),
            portfolio_value=float(_safe_float(d.get("portfolio_value"), 0.0) or 0.0),
            trading_blocked=bool(d.get("trading_blocked", False)),
        )

    def get_positions(self) -> Dict[str, BrokerPosition]:
        rows = self._req("GET", f"{self._trading_url}/v2/positions") or []
        out: Dict[str, BrokerPosition] = {}
        for r in rows:
            sym = str(r.get("symbol", "")).upper()
            if not sym:
                continue
            qty_raw = _safe_float(r.get("qty"), 0.0) or 0.0
            qty = int(round(qty_raw))
            if qty == 0:
                continue
            out[sym] = BrokerPosition(
                symbol=sym,
                qty=qty,
                avg_entry_price=float(_safe_float(r.get("avg_entry_price"), 0.0) or 0.0),
                current_price=float(_safe_float(r.get("current_price"), 0.0) or 0.0),
                market_value=float(_safe_float(r.get("market_value"), 0.0) or 0.0),
                unrealized_pl=float(_safe_float(r.get("unrealized_pl"), 0.0) or 0.0),
                unrealized_plpc=float(_safe_float(r.get("unrealized_plpc"), 0.0) or 0.0),
            )
        return out

    def get_open_orders(self) -> List[Dict[str, object]]:
        rows = self._req("GET", f"{self._trading_url}/v2/orders", params={"status": "open", "limit": 100}) or []
        return [self._normalize_order_dict(r) for r in rows]

    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        rows = self._req(
            "GET",
            f"{self._trading_url}/v2/orders",
            params={"status": "all", "limit": int(limit), "direction": "desc"},
        ) or []
        return [self._normalize_order_dict(r) for r in rows]

    @staticmethod
    def _normalize_order_dict(r: Dict[str, object]) -> Dict[str, object]:
        return {
            "order_id": str(r.get("id") or ""),
            "client_order_id": str(r.get("client_order_id") or ""),
            "created_at": str(r.get("created_at") or ""),
            "filled_at": str(r.get("filled_at") or ""),
            "symbol": str(r.get("symbol") or "").upper(),
            "side": str(r.get("side") or "").upper(),
            "qty": int(round(_safe_float(r.get("qty"), 0.0) or 0.0)),
            "filled_qty": int(round(_safe_float(r.get("filled_qty"), 0.0) or 0.0)),
            "filled_avg_price": _safe_float(r.get("filled_avg_price")),
            "order_type": str(r.get("type") or "").upper(),
            "limit_price": _safe_float(r.get("limit_price")),
            "stop_price": _safe_float(r.get("stop_price")),
            "time_in_force": str(r.get("time_in_force") or "").upper(),
            "status": str(r.get("status") or "").upper(),
        }

    def get_quote(self, symbol: str) -> LiveQuote:
        sym = symbol.strip().upper()
        if sym.startswith("^"):
            q = _fallback_yfinance_quote(sym)
            if q is not None:
                return q
            raise RuntimeError(f"Unable to fetch index quote for {sym}")
        try:
            d = self._req(
                "GET",
                f"{self._data_url}/v2/stocks/{sym}/snapshot",
                params={"feed": "iex"},
            )
            lt = d.get("latestTrade") or {}
            lq = d.get("latestQuote") or {}
            pb = d.get("prevDailyBar") or {}
            db = d.get("dailyBar") or {}
            ask = _safe_float(lq.get("ap"))
            bid = _safe_float(lq.get("bp"))
            trade_px = _safe_float(lt.get("p"))
            bar_px = _safe_float(db.get("c"))
            prev_c = _safe_float(pb.get("c"))
            # Prefer live trade price; fall back to midpoint/bar close if IEX trade is quiet
            px = trade_px
            if px is None or px <= 0:
                if bid and ask and bid > 0 and ask > 0:
                    px = 0.5 * (bid + ask)
                else:
                    px = bar_px
            if px is not None and px > 0:
                return LiveQuote(symbol=sym, price=px, prev_close=prev_c, bid=bid, ask=ask, source="alpaca_iex")
        except Exception:
            pass
        q = _fallback_yfinance_quote(sym)
        if q is not None:
            return q
        raise RuntimeError(f"Unable to fetch live quote for {sym}")

    def cancel_order(self, order_id: str) -> None:
        self._req("DELETE", f"{self._trading_url}/v2/orders/{order_id}")

    def submit_limit_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        limit_price: float,
        client_order_id: str,
        time_in_force: str = "day",
    ) -> OrderResult:
        iqty = int(qty)
        if iqty < 1:
            raise ValueError(f"Integer share qty >= 1 required, got {qty}")
        side_l = side.strip().lower()
        if side_l not in ("buy", "sell"):
            raise ValueError(f"Invalid side: {side}")
        lp = round(float(limit_price), 2)
        if lp <= 0 or not math.isfinite(lp):
            raise ValueError(f"Invalid limit_price: {limit_price}")
        payload = {
            "symbol": symbol.strip().upper(),
            "qty": str(iqty),
            "side": side_l,
            "type": "limit",
            "limit_price": f"{lp:.2f}",
            "time_in_force": time_in_force.lower(),
            "client_order_id": str(client_order_id)[:48],
        }
        d = self._req("POST", f"{self._trading_url}/v2/orders", json_body=payload)
        return OrderResult(
            order_id=str(d.get("id") or ""),
            client_order_id=str(d.get("client_order_id") or payload["client_order_id"]),
            symbol=payload["symbol"],
            side=side_l.upper(),
            qty=iqty,
            order_type="LIMIT",
            limit_price=lp,
            stop_price=None,
            status=str(d.get("status") or "NEW").upper(),
            filled_qty=int(round(_safe_float(d.get("filled_qty"), 0.0) or 0.0)),
            filled_avg_price=_safe_float(d.get("filled_avg_price")),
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
        iqty = int(qty)
        if iqty < 1:
            raise ValueError(f"Integer share qty >= 1 required, got {qty}")
        side_l = side.strip().lower()
        if side_l != "sell":
            raise ValueError("Protective stop orders must be SELL")
        sp = round(float(stop_price), 2)
        if sp <= 0 or not math.isfinite(sp):
            raise ValueError(f"Invalid stop_price: {stop_price}")
        payload = {
            "symbol": symbol.strip().upper(),
            "qty": str(iqty),
            "side": "sell",
            "type": "stop",
            "stop_price": f"{sp:.2f}",
            "time_in_force": time_in_force.lower(),
            "client_order_id": str(client_order_id)[:48],
        }
        d = self._req("POST", f"{self._trading_url}/v2/orders", json_body=payload)
        return OrderResult(
            order_id=str(d.get("id") or ""),
            client_order_id=str(d.get("client_order_id") or payload["client_order_id"]),
            symbol=payload["symbol"],
            side="SELL",
            qty=iqty,
            order_type="STOP",
            limit_price=None,
            stop_price=sp,
            status=str(d.get("status") or "NEW").upper(),
            filled_qty=int(round(_safe_float(d.get("filled_qty"), 0.0) or 0.0)),
            filled_avg_price=_safe_float(d.get("filled_avg_price")),
        )

    def submit_moc_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        client_order_id: str,
    ) -> OrderResult:
        """Submit a Market-On-Close (MOC, time_in_force='cls') auction order on Alpaca Paper.

        Note: Alpaca accepts MOC orders prior to 15:50 ET (NYSE) / 15:55 ET (NASDAQ).
        Strictly integer shares; paper-only endpoint enforced in __init__.
        """
        iqty = int(qty)
        if iqty < 1:
            raise ValueError(f"Integer share qty >= 1 required, got {qty}")
        side_l = side.strip().lower()
        if side_l not in ("buy", "sell"):
            raise ValueError(f"Invalid side: {side}")
        payload = {
            "symbol": symbol.strip().upper(),
            "qty": str(iqty),
            "side": side_l,
            "type": "market",
            "time_in_force": "cls",
            "client_order_id": str(client_order_id)[:48],
        }
        d = self._req("POST", f"{self._trading_url}/v2/orders", json_body=payload)
        return OrderResult(
            order_id=str(d.get("id") or ""),
            client_order_id=str(d.get("client_order_id") or payload["client_order_id"]),
            symbol=payload["symbol"],
            side=side_l.upper(),
            qty=iqty,
            order_type="MOC",
            limit_price=None,
            stop_price=None,
            status=str(d.get("status") or "NEW").upper(),
            filled_qty=int(round(_safe_float(d.get("filled_qty"), 0.0) or 0.0)),
            filled_avg_price=_safe_float(d.get("filled_avg_price")),
        )
