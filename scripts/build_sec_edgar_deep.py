#!/usr/bin/env python3
"""Official SEC EDGAR Deep Fundamentals & 8-K/Form 4 Harvester ($0 Free Official SEC API).

Inspired by `dgunning/edgartools` & `OneWave-AI/sec-filing-puller`:
  - Connects directly to official SEC EDGAR REST APIs (`data.sec.gov/submissions` & `companyfacts` XBRL)
    with zero paid API keys, zero web scraping, and zero pandas-3.0 dependency bloat.
  - Extracts latest 10-Q/10-K revenue YoY growth, net margin, operating cash flow, free cash flow,
    latest 8-K material event items, and 90-day Form 4 filing activity for live stock holdings +
    S&P 500 leadership bellwethers.
  - Feeds a clean institutional fundamental digest into `ai_pm/context_builder.py` -> AI Committee
    (Buffett / Druckenmiller / Burry Roundtable) and mounts on `ai_desk.html`.
  - Strictly read-only research telemetry; NEVER touches X16_THERM or production CSV ledgers.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
OUT_PATH = DATA_DIR / "sec_edgar_deep.json"
TICKER_MAP_CACHE = DATA_DIR / "_sec_company_tickers_cache.json"

SEC_UA = "USQuantResearchDesk/2.0 (admin@usquantresearch.org)"
_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": SEC_UA,
    "Accept": "application/json",
})
CORE_BELLWETHERS = ["NVDA", "AAPL", "MSFT", "GOOGL", "META", "AMZN", "LLY", "AVGO"]

ITEM_DESC_ZH = {
    "1.01": "重大协议签署",
    "1.02": "重大协议终止",
    "2.02": "业绩/财报发布",
    "2.03": "直接财务义务/融资",
    "2.05": "裁员/重组计划",
    "2.06": "重大资产减值",
    "3.01": "退市/合规警示",
    "4.01": "更换审计师",
    "4.02": "财报重述预警",
    "5.02": "高管/董事变动",
    "5.07": "股东大会表决",
    "7.01": "FD 公平披露",
    "8.01": "其他重大事项",
    "9.01": "财务报表与附件",
}


def _http_get_json(url: str, timeout: int = 18) -> Optional[Dict[str, Any]]:
    try:
        r = _SESSION.get(url, timeout=timeout)
        if r.status_code == 200:
            return r.json()
        return None
    except Exception:
        return None


def _load_ticker_to_cik() -> Dict[str, Tuple[str, str]]:
    """Map uppercase ticker -> (10-digit zero-padded CIK, company title)."""
    raw: Optional[Dict[str, Any]] = None
    if TICKER_MAP_CACHE.exists():
        age_h = (time.time() - TICKER_MAP_CACHE.stat().st_mtime) / 3600.0
        if age_h < 168.0:
            try:
                raw = json.loads(TICKER_MAP_CACHE.read_text(encoding="utf-8"))
            except Exception:
                raw = None
    if raw is None:
        raw = _http_get_json("https://www.sec.gov/files/company_tickers.json", timeout=20)
        if raw:
            try:
                TICKER_MAP_CACHE.write_text(json.dumps(raw), encoding="utf-8")
            except Exception:
                pass
    out: Dict[str, Tuple[str, str]] = {}
    if isinstance(raw, dict):
        for v in raw.values():
            if not isinstance(v, dict):
                continue
            tk = str(v.get("ticker") or "").upper().strip()
            cik = v.get("cik_str")
            title = str(v.get("title") or "").strip()
            if tk and cik is not None:
                out[tk] = (str(int(cik)).zfill(10), title)
    return out


def _pick_xbrl_series(us_gaap: Dict[str, Any], tags: List[str]) -> List[Dict[str, Any]]:
    """Merge all matching XBRL USD tags so tag migrations (e.g. NVDA 2020->Revenues) never truncate latest filings."""
    merged: List[Dict[str, Any]] = []
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units") or {}
        usd_list = units.get("USD") or []
        for x in usd_list:
            if isinstance(x, dict) and x.get("val") is not None and x.get("end"):
                merged.append(x)
    return merged


def _extract_period_buckets(items: List[Dict[str, Any]]) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Return (quarterly_by_end, annual_by_end) keeping the latest filed value per period end date."""
    q_entries: Dict[str, Dict[str, Any]] = {}
    a_entries: Dict[str, Dict[str, Any]] = {}
    for x in items:
        form = str(x.get("form") or "")
        if form not in ("10-Q", "10-K"):
            continue
        st = str(x.get("start") or "")
        en = str(x.get("end") or "")
        if len(st) < 10 or len(en) < 10:
            continue
        try:
            days = (datetime.fromisoformat(en[:10]) - datetime.fromisoformat(st[:10])).days
        except Exception:
            continue
        filed = str(x.get("filed") or "")
        if 70 <= days <= 110:
            prev = q_entries.get(en[:10])
            if prev is None or filed >= str(prev.get("filed") or ""):
                q_entries[en[:10]] = x
        elif 330 <= days <= 390:
            prev = a_entries.get(en[:10])
            if prev is None or filed >= str(prev.get("filed") or ""):
                a_entries[en[:10]] = x
    return q_entries, a_entries


