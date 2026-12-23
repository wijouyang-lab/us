#!/usr/bin/env python3
"""Institutional AI Sector ETF & Stock Deep Research Engine (Multi-Factor + News + Options).

Synthesizes 6 live read-only data streams into structured institutional research dossiers
for ALL 11 GICS Sector ETFs and Top S&P 500 Leader Stocks:
  1. Price & Relative Strength (`sector_rotation.json`, `sp500_leaders.json`)
  2. News-to-Sector Bullish/Bearish Catalysts (`news_data.json` -> `sector_impact_summary`)
  3. Live Options Positioning & Gamma Structure (`options_intel.json`: IV, PCR, Skew, Put/Call Wall, Max Pain)
  4. Bridgewater Macro 4-Quadrant (`macro_surprise_quadrant.json`)
  5. SEC EDGAR 8-K Risk & Form 4 / 13F Smart Money (`sec_8k_alerts.json`, `sec_smart_money.json`)
  6. Optional 1-call hash-cached `deepseek-flash` Senior Analyst Executive Commentary

Strictly read-only research output: NEVER modifies frozen `X16_THERM` or executes broker orders.
Output: `dashboard/data/ai_sector_stock_research.json`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "ai_sector_stock_research.json"

# Bridgewater 4-Quadrant -> Favored / Headwind US GICS Sectors
QUADRANT_SECTOR_FIT: Dict[str, Tuple[set, set]] = {
    "GOLDILOCKS": ({"XLK", "XLC", "XLY", "XLI", "XLF"}, {"XLU", "XLP"}),
    "REFLATION": ({"XLE", "XLB", "XLI", "XLF"}, {"XLRE", "XLU", "XLK"}),
    "STAGFLATION": ({"XLE", "XLP", "XLV", "XLU"}, {"XLK", "XLY", "XLRE", "XLF"}),
    "DEFLATION": ({"XLP", "XLU", "XLV"}, {"XLE", "XLB", "XLI", "XLF"}),
}

GICS_NAME_TO_ETF: Dict[str, str] = {
    "information technology": "XLK",
    "technology": "XLK",
    "communication services": "XLC",
    "financials": "XLF",
    "energy": "XLE",
    "health care": "XLV",
    "healthcare": "XLV",
    "industrials": "XLI",
    "consumer discretionary": "XLY",
    "consumer staples": "XLP",
    "utilities": "XLU",
    "materials": "XLB",
    "real estate": "XLRE",
}


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _rating_from_score(score: float) -> Tuple[str, str]:
    if score >= 68:
        return "OVERWEIGHT", "超配 Overweight"
    if score >= 52:
        return "NEUTRAL", "标配 Neutral"
    if score >= 38:
        return "UNDERWEIGHT", "低配 Underweight"
    return "AVOID", "回避 Avoid"


def _score_options_structure(opt: Optional[Dict[str, Any]]) -> Tuple[float, str]:
    if not opt:
        return 50.0, "暂无实时期权链数据（保持中性评估）"
    score = 52.0
    pcr = opt.get("pcr_oi")
    skew = opt.get("iv_skew_pct")
    iv = opt.get("atm_iv_pct")
    if pcr is not None:
        if pcr <= 0.65:
            score += 14.0
        elif pcr <= 0.90:
            score += 5.0
        elif pcr >= 1.35:
            score -= 14.0
        elif pcr >= 1.15:
            score -= 7.0
    if skew is not None:
        if skew >= 6.0:
            score -= 16.0
        elif skew >= 4.0:
            score -= 9.0
        elif skew <= 1.0:
            score += 6.0
    if iv is not None and iv >= 50.0:
        score -= 8.0
    return round(_clamp(score), 1), str(opt.get("signal_zh") or "期权结构均衡")


def _analyze_sector(
    sec: Dict[str, Any],
    quadrant: str,
    quad_zh: str,
    news_sec: Dict[str, Any],
    opt: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    tk = str(sec.get("ticker") or "").upper()
    name_zh = str(sec.get("name_zh") or tk)
    close = float(sec.get("close") or 0.0)
    r5 = float(sec.get("ret_5d_pct") or 0.0)
    r20 = float(sec.get("ret_20d_pct") or 0.0)
    r63 = float(sec.get("ret_63d_pct") or 0.0)
    rs63 = float(sec.get("rel_spy_63d_pct") or 0.0)
    vs200 = float(sec.get("vs_sma200_pct") or 0.0)
    above200 = bool(sec.get("above_sma200"))

    # 1. Trend & Relative Strength Pillar (0..100)
    trend_score = 50.0 + (12.0 if above200 else -14.0) + max(-22.0, min(22.0, rs63 * 2.0)) + max(-12.0, min(12.0, r20 * 1.2))
    trend_score = round(_clamp(trend_score), 1)

    # 2. Macro 4-Quadrant Fit Pillar (0..100)
    fav, head = QUADRANT_SECTOR_FIT.get(quadrant, (set(), set()))
    if tk in fav:
        macro_score = 76.0
        macro_fit_zh = f"顺风：当前【{quadrant}·{quad_zh}】历史上显著利好 {name_zh}"
    elif tk in head:
        macro_score = 32.0
        macro_fit_zh = f"逆风：当前【{quadrant}·{quad_zh}】往往压制 {name_zh} 估值或利润率"
    else:
        macro_score = 52.0
        macro_fit_zh = f"中性：当前【{quadrant}】对 {name_zh} 影响相对温和"

    # 3. News Catalyst Pillar (0..100)
    bull_n = int(news_sec.get("bullish_count") or 0)
    bear_n = int(news_sec.get("bearish_count") or 0)
    net_n = int(news_sec.get("net_score") or 0)
    news_score = round(_clamp(50.0 + net_n * 11.0), 1)

    # 4. Options Positioning Pillar (0..100)
    opt_score, opt_note = _score_options_structure(opt)

    # Composite Institutional Score (Trend 42% + Macro 22% + Options 20% + News 16%)
    comp = round(trend_score * 0.42 + macro_score * 0.22 + opt_score * 0.20 + news_score * 0.16, 1)
    rating_code, rating_zh = _rating_from_score(comp)

    # Resonance / Divergence Tag
    if trend_score >= 60 and news_score >= 60 and opt_score >= 55:
        resonance = "量价+新闻+期权三共振"
    elif trend_score >= 62 and opt_score < 42:
        resonance = "价强期权警惕（防回调）"
    elif trend_score < 45 and news_score >= 60:
        resonance = "消息催化但趋势未反转"
    elif trend_score < 45 and (news_score <= 40 or opt_score <= 42):
        resonance = "趋势与情绪双承压"
    elif macro_score >= 70 and trend_score >= 55:
        resonance = "宏观顺风 + 资金轮入"
    else:
        resonance = "结构分化 · 区间震荡"

    # Detailed Bull Thesis & Bear/Options Risk
    bull_parts = []
    if above200:
        bull_parts.append(f"站稳200日年线上方 ({vs200:+.1f}%)，63日相对SPY超额 {rs63:+.1f}%")
    else:
        bull_parts.append(f"短期5日动能 {r5:+.1f}%，若收复年线有望触发均值回归")
    if tk in fav:
        bull_parts.append(f"契合【{quadrant}】宏观象限轮动主线")
    if bull_n > 0:
        bull_parts.append(f"近24h新闻录得 {bull_n} 条直接利好催化")
    if opt and opt.get("pcr_oi") is not None and float(opt["pcr_oi"]) <= 0.75:
        bull_parts.append(f"期权看涨占比占优 (PCR {opt['pcr_oi']})")

    risk_parts = []
    if not above200:
        risk_parts.append(f"仍运行于200日年线下方 ({vs200:+.1f}%)，趋势资金尚未全面回流")
    if tk in head:
        risk_parts.append(f"面临【{quadrant}】宏观利率/通胀逆风压制")
    if bear_n > 0:
        risk_parts.append(f"近24h新闻出现 {bear_n} 条行业利空线索")
    if opt:
        if opt.get("iv_skew_pct") is not None and float(opt["iv_skew_pct"]) >= 4.0:
            risk_parts.append(f"期权看跌偏斜偏陡 (+{opt['iv_skew_pct']}%)，机构买入尾部保护")
        if opt.get("implied_move_pct") is not None:
            risk_parts.append(f"至 {opt.get('expiry')} 期权隐含双向波动 ±{opt['implied_move_pct']}% (IV {opt.get('atm_iv_pct')}%)")
    if not risk_parts:
        risk_parts.append("短期量价与期权结构未见极端异常，警惕大盘系统性回撤拖累")

    key_levels = {
        "close": round(close, 2),
        "put_wall": opt.get("put_wall") if opt else None,
        "max_pain": opt.get("max_pain") if opt else None,
        "call_wall": opt.get("call_wall") if opt else None,
        "vs_sma200_pct": round(vs200, 2),
    }

    return {
        "ticker": tk,
        "name_zh": name_zh,
        "group": sec.get("group", "cyclical"),
        "close": round(close, 2),
        "ret_5d_pct": round(r5, 2),
        "ret_20d_pct": round(r20, 2),
        "ret_63d_pct": round(r63, 2),
        "rel_spy_63d_pct": round(rs63, 2),
        "above_sma200": above200,
        "composite_score": comp,
        "rating": rating_code,
        "rating_zh": rating_zh,
        "resonance_tag": resonance,
        "pillars": {
            "trend": trend_score,
            "macro": macro_score,
            "news": news_score,
            "options": opt_score,
        },
        "news_catalyst": {
            "bullish_count": bull_n,
            "bearish_count": bear_n,
            "net_score": net_n,
            "samples": news_sec.get("sample_headlines") or [],
        },
        "options_snapshot": {
            "expiry": opt.get("expiry"),
            "dte": opt.get("dte"),
            "atm_iv_pct": opt.get("atm_iv_pct"),
            "implied_move_pct": opt.get("implied_move_pct"),
            "pcr_oi": opt.get("pcr_oi"),
            "iv_skew_pct": opt.get("iv_skew_pct"),
            "put_wall": opt.get("put_wall"),
            "max_pain": opt.get("max_pain"),
            "call_wall": opt.get("call_wall"),
            "options_regime": opt.get("options_regime"),
            "signal_zh": opt_note,
        } if opt else None,
        "macro_fit_zh": macro_fit_zh,
        "bull_thesis_zh": "；".join(bull_parts) + "。",
        "bear_risk_zh": "；".join(risk_parts) + "。",
        "key_levels": key_levels,
        "ai_analyst_note": None,
    }


def _analyze_stock(
    st: Dict[str, Any],
    sector_map: Dict[str, Dict[str, Any]],
    opt: Optional[Dict[str, Any]],
    sec8k_by_tk: Dict[str, List[Dict[str, Any]]],
    form4_by_tk: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    tk = str(st.get("ticker") or "").upper()
    sec_name = str(st.get("sector") or "Unknown")
    sec_etf = GICS_NAME_TO_ETF.get(sec_name.lower().strip(), "")
    sec_info = sector_map.get(sec_etf) or {}

    r20 = float(st.get("ret_20d_pct") or 0.0)
    r63 = float(st.get("ret_63d_pct") or 0.0)
    rs63 = float(st.get("rel_spy_63d_pct") or 0.0)
    vs200 = float(st.get("vs_sma200_pct") or 0.0)
    vol60 = float(st.get("vol60_pct") or 25.0)
    passes = bool(st.get("passes_x16_filter"))
    earn_mine = bool(st.get("earnings_minefield_14d"))
    earn_days = st.get("earnings_days_until")

    # 1. Momentum & Quality score
    mom_score = 52.0 + (12.0 if passes else 0.0) + max(-20.0, min(22.0, rs63 * 0.9)) + max(-10.0, min(10.0, vs200 * 0.4)) - max(0.0, (vol60 - 35.0) * 0.6)
    mom_score = round(_clamp(mom_score), 1)

    # 2. Sector Tailwind score
    sec_score = float(sec_info.get("composite_score") or 52.0)

    # 3. Options Positioning score
    opt_score, opt_note = _score_options_structure(opt)

    # 4. Event / Fundamental Safety score (8-K critical penalty, earnings minefield caution, Form 4 buy bonus)
    ev_score = 65.0
    ev_notes: List[str] = []
    f8k = sec8k_by_tk.get(tk) or []
    crit_8k = [e for e in f8k if e.get("severity") == "critical"]
    high_8k = [e for e in f8k if e.get("severity") == "high"]
    if crit_8k:
        ev_score -= 40.0
        ev_notes.append(f"🚨 SEC 8-K 严重警报：{crit_8k[0].get('summary_zh')}")
    elif high_8k:
        ev_score -= 10.0
        ev_notes.append(f"⚠️ 近30天披露 SEC 8-K：{high_8k[0].get('summary_zh')}")
    if earn_mine:
        ev_score -= 14.0
        ev_notes.append(f"⚠️ 未来 {earn_days} 天内发布财报（警惕财报跳空与 IV Crush）")
    f4 = form4_by_tk.get(tk) or []
    buys = [x for x in f4 if x.get("action") == "BUY"]
    if buys:
        tot_b = sum(float(x.get("value_usd") or 0) for x in buys)
        ev_score += 14.0
        ev_notes.append(f"🟢 SEC Form 4 高管真金白银增持 ${tot_b:,.0f}")
    ev_score = round(_clamp(ev_score), 1)

    comp = round(mom_score * 0.42 + sec_score * 0.20 + opt_score * 0.18 + ev_score * 0.20, 1)
    if crit_8k:
        comp = min(comp, 35.0)
    rating_code, rating_zh = _rating_from_score(comp)

    if crit_8k:
        resonance = "SEC 8-K 排雷警戒"
    elif earn_mine:
        resonance = "临近财报 · 期权高波避险"
    elif passes and sec_score >= 60 and opt_score >= 55:
        resonance = "强股 + 强行业 + 期权顺风"
    elif passes and opt_score < 42:
        resonance = "量价强势但期权偏斜偏高"
    elif passes:
        resonance = "X16 动量达标候选"
    else:
        resonance = "逆势抗跌观察池"

    bull_thesis = (
        f"63日相对标普超额 {rs63:+.1f}%（20日 {r20:+.1f}%，距200日线 {vs200:+.1f}%），"
        f"60日年化波动 {vol60:.1f}%"
        + (f"；所属 {sec_info.get('name_zh', sec_name)} ({sec_etf}) 综合评分为 {sec_score:.0f} ({sec_info.get('rating_zh', '中性')})" if sec_etf else "")
        + "。"
    )
    risk_parts = list(ev_notes)
    if opt:
        if opt.get("implied_move_pct") is not None:
            risk_parts.append(f"期权市场定价至 {opt.get('expiry')} 预期波动 ±{opt['implied_move_pct']}%（ATM IV {opt.get('atm_iv_pct')}%，PCR {opt.get('pcr_oi')}）")
        if opt.get("put_wall") or opt.get("call_wall"):
            risk_parts.append(f"筹码墙参考：Put Wall 支撑 ${opt.get('put_wall') or '—'} / Max Pain ${opt.get('max_pain') or '—'} / Call Wall 阻力 ${opt.get('call_wall') or '—'}")
    if not risk_parts:
        risk_parts.append("近期无重大 8-K 暴雷或财报地雷，严格遵守 20日理论止损与 -15% 券商硬止损底线。")

    return {
        "ticker": tk,
        "sector": sec_name,
        "sector_etf": sec_etf or None,
        "close": st.get("close"),
        "ret_20d_pct": round(r20, 2),
        "ret_63d_pct": round(r63, 2),
        "rel_spy_63d_pct": round(rs63, 2),
        "vol60_pct": round(vol60, 1),
        "passes_x16_filter": passes,
        "earnings_minefield_14d": earn_mine,
        "theoretical_stop_price": st.get("theoretical_stop_price"),
        "composite_score": comp,
        "rating": rating_code,
        "rating_zh": rating_zh,
        "resonance_tag": resonance,
        "pillars": {
            "momentum": mom_score,
            "sector_tailwind": round(sec_score, 1),
            "options": opt_score,
            "event_safety": ev_score,
        },
        "options_snapshot": {
            "expiry": opt.get("expiry"),
            "dte": opt.get("dte"),
            "atm_iv_pct": opt.get("atm_iv_pct"),
            "implied_move_pct": opt.get("implied_move_pct"),
            "pcr_oi": opt.get("pcr_oi"),
            "iv_skew_pct": opt.get("iv_skew_pct"),
            "put_wall": opt.get("put_wall"),
            "max_pain": opt.get("max_pain"),
            "call_wall": opt.get("call_wall"),
            "options_regime": opt.get("options_regime"),
            "signal_zh": opt_note,
        } if opt else None,
        "bull_thesis_zh": bull_thesis,
        "bear_options_risk_zh": "；".join(risk_parts),
        "trigger_and_invalidation_zh": (
            f"防守底线：跌破20日理论止损 ${st.get('theoretical_stop_price') or '—'} 或有效击穿 Put Wall ${opt.get('put_wall') if opt else '—'} 即破坏多头结构；"
            f"大盘熊市期间主策略 X16_THERM 保持 0% 个股纪律，本研报仅作只读观察与未来牛市备选。"
        ),
    }


def _optional_llm_synthesis(
    quadrant: str,
    quad_zh: str,
    ar_info: Dict[str, Any],
    opex: Dict[str, Any],
    spy_opt: Dict[str, Any],
    top_sectors: List[Dict[str, Any]],
    weak_sectors: List[Dict[str, Any]],
    top_stocks: List[Dict[str, Any]],
    prev_doc: Dict[str, Any],
    input_hash: str,
) -> Tuple[str, Dict[str, str], str]:
    """Optional single-call hash-cached deepseek-flash institutional commentary."""
    if prev_doc.get("llm_input_hash") == input_hash and prev_doc.get("executive_brief_zh"):
        cached_notes = {
            s["ticker"]: s["ai_analyst_note"]
            for s in (prev_doc.get("sectors") or [])
            if isinstance(s, dict) and s.get("ticker") and s.get("ai_analyst_note")
        }
        return str(prev_doc["executive_brief_zh"]), cached_notes, str(prev_doc.get("analyst_engine") or "cached")

    has_key = bool((os.environ.get("CLAWSOCKET_API_KEY") or "").strip() and (os.environ.get("CLAWSOCKET_BASE_URL") or "").strip())
    if has_key:
        try:
            from ai_router import gpt_generate_text

            brief_in = {
                "macro_quadrant": f"{quadrant} ({quad_zh})",
                "absorption_ratio": ar_info,
                "opex": opex.get("opex_note_zh"),
                "spy_options": {k: spy_opt.get(k) for k in ("atm_iv_pct", "pcr_oi", "iv_skew_pct", "put_wall", "call_wall", "max_pain")},
                "top_sectors": [
                    {"ticker": s["ticker"], "name": s["name_zh"], "score": s["composite_score"], "rs63": s["rel_spy_63d_pct"],
                     "news_net": s["news_catalyst"]["net_score"], "opt": (s["options_snapshot"] or {}).get("signal_zh")}
                    for s in top_sectors[:4]
                ],
                "weak_sectors": [
                    {"ticker": s["ticker"], "name": s["name_zh"], "score": s["composite_score"], "rs63": s["rel_spy_63d_pct"],
                     "news_net": s["news_catalyst"]["net_score"]}
                    for s in weak_sectors[:3]
                ],
                "top_stocks": [
                    {"ticker": x["ticker"], "sector": x["sector_etf"], "score": x["composite_score"],
                     "rs63": x["rel_spy_63d_pct"], "resonance": x["resonance_tag"]}
                    for x in top_stocks[:5]
                ],
            }
            sys_p = (
                "你是华尔街顶级买方首席策略师（精通行业轮动、期权 Gamma/Skew 结构与事件驱动）。"
                "严格基于给定 JSON 数据（严禁编造任何数字），输出严格 JSON："
                '{"executive_brief_zh":"150字内专业中文策略总评，必须点出宏观四象限、期权结构(SPY IV/Skew/Wall)与最强/最弱行业分化逻辑","sector_notes":{"XLK":"35字内精准点评"}}'
            )
            txt = gpt_generate_text(
                messages=[{"role": "system", "content": sys_p}, {"role": "user", "content": json.dumps(brief_in, ensure_ascii=False)}],
                max_tokens=1600,
                reasoning_effort="low",
                model=os.environ.get("GPT_MODEL") or "deepseek-flash",
            )
            m = re.search(r"\{[\s\S]*\}", txt or "")
            if m:
                parsed = json.loads(m.group(0))
                eb = str(parsed.get("executive_brief_zh") or "").strip()
                notes = parsed.get("sector_notes") if isinstance(parsed.get("sector_notes"), dict) else {}
                if eb:
                    return eb, {str(k).upper(): str(v)[:100] for k, v in notes.items()}, "deepseek-flash"
        except Exception as exc:
            print(f"[WARN] LLM 行业研报增强降级为确定性量化引擎：{exc}", file=sys.stderr)

    # Deterministic institutional fallback (always crisp, factual & zero-hallucination!)
    top_str = "、".join(f"{s['name_zh']}({s['ticker']} {s['composite_score']:.0f}分)" for s in top_sectors[:3])
    weak_str = "、".join(f"{s['name_zh']}({s['ticker']} {s['composite_score']:.0f}分)" for s in weak_sectors[:2])
    spy_part = ""
    if spy_opt and spy_opt.get("atm_iv_pct") is not None:
        spy_part = (
            f"期权市场方面，SPY 隐含波动率 {spy_opt.get('atm_iv_pct')}%、PCR(OI) {spy_opt.get('pcr_oi')}、"
            f"Put/Call Wall 位于 ${spy_opt.get('put_wall') or '—'} / ${spy_opt.get('call_wall') or '—'}；"
        )
    eb = (
        f"当前处于【{quadrant}·{quad_zh}】宏观象限，跨资产吸收率 {ar_info.get('ar_pct', '—')}%（{ar_info.get('regime_zh', '正常')}）。"
        f"{spy_part}综合量价相对强弱、新闻催化与期权持仓结构，综合得分领先板块为 {top_str or '—'}，承压板块为 {weak_str or '—'}。"
        f"（只读投研参考，冻结主策略 X16_THERM 维持原纪律不变。）"
    )
    return eb, {}, "deterministic_quant_v1"


CORE_STRATEGY_ETFS: List[Dict[str, str]] = [
    {"ticker": "UUP", "name_zh": "美元指数牛市 ETF", "category": "宏观避险 / 外汇", "role_zh": "X16_THERM 熊市防御主力美元盾牌"},
    {"ticker": "SHY", "name_zh": "1-3 年短期美债", "category": "类现金 / 避风港", "role_zh": "零杠杆吃息底仓与个股止损资金池"},
    {"ticker": "GLD", "name_zh": "实物黄金 ETF", "category": "大宗避险 / 抗滞胀", "role_zh": "滞胀/信用危机对冲与 CTA 核心腿"},
    {"ticker": "TLT", "name_zh": "20+ 年超长美债", "category": "久期利率 / 衰退盾", "role_zh": "通缩衰退/降息周期主力久期资产"},
    {"ticker": "IEF", "name_zh": "7-10 年中期美债", "category": "利率避险", "role_zh": "温和降息环境低波利率对冲"},
    {"ticker": "TIP", "name_zh": "通胀保值国债 TIPS", "category": "抗通胀债", "role_zh": "实际利率回落期抗通胀防御腿"},
    {"ticker": "DBC", "name_zh": "综合大宗商品 ETF", "category": "商品趋势", "role_zh": "再通胀/滞胀期 CTA 商品动量腿"},
    {"ticker": "SLV", "name_zh": "白银 ETF", "category": "贵金属高弹性", "role_zh": "黄金共振期高贝塔贵金属卫星"},
    {"ticker": "SPY", "name_zh": "标普 500 指数", "category": "美股大盘基准", "role_zh": "牛熊温度计锚点 & 路径3期权 VRP 标的"},
    {"ticker": "QQQ", "name_zh": "纳斯达克 100", "category": "科技成长指数", "role_zh": "AI/成长牛市风险偏好晴雨表"},
    {"ticker": "IBIT", "name_zh": "贝莱德比特币现货 ETF", "category": "另类加密趋势", "role_zh": "路径3 15% 低相关另类趋势卫星"},
]


def _build_strategy_etf_dossiers(
    data_dir: Path,
    quadrant: str,
    quad_zh: str,
    favored_arsenal: List[str],
    opt_by_tk: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build read-only institutional AI dossiers for the 11 core strategy ETFs from local price cache."""
    mom = _read_json(data_dir / "mom_stop12_5.json")
    div_doc = _read_json(data_dir / "holding_dividends.json")
    held_map: Dict[str, Dict[str, Any]] = {}
    for p in (mom.get("portfolio") or {}).get("positions") or mom.get("positions") or []:
        if str(p.get("status", "OPEN")).upper() == "OPEN":
            tk = str(p.get("ticker") or "").upper()
            if tk:
                held_map[tk] = p
    div_by_tk: Dict[str, Dict[str, Any]] = {}
    for ev in (div_doc.get("events") or []):
        tk = str(ev.get("ticker") or "").upper()
        if tk and tk not in div_by_tk:
            div_by_tk[tk] = ev

    price_csv = ROOT / "quant_factor_price_history.csv"
    close_df = None
    if price_csv.exists():
        try:
            import pandas as pd
            raw_df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
            raw_df["Date"] = pd.to_datetime(raw_df["Date"])
            want = {x["ticker"] for x in CORE_STRATEGY_ETFS}
            sub = raw_df[raw_df["Ticker"].isin(want)]
            close_df = sub.pivot(index="Date", columns="Ticker", values="Close").sort_index()
        except Exception:
            close_df = None

    spy_ret63 = 0.0
    if close_df is not None and "SPY" in close_df.columns:
        sp = close_df["SPY"].dropna()
        if len(sp) > 63:
            spy_ret63 = float(sp.iloc[-1] / sp.iloc[-64] - 1.0) * 100.0

    fav_set = {str(x).upper() for x in (favored_arsenal or [])}
    out: List[Dict[str, Any]] = []
    for meta in CORE_STRATEGY_ETFS:
        tk = meta["ticker"]
        r5 = r20 = r63 = vol60 = close_px = None
        above_200 = None
        if close_df is not None and tk in close_df.columns:
            s = close_df[tk].dropna()
            if len(s) >= 2:
                close_px = round(float(s.iloc[-1]), 2)
                if len(s) > 5:
                    r5 = round(float(s.iloc[-1] / s.iloc[-6] - 1.0) * 100.0, 2)
                if len(s) > 20:
                    r20 = round(float(s.iloc[-1] / s.iloc[-21] - 1.0) * 100.0, 2)
                if len(s) > 63:
                    r63 = round(float(s.iloc[-1] / s.iloc[-64] - 1.0) * 100.0, 2)
                    vol60 = round(float(s.pct_change().tail(60).std() * (252.0 ** 0.5) * 100.0), 1)
                if len(s) >= 200:
                    above_200 = bool(float(s.iloc[-1]) >= float(s.tail(200).mean()))

        rel_spy = round(r63 - spy_ret63, 2) if r63 is not None else None
        held = held_map.get(tk)
        held_wt = round(float(held.get("weight_pct") or 0.0), 1) if held else 0.0
        in_fav = tk in fav_set
        div_ev = div_by_tk.get(tk)
        opt = opt_by_tk.get(tk) or {}

        # Composite score (0..100): Trend/Mom + Macro Quadrant Fit + Low-Vol / Live Holding anchor
        score = 50.0
        if above_200 is True:
            score += 12.0
        elif above_200 is False:
            score -= 10.0
        if r63 is not None:
            score += max(-15.0, min(18.0, r63 * 1.1))
        if r20 is not None:
            score += max(-10.0, min(12.0, r20 * 1.4))
        if in_fav:
            score += 10.0
        if held_wt > 0:
            score += 6.0
        if tk == "SHY":
            # 1-3Y T-Bill cash proxy: evaluate as safe-harbor yield reserve, never penalize for low beta or monthly ex-div
            score = round(max(58.0, min(72.0, 58.0 + (6.0 if held_wt > 0 else 0.0) + (4.0 if in_fav else 0.0))), 1)
            rating, rating_zh = "HOLD", "避风港 / 吃息底仓"
        else:
            score = round(max(12.0, min(95.0, score)), 1)
            if score >= 68:
                rating, rating_zh = "OVERWEIGHT", "超配 / 强势"
            elif score >= 48:
                rating, rating_zh = "HOLD", "标配 / 观察"
            else:
                rating, rating_zh = "UNDERWEIGHT", "低配 / 回避"

        bull_parts = []
        if held_wt > 0:
            bull_parts.append(f"现役 X16_THERM 实盘持仓 {held_wt:.1f}%")
        if in_fav:
            bull_parts.append(f"命中桥水【{quad_zh}】优先武器库")
        if above_200 is True:
            bull_parts.append("价格稳居 200 日年线上方，中长期趋势健康")
        if r63 is not None and r63 > 0:
            bull_parts.append(f"63日动量 {r63:+.1f}%（相对 SPY {rel_spy:+.1f}%）")
        if not bull_parts:
            bull_parts.append(f"{meta['role_zh']}，当前等待右侧趋势确认")

        bear_parts = []
        if div_ev:
            dps = div_ev.get("dividend_per_share") or div_ev.get("amount_per_share") or div_ev.get("amount")
            dps_txt = f"${float(dps):.4f}/股" if dps is not None else "已除息"
            bear_parts.append(
                f"近期除息 {div_ev.get('ex_date')} ({dps_txt}，派息日 {div_ev.get('pay_date') or '待公布'})，注意未复权现价跳空"
            )
        if above_200 is False:
            bear_parts.append("跌破 200 日均线，下行趋势未解除")
        if vol60 is not None and vol60 >= 25.0:
            bear_parts.append(f"60日年化波动 {vol60:.1f}% 偏高，仅适合作为受控仓位卫星")
        if opt.get("atm_iv_pct") is not None:
            bear_parts.append(f"期权 ATM IV {opt.get('atm_iv_pct')}% · PCR(OI) {opt.get('pcr_oi')}")
        if not bear_parts:
            bear_parts.append("若宏观象限切换至全面风险偏好（Risk-On），防御资产相对收益可能落后权益")

        out.append({
            "ticker": tk,
            "name_zh": meta["name_zh"],
            "category": meta["category"],
            "role_zh": meta["role_zh"],
            "held_weight_pct": held_wt,
            "in_quadrant_arsenal": in_fav,
            "close": close_px,
            "ret_5d_pct": r5,
            "ret_20d_pct": r20,
            "ret_63d_pct": r63,
            "rel_spy_63d_pct": rel_spy,
            "vol60_pct": vol60,
            "above_sma200": above_200,
            "composite_score": score,
            "rating": rating,
            "rating_zh": rating_zh,
            "bull_thesis_zh": "；".join(bull_parts),
            "bear_risk_zh": "；".join(bear_parts),
            "options_snapshot": {
                "atm_iv_pct": opt.get("atm_iv_pct"),
                "pcr_oi": opt.get("pcr_oi"),
                "put_wall": opt.get("put_wall"),
                "call_wall": opt.get("call_wall"),
            } if opt else None,
        })
    out.sort(key=lambda x: (-1 if x["held_weight_pct"] > 0 else 0, -x["composite_score"]))
    return out


