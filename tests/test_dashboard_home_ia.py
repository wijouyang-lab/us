from pathlib import Path
import csv, json
from dashboard_export import build_paper_status
from scripts.paper_trading import COLUMNS

ROOT=Path(__file__).resolve().parents[1]

def _ledger(tmp_path, rows):
    p=tmp_path/"portfolio_paper_transactions.csv"
    with p.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=COLUMNS); w.writeheader()
        for r in rows:
            w.writerow({k:r.get(k,"") for k in COLUMNS})
    return p

def _pending(t="AAA"):
    return {"Txn_ID":f"p-{t}","Ticker":t,"Action":"PENDING","Signal_Date":"2026-11-01"}

def test_paper_reader_is_read_only_and_separate():
    before={p:(ROOT/p).read_bytes() for p in ["portfolio_paper_transactions.csv","portfolio_paper_observation_dates.csv"]}
    s=build_paper_status(ROOT)
    after={p:(ROOT/p).read_bytes() for p in before}
    assert before==after
    assert s["available"] is True
    assert s["pending"]==3 and s["positions"]==[]
    assert s["initial_capital"]==50000.0 and s["cash_estimate"]==50000.0
    assert s["cash_is_estimated"] is True and s["last_eod"] is None

def test_paper_does_not_read_50000():
    src=(ROOT/"dashboard_export.py").read_text(encoding="utf-8",errors="replace")
    body=src[src.index("def build_paper_status"):src.index("def build_portfolio")]
    assert "portfolio_50000" not in body

def test_home_status_contract():
    html=(ROOT/"index.html").read_text(encoding="utf-8",errors="replace")
    app=(ROOT/"app.js").read_text(encoding="utf-8",errors="replace")
    assert 'id="aiStatusCard"' in html and 'id="paperStatusCard"' in html
    assert "ai_snapshot_date" in app and "ai_generated_at" in app
    assert "renderHomeStatus" in app
    assert "rows[i].scan_date" not in app[app.index("AI freshness"):app.index("AI freshness")+2200]

def test_missing_ledger_is_missing(tmp_path):
    s=build_paper_status(tmp_path); assert s["status"]=="ledger_missing" and s["available"] is False

def test_zero_byte_ledger_is_unreadable(tmp_path):
    (tmp_path/"portfolio_paper_transactions.csv").write_bytes(b"")
    assert build_paper_status(tmp_path)["status"]=="ledger_unreadable"

def test_header_only_is_explicit_initialized_empty(tmp_path):
    _ledger(tmp_path,[]); s=build_paper_status(tmp_path)
    assert s["status"]=="ok" and s["ledger_state"]=="initialized_empty" and s["pending"]==0

