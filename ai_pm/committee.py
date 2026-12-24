#!/usr/bin/env python3
"""4-Role Multi-Agent Investment Committee Debate Framework (Bull vs Bear vs Macro -> CIO -> 10-Rule Envelope).

Eliminates single-LLM confirmation bias & sycophancy by forcing structured adversarial debate:
  1. Bull Researcher       : Identifies upside momentum, breadth recovery, insider accumulation & constructive catalysts.
  2. Bear Devil's Advocate : Aggressively hunts crash risks, credit stress, VIX inversion, earnings traps & insider dumps.
  3. Macro Liquidity Lead  : Evaluates Fed Net Liquidity (WALCL-TGA-RRP), HY OAS, 10Y-2Y curve & Kritzman Absorption Ratio.
  4. Chief Investment Officer (CIO): Synthesizes the 3 memos into a single structured AIDecisionProposal.
  5. Deterministic Risk Officer: Passes CIO proposal through the unbypassable 10-rule Risk Envelope!

Works 100% deterministically at $0 right now AND supports pluggable live LLM providers via `ai_pm/llm_router.py`.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.prompt_sanitizer import sanitize_context_packet
from ai_pm.risk_envelope import (
    AIDecisionProposal,
    DEFENSIVE_ETF_SET,
    EnvelopeVerdict,
    RiskEnvelopeConfig,
    SAFE_HARBOR_TICKER,
    evaluate_ai_proposal,
)


@dataclass
class AgentMemo:
    role: str
    stance: str            # "BULLISH" | "CAUTIOUS" | "BEARISH" | "NEUTRAL"
    conviction: float      # 0.0 .. 1.0
    key_points: List[str]
    flagged_tickers: List[str]
    deep_analysis_zh: str = ""
    counter_argument_zh: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _bull_researcher(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    sent = pkt.get("sentiment_and_policy") or {}
    f4 = pkt.get("smart_money_form4") or {}
    shortlist = pkt.get("candidate_shortlist") or []
    asset_res = pkt.get("asset_research") or {}
    news_sec = pkt.get("news_sector_catalysts") or {}

    pts: List[str] = []
    flagged: List[str] = []
    score = 0.0

    regime = str(macro.get("regime") or "UNKNOWN")
    spy20 = macro.get("spy_ret_20d_pct")
    spy63 = macro.get("spy_ret_63d_pct")
    breadth = macro.get("sp500_above_sma200_pct")
    if "BULL" in regime.upper():
        score += 0.35
        pts.append(f"主策略处于多头体制 ({regime})，权益仓位权限已全面开启")
    else:
        pts.append(
            f"现役体制 {regime}（SPY 20日 {f'{float(spy20):+.1f}%' if spy20 is not None else '—'} / "
            f"63日 {f'{float(spy63):+.1f}%' if spy63 is not None else '—'}），正紧密跟踪右侧翻多拐点"
        )
    if breadth is not None:
        if float(breadth) >= 55.0:
            score += 0.25
            pts.append(f"标普 500 站上 200 日年线广度健康 ({float(breadth):.1f}%)，具备结构性扩散基础")
        else:
            pts.append(f"标普 500 站上 200 日年线广度 {float(breadth):.1f}%，资金仍集中在少数防御与强趋势龙头")

    liq4w = macro.get("fed_net_liq_4w_chg_b")
    if liq4w is not None and float(liq4w) > 0:
        score += 0.15
        pts.append(f"美联储净流动性近 4 周扩张 (+${float(liq4w):.0f}B)，为风险资产提供短期流动性缓冲")

    tilt = float(sent.get("news_net_tilt") or 0.0)
    bull_secs = news_sec.get("top_bullish") or []
    if tilt > 0.15:
        score += 0.15
        pts.append(f"美股方向性财经新闻偏利多 (净倾度 {tilt:+.2f})")
    elif bull_secs:
        b_txt = "、".join(f"{x.get('name_zh') or x.get('ticker')}({x.get('ticker')})" for x in bull_secs[:3])
        pts.append(f"新闻面定向利好板块：{b_txt}（整体情绪倾度 {tilt:+.2f}）")

    top_secs = asset_res.get("top_sectors") or []
    if top_secs:
        sec_str = "、".join(
            f"{s.get('name_zh')}({s.get('ticker')} {s.get('score')}分/相对SPY {float(s.get('rel_spy_63d_pct') or 0):+.1f}%)"
            for s in top_secs[:3]
        )
        pts.append(f"AI 行业轮动最强前三：{sec_str}")

    top_etfs = [e for e in (asset_res.get("top_etfs") or []) if float(e.get("score") or 0) >= 60]
    if top_etfs:
        etf_str = "、".join(
            f"{e.get('ticker')}({e.get('name_zh')} {e.get('score')}分)"
            for e in top_etfs[:3]
        )
        pts.append(f"核心策略 ETF 多头优势标的：{etf_str}")

    strong_buys = [tk for tk, v in f4.items() if int(v.get("buy_cnt") or 0) > 0 and float(v.get("buy_usd") or 0.0) >= 500_000]
    if strong_buys:
        score += 0.10
        flagged.extend(strong_buys[:4])
        pts.append(f"SEC Form 4 高管真金白银增持：{', '.join(strong_buys[:4])}")

    top_stocks = asset_res.get("top_stocks") or []
    if top_stocks:
        st_str = "、".join(
            f"{st.get('ticker')}({st.get('sector_etf') or st.get('sector')} {st.get('score')}分/63日{float(st.get('ret_63d_pct') or 0):+.1f}%)"
            for st in top_stocks[:3]
        )
        for st in top_stocks[:3]:
            if st.get("ticker") and st["ticker"] not in flagged:
                flagged.append(st["ticker"])
        pts.append(f"AI 标普强股候选龙头：{st_str}")
    elif shortlist:
        top_ldr = [c["ticker"] for c in shortlist[:3] if c.get("passes_x16_filter")]
        if top_ldr:
            pts.append(f"标普强股池达标龙头：{', '.join(top_ldr)}")

    stance = "BULLISH" if score >= 0.55 else ("NEUTRAL" if score >= 0.25 else "CAUTIOUS")
    deep_zh = (
        f"多头视角认为，尽管大盘当前仍受 {regime} 体制约束，但市场并非全面熄火：美联储 4 周净流动性 "
        f"{f'+${float(liq4w):.0f}B' if (liq4w is not None and float(liq4w) >= 0) else (f'${float(liq4w):.0f}B' if liq4w is not None else '平稳')}，"
        f"且行业与个股已出现清晰分化（强势板块集中于 {'、'.join(s.get('ticker', '') for s in top_secs[:3]) or '防御轮动'}，"
        f"抗跌龙头如 {'、'.join(st.get('ticker', '') for st in top_stocks[:3]) or '待确认'} 保持正相对动量）。"
        f"若后续 SPY 确认站稳 200 日线+1.5% 滞回门槛，应第一时间按规则接回强势龙头，避免踏空修复行情。"
    )
    counter_zh = (
        "回应空头质疑：过度永久滞留低波防守仓（UUP/SHY）在跨年或宏观转向窗口存在显著踏空风险，需保持对强势行业与达标龙头的右侧就绪度。"
    )
    return AgentMemo("bull_researcher", stance, round(min(0.95, 0.45 + score * 0.5), 2), pts, flagged, deep_zh, counter_zh)


def _bear_devils_advocate(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    sent = pkt.get("sentiment_and_policy") or {}
    cat = pkt.get("catalysts_14d") or {}
    f4 = pkt.get("smart_money_form4") or {}
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {}
    euler = pkt.get("euler_risk") or {}
    asset_res = pkt.get("asset_research") or {}
    opt = pkt.get("options_pulse") or {}

    pts: List[str] = []
    flagged: List[str] = []
    risk_score = 0.0

    clv = str(macro.get("crisis_overall_level") or "ok").lower()
    if clv == "danger":
        risk_score += 0.40
        pts.append(f"华尔街危机三合一亮红灯 ({macro.get('crisis_overall_label')})")
    elif clv == "warn":
        risk_score += 0.20
        pts.append(f"危机雷达处于警戒区 ({macro.get('crisis_overall_label')})，尚未解除系统性回撤警报")
    else:
        pts.append(f"危机三合一暂处常态 ({macro.get('crisis_overall_label')})，但仍须防范二次回踩")

    # Audit real current portfolio risk concentration via Euler decomposition
    eb = euler.get("euler_risk_contributions") or []
    if eb:
        top_e = max(eb, key=lambda x: abs(float(x.get("risk_contrib_pct") or 0.0)))
        pts.append(
            f"现役实仓风险审计：最大风险源为 {top_e.get('ticker')}（权重 {top_e.get('weight_pct')}% / 欧拉风险贡献 {top_e.get('risk_contrib_pct')}%），"
            f"组合 60日波动 {euler.get('ann_vol_pct', '—')}% · 95%单日VaR ${abs(float(euler.get('var_95_1d_usd') or 0)):.0f} · Beta {euler.get('beta_vs_spy', '—')}"
        )
        if float(top_e.get("weight_pct") or 0) >= 50.0 and top_e.get("ticker") == "UUP":
            pts.append("单一美元因子集中度偏高（UUP > 50%），若美联储突然转鸽或美债收益率急跌，美元回调将直接冲击净值（已挂 -10% 黑天鹅 GTC 止损兜底）")

    vix_r = macro.get("vix_vix3m_ratio")
    if vix_r is not None:
        if float(vix_r) >= 1.0:
            risk_score += 0.20
            pts.append(f"VIX/VIX3M 期限结构倒挂 ({float(vix_r):.2f}x ≥ 1.0)，短期恐慌加剧")
        else:
            pts.append(f"VIX/VIX3M 期限比 {float(vix_r):.2f}x（未倒挂，但需留意假突破后的隐波反抽）")

    ar = macro.get("kritzman_ar_pct")
    if ar is not None:
        if float(ar) >= 82.0:
            risk_score += 0.15
            pts.append(f"Kritzman 行业吸收率偏高 ({float(ar):.1f}%)，分散失效风险上升")
        else:
            pts.append(f"Kritzman 跨资产吸收率 {float(ar):.1f}%（警戒线 82%，密切防范相关性共振飙升）")

    weak_secs = asset_res.get("weak_sectors") or []
    if weak_secs:
        w_str = "、".join(f"{s.get('name_zh')}({s.get('ticker')} {s.get('score')}分)" for s in weak_secs[:3])
        pts.append(f"AI 研报承压行业：{w_str}，显示盘面内部仍有结构性失血")

    spy_opt = opt.get("spy_options") or {}
    if spy_opt.get("atm_iv_pct") is not None:
        pts.append(
            f"SPY 期权风险定价：ATM IV {spy_opt.get('atm_iv_pct')}% · PCR(OI) {spy_opt.get('pcr_oi')} · "
            f"下方 Put Wall ${spy_opt.get('put_wall') or '—'} / 上方 Call Wall ${spy_opt.get('call_wall') or '—'}"
        )

    tilt = float(sent.get("news_net_tilt") or 0.0)
    if tilt <= -0.35:
        risk_score += 0.15
        pts.append(f"财经新闻利空占优 (净倾度 {tilt:+.2f})")

    up_macro = cat.get("upcoming_macro_high_impact") or []
    if up_macro:
        m_str = "、".join(f"{e.get('date')} {e.get('title')}" for e in up_macro[:3])
        pts.append(f"未来 14 天高冲击宏观事件雷区：{m_str}")

    # Check held individual stocks for imminent earnings or insider dumps
    for ev in (cat.get("earnings_minefield_14d") or []):
        tk = str(ev.get("ticker") or "").upper()
        du = int(ev.get("days_until", 99))
        if tk in base_w and tk not in DEFENSIVE_ETF_SET and du <= 3:
            risk_score += 0.20
            flagged.append(tk)
            pts.append(f"持仓 {tk} 临近财报地雷 (T-{du}天)")

    for tk, v in f4.items():
        if tk in base_w and tk not in DEFENSIVE_ETF_SET:
            if int(v.get("buy_cnt") or 0) == 0 and float(v.get("sell_usd") or 0.0) >= 15_000_000:
                risk_score += 0.15
                if tk not in flagged:
                    flagged.append(tk)
                pts.append(f"持仓 {tk} 近期出现大额高管减持 (${float(v['sell_usd'])/1e6:.1f}M, 0 增持)")

    for ev8 in (pkt.get("sec_8k_material_events") or []):
        tk = str(ev8.get("ticker") or "").upper()
        if tk in base_w and tk not in DEFENSIVE_ETF_SET and str(ev8.get("severity") or "") == "critical":
            risk_score += 0.30
            if tk not in flagged:
                flagged.append(tk)
            pts.append(f"持仓 {tk} 触发 SEC 8-K 重大暴雷公告 ({ev8.get('summary_zh')})")

    stance = "BEARISH" if risk_score >= 0.45 else ("CAUTIOUS" if risk_score >= 0.20 else "NEUTRAL")
    deep_zh = (
        f"空头魔鬼代言人强调，在主策略未确认转牛且危机雷达仍处于【{macro.get('crisis_overall_label', '警戒')}】之前，"
        f"任何提前加仓权益的行为都可能遭遇熊市假突破回杀（Whipsaw）。同时针对当前防守仓位，必须正视 "
        f"{', '.join(f'{k} {v*100:.1f}%' for k, v in base_w.items())} 的单因子风险集中度以及未来 14 天宏观事件带来的波动。"
    )
    counter_zh = (
        "反驳多头乐观论：标普强股数量与单周流动性反弹并不等于大盘趋势反转，历史上熊市尾声的假突破回撤往往超过 -8%，宁可少赚头段也不抢跑。"
    )
    return AgentMemo("bear_devils_advocate", stance, round(min(0.95, 0.50 + risk_score * 0.45), 2), pts, flagged, deep_zh, counter_zh)


def _macro_liquidity_analyst(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    opt = pkt.get("options_pulse") or {}
    asset_res = pkt.get("asset_research") or {}
    pts: List[str] = []
    score = 0.0

    quad = macro.get("bridgewater_quadrant") or "NEUTRAL"
    quad_zh = macro.get("bridgewater_quadrant_zh") or "宏观中性"
    gi = macro.get("growth_impulse")
    ii = macro.get("inflation_impulse")
    pts.append(
        f"桥水全天候四象限：【{quad} · {quad_zh}】（增长冲量 {gi if gi is not None else '—'} / 通胀冲量 {ii if ii is not None else '—'}）"
    )
    if str(quad).upper() == "STAGFLATION":
        score -= 0.15
    elif str(quad).upper() == "GOLDILOCKS":
        score += 0.15

    hy = macro.get("hy_oas_pct")
    if hy is not None:
        if float(hy) >= 5.0:
            score -= 0.35
            pts.append(f"高收益债信用利差 HY OAS 恶化 ({float(hy):.2f}% ≥ 5.0%)，实体再融资压力飙升")
        elif float(hy) <= 3.6:
            score += 0.20
            pts.append(f"高收益债信用利差健康 ({float(hy):.2f}% ≤ 3.6%)，信用市场未见恐慌")
        else:
            pts.append(f"高收益债信用利差 HY OAS 处于中性偏紧区间 ({float(hy):.2f}%)，需盯紧 4.5% 警戒线")

    liq_t = macro.get("fed_net_liquidity_t")
    liq4 = macro.get("fed_net_liq_4w_chg_b")
    liq13 = macro.get("fed_net_liq_13w_chg_b")
    if liq13 is not None:
        if float(liq13) < -150.0:
            score -= 0.25
            pts.append(f"美联储净流动性 ({f'${float(liq_t):.2f}T' if liq_t else '—'}) 13 周明显收缩 ({float(liq13):+.0f}B)")
        elif float(liq13) > 100.0:
            score += 0.20
            pts.append(f"美联储净流动性 ({f'${float(liq_t):.2f}T' if liq_t else '—'}) 13 周持续扩张 (+{float(liq13):.0f}B)")
        else:
            pts.append(
                f"美联储净流动性 {f'${float(liq_t):.2f}T' if liq_t else '—'}："
                f"4周 {f'{float(liq4):+.0f}B' if liq4 is not None else '—'} / 13周 {float(liq13):+.0f}B（整体平稳）"
            )

    yc = macro.get("yield_curve_10y2y_pct")
    if yc is not None:
        pts.append(f"美债 10Y-2Y 期限利差 {float(yc):+.2f}%（{'正常正斜率，衰退倒挂已解除' if float(yc) >= 0 else '倒挂区间，警示经济放缓'}）")

    opex = opt.get("opex") or {}
    if opex.get("next_monthly_opex"):
        d_opex = opex.get("days_to_monthly_opex") if opex.get("days_to_monthly_opex") is not None else opex.get("days_to_opex")
        pts.append(f"衍生品日历：下次月度期权到期日 {opex.get('next_monthly_opex')}（距今 {d_opex if d_opex is not None else '—'} 天），留意 Gamma 钉扎效应")

    top_etfs = asset_res.get("top_etfs") or []
    if top_etfs:
        e_summary = " · ".join(
            f"{e.get('ticker')}({e.get('rating_zh')} {e.get('score')}分)"
            for e in top_etfs[:4]
        )
        pts.append(f"跨资产核心 ETF 评分快照：{e_summary}")

    stance = "BEARISH" if score <= -0.30 else ("BULLISH" if score >= 0.25 else "NEUTRAL")
    deep_zh = (
        f"宏观与流动性首席判断，当前组合所处的大环境为【{quad}·{quad_zh}】：信用利差（HY OAS {hy if hy is not None else '—'}%）未爆发系统性危机，"
        f"但美联储净流动性 13 周仅维持中性拉锯，尚不足以驱动普涨牛市。该阶段最契合跨资产防守武器库（美元 UUP、短债 SHY 及黄金/商品 CTA 备选），"
        f"等待增长冲量转正且大盘确认突破后再切换进攻。"
    )
    counter_zh = (
        "平衡多空双方：既不支持盲目追高权益（宏观流动性未大水漫灌），也不支持恐慌清仓避险资产（信用利差未破 5% 崩盘线），维持 X16_THERM 纪律最优。"
    )
    return AgentMemo("macro_liquidity_analyst", stance, round(min(0.92, 0.60 + abs(score) * 0.5), 2), pts, [], deep_zh, counter_zh)


def _legendary_investor_roundtable(
    pkt: Dict[str, Any],
    bull: AgentMemo,
    bear: AgentMemo,
    macro_m: AgentMemo,
    base_w: Dict[str, float],
) -> List[Dict[str, Any]]:
    """3-Persona Legendary Investor Roundtable inspired by `virattt/ai-hedge-fund` (65K+ stars)."""
    macro = pkt.get("macro_and_crisis") or {}
    euler = pkt.get("euler_risk") or {}
    sec_deep = pkt.get("sec_edgar_fundamentals") or []
    asset_res = pkt.get("asset_research") or {}

    shy_w = float(base_w.get(SAFE_HARBOR_TICKER, 0.0)) * 100.0
    uup_w = float(base_w.get("UUP", 0.0)) * 100.0
    top_sec_f = sorted(sec_deep, key=lambda x: -float(x.get("quality_score") or 0))[:3]
    def _fmt_sec_row(c: Dict[str, Any]) -> str:
        yoy = c.get("rev_yoy_pct")
        yoy_s = f"{float(yoy):+.1f}%" if yoy is not None else "—"
        return f"{c.get('ticker')}(营收YoY {yoy_s} / 净利率 {c.get('net_margin_pct')}%)"

    sec_str = "、".join(_fmt_sec_row(c) for c in top_sec_f) if top_sec_f else "待同步最新 SEC 10-Q"

    # 1. Warren Buffett — Moat, Cash Flow & Margin of Safety
    buffett_stance = "CAUTIOUS" if "BEAR" in str(macro.get("regime") or "").upper() else "BULLISH"
    buffett = {
        "persona_id": "warren_buffett",
        "name_zh": "🏛️ 沃伦·巴菲特（护城河与安全边际）",
        "framework": "ai-hedge-fund · Quality & Cash-Flow Discipline",
        "stance": buffett_stance,
        "conviction": 0.84,
        "verdict_zh": (
            f"第一条原则永远是不要亏钱。当前短债现金等价物（SHY {shy_w:.1f}%）提供约 4.3% 无风险票息，无需在市场广度仅 "
            f"{macro.get('sp500_above_sma200_pct', '—')}% 时急于追高。SEC 官方财报监控显示高护城河优质龙头（{sec_str}）"
            f"自由现金流依然强劲，耐心等待合理安全边际与趋势确认后再分批布局。"
        ),
        "action_rule_zh": "坚守高现金流质量门槛，绝不为短期波动放弃安全边际；当前支持 100% 遵循 X16_THERM 纪律。",
    }

    # 2. Stanley Druckenmiller — Macro Liquidity & Asymmetric Trend
    liq4 = macro.get("fed_net_liq_4w_chg_b")
    quad = macro.get("bridgewater_quadrant") or "NEUTRAL"
    top_secs = "、".join(f"{s.get('ticker')}({s.get('score')}分)" for s in (asset_res.get("top_sectors") or [])[:3]) or "防御板块"
    druck_stance = "NEUTRAL" if bull.stance != "BULLISH" else "BULLISH"
    druck = {
        "persona_id": "stanley_druckenmiller",
        "name_zh": "🌊 斯坦利·德鲁肯米勒（宏观流动性与右尾趋势）",
        "framework": "ai-hedge-fund · Macro Liquidity & Momentum",
        "stance": druck_stance,
        "conviction": 0.78,
        "verdict_zh": (
            f"流动性决定中短期方向：美联储 4 周净流动性 {f'{float(liq4):+.0f}B' if liq4 is not None else '平稳'}，"
            f"宏观象限处于【{quad}】，HY OAS 信用利差 {macro.get('hy_oas_pct', '—')}% 未恶化。现在适合持有强势美元/短债趋势"
            f"（UUP {uup_w:.1f}%）并紧盯领先板块（{top_secs}），一旦大盘突破 200 日线滞回区就果断切入右尾龙头。"
        ),
        "action_rule_zh": "绝不左侧抄底，只在 SPY 站稳 SMA200 +1.5% 且流动性配合时顺势重拳出击。",
    }

    # 3. Michael Burry — Deep Tail-Risk & Contrarian Stress Test
    eb = euler.get("euler_risk_contributions") or []
    top_e = max(eb, key=lambda x: abs(float(x.get("risk_contrib_pct") or 0.0))) if eb else {}
    vix_r = macro.get("vix_vix3m_ratio")
    burry_stance = "BEARISH" if bear.stance == "BEARISH" else "CAUTIOUS"
    burry = {
        "persona_id": "michael_burry",
        "name_zh": "🐻 迈克尔·伯里（逆向尾部排雷与集中度拷问）",
        "framework": "ai-hedge-fund · Contrarian Tail-Risk Audit",
        "stance": burry_stance,
        "conviction": 0.81,
        "verdict_zh": (
            f"所有人都只看收益率，我只看哪根承重柱会先断：当前实仓最大单一风险源是 {top_e.get('ticker', 'UUP')}（欧拉风险占比 "
            f"{top_e.get('risk_contrib_pct', '—')}%），VIX/VIX3M 为 {vix_r if vix_r is not None else '—'}x，95% 单日 VaR "
            f"${abs(float(euler.get('var_95_1d_usd') or 0)):.0f}。必须死守 UUP -10% 黑天鹅 GTC 硬止损与 1.0x 零杠杆底线，谨防宏观反转打脸。"
        ),
        "action_rule_zh": "严防单一拥挤因子反杀，保留 10 条硬风控笼与 GTC 硬止损作为不可逾越的防线。",
    }
    return [buffett, druck, burry]


def _two_round_tradingagents_debate(
    pkt: Dict[str, Any],
    bull: AgentMemo,
    bear: AgentMemo,
    macro_m: AgentMemo,
    proposal: AIDecisionProposal,
) -> List[Dict[str, Any]]:
    """2-Round Structured Adversarial Debate Protocol inspired by `TauricResearch/TradingAgents` (126K+ stars)."""
    macro = pkt.get("macro_and_crisis") or {}
    return [
        {
            "round": 1,
            "title_zh": "第一轮 · 立论交锋（多空核心证据摆台）",
            "bull_statement_zh": bull.deep_analysis_zh or "；".join(bull.key_points[:3]),
            "bear_statement_zh": bear.deep_analysis_zh or "；".join(bear.key_points[:3]),
        },
        {
            "round": 2,
            "title_zh": "第二轮 · 质询反驳与 CIO 量化裁决（TradingAgents 辩论协议）",
            "bull_rebuttal_zh": bull.counter_argument_zh or "保持对强势行业与达标龙头的右侧切换就绪度，避免踏空修复行情。",
            "bear_rebuttal_zh": bear.counter_argument_zh or "在危机雷达未彻底转绿前绝不抢跑，宁可少赚头段也不承受熊市假突破回撤。",
            "macro_moderator_zh": macro_m.counter_argument_zh or macro_m.deep_analysis_zh,
            "cio_synthesis_zh": (
                f"终审裁决【{proposal.mode} · 置信度 {int(round(proposal.confidence * 100))}%】：{proposal.thesis} "
                f"定量翻转触发条件：SPY 站稳 SMA200+1.5%（现体制 {macro.get('regime', '—')}）触发进攻评估；"
                f"HY OAS ≥ 5.0% 或 VIX/VIX3M ≥ 1.0x 触发进一步防守。"
            ),
        },
    ]


def run_committee_debate(
    packet: Optional[Dict[str, Any]] = None,
    cio_override_fn: Optional[Callable[[Dict[str, Any], List[AgentMemo]], Optional[AIDecisionProposal]]] = None,
    config: Optional[RiskEnvelopeConfig] = None,
) -> Dict[str, Any]:
    """Run full 4-role debate + prompt sanitization + 10-rule Risk Envelope audit."""
    raw_pkt = packet or build_ai_context_packet(out_path=None)
    pkt, sec_audit = sanitize_context_packet(raw_pkt)
    asof = str(pkt.get("asof_date") or datetime.now(timezone.utc).date().isoformat())

    bull = _bull_researcher(pkt)
    bear = _bear_devils_advocate(pkt)
    macro_m = _macro_liquidity_analyst(pkt)
    memos = [bull, bear, macro_m]

    port = pkt.get("portfolio") or {}
    macro = pkt.get("macro_and_crisis") or {}
    cat = pkt.get("catalysts_14d") or {}
    base_w: Dict[str, float] = {
        str(k).upper(): float(v)
        for k, v in (port.get("baseline_x16_weights") or {}).items()
        if float(v or 0.0) > 1e-6
    } or {SAFE_HARBOR_TICKER: 0.98}

    proposal: Optional[AIDecisionProposal] = None
    if cio_override_fn is not None:
        proposal = cio_override_fn(pkt, memos)

    if proposal is None:
        target_w = dict(base_w)
        vetoed = list(bear.flagged_tickers)
        mode = "baseline_hold"
        conf = 0.80

        # CIO synthesis rules: require Bear + Macro alignment before overriding frozen X16_THERM baseline
        if vetoed:
            for tk in vetoed:
                if tk in target_w and tk not in DEFENSIVE_ETF_SET:
                    cut = target_w[tk] * 0.50
                    target_w[tk] = round(target_w[tk] - cut, 4)
                    target_w[SAFE_HARBOR_TICKER] = round(target_w.get(SAFE_HARBOR_TICKER, 0.0) + cut, 4)
            mode = "veto_overlay"
            conf = round(0.5 * (bear.conviction + macro_m.conviction), 2)
            thesis = f"投委会裁决（空头挑刺官触发排雷）：对 {', '.join(vetoed)} 减半降险并暂泊 SHY，规避财报/内部人跳空风险。"
            invalidation = "事件落地且股价站稳 20 日自适应止损线后恢复 X16_THERM 基准。"
        elif bear.stance == "BEARISH" and macro_m.stance == "BEARISH":
            non_shy = sum(w for k, w in target_w.items() if k != SAFE_HARBOR_TICKER)
            if non_shy > 0.10:
                freed = 0.0
                for tk in list(target_w.keys()):
                    if tk == SAFE_HARBOR_TICKER:
                        continue
                    d_w = target_w[tk] * 0.20
                    target_w[tk] = round(target_w[tk] - d_w, 4)
                    freed += d_w
                target_w[SAFE_HARBOR_TICKER] = round(target_w.get(SAFE_HARBOR_TICKER, 0.0) + freed, 4)
                mode = "regime_alloc"
                conf = round(0.5 * (bear.conviction + macro_m.conviction), 2)
                thesis = "投委会双重熊市共识（空头风控 + 宏观流动性均看空）：将非现金仓位防御性下调 20% 转泊 SHY。"
                invalidation = "当危机三合一转绿或宏观流动性回归中性时恢复 X16_THERM 满配。"
            else:
                thesis = "投委会维持防守，当前组合已高度配置 SHY 短债，与 X16_THERM 基准完全一致。"
                invalidation = "大盘 SPY 站上 200 日线+1.5% 且信用利差回落。"
        else:
            thesis = (
                f"投委会辩论结论（多头={bull.stance} / 空头={bear.stance} / 宏观={macro_m.stance}）："
                f"未形成压倒性偏离共识，严格尊重并跟随冻结量化基准 X16_THERM。"
            )
            invalidation = "若空头与宏观双双转空（红灯共振）或持仓触发事件排雷，启动防御偏离。"

        proposal = AIDecisionProposal(
            asof_date=asof,
            mode=mode,
            target_weights=target_w,
            confidence=max(0.56, min(0.95, conf)),
            thesis=thesis,
            invalidation=invalidation,
            vetoed_tickers=vetoed,
            cited_evidence=[p for mm in memos for p in mm.key_points[:2]],
            model_id="committee_4role_deterministic_v1",
        )

    allowed = set(m.X11_ETF_SET) | set(base_w.keys()) | DEFENSIVE_ETF_SET | {
        str(c.get("ticker") or "").upper() for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    sector_map = {
        str(c.get("ticker") or "").upper(): str(c.get("sector") or "Unknown")
        for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    e_map = {str(e.get("ticker") or "").upper(): int(e.get("days_until", 99)) for e in (cat.get("earnings_minefield_14d") or [])}

    verdict: EnvelopeVerdict = evaluate_ai_proposal(
        proposal=proposal,
        baseline_weights=base_w,
        allowed_universe=allowed,
        sector_map=sector_map,
        etf_set=m.X11_ETF_SET,
        crisis_overall_level=str(macro.get("crisis_overall_level") or "ok"),
        earnings_days_map=e_map,
        insider_form4_map=pkt.get("smart_money_form4") or {},
        config=config,
    )

    asset_res = pkt.get("asset_research") or {}
    top_etf_txt = "、".join(
        f"{e.get('ticker')}({e.get('rating_zh')} {e.get('score')}分)"
        for e in (asset_res.get("top_etfs") or [])[:4]
    ) or "—"
    top_sec_txt = "、".join(
        f"{s.get('name_zh')}({s.get('ticker')} {s.get('score')}分)"
        for s in (asset_res.get("top_sectors") or [])[:3]
    ) or "—"
    top_stk_txt = "、".join(
        f"{st.get('ticker')}({st.get('sector_etf') or st.get('sector')} {st.get('score')}分)"
        for st in (asset_res.get("top_stocks") or [])[:3]
    ) or "—"
    cio_briefing: Dict[str, Any] = {
        "debate_rebuttal_zh": (
            f"CIO 综合裁决：多头（{bull.stance}）指出了 {top_sec_txt} 与 {top_stk_txt} 的结构性抗跌机会；"
            f"空头（{bear.stance}）重点警示了现役防守仓的单一因子暴露与潜在假突破风险；"
            f"宏观首席（{macro_m.stance}）确认当前处于【{macro.get('bridgewater_quadrant') or '—'}·{macro.get('bridgewater_quadrant_zh') or '—'}】。"
            f"三方尚未形成压倒性偏离共识，执行最严格风控纪律：100% 尊重并跟随冻结量化基准 X16_THERM。"
        ),
        "asset_verdicts": {
            "core_etfs": top_etf_txt,
            "leading_sectors": top_sec_txt,
            "leader_stocks": top_stk_txt,
        },
        "watch_next_5d": [
            "观察 SPY 是否站稳 200 日年线 +1.5% 滞回门槛（触发熊转牛右腿评估）",
            "盯紧 UUP -10% 黑天鹅 GTC 止损安全垫与 12-28 年度分红派息到账对账",
            "监控 HY OAS 是否突破 4.5%/5.0% 以及 VIX/VIX3M 是否出现倒挂（≥1.0x）",
            "跟踪 14 天内高冲击宏观事件与龙头财报落地后的行业轮动方向",
        ],
    }

    roundtable = _legendary_investor_roundtable(pkt, bull, bear, macro_m, base_w)
    debate_rounds = _two_round_tradingagents_debate(pkt, bull, bear, macro_m, proposal)

    return {
        "schema": "ai_committee.v2",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "debate_engine": "deterministic_enriched_v3_tradingagents_roundtable",
        "prompt_security_audit": sec_audit,
        "memos": [mm.to_dict() for mm in memos],
        "legendary_roundtable": roundtable,
        "debate_rounds": debate_rounds,
        "cio_proposal": proposal.to_dict(),
        "cio_briefing": cio_briefing,
        "risk_verdict": verdict.to_dict(),
    }


def enrich_committee_with_llm(
    committee_res: Dict[str, Any],
    packet: Dict[str, Any],
    endpoint: Any,
    budget_path: Optional[Path] = None,
    urlopen_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Upgrade the 4-role debate memos & CIO synthesis using a live LLM (e.g. DeepSeek/Gemini/Claude).

    Strictly read-only narrative & analytical synthesis: NEVER bypasses the 10-rule Risk Envelope
    and gracefully retains the already-enriched deterministic debate if the API call fails.
    """
    if endpoint is None:
        return committee_res
    try:
        import urllib.request
        from ai_pm.llm_router import (
            BUDGET_PATH,
            DEFAULT_DAILY_TOKEN_CAP,
            _check_and_add_budget,
            extract_json_object,
        )
    except Exception:
        return committee_res

    clean_pkt, _ = sanitize_context_packet(packet)
    req_data = {
        "asof_date": clean_pkt.get("asof_date"),
        "portfolio": {
            "baseline_x16_weights": (clean_pkt.get("portfolio") or {}).get("baseline_x16_weights"),
            "broker_equity": (clean_pkt.get("portfolio") or {}).get("broker_equity"),
            "reconcile_health": (clean_pkt.get("portfolio") or {}).get("reconcile_health"),
        },
        "euler_risk": clean_pkt.get("euler_risk"),
        "macro_and_crisis": clean_pkt.get("macro_and_crisis"),
        "options_pulse": clean_pkt.get("options_pulse"),
        "news_sector_catalysts": clean_pkt.get("news_sector_catalysts"),
        "asset_research": clean_pkt.get("asset_research"),
        "catalysts_14d": clean_pkt.get("catalysts_14d"),
        "sec_8k_material_events": (clean_pkt.get("sec_8k_material_events") or [])[:5],
        "quant_committee_anchor": {
            "memos": committee_res.get("memos"),
            "cio_proposal": committee_res.get("cio_proposal"),
        },
    }
    sys_prompt = (
        "你是华尔街顶级买方多策略基金的投委会记录官，需要把给定的真实量化数据撰写成【机构级中文四角色深度辩论实录】。\n"
        "严禁编造任何未出现在 JSON 中的数字或新闻；必须结合实仓 ETF（如 UUP/SHY）、欧拉风险贡献、桥水四象限、"
        "期权结构（IV/PCR/Put-Call Wall）、最强/最弱行业与标普龙头个股进行深度交锋。\n"
        "严格仅输出单个 JSON 对象（不要 markdown 代码块），结构如下：\n"
        '{"bull":{"stance":"BULLISH|NEUTRAL|CAUTIOUS","conviction":0.55,"deep_analysis_zh":"120-180字深度多头论述","key_points":["要点1","要点2","要点3","要点4","要点5"],"counter_argument_zh":"50字内反驳空头"},'
        '"bear":{"stance":"BEARISH|CAUTIOUS|NEUTRAL","conviction":0.60,"deep_analysis_zh":"120-180字深度空头拷问与持仓排雷","key_points":["要点1","要点2","要点3","要点4","要点5"],"counter_argument_zh":"50字内反驳多头"},'
        '"macro":{"stance":"BULLISH|NEUTRAL|BEARISH","conviction":0.65,"deep_analysis_zh":"120-180字宏观流动性/四象限/期权/跨资产ETF深析","key_points":["要点1","要点2","要点3","要点4","要点5"],"counter_argument_zh":"50字内平衡多空"},'
        '"cio":{"thesis":"100-150字CIO终审核心结论","debate_rebuttal_zh":"120-180字逐点回应多空与宏观分歧的裁决理由","invalidation":"明确量化失效线","watch_next_5d":["观察点1","观察点2","观察点3","观察点4"]}}'
    )
    user_prompt = json.dumps(req_data, ensure_ascii=False)
    est_tokens = max(1200, (len(user_prompt) + len(sys_prompt)) // 3 + 1500)
    ok_budget, _ = _check_and_add_budget(est_tokens, budget_path=budget_path or BUDGET_PATH, cap=DEFAULT_DAILY_TOKEN_CAP)
    if not ok_budget:
        return committee_res

    prov = str(getattr(endpoint, "provider", "") or "").strip().lower()
    timeout_sec = max(30, int(getattr(endpoint, "timeout_sec", 30) or 30))
    fn = urlopen_fn or urllib.request.urlopen
    raw_content = ""
    try:
        if prov == "openai_compatible":
            url = (getattr(endpoint, "base_url", "") or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
            payload = json.dumps({
                "model": endpoint.model,
                "temperature": 0.25,
                "max_tokens": 2400,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {endpoint.api_key}"},
                method="POST",
            )
            with fn(req, timeout=timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = d["choices"][0]["message"]["content"]
        elif prov == "gemini":
            base = (getattr(endpoint, "base_url", "") or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            url = f"{base}/models/{endpoint.model}:generateContent?key={endpoint.api_key}"
            payload = json.dumps({
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with fn(req, timeout=timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = d["candidates"][0]["content"]["parts"][0]["text"]
        elif prov == "anthropic":
            url = (getattr(endpoint, "base_url", "") or "https://api.anthropic.com/v1").rstrip("/") + "/messages"
            payload = json.dumps({
                "model": endpoint.model,
                "max_tokens": 2400,
                "temperature": 0.25,
                "system": sys_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "x-api-key": endpoint.api_key, "anthropic-version": "2023-06-01"},
                method="POST",
            )
            with fn(req, timeout=timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = "".join(b.get("text", "") for b in (d.get("content") or []) if isinstance(b, dict))
        else:
            return committee_res
    except Exception:
        return committee_res

    parsed = extract_json_object(raw_content)
    if not isinstance(parsed, dict):
        return committee_res

    out = json.loads(json.dumps(committee_res))
    role_key_map = {
        "bull_researcher": "bull",
        "bear_devils_advocate": "bear",
        "macro_liquidity_analyst": "macro",
    }
    valid_stances = {"BULLISH", "CAUTIOUS", "BEARISH", "NEUTRAL"}
    for mm in out.get("memos") or []:
        rk = role_key_map.get(mm.get("role", ""))
        src = parsed.get(rk) if rk else None
        if not isinstance(src, dict):
            continue
        st = str(src.get("stance") or "").upper()
        if st in valid_stances:
            mm["stance"] = st
        try:
            cv = float(src.get("conviction"))
            if 0.05 <= cv <= 0.99:
                mm["conviction"] = round(cv, 2)
        except Exception:
            pass
        kps = [str(x).strip() for x in (src.get("key_points") or []) if str(x).strip()]
        if len(kps) >= 3:
            mm["key_points"] = kps[:7]
        da = str(src.get("deep_analysis_zh") or "").strip()
        if len(da) >= 20:
            mm["deep_analysis_zh"] = da
        ca = str(src.get("counter_argument_zh") or "").strip()
        if len(ca) >= 10:
            mm["counter_argument_zh"] = ca

    cio_src = parsed.get("cio") if isinstance(parsed.get("cio"), dict) else {}
    if cio_src:
        if str(cio_src.get("thesis") or "").strip():
            out["cio_proposal"]["thesis"] = str(cio_src["thesis"]).strip()
        if str(cio_src.get("invalidation") or "").strip():
            out["cio_proposal"]["invalidation"] = str(cio_src["invalidation"]).strip()
        out["cio_proposal"]["model_id"] = f"{prov}:{endpoint.model}"
        cb = out.setdefault("cio_briefing", {})
        if str(cio_src.get("debate_rebuttal_zh") or "").strip():
            cb["debate_rebuttal_zh"] = str(cio_src["debate_rebuttal_zh"]).strip()
        w5 = [str(x).strip() for x in (cio_src.get("watch_next_5d") or []) if str(x).strip()]
        if w5:
            cb["watch_next_5d"] = w5[:5]
        out["debate_engine"] = f"live_llm:{endpoint.model}"
    return out


def main() -> int:
    res = run_committee_debate()
    out = DATA_DIR / "ai_committee_latest.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stances = {mm["role"]: mm["stance"] for mm in res["memos"]}
    print(f"[OK] AI 4-Role Committee -> {out} | stances={stances} | verdict={res['risk_verdict']['status']} ({res['risk_verdict']['checks_passed']}/10)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