def build_ai_sector_stock_research(
    data_dir: Path = DATA_DIR,
    out_path: Optional[Path] = OUT_JSON,
    with_llm: bool = False,
) -> Dict[str, Any]:
    sec_rot = _read_json(data_dir / "sector_rotation.json")
    leaders = _read_json(data_dir / "sp500_leaders.json")
    news = _read_json(data_dir / "news_data.json")
    opt_doc = _read_json(data_dir / "options_intel.json")
    quad_doc = _read_json(data_dir / "macro_surprise_quadrant.json")
    sec8k_doc = _read_json(data_dir / "sec_8k_alerts.json")
    sm_doc = _read_json(data_dir / "sec_smart_money.json")
    prev_doc = _read_json(out_path) if (out_path and out_path.exists()) else {}

    quadrant = str(quad_doc.get("quadrant") or "NEUTRAL").upper()
    quad_zh = str(quad_doc.get("quadrant_label_zh") or "宏观中性")
    news_by_sec = ((news.get("sector_impact_summary") or {}).get("by_sector") or {})
    opt_by_tk = (opt_doc.get("tickers") or {})

    # 1. Analyze all GICS Sector ETFs
    sector_dossiers: List[Dict[str, Any]] = []
    for s in (sec_rot.get("sectors") or []):
        tk = str(s.get("ticker") or "").upper()
        if not tk:
            continue
        sector_dossiers.append(
            _analyze_sector(s, quadrant, quad_zh, news_by_sec.get(tk) or {}, opt_by_tk.get(tk))
        )
    sector_dossiers.sort(key=lambda x: -x["composite_score"])
    sec_lookup = {s["ticker"]: s for s in sector_dossiers}

    # 2. Index SEC 8-K & Form 4 by ticker
    sec8k_by_tk: Dict[str, List[Dict[str, Any]]] = {}
    for ev in (sec8k_doc.get("events") or []):
        t = str(ev.get("ticker") or "").upper()
        if t:
            sec8k_by_tk.setdefault(t, []).append(ev)
    form4_by_tk: Dict[str, List[Dict[str, Any]]] = {}
    for ev in (sm_doc.get("form4_insiders") or []):
        t = str(ev.get("ticker") or "").upper()
        if t:
            form4_by_tk.setdefault(t, []).append(ev)

    # 3. Analyze Top S&P 500 Leader Stocks (deduplicated)
    seen_st = set()
    raw_stocks: List[Dict[str, Any]] = []
    for st in (leaders.get("bear_resilient") or [])[:8] + (leaders.get("x16_candidates") or [])[:8]:
        t = str((st or {}).get("ticker") or "").upper()
        if t and t not in seen_st:
            seen_st.add(t)
            raw_stocks.append(st)
    stock_dossiers = [
        _analyze_stock(st, sec_lookup, opt_by_tk.get(str(st.get("ticker") or "").upper()), sec8k_by_tk, form4_by_tk)
        for st in raw_stocks[:14]
    ]
    stock_dossiers.sort(key=lambda x: -x["composite_score"])

    # 3.5 Analyze 11 Core Strategy Macro / Defensive / Benchmark ETFs
    etf_dossiers = _build_strategy_etf_dossiers(
        data_dir=data_dir,
        quadrant=quadrant,
        quad_zh=quad_zh,
        favored_arsenal=list(quad_doc.get("favored_arsenal_etfs") or []),
        opt_by_tk=opt_by_tk,
    )

    # 4. Executive Brief & Optional Hash-Cached DeepSeek-Flash Synthesis
    ar_latest = ((sec_rot.get("absorption_ratio") or {}).get("latest") or {})
    opex = opt_doc.get("opex") or {}
    spy_opt = opt_by_tk.get("SPY") or {}
    weak_sectors = sorted(sector_dossiers, key=lambda x: x["composite_score"])

    hash_payload = json.dumps({
        "asof": sec_rot.get("asof_date"),
        "quad": quadrant,
        "top_s": [(s["ticker"], s["composite_score"], s["news_catalyst"]["net_score"]) for s in sector_dossiers[:5]],
        "spy_iv": spy_opt.get("atm_iv_pct"),
    }, sort_keys=True)
    input_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()[:16]

    if with_llm:
        exec_brief, llm_notes, engine = _optional_llm_synthesis(
            quadrant, quad_zh, ar_latest, opex, spy_opt, sector_dossiers, weak_sectors, stock_dossiers, prev_doc, input_hash
        )
    else:
        exec_brief, llm_notes, engine = _optional_llm_synthesis(
            quadrant, quad_zh, ar_latest, opex, spy_opt, sector_dossiers, weak_sectors, stock_dossiers, {}, "no_llm"
        )
        # Preserve deterministic mode unless --with-llm explicitly requested
        if engine == "deepseek-flash":
            engine = "deterministic_quant_v1"

    for s in sector_dossiers:
        if s["ticker"] in llm_notes:
            s["ai_analyst_note"] = llm_notes[s["ticker"]]

    payload = {
        "schema": "ai_sector_stock_research.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": sec_rot.get("asof_date") or leaders.get("asof_date") or datetime.now(timezone.utc).date().isoformat(),
        "read_only_research": True,
        "analyst_engine": engine,
        "llm_input_hash": input_hash,
        "macro_quadrant": quadrant,
        "macro_quadrant_zh": quad_zh,
        "opex": opex,
        "market_options_pulse": opt_doc.get("summary") or {},
        "news_sector_catalysts": news.get("sector_impact_summary") or {},
        "executive_brief_zh": exec_brief,
        "etfs": etf_dossiers,
        "sectors": sector_dossiers,
        "stocks": stock_dossiers,
        "stocks_by_ticker": {x["ticker"]: x for x in stock_dossiers},
    }

    if out_path is not None:
        _atomic_write(out_path, payload)
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build Institutional AI Sector ETF & Stock Deep Research Dossiers")
    ap.add_argument("--with-llm", action="store_true", help="Enable optional hash-cached deepseek-flash analyst synthesis")
    ap.add_argument("--out", default=str(OUT_JSON))
    args = ap.parse_args(argv)
    res = build_ai_sector_stock_research(data_dir=DATA_DIR, out_path=Path(args.out), with_llm=bool(args.with_llm))
    print(
        f"[OK] ai_sector_stock_research.json: {len(res['sectors'])} sectors, {len(res['stocks'])} stocks "
        f"| engine={res['analyst_engine']} | quad={res['macro_quadrant']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
