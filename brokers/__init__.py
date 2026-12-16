"""Pluggable broker adapter layer (paper-first, broker-agnostic).

Strategy & guardrail logic lives in broker_executor.py and talks ONLY to the
BrokerAdapter interface in brokers/base.py. Migrating from Alpaca Paper to IBKR
requires adding a thin adapter here with zero changes to strategy or risk logic.
"""
from brokers.base import (
    AccountInfo,
    BrokerAdapter,
    BrokerPosition,
    LiveQuote,
    OrderResult,
)
from brokers.alpaca_paper import AlpacaPaperAdapter
from brokers.ibkr_paper import IBKRPaperAdapter
from brokers.kill_switch import KillSwitchConfig, KillSwitchReport, evaluate_kill_switch

__all__ = [
    "AccountInfo",
    "BrokerAdapter",
    "BrokerPosition",
    "LiveQuote",
    "OrderResult",
    "AlpacaPaperAdapter",
    "IBKRPaperAdapter",
    "KillSwitchConfig",
    "KillSwitchReport",
    "evaluate_kill_switch",
]