def _latest_flow_pair(items: List[Dict[str, Any]]) -> Tuple[Optional[float], Optional[float], Optional[str], Optional[str], str]:
    """Return (latest_val, prior_year_same_period_val, latest_end_date, form_type, freq 'Q'|'A')."""
    if not items:
        return None, None, None, None, "Q"
    q_entries, a_entries = _extract_period_buckets(items)
    # Choose quarterly if its latest end is within 180 days of annual's latest end (else annual if newer)
    q_max = max(q_entries.keys()) if q_entries else ""
    a_max = max(a_entries.keys()) if a_entries else ""
    use_q = bool(q_entries) and (not a_entries or q_max >= a_max or (datetime.fromisoformat(a_max) - datetime.fromisoformat(q_max)).days <= 120)
    bucket = q_entries if use_q else a_entries
    freq = "Q" if use_q else "A"
    if not bucket:
        return None, None, None, None, freq
    dates = sorted(bucket.keys())
    cur_end = dates[-1]
    cur_obj = bucket[cur_end]
    cur_val = float(cur_obj["val"])
    cur_dt = datetime.fromisoformat(cur_end)

    prior_val: Optional[float] = None
    best_diff = 999
    for d in dates[:-1]:
        diff = abs((cur_dt - datetime.fromisoformat(d)).days - 365)
        if diff < 35 and diff < best_diff:
            best_diff = diff
            prior_val = float(bucket[d]["val"])
    return cur_val, prior_val, cur_end, str(cur_obj.get("form") or ""), freq


def _match_flow_for_period(items: List[Dict[str, Any]], target_end: Optional[str], freq: str) -> Optional[float]:
    """Pick the exact matching-period flow (same freq & end within +/-10 days) so margins never mix years."""
    if not items or not target_end:
        return None
    q_entries, a_entries = _extract_period_buckets(items)
    bucket = q_entries if freq == "Q" else a_entries
    if target_end in bucket:
        return float(bucket[target_end]["val"])
    try:
        t_dt = datetime.fromisoformat(target_end)
    except Exception:
        return None
    best_val = None
    best_d = 999
    for d, obj in bucket.items():
        diff = abs((datetime.fromisoformat(d) - t_dt).days)
        if diff <= 10 and diff < best_d:
            best_d = diff
            best_val = float(obj["val"])
    return best_val


def _latest_point_val(items: List[Dict[str, Any]]) -> Optional[float]:
    valid = [x for x in items if str(x.get("form") or "") in ("10-Q", "10-K")]
    if not valid:
        return None
    valid.sort(key=lambda x: (str(x.get("end") or ""), str(x.get("filed") or "")))
    try:
        return float(valid[-1]["val"])
    except Exception:
        return None


