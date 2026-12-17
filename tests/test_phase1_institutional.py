"""Phase 1 Institutional Upgrade Unit Tests.

Covers:
  1. Account-level Kill Switch (4 independent checks + full abort in run_broker_cycle + notify.py alert).
  2. Execution upgrades (09:30-09:35 ET open-chop guard, twap2 2-tranche limit split, MOC adapter).
  3. Intraday black-swan wide hard stop (-12%..-15% bounded, optional disable, auto cancel-old / replace-new).
  4. OOS live_readiness_gates visibility in attribution.json, performance.html, and mom_stop12_5.js.
  5. Legacy CLAWSOCKET workflow graceful-skip guards & forbidden-model removal.
  6. Read-only Fed Net Liquidity (WALCL - WTREGEN - RRPONTSYD) unit normalization & UI contract.
"""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

import pandas as pd
import pytest

import broker_executor as be
from brokers.alpaca_paper import AlpacaPaperAdapter
from brokers.base import AccountInfo, BrokerAdapter, BrokerPosition, LiveQuote, OrderResult
from brokers.kill_switch import KillSwitchConfig, evaluate_kill_switch
from dashboard.fetch_macro_indicators import compute_fed_net_liquidity
from scripts.notify import detect_material_events

ROOT = Path(__file__).resolve().parents[1]


class MockExecBroker(BrokerAdapter):
    broker_name = "mock_paper"
    is_paper = True

    def __init__(
        self,
        cash: float = 50000.0,
        positions: Dict[str, BrokerPosition] | None = None,
        quotes: Dict[str, LiveQuote] | None = None,
        open_orders: List[Dict[str, object]] | None = None,
        recent_orders: List[Dict[str, object]] | None = None,
        market_open: bool = True,
    ):
        self.cash = float(cash)
        self.positions: Dict[str, BrokerPosition] = dict(positions or {})
        self.quotes: Dict[str, LiveQuote] = dict(quotes or {})
        self.open_orders: List[Dict[str, object]] = list(open_orders or [])
        self.recent_orders: List[Dict[str, object]] = list(recent_orders or [])
        self._market_open = market_open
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
            account_id="PA-INST-001",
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
            raise RuntimeError(f"Missing quote for {sym}")
        return self.quotes[sym]

    def cancel_order(self, order_id: str) -> None:
        self.canceled.append(order_id)
        self.open_orders = [o for o in self.open_orders if o.get("order_id") != order_id]

    def _fill(self, sym: str, side_u: str, qty: int, order_type: str, lim: float | None, coid: str) -> OrderResult:
        self._seq += 1
        oid = f"ORD-{self._seq}"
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
            prev_q = self.positions[sym].qty if sym in self.positions else 0
            new_q = prev_q + qty
            self.positions[sym] = BrokerPosition(
                symbol=sym, qty=new_q, avg_entry_price=px,
                current_price=px, market_value=new_q * px, unrealized_pl=0.0, unrealized_plpc=0.0,
            )
        res = OrderResult(
            order_id=oid, client_order_id=coid, symbol=sym, side=side_u,
            qty=qty, order_type=order_type, limit_price=lim, stop_price=None,
            status="FILLED", filled_qty=qty, filled_avg_price=px,
        )
        self.submitted.append(res)
        self.recent_orders.insert(0, {
            "order_id": oid, "client_order_id": coid, "created_at": "2026-12-15T14:40:00Z",
            "symbol": sym, "side": side_u, "qty": qty, "filled_qty": qty, "filled_avg_price": px,
            "order_type": order_type, "limit_price": lim, "stop_price": None, "status": "FILLED",
        })
        return res

    def submit_limit_order(
        self, symbol: str, side: str, qty: int, limit_price: float, client_order_id: str, time_in_force: str = "day"
    ) -> OrderResult:
        return self._fill(symbol.upper(), side.upper(), qty, "LIMIT", limit_price, client_order_id)

    def submit_moc_order(self, symbol: str, side: str, qty: int, client_order_id: str) -> OrderResult:
        return self._fill(symbol.upper(), side.upper(), qty, "MOC", None, client_order_id)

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
            "order_id": oid, "client_order_id": client_order_id, "created_at": "2026-12-15T14:40:05Z",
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


def _healthy_price_df(asof: str = "2026-12-14") -> pd.DataFrame:
    d_prev = (datetime.fromisoformat(asof).date() - timedelta(days=1)).isoformat()
    rows = []
    for tk, px in [("SPY", 600.0), ("UUP", 30.0), ("SHY", 82.0), ("^IRX", 4.1), ("GLD", 250.0), ("TLT", 92.0), ("IEF", 95.0), ("NVDA", 140.0)]:
        rows.append({"Date": d_prev, "Ticker": tk, "Close": px})
        rows.append({"Date": asof, "Ticker": tk, "Close": px * 1.005})
    return pd.DataFrame(rows)


