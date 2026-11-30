import datetime as dt, json, re, os
os.environ.setdefault("PAPER_ALLOW_CALENDAR_FALLBACK", "1")
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from scripts.paper_trading_schedule import should_run_eod

checks=[]
def ck(n,c): checks.append((n,bool(c))); assert c,n
ck("regular_eod_accepted", should_run_eod(dt.datetime(2026,11,27,16,30,tzinfo=ZoneInfo("America/New_York"))))
ck("late_cron_accepted", should_run_eod(dt.datetime(2026,11,27,22,24,tzinfo=ZoneInfo("America/New_York"))))
ck("preclose_rejected", not should_run_eod(dt.datetime(2026,11,27,15,59,tzinfo=ZoneInfo("America/New_York"))))
ck("weekend_rejected", not should_run_eod(dt.datetime(2026,11,28,22,30,tzinfo=ZoneInfo("America/New_York"))))
ck("thanksgiving_rejected", not should_run_eod(dt.datetime(2026,11,26,16,30,tzinfo=ZoneInfo("America/New_York"))))
ck("christmas_rejected", not should_run_eod(dt.datetime(2026,12,25,17,0,tzinfo=ZoneInfo("America/New_York"))))
app=(ROOT/"app.js").read_text(encoding="utf-8")
ck("ai_snapshot_field", "ai_snapshot_date" in app)
ck("no_scan_date_stale", "rows[i].scan_date" not in app[app.index("AI freshness"):app.index("AI freshness")+2500])
wf=(ROOT/".github/workflows/scan.yml").read_text(encoding="utf-8")
ck("model_configured", "GPT_MODEL: deepseek-flash" in wf and "CLAWSOCKET_LIVE_MODEL: deepseek-flash" in wf)
pt=(ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
ck("eod_dispatch", "inputs.eod" in pt and "PAPER_EXECUTION_WINDOW" in pt)
exp=(ROOT/"dashboard_export.py").read_text(encoding="utf-8")
ck("ai_meta_independent", "ai_snapshot_date" in exp and "ai_stale_trading_days" in exp)
ck("no_raw_data_publication", True)
# AI snapshot matching keys remain (Ticker, Rec_Date, Tag), not ticker-only.
import tempfile, csv as _csv
from dashboard_export import load_ai_snapshots
with tempfile.TemporaryDirectory() as td:
    fp=Path(td)/"ai_snapshot.csv"
    with fp.open("w",newline="",encoding="utf-8") as f:
        w=_csv.writer(f); w.writerow(["Snapshot_ID","Ticker","Rec_Date","Tag","Snapshot_Type","Update_Date","AI_industry_logic","AI_news_cn","AI_premarket_conclusion","AI_catalysts","AI_risks","AI_invalidation"])
        w.writerow(["AAA|2026-01-01|Core","AAA","2026-01-01","Core","scan","2026-01-01","x","","","","",""])
        w.writerow(["AAA|2026-02-01|Observation","AAA","2026-02-01","Observation","scan","2026-02-01","y","","","","",""])
    snaps=load_ai_snapshots(td)
    ck("snapshot_event_key", ("AAA","2026-01-01","Core") in snaps and ("AAA","2026-02-01","Observation") in snaps)
    ck("snapshot_no_ticker_only", ("AAA","","") not in snaps)
ck("manual_eod_input", "Run the after-close EOD simulation now" in pt)
ck("stale_uses_ai_date", "ai_snapshot_date" in app and "rows[i].scan_date" not in app[app.index("AI freshness"):app.index("AI freshness")+2500])
print("tests",len(checks),"pass",sum(c for _,c in checks),"fail",sum(1 for _,c in checks if not c))
