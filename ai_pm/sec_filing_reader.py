#!/usr/bin/env python3
"""$0 Official SEC EDGAR Form 8-K Material Event Radar (Strictly PIT filing_date, Zero Paid APIs).

Reads official SEC EDGAR submissions API (`data.sec.gov/submissions/CIK*.json`) for held stocks
and top S&P 500 shortlist tickers to detect high-impact corporate disclosures:
  - CRITICAL (danger): Item 4.02 (Non-Reliance / Accounting Restatement), 4.01 (Auditor Change),
                       1.03 (Bankruptcy), 3.01 (Delisting Notice), 2.06 (Material Impairment)
  - HIGH (warn)      : Item 5.02 (CEO/CFO Departure or Appointment), 2.02 (Earnings Release),
                       1.01 (Material Agreement / M&A), 2.05 (Restructuring/Layoffs), 8.01 (Other Material Events)

Persists `dashboard/data/sec_8k_alerts.json` for AI Context Packet & MCP Tool #9 (`fetch_sec_8k_alerts`).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "sec_8k_alerts.json"
CIK_CACHE = DATA_DIR / "sec_cik_map_cache.json"

SEC_UA = os.environ.get("SEC_USER_AGENT", "USQuantResearch/1.0 (contact@example.com)")

ITEM_CATALOG: Dict[str, Tuple[str, str]] = {
    "4.02": ("critical", "财报重述/原财报不可信赖 (Accounting Blowup)"),
    "4.01": ("critical", "审计师重大变更 (Auditor Change)"),
    "1.03": ("critical", "破产或接管程序 (Bankruptcy)"),
    "3.01": ("critical", "交易所退市警告 (Delisting Notice)"),
    "2.06": ("critical", "重大资产减值 (Material Impairment)"),
    "5.02": ("high", "CEO/CFO 或核心高管变动"),
    "2.02": ("high", "季度业绩/指引发布 (Earnings 8-K)"),
    "1.01": ("high", "重大商业协议或并购"),
    "2.05": ("high", "重大重组或裁员成本"),
    "8.01": ("medium", "其他重大监管/诉讼事项"),
}


def classify_8k_items(items: Iterable[str]) -> Tuple[str, List[str]]:
    """Map raw SEC 8-K item codes (e.g. ['2.02', '5.02']) to highest severity & Chinese labels."""
    sev_rank = {"info": 0, "medium": 1, "high": 2, "critical": 3}
    best = "info"
    labels: List[str] = []
    for raw in items or []:
        code = str(raw).strip()
        if code in ITEM_CATALOG:
            sv, lbl = ITEM_CATALOG[code]
            labels.append(f"Item {code}: {lbl}")
            if sev_rank[sv] > sev_rank[best]:
                best = sv
    return best, labels


def _sec_get_json(url: str, timeout: int = 12, urlopen_fn: Callable[..., Any] = urllib.request.urlopen) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": SEC_UA, "Accept-Encoding": "identity"})
    with urlopen_fn(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def load_cik_map(
    cache_path: Path = CIK_CACHE,
    urlopen_fn: Callable[..., Any] = urllib.request.urlopen,
) -> Dict[str, str]:
    """Load ticker -> 10-digit zero-padded CIK map from cache (<7d) or official SEC company_tickers.json."""
    if cache_path.exists():
        try:
            age_d = (time.time() - cache_path.stat().st_mtime) / 86400.0
            if age_d < 7.0:
                d = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(d, dict) and len(d) > 100:
                    return d
        except Exception:
            pass
    try:
        raw = _sec_get_json("https://www.sec.gov/files/company_tickers.json", urlopen_fn=urlopen_fn)
        cmap: Dict[str, str] = {}
        for rec in (raw.values() if isinstance(raw, dict) else []):
            tk = str(rec.get("ticker") or "").strip().upper()
            cik = rec.get("cik_str")
            if tk and cik is not None:
                cmap[tk] = str(int(cik)).zfill(10)
        if cmap:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cmap), encoding="utf-8")
            return cmap
    except Exception:
        pass
    return {}


def parse_recent_8k_filings(
    ticker: str,
    cik10: str,
    submissions: Dict[str, Any],
    lookback_days: int = 30,
    ref_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Extract strictly PIT Form 8-K filings within lookback_days from SEC submissions JSON."""
    today = ref_date or datetime.now(timezone.utc).date()
    cutoff = (today - timedelta(days=lookback_days)).isoformat()
    recent = ((submissions.get("filings") or {}).get("recent") or {})
    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    acc_nos = recent.get("accessionNumber") or []
    items_list = recent.get("items") or []
    docs = recent.get("primaryDocument") or []

    out: List[Dict[str, Any]] = []
    n = min(len(forms), len(dates), len(acc_nos))
    for i in range(n):
        if str(forms[i]).strip().upper() not in ("8-K", "8-K/A"):
            continue
        fdate = str(dates[i]).strip()
        if fdate < cutoff:
            continue
        raw_items = items_list[i] if i < len(items_list) else []
        if isinstance(raw_items, str):
            raw_items = [x.strip() for x in raw_items.split(",") if x.strip()]
        sev, labels = classify_8k_items(raw_items)
        if not labels:
            continue
        acc_clean = str(acc_nos[i]).replace("-", "")
        doc = str(docs[i]) if i < len(docs) else ""
        cik_int = str(int(cik10))
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_clean}/{doc}" if doc else f"https://www.sec.gov/edgar/browse/?CIK={cik10}"
        out.append({
            "ticker": ticker.upper(),
            "form": str(forms[i]).strip().upper(),
            "filing_date": fdate,
            "severity": sev,
            "items": list(raw_items),
            "summary_zh": "；".join(labels),
            "url": url,
        })
    return out