def test_kill_switch_all_four_triggers_and_clean_pass():
    d = _mk_tmp()
    meta = d / "meta.json"
    meta.write_text(json.dumps({"equity": 50000.0}), encoding="utf-8")

    # 0. Clean healthy pass
    rep_ok = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=50200.0,
        recent_orders=[],
        planned_sides=[("NVDA", "BUY")],
        price_df=_healthy_price_df("2026-12-14"),
        meta_json=meta,
        watch_symbols={"NVDA"},
    )
    assert rep_ok.triggered is False
    assert rep_ok.reasons == []

    # 1. Missing or stale core ticker
    df_stale = _healthy_price_df("2026-12-01")  # 14d old > 5d limit
    df_stale = df_stale[df_stale["Ticker"] != "^IRX"]
    rep_1 = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=50000.0,
        recent_orders=[],
        price_df=df_stale,
        meta_json=meta,
    )
    assert rep_1.triggered is True
    assert any("CORE_DATA_MISSING" in r and "^IRX" in r for r in rep_1.reasons)
    assert any("CORE_DATA_STALE" in r for r in rep_1.reasons)

    # 2. Unadjusted split / dirty-data jump > +/-45% (and known_splits exemption)
    df_jump = _healthy_price_df("2026-12-14")
    df_jump.loc[(df_jump["Ticker"] == "NVDA") & (df_jump["Date"] == "2026-12-14"), "Close"] = 28.0  # -80% unadjusted split!
    rep_2 = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=50000.0,
        recent_orders=[],
        price_df=df_jump,
        meta_json=meta,
        watch_symbols={"NVDA"},
    )
    assert rep_2.triggered is True
    assert any("DIRTY_DATA_JUMP" in r and "NVDA" in r for r in rep_2.reasons)

    rep_2_exempt = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=50000.0,
        recent_orders=[],
        price_df=df_jump,
        meta_json=meta,
        watch_symbols={"NVDA"},
        config=KillSwitchConfig(known_splits=("NVDA",)),
    )
    assert rep_2_exempt.triggered is False

    # 3. Same-day duplicate order detection (exempting protective STOP and intentional TWAP T1/T2)
    rep_3 = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=50000.0,
        recent_orders=[
            {"symbol": "NVDA", "side": "BUY", "order_type": "LIMIT", "status": "FILLED", "created_at": "2026-12-15T14:40:00Z", "client_order_id": "X15_2026-12-15_BUY_NVDA_50"},
        ],
        planned_sides=[("NVDA", "BUY")],
        price_df=_healthy_price_df("2026-12-14"),
        meta_json=meta,
    )
    assert rep_3.triggered is True
    assert any("DUPLICATE_ORDER_SAME_DAY" in r for r in rep_3.reasons)

    # 4. Local CSV vs Broker equity drift > 1.5%
    rep_4 = evaluate_kill_switch(
        today_ny="2026-12-15",
        broker_equity=51200.0,  # +2.4% > 1.5%
        recent_orders=[],
        price_df=_healthy_price_df("2026-12-14"),
        meta_json=meta,
    )
    assert rep_4.triggered is True
    assert any("EQUITY_DRIFT_BREACH" in r for r in rep_4.reasons)


def test_run_broker_cycle_aborts_all_orders_on_kill_switch_and_notifies():
    d = _mk_tmp()
    pend = d / "pending.csv"
    pos = d / "pos.csv"
    meta = d / "mom_stop12_5_meta.json"
    out = d / "dashboard" / "data" / "broker_paper.json"
    meta.write_text(json.dumps({"equity": 50000.0}), encoding="utf-8")
    pd.DataFrame([
        {"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-14", "eligible_execution_date": "2026-12-15", "ticker": "NVDA", "side": "BUY", "target_weight": 0.10, "reference_price": 140.0, "status": "PENDING_NEXT_OPEN"},
    ]).to_csv(pend, index=False)

    # Broker equity = $52,000 (+4.0% drift vs CSV $50,000) -> Kill Switch MUST abort ALL orders!
    broker = MockExecBroker(
        cash=52000.0,
        quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 16.0, 16.0), "NVDA": LiveQuote("NVDA", 140.0, 140.0)},
    )
    snap = be.run_broker_cycle(
        broker,
        pending_csv=pend,
        positions_csv=pos,
        output_json=out,
        meta_json=meta,
        now_utc=datetime(2026, 12, 15, 14, 40, tzinfo=timezone.utc),
        settle_wait_sec=0,
    )
    assert snap["kill_switch"]["triggered"] is True
    assert len(broker.submitted) == 0
    assert any(a.get("action") == "KILL_SWITCH_TRIGGERED" for a in snap["last_run_actions"])

    events = detect_material_events(root=d)
    assert any("Kill Switch" in e for e in events)


