"""Broker-agnostic execution interface for X15_APEX (Alpaca Paper / future IBKR)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class AccountInfo:
    broker: str
    is_paper: bool
    account_id: str
    status: str
    equity: float
    cash: float
    buying_power: float
    portfolio_value: float
    trading_blocked: bool = False


@dataclass(frozen=True)
class BrokerPosition:
    symbol: str
    qty: int
    avg_entry_price: float
    current_price: float
    market_value: float
    unrealized_pl: float
    unrealized_plpc: float


@dataclass(frozen=True)
class LiveQuote:
    symbol: str
    price: float
    prev_close: Optional[float]
    bid: Optional[float] = None
    ask: Optional[float] = None
    source: str = "broker"


@dataclass(frozen=True)
class OrderResult:
    order_id: str
    client_order_id: str
    symbol: str
    side: str
    qty: int
    order_type: str
    limit_price: Optional[float]
    stop_price: Optional[float]
    status: str
    filled_qty: int = 0
    filled_avg_price: Optional[float] = None


class BrokerAdapter(ABC):
    """Thin pluggable broker interface (5 core trading primitives + status reads)."""

    broker_name: str = "abstract"
    is_paper: bool = True

    @abstractmethod
    def is_market_open(self) -> bool:
        """Return True iff the US equity market is currently open for regular trading."""

    @abstractmethod
    def get_account(self) -> AccountInfo:
        """Return current broker account cash, equity, and status."""

    @abstractmethod
    def get_positions(self) -> Dict[str, BrokerPosition]:
        """Return currently held positions keyed by uppercase symbol."""

    @abstractmethod
    def get_open_orders(self) -> List[Dict[str, object]]:
        """Return all currently open/working orders."""

    @abstractmethod
    def get_recent_orders(self, limit: int = 25) -> List[Dict[str, object]]:
        """Return recent orders (open + filled + canceled) for audit/dashboard display."""

    @abstractmethod
    def get_quote(self, symbol: str) -> LiveQuote:
        """Return current tradable quote and prior close for symbol."""

    @abstractmethod
    def cancel_order(self, order_id: str) -> None:
        """Cancel an open order by broker order_id."""

    @abstractmethod
    def submit_limit_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        limit_price: float,
        client_order_id: str,
        time_in_force: str = "day",
    ) -> OrderResult:
        """Submit an integer-share limit order (never bare market orders on BUYs)."""

    @abstractmethod
    def submit_stop_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        stop_price: float,
        client_order_id: str,
        time_in_force: str = "gtc",
    ) -> OrderResult:
        """Submit a protective integer-share stop order (e.g. -15% GTC hard stop)."""

    def submit_moc_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        client_order_id: str,
    ) -> OrderResult:
        """Submit an optional Market-On-Close (MOC, TIF='cls') integer-share auction order."""
        raise NotImplementedError(f"{self.broker_name} does not implement submit_moc_order")