def fetch_sec_8k_alerts(
    tickers: Optional[List[str]] = None,
    lookback_days: int = 30,
    max_tickers: int = 12,
    out_path: Optional[Path] = OUT_JSON,
    urlopen_fn: Callable[..., Any] = urllib.request.urlopen,
) -> Dict[str, Any]:
    """Scan held individual stocks + top S&P 500 leaders for recent official SEC Form 8-K filings."""
    if tickers is None:
        picked: List[str] = []
        import mom_stop12_5 as m
        for fname, key in (("mom_stop12_5.json", "positions"), ("sp500_leaders.json", "x16_candidates")):
            p = DATA_DIR / fname
            if not p.exists():
                continue
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                for it in (d.get(key) or []):
                    tk = str(it.get("ticker") or "").upper()
                    if tk and tk not in m.X11_ETF_SET and tk not in picked:
                        picked.append(tk)
            except Exception:
                continue
        tickers = picked[:max_tickers]

    cmap = load_cik_map(urlopen_fn=urlopen_fn)
    events: List[Dict[str, Any]] = []
    scanned = 0
    for tk in tickers[:max_tickers]:
        cik10 = cmap.get(tk.upper())
        if not cik10:
            continue
        try:
            sub = _sec_get_json(f"https://data.sec.gov/submissions/CIK{cik10}.json", urlopen_fn=urlopen_fn)
            events.extend(parse_recent_8k_filings(tk, cik10, sub, lookback_days=lookback_days))
            scanned += 1
            time.sleep(0.15)  # Respect SEC EDGAR fair-access rate limit (<10 req/s)
        except Exception:
            continue

    sev_ord = {"critical": 0, "high": 1, "medium": 2, "info": 3}
    events.sort(key=lambda e: (sev_ord.get(e["severity"], 9), e["filing_date"]), reverse=False)
    # Sort newest filing_date first within same severity
    events.sort(key=lambda e: (sev_ord.get(e["severity"], 9), -int(e["filing_date"].replace("-", ""))))

    payload = {
        "schema": "sec_8k_alerts.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lookback_days": lookback_days,
        "tickers_scanned": scanned,
        "critical_count": sum(1 for e in events if e["severity"] == "critical"),
        "high_count": sum(1 for e in events if e["severity"] == "high"),
        "events": events[:30],
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    res = fetch_sec_8k_alerts()
    print(f"[OK] SEC EDGAR 8-K Radar -> {OUT_JSON} (scanned={res['tickers_scanned']}, events={len(res['events'])}, critical={res['critical_count']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