def test_open_avoid_window_twap2_split_and_moc_execution_modes():
    d = _mk_tmp()
    pend = d / "pending.csv"
    pos = d / "pos.csv"
    out = d / "broker_paper.json"
    pd.DataFrame([
        {"order_id": "1", "strategy_id": "X16_THERM", "signal_date": "2026-12-14", "eligible_execution_date": "2026-12-15", "ticker": "UUP", "side": "BUY", "target_weight": 0.50, "reference_price": 30.0, "status": "PENDING_NEXT_OPEN"},
    ]).to_csv(pend, index=False)

    quotes = {"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 16.0, 16.0), "UUP": LiveQuote("UUP", 30.0, 30.0)}

    # 1. 09:32 ET (14:32 UTC in EST) is inside 09:30-09:35 ET open chop window -> must defer!
    broker_early = MockExecBroker(cash=50000.0, quotes=quotes)
    snap_early = be.run_broker_cycle(
        broker_early, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 15, 14, 32, tzinfo=timezone.utc), settle_wait_sec=0,
    )
    assert len(broker_early.submitted) == 0
    assert any(a.get("action") == "SKIP_OPEN_VOLATILITY_WINDOW" for a in snap_early["last_run_actions"])

    # 2. 09:40 ET (14:40 UTC) with twap2 on $25,000 order (>= $15,000 threshold) -> splits into 2 tranches T1 + T2!
    broker_twap = MockExecBroker(cash=50000.0, quotes=quotes)
    snap_twap = be.run_broker_cycle(
        broker_twap, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 15, 14, 40, tzinfo=timezone.utc), settle_wait_sec=0,
        execution_mode="twap2", twap_threshold_usd=15000.0, twap_wait_sec=0.0,
    )
    buys = [o for o in broker_twap.submitted if o.side == "BUY"]
    assert len(buys) == 2
    assert buys[0].client_order_id.endswith("_T1") and buys[1].client_order_id.endswith("_T2")
    assert snap_twap["execution_policy"]["mode"] == "twap2"

    # 3. MOC mode submits Market-On-Close auction order (+ -10% black-swan GTC stop on non-cash ETF UUP)
    broker_moc = MockExecBroker(cash=50000.0, quotes=quotes)
    be.run_broker_cycle(
        broker_moc, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 15, 20, 30, tzinfo=timezone.utc), settle_wait_sec=0,
        execution_mode="moc",
    )
    moc_buys = [o for o in broker_moc.submitted if o.side == "BUY"]
    moc_stops = [o for o in broker_moc.submitted if o.order_type == "STOP"]
    assert len(moc_buys) == 1
    assert moc_buys[0].order_type == "MOC"
    assert len(moc_stops) == 1 and moc_stops[0].symbol == "UUP" and abs(moc_stops[0].stop_price - 27.0) < 1e-6

    # 4. Verify AlpacaPaperAdapter.submit_moc_order payload uses TIF='cls'
    adp = AlpacaPaperAdapter(api_key="PKTESTKEY12345", secret_key="secret")
    captured = {}
    def _fake_req(method, url, json_body=None, params=None):
        captured["method"] = method
        captured["url"] = url
        captured["body"] = json_body
        return {"id": "MOC-1", "client_order_id": json_body["client_order_id"], "status": "ACCEPTED", "filled_qty": "0"}
    adp._req = _fake_req  # type: ignore[method-assign]
    r_moc = adp.submit_moc_order("UUP", "BUY", 100, "X15MOC_2026-12-15_BUY_UUP_100")
    assert r_moc.order_type == "MOC"
    assert captured["body"]["time_in_force"] == "cls"
    assert captured["body"]["type"] == "market"


