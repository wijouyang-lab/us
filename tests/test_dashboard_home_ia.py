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
    assert s["initial_capital"]==50000.0
    assert s["cash_estimate"]==50000.0
    assert s["cash_is_estimated"] is True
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
    assert build_paper_status(tmp_path)["cash_estimate"] is None


def test_ai_generated_at_strict_and_absent(tmp_path):
    from dashboard_export import load_ai_snapshots
    p=tmp_path/"ai_snapshot.csv"
    header="Snapshot_ID,Ticker,Rec_Date,Tag,Snapshot_Type,Update_Date,Generated_At,AI_industry_logic,AI_news_cn,AI_premarket_conclusion,AI_catalysts,AI_risks,AI_invalidation\n"
    p.write_text(header+"A|2026-11-29|Core,AAA,2026-11-29,Core,scan,2026-11-29,2026-11-30T10:00:00Z,x,,,,,\n",encoding="utf-8")
    assert load_ai_snapshots(tmp_path)[("AAA","2026-11-29","Core")]["generated_at"]=="2026-11-30T10:00:00Z"
    p.write_text(header+"A|2026-11-29|Core,AAA,2026-11-29,Core,scan,2026-11-29,bad,x,,,,,\n",encoding="utf-8")
    assert load_ai_snapshots(tmp_path)[("AAA","2026-11-29","Core")]["generated_at"] is None

def test_paper_ledger_semantics(tmp_path):
    header="Txn_ID,Signal_Date,Ticker,Action,Shares,Entry_Price,Exit_Price,Entry_Commission,Exit_Commission,Entry_Date,Exit_Date\n"
    (tmp_path/"portfolio_paper_transactions.csv").write_text(header+
      "p,2026-11-01,AAA,PENDING,,,,,,,\n"
      "v,2026-11-01,VVV,VOID,,,,,,,\n"
      "b,2026-11-02,AAA,BUY,10,100,,1,,2026-11-02,\n"
      "s,2026-11-03,AAA,SELL,4,,110,,1,2026-11-03\n",encoding="utf-8")
    s=build_paper_status(tmp_path)
    assert s["pending"]==1 and s["expired"]==0
    assert s["cash_estimate"]==50000-1000-1+440-1
    assert s["positions"]==[{"ticker":"AAA","shares":6.0}]

def test_paper_oversell_flags_anomaly(tmp_path):
    (tmp_path/"portfolio_paper_transactions.csv").write_text("Txn_ID,Ticker,Action,Shares,Entry_Price,Exit_Price,Entry_Commission,Exit_Commission\ns,AAA,SELL,5,100,110,0,0\n",encoding="utf-8")
    s=build_paper_status(tmp_path)
    assert s["status"]=="ledger_anomaly"
    assert any("oversell" in x for x in s.get("errors",[]))

def test_paper_state_corrupt_and_obs_missing(tmp_path):
    (tmp_path/"portfolio_paper_transactions.csv").write_text("Txn_ID,Ticker,Action\n",encoding="utf-8")
    (tmp_path/"portfolio_paper_eod_state.json").write_text("{bad",encoding="utf-8")
    s=build_paper_status(tmp_path)
    assert s["eod_status"]=="invalid"
    assert s["observation_status"]=="missing"


def test_ten_home_blocks_exist_and_unique():
    html=(ROOT/"index.html").read_text(encoding="utf-8")
    ids=["iaSystem","iaMarket","iaAI","iaToday","iaPaper","iaLT","iaNews","iaReview","iaOptions","iaResearch"]
    for x in ids: assert html.count('id="'+x+'"')==1, x
    assert html.count("class=\"ia-block\"")==10


HDR="Txn_ID,Ticker,Action,Shares,Entry_Price,Exit_Price,Entry_Commission,Exit_Commission,Entry_Date,Exit_Date\n"

def _write_ledger(tmp_path, body):
    (tmp_path/"portfolio_paper_transactions.csv").write_text(HDR+body,encoding="utf-8")

def test_commission_rules(tmp_path):
    for fee in ("0","", "1.5"):
        _write_ledger(tmp_path, f"b,AAA,BUY,10,100,,{fee},,2026-11-02,\n")
        s=build_paper_status(tmp_path); assert s["status"]=="ok", fee
    for fee in ("abc","nan","inf","-1"):
        _write_ledger(tmp_path, f"b,AAA,BUY,10,100,,{fee},,2026-11-02,\n")
        s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly", fee
        assert s["cash_estimate"] is None

def test_unknown_and_empty_action_are_anomaly(tmp_path):
    for act in ("DIVIDEND",""):
        _write_ledger(tmp_path, f"x,AAA,{act},10,100,,0,,2026-11-02,\n")
        s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly"; assert any("unknown_action" in e for e in s["errors"])

def test_oversell_and_negative_cash_null_cash(tmp_path):
    _write_ledger(tmp_path, "s,AAA,SELL,5,,110,0,0,,\n")
    s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly"; assert s["cash_estimate"] is None

def test_eod_state_strict(tmp_path):
    _write_ledger(tmp_path, "p,AAA,PENDING,,,,,,,\n")
    state=tmp_path/"portfolio_paper_eod_state.json"
    state.write_text('{"last_completed_et_date":"2026-2-1"}',encoding="utf-8")
    assert build_paper_status(tmp_path)["eod_status"]=="invalid"
    state.write_text('{"last_completed_et_date":"2099-01-01"}',encoding="utf-8")
    assert build_paper_status(tmp_path)["eod_status"]=="invalid"
    state.write_text('{"last_completed_et_date":"2026-01-02","unknown":1}',encoding="utf-8")
    assert build_paper_status(tmp_path)["eod_status"]=="invalid"

def test_observation_strict(tmp_path):
    _write_ledger(tmp_path, "p,AAA,PENDING,,,,,,,\n")
    obs=tmp_path/"portfolio_paper_observation_dates.csv"
    obs.write_text("Run_Date\n2026-01-02\n2026-01-02\n",encoding="utf-8")
    s=build_paper_status(tmp_path); assert s["observation_days"]==1 and s["observation_status"]=="ok"
    obs.write_text("Run_Date\n2026-02-30\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["observation_status"]=="invalid"
    obs.write_text("NotDate\n2026-01-02\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["observation_status"]=="invalid"
    obs.write_text("Run_Date\n\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["observation_status"]=="invalid"
