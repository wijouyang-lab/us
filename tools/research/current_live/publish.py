#!/usr/bin/env python3
"""Publish watchlist+paper JSON with SHA-256 for the page; no trading."""
import json, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
ART=ROOT/"artifacts/current_us_selection_forward_v1"
D=ROOT/"dashboard/data"
D.mkdir(parents=True,exist_ok=True)
w=json.loads((ART/"watchlist_data.json").read_text())
p=json.loads((ART/"paper_portfolio.json").read_text())
w["paper"]=p; w["stale"]=bool(p.get("stale",False))
b=json.dumps(w,separators=(",",":")).encode()
(D/"current_watch.json").write_bytes(b)
(D/"current_watch.sha256").write_text(hashlib.sha256(b).hexdigest())
print(len(w.get("signals",[])),len(p.get("positions",[])),hashlib.sha256(b).hexdigest())
