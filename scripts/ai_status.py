#!/usr/bin/env python3
"""Derive AI status from the latest scan manifest, never from old cache text."""
import csv, glob, json, os, re
from pathlib import Path
from datetime import datetime, timezone
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ai_status_core import classify

ROOT = Path(os.environ.get("AI_STATUS_ROOT", str(Path(__file__).resolve().parents[1])))
manifest_path = ROOT / "ai_run_manifest.json"
cache = ROOT / "ai_text_cache.csv"
pending = sorted(ROOT.glob("us_stocks_pending_*.csv"))
scan_date = None; requested = 0; success = 0; error = ""; model = os.environ.get("GPT_MODEL") or "deepseek-flash"
if manifest_path.exists():
    try:
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
        scan_date = m.get("last_scan_date") or None
        requested = int(m.get("requested") or 0)
        success = int(m.get("success") or 0)
        error = m.get("last_error") or ""
        model = m.get("model") or model
    except Exception:
        pass
if requested == 0 and pending:
    f = pending[-1]
    mm = re.search(r"(\d{8})", f.name)
    scan_date = scan_date or (f"{mm.group(1)[:4]}-{mm.group(1)[4:6]}-{mm.group(1)[6:]}" if mm else None)
    with f.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    requested = len(rows)
    req = ("AI_industry_logic","AI_news_cn","AI_premarket_conclusion","AI_catalysts","AI_risks","AI_invalidation")
    for r in rows:
        tag = (r.get("Tag") or "")
        need = req if tag == "Core_Dragon" else req[:1] + req[3:5]
        success += int(all((r.get(k) or "").strip() for k in need))
latest_cache = None; cache_rows = 0
if cache.exists():
    with cache.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cache_rows += 1
            d = (r.get("Update_Date") or "").strip()[:10]
            if re.match(r"^\d{4}-\d{2}-\d{2}$", d) and (latest_cache is None or d > latest_cache):
                latest_cache = d
scan_date = scan_date or datetime.now(timezone.utc).date().isoformat()
result = classify(requested, success, latest_cache, scan_date, error)
doc = {**result, "last_scan_date": scan_date, "last_scan_at": datetime.now(timezone.utc).isoformat(),
       "ai_cache_latest": latest_cache, "ai_cache_rows": cache_rows, "model": model, "ai_success": result["success"], "ai_missing": result["missing"],
       "ai_generated_at": result["generated_at"]}
if doc["status"] == "AI_STALE" and latest_cache:
    doc["last_error"] = doc.get("last_error") or "no new AI generation; old cache retained"
(ROOT / "ai_status.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: doc[k] for k in ("status","requested","success","missing","ai_generated_at","last_scan_date","ai_cache_latest","model","last_error")}, ensure_ascii=False))
