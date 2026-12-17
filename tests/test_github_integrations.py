"""Unit tests for the 5-in-1 Open-Source GitHub Integrations:
  1. Vendored TradingView Lightweight Charts v5 + lw_charts_bridge.js wiring
  2. SEC EDGAR Form 4 & Form 13F-HR XML parsers (offline fixtures)
  3. QuantStats institutional risk metrics & correlation matrix (cadence-calibrated)
  4. $0 Multi-channel mobile push alert dispatcher (ntfy/Bark/Telegram/Discord/PushPlus)
  5. RFC 5545 Macro & FOMC Calendar .ics generator + CI whitelist guard
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from dashboard.build_macro_calendar_ics import build_macro_calendar_ics
from dashboard.fetch_sec_smart_money import parse_13f_infotable_xml, parse_form4_xml
from notifications.alert_dispatcher import configured_channels, notify_broker_execution, notify_kill_switch, send_alert
from scripts.build_attribution import compute_correlation_matrix, compute_quantstats_metrics

ROOT = Path(__file__).resolve().parent.parent


def test_vendored_lightweight_charts_and_wiring():
    bundle = ROOT / "dashboard" / "vendor" / "lightweight-charts.standalone.production.js"
    notice = ROOT / "dashboard" / "vendor" / "LIGHTWEIGHT_CHARTS_NOTICE.txt"
    bridge = ROOT / "dashboard" / "lw_charts_bridge.js"
    assert bundle.exists() and bundle.stat().st_size > 100_000
    assert notice.exists() and "TradingView" in notice.read_text(encoding="utf-8")
    assert bridge.exists() and "renderMultiLine" in bridge.read_text(encoding="utf-8")
    for page in ("index.html", "strategy_lab.html", "performance.html"):
        txt = (ROOT / page).read_text(encoding="utf-8")
        assert "lightweight-charts.standalone.production.js" in txt, page
        assert "lw_charts_bridge.js" in txt, page


def test_sec_form4_and_13f_xml_parsers():
    f4_xml = b"""<?xml version="1.0"?>
    <ownershipDocument>
      <reportingOwner>
        <reportingOwnerId><rptOwnerName>Jane Doe</rptOwnerName></reportingOwnerId>
        <reportingOwnerRelationship>
          <isOfficer>1</isOfficer>
          <officerTitle>Chief Executive Officer</officerTitle>
        </reportingOwnerRelationship>
      </reportingOwner>
      <nonDerivativeTable>
        <nonDerivativeTransaction>
          <transactionDate><value>2026-12-05</value></transactionDate>
          <transactionCoding><transactionCode>P</transactionCode></transactionCoding>
          <transactionAmounts>
            <transactionShares><value>5000</value></transactionShares>
            <transactionPricePerShare><value>120.50</value></transactionPricePerShare>
          </transactionAmounts>
        </nonDerivativeTransaction>
        <nonDerivativeTransaction>
          <transactionDate><value>2026-12-06</value></transactionDate>
          <transactionCoding><transactionCode>A</transactionCode></transactionCoding>
          <transactionAmounts>
            <transactionShares><value>1000</value></transactionShares>
            <transactionPricePerShare><value>0</value></transactionPricePerShare>
          </transactionAmounts>
        </nonDerivativeTransaction>
      </nonDerivativeTable>
    </ownershipDocument>"""
    txns = parse_form4_xml(f4_xml, "AAPL", "2026-12-07", "https://www.sec.gov/test")
    assert len(txns) == 1
    assert txns[0]["action"] == "BUY"
    assert txns[0]["shares"] == 5000
    assert txns[0]["value_usd"] == 602500.0
    assert txns[0]["role"] == "Chief Executive Officer"

    xml_13f = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <cusip>037833100</cusip>
        <value>60000000000</value>
        <shrsOrPrnAmt><sshPrnamt>300000000</sshPrnamt></shrsOrPrnAmt>
      </infoTable>
      <infoTable>
        <nameOfIssuer>COCA COLA CO</nameOfIssuer>
        <cusip>191216100</cusip>
        <value>25000000000</value>
        <shrsOrPrnAmt><sshPrnamt>400000000</sshPrnamt></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""
    total_usd, holdings = parse_13f_infotable_xml(xml_13f, top_n=5)
    assert total_usd == 85_000_000_000.0
    assert len(holdings) == 2
    assert holdings[0]["issuer"] == "Apple Inc"
    assert abs(holdings[0]["weight_pct"] - 70.59) < 0.1


def test_quantstats_metrics_and_correlation_matrix():
    dates = pd.date_range("2026-01-05", periods=48, freq="7D")
    nav_a = [{"date": d.strftime("%Y-%m-%d"), "nav": round(50000 * (1.004 ** i) * (1.0 + (0.01 if i % 2 == 0 else -0.005)), 2)} for i, d in enumerate(dates)]
    nav_b = [{"date": d.strftime("%Y-%m-%d"), "nav": round(50000 * (1.001 ** i) * (1.0 + (-0.008 if i % 3 == 0 else 0.006)), 2)} for i, d in enumerate(dates)]
    spy_rets = pd.Series([p["nav"] for p in nav_b], index=[p["date"] for p in nav_b]).pct_change().dropna()
    m = compute_quantstats_metrics("X16_THERM", nav_a, spy_rets)
    assert m["cadence"] == "weekly"
    assert 0.0 < m["ann_vol_pct"] < 40.0
    assert m["sortino"] > 0
    assert m["omega"] > 1.0
    assert m["var_95_pct"] < 0 and m["cvar_95_pct"] <= m["var_95_pct"]
    cm = compute_correlation_matrix({"X16_THERM": nav_a, "SPY": nav_b})
    assert cm["labels"] == ["X16_THERM", "SPY"]
    assert cm["matrix"][0][0] == 1.0


def test_mobile_alert_dispatcher_noop_and_mock_send():
    assert configured_channels({}) == []
    res_noop = send_alert("Test", "Hello", env={})
    assert res_noop["skipped"] is True and res_noop["sent"] == 0

    env = {"NTFY_TOPIC": "secret-topic-123", "BARK_URL": "https://api.day.app/demo"}
    assert configured_channels(env) == ["ntfy", "bark"]
    with patch("notifications.alert_dispatcher._post_raw", return_value=True) as mock_post:
        res = send_alert("Kill Switch", "Test body", priority="urgent", env=env)
        assert res["sent"] == 2
        assert res["channels"]["ntfy"] == "ok"
        assert res["channels"]["bark"] == "ok"
        assert mock_post.call_count == 2

    # Ensure convenience wrappers gracefully skip when unconfigured
    with patch.dict("os.environ", {}, clear=True):
        assert notify_kill_switch(["STALE_DATA"], "2026-12-17")["skipped"] is True
        assert notify_broker_execution("2026-12-17", "alpaca_paper", ["BUY UUP 10"], 50300.0)["skipped"] is True


def test_macro_calendar_ics_and_workflow_whitelists(tmp_path):
    mock_macro = tmp_path / "macro.json"
    mock_macro.write_text(json.dumps({
        "items": [
            {"key": "cpi_yoy", "name": "未季调CPI年率", "value": 3.7, "unit": "%", "date": "2026-11-01",
             "release_rule": "每月约12日", "next_release_et": "2027-01-13 08:30 ET", "next_release_bj": "2027-01-13 21:30 北京"}
        ]
    }), encoding="utf-8")
    out_ics = tmp_path / "cal.ics"
    info = build_macro_calendar_ics(macro_json=mock_macro, out_ics=out_ics, ref_date=date(2026, 12, 17))
    assert info["events"] >= 9
    txt = out_ics.read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in txt and "END:VCALENDAR" in txt
    assert "BEGIN:VALARM" in txt and "CPI" in txt and "FOMC" in txt

    wf = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(encoding="utf-8")
    for fname in ("sec_smart_money.json", "us_macro_calendar.ics"):
        assert fname in wf
        assert wf.count(fname.replace(".", r"\.")) >= 1 or wf.count(fname) >= 3


def test_dashboard_export_preserves_fed_net_liquidity():
    import dashboard_export as de
    mi = de._read_macro_indicators(ROOT)
    assert isinstance(mi, dict)
    fl = mi.get("fed_net_liquidity")
    assert isinstance(fl, dict) and fl.get("status") == "ok"
    assert len(fl.get("series") or []) >= 20
    assert any(it.get("next_release_bj") for it in (mi.get("items") or []))


def test_macro_risk_radar_and_catalyst_timeline_and_theme(tmp_path):
    from dashboard.build_catalyst_timeline import build_catalyst_timeline, third_friday
    from dashboard.build_macro_risk_radar import classify_hy_oas, classify_vix_term, classify_yield_curve

    assert classify_hy_oas(5.5)["level"] == "danger"
    assert classify_hy_oas(3.1)["level"] == "ok"
    assert classify_yield_curve(-0.2)["level"] == "danger"
    assert classify_vix_term(1.05)["level"] == "danger"
    assert classify_vix_term(0.85)["level"] == "ok"

    # Quad witching Dec 2026 = Dec 18, 2026
    assert third_friday(2026, 12) == date(2026, 12, 18)

    out_cat = tmp_path / "cat.json"
    res = build_catalyst_timeline(
        macro_json=ROOT / "dashboard" / "data" / "macro_indicators.json",
        out_json=out_cat,
        ref_date=date(2026, 12, 17),
        horizon_days=45,
        fetch_earnings=False,
    )
    assert res["count"] >= 6
    assert any(e["category"] == "opex" and e["date"] == "2026-12-18" for e in res["events"])
    assert any(e["category"] == "fomc" and e["date"] == "2027-01-27" for e in res["events"])

    # Theme & Ops Health + Cyber Terminal Ambience wired on all 3 pages + dual-equity card on performance.html
    for page in ("index.html", "strategy_lab.html", "performance.html"):
        txt = (ROOT / page).read_text(encoding="utf-8")
        assert "ops_health_and_theme.js" in txt, page
        assert "cyber_theme.js" in txt, page
    assert "dualEquityCard" in (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "cy-live-dot" in (ROOT / "dashboard" / "cyber_theme.js").read_text(encoding="utf-8")

    wf = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(encoding="utf-8")
    for fname in ("macro_risk_radar.json", "catalyst_timeline.json", "news_data.json", "news_zh_cache.json"):
        assert wf.count(fname) >= 3
    assert "git add dashboard/data/news_data.json" in wf
    assert "age_h >= 0.45" in wf


def test_hawkish_fed_speech_and_news_sentiment_classification():
    from dashboard.fetch_news import classify_macro_news_sentiment
    assert classify_macro_news_sentiment("美联储第二次加息25基点，点阵图转鹰，预示明年加息2-3次") == "bearish"
    assert classify_macro_news_sentiment("Fed raises rates, sees more hikes coming; Warsh says inflation is too high") == "bearish"
    assert classify_macro_news_sentiment("Fed Raises Interest Rates Despite Trump's Call for a Cut") == "bearish"
    assert classify_macro_news_sentiment("US Treasury's Bessent announces new Iran sanctions") == "bearish"
    assert classify_macro_news_sentiment("Fed delivers 25bps rate cut and turns dovish, yields ease") == "bullish"
    assert classify_macro_news_sentiment("美联储宣布降息25基点，点阵图转鸽，美股大涨") == "bullish"
    app_txt = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "点阵图转鹰" in app_txt and "raises interest rates" in app_txt
    ops_txt = (ROOT / "dashboard" / "ops_health_and_theme.js").read_text(encoding="utf-8")
    assert "sysDockBtn" in ops_txt and "sysAlertBeacon" in ops_txt and "sysTelemetryDrawer" in ops_txt
    cy_txt = (ROOT / "dashboard" / "cyber_theme.js").read_text(encoding="utf-8")
    assert "cyCommandHud" in cy_txt and "cyCanvas" in cy_txt and "cyClkNy" in cy_txt


def test_ibkr_migration_drill_and_weekly_report(tmp_path):
    from scripts.generate_weekly_report import build_weekly_report
    from scripts.ibkr_migration_drill import run_ibkr_migration_drill

    drill = run_ibkr_migration_drill()
    assert drill["passed"] is True
    assert drill["orders_rehearsed"] == 3
    assert all(drill["checks"].values())

    rep = build_weekly_report(
        out_md=tmp_path / "weekly.md",
        out_json=tmp_path / "weekly.json",
        notify=False,
    )
    assert (tmp_path / "weekly.md").exists()
    assert (tmp_path / "weekly.json").exists()
    assert "X16_THERM" in rep["markdown"]
    perf_txt = (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "crisisReplayOut" in perf_txt
    assert "whatIfStressCard" in perf_txt
    assert "weeklyReportCard" in perf_txt
    assert "chaosDrillCard" in perf_txt


def test_chaos_drill_8_scenarios_and_stock_xray_and_review_weekly_wiring(tmp_path):
    from scripts.chaos_drill import run_chaos_drill

    rep = run_chaos_drill(out_path=tmp_path / "chaos.json")
    assert rep["passed"] is True
    assert rep["passed_count"] == 8 and rep["total_count"] == 8
    assert (tmp_path / "chaos.json").exists()

    rev_wf = (ROOT / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8")
    assert "generate_weekly_report.py --friday-notify" in rev_wf
    assert "dashboard/data/weekly_report.json" in rev_wf

    idx_txt = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "stock_xray_modal.js" in idx_txt
    assert "openStockXray" in (ROOT / "dashboard" / "stock_xray_modal.js").read_text(encoding="utf-8")
    assert "momExportCsvBtn" in (ROOT / "dashboard" / "mom_stop12_5.js").read_text(encoding="utf-8")

