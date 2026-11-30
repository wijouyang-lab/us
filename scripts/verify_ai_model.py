#!/usr/bin/env python3
"""Safe real-model verification: one Core + one Observation, temp cache only, no push."""
import csv, json, os, re, tempfile, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clawsocket_compat import ClawSocketClient

model = os.environ.get("GPT_MODEL") or "deepseek-flash"
key = os.environ.get("CLAWSOCKET_API_KEY")
base = os.environ.get("CLAWSOCKET_BASE_URL")
if not key:
    raise SystemExit("CLAWSOCKET_API_KEY missing; cannot perform real model test")
client = ClawSocketClient(api_key=key, base_url=base)
prompt = '''Return ONLY JSON, no markdown. Analyze these two stocks using only supplied facts.
Core AAPL: price 200, RSI 55, PE 30, news "no material new catalyst".
Observation XYZ: price 20, RSI 60, PE 15, news "none".
Schema: {"items":[{"ticker":"AAPL","industry_logic":"...","news_cn":"...","premarket_conclusion":"...","catalysts":"...","risks":"...","invalidation":"..."},{"ticker":"XYZ","industry_logic":"...","catalysts":"...","risks":"..."}]}
Do not invent facts. Core requires all six non-empty fields; Observation exactly three.'''
try:
    r = client.messages.create(model=model, max_tokens=4000, messages=[{"role": "user", "content": prompt}])
    txt = r.output_text or ""
    m = re.search(r"\{.*\}", txt, re.S)
    obj = json.loads(m.group(0)) if m else None
    rows = obj.get("items", []) if isinstance(obj, dict) else []
    by = {str(x.get("ticker", "")).upper(): x for x in rows if isinstance(x, dict)}
    core = by.get("AAPL", {}); obs = by.get("XYZ", {})
    core_fields = ["industry_logic","news_cn","premarket_conclusion","catalysts","risks","invalidation"]
    obs_fields = ["industry_logic","catalysts","risks"]
    success = int(all(str(core.get(k,"")).strip() for k in core_fields)) + int(all(str(obs.get(k,"")).strip() for k in obs_fields))
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "ai_text_cache.csv"
        cols = ["Ticker","Update_Date","AI_industry_logic","AI_news_cn","AI_premarket_conclusion","AI_catalysts","AI_risks","AI_invalidation"]
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
            for tk, src in [("AAPL", core), ("XYZ", obs)]:
                w.writerow({"Ticker": tk, "Update_Date": "2026-11-30", **{f"AI_{k}": src.get(k, "") for k in core_fields}})
        readback = list(csv.DictReader(path.open(encoding="utf-8")))
        consistent = len(readback) == 2 and all(r["Ticker"] in ("AAPL","XYZ") for r in readback)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    out = {"requested": 2, "success": success, "missing": 2-success, "requested_model": model,
           "actual_model": getattr(client, "last_model_used", None), "protocol": getattr(client, "last_protocol", None),
           "core_fields": {k: bool(str(core.get(k,"")).strip()) for k in core_fields},
           "obs_fields": {k: bool(str(obs.get(k,"")).strip()) for k in obs_fields},
           "temp_cache_rows": len(readback), "temp_cache_consistent": consistent, "temp_cache_sha256": digest}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if success != 2 or not consistent: raise SystemExit(1)
except SystemExit:
    raise
except Exception as e:
    print(json.dumps({"requested": 2, "success": 0, "missing": 2, "requested_model": model, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False, indent=2))
    raise SystemExit(1)
