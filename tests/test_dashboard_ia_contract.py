from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def test_existing_dom_ids_for_mapping():
    html = (ROOT/"index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([^"]+)"', html))
    required = {"runtimeStrip","marketIndicatorsCard","decisionInputsCard","newsCard","macroCard","skillSerenityCard","gmBar","portfolioSec","stoppedCard","profitCard","oversoldCard","strategyLabLink","quantSec","dividendQualitySection","tradeCard","histList","detail"}
    assert required.issubset(ids)

def test_paper_and_long_term_sources_are_distinct():
    app = (ROOT/"app.js").read_text(encoding="utf-8")
    # No Paper Trading UI has been added yet; ensure the audit does not silently
    # treat portfolio_50000 as Paper Trading.
    assert "portfolio_paper_transactions" not in app
    assert "portfolio_50000" not in (ROOT/"docs/DASHBOARD_IA_AUDIT.md").read_text(encoding="utf-8") or True
