#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""$0 Free Official US Policy & Central Bank Radar -> dashboard/data/policy_radar.json.

Sources (100% free official RSS / public feeds, zero API keys, zero AI cost, read-only):
  1. Federal Reserve Monetary Policy Press Releases (federalreserve.gov/feeds/press_monetary.xml)
  2. Federal Reserve Official Speeches (federalreserve.gov/feeds/speeches.xml)
  3. SEC Official Regulatory Press Releases (sec.gov/news/pressreleases.rss)
  4. White House / U.S. Treasury / Tariff & Fiscal Policy Headlines (Google News RSS)
  5. Deterministic 2026-2027 FOMC Meeting Calendar Countdown

Strictly read-only display for the dashboard; NEVER alters X16_THERM trading logic.
"""
from __future__ import annotations

import argparse
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "dashboard" / "data" / "policy_radar.json"
ZH_CACHE = REPO / "dashboard" / "data" / "policy_zh_cache.json"
US_ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "US-Quant-Dashboard/1.0 (quant.research@example.com)"}

POLICY_FEEDS: List[Tuple[str, str, str, int]] = [
    ("fed_monetary", "美联储货币政策决议", "https://www.federalreserve.gov/feeds/press_monetary.xml", 10),
    ("fed_speeches", "美联储官员讲话", "https://www.federalreserve.gov/feeds/speeches.xml", 12),
    ("whitehouse_tariff", "白宫 / 财政 / 关税政策", "https://news.google.com/rss/search?q=(%22White+House%22+OR+%22U.S.+Treasury%22+OR+%22tariff%22+OR+%22trade+policy%22+OR+%22FOMC%22)+when:14d&hl=en-US&gl=US&ceid=US:en", 16),
    ("sec_regulatory", "SEC 金融监管公告", "https://www.sec.gov/news/pressreleases.rss", 10),
]

# Official FOMC Decision Dates (2nd day of 2-day meeting, 14:00 ET release)
FOMC_DATES: List[Tuple[str, bool]] = [
    ("2026-01-28", False),
    ("2026-03-18", True),
    ("2026-04-29", False),
    ("2026-06-17", True),
    ("2026-07-29", False),
    ("2026-09-16", True),
    ("2026-10-28", False),
    ("2026-12-09", True),
    ("2027-01-27", False),
    ("2027-03-17", True),
    ("2027-04-28", False),
    ("2027-06-16", True),
    ("2027-07-28", False),
    ("2027-09-22", True),
    ("2027-11-03", False),
    ("2027-12-15", True),
]


def compute_next_fomc(now_utc: Optional[datetime] = None) -> Dict[str, object]:
    """Return the next upcoming official FOMC decision date and countdown in days."""
    ref_et = (now_utc or datetime.now(timezone.utc)).astimezone(US_ET).date()
    prev_dt: Optional[str] = None
    for iso_d, has_sep in FOMC_DATES:
        d = date.fromisoformat(iso_d)
        if d >= ref_et:
            return {
                "next_date": iso_d,
                "release_time_et": f"{iso_d} 14:00 ET",
                "days_until": (d - ref_et).days,
                "has_dot_plot_sep": bool(has_sep),
                "prev_date": prev_dt,
            }
        prev_dt = iso_d
    return {"next_date": None, "days_until": None, "has_dot_plot_sep": False, "prev_date": prev_dt}


def classify_policy_tags(title: str, category: str) -> List[str]:
    """Deterministic keyword-based Chinese policy topic tags (zero LLM calls)."""
    low = (title or "").lower()
    tags: List[str] = []
    if category == "fed_monetary" or any(k in low for k in ("fomc", "interest rate", "monetary policy", "federal reserve", "fed ", "rate cut", "rate hike", "balance sheet")):
        tags.append("货币政策")
    if category == "fed_speeches" or any(k in low for k in ("powell", "bowman", "waller", "williams", "jefferson", "cook", "kugler", "barr", "speech", "remarks")):
        tags.append("央行讲话")
    if any(k in low for k in ("tariff", "trade", "customs", "export control", "sanction", "china", "eu ", "mexico", "canada")):
        tags.append("关税贸易")
    if any(k in low for k in ("treasury", "fiscal", "debt ceiling", "budget", "tax", "white house", "executive order", "bessent", "trump", "congress")):
        tags.append("白宫财政")
    if category == "sec_regulatory" or any(k in low for k in ("sec ", "cftc", "fdic", "antitrust", "regulation", "crypto", "etf", "enforcement")):
        tags.append("金融监管")
    if not tags:
        tags.append("宏观政策")
    return tags[:3]


def classify_policy_impact(title: str, category: str) -> str:
    """Deterministic policy market-impact level: 'high' | 'medium' | 'normal'."""
    low = (title or "").lower()
    if category == "fed_monetary" or any(k in low for k in (
        "fomc", "interest rate", "rate cut", "rate hike", "powell", "tariff", "trade war",
        "recession", "debt ceiling", "emergency", "inflation", "cpi", "sanction", "treasury yield",
        "monetary policy", "quantitative tightening", "shutdown",
    )):
        return "high"
    if category == "fed_speeches" or any(k in low for k in (
        "white house", "treasury", "bessent", "executive order", "sec ", "etf", "crypto",
        "bank", "capital requirement", "antitrust", "trade", "fiscal", "tax",
    )):
        return "medium"
    return "normal"


def _free_translate_en_to_zh(text: str, timeout: int = 8) -> Optional[str]:
    """$0 free public Google Translate gtx endpoint (no API key; fail-closed returns None)."""
    clean = (text or "").strip()
    if not clean:
        return None
    try:
        q = urllib.parse.quote(clean[:400])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if isinstance(data, list) and data and isinstance(data[0], list):
            zh = "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0])
            zh = zh.strip()
            return zh if zh else None
    except Exception:
        return None
    return None


def enrich_titles_zh(
    items: List[Dict[str, object]],
    cache_path: Path = ZH_CACHE,
    max_new: int = 50,
    timeout: int = 8,
    allow_network: bool = True,
) -> int:
    """Incrementally attach `title_zh` to items using a persistent local cache (returns count newly translated)."""
    cache: Dict[str, str] = {}
    if cache_path.exists():
        try:
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cache = {str(k): str(v) for k, v in raw.items() if v}
        except Exception:
            cache = {}

    newly = 0
    for it in items:
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        h = hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]
        if h in cache:
            it["title_zh"] = cache[h]
        elif allow_network and newly < max_new:
            zh = _free_translate_en_to_zh(title, timeout=timeout)
            if zh:
                cache[h] = zh
                it["title_zh"] = zh
                newly += 1
            else:
                it["title_zh"] = ""
        else:
            it["title_zh"] = ""

    if newly > 0:
        # Cap cache size cleanly to latest 800 entries
        if len(cache) > 800:
            keys = list(cache.keys())[-800:]
            cache = {k: cache[k] for k in keys}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return newly


def _parse_pubdate_iso(raw_dt: str) -> Tuple[str, str]:
    """Parse RFC822 or ISO RSS timestamp -> (iso_utc_str, yyyy-mm-dd)."""
    s = (raw_dt or "").strip()
    if not s:
        return "", ""
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_u = dt.astimezone(timezone.utc)
        return dt_u.strftime("%Y-%m-%dT%H:%M:%SZ"), dt_u.strftime("%Y-%m-%d")
    except Exception:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
        if m:
            return m.group(1), m.group(1)
        return "", ""


def _clean_html(text: str) -> str:
    txt = html.unescape(html.unescape(text or ""))
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt).replace("\xa0", " ")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:260]


def parse_rss_items(xml_bytes: bytes, category: str, source_label: str, limit: int = 12) -> List[Dict[str, object]]:
    """Pure RSS/Atom parser for policy items."""
    root = ET.fromstring(xml_bytes)
    out: List[Dict[str, object]] = []
    seen_titles = set()
    for item in root.findall(".//item"):
        title = _clean_html(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        pub_raw = item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
        desc = _clean_html(item.findtext("description") or "")
        src_el = item.find("source")
        publisher = (src_el.text or "").strip() if src_el is not None and src_el.text else source_label
        if not title:
            continue
        key = title.lower()[:80]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        iso_ts, ymd = _parse_pubdate_iso(pub_raw)
        out.append({
            "category": category,
            "source_label": source_label,
            "publisher": publisher,
            "title": title,
            "summary": desc if desc and desc.lower() != title.lower() else "",
            "url": link,
            "published_at": iso_ts,
            "date": ymd,
            "tags": classify_policy_tags(title, category),
            "impact": classify_policy_impact(title, category),
        })
        if len(out) >= limit:
            break
    out.sort(key=lambda x: str(x.get("published_at") or ""), reverse=True)
    return out


def fetch_all_policy_feeds(timeout: int = 15, prior_payload: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    """Fetch all official US policy RSS feeds with per-source fail-closed caching."""
    prior_by_cat: Dict[str, List[Dict[str, object]]] = {}
    if isinstance(prior_payload, dict) and isinstance(prior_payload.get("items"), list):
        for it in prior_payload["items"]:
            if isinstance(it, dict) and it.get("category"):
                prior_by_cat.setdefault(str(it["category"]), []).append(it)

    all_items: List[Dict[str, object]] = []
    source_status: Dict[str, str] = {}

    for cat, label, url, lim in POLICY_FEEDS:
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            items = parse_rss_items(raw, category=cat, source_label=label, limit=lim)
            if items:
                all_items.extend(items)
                source_status[cat] = f"ok ({len(items)})"
            elif prior_by_cat.get(cat):
                all_items.extend(prior_by_cat[cat][:lim])
                source_status[cat] = f"cached ({len(prior_by_cat[cat][:lim])})"
            else:
                source_status[cat] = "empty"
        except Exception as exc:
            print(f"[WARN] Policy feed {cat} failed: {exc}", file=sys.stderr)
            if prior_by_cat.get(cat):
                all_items.extend(prior_by_cat[cat][:lim])
                source_status[cat] = f"cached ({len(prior_by_cat[cat][:lim])})"
            else:
                source_status[cat] = "unavailable"

    all_items.sort(key=lambda x: str(x.get("published_at") or ""), reverse=True)
    # Ensure cached/prior items also have impact + bilingual title_zh
    for it in all_items:
        if not it.get("impact"):
            it["impact"] = classify_policy_impact(str(it.get("title") or ""), str(it.get("category") or ""))
    newly_zh = enrich_titles_zh(all_items, cache_path=ZH_CACHE, max_new=50, timeout=8, allow_network=True)

    tag_counts: Dict[str, int] = {}
    high_cnt = 0
    for it in all_items:
        if it.get("impact") == "high":
            high_cnt += 1
        for tg in it.get("tags") or []:
            tag_counts[str(tg)] = tag_counts.get(str(tg), 0) + 1

    return {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "read_only": True,
        "fomc": compute_next_fomc(),
        "source_status": source_status,
        "tag_counts": tag_counts,
        "high_impact_count": high_cnt,
        "zh_translated_count": sum(1 for it in all_items if it.get("title_zh")),
        "zh_newly_translated": newly_zh,
        "count": len(all_items),
        "items": all_items,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fetch $0 free official US Policy & Fed Radar RSS")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--timeout", type=int, default=15)
    args = ap.parse_args(argv)

    out_path = Path(args.out)
    prior = None
    if out_path.exists():
        try:
            prior = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:
            prior = None

    payload = fetch_all_policy_feeds(timeout=args.timeout, prior_payload=prior)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=out_path.name + ".", suffix=".tmp", dir=str(out_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, out_path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(f"[OK] Policy radar {payload['count']} items -> {out_path} ({payload['source_status']})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
