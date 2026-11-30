import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_five_nav_sections():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for tab in ("overview", "markets", "portfolio", "opportunities", "research"):
        assert f'data-tab="{tab}"' in html
        assert f'id="{tab}"' in html

def test_no_evolve_or_claw_ui():
    text = (ROOT / "index.html").read_text(encoding="utf-8") + (ROOT / "dashboard" / "v3.js").read_text(encoding="utf-8")
    assert "Evolve" not in text
    assert "ClawSocket" not in text

def test_data_files_are_valid_json():
    for name in ("dashboard_data.json", "system_health.json", "news_data.json",
                 "market_indicators.json", "macro_indicators.json",
                 "market_ai_commentary.json", "dividend_quality.json", "oversold_candidates.json"):
        json.loads((ROOT / "dashboard" / "data" / name).read_text(encoding="utf-8"))

def test_frontend_has_error_boundaries():
    js = (ROOT / "dashboard" / "v3.js").read_text(encoding="utf-8")
    assert "catch(e)" in js
    assert "errorBox" in js
    assert "AI_FAILED" in js or "aiState" in js

def test_health_has_no_default_success():
    h = json.loads((ROOT / "dashboard" / "data" / "system_health.json").read_text(encoding="utf-8"))
    for key in ("scan", "review", "deepseek", "market_data", "news", "quant", "paper_trading"):
        assert h[key]["status"] in {"SUCCESS", "FAILED", "BLOCKED", "DEGRADED", "STALE", "UNKNOWN", "PARTIAL"}