def _select_target_tickers() -> Tuple[List[str], List[Dict[str, str]]]:
    """Collect open live equity holdings (separating ETFs) + top AI leader stocks + core bellwethers."""
    etf_exempt: List[Dict[str, str]] = []
    chosen: List[str] = []

    bp_path = DATA_DIR / "broker_paper.json"
    if bp_path.exists():
        try:
            bp = json.loads(bp_path.read_text(encoding="utf-8"))
            for p in bp.get("positions") or []:
                sym = str(p.get("symbol") or "").upper().strip()
                if not sym:
                    continue
                if p.get("is_etf") or sym in ("UUP", "SHY", "GLD", "SPY", "QQQ", "TLT", "IEF", "DBC", "SLV", "SGOV"):
                    etf_exempt.append({"ticker": sym, "weight_pct": f"{float(p.get('weight_pct') or 0):.1f}%", "note": "ETF 基金豁免公司 10-Q 财报"})
                elif sym not in chosen:
                    chosen.append(sym)
        except Exception:
            pass

    ar_path = DATA_DIR / "ai_sector_stock_research.json"
    if ar_path.exists():
        try:
            ar = json.loads(ar_path.read_text(encoding="utf-8"))
            for st in (ar.get("stocks") or [])[:4]:
                tk = str(st.get("ticker") or "").upper().strip()
                if tk and tk not in chosen:
                    chosen.append(tk)
        except Exception:
            pass

    for tk in CORE_BELLWETHERS:
        if len(chosen) >= 10:
            break
        if tk not in chosen:
            chosen.append(tk)
    return chosen[:10], etf_exempt


def _score_company(rev_yoy: Optional[float], net_margin: Optional[float], fcf_b: Optional[float], cash_to_debt: Optional[float]) -> Tuple[int, str]:
    sc = 50
    if rev_yoy is not None:
        if rev_yoy >= 20.0:
            sc += 20
        elif rev_yoy >= 8.0:
            sc += 12
        elif rev_yoy >= 0.0:
            sc += 4
        else:
            sc -= 12
    if net_margin is not None:
        if net_margin >= 25.0:
            sc += 15
        elif net_margin >= 12.0:
            sc += 8
        elif net_margin < 0.0:
            sc -= 15
    if fcf_b is not None:
        sc += 10 if fcf_b > 0 else -10
    if cash_to_debt is not None:
        if cash_to_debt >= 1.0:
            sc += 5
        elif cash_to_debt < 0.25:
            sc -= 5
    sc = max(10, min(98, sc))
    if sc >= 80:
        verdict = "卓越护城河 (A+)"
    elif sc >= 65:
        verdict = "稳健优质 (A)"
    elif sc >= 50:
        verdict = "中性观察 (B)"
    else:
        verdict = "基本面承压 (C)"
    return sc, verdict


