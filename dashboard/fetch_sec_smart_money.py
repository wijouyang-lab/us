#!/usr/bin/env python3
"""$0 Free SEC EDGAR Smart Money Radar (Form 4 Insider Transactions + Form 13F Super-Investors).

Strictly read-only display telemetry (NEVER modifies X16_THERM or production ledgers).
Uses official SEC EDGAR public JSON/XML endpoints (zero paid API keys, zero heavy dependencies):
  1. Form 4 Open-Market Buys/Sells (transactionCode 'P' / 'S') across our S&P 500 leaders & open stocks.
  2. Latest Form 13F-HR quarterly top holdings for 5 legendary institutional investors:
     Berkshire Hathaway, Pershing Square, Bridgewater, Duquesne (Druckenmiller), Appaloosa (Tepper).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "dashboard" / "data" / "sec_smart_money.json"
LEADERS_JSON = ROOT / "dashboard" / "data" / "sp500_leaders.json"
POS_CSV = ROOT / "mom_stop12_5_positions.csv"

SEC_UA = os.environ.get(
    "SEC_USER_AGENT",
    "USQuantDashboard/1.0 (https://wijouyang-lab.github.io/us/; research-contact@users.noreply.github.com)",
)

SUPER_INVESTORS: Sequence[Tuple[str, str, str]] = (
    ("0001067983", "伯克希尔·哈撒韦 (巴菲特)", "Berkshire Hathaway"),
    ("0001336528", "潘兴广场 (阿克曼)", "Pershing Square"),
    ("0001350694", "桥水基金 (达利欧)", "Bridgewater Associates"),
    ("0001536411", "杜肯家族办公室 (德鲁肯米勒)", "Duquesne Family Office"),
    ("0001656456", "阿帕卢萨资产 (大卫·泰珀)", "Appaloosa Management"),
)

ETF_SKIP = {
    "SPY", "QQQ", "IWM", "TLT", "IEF", "SHY", "BIL", "SGOV", "GLD", "SLV",
    "UUP", "DBC", "USO", "VNQ", "LQD", "HYG", "EFA", "EEM", "IBIT", "XLK",
    "XLF", "XLE", "XLV", "XLI", "XLP", "XLY", "XLU", "XLB", "XLC", "XLRE",
}


def _sec_get(url: str, timeout: int = 18) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SEC_UA,
            "Accept-Encoding": "identity",
            "Accept": "application/json, application/xml, text/xml, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_form4_xml(xml_bytes: bytes, ticker: str, filing_date: str, filing_url: str) -> List[Dict[str, object]]:
    """Parse official SEC Form 4 XML into open-market Buy ('P') and Sale ('S') transactions."""
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return []

    def _txt(node: Optional[ET.Element], path: str) -> str:
        if node is None:
            return ""
        el = node.find(path)
        return (el.text or "").strip() if el is not None and el.text else ""

    owner_name = _txt(root, ".//reportingOwner/reportingOwnerId/rptOwnerName")
    is_dir = _txt(root, ".//reportingOwner/reportingOwnerRelationship/isDirector").lower() in ("1", "true")
    is_off = _txt(root, ".//reportingOwner/reportingOwnerRelationship/isOfficer").lower() in ("1", "true")
    is_ten = _txt(root, ".//reportingOwner/reportingOwnerRelationship/isTenPercentOwner").lower() in ("1", "true")
    officer_title = _txt(root, ".//reportingOwner/reportingOwnerRelationship/officerTitle")
    if officer_title:
        role = officer_title[:36]
    elif is_off:
        role = "高管 (Officer)"
    elif is_dir:
        role = "董事 (Director)"
    elif is_ten:
        role = "10%+ 大股东"
    else:
        role = "内部人"

    txns: List[Dict[str, object]] = []
    for tx in root.findall(".//nonDerivativeTransaction"):
        code = _txt(tx, ".//transactionCoding/transactionCode").upper()
        if code not in ("P", "S"):
            continue
        tx_date = _txt(tx, ".//transactionDate/value") or filing_date
        shares_s = _txt(tx, ".//transactionAmounts/transactionShares/value")
        price_s = _txt(tx, ".//transactionAmounts/transactionPricePerShare/value")
        try:
            shares = float(shares_s)
            price = float(price_s)
        except Exception:
            continue
        if shares <= 0 or price <= 0:
            continue
        value_usd = round(shares * price, 2)
        if value_usd < 25000.0:
            continue
        txns.append({
            "ticker": ticker.upper(),
            "action": "BUY" if code == "P" else "SELL",
            "action_zh": "高管增持" if code == "P" else "内部减持",
            "insider": owner_name or "Insider",
            "role": role,
            "shares": int(round(shares)),
            "price": round(price, 2),
            "value_usd": value_usd,
            "transaction_date": tx_date[:10],
            "filing_date": filing_date[:10],
            "url": filing_url,
        })
    return txns


def parse_13f_infotable_xml(xml_bytes: bytes, top_n: int = 8) -> Tuple[float, List[Dict[str, object]]]:
    """Parse official SEC Form 13F-HR infotable XML -> (total_value_usd, top_holdings)."""
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return 0.0, []

    agg: Dict[str, Dict[str, object]] = {}
    raw_vals: List[float] = []
    for elem in root.iter():
        if _strip_ns(elem.tag).lower() != "infotable":
            continue
        name = ""
        cusip = ""
        val = 0.0
        shrs = 0.0
        put_call = ""
        for ch in elem:
            t = _strip_ns(ch.tag).lower()
            txt = (ch.text or "").strip()
            if t == "nameofissuer":
                name = txt
            elif t == "cusip":
                cusip = txt
            elif t == "value":
                try:
                    val = float(txt.replace(",", ""))
                except Exception:
                    val = 0.0
            elif t == "putcall":
                put_call = txt.upper()
            elif t == "shrsorprnamt":
                for sub in ch:
                    if _strip_ns(sub.tag).lower() == "sshprnamt":
                        try:
                            shrs = float((sub.text or "0").replace(",", ""))
                        except Exception:
                            shrs = 0.0
        if not name or val <= 0 or put_call in ("PUT", "CALL"):
            continue
        raw_vals.append(val)
        key = cusip or name.upper()
        if key not in agg:
            agg[key] = {"issuer": name.title()[:34], "cusip": cusip, "raw_val": 0.0, "shares": 0.0}
        agg[key]["raw_val"] = float(agg[key]["raw_val"]) + val
        agg[key]["shares"] = float(agg[key]["shares"]) + shrs

    if not agg:
        return 0.0, []

    raw_total = sum(float(v["raw_val"]) for v in agg.values())
    # Post-Jan 2023 SEC Form 13F XML reports <value> in exact dollars (so large funds > $1B have raw_total > 1e8),
    # whereas legacy filings reported in $1,000s (raw_total < 5e8 for <$500B funds, median single holding < 1e6).
    # Detect cleanly: if max single holding < 2e8 and total < 5e8, it's in $1,000s; otherwise already exact dollars.
    max_single = max(float(v["raw_val"]) for v in agg.values())
    mult = 1000.0 if (raw_total < 5e8 and max_single < 2e8) else 1.0
    total_usd = raw_total * mult

    ranked = sorted(agg.values(), key=lambda x: float(x["raw_val"]), reverse=True)[:top_n]
    top_out: List[Dict[str, object]] = []
    for item in ranked:
        v_usd = float(item["raw_val"]) * mult
        top_out.append({
            "issuer": item["issuer"],
            "cusip": item["cusip"],
            "value_m": round(v_usd / 1e6, 1),
            "weight_pct": round((v_usd / total_usd) * 100.0, 2) if total_usd > 0 else 0.0,
            "shares": int(round(float(item["shares"]))),
        })
    return round(total_usd, 2), top_out


def _candidate_tickers(max_tickers: int = 22) -> List[str]:
    tickers: List[str] = []
    seen = set()

    def _add(tk: str) -> None:
        t = str(tk or "").strip().upper()
        if not t or t in ETF_SKIP or t in seen or len(t) > 6:
            return
        seen.add(t)
        tickers.append(t)

    # 1. Open positions first
    if POS_CSV.exists():
        try:
            import csv
            with open(POS_CSV, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if str(r.get("status", "OPEN")).upper() == "OPEN":
                        _add(r.get("ticker", ""))
        except Exception:
            pass

    # 2. S&P 500 leaders (bear resilient + X16 candidates)
    if LEADERS_JSON.exists():
        try:
            ld = json.loads(LEADERS_JSON.read_text(encoding="utf-8"))
            for row in (ld.get("bear_resilient") or [])[:12]:
                _add(row.get("ticker", ""))
            for row in (ld.get("x16_candidates") or [])[:12]:
                _add(row.get("ticker", ""))
        except Exception:
            pass

    # 3. Core liquid bellwethers fallback
    for tk in ("AAPL", "MSFT", "NVDA", "META", "AMZN", "GOOGL", "LLY", "JPM", "UNH", "MU", "AVGO", "COST"):
        if len(tickers) >= max_tickers:
            break
        _add(tk)

    return tickers[:max_tickers]


def _load_ticker_cik_map(timeout: int = 18) -> Dict[str, str]:
    raw = json.loads(_sec_get("https://www.sec.gov/files/company_tickers.json", timeout=timeout).decode("utf-8"))
    out: Dict[str, str] = {}
    for entry in raw.values():
        tk = str(entry.get("ticker") or "").strip().upper()
        cik = entry.get("cik_str")
        if tk and cik is not None:
            out[tk] = str(int(cik)).zfill(10)
    return out


def fetch_form4_radar(tickers: Sequence[str], cik_map: Dict[str, str], lookback_days: int = 120) -> Tuple[List[Dict[str, object]], int]:
    cutoff = (date.today() - timedelta(days=lookback_days)).isoformat()
    all_txns: List[Dict[str, object]] = []
    scanned = 0

    for tk in tickers:
        cik10 = cik_map.get(tk) or cik_map.get(tk.replace("-", "."))
        if not cik10:
            continue
        try:
            sub = json.loads(_sec_get(f"https://data.sec.gov/submissions/CIK{cik10}.json", timeout=15).decode("utf-8"))
            time.sleep(0.14)
        except Exception:
            continue
        scanned += 1
        rec = (sub.get("filings") or {}).get("recent") or {}
        forms = rec.get("form") or []
        fdates = rec.get("filingDate") or []
        accs = rec.get("accessionNumber") or []
        docs = rec.get("primaryDocument") or []
        cik_num = str(int(cik10))
        picked = 0
        for form, fdate, acc, doc in zip(forms, fdates, accs, docs):
            if str(form).upper() != "4":
                continue
            if str(fdate) < cutoff:
                break
            acc_nodash = str(acc).replace("-", "")
            # Strip XSL stylesheet prefix (e.g. "xslF345X05/form4.xml" -> "form4.xml")
            raw_doc = str(doc).split("/")[-1]
            if not raw_doc.lower().endswith(".xml"):
                continue
            xml_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{raw_doc}"
            view_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{doc}"
            try:
                xml_b = _sec_get(xml_url, timeout=14)
                time.sleep(0.13)
                txns = parse_form4_xml(xml_b, tk, str(fdate), view_url)
                all_txns.extend(txns)
                picked += 1
            except Exception:
                continue
            if picked >= 3:
                break

    # Deduplicate and rank: Open-market BUYs first, then most recent filing_date and largest value
    seen = set()
    dedup: List[Dict[str, object]] = []
    for t in all_txns:
        k = (t["ticker"], t["action"], t["insider"], t["transaction_date"], t["shares"])
        if k in seen:
            continue
        seen.add(k)
        dedup.append(t)

    dedup.sort(key=lambda x: (0 if x["action"] == "BUY" else 1, str(x["filing_date"]), float(x["value_usd"])), reverse=False)
    # Better sort: BUYs first (desc date, desc value), then SELLs (desc date, desc value)
    buys = sorted([x for x in dedup if x["action"] == "BUY"], key=lambda x: (str(x["filing_date"]), float(x["value_usd"])), reverse=True)
    sells = sorted([x for x in dedup if x["action"] == "SELL"], key=lambda x: (str(x["filing_date"]), float(x["value_usd"])), reverse=True)
    return (buys[:18] + sells[:12]), scanned


def fetch_13f_super_investors() -> List[Dict[str, object]]:
    funds: List[Dict[str, object]] = []
    for cik10, name_zh, name_en in SUPER_INVESTORS:
        try:
            sub = json.loads(_sec_get(f"https://data.sec.gov/submissions/CIK{cik10}.json", timeout=15).decode("utf-8"))
            time.sleep(0.15)
        except Exception as exc:
            print(f"[WARN] 13F submissions failed for {name_en}: {exc}", file=sys.stderr)
            continue
        rec = (sub.get("filings") or {}).get("recent") or {}
        forms = rec.get("form") or []
        fdates = rec.get("filingDate") or []
        rdates = rec.get("reportDate") or []
        accs = rec.get("accessionNumber") or []
        cik_num = str(int(cik10))
        target_acc = None
        fdate_str = ""
        rdate_str = ""
        for form, fd, rd, acc in zip(forms, fdates, rdates, accs):
            if str(form).upper() == "13F-HR":
                target_acc = str(acc)
                fdate_str = str(fd)
                rdate_str = str(rd)
                break
        if not target_acc:
            continue
        acc_nodash = target_acc.replace("-", "")
        idx_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/index.json"
        try:
            idx_data = json.loads(_sec_get(idx_url, timeout=15).decode("utf-8"))
            time.sleep(0.15)
        except Exception:
            continue
        items = (idx_data.get("directory") or {}).get("item") or []
        xml_candidates = [
            it.get("name", "") for it in items
            if str(it.get("name", "")).lower().endswith(".xml")
            and "primary_doc" not in str(it.get("name", "")).lower()
        ]
        # Prefer largest XML file (infotable is always larger than cover primary_doc)
        info_name = None
        for nm in xml_candidates:
            if "info" in nm.lower() or "13f" in nm.lower() or "table" in nm.lower():
                info_name = nm
                break
        if not info_name and xml_candidates:
            info_name = xml_candidates[0]
        if not info_name:
            continue
        info_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{info_name}"
        try:
            xml_b = _sec_get(info_url, timeout=20)
            time.sleep(0.15)
            total_usd, top_holdings = parse_13f_infotable_xml(xml_b, top_n=8)
        except Exception:
            continue
        if not top_holdings:
            continue
        funds.append({
            "cik": cik10,
            "name_zh": name_zh,
            "name_en": name_en,
            "filing_date": fdate_str,
            "report_date": rdate_str,
            "total_aum_b": round(total_usd / 1e9, 2),
            "top_holdings": top_holdings,
            "sec_url": f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/",
        })
    return funds


def build_sec_smart_money(out_path: Path = OUT_JSON) -> Dict[str, object]:
    prior: Dict[str, object] = {}
    if out_path.exists():
        try:
            prior = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:
            prior = {}

    tickers = _candidate_tickers(22)
    form4_items: List[Dict[str, object]] = []
    scanned = 0
    status_form4 = "ok"
    try:
        cik_map = _load_ticker_cik_map()
        form4_items, scanned = fetch_form4_radar(tickers, cik_map)
        if not form4_items and prior.get("form4_insiders"):
            form4_items = list(prior["form4_insiders"])
            status_form4 = "cached"
    except Exception as exc:
        print(f"[WARN] SEC Form 4 fetch failed: {exc}", file=sys.stderr)
        form4_items = list(prior.get("form4_insiders") or [])
        status_form4 = "cached" if form4_items else "unavailable"

    funds_13f: List[Dict[str, object]] = []
    status_13f = "ok"
    try:
        funds_13f = fetch_13f_super_investors()
        if not funds_13f and prior.get("institutions_13f"):
            funds_13f = list(prior["institutions_13f"])
            status_13f = "cached"
    except Exception as exc:
        print(f"[WARN] SEC 13F fetch failed: {exc}", file=sys.stderr)
        funds_13f = list(prior.get("institutions_13f") or [])
        status_13f = "cached" if funds_13f else "unavailable"

    payload: Dict[str, object] = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "read_only": True,
        "source": "SEC EDGAR Official API (Form 4 & Form 13F-HR · $0 Free · Point-in-Time filing_date)",
        "status": {"form4": status_form4, "form13f": status_13f},
        "scanned_tickers": scanned,
        "form4_buy_count": sum(1 for x in form4_items if x.get("action") == "BUY"),
        "form4_sell_count": sum(1 for x in form4_items if x.get("action") == "SELL"),
        "form4_insiders": form4_items,
        "institutions_13f": funds_13f,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] SEC Smart Money -> {out_path} "
        f"(Form4 buys={payload['form4_buy_count']} sells={payload['form4_sell_count']} scanned={scanned}; 13F funds={len(funds_13f)})"
    )
    return payload


def main() -> int:
    build_sec_smart_money()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
