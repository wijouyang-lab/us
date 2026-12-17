"""Unit tests for US Policy & Central Bank Radar + 10-Sector ETF Rotation Heatmap."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from dashboard.build_sector_rotation import build_sector_rotation
from dashboard.build_sp500_leaders import build_sp500_leaders
from dashboard.fetch_policy_radar import (
    classify_policy_impact,
    classify_policy_tags,
    compute_next_fomc,
    enrich_titles_zh,
    parse_rss_items,
)
import shadow_race as sr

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
    assert classify_policy_impact("Federal Reserve issues FOMC statement", "fed_monetary") == "high"
    assert classify_policy_impact("White House announces new tariff", "whitehouse_tariff") == "high"
    assert classify_policy_impact("SEC announces workshop", "sec_regulatory") == "medium"

    # Offline cache enrichment (zero network in unit test)
    import tempfile, hashlib
    base = ROOT / ".pytest_tmp"; base.mkdir(exist_ok=True)
    tmp_cache = Path(tempfile.mkdtemp(dir=base)) / "zh_cache.json"
    h = hashlib.sha1(items[0]["title"].encode("utf-8")).hexdigest()[:16]
    tmp_cache.write_text(json.dumps({h: "白宫宣布新关税政策"}), encoding="utf-8")
    enrich_titles_zh(items, cache_path=tmp_cache, allow_network=False)
    assert items[0]["title_zh"] == "白宫宣布新关税政策"

    fomc = compute_next_fomc(datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc))
    assert fomc["next_date"] == "2027-01-27"
    assert fomc["prev_date"] == "2026-12-09"
    assert fomc["days_until"] == 41


def test_sector_rotation_kritzman_ar_and_sp500_leaders():
    res = build_sector_rotation(ROOT / "quant_factor_price_history.csv")
    assert res["status"] == "ok"
    assert res["read_only"] is True
    assert len(res["sectors"]) == 10
    tickers = {s["ticker"] for s in res["sectors"]}
    assert tickers == {"XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ"}
    assert res["summary"]["def_vs_cyc_63d_pct"] is not None
    assert res["spy_benchmark"]["close"] > 0

    ar = res["absorption_ratio"]
    assert ar["status"] == "ok"
    assert ar["assets_count"] >= 10
    assert 0.0 < ar["latest"]["ar_pct"] <= 100.0
    assert len(ar["series"]) >= 10

    ldr = build_sp500_leaders(ROOT / "quant_factor_price_history.csv", ROOT / "sp500_constituents.csv")
    assert ldr["status"] == "ok"
    assert len(ldr["x16_candidates"]) == 20
    assert len(ldr["bear_resilient"]) >= 5
    assert all(x["above_sma200"] for x in ldr["bear_resilient"])


def test_policy_and_sector_frontend_and_workflow_wiring():
    idx = (ROOT / "index.html").read_text(encoding="utf-8")
    tabs = (ROOT / "dashboard" / "ui_tabs.js").read_text(encoding="utf-8")
    js = (ROOT / "dashboard" / "policy_and_sectors.js").read_text(encoding="utf-8")
    wf = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(encoding="utf-8")

    assert "dashboard/policy_and_sectors.js" in idx
    assert "policyRadarCard" in tabs and "sectorRotationCard" in tabs and "sp500LeadersCard" in tabs
    assert "policy_radar.json" in js and "sector_rotation.json" in js and "sp500_leaders.json" in js
    assert "kritzmanArBox" in js and "title_zh" in js
    assert "fetch_policy_radar.py" in wf and "build_sector_rotation.py" in wf and "build_sp500_leaders.py" in wf
    assert "sp500_leaders\\.json" in wf and "policy_zh_cache\\.json" in wf
    assert "X16_THERM_AR" in [sid for sid, _, _ in sr.RACE_STRATEGIES]

    # Generated JSONs are valid and populated
    pr = json.loads((ROOT / "dashboard" / "data" / "policy_radar.json").read_text(encoding="utf-8"))
    sr_d = json.loads((ROOT / "dashboard" / "data" / "sector_rotation.json").read_text(encoding="utf-8"))
    ld_d = json.loads((ROOT / "dashboard" / "data" / "sp500_leaders.json").read_text(encoding="utf-8"))
    assert pr["count"] >= 10 and pr.get("zh_translated_count", 0) >= 10
    assert len(sr_d["sectors"]) == 10 and sr_d["absorption_ratio"]["status"] == "ok"
    assert len(ld_d["x16_candidates"]) == 20
