"""Unit tests for US Policy & Central Bank Radar + 10-Sector ETF Rotation Heatmap."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from dashboard.build_sector_rotation import build_sector_rotation
from dashboard.fetch_policy_radar import (
    classify_policy_tags,
    compute_next_fomc,
    parse_rss_items,
)

ROOT = Path(__file__).resolve().parents[1]


def test_policy_rss_parser_tagging_and_fomc_countdown():
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Federal Reserve issues FOMC statement on interest rates</title>
        <link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm</link>
        <pubDate>Wed, 09 Dec 2026 19:00:00 GMT</pubDate>
        <description><![CDATA[<p>FOMC decision details.</p>]]></description>
      </item>
      <item>
        <title>White House announces new tariff policy on imports</title>
        <link>https://example.com/tariff</link>
        <pubDate>Tue, 15 Dec 2026 14:30:00 GMT</pubDate>
        <description>Tariff details</description>
      </item>
    </channel></rss>"""
    items = parse_rss_items(xml, category="fed_monetary", source_label="美联储", limit=5)
    assert len(items) == 2
    assert items[0]["date"] == "2026-12-15"  # sorted newest first
    assert "关税贸易" in items[0]["tags"]
    assert "白宫财政" in items[0]["tags"]
    assert "货币政策" in classify_policy_tags("Powell speech on rate cut", "fed_speeches")

    fomc = compute_next_fomc(datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc))
    assert fomc["next_date"] == "2027-01-27"
    assert fomc["prev_date"] == "2026-12-09"
    assert fomc["days_until"] == 41


def test_sector_rotation_builds_all_10_spdr_sectors_locally():
    res = build_sector_rotation(ROOT / "quant_factor_price_history.csv")
    assert res["status"] == "ok"
    assert res["read_only"] is True
    assert len(res["sectors"]) == 10
    tickers = {s["ticker"] for s in res["sectors"]}
    assert tickers == {"XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ"}
    assert res["summary"]["def_vs_cyc_63d_pct"] is not None
    assert res["spy_benchmark"]["close"] > 0


def test_policy_and_sector_frontend_and_workflow_wiring():
    idx = (ROOT / "index.html").read_text(encoding="utf-8")
    tabs = (ROOT / "dashboard" / "ui_tabs.js").read_text(encoding="utf-8")
    js = (ROOT / "dashboard" / "policy_and_sectors.js").read_text(encoding="utf-8")
    wf = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(encoding="utf-8")

    assert "dashboard/policy_and_sectors.js" in idx
    assert "policyRadarCard" in tabs and "sectorRotationCard" in tabs
    assert "policy_radar.json" in js and "sector_rotation.json" in js
    assert "fetch_policy_radar.py" in wf and "build_sector_rotation.py" in wf
    assert "policy_radar\\.json" in wf and "sector_rotation\\.json" in wf

    # Generated JSONs are valid and populated
    pr = json.loads((ROOT / "dashboard" / "data" / "policy_radar.json").read_text(encoding="utf-8"))
    sr = json.loads((ROOT / "dashboard" / "data" / "sector_rotation.json").read_text(encoding="utf-8"))
    assert pr["count"] >= 10
    assert len(sr["sectors"]) == 10
