import re
from pathlib import Path
import clawsocket_compat as cs

ROOT = Path(__file__).resolve().parents[1]

def test_scan_review_evolve_defaults():
    for name in ("scan.py", "review.py", "evolve.py", "ai_router.py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "deepseek-flash" in text
        assert 'or "claude-fable-5-1"' not in text
        assert 'os.getenv("GPT_MODEL", "claude' not in text

def test_dashboard_modules_defaults():
    for name in ("dashboard/fetch_news.py", "dashboard/translate_news.py",
                 "dashboard/macro_cpi_ai.py", "dashboard/market_ai_commentary.py",
                 "scripts/oversold_ai.py", "skills/run_serenity.py"):
        assert "deepseek-flash" in (ROOT / name).read_text(encoding="utf-8")

def test_clawsocket_only_deepseek_fallback():
    c = cs.ClawSocketClient(api_key="x", base_url="http://x")
    assert c._fallback_candidates("deepseek-flash") == ["deepseek-flash"]
    assert c._runtime_fallback_candidates("deepseek-flash") == []

def test_workflows_model_env():
    for name in ("scan.yml", "review.yml", "news-fetch.yml", "dashboard-data.yml",
                 "market-ai-commentary.yml", "skill-weekly.yml", "ai-model-verify.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "GPT_MODEL: deepseek-flash" in text, name
        assert "CLAWSOCKET_LIVE_MODEL: deepseek-flash" in text, name
        assert "CLAWSOCKET_AUTO_FALLBACK: \"0\"" in text, name
        assert "claude-fable-5-1" not in text, name

def test_status_integers():
    import json
    d = json.loads((ROOT / "ai_status.json").read_text(encoding="utf-8"))
    assert isinstance(d["requested"], int) and isinstance(d["success"], int) and isinstance(d["missing"], int)
    assert d["requested"] == d["success"] + d["missing"]