def build_sec_edgar_deep(out_path: Path = OUT_PATH) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    cutoff_90d = (now - timedelta(days=90)).date().isoformat()
    tickers, etf_exempt = _select_target_tickers()
    tk_to_cik = _load_ticker_to_cik()

    prev_by_tk: Dict[str, Dict[str, Any]] = {}
    if out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            for row in old.get("companies") or []:
                if row.get("ticker"):
                    prev_by_tk[str(row["ticker"]).upper()] = row
        except Exception:
            pass

    companies: List[Dict[str, Any]] = []
    live_ok = 0

    for tk in tickers:
        cik_info = tk_to_cik.get(tk)
        if not cik_info:
            if tk in prev_by_tk:
                companies.append(prev_by_tk[tk])
            continue
        cik, title = cik_info
        sub = _http_get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", timeout=18)
        time.sleep(0.14)
        facts = _http_get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", timeout=22)
        time.sleep(0.14)

        if not sub or not facts:
            if tk in prev_by_tk:
                companies.append(prev_by_tk[tk])
            continue

        live_ok += 1
        rec = (sub.get("filings") or {}).get("recent") or {}
        forms = rec.get("form") or []
        fdates = rec.get("filingDate") or []
        items_col = rec.get("items") or []

        latest_10 = None
        latest_8k = None
        f4_90d = 0
        for f_str, fd_str, it_val in zip(forms, fdates, items_col):
            if latest_10 is None and f_str in ("10-Q", "10-K"):
                latest_10 = {"form": f_str, "filing_date": fd_str}
            if latest_8k is None and f_str == "8-K":
                raw_it = it_val if isinstance(it_val, list) else [x.strip() for x in str(it_val or "").split(",") if x.strip()]
                desc = " / ".join(ITEM_DESC_ZH.get(code, code) for code in raw_it[:3]) or "一般公告"
                latest_8k = {"filing_date": fd_str, "items": raw_it[:4], "desc_zh": desc}
            if f_str == "4" and str(fd_str) >= cutoff_90d:
                f4_90d += 1

        us_gaap = ((facts.get("facts") or {}).get("us-gaap")) or {}
        rev_cur, rev_prev, rev_end, rev_form, rev_freq = _latest_flow_pair(_pick_xbrl_series(us_gaap, [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
        ]))
        ni_items = _pick_xbrl_series(us_gaap, ["NetIncomeLoss", "ProfitLoss"])
        ni_cur = _match_flow_for_period(ni_items, rev_end, rev_freq)
        ocf_items = _pick_xbrl_series(us_gaap, ["NetCashProvidedByUsedInOperatingActivities"])
        capex_items = _pick_xbrl_series(us_gaap, [
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "CapitalExpendituresIncurredButNotYetPaid",
        ])
        ocf_cur = _match_flow_for_period(ocf_items, rev_end, rev_freq)
        capex_cur = _match_flow_for_period(capex_items, rev_end, rev_freq)
        if ocf_cur is None:
            ocf_cur, _, ocf_end, _, ocf_freq = _latest_flow_pair(ocf_items)
            capex_cur = _match_flow_for_period(capex_items, ocf_end, ocf_freq)
        cash_val = _latest_point_val(_pick_xbrl_series(us_gaap, [
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsAndShortTermInvestments",
        ]))
        debt_val = _latest_point_val(_pick_xbrl_series(us_gaap, [
            "LongTermDebtNoncurrent",
            "LongTermDebt",
            "LongTermDebtAndCapitalLeaseObligations",
        ]))

        rev_b = round(rev_cur / 1e9, 2) if rev_cur is not None else None
        rev_yoy = round((rev_cur / rev_prev - 1.0) * 100.0, 1) if (rev_cur is not None and rev_prev and abs(rev_prev) > 1e5) else None
        net_margin = round((ni_cur / rev_cur) * 100.0, 1) if (ni_cur is not None and rev_cur and rev_cur > 1e5) else None
        fcf_b = round((ocf_cur - abs(capex_cur or 0.0)) / 1e9, 2) if ocf_cur is not None else None
        c2d = round(cash_val / debt_val, 2) if (cash_val is not None and debt_val and debt_val > 1e5) else None

        q_score, q_verdict = _score_company(rev_yoy, net_margin, fcf_b, c2d)
        companies.append({
            "ticker": tk,
            "cik": cik,
            "company_name": title,
            "latest_periodic_form": (latest_10 or {}).get("form") or rev_form or "—",
            "latest_periodic_date": (latest_10 or {}).get("filing_date") or rev_end or "—",
            "period_end": rev_end or "—",
            "period_freq": rev_freq,
            "revenue_b": rev_b,
            "revenue_yoy_pct": rev_yoy,
            "net_margin_pct": net_margin,
            "fcf_b": fcf_b,
            "cash_to_debt": c2d,
            "latest_8k_date": (latest_8k or {}).get("filing_date") or "—",
            "latest_8k_desc_zh": (latest_8k or {}).get("desc_zh") or "无近期8-K",
            "form4_count_90d": f4_90d,
            "quality_score": q_score,
            "verdict_zh": q_verdict,
        })

    companies.sort(key=lambda x: (-int(x.get("quality_score") or 0), str(x.get("ticker") or "")))
    payload = {
        "schema": "sec_edgar_deep.v1",
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": now.date().isoformat(),
        "source": "SEC EDGAR Official REST XBRL API (data.sec.gov · $0 Free · edgartools-compatible)",
        "live_fetched_count": live_ok,
        "live_etf_holdings_exempt": etf_exempt,
        "companies": companies,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    res = build_sec_edgar_deep()
    print(
        f"[OK] SEC EDGAR Deep XBRL -> {OUT_PATH} "
        f"(companies={len(res['companies'])}, live_ok={res['live_fetched_count']}, etf_exempt={len(res['live_etf_holdings_exempt'])})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
