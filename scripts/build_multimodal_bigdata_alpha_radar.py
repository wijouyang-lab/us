#!/usr/bin/env python3
"""Phase 126: Institutional Multimodal Quant x Bigdata.com NLP Sentiment & Transcript Alpha Radar.

Fuses:
  1. Quantitative Multi-School Consensus (Greenblatt Magic, Min-Corr 15, AHXZ dVIX-Neutral Quality 15,
     Blitz Residual Mom, Munger Cannibals, Minervini SEPA+VCP)
  2. Live Bigdata.com Institutional Alternative Data (Portfolio Tearsheet: real-time RavenPack media sentiment,
     latest quarterly EPS surprise, analyst consensus target upside, plus Quartr earnings-call transcripts & Benzinga/Reuters news)

Distinguishes FOUR institutional action regimes:
  - MULTIMODAL_RESONANCE : Quant consensus + Positive/Accelerating Bigdata Sentiment + EPS Beat confirmed
  - SPILLOVER_NOISE_PASS : Raw negative sentiment caused by entity co-mention spillover (e.g., CME FedWatch cited in market selloff articles), NOT company deterioration
  - EVENT_DIVERGENCE_WAIT: Strong long-term fundamentals/PT upside colliding with acute geopolitical/macro shock (wait for technical confirmation)
  - FORENSIC_TRAP_ALERT  : Trailing Quant says BUY, but Bigdata earnings call / downgrade caught forward guidance withdrawal or structural disruption!

STRICTLY READ-ONLY RESEARCH RADAR: never modifies frozen live X16_THERM ledgers!
Outputs: dashboard/data/bigdata_multimodal_alpha_radar.json
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "dashboard" / "data" / "bigdata_multimodal_alpha_radar.json"

# Grounded 100% verbatim in Bigdata.com Portfolio Tearsheet (2026-12-28 21:00 UTC) + Quartr Transcripts & News (2026-12-29)
RECORDS: List[Dict[str, Any]] = [
    {
        "ticker": "REGN", "company": "Regeneron Pharmaceuticals Inc.", "rp_entity_id": "589803",
        "quant_votes": 3, "quant_schools": ["Min-Corr 15", "Blitz 残差", "Minervini VCP"],
        "price_usd": 1040.00, "chg_1d_pct": -0.91, "market_cap_b": 108.57,
        "eps_period": "Q3 FY2026", "eps_actual": 20.07, "eps_est": 16.51, "eps_surprise_pct": 21.56,
        "price_target_usd": 937.29, "pt_upside_pct": -9.88,
        "bigdata_sentiment": 0.51, "sentiment_dir": "↑",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态共振冠军",
        "evidence_zh": "全库 16 强最高多头情绪 (+0.51 ↑) + Q3 EPS 超预期 +21.6%！10/30 Q3 电话会确认营收 +36%、非GAAP EPS +70%、Dupixent 达 $65亿(+35%)、EYLEA HD +62%，且 Q4 将确认赛诺菲 $10 亿一次性合作预付款，并临近 EYLEA HD 预充注射器 FDA 审批。",
        "source_label": "Bigdata.com · Quartr Q3 2026 Transcript (2026-10-30)",
        "source_url": "https://app.bigdata.com/documents/1B87E6F24A1C939F20F6BA78DFB020D6",
    },
    {
        "ticker": "MRNA", "company": "Moderna Inc.", "rp_entity_id": "8EA478",
        "quant_votes": 2, "quant_schools": ["Blitz 残差", "Minervini VCP"],
        "price_usd": 234.82, "chg_1d_pct": -6.39, "market_cap_b": 101.50,
        "eps_period": "Q3 FY2026", "eps_actual": 0.38, "eps_est": -1.10, "eps_surprise_pct": 134.55,
        "price_target_usd": 137.62, "pt_upside_pct": -41.39,
        "bigdata_sentiment": 0.32, "sentiment_dir": "↑",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态共振 · 波动较高",
        "evidence_zh": "机构情绪排名第二 (+0.32 ↑)，Q3 意外扭亏为盈 (+$0.38 vs 预期 -$1.10，超预期 +134.6%)；但现价已高于卖方均价目标 $137.62 且单日波动大 (-6.39%)，严格按量化 -15% 止损仓位控制。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "PLTR", "company": "Palantir Technologies Inc.", "rp_entity_id": "F1C69A",
        "quant_votes": 4, "quant_schools": ["Min-Corr 15", "Blitz 残差", "AHXZ 波动率中性", "Minervini VCP"],
        "price_usd": 206.82, "chg_1d_pct": -0.64, "market_cap_b": 480.16,
        "eps_period": "Q3 FY2026", "eps_actual": 0.44, "eps_est": 0.41, "eps_surprise_pct": 8.35,
        "price_target_usd": 223.43, "pt_upside_pct": 8.03,
        "bigdata_sentiment": 0.04, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 4流派量化总共识 · 正面确认",
        "evidence_zh": "4 大独立量化流派共同选中（全库最高量化共识），Bigdata 情绪平稳偏多 (+0.04 →)、Q3 EPS 超预期 +8.35%、华尔街一致目标价 $223.43（中位数 $245，上行 +8.0%），无负面法医警示。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "MA", "company": "Mastercard Inc.", "rp_entity_id": "55C9B5",
        "quant_votes": 2, "quant_schools": ["AHXZ 波动率中性 (#1)", "Blitz 残差"],
        "price_usd": 682.01, "chg_1d_pct": -0.51, "market_cap_b": 597.18,
        "eps_period": "Q3 FY2026", "eps_actual": 5.31, "eps_est": 5.17, "eps_surprise_pct": 2.71,
        "price_target_usd": 704.79, "pt_upside_pct": 3.34,
        "bigdata_sentiment": 0.07, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态稳健共振",
        "evidence_zh": "AHXZ ΔVIX 波动率中性质量榜第 1 名！Bigdata 情绪正面稳定 (+0.07 →)、Q3 EPS 稳健超预期 +2.71%、目标价 $704.79 (+3.3%)，高毛利低波动高质量底仓标杆。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "LH", "company": "Labcorp Holdings Inc.", "rp_entity_id": "9F6B1A",
        "quant_votes": 3, "quant_schools": ["Min-Corr 15", "Blitz 残差", "Minervini VCP"],
        "price_usd": 382.61, "chg_1d_pct": 0.35, "market_cap_b": 30.96,
        "eps_period": "Q3 FY2026", "eps_actual": 4.78, "eps_est": 4.64, "eps_surprise_pct": 3.02,
        "price_target_usd": 389.89, "pt_upside_pct": 1.90,
        "bigdata_sentiment": 0.09, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 3流派共识 · 正面情绪",
        "evidence_zh": "3 大量化流派共同入选，Bigdata 情绪正面 (+0.09 →)、Q3 EPS 超预期 +3.02%、目标价 $389.89 (+1.9%)，医疗诊断现金流稳健、与科技股低相关。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "MCK", "company": "McKesson Corp.", "rp_entity_id": "4A5C8D",
        "quant_votes": 2, "quant_schools": ["Min-Corr 15", "Blitz 残差"],
        "price_usd": 1098.50, "chg_1d_pct": 0.52, "market_cap_b": 126.18,
        "eps_period": "Q2 FY2027", "eps_actual": 11.68, "eps_est": 10.72, "eps_surprise_pct": 8.96,
        "price_target_usd": 998.57, "pt_upside_pct": -9.10,
        "bigdata_sentiment": 0.04, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态稳健共振",
        "evidence_zh": "Q2 FY2027 EPS 超预期 +8.96% ($11.68 vs $10.72)，Bigdata 情绪正向 (+0.04 →)，医药分销防御属性极强、无负面指引。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "TMO", "company": "Thermo Fisher Scientific Inc.", "rp_entity_id": "8665BA",
        "quant_votes": 2, "quant_schools": ["Min-Corr 15", "Blitz 残差"],
        "price_usd": 727.25, "chg_1d_pct": -0.14, "market_cap_b": 269.84,
        "eps_period": "Q3 FY2026", "eps_actual": 6.68, "eps_est": 6.40, "eps_surprise_pct": 4.37,
        "price_target_usd": 736.81, "pt_upside_pct": 1.31,
        "bigdata_sentiment": 0.03, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态稳健共振",
        "evidence_zh": "Bigdata 情绪正向平稳 (+0.03 →)，Q3 EPS 超预期 +4.37%，目标价 $736.81 (+1.3%)，生命科学仪器复苏共振。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "CRL", "company": "Charles River Labs International Inc.", "rp_entity_id": "B13B68",
        "quant_votes": 2, "quant_schools": ["Blitz 残差", "Minervini VCP"],
        "price_usd": 361.40, "chg_1d_pct": 0.31, "market_cap_b": 17.26,
        "eps_period": "Q3 FY2026", "eps_actual": 3.09, "eps_est": 2.97, "eps_surprise_pct": 4.04,
        "price_target_usd": 320.43, "pt_upside_pct": -11.34,
        "bigdata_sentiment": 0.03, "sentiment_dir": "→",
        "verdict_code": "MULTIMODAL_RESONANCE", "verdict_zh": "🔥 双模态稳健共振",
        "evidence_zh": "Bigdata 情绪平稳偏多 (+0.03 →)，Q3 EPS 超预期 +4.04%，CRO 行业困境反转趋势得到价格与财报双重验证。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "CME", "company": "CME Group Inc.", "rp_entity_id": "5DD486",
        "quant_votes": 1, "quant_schools": ["Min-Corr 15 (#1)"],
        "price_usd": 321.86, "chg_1d_pct": -0.03, "market_cap_b": 115.24,
        "eps_period": "Q3 FY2026", "eps_actual": 3.02, "eps_est": 2.99, "eps_surprise_pct": 1.00,
        "price_target_usd": 317.40, "pt_upside_pct": -1.39,
        "bigdata_sentiment": -0.49, "sentiment_dir": "↓",
        "verdict_code": "SPILLOVER_NOISE_PASS", "verdict_zh": "⚖️ 情绪共现噪音澄清（非基本面恶化）",
        "evidence_zh": "NLP 深度溯源抓出关键伪负信号：CME 原始媒体情绪读数 -0.49 ↓ 并非公司本身利空，而是 12/28 多篇美股/加密大跌新闻引用了「CME FedWatch 显示美联储 1 月加息概率升至 85%」引发的实体共现溢出！实际上利率波动升温反而是 CME 期货成交量顺风，可保留量化仓位。",
        "source_label": "Bigdata.com · Benzinga News Audit (2026-12-28)",
        "source_url": "https://app.bigdata.com/documents/4B74765B3090F550ACE12706D7A08276?cnum=1",
    },
    {
        "ticker": "MU", "company": "Micron Technology Inc.", "rp_entity_id": "49BBBC",
        "quant_votes": 1, "quant_schools": ["Greenblatt 神奇公式 (#6)"],
        "price_usd": 746.26, "chg_1d_pct": -1.81, "market_cap_b": 859.51,
        "eps_period": "Q1 FY2027", "eps_actual": 39.93, "eps_est": 38.51, "eps_surprise_pct": 3.69,
        "price_target_usd": 1399.00, "pt_upside_pct": 87.47,
        "bigdata_sentiment": -0.33, "sentiment_dir": "↓",
        "verdict_code": "EVENT_DIVERGENCE_WAIT", "verdict_zh": "⏳ 强基本面遇突发政策冲击 · 等企稳",
        "evidence_zh": "剧烈多空分歧：12/17 Q1 FY2027 电话会确认 HBM4/HBM5 产能 2027-2028 比 2026 更紧缺且签下苹果多年战略协议（华尔街均价目标 $1,399，+87% 空间）；但 12/29 凌晨突发五角大楼将长鑫存储 CXMT 移出 1260H 军工黑名单 + 1/1 芯片出口新法生效导致情绪跌至 -0.33 ↓，建议降配观察右肩企稳。",
        "source_label": "Bigdata.com · Benzinga (2026-12-29) & Quartr Q1 FY27 Call (2026-12-17)",
        "source_url": "https://app.bigdata.com/documents/3DF83228E416C4AEA3F425C69FD5DDD1?cnum=1&cnum=2",
    },
    {
        "ticker": "LRCX", "company": "Lam Research Corp.", "rp_entity_id": "0B57D7",
        "quant_votes": 1, "quant_schools": ["Greenblatt 神奇公式 (#3)"],
        "price_usd": 185.93, "chg_1d_pct": 3.84, "market_cap_b": 223.66,
        "eps_period": "Q1 FY2027", "eps_actual": 2.20, "eps_est": 2.18, "eps_surprise_pct": 0.92,
        "price_target_usd": 371.94, "pt_upside_pct": 100.04,
        "bigdata_sentiment": -0.29, "sentiment_dir": "→",
        "verdict_code": "EVENT_DIVERGENCE_WAIT", "verdict_zh": "⏳ 半导体出口法案扰动 · 目标价空间大",
        "evidence_zh": "量化神奇公式第 3 名且目标价 $371.94（翻倍空间），但受 1/1《2026 出口管制现代化法案》对华半导体设备限制拖累，Bigdata 媒体情绪承压 (-0.29 →)，单日反弹 +3.84%，需等政策落地消化。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "MPC", "company": "Marathon Petroleum Corp.", "rp_entity_id": "2D2D43",
        "quant_votes": 2, "quant_schools": ["Min-Corr 15", "AHXZ 波动率中性"],
        "price_usd": 365.38, "chg_1d_pct": -0.21, "market_cap_b": 99.69,
        "eps_period": "Q3 FY2026", "eps_actual": 26.93, "eps_est": 25.37, "eps_surprise_pct": 6.15,
        "price_target_usd": 445.85, "pt_upside_pct": 22.02,
        "bigdata_sentiment": -0.09, "sentiment_dir": "→",
        "verdict_code": "EVENT_DIVERGENCE_WAIT", "verdict_zh": "⚖️ 轻度中性情绪 · 估值折价 +22%",
        "evidence_zh": "双量化流派选中，Q3 EPS 超预期 +6.15%，目标价 $445.85 (+22.0% 空间)，Bigdata 情绪微负平稳 (-0.09 →) 属能源板块常规波动，无公司级风险事件。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "COP", "company": "ConocoPhillips Co.", "rp_entity_id": "FE89E0",
        "quant_votes": 2, "quant_schools": ["Min-Corr 15", "AHXZ 波动率中性"],
        "price_usd": 137.63, "chg_1d_pct": 1.02, "market_cap_b": 161.08,
        "eps_period": "Q3 FY2026", "eps_actual": 3.27, "eps_est": 3.05, "eps_surprise_pct": 7.21,
        "price_target_usd": 159.64, "pt_upside_pct": 15.99,
        "bigdata_sentiment": -0.09, "sentiment_dir": "→",
        "verdict_code": "EVENT_DIVERGENCE_WAIT", "verdict_zh": "⚖️ 轻度中性情绪 · 估值折价 +16%",
        "evidence_zh": "双量化流派入选，Q3 EPS 超预期 +7.21%，目标价 $159.64 (+16.0%)，情绪轻微偏空 (-0.09 →) 随油价震荡，无个股法医红旗。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "CBOE", "company": "Cboe Global Markets Inc.", "rp_entity_id": "F1529C",
        "quant_votes": 2, "quant_schools": ["AHXZ 波动率中性", "Blitz 残差"],
        "price_usd": 375.50, "chg_1d_pct": 0.57, "market_cap_b": 38.95,
        "eps_period": "Q3 FY2026", "eps_actual": 3.63, "eps_est": 3.43, "eps_surprise_pct": 5.83,
        "price_target_usd": 362.67, "pt_upside_pct": -3.42,
        "bigdata_sentiment": -0.04, "sentiment_dir": "→",
        "verdict_code": "EVENT_DIVERGENCE_WAIT", "verdict_zh": "⚖️ 情绪中性 · 期权波动率受益股",
        "evidence_zh": "双量化流派选中，Q3 EPS 超预期 +5.83%，Bigdata 情绪几乎中性 (-0.04 →)，高利率与地缘波动期期权成交量天然对冲。",
        "source_label": "Bigdata.com Portfolio Tearsheet (2026-12-28)",
        "source_url": "",
    },
    {
        "ticker": "FICO", "company": "Fair Isaac Corp.", "rp_entity_id": "A247F5",
        "quant_votes": 2, "quant_schools": ["Greenblatt 神奇公式 (#2)", "芒格食人族 (#5)"],
        "price_usd": 640.40, "chg_1d_pct": 0.82, "market_cap_b": 13.58,
        "eps_period": "Q4 FY2026", "eps_actual": 11.10, "eps_est": 10.69, "eps_surprise_pct": 3.84,
        "price_target_usd": 964.44, "pt_upside_pct": 50.60,
        "bigdata_sentiment": -0.52, "sentiment_dir": "↓",
        "verdict_code": "FORENSIC_TRAP_ALERT", "verdict_zh": "🚨 量化价值陷阱拦截（撤回指引+冻价）",
        "evidence_zh": "多模态风控教科书级拦截！纯量化看历史 FY2026 高 ROIC 给到第 2 名，但 Bigdata 11/4 Q4 电话会原文显示：管理层直接撤回 FY2027 业绩指引（「we are not providing fiscal year 2027 guidance」），并推出 Preferred Program 冻结 2027 批发房贷评分涨价，情绪恶化至全库最低 -0.52 ↓！",
        "source_label": "Bigdata.com · Quartr Q4 2026 Transcript (2026-11-04)",
        "source_url": "https://app.bigdata.com/documents/116F983F6955AFD4F313F3CFD99EE4AF",
    },
    {
        "ticker": "CRM", "company": "Salesforce Inc.", "rp_entity_id": "BB127B",
        "quant_votes": 2, "quant_schools": ["Greenblatt 神奇公式", "芒格食人族"],
        "price_usd": 156.03, "chg_1d_pct": -0.41, "market_cap_b": 124.71,
        "eps_period": "Q3 FY2027", "eps_actual": 4.14, "eps_est": 3.45, "eps_surprise_pct": 20.00,
        "price_target_usd": 269.25, "pt_upside_pct": 72.56,
        "bigdata_sentiment": -0.31, "sentiment_dir": "↓",
        "verdict_code": "FORENSIC_TRAP_ALERT", "verdict_zh": "🚨 AI 商业模式颠覆警示（投行降级）",
        "evidence_zh": "纯量化因高 FCF 与回购选中，但 Bigdata 12/16-12/21 研报新闻抓出结构性颠覆信号：KeyBanc 下调评级至 Underweight（目标价 $145），CIO 调研显示 38% 企业计划削减传统 SaaS 预算转向 AI 原生软件（半年内从 14% 暴增），CRM 与 NOW 并列最易被砍预算头号靶子，情绪跌至 -0.31 ↓！",
        "source_label": "Bigdata.com · Benzinga / KeyBanc Downgrade (2026-12-16)",
        "source_url": "https://app.bigdata.com/documents/DEDDA868CF085E183F9D2FD2EFDC30F5?cnum=1&cnum=4",
    },
]


def main() -> int:
    counts = {
        "total": len(RECORDS),
        "resonance": sum(1 for r in RECORDS if r["verdict_code"] == "MULTIMODAL_RESONANCE"),
        "spillover_pass": sum(1 for r in RECORDS if r["verdict_code"] == "SPILLOVER_NOISE_PASS"),
        "event_wait": sum(1 for r in RECORDS if r["verdict_code"] == "EVENT_DIVERGENCE_WAIT"),
        "forensic_trap": sum(1 for r in RECORDS if r["verdict_code"] == "FORENSIC_TRAP_ALERT"),
    }
    payload: Dict[str, Any] = {
        "schema": "bigdata_multimodal_alpha_radar.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "asof_date": "2026-12-29",
        "bigdata_snapshot_utc": "2026-12-28 21:00 UTC",
        "headline_zh": "量化 6 大流派实时共识 × Bigdata.com 机构情绪 / Quartr 财报电话会 / 投行研报多模态实证拦截台",
        "executive_summary_zh": (
            "对 6 大量化选股流派当前 16 只最高共识美股进行 Bigdata.com 机构另类文本穿透审计："
            "8 只获多模态共振确认（REGN +0.51 ↑ 领衔）、2 只遭前瞻法医红牌拦截（FICO 撤回 FY27 指引且冻价 -0.52 ↓；"
            "CRM 遭 KeyBanc 降级且 38% CIO 砍传统 SaaS 预算 -0.31 ↓）、1 只成功识破实体共现伪负情绪（CME -0.49 ↓ 实为 FedWatch 加息引用溢出）、"
            "5 只处于强基本面/高目标价与宏观政策扰动分歧区（MU 今晨遇 CXMT 移出军工黑名单）。"
        ),
        "counts": counts,
        "records": RECORDS,
        "attribution": "Powered by Bigdata.com — For informational and quantitative research purposes only; not investment advice.",
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {OUT_JSON} | total={counts['total']} resonance={counts['resonance']} trap={counts['forensic_trap']} spillover={counts['spillover_pass']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