def test_intraday_hard_stop_bounds_and_auto_cancel_replace():
    # Out-of-bounds stop pct rejected (< 12% or > 15%)
    with pytest.raises(ValueError):
        be._validate_intraday_stop_pct(0.08)
    with pytest.raises(ValueError):
        be._validate_intraday_stop_pct(0.20)
    assert be._validate_intraday_stop_pct(0.12) == 0.12
    assert be._validate_intraday_stop_pct(0.15) == 0.15

    d = _mk_tmp()
    pend = d / "pending.csv"
    pos = d / "pos.csv"
    out = d / "broker_paper.json"
    pd.DataFrame([
        {"ticker": "NVDA", "weight_pct": 20.0, "last_price": 100.0, "status": "OPEN"},
    ]).to_csv(pos, index=False)

    # Broker holds 100 shares @ $100 avg entry, but stale open stop has wrong qty (60) and stale price ($75 vs target $86)
    broker = MockExecBroker(
        cash=40000.0,
        positions={"NVDA": BrokerPosition("NVDA", 100, 100.0, 100.0, 10000.0, 0.0, 0.0)},
        open_orders=[{"order_id": "STALE-STP-1", "symbol": "NVDA", "side": "SELL", "order_type": "STOP", "qty": 60, "stop_price": 75.0}],
        quotes={"SPY": LiveQuote("SPY", 600.0, 600.0), "^VIX": LiveQuote("^VIX", 16.0, 16.0), "NVDA": LiveQuote("NVDA", 100.0, 100.0)},
    )
    be.run_broker_cycle(
        broker, pending_csv=pend, positions_csv=pos, output_json=out,
        now_utc=datetime(2026, 12, 15, 14, 40, tzinfo=timezone.utc), settle_wait_sec=0,
        intraday_stop_pct=0.14,
    )
    assert "STALE-STP-1" in broker.canceled
    stops = [o for o in broker.submitted if o.order_type == "STOP"]
    assert len(stops) == 1
    assert stops[0].qty == 100
    assert abs(stops[0].stop_price - 86.0) < 1e-6


def test_fed_net_liquidity_unit_normalization_and_ui_contract():
    # Build 15 weekly points: WALCL in Millions (7,000,000M = $7,000B), WTREGEN in Millions (700,000M = $700B), RRP in Billions (200B)
    base = datetime(2026, 9, 2).date()
    walcl, tga, rrp = [], [], []
    for i in range(15):
        dt = (base + timedelta(days=7 * i)).isoformat()
        # Net Liquidity rises from 6,100B ($6.100T) by +20B/week -> 6,380B ($6.380T)
        walcl.append((dt, 7_000_000.0 + i * 20_000.0))
        tga.append((dt, 700_000.0))
        rrp.append((dt, 200.0))

    res = compute_fed_net_liquidity(walcl, tga, rrp, max_weeks=52)
    assert res["status"] == "ok"
    assert res["read_only"] is True
    lt = res["latest"]
    assert lt["walcl_b"] == 7280.0
    assert lt["tga_b"] == 700.0
    assert lt["rrp_b"] == 200.0
    assert lt["net_liquidity_b"] == 6380.0
    assert lt["net_liquidity_t"] == 6.38
    assert lt["chg_4w_b"] == 80.0
    assert lt["chg_13w_b"] == 260.0
    assert lt["direction"] == "expanding"

    assert "fedNetLiquidityCard" in (ROOT / "app.js").read_text(encoding="utf-8")


def test_clawsocket_workflow_guards_and_oos_ui_contracts():
    # Verify legacy workflows skip cleanly when CLAWSOCKET unset & never use forbidden claude-fable-5-1
    mac = (ROOT / ".github" / "workflows" / "market-ai-commentary.yml").read_text(encoding="utf-8")
    skw = (ROOT / ".github" / "workflows" / "skill-weekly.yml").read_text(encoding="utf-8")
    nwf = (ROOT / ".github" / "workflows" / "news-fetch.yml").read_text(encoding="utf-8")
    ddf = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(encoding="utf-8")

    assert "CLAWSOCKET_API_KEY" in mac and "enabled=false" in mac
    assert "CLAWSOCKET_AUTO_FALLBACK" in mac
    assert "CLAWSOCKET_API_KEY" in skw and "exit 0" in skw
    assert "claude-fable-5-1" not in nwf
    assert "CLAWSOCKET_AUTO_FALLBACK" in nwf
    assert "skipping macro_cpi_ai.py cleanly" in ddf
    assert "skipping translate_news.py cleanly" in ddf

    # Verify OOS live_readiness_gates visibility in frontend & attribution JSON
    assert "live_readiness_gates" in (ROOT / "dashboard" / "mom_stop12_5.js").read_text(encoding="utf-8")
    assert "live_readiness_gates" in (ROOT / "performance.html").read_text(encoding="utf-8")
    attr = json.loads((ROOT / "dashboard" / "data" / "attribution.json").read_text(encoding="utf-8"))
    assert "live_readiness_gates" in (attr.get("reconcile_summary") or {})
