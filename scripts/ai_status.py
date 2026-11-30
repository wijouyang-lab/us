#!/usr/bin/env python3
"""Derive per-stock AI freshness from cache vs latest scan date. No text generation."""
import csv, glob, json, re
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
cache = ROOT / "ai_text_cache.csv"
pending = sorted(ROOT.glob("us_stocks_pending_*.csv"))
scan_date = None
if pending:
    m = re.search(r"(\d{8})", pending[-1].name)
    if m:
        d = m.group(1); scan_date = f"{d[:4]}-{d[4:6]}-{d[6:]}"
latest = None; rows = 0
if cache.exists():
    with cache.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows += 1
            d = (r.get("Update_Date") or "").strip()[:10]
            if re.match(r"^\d{4}-\d{2}-\d{2}$", d) and (latest is None or d > latest):
                latest = d
scan_date = scan_date or datetime.now(timezone.utc).date().isoformat()
status = "AI_CURRENT" if latest == scan_date else ("AI_STALE" if latest else "AI_FAILED")
doc = {"status": status, "last_scan_date": scan_date, "last_scan_at": datetime.now(timezone.utc).isoformat(),
       "ai_generated_at": latest, "ai_cache_rows": rows, "ai_success": 1 if status == "AI_CURRENT" else 0,
       "ai_missing": 0 if status == "AI_CURRENT" else 1,
       "last_error": "" if status == "AI_CURRENT" else
       ("AI cache did not advance to latest scan date; check scan AI model/API logs" if latest else "no AI text cache")}
(ROOT / "ai_status.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(doc, ensure_ascii=False))
