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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _bull_researcher(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    sent = pkt.get("sentiment_and_policy") or {}
    f4 = pkt.get("smart_money_form4") or {}
    shortlist = pkt.get("candidate_shortlist") or []

    pts: List[str] = []
    flagged: List[str] = []
    score = 0.0

    regime = str(macro.get("regime") or "")
    if "BULL" in regime.upper():
        score += 0.35
        pts.append(f"主策略处于多头体制 ({regime})")
    breadth = macro.get("sp500_above_sma200_pct")
    if breadth is not None and float(breadth) >= 55.0:
        score += 0.25
        pts.append(f"标普 500 站上 200 日年线广度健康 ({breadth}%)")
    liq4w = macro.get("fed_net_liq_4w_chg_b")
    if liq4w is not None and float(liq4w) > 0:
        score += 0.15
        pts.append(f"美联储净流动性近 4 周扩张 (+${float(liq4w):.0f}B)")
    tilt = float(sent.get("news_net_tilt") or 0.0)
    if tilt > 0.15:
        score += 0.15
        pts.append(f"美股方向性财经新闻偏利多 (净倾度 {tilt:+.2f})")

    strong_buys = [tk for tk, v in f4.items() if int(v.get("buy_cnt") or 0) > 0 and float(v.get("buy_usd") or 0.0) >= 500_000]
    if strong_buys:
        score += 0.10
        flagged.extend(strong_buys[:4])
        pts.append(f"SEC Form 4 高管公开增持：{', '.join(strong_buys[:4])}")
    if shortlist:
        top_ldr = [c["ticker"] for c in shortlist[:3] if c.get("passes_x16_filter")]
        if top_ldr:
            pts.append(f"标普强股池达标龙头：{', '.join(top_ldr)}")
    if not pts:
        pts.append("当前市场处于弱势/防守阶段，缺乏高赔率进攻证据，尊重纪律观望。")

    stance = "BULLISH" if score >= 0.55 else ("NEUTRAL" if score >= 0.25 else "CAUTIOUS")
    return AgentMemo("bull_researcher", stance, round(min(0.95, 0.45 + score * 0.5), 2), pts, flagged)


def _bear_devils_advocate(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    sent = pkt.get("sentiment_and_policy") or {}
    cat = pkt.get("catalysts_14d") or {}
    f4 = pkt.get("smart_money_form4") or {}
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {}

    pts: List[str] = []
    flagged: List[str] = []
    risk_score = 0.0

    clv = str(macro.get("crisis_overall_level") or "ok").lower()
    if clv == "danger":
        risk_score += 0.40
        pts.append(f"华尔街危机三合一亮红灯 ({macro.get('crisis_overall_label')})")
    elif clv == "warn":
        risk_score += 0.20
        pts.append(f"危机雷达处于警戒区 ({macro.get('crisis_overall_label')})")

    vix_r = macro.get("vix_vix3m_ratio")
    if vix_r is not None and float(vix_r) >= 1.0:
        risk_score += 0.20
        pts.append(f"VIX/VIX3M 期限结构倒挂 ({float(vix_r):.2f}x ≥ 1.0)，短期恐慌加剧")

    ar = macro.get("kritzman_ar_pct")
    if ar is not None and float(ar) >= 82.0:
        risk_score += 0.15
        pts.append(f"Kritzman 行业吸收率偏高 ({float(ar):.1f}%)，分散失效风险上升")

    tilt = float(sent.get("news_net_tilt") or 0.0)
    if tilt <= -0.35:
        risk_score += 0.15
        pts.append(f"财经新闻利空占优 (净倾度 {tilt:+.2f})")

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

    # Check official SEC EDGAR 8-K critical blowups (Item 4.02 restatement, 1.03 bankruptcy, 3.01 delisting)
    for ev8 in (pkt.get("sec_8k_material_events") or []):
        tk = str(ev8.get("ticker") or "").upper()
        if tk in base_w and tk not in DEFENSIVE_ETF_SET and str(ev8.get("severity") or "") == "critical":
            risk_score += 0.30
            if tk not in flagged:
                flagged.append(tk)
            pts.append(f"持仓 {tk} 触发 SEC 8-K 重大暴雷公告 ({ev8.get('summary_zh')})")

    if not pts:
        pts.append("当前未发现致命系统性尾部风险或持仓财报雷区。")

    stance = "BEARISH" if risk_score >= 0.45 else ("CAUTIOUS" if risk_score >= 0.20 else "NEUTRAL")
    return AgentMemo("bear_devils_advocate", stance, round(min(0.95, 0.50 + risk_score * 0.45), 2), pts, flagged)


def _macro_liquidity_analyst(pkt: Dict[str, Any]) -> AgentMemo:
    macro = pkt.get("macro_and_crisis") or {}
    pts: List[str] = []
    score = 0.0

    hy = macro.get("hy_oas_pct")
    if hy is not None:
        if float(hy) >= 5.0:
            score -= 0.35
            pts.append(f"高收益债信用利差 HY OAS 恶化 ({float(hy):.2f}% ≥ 5.0%)")
        elif float(hy) <= 3.6:
            score += 0.20
            pts.append(f"高收益债信用利差健康 ({float(hy):.2f}%)")
        else:
            pts.append(f"HY OAS 处于中性区间 ({float(hy):.2f}%)")

    liq13 = macro.get("fed_net_liq_13w_chg_b")
    if liq13 is not None:
        if float(liq13) < -150.0:
            score -= 0.25
            pts.append(f"美联储净流动性 13 周明显收缩 ({float(liq13):+.0f}B)")
        elif float(liq13) > 100.0:
            score += 0.20
            pts.append(f"美联储净流动性 13 周扩张 (+{float(liq13):.0f}B)")
        else:
            pts.append(f"美联储净流动性 13 周平稳 ({float(liq13):+.0f}B)")

    yc = macro.get("yield_curve_10y2y_pct")
    if yc is not None:
        pts.append(f"美债 10Y-2Y 期限利差 {float(yc):+.2f}%")

    stance = "BEARISH" if score <= -0.30 else ("BULLISH" if score >= 0.25 else "NEUTRAL")
    return AgentMemo("macro_liquidity_analyst", stance, round(min(0.92, 0.60 + abs(score) * 0.5), 2), pts, [])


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

    return {
        "schema": "ai_committee.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "prompt_security_audit": sec_audit,
        "memos": [mm.to_dict() for mm in memos],
        "cio_proposal": proposal.to_dict(),
        "risk_verdict": verdict.to_dict(),
    }


def main() -> int:
    res = run_committee_debate()
    out = DATA_DIR / "ai_committee_latest.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stances = {mm["role"]: mm["stance"] for mm in res["memos"]}
    print(f"[OK] AI 4-Role Committee -> {out} | stances={stances} | verdict={res['risk_verdict']['status']} ({res['risk_verdict']['checks_passed']}/10)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
