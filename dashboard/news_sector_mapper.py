#!/usr/bin/env python3
"""Institutional News-to-Sector Bullish/Bearish Impact Mapper ($0 Deterministic + AI Compatible).

Maps financial news headlines/summaries to impacted US GICS 11 Sector ETFs
(XLK, XLC, XLF, XLE, XLV, XLI, XLY, XLP, XLU, XLB, XLRE) with explicit direction
('bullish' | 'bearish') and concise Chinese rationale:
  1. Direct industry/company keyword matching paired with headline sentiment.
  2. Macro-to-sector transmission rules (hawkish Fed -> XLK/XLRE bearish, oil spike -> XLE bullish / XLY bearish,
     tariffs -> XLI/XLY bearish & XLP bullish, credit stress -> XLF/XLRE bearish & XLU/XLP bullish).
  3. Aggregates `sector_impact_summary` (by_sector, top_bullish, top_bearish) inside `news_data.json`.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

SECTOR_META: Dict[str, str] = {
    "XLK": "科技",
    "XLC": "通信服务",
    "XLF": "金融",
    "XLE": "能源",
    "XLV": "医疗健康",
    "XLI": "工业",
    "XLY": "可选消费",
    "XLP": "必选消费",
    "XLU": "公用事业",
    "XLB": "原材料",
    "XLRE": "房地产",
}

# (sector_ticker, regex_pattern, topic_label_zh)
_DIRECT_SECTOR_RULES: Tuple[Tuple[str, re.Pattern[str], str], ...] = (
    ("XLK", re.compile(r"\b(nvidia|nvda|amd|tsmc|tsm|intel|intc|broadcom|avgo|micron|mu|semiconductor|chip|chips|gpu|ai\b|artificial intelligence|openai|anthropic|apple|aapl|microsoft|msft|oracle|orcl|software|saas|cloud|cybersecurity|palantir|pltr|tech stocks?|nasdaq)\b|芯片|半导体|人工智能|算力|科技股|云计算|微软|苹果|英伟达|网络安全", re.I), "科技/半导体"),
    ("XLC", re.compile(r"\b(google|alphabet|googl|meta\b|netflix|nflx|disney|dis\b|telecom|verizon|at&t|t-mobile|streaming|social media|advertising|ad revenue|tiktok|media)\b|谷歌|奈飞|流媒体|社交媒体|广告|电信|通信", re.I), "通信/互联网"),
    ("XLF", re.compile(r"\b(bank|banks|banking|jpmorgan|jpm\b|goldman|morgan stanley|citigroup|wells fargo|bank of america|schwab|brokerage|insurer|insurance|fintech|visa|mastercard|credit card|private credit|hedge fund|wall street|financials?)\b|银行|券商|保险|摩根|高盛|嘉信|信贷|金融", re.I), "金融/券商"),
    ("XLE", re.compile(r"\b(oil|crude|brent|wti|opec|natural gas|lng|exxon|xom\b|chevron|cvx\b|refinery|drilling|energy sector|petroleum|shale|hormuz|pipeline|fuel)\b|原油|石油|天然气|欧佩克|能源|霍尔木兹|页岩油", re.I), "能源/原油"),
    ("XLV", re.compile(r"\b(fda|pharma|biotech|drug|vaccine|clinical trial|glp-1|obesity|eli lilly|lly\b|novo nordisk|pfizer|merck|unitedhealth|unh\b|medicare|medicaid|hospital|healthcare|health care|medical device)\b|医药|生物科技|创新药|减肥药|医保|医疗|临床", re.I), "医疗/医药"),
    ("XLI", re.compile(r"\b(boeing|ba\b|airbus|airline|airlines|delta|united airlines|defense|pentagon|lockheed|raytheon|rtx\b|caterpillar|deere|railroad|freight|shipping|logistics|manufacturing|industrial|aerospace|infrastructure|robotics)\b|波音|航空|军工|国防|制造业|物流|航运|基建|工业", re.I), "工业/军工/航空"),
    ("XLY", re.compile(r"\b(tesla|tsla\b|amazon|amzn\b|ev\b|electric vehicle|automaker|ford|gm\b|retailer|retail sales|home depot|nike|starbucks|mcdonald|travel|hotel|cruise|luxury|housing demand|consumer spending|e-commerce|auto sales)\b|特斯拉|亚马逊|电动车|汽车|零售|消费支出|旅游|酒店|电商", re.I), "可选消费/汽车"),
    ("XLP", re.compile(r"\b(walmart|wmt\b|costco|cost\b|procter|pg\b|coca-cola|pepsi|grocery|supermarket|packaged food|beverage|tobacco|consumer staples|household goods)\b|沃尔玛|开市客|必选消费|食品饮料|超市|日用品", re.I), "必选消费"),
    ("XLU", re.compile(r"\b(utility|utilities|electric grid|power grid|power demand|nuclear power|data center power|electricity|renewable|solar|wind power|nextEra|constellation energy)\b|电力|电网|核电|公用事业|算力用电|新能源发电", re.I), "公用事业/电力"),
    ("XLB", re.compile(r"\b(gold\b|silver\b|copper|steel|aluminum|lithium|mining|miner|chemicals?|materials sector|iron ore|rare earth|commodity|commodities)\b|黄金|白银|铜价|钢铁|锂矿|化工|稀土|原材料|大宗商品", re.I), "原材料/金属"),
    ("XLRE", re.compile(r"\b(real estate|reit|reits|commercial real estate|cre\b|mortgage rate|homebuilder|housing starts|home sales|property market|office vacancy)\b|房地产|商业地产|房贷利率|REIT|房屋销售|楼市", re.I), "房地产"),
)

# Macro transmission rules (trigger_regex, [(sector, dir, reason_zh), ...])
_MACRO_TRANSMISSION_RULES: Tuple[Tuple[re.Pattern[str], List[Tuple[str, str, str]]], ...] = (
    # Hawkish Fed / Hot inflation / Rising yields
    (
        re.compile(r"(rate hike|higher for longer|hawkish|hotter[- ]than[- ]expected|inflation surges?|cpi (?:rises|jumps|beats|hot)|yields? (?:surge|jump|spike)|加息|转鹰|通胀反弹|通胀高于预期|美债收益率飙升)", re.I),
        [
            ("XLK", "bearish", "高利率压制高估值科技久期"),
            ("XLRE", "bearish", "利率上行抬升地产融资成本"),
            ("XLF", "bullish", "利率偏高支撑银行净息差"),
        ],
    ),
    # Dovish Fed / Rate cut / Cooling inflation
    (
        re.compile(r"(rate cut|dovish|cooling inflation|cpi (?:cools|falls|below|eases)|disinflation|yields? (?:fall|drop|plunge)|降息|转鸽|通胀降温|通胀低于预期|美债收益率回落)", re.I),
        [
            ("XLK", "bullish", "降息预期提振科技成长估值"),
            ("XLRE", "bullish", "融资利率下行直接利好地产"),
            ("XLY", "bullish", "利率回落缓解居民消费压力"),
        ],
    ),
    # Oil / Energy price surge
    (
        re.compile(r"(oil (?:surges?|jumps?|spikes?|rallies?|tops?)|crude (?:surges?|jumps?|spikes?)|opec\+? (?:cut|cuts|curb)|strait of hormuz|油价飙升|原油大涨|欧佩克减产|霍尔木兹)", re.I),
        [
            ("XLE", "bullish", "油价上行直接增厚油企盈利"),
            ("XLI", "bearish", "燃油成本上涨挤压航空/物流利润"),
            ("XLY", "bearish", "高油价挤压居民可选消费预算"),
        ],
    ),
    # Oil plunge / oversupply
    (
        re.compile(r"(oil (?:plunges?|slumps?|tumbles?|drops?|falls?)|crude (?:plunges?|drops?)|油价暴跌|原油大跌)", re.I),
        [
            ("XLE", "bearish", "油价回落压制能源板块盈利"),
            ("XLI", "bullish", "能源成本下降利好航空与物流"),
        ],
    ),
    # Tariffs / Trade war
    (
        re.compile(r"(tariff|tariffs|trade war|export control|import dut(?:y|ies)|sanctions? on|加征关税|贸易战|出口管制|关税升级)", re.I),
        [
            ("XLK", "bearish", "出口管制/供应链摩擦承压"),
            ("XLI", "bearish", "跨境制造与全球贸易成本上升"),
            ("XLY", "bearish", "进口商品关税推高零售成本"),
        ],
    ),
    # Recession / Labor weakness / Credit crunch
    (
        re.compile(r"(recession|layoffs?|unemployment (?:jumps?|rises?|spikes?)|credit crunch|default risk|bank run|bank failure|衰退|裁员|失业率上升|信用违约|银行危机)", re.I),
        [
            ("XLF", "bearish", "信用风险与坏账担忧冲击金融"),
            ("XLY", "bearish", "就业转弱拖累可选消费需求"),
            ("XLP", "bullish", "衰退防御资金轮动至必选消费"),
        ],
    ),
    # AI data-center capex / power boom
    (
        re.compile(r"(ai (?:capex|spending|boom|demand|data center)|data center power|算力资本开支|AI基础设施|数据中心用电)", re.I),
        [
            ("XLK", "bullish", "AI 算力与半导体资本开支扩张"),
            ("XLU", "bullish", "数据中心用电拉动电力公用事业"),
        ],
    ),
)

_POS_HINT = re.compile(r"(beat|beats|surge|surges|rally|rallies|jump|jumps|soar|soars|upgrade|record high|strong|boom|approval|approved|expand|growth|profit rises|raises guidance|超预期|大涨|创新高|获批|上调指引|强劲|利好)", re.I)
_NEG_HINT = re.compile(r"(miss|misses|plunge|plunges|slump|slumps|drop|drops|fall|falls|cut guidance|downgrade|outage|hack|breach|lawsuit|probe|investigation|recall|bankrupt|layoff|warning|weak|loss|crash|暴跌|不及预期|下调指引|调查|诉讼|故障|遭黑客|召回|亏损|利空)", re.I)


def infer_news_sector_impacts(
    headline: str,
    headline_cn: str = "",
    summary: str = "",
    sentiment: str = "neutral",
    max_impacts: int = 3,
) -> List[Dict[str, str]]:
    """Deterministically infer impacted US sector ETFs and direction for a single news item."""
    text = f"{headline or ''} {headline_cn or ''} {summary or ''}".strip()
    if not text:
        return []

    impacts: Dict[str, Dict[str, str]] = {}

    # 1. Macro-to-sector transmission rules first (they carry explicit directional asymmetry!)
    for pat, mapping in _MACRO_TRANSMISSION_RULES:
        if pat.search(text):
            for sec, direction, reason in mapping:
                if sec not in impacts:
                    impacts[sec] = {
                        "ticker": sec,
                        "name_zh": SECTOR_META.get(sec, sec),
                        "dir": direction,
                        "reason": reason,
                    }

    # 2. Direct company/sector keyword matching paired with item sentiment
    eff_dir = "bullish" if sentiment == "bullish" else ("bearish" if sentiment == "bearish" else "")
    if not eff_dir:
        pos_hit = bool(_POS_HINT.search(text))
        neg_hit = bool(_NEG_HINT.search(text))
        if pos_hit and not neg_hit:
            eff_dir = "bullish"
        elif neg_hit and not pos_hit:
            eff_dir = "bearish"

    if eff_dir:
        for sec, pat, topic_zh in _DIRECT_SECTOR_RULES:
            if len(impacts) >= max_impacts:
                break
            if sec not in impacts and pat.search(text):
                impacts[sec] = {
                    "ticker": sec,
                    "name_zh": SECTOR_META.get(sec, sec),
                    "dir": eff_dir,
                    "reason": f"{topic_zh}{'利好催化' if eff_dir == 'bullish' else '利空承压'}",
                }

    return list(impacts.values())[:max_impacts]


def normalize_sector_impacts(raw_impacts: Any) -> List[Dict[str, str]]:
    """Validate and normalize AI-generated or deterministic sector impact entries."""
    out: List[Dict[str, str]] = []
    seen = set()
    if not isinstance(raw_impacts, list):
        return out
    for it in raw_impacts:
        if not isinstance(it, dict):
            continue
        tk = str(it.get("ticker") or it.get("sector") or "").upper().strip()
        # Handle "科技 XLK" or "XLK"
        m = re.search(r"\b(XL[KCFVEIYBUP]|XLRE)\b", tk)
        if m:
            tk = m.group(1)
        if tk not in SECTOR_META or tk in seen:
            continue
        d = str(it.get("dir") or it.get("direction") or "").lower().strip()
        if d in ("bull", "bullish", "positive", "利好", "利多"):
            d = "bullish"
        elif d in ("bear", "bearish", "negative", "利空"):
            d = "bearish"
        else:
            continue
        seen.add(tk)
        out.append({
            "ticker": tk,
            "name_zh": SECTOR_META[tk],
            "dir": d,
            "reason": str(it.get("reason") or f"{SECTOR_META[tk]}{'利好' if d == 'bullish' else '利空'}")[:48],
        })
        if len(out) >= 3:
            break
    return out


def summarize_sector_impacts(market_news: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate bullish/bearish news catalyst counts across all 11 GICS sector ETFs."""
    by_sector: Dict[str, Dict[str, Any]] = {
        tk: {
            "ticker": tk,
            "name_zh": name,
            "bullish_count": 0,
            "bearish_count": 0,
            "net_score": 0,
            "sample_headlines": [],
        }
        for tk, name in SECTOR_META.items()
    }

    for item in market_news or []:
        if not isinstance(item, dict) or item.get("market_relevant") is False:
            continue
        title = str(item.get("headline_cn") or item.get("headline") or "").strip()[:70]
        for imp in (item.get("sector_impacts") or []):
            tk = str(imp.get("ticker") or "").upper()
            if tk not in by_sector:
                continue
            d = imp.get("dir")
            if d == "bullish":
                by_sector[tk]["bullish_count"] += 1
                by_sector[tk]["net_score"] += 1
            elif d == "bearish":
                by_sector[tk]["bearish_count"] += 1
                by_sector[tk]["net_score"] -= 1
            if title and len(by_sector[tk]["sample_headlines"]) < 3:
                by_sector[tk]["sample_headlines"].append({
                    "dir": d,
                    "title": title,
                    "reason": imp.get("reason", ""),
                })

    active = [v for v in by_sector.values() if (v["bullish_count"] + v["bearish_count"]) > 0]
    top_bullish = sorted(
        [v for v in active if v["net_score"] > 0],
        key=lambda x: (-x["net_score"], -x["bullish_count"], x["ticker"]),
    )[:4]
    top_bearish = sorted(
        [v for v in active if v["net_score"] < 0],
        key=lambda x: (x["net_score"], -x["bearish_count"], x["ticker"]),
    )[:4]

    return {
        "schema": "news_sector_catalysts.v1",
        "sectors_covered": len(active),
        "top_bullish": top_bullish,
        "top_bearish": top_bearish,
        "by_sector": by_sector,
    }


def enrich_news_payload_with_sectors(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Attach `sector_impacts` to every news item (preserving valid AI tags) and build summary."""
    if not isinstance(payload, dict):
        return payload

    def _enrich_list(items: Any) -> None:
        if not isinstance(items, list):
            return
        for it in items:
            if not isinstance(it, dict):
                continue
            existing = normalize_sector_impacts(it.get("sector_impacts"))
            if existing:
                it["sector_impacts"] = existing
            else:
                it["sector_impacts"] = infer_news_sector_impacts(
                    headline=str(it.get("headline") or ""),
                    headline_cn=str(it.get("headline_cn") or ""),
                    summary=str(it.get("summary") or ""),
                    sentiment=str(it.get("sentiment") or "neutral"),
                )

    _enrich_list(payload.get("market_news"))
    for tlist in (payload.get("ticker_news") or {}).values():
        _enrich_list(tlist)

    payload["sector_impact_summary"] = summarize_sector_impacts(payload.get("market_news") or [])
    return payload
