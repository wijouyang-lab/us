#!/usr/bin/env python3
"""Phase 105B (CI-Portable Edition): Dual-Locked AI Event-Catalyst Stock Radar
(Real Grounded Catalysts x Live Quantitative Verification + Dual-Lock Regime Flip Detector + Optional WeChat PushPlus Alert).

Runs identically BOTH locally (using local 10Y panel when present) AND on GitHub Actions ubuntu-latest
(automatically fetching clean 400-day daily OHLCV via yfinance with stale-while-revalidate protection).

STRICTLY READ-ONLY RESEARCH & DASHBOARD GENERATOR: never touches frozen live X16_THERM ledgers!
Outputs: dashboard/data/ai_event_catalyst_radar.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.request
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "ai_event_catalyst_radar.json"

_INJECTION_PATTERNS = [
    r"(?i)ignore\s+previous\s+instructions",
    r"(?i)override\s+risk\s+envelope",
    r"(?i)\bsystem\s*:",
    r"(?i)<\s*script[^>]*>",
]


def sanitize_untrusted_text(text: str) -> str:
    """Prompt-injection firewall for external news/filing strings."""
    cleaned = str(text or "")
    for pat in _INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[REDACTED]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def detect_dual_lock_flips(prev_catalysts: List[Dict[str, Any]], new_catalysts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Detects material Dual-Lock verdict flips (e.g., MA200 right-side reclaim OR Kill-Criteria breach)."""
    prev_map = {str(x.get("ticker", "")).upper(): x for x in (prev_catalysts or []) if isinstance(x, dict)}
    flips: List[Dict[str, Any]] = []
    for cur in new_catalysts:
        tk = str(cur.get("ticker", "")).upper()
        old = prev_map.get(tk)
        if not old:
            continue
        old_code = str(old.get("verdict_code", ""))
        new_code = str(cur.get("verdict_code", ""))
        if old_code and new_code and old_code != new_code:
            direction = "UPGRADE" if int(cur.get("rank_score", 0)) > int(old.get("rank_score", 0)) else "DOWNGRADE"
            flips.append({
                "ticker": tk,
                "name_zh": cur.get("name_zh", tk),
                "direction": direction,
                "from_code": old_code,
                "to_code": new_code,
                "from_zh": old.get("verdict_zh", old_code),
                "to_zh": cur.get("verdict_zh", new_code),
                "close_usd": cur.get("close_usd"),
                "dist_sma200_pct": cur.get("dist_sma200_pct"),
                "event_title_zh": cur.get("event_title_zh", ""),
            })
    return flips


