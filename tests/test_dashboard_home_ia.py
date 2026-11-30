from pathlib import Path
import json
from dashboard_export import build_paper_status

ROOT=Path(__file__).resolve().parents[1]

def test_paper_reader_is_read_only_and_separate():
    before={p:(ROOT/p).read_bytes() for p in ["portfolio_paper_transactions.csv","portfolio_paper_observation_dates.csv"]}
    s=build_paper_status(ROOT)
    after={p:(ROOT/p).read_bytes() for p in before}
    assert before==after
    assert s["available"] is True
    assert s["pending"]==3
    assert s["positions"]==[]
    assert s["cash"]==50000.0
    assert s["last_eod"] is None

def test_paper_does_not_read_50000():
    src=(ROOT/"dashboard_export.py").read_text(encoding="utf-8", errors="replace")
    start=src.index("def build_paper_status")
    end=src.index("def build_portfolio",start)
    body=src[start:end]
    assert "portfolio_50000" not in body
    assert "portfolio_paper_transactions.csv" in body

def test_home_status_contract():
    html=(ROOT/"index.html").read_text(encoding="utf-8", errors="replace")
    app=(ROOT/"app.js").read_text(encoding="utf-8", errors="replace")
    assert 'id="aiStatusCard"' in html and 'id="paperStatusCard"' in html
    assert "ai_snapshot_date" in app and "ai_generated_at" in app
    assert "renderHomeStatus" in app
    assert "rows[i].scan_date" not in app[app.index("AI freshness"):app.index("AI freshness")+2200]
    assert "暂无有效 AI 分析" in app

def test_empty_paper_is_safe(tmp_path):
    assert build_paper_status(tmp_path)["available"] is False
    assert build_paper_status(tmp_path)["cash"] is None