def test_schema_errors(tmp_path):
    p=tmp_path/"portfolio_paper_transactions.csv"
    p.write_text(",".join(COLUMNS[:-1])+"\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["status"]=="ledger_schema_invalid"
    p.write_text(",".join(COLUMNS+["EXTRA"])+"\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["status"]=="ledger_schema_invalid"
    p.write_text(",".join(COLUMNS)+"\n"+"x\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["status"]=="ledger_schema_invalid"
    p.write_text("Txn_ID,Ticker,Action\n"+",".join(["Txn_ID","Ticker","Action"])+"\n",encoding="utf-8")
    assert build_paper_status(tmp_path)["status"]=="ledger_schema_invalid"

def test_commission_rules(tmp_path):
    for fee in ("0","", "1.5"):
        _ledger(tmp_path,[{"Txn_ID":"b","Ticker":"AAA","Action":"BUY","Shares":"10","Entry_Price":"100","Entry_Commission":fee,"Entry_Date":"2026-11-02"}])
        assert build_paper_status(tmp_path)["status"]=="ok", fee
    for fee in ("abc","nan","inf","-1"):
        _ledger(tmp_path,[{"Txn_ID":"b","Ticker":"AAA","Action":"BUY","Shares":"10","Entry_Price":"100","Entry_Commission":fee,"Entry_Date":"2026-11-02"}])
        s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly" and s["cash_estimate"] is None, fee

def test_unknown_and_empty_action_are_anomaly(tmp_path):
    for act in ("DIVIDEND",""):
        _ledger(tmp_path,[{"Txn_ID":"x","Ticker":"AAA","Action":act,"Shares":"10","Entry_Price":"100","Entry_Commission":"0","Entry_Date":"2026-11-02"}])
        s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly"; assert any("unknown_action" in e for e in s["errors"])

def test_buy_sell_and_oversell(tmp_path):
    _ledger(tmp_path,[{"Txn_ID":"b","Ticker":"AAA","Action":"BUY","Shares":"10","Entry_Price":"100","Entry_Commission":"1","Entry_Date":"2026-11-02"},{"Txn_ID":"s","Ticker":"AAA","Action":"SELL","Shares":"4","Exit_Price":"110","Exit_Commission":"1","Exit_Date":"2026-11-03"}])
    s=build_paper_status(tmp_path); assert s["status"]=="ok" and s["cash_estimate"]==50000-1000-1+440-1 and s["positions"]==[{"ticker":"AAA","shares":6.0}]
    _ledger(tmp_path,[{"Txn_ID":"s","Ticker":"AAA","Action":"SELL","Shares":"5","Exit_Price":"110","Exit_Commission":"0","Exit_Date":"2026-11-03"}])
    s=build_paper_status(tmp_path); assert s["status"]=="ledger_anomaly" and s["cash_estimate"] is None

def test_invalid_dates_and_negative_cash(tmp_path):
    _ledger(tmp_path,[{"Txn_ID":"b","Ticker":"AAA","Action":"BUY","Shares":"10","Entry_Price":"100","Entry_Commission":"0","Entry_Date":"2026-02-30"}])
    assert build_paper_status(tmp_path)["status"]=="ledger_anomaly"
    _ledger(tmp_path,[{"Txn_ID":"b","Ticker":"AAA","Action":"BUY","Shares":"10000","Entry_Price":"100","Entry_Commission":"0","Entry_Date":"2026-11-02"}])
    s=build_paper_status(tmp_path); assert any("negative_cash" in e for e in s["errors"])

def test_duplicates(tmp_path):
    _ledger(tmp_path,[{"Txn_ID":"x","Ticker":"AAA","Action":"PENDING"},{"Txn_ID":"x","Ticker":"BBB","Action":"PENDING"}])
    s=build_paper_status(tmp_path); assert any("duplicate_txn_id" in e for e in s["errors"])
    _ledger(tmp_path,[{"Txn_ID":"","Ticker":"AAA","Action":"PENDING","Signal_Date":"2026-01-01"},{"Txn_ID":"","Ticker":"AAA","Action":"PENDING","Signal_Date":"2026-01-01"}])
    s=build_paper_status(tmp_path); assert any("duplicate_candidate" in e for e in s["errors"])
    _ledger(tmp_path,[{"Txn_ID":"","Ticker":"AAA","Action":"PENDING","Signal_Date":"2026-01-01"},{"Txn_ID":"","Ticker":"AAA","Action":"PENDING","Signal_Date":"2026-01-02"}])
    s=build_paper_status(tmp_path); assert s["status"]=="ok"


def test_ai_generated_at_strict_and_absent(tmp_path):
    from dashboard_export import load_ai_snapshots
    p=tmp_path/"ai_snapshot.csv"
    header="Snapshot_ID,Ticker,Rec_Date,Tag,Snapshot_Type,Update_Date,Generated_At,AI_industry_logic,AI_news_cn,AI_premarket_conclusion,AI_catalysts,AI_risks,AI_invalidation\n"
    p.write_text(header+"A|2026-11-29|Core,AAA,2026-11-29,Core,scan,2026-11-29,2026-11-30T10:00:00Z,x,,,,,\n",encoding="utf-8")
    assert load_ai_snapshots(tmp_path)[("AAA","2026-11-29","Core")]["generated_at"]=="2026-11-30T10:00:00Z"
    p.write_text(header+"A|2026-11-29|Core,AAA,2026-11-29,Core,scan,2026-11-29,bad,x,,,,,\n",encoding="utf-8")
    assert load_ai_snapshots(tmp_path)[("AAA","2026-11-29","Core")]["generated_at"] is None

def test_eod_state_strict(tmp_path):
    _ledger(tmp_path,[_pending()]); state=tmp_path/"portfolio_paper_eod_state.json"
    for bad in ['{"last_completed_et_date":"2026-2-1"}','{"last_completed_et_date":"2099-01-01"}','{"last_completed_et_date":"2026-01-02","unknown":1}','{bad']:
        state.write_text(bad,encoding="utf-8"); assert build_paper_status(tmp_path)["eod_status"]=="invalid"

def test_observation_strict(tmp_path):
    _ledger(tmp_path,[_pending()]); obs=tmp_path/"portfolio_paper_observation_dates.csv"
    obs.write_text("Run_Date\n2026-01-02\n2026-01-02\n",encoding="utf-8")
    s=build_paper_status(tmp_path); assert s["observation_days"]==1 and s["observation_status"]=="ok"
    for bad in ["Run_Date\n2026-02-30\n","NotDate\n2026-01-02\n","Run_Date\n\n"]:
        obs.write_text(bad,encoding="utf-8"); assert build_paper_status(tmp_path)["observation_status"]=="invalid"

def test_ten_home_blocks_exist_and_unique():
    html=(ROOT/"index.html").read_text(encoding="utf-8")
    ids=["iaSystem","iaMarket","iaAI","iaToday","iaPaper","iaLT","iaNews","iaReview","iaOptions","iaResearch"]
    for x in ids: assert html.count('id="'+x+'"')==1, x
    assert html.count("class=\"ia-block\"")==10
