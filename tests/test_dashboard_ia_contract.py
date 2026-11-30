from pathlib import Path
import csv, re

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {"runtimeStrip","gmBar","marketIndicatorsCard","macroCard","skillSerenityCard","newsCard","portfolioSec","stoppedCard","profitCard","tradeCard","review","histList","oversoldCard","strategyLabLink","quantSec","dividendQualitySection","decisionInputsCard","detail"}

def rows():
    with (ROOT/"dashboard_ia_section_map.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))

def test_every_section_has_one_destination():
    r=rows(); ids=[x["current_id"] for x in r]
    assert len(ids)==len(set(ids))==18
    assert set(ids)==SECTIONS
    assert {x["new_group"] for x in r} == {
        "Runtime","Market Overview","Market News","Long-Term Account",
        "Options Summary","Strategy Review","Research Center / status",
        "Research Center","Stock Detail"}

def test_trade_card_has_exactly_one_group():
    r=[x for x in rows() if x["current_id"]=="tradeCard"]
    assert len(r)==1 and r[0]["new_group"]=="Options Summary"

def test_paper_and_long_term_are_separated():
    doc=(ROOT/"docs/DASHBOARD_IA_AUDIT.md").read_text(encoding="utf-8")
    assert "portfolio_paper_transactions.csv" in doc
    assert "portfolio_50000_*" in doc
    assert "never read `portfolio_50000_*`" in doc or "never read `portfolio_50000_*` or" in doc
    assert "or True" not in doc

def test_underlying_data_files_are_preserved():
    required=["portfolio_paper_transactions.csv","portfolio_paper_observation_dates.csv","quant_factor_price_history.csv","portfolio_50000_transactions.csv"]
    for name in required:
        assert (ROOT/name).exists(), name

def test_ai_contract_does_not_use_scan_date():
    doc=(ROOT/"docs/DASHBOARD_IA_AUDIT.md").read_text(encoding="utf-8")
    section=doc[doc.index("## 4. Data contracts"):doc.index("## 5. Implementation plan")]
    assert "No `scan_date`" in section
    assert "ai_snapshot_date" in section