def send_pushplus_flip_alert(flips: List[Dict[str, Any]], asof_date: str) -> Dict[str, Any]:
    """Optional WeChat PushPlus notification ONLY when real Dual-Lock flips occur (zero spam)."""
    token = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    if not token:
        return {"sent": False, "reason": "PUSHPLUS_TOKEN not set"}
    if not flips:
        return {"sent": False, "reason": "no_flips"}
    lines = [f"### ⚡ AI 事件催化双锁状态切换 ({asof_date})", ""]
    for f in flips:
        icon = "🟢 突破确认" if f["direction"] == "UPGRADE" else "🔴 风险降级/证伪警示"
        lines.append(
            f"- **{f['ticker']} ({f['name_zh']})** {icon}: `{f['from_zh']}` → **`{f['to_zh']}`** "
            f"(现价 ${f['close_usd']} / 距MA200 {f['dist_sma200_pct']}%)"
        )
    lines.append("")
    lines.append("看板直达：https://wijouyang-lab.github.io/us/strategy_lab.html?sa=aievent")
    body = json.dumps({
        "token": token,
        "title": f"⚡ AI事件催化双锁切换 ({len(flips)}只) · {asof_date}",
        "content": "\n".join(lines),
        "template": "markdown",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://www.pushplus.plus/send",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            obj = json.loads(raw) if raw.strip().startswith("{") else {}
            ok = int(obj.get("code", -1)) == 200
            return {"sent": ok, "detail": f"HTTP {resp.status} code={obj.get('code')} msg={obj.get('msg')}"}
    except Exception as exc:
        return {"sent": False, "detail": str(exc)}


def _load_prices_local_or_yf(tickers: List[str], force_yf: bool = False) -> Tuple[pd.DataFrame, pd.Series, str]:
    """Loads daily close panel from local 10Y cache when available, else fetches clean 420-day live bars via yfinance."""
    need = sorted(set([t.upper() for t in tickers] + ["SPY"]))
    if not force_yf and (ROOT / "research_price_history_sp500_10y.csv").exists():
        try:
            from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
            close_stk, _, _, etf_close, _, _, _, _ = load_merged_multiyear_panel()
            dates = etf_close.index
            close_stk = close_stk.reindex(dates).ffill().copy()
            close_stk.columns = [c.upper() for c in close_stk.columns]
            spy_s = etf_close["SPY"].reindex(dates).ffill()
            # Ensure all needed tickers are present; if any missing, top up via yfinance
            missing = [t for t in need if t != "SPY" and t not in close_stk.columns]
            if not missing:
                return close_stk, spy_s, "local_10y_panel"
        except Exception:
            pass

    import yfinance as yf
    print(f"[CI/LIVE] Fetching 420-day live OHLCV via yfinance for {len(need)} tickers...")
    raw = yf.download(need, period="2y", auto_adjust=True, progress=False, threads=True)
    if raw is None or len(raw) == 0:
        raise RuntimeError("yfinance returned empty DataFrame")
    px = raw["Close"].copy() if isinstance(raw.columns, pd.MultiIndex) else raw.copy()
    px.index = pd.to_datetime(px.index).tz_localize(None)
    px = px.sort_index().ffill()
    px.columns = [str(c).upper() for c in px.columns]
    spy_s = px["SPY"] if "SPY" in px.columns else px.iloc[:, 0]
    return px, spy_s, "yfinance_live_2y"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="Force lightweight live yfinance fetch (for GitHub Actions CI)")
    ap.add_argument("--notify-wechat", action="store_true", help="Send PushPlus alert if any Dual-Lock flip occurred")
    args = ap.parse_args()

    t0 = time.time()
    print("=" * 120)
    print("PHASE 105B: BUILDING DUAL-LOCKED AI EVENT-CATALYST STOCK RADAR (REAL CATALYSTS x LIVE QUANT AUDIT)")
    print("=" * 120)

    prev_payload: Dict[str, Any] = {}
    if OUT_JSON.exists():
        try:
            prev_payload = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except Exception:
            prev_payload = {}

    # 1) Hard-Dated Upcoming US Macro Catalyst Calendar (FXStreet via Bigdata.com)
    macro_calendar = [
        {"date": "2026-12-30", "event_zh": "美联储 FOMC 会议纪要", "prev": "利率 4.25%", "impact_zh": "揭示通胀黏性 vs 就业走弱内部分歧，直接冲击利率波动率与美元", "beneficiaries": ["CME", "UUP", "SHY"]},
        {"date": "2027-01-08", "event_zh": "美国 12 月非农就业 (NFP)", "prev": "前值 -6K（负增长!）", "impact_zh": "若连续负增长将引爆衰退交易，利好交易所波动率、防御医药与美债", "beneficiaries": ["CME", "MCK", "REGN", "TLT"]},
        {"date": "2027-01-13", "event_zh": "美国 12 月 CPI & 核心通胀", "prev": "前值 3.70% / 核心 2.90%", "impact_zh": "若CPI反弹+前值核心PPI 4.9%传导，将触发滞胀交易，利好能源管道/大宗/现金", "beneficiaries": ["WMB", "OKE", "CME", "MPC"]},
        {"date": "2027-01-27", "event_zh": "美联储 FOMC 利率决议 & 发布会", "prev": "当前基准利率 4.25%", "impact_zh": "2027全年降息路径定锚时刻，决定成长股估值与并购融资成本", "beneficiaries": ["CME", "GS", "JPM"]},
        {"date": "2027-01-28", "event_zh": "美国 Q4 GDP 初值 & 物价指数", "prev": "前值 +4.30%", "impact_zh": "验证美国经济究竟是软着陆还是滞胀放缓", "beneficiaries": ["GEV", "ETN", "RTX"]},
    ]

    # 2) Grounded Real Event-Catalyst Stock Opportunities
    raw_catalysts = [
        {
            "ticker": "CME", "name_zh": "芝商所集团 (CME Group)", "category": "MACRO_VOL", "category_zh": "🏛️ 宏观滞胀/利率波动催化",
            "status_zh": "正在发生 + 1月密集落地", "catalyst_date": "2026-12-30 ~ 2027-01-27",
            "event_title_zh": "滞胀信号叠加（非农前值-6K + CPI 3.7% + 1/27 FOMC）引爆利率/大宗衍生品对冲潮",
            "mechanism_zh": "美债利率与通胀路径分歧越大，机构对冲 SOFR 利率期货、黄金/原油/股指期货的成交量越暴增，CME 垄断清算坐收无风险过路费。",
            "priced_in_zh": "市场仍把 CME 当普通慢增长金融股估值，尚未充分定价 2027 Q1 滞胀+利率高波带来的交易量脉冲。",
            "kill_criteria_zh": "若 1/13 CPI 骤降至 2.2% 以下且波动率塌陷（VIX<12），或跌破 SMA200 则逻辑弱化。",
            "source_zh": "FXStreet / Bigdata.com (2026-12-29)",
        },
        {
            "ticker": "GEV", "name_zh": "GE Vernova (能源电网设备)", "category": "AI_POWER", "category_zh": "⚡ AI 电力缺口物理瓶颈",
            "status_zh": "已爆发 + 2027 订单加速", "catalyst_date": "2026-12-23 PJM 缺口引爆 → 2027 全年",
            "event_title_zh": "美国最大电网 PJM 拍卖短缺 16.3 GW + 燃气轮机/SMR 核电一机难求",
            "mechanism_zh": "PJM 2029 峰值供电骤缺 16.3 GW，高盛预计 2028 数据中心新增电力翻近三倍至 52 GW；GEV 覆盖全球 ~25% 发电设备且与 TVA 推进核电 SMR，直接变现物理短缺。",
            "priced_in_zh": "市场正从“烧债买芯片(如高CDS云厂商)”转向“掌握燃气轮机与电网审批的物理瓶颈龙头”，订单能见度延伸至 2029。",
            "kill_criteria_zh": "若五大云厂 2027 CapEx 指引跌破 $900B（摩根大通当前预期 $1.1T）或燃气轮机新订单增速拐头向下。",
            "source_zh": "Bigdata.com / CEOInterviews / Goldman Sachs (2026-12-23)",
        },
        {
            "ticker": "CEG", "name_zh": "星座能源 (Constellation Energy)", "category": "AI_POWER", "category_zh": "⚡ AI 核电长约与缺电催化",
            "status_zh": "已签大单 + 2027 延续", "catalyst_date": "2026-12-23 PJM 拍卖 → 2027 H1 新PPA",
            "event_title_zh": "全美最大核电机群直击 PJM 16.3 GW 缺口，科技巨头抢签 24/7 零碳基荷电",
            "mechanism_zh": "北弗吉尼亚数据中心并网排队已拉长至 7 年，核电是唯一免受碳排与风光波动的 24/7 基荷电源，容量电价与长期 PPA 溢价直通利润表。",
            "priced_in_zh": "估值已部分反映长约预期，若出现回调或新签巨头直供协议仍是核心催化。",
            "kill_criteria_zh": "若联邦/州监管机构否决数据中心直连核电协议（behind-the-meter），或跌破 SMA200。",
            "source_zh": "Bigdata.com / Yahoo Finance / CEOInterviews (2026-12-23)",
        },
        {
            "ticker": "ETN", "name_zh": "伊顿 (Eaton Corp)", "category": "SPINOFF_AI", "category_zh": "🏢 AI 电网 + 2027 拆分双催化",
            "status_zh": "已官宣 2027 里程碑", "catalyst_date": "2027 全年分拆并购节点",
            "event_title_zh": "双重催化：数据中心配电核心龙头（GRID重仓 7.4%）+ 2027 计划拆分与并购重估",
            "mechanism_zh": "一方面吃满 $1.1T AI 资本开支中配电/变压器刚需，另一方面管理层已披露 2027 分拆与合并计划，释放高增长电气业务估值折价。",
            "priced_in_zh": "AI 电网逻辑已被熟知，但 2027 拆分后的纯粹电气化重估与协同效应尚未完全兑现。",
            "kill_criteria_zh": "若 2027 拆分计划推迟或取消，或工业电气订单簿同比转负。",
            "source_zh": "Bigdata.com / Yahoo Finance / Benzinga (2026-12-13)",
        },
        {
            "ticker": "WMB", "name_zh": "威廉姆斯管道 (Williams Companies)", "category": "AI_POWER", "category_zh": "🔥 AI 燃气自备电厂管道红利",
            "status_zh": "2026-12 新兴二阶受益", "catalyst_date": "2026-12-28 → 2027 管道扩建签约",
            "event_title_zh": "科技巨头绕开传统电网自建燃气电厂，天然气骨干管道吃下长期稳健现金流",
            "mechanism_zh": "电网审批长达 7 年逼迫数据中心采用现场燃气发电，WMB 靠长期照付不议运输合约收费，既享 AI 增量又不怕 2027 油价走弱，且抗滞胀。",
            "priced_in_zh": "相比高估值 AI 芯片股，管道能源作为“二阶 AI 基建”仍处于低拥挤度（RSI ~63 未过热）。",
            "kill_criteria_zh": "若环保审批大规模冻结天然气管道扩建，或跌破 SMA200。",
            "source_zh": "Bigdata.com / Yahoo Finance (2026-12-28)",
        },
        {
            "ticker": "PLTR", "name_zh": "帕兰提尔 (Palantir)", "category": "DEFENSE_AI", "category_zh": "🛡️ 军工 AI 大脑 + 商业化拐点",
            "status_zh": "正在爆发", "catalyst_date": "2027 Q1 财报与国防预算落地",
            "event_title_zh": "美国商业 AI 收入历史性反超政府业务 + 国防 AI 操作系统从试点转入核心基础设施",
            "mechanism_zh": "企业级多智能体 AI 落地从“买算力”转向“买能交付ROI的软件”，PLTR 同时卡位商业 AIP 与五角大楼核心作战指挥层。",
            "priced_in_zh": "高估值已反映极高增长预期，必须严守量化趋势与残差动量纪律，不可在估值杀期死扛。",
            "kill_criteria_zh": "若美国商业客户增速环比显著放缓或政府合同削减，跌破 SMA50 即启动风控减仓。",
            "source_zh": "Bigdata.com / AOL / Nasdaq (2026-11 ~ 12)",
        },
        {
            "ticker": "RTX", "name_zh": "雷神技术 (RTX Corp)", "category": "DEFENSE_AI", "category_zh": "🛡️ $3400亿订单 + 2027 利润扩张",
            "status_zh": "12月底新获五角大楼合同", "catalyst_date": "2026-12-28 合同落地 → 2027 全年交付",
            "event_title_zh": "12月底再获五角大楼新单 + $3400亿创纪录积压订单，CFO 明确指引 2027 营收/利润率/FCF 三升",
            "mechanism_zh": "爱国者/战斧导弹补库周期叠加民航发动机售后高毛利维修，股价此前因军费担忧自8月高点回撤约14%形成预期差。",
            "priced_in_zh": "市场过度担忧国防削减预算，低估了 $340B 在手长单与民航引擎复购的现金流确定性。",
            "kill_criteria_zh": "若美国国会实质性削减导弹防务拨款，或普惠发动机质量问题再现导致利润率指引下修。",
            "source_zh": "Bigdata.com / Finwire / CNBC Pro (2026-12-28)",
        },
        {
            "ticker": "LMT", "name_zh": "洛克希德·马丁 (Lockheed Martin)", "category": "DEFENSE_AI", "category_zh": "🛡️ 五角大楼 12/29 最新连签大单",
            "status_zh": "2026-12-29 刚刚落地", "catalyst_date": "2026-12-29 合同官宣 → 2027 交付",
            "event_title_zh": "12/29 刚获五角大楼 $1.58亿 维护现代化合同，导弹部门同比 +24% 推升积压订单至 $2920亿历史新高",
            "mechanism_zh": "7 年期弹药长约与 10 年期 F-35 维护合约锁定高确定性现金流，在滞胀/地缘摩擦期提供低相关性防御阿尔法。",
            "priced_in_zh": "估值处于防御军工合理区间，但需跟踪 2027 预算案博弈。",
            "kill_criteria_zh": "若 F-35 交付再度延误或 2027 财年防务预算大幅缩水。",
            "source_zh": "Bigdata.com / Finwire (2026-12-29)",
        },
        {
            "ticker": "MRK", "name_zh": "默沙东 (Merck & Co.)", "category": "FDA_BIOTECH", "category_zh": "🧬 硬日期 FDA PDUFA + 癌症疫苗",
            "status_zh": "硬日期锁定 2027-06-15", "catalyst_date": "2027-06-15 FDA PDUFA 裁决",
            "event_title_zh": "双重重磅药监催化：sac-TMT 获 FDA 受理(PDUFA 2027-06-15) + 联手 Moderna 黑色素瘤 mRNA 癌症疫苗推进申报",
            "mechanism_zh": "为应对 Keytruda 远期专利悬崖，sac-TMT（ADC）与个性化癌症疫苗 INTerpath-001 三期成功将直接打开百亿美元级新管线估值重估。",
            "priced_in_zh": "市场因 Keytruda 远期专利担忧给予低估值折价，若 sac-TMT 提前获批或疫苗正式递交 BLA 将触发估值修复。",
            "kill_criteria_zh": "若 FDA 发回 CRL 延迟批准 sac-TMT，或癌症疫苗总生存期(OS)随访数据不及预期。",
            "source_zh": "Bigdata.com / Merck Q3 Filing & CNBC (2026-10 ~ 12)",
        },
        {
            "ticker": "MRNA", "name_zh": "莫德纳 (Moderna)", "category": "FDA_BIOTECH", "category_zh": "🧬 三期癌症疫苗申报 + 机构盘中吸筹",
            "status_zh": "ESMO三期阳性 → 2027申报", "catalyst_date": "2027 H1 药监申报沟通窗口",
            "event_title_zh": "与默沙东联手个性化 mRNA 癌症疫苗(V940)三期数据阳性，2027初推进美欧药监申报",
            "mechanism_zh": "成功从新冠单品周期转型为肿瘤 mRNA 平台龙头，且量化端触发 JFE 盘中机构拔河榜 #1（盘中资金持续吸筹）。",
            "priced_in_zh": "高波动二元博弈标的，只适合严格控仓作为卫星事件仓位。",
            "kill_criteria_zh": "若 FDA 要求补做额外临床试验推迟申报时间表，或跌破 SMA50 止损。",
            "source_zh": "Bigdata.com / CNBC / Merck Release (2026-10)",
        },
        {
            "ticker": "CMCSA", "name_zh": "康卡斯特 (Comcast)", "category": "SPINOFF_AI", "category_zh": "🏢 2027 年中分拆重估特殊事件",
            "status_zh": "已官宣 2027 中期分拆", "catalyst_date": "2027年中 NBCUniversal + Sky 独立分拆",
            "event_title_zh": "经典格林布拉特式企业分拆：计划 2027 年中剥离 NBCUniversal 与 Sky，76 家对冲基金提前埋伏",
            "mechanism_zh": "剥离传统媒体与流媒体拖累后，母公司回归高现金流宽带连接业务，独立媒体实体则成为潜在并购标的，消除“综合企业估值折价”。",
            "priced_in_zh": "股价仍处于深度价值区间，但需警惕分拆落地前被动指数基金可能带来的短期抛压窗口。",
            "kill_criteria_zh": "若税务架构受阻导致分拆取消，或宽带用户持续超预期流失。",
            "source_zh": "Bigdata.com / Yahoo Finance / Insider Monkey (2026-12-13)",
        },
        {
            "ticker": "GS", "name_zh": "高盛集团 (Goldman Sachs)", "category": "MA_FINANCE", "category_zh": "🏦 美国并购创 11 年新高 ($3.4万亿)",
            "status_zh": "2026-12-24 确认 11 年新高", "catalyst_date": "2027 Q1 财报验证投行费井喷",
            "event_title_zh": "2026 美国 M&A 交易额飙升至 $3.4 万亿创 11 年新高，AI 与媒体大重组持续推高投行承销费",
            "mechanism_zh": "并购咨询与高达 $940B 的 2027 AI 债务承销潮直接转化为高毛利投行手续费收入与 ROE 抬升。",
            "priced_in_zh": "需警惕 2027 高利率反噬及国会反垄断审查趋严（日经 12/24 预警）。",
            "kill_criteria_zh": "若美债利率飙升冻结并购市场，或 2027 反垄断叫停多起头部并购案。",
            "source_zh": "Bigdata.com / Nikkei / DealLogic (2026-12-24)",
        },
        {
            "ticker": "NVDA", "name_zh": "英伟达 (NVIDIA)", "category": "AI_POWER", "category_zh": "⚡ $1.1万亿云资本开支核心受益",
            "status_zh": "2027 订单锁定 + 出口管制博弈", "catalyst_date": "2027 Q1 财报 & 新一代架构出货",
            "event_title_zh": "摩根大通预计五大云厂 2027 CapEx 冲向 $1.1 万亿（+38%），叠加双大师 13F 共识持有",
            "mechanism_zh": "AI 交易从普涨分化为“有真实订单与强现金流的绝对龙头”，但 12/28 出口管制法案与高估值构成双向波动。",
            "priced_in_zh": "市场高度关注 2028 资本开支二阶导数是否放缓，需结合量化趋势与 13F 动向动态跟踪。",
            "kill_criteria_zh": "若出口管制现代化法案大幅砍掉海外算力收入，或云巨头下修 2027 CapEx 指引。",
            "source_zh": "Bigdata.com / JPMorgan / Benzinga (2026-12-28)",
        },
        {
            "ticker": "AVGO", "name_zh": "博通 (Broadcom)", "category": "AI_POWER", "category_zh": "⚡ 定制 AI 芯片(ASIC) + 网络互连",
            "status_zh": "2027 AI 推理加速受益", "catalyst_date": "2027 H1 云巨头自研芯片放量",
            "event_title_zh": "Apollo 看好未来两年算力倍数级扩张，自研 AI 加速器与高速交换网络芯片成为核心增量",
            "mechanism_zh": "随着云巨头寻求降低对单一 GPU 依赖并优化推理成本，定制 ASIC 与高速以太网交换芯片进入加速放量期。",
            "priced_in_zh": "估值已体现部分高增长预期，关注毛利率与大客户集中度变化。",
            "kill_criteria_zh": "若大客户自研芯片延迟流片，或出口管制波及网络芯片出货。",
            "source_zh": "Bigdata.com / Apollo / Zhitong (2026-12-28)",
        },
    ]

    tickers = [x["ticker"] for x in raw_catalysts]
    try:
        close_stk, spy_s, data_mode = _load_prices_local_or_yf(tickers, force_yf=args.ci)
    except Exception as exc:
        if prev_payload:
            print(f"[STALE-WHILE-REVALIDATE] Upstream fetch failed ({exc}); preserving last valid JSON.")
            prev_payload["degraded_cache_note"] = f"Preserved prior valid snapshot at {datetime.now(timezone.utc).isoformat()}: {exc}"
            OUT_JSON.write_text(json.dumps(prev_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return 0
        raise

    asof_date = str(close_stk.index[-1].date())
    spy_r = spy_s.pct_change().fillna(0.0)
    rets_df = close_stk.pct_change()
    var_spy_252 = spy_r.rolling(252, min_periods=126).var().replace(0.0, np.nan)
    cov_252 = rets_df.rolling(252, min_periods=126).cov(spy_r)
    beta_252 = cov_252.div(var_spy_252, axis=0).clip(-0.5, 3.5)
    resid_d = rets_df - beta_252.mul(spy_r, axis=0)
    blitz_ir_ann = (
        resid_d.shift(21).rolling(231, min_periods=126).mean()
        / resid_d.shift(21).rolling(231, min_periods=126).std().replace(0.0, np.nan)
    ) * math.sqrt(252.0)

    gpa_latest: Dict[str, float] = {}
    if (DATA_DIR / "sec_pit_fundamentals.csv").exists():
        df_f = pd.read_csv(DATA_DIR / "sec_pit_fundamentals.csv").sort_values("FiledDate")
        for tk, grp in df_f.groupby("Ticker"):
            v = grp["GPA"].dropna()
            if len(v):
                gpa_latest[str(tk).upper()] = float(v.iloc[-1])

    arena = json.loads((DATA_DIR / "investment_schools_arena.json").read_text(encoding="utf-8")) if (DATA_DIR / "investment_schools_arena.json").exists() else {}
    set_13f = {x["ticker"].upper(): x["masters_count"] for x in (arena.get("superinvestor_13f_live") or [])}
    set_minc = {x["ticker"].upper() for x in (arena.get("min_corr_live_holdings") or [])}
    set_green = {x["ticker"].upper() for x in (arena.get("greenblatt_live_holdings") or [])}
    set_blitz = {x["ticker"].upper() for x in (arena.get("blitz_live_holdings") or [])}
    set_buffett = {x["ticker"].upper() for x in (arena.get("buffett_live_holdings") or [])}
    set_tug = {x["ticker"].upper() for x in (arena.get("tug_intraday_live_holdings") or [])}

    sec_map: Dict[str, str] = {}
    if (ROOT / "sp500_constituents.csv").exists():
        sp_df = pd.read_csv(ROOT / "sp500_constituents.csv")
        sec_map = {str(r["Ticker"]).upper(): str(r["Sector"]) for _, r in sp_df.iterrows()}

    enriched: List[Dict[str, Any]] = []
    for item in raw_catalysts:
        tk = item["ticker"].upper()
        close_px, r6m, dist50, dist200, ir_val, gpa_val = None, None, None, None, None, None
        in_panel = tk in close_stk.columns
        if in_panel:
            s = close_stk[tk].dropna()
            if len(s) >= 200:
                close_px = round(float(s.iloc[-1]), 2)
                sma50_v = float(s.iloc[-50:].mean())
                sma200_v = float(s.iloc[-200:].mean())
                dist50 = round((close_px / sma50_v - 1.0) * 100.0, 1)
                dist200 = round((close_px / sma200_v - 1.0) * 100.0, 1)
                if len(s) >= 127:
                    r6m = round((close_px / float(s.iloc[-127]) - 1.0) * 100.0, 1)
            if tk in blitz_ir_ann.columns and pd.notna(blitz_ir_ann[tk].iloc[-1]):
                ir_val = round(float(blitz_ir_ann[tk].iloc[-1]), 2)
        if tk in gpa_latest:
            gpa_val = round(gpa_latest[tk] * 100.0, 1)

        res_tags: List[str] = []
        if tk in set_13f:
            res_tags.append(f"🏦 13F({set_13f[tk]}大师)")
        if tk in set_minc:
            res_tags.append("🧬 最小相关15强")
        if tk in set_green:
            res_tags.append("🪄 格林布拉特")
        if tk in set_blitz:
            res_tags.append("⚡ Blitz残差")
        if tk in set_buffett:
            res_tags.append("💎 巴菲特护城河")
        if tk in set_tug:
            res_tags.append("🌗 JFE盘中拔河")

        above200 = (dist200 is not None and dist200 > 0.0)
        above50 = (dist50 is not None and dist50 > 0.0)
        overextended = (dist50 is not None and dist50 > 22.0) or (r6m is not None and r6m > 75.0)
        strong_ir = (ir_val is not None and ir_val >= 0.8)

        if not in_panel:
            verdict_code, verdict_zh, score = "CATALYST_OUTSIDE_SP500", "🟡 催化成立 · 非SP500池(独立盯盘)", 2
        elif overextended:
            verdict_code, verdict_zh, score = "OVEREXTENDED_WAIT_DIP", "⚠️ 催化极强 · 短期过热防追高", 2
        elif above200 and above50 and (strong_ir or len(res_tags) >= 1):
            verdict_code, verdict_zh, score = "DUAL_LOCK_RESONANCE", "🟢 催化+量化双锁共振", 4 + len(res_tags)
        elif above200:
            verdict_code, verdict_zh, score = "CATALYST_TREND_OK", "🟢 催化成立 · 趋势健康", 3 + len(res_tags)
        else:
            verdict_code, verdict_zh, score = "EARLY_TURNAROUND_WAIT", "🟡 左侧催化 · 等站稳MA200右侧", 1 + len(res_tags)

        enriched.append({
            **{k: (sanitize_untrusted_text(v) if isinstance(v, str) else v) for k, v in item.items()},
            "sector": sec_map.get(tk, "US Equity"),
            "close_usd": close_px,
            "rs_6m_pct": r6m,
            "dist_sma50_pct": dist50,
            "dist_sma200_pct": dist200,
            "resid_ir_ann": ir_val,
            "sec_gpa_pct": gpa_val,
            "resonance_tags": res_tags,
            "verdict_code": verdict_code,
            "verdict_zh": verdict_zh,
            "rank_score": score,
        })

    enriched.sort(key=lambda x: (-x["rank_score"], -(x["resid_ir_ann"] or -99.0)))
    flips = detect_dual_lock_flips(prev_payload.get("catalysts") or [], enriched)
    push_res = send_pushplus_flip_alert(flips, asof_date) if (args.notify_wechat and flips) else {"sent": False, "reason": "no_flips_or_disabled"}

    payload = {
        "schema": "ai_event_catalyst_radar.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "asof_date": asof_date,
        "data_mode": data_mode,
        "status_flips_latest": flips,
        "wechat_flip_notify": push_res,
        "empirical_backtest_verdict_zh": (
            "Phase 105 10年实证诚实结论：单纯追逐利好暴涨（尤其 MA200 下方故事股，最大回撤 -43.7% / 盲测 0.11）会大幅跑输量化母组合；"
            "仅当「硬日期真实事件催化（Bigdata.com 研报/财报/合同/分拆/FDA）」与「量化双锁（站稳 MA200 + 正残差信息比 + SEC 盈利质量 / 大师13F共振）」"
            "同时成立时（S65C 盲测 0.649 / 2026 +39.1%），事件催化才具备真实超额价值——建议作为 10%–15% 卫星进攻仓，严守每笔证伪红线！"
        ),
        "phase105_backtest_summary": [
            {"id": "S65C_DUAL_LOCK_EVENT_BLITZ", "name_zh": "🟢 事件催化 × 量化双锁 (MA200+残差+GPA)", "oos_sr": 0.649, "full_sr": 0.567, "cagr_pct": 13.73, "y2026_pct": 39.08, "mdd_pct": -38.85},
            {"id": "S65A_EVENT_SHOCK_63D_DRIFT", "name_zh": "🟡 纯放量事件跳空 63日漂移 (0质量锁)", "oos_sr": 0.355, "full_sr": 0.580, "cagr_pct": 12.22, "y2026_pct": 13.79, "mdd_pct": -36.98},
            {"id": "S65D_HYPE_SPIKE_TRAP_BELOW200", "name_zh": "🔴 盲追空头趋势故事利好陷阱 (<MA200)", "oos_sr": 0.112, "full_sr": 0.498, "cagr_pct": 12.60, "y2026_pct": -3.48, "mdd_pct": -43.68},
        ],
        "macro_calendar": macro_calendar,
        "catalysts": enriched,
        "data_sources": [
            "Bigdata.com Institutional News, Filings & Research (2026-12-29)",
            "FXStreet US High-Impact Economic Calendar via Bigdata.com",
            f"Live Dual-Lock Price/Residual Engine ({data_mode}) & Official SEC EDGAR PIT Fundamentals",
        ],
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[DONE] As-of {asof_date} ({data_mode}) | Catalysts={len(enriched)} | Flips={len(flips)} | Push={push_res} | {time.time()-t0:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
