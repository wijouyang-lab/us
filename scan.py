# -*- coding: utf-8 -*-
"""
美股盘前/盘中补发扫描引擎（完整 Regime Gate 版）
- 保留 Top300 / 日线+周线 / MACD / RSI / KDJ / ATR
- 基于完整美股 scan 原版结构改造，不删除原有 pending / review / option / portfolio 功能
- 保留宏观新闻、Mega-Cap 新闻、重要人物讲话、结构化美国经济数据、全球大宗、板块 ETF、个股新闻
- 保留跨市场 AVOID / BUY_DIP / POSITIVE_CATALYST / ROTATION / CONTRARIAN
- 新增：事件驱动 Regime Gate
- 新增：Fed/Warsh/通胀/利率/美元→行业门控
- 新增：重要人物讲话 + 结构化 CPI/PCE/失业率/政策利率作为 Regime 证据层
- 新增：当前行业价格确认，避免“周线共振但行业正在崩”仍然进入 Top5
- 历史进化规则改为条件化参考，不把过去低胜率板块永久封禁
- 保留 pending / trade_history / option_strategies / review.py 联动
"""

import faulthandler
faulthandler.enable()

import atexit
import datetime
import email.utils
import hashlib
import html
import io
import json
import os
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

from clawsocket_compat import ClawSocketClient, set_context, write_model_usage
import pandas as pd
import pandas_ta as ta
import requests
import yfinance as yf

# 统一期权引擎：Scan 生成真实可验证期权建议；期权链不可用时明确返回失败，不伪造报价。
from scan_us_option_engine import append_option_strategy, get_recent_option_recommendations
from scripts.ai_item_matching import match_ai_rows, normalize_ai_fields

# Quant Factor Lab：研究/数据层，只计算与落盘因子，绝不参与选股/评分/门槛。
from quant_factor_lab import (
    calculate_extended_quant_factors,
    check_technical_date_contract,
    write_factor_snapshot,
)

# Scan 角色重定义（2026-10-08 判决）：严筛层纯函数（零 token、无副作用，见 quant_filter.py）
from quant_filter import (
    build_ai_input,
    compute_20d_high,
    load_positions,
    strict_filter,
)

# 统一美股交易日历：节假日/提前收盘/DST 的单一事实来源（Scan 与 Review 共用）
from us_market_calendar import (
    CalendarUnavailable,
    is_trading_day,
    last_completed_regular_session,
    market_session_state,
)
# 同日多次 Scan 的 pending 安全合并（原子写 + 锁 + 已处理事件排除）
from pending_store import PendingStoreError, merge_pending_file

# ==================== 环境检查 ====================
TARGET_MODEL = os.environ.get("GPT_MODEL") or "deepseek-flash"
TARGET_REGION = "美国市场"
DEFAULT_STOP_LOSS_PCT = -5.0

# Scan 角色重定义：持仓 CSV 路径（仓库根，相对 cwd）。严筛阈值常量见 quant_filter.py。
POSITIONS_CSV_PATH = "portfolio_50000_positions.csv"
ATR_STOP_MULTIPLIER = 2.0
ATR_STOP_FLOOR_PCT = 3.0
ATR_STOP_CEIL_PCT = 12.0
REGIME_GATE_VERSION = "2026-08-31-US"

# Quant Factor Lab 每日因子快照路径（只落盘，不参与选股）
QUANT_FACTOR_SNAPSHOT_FILE = "quant_factor_snapshot.csv"
# Phase 2B 持久价格历史（仅用于契约告警的只读比对，绝不写入）
QUANT_PRICE_HISTORY_FILE = "quant_factor_price_history.csv"
CANDIDATE_SNAPSHOT_FILE = "candidate_factor_snapshots.csv"


def _is_valid_ai_stop(stop_raw, reference_price):
    """校验 AI 文本提取的 Stop_Loss 是否可用于该 ticker（fail-closed）。

    返回 (ok: bool, reason: str)。
      - ok=True：可以写入；
      - ok=False：拒绝写入（异常 AI 值 / 跨 ticker 污染 / 明显高于参考价）。

    只拦截「明显不合理」的值，不做 min/max 静默截断：
      · 必须能解析为有限正数；
      · 不得明显高于该 ticker 的参考价（保护性止损必然 <= 当前价）。
    """
    if stop_raw is None:
        return False, "missing"
    s = str(stop_raw).strip().replace("$", "").replace("%", "").replace(",", "").strip()
    if s == "":
        return False, "empty"
    try:
        val = float(s)
    except (ValueError, TypeError):
        return False, "not_numeric"
    if not (val > 0 and val == val and val not in (float("inf"), float("-inf"))):
        return False, "not_positive_finite"
    if reference_price is not None:
        try:
            ref = float(reference_price)
        except (ValueError, TypeError):
            ref = None
        if ref is not None and ref > 0 and val > ref:
            return False, "stop_above_reference_price"
    return True, ""

STRATEGY_PARAMS_FILE = "strategy_params.json"

def load_strategy_params():
    base = {
        "scoring": {"fundamental_weight": 35, "event_weight": 20, "technical_weight": 25, "risk_weight": 20,
                    "ai_weight": 30, "quant_weight": 70, "core_min_score": 65, "observation_min_score": 58,
                    "pre_ai_min_quant_score": 55, "min_technical_confirmations": 2, "stressed_min_technical_confirmations": 3},
        "regime": {"vix_tighten": 25, "vix_panic": 30, "spy_ma_buffer_pct": 0.0, "sector_rs_min_pct": 0.0, "recent_market_drop_pct": -2.0},
        "liquidity": {"min_market_cap": 5e8, "min_avg_dollar_volume": 5e6},
        "technical": {"ma20_slope_min_pct_5d": -0.20, "recent_volume_ratio": 1.15, "recent_bull_volume_ratio": 1.50, "atr_max_pct": 12.0},
        "exit": {"early_days": 3, "early_stop_pct": -5.0, "atr_multiplier": 2.0, "atr_floor_pct": 3.0, "atr_ceiling_pct": 12.0,
                 "profit_lock_1_pct": 15.0, "profit_lock_1_drawdown_pct": 10.0,
                 "profit_lock_2_pct": 30.0, "profit_lock_2_drawdown_pct": 8.0,
                 "profit_lock_3_pct": 50.0, "profit_lock_3_drawdown_pct": 12.0},
        "limits": {"max_core": 5, "max_observation": 7, "evolution_recent_rules": 4}
    }
    try:
        with open(STRATEGY_PARAMS_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        for section, values in loaded.items():
            if isinstance(values, dict) and isinstance(base.get(section), dict):
                base[section].update(values)
    except Exception as e:
        print(f"⚠️ strategy_params.json 读取失败，使用默认参数: {e}")
    return base

STRATEGY_PARAMS = load_strategy_params()
SCORING_PARAMS = STRATEGY_PARAMS["scoring"]
REGIME_PARAMS = STRATEGY_PARAMS["regime"]
TECH_PARAMS = STRATEGY_PARAMS["technical"]
LIQUIDITY_PARAMS = STRATEGY_PARAMS["liquidity"]
EXIT_PARAMS = STRATEGY_PARAMS["exit"]
LIMIT_PARAMS = STRATEGY_PARAMS["limits"]

_missing_env = [k for k in ("CLAWSOCKET_API_KEY", "CLAWSOCKET_BASE_URL") if not os.environ.get(k)]
if _missing_env:
    print(f"致命错误：未检测到环境变量 {', '.join(_missing_env)}！")
    sys.exit(1)

# ==================== 美东时间 ====================
US_TZ = ZoneInfo("America/New_York")
RUN_ASOF_UTC = datetime.datetime.now(datetime.timezone.utc)
RUN_ASOF_US = RUN_ASOF_UTC.astimezone(US_TZ)

def get_us_time():
    return datetime.datetime.now(US_TZ)

def get_scan_asof_us():
    """整次 Scan 固定一个快照时间，避免 300 只股票抓取期间出现时间口径漂移。"""
    return RUN_ASOF_US

def today_us_str():
    return get_us_time().strftime("%Y-%m-%d")

def get_market_session_state(asof=None):
    """按 America/New_York 判断真实交易时段（含节假日/提前收盘）。"""
    return market_session_state(asof or get_scan_asof_us())


try:
    _is_trading_day = is_trading_day(RUN_ASOF_US.date())
except CalendarUnavailable as _cal_err:
    print(f"::error::美股交易日历不可用，Scan 拒绝继续：{_cal_err}")
    sys.exit(1)

if not _is_trading_day:
    _closed_state = get_market_session_state(RUN_ASOF_US)
    print(
        f"[{RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S ET')}] 非 NYSE 交易日"
        f"（status={_closed_state}），脚本自动跳过。"
    )
    print(f"::warning::Scan 被市场日历门禁跳过（status={_closed_state}，"
          f"ET {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S')}）")
    sys.exit(0)

_scan_session_state = get_market_session_state(RUN_ASOF_US)
if _scan_session_state == "PREMARKET":
    SCAN_RUN_MODE = "PREMARKET"
    SCAN_RUN_MODE_LABEL = "盘前"
elif _scan_session_state == "REGULAR_SESSION":
    # 盘前 Scan 因 API / Yahoo / AI / 网络等异常失败后，允许 09:30-16:00 ET 手动重跑。
    # 不把盘中成交冒充盘前价；技术指标仍只使用最后完整常规交易日。
    SCAN_RUN_MODE = "REGULAR_SESSION_RECOVERY"
    SCAN_RUN_MODE_LABEL = "盘中补发"
    print(
        f"🔄 当前美东时间 {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S ET')}，已进入常规交易时段。"
        " 本次允许执行盘中补发：不伪造盘前价格，技术K线仍使用最后完整常规交易日。"
    )
elif _scan_session_state == "AFTER_HOURS":
    print(
        f"⛔ 当前美东时间 {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S ET')} 已进入盘后时段。"
        " 本次不运行 Scan，避免把盘后时点误作盘中/盘前快照。"
    )
    print(f"::warning::Scan 被 session 门禁跳过（status=AFTER_HOURS，"
          f"ET {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S')}）")
    sys.exit(0)
else:
    print(
        f"⛔ 当前美东时间 {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S ET')}，当前状态={_scan_session_state}。"
        " 本次不运行 Scan。"
    )
    print(f"::warning::Scan 被 session 门禁跳过（status={_scan_session_state}，"
          f"ET {RUN_ASOF_US.strftime('%Y-%m-%d %H:%M:%S')}）")
    sys.exit(0)

print(f"启动：宏观驱动美股扫描引擎 | 请求引擎: {TARGET_MODEL} | 运行模式: {SCAN_RUN_MODE_LABEL}")

def _ai_preflight():
    try:
        probe=ClawSocketClient()
        info=probe.preflight(TARGET_MODEL)
        if info.get("exact_available"):
            print(f"✅ [ClawSocket] {TARGET_MODEL} 已在 /v1/models 中确认")
        elif probe.last_model_fallback:
            print(f"⚠️ [ClawSocket] {TARGET_MODEL} 不可用，将使用 {probe.last_model_used}")
        else:
            print(f"⚠️ [ClawSocket] {TARGET_MODEL} 尚未被 /v1/models 确认；首次请求仍会尝试")

        live = probe.live_probe(TARGET_MODEL)
        if live.get("ok"):
            print(f"🎯 [ClawSocket] 启动实测路由锁定：{live['model']} / {live['protocol']}")
        else:
            print("⚠️ [ClawSocket] 启动实测未找到可用路由；业务阶段仍按完整降级链尝试")
    except Exception as e:
        print(f"⚠️ [ClawSocket预检] 跳过：{type(e).__name__}: {e}")

_ai_preflight()

# ==================== 版本标记 ====================
def update_version_marker():
    version_file = "scan_version.txt"
    try:
        with open("scan.py", "rb") as f:
            current_hash = hashlib.md5(f.read()).hexdigest()
    except Exception as e:
        print(f"⚠️ 版本标记读取失败: {e}")
        return

    old_hash = None
    if os.path.exists(version_file):
        try:
            with open(version_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
            if content:
                old_hash = content.split(",")[0]
        except Exception:
            pass

    if old_hash != current_hash:
        with open(version_file, "w", encoding="utf-8") as f:
            f.write(f"{current_hash},{today_us_str()}")
        print(f"📌 检测到 scan.py 变化，新版本起始日期: {today_us_str()}")
    else:
        try:
            with open(version_file, "r", encoding="utf-8") as f:
                existing = f.read().strip()
            version_date = existing.split(",")[1] if "," in existing else "未知"
            print(f"📌 scan.py 版本未变，起始日期: {version_date}")
        except Exception:
            pass

update_version_marker()

# ==================== 通用网络会话 ====================
def get_robust_session():
    # 段 1A：实现已抽到 news_fetch_util.new_session()（行为一致，供另一链路复用）
    from news_fetch_util import new_session
    return new_session()

# ==================== 1. 宏观新闻 ====================
def _parse_rss_date(date_str):
    # 段 1A：实现已抽到 news_fetch_util.parse_rss_date()
    from news_fetch_util import parse_rss_date
    return parse_rss_date(date_str)


def _news_age_tag(dt):
    # 段 1A：实现已抽到 news_fetch_util.news_age_tag()；asof=None 即原「当前 UTC」语义
    from news_fetch_util import news_age_tag
    return news_age_tag(dt)


# 年龄权重标签取值集合：直接由 _news_age_tag() 派生，避免与上面的阈值脱钩。
_AGE_TAG_VALUES = frozenset(filter(None, (
    _news_age_tag(None),
    _news_age_tag(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)),
    _news_age_tag(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=12)),
    _news_age_tag(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=30)),
    _news_age_tag(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=60)),
)))


def _is_age_tag(text):
    """方括号内的内容是否为 _news_age_tag() 产出的年龄权重标签（如「📄昨日-中等权重」）。"""
    return ("[%s]" % str(text or "").strip()) in _AGE_TAG_VALUES


def get_latest_macro_news():
    print("📡 [阶段1] 正在抓取 CNBC/Reuters/MarketWatch 全球财经快讯...")
    sources = [
        ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
        ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/topstories/"),
        ("Google News Macro", "https://news.google.com/rss/search?q=Federal+Reserve+inflation+tariff+economy+markets&hl=en-US&gl=US&ceid=US:en"),
    ]
    session = get_robust_session()
    news_lines = []

    for source_name, url in sources:
        try:
            response = session.get(url, timeout=12)
            response.raise_for_status()
            root = ET.fromstring(response.content)
            for item in root.findall(".//item")[:20]:
                title = item.findtext("title", default="").strip()
                date_text = item.findtext("pubDate", default="")
                dt = _parse_rss_date(date_text)
                tag = _news_age_tag(dt)
                if not title or tag is None:
                    continue
                ts = dt.astimezone(US_TZ).strftime("%m-%d %H:%M") if dt else "时间未知"
                news_lines.append(f"{tag}[{source_name}] {ts} - {title}")
            print(f"   ✅ {source_name} 节点抓取成功")
        except Exception as e:
            print(f"   ⚠️ {source_name} 节点抓取失败: {e}")

    if not news_lines:
        return "暂无实时英文财经新闻，请基于昨收盘及底层产业逻辑进行推演。"

    # 简单去重，保留更近的
    dedup = []
    seen = set()
    for line in news_lines:
        key = re.sub(r"[^a-z0-9]+", "", line.lower())[-180:]
        if key not in seen:
            seen.add(key)
            dedup.append(line)
    print(f"✅ 盘前英文宏观新闻矩阵完成，共 {len(dedup)} 条")
    return "\n".join(dedup[:50])


def get_megacap_breaking_news():
    """Mega-Cap 新闻：优先使用 Yahoo Finance RSS headline feed，失败时安全降级。"""
    megacap = {
        "META": "Meta（AI/算力/社交）", "NVDA": "NVIDIA（GPU/AI芯片）",
        "MSFT": "Microsoft（Azure/AI）", "GOOGL": "Alphabet（云/AI）",
        "AMZN": "Amazon（AWS/AI）", "AAPL": "Apple（消费电子）",
        "TSLA": "Tesla（电动车/AI）", "AMD": "AMD（CPU/GPU）",
        "INTC": "Intel（代工/PC）", "MU": "Micron（内存/HBM）",
    }
    cutoff = time.time() - 36 * 3600
    out = []
    session = get_robust_session()

    for ticker, desc in megacap.items():
        try:
            # 首选：Yahoo Finance RSS headline feed
            url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"
            resp = session.get(url, timeout=8)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:8]:
                title = item.findtext("title", default="").strip()
                pub = item.findtext("pubDate", default="")
                dt = _parse_rss_date(pub)
                if dt:
                    ts = dt.timestamp()
                    if ts < cutoff:
                        continue
                    pub_time = dt.astimezone(US_TZ).strftime("%m-%d %H:%M")
                else:
                    pub_time = "时间未知"
                if title:
                    out.append(f"[{ticker}/{desc}] [Yahoo] {pub_time} — {title}")
        except Exception as e:
            print(f"⚠️ {ticker} RSS 新闻抓取失败: {e}")
            # 备用：尝试 yfinance news（如果可用）
            try:
                for item in (yf.Ticker(ticker).news or [])[:5]:
                    ts = item.get("providerPublishTime", 0)
                    if ts < cutoff:
                        continue
                    title = str(item.get("title", "")).strip()
                    publisher = str(item.get("publisher", "Yahoo")).strip()
                    if title:
                        pub_time = datetime.datetime.fromtimestamp(ts, tz=US_TZ).strftime("%m-%d %H:%M")
                        out.append(f"[{ticker}/{desc}] [{publisher}] {pub_time} — {title}")
            except Exception:
                pass
    print(f"✅ Mega-Cap 公司新闻：{len(out)} 条")
    return "\n".join(out[:60])

# ==================== 2. 全球宏观市场数据 ====================
def _yf_scalar(v):
    try:
        if isinstance(v, pd.Series):
            return float(v.iloc[0])
        if isinstance(v, pd.DataFrame):
            return float(v.iloc[0, 0])
        return float(v)
    except Exception:
        return None


def get_macro_market_data():
    print("🌐 [阶段2] 正在抓取全球大宗、利率、美元替代代理和指数数据...")
    tickers = {
        "美10年国债收益率": "^TNX",
        "美5年国债收益率": "^FVX",
        "恐慌指数VIX": "^VIX",
        "黄金期货": "GC=F",
        "白银期货": "SI=F",
        "铜期货": "HG=F",
        "WTI原油期货": "CL=F",
        "布伦特原油期货": "BZ=F",
        "标普500": "^GSPC",
        "纳斯达克": "^IXIC",
        "美元指数": "DX-Y.NYB",
    }
    lines = []
    market = {}
    vix = None

    for name, ticker in tickers.items():
        try:
            df = yf.download(ticker, period="7d", progress=False, auto_adjust=False, threads=False)
            if df is None or df.empty:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            close = _yf_scalar(df["Close"].iloc[-1])
            prev = _yf_scalar(df["Close"].iloc[-2]) if len(df) >= 2 else None
            if close is None:
                continue
            pct = ((close - prev) / prev * 100) if prev not in (None, 0) else None
            market[name] = {"value": close, "pct": pct, "ticker": ticker}
            pct_text = f"{pct:+.2f}%" if pct is not None else "N/A"
            lines.append(f"- {name} ({ticker}): {close:.4f} | 变动 {pct_text}")
            if ticker == "^VIX":
                vix = close
        except Exception as e:
            print(f"⚠️ 宏观因子 {name} 抓取受阻: {e}")

    if vix is not None:
        if vix >= 30:
            lines.append(f"【VIX风控】VIX={vix:.2f}：极高波动环境，降低追涨突破权重。")
        elif vix >= 25:
            lines.append(f"【VIX风控】VIX={vix:.2f}：偏高波动环境，提高入场门槛。")

    return "\n".join(lines) if lines else "暂无实时宏观市场数据。"

# ==================== 3. 个股新闻 ====================
def _previous_close_cutoff_us(technical_date):
    """把最后完整日线交易日的 16:00 ET 作为新闻“昨收后”分界点。"""
    try:
        ts = pd.Timestamp(technical_date)
        if ts.tzinfo is None:
            local_date = ts.date()
        else:
            local_date = ts.tz_convert(US_TZ).date()
        return datetime.datetime.combine(local_date, datetime.time(16, 0), tzinfo=US_TZ).astimezone(datetime.timezone.utc)
    except Exception:
        return RUN_ASOF_UTC - datetime.timedelta(hours=20)


def get_stock_news_snapshot(ticker, max_items=6, technical_date=None):
    """
    股票新闻统一按本次 Scan 的固定 as-of 时间排序，并区分：
    - 【昨收后】上一交易日 16:00 ET 之后到本次扫描时点的新消息
    - 【历史背景】昨收以前的旧消息
    禁止在一次 Scan 内因不同股票抓取时间不同而改变“最新新闻”口径。
    """
    from news_fetch_util import fetch_ticker_news
    since = _previous_close_cutoff_us(technical_date)
    return [d["line"] for d in fetch_ticker_news(
        ticker, max_items=max_items, asof=RUN_ASOF_UTC, since=since)]


def get_stock_news(ticker, max_items=6, technical_date=None):
    return get_stock_news_snapshot(ticker, max_items=max_items, technical_date=technical_date)


def _news_worker(item):
    ticker = item["Ticker"]
    news = get_stock_news(ticker, 6, technical_date=item.get("Technical_Date"))
    return ticker, (news if news else ["暂无最新新闻"])


def enrich_pool_with_news(pool):
    print(f"📰 [新闻] 并行抓取 {len(pool)} 只标的的最新新闻...")
    by_ticker = {}
    workers = min(12, max(4, len(pool)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_news_worker, item) for item in pool]
        for future in as_completed(futures):
            try:
                ticker, news = future.result()
                by_ticker[ticker] = news
            except Exception:
                pass
    for item in pool:
        item["个股新闻"] = by_ticker.get(item["Ticker"], ["暂无最新新闻"])
        item["News_AsOf_ET"] = get_scan_asof_us().strftime("%Y-%m-%d %H:%M:%S ET")
    with_news = sum(1 for x in pool if x.get("个股新闻") and x["个股新闻"] != ["暂无最新新闻"])
    overnight = sum(1 for x in pool if any("🆕昨收后" in str(n) for n in x.get("个股新闻", [])))
    print(f"✅ 个股新闻补充完毕：{with_news}/{len(pool)} | 含昨收后新消息：{overnight}/{len(pool)} | 新闻快照={get_scan_asof_us().strftime('%H:%M:%S ET')}")
    return pool

# ==================== 4. 标的池 ====================
_US_SECTOR_MAP = {
    "AAPL":"Technology","MSFT":"Technology","NVDA":"Technology","AMD":"Technology","INTC":"Technology","AVGO":"Technology","QCOM":"Technology","TXN":"Technology","MU":"Technology","AMAT":"Technology","LRCX":"Technology","KLAC":"Technology","MRVL":"Technology","ON":"Technology","PLTR":"Technology","PANW":"Technology","CRWD":"Technology","ZS":"Technology","FTNT":"Technology","DDOG":"Technology","CRM":"Technology","ORCL":"Technology","SNOW":"Technology","NOW":"Technology","ARM":"Technology","SMCI":"Technology",
    "META":"Communication","GOOGL":"Communication","GOOG":"Communication","NFLX":"Communication","DIS":"Communication","T":"Communication","VZ":"Communication",
    "AMZN":"Consumer Discretionary","TSLA":"Consumer Discretionary","HD":"Consumer Discretionary","MCD":"Consumer Discretionary","NKE":"Consumer Discretionary","BKNG":"Consumer Discretionary",
    "WMT":"Consumer Staples","COST":"Consumer Staples","PG":"Consumer Staples","KO":"Consumer Staples","PEP":"Consumer Staples",
    "JPM":"Financials","BAC":"Financials","WFC":"Financials","GS":"Financials","MS":"Financials","V":"Financials","MA":"Financials","PYPL":"Financials","COIN":"Financials",
    "LLY":"Healthcare","JNJ":"Healthcare","UNH":"Healthcare","MRK":"Healthcare","ABBV":"Healthcare","PFE":"Healthcare","AMGN":"Healthcare","GILD":"Healthcare","MRNA":"Healthcare","REGN":"Healthcare","VRTX":"Healthcare",
    "GE":"Industrials","HON":"Industrials","CAT":"Industrials","RTX":"Industrials","LMT":"Industrials","BA":"Industrials","NOC":"Industrials","GD":"Industrials",
    "XOM":"Energy","CVX":"Energy","COP":"Energy","SLB":"Energy","OXY":"Energy",
    "LIN":"Materials","NEM":"Materials","FCX":"Materials",
    "AMT":"Real Estate","PLD":"Real Estate","EQIX":"Real Estate",
    "NEE":"Utilities","DUK":"Utilities","POWL":"Utilities","VRT":"Utilities","VST":"Utilities",
}


def get_scan_pool():
    print("🔍 [阶段3] 正在获取 S&P500 + Nasdaq100 + Dow 标的池并按成交量取 Top300...")
    session = get_robust_session()

    def fetch(url):
        try:
            html_text = session.get(url, timeout=15).text
            tables = pd.read_html(io.StringIO(html_text))
            for df in tables:
                cols = [str(c) for c in df.columns]
                sym_col = next((c for c in df.columns if str(c) in ["Symbol", "Ticker", "Ticker symbol"]), None)
                name_col = next((c for c in df.columns if str(c) in ["Security", "Company", "Name"]), None)
                if sym_col is not None and name_col is not None:
                    return {str(s).replace(".", "-"): str(n) for s, n in zip(df[sym_col], df[name_col])}
        except Exception as e:
            print(f"⚠️ 维基抓取失败 {url}: {e}")
        return {}

    all_tickers = {}
    for url in [
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
        "https://en.wikipedia.org/wiki/Nasdaq-100",
        "https://en.wikipedia.org/wiki/Dow_Jones_Industrial_Average",
    ]:
        all_tickers.update(fetch(url))

    if not all_tickers:
        print("⚠️ 维基百科受限，使用备用核心池")
        return {"NVDA":"NVIDIA","AAPL":"Apple","MSFT":"Microsoft","AMZN":"Amazon","META":"Meta","TSLA":"Tesla","GOOGL":"Alphabet"}

    tickers = list(all_tickers)
    try:
        data = yf.download(tickers, period="5d", group_by="ticker", auto_adjust=True, progress=False, threads=True)
    except Exception as e:
        print(f"⚠️ 批量成交量下载失败：{e}")
        return dict(list(all_tickers.items())[:300])

    vols = {}
    for t in tickers:
        try:
            if len(tickers) == 1:
                val = data["Volume"].iloc[-1]
            else:
                val = data[t]["Volume"].iloc[-1]
            val = _yf_scalar(val)
            if val is not None and val > 0:
                vols[t] = val
        except Exception:
            continue

    top300 = pd.Series(vols).nlargest(300).index.tolist()
    result = {t: all_tickers[t] for t in top300}
    print(f"✅ 标的池完成：{len(result)} 只")
    return result

# ==================== 4.5 基本面估值 ====================
def _safe_info_float(info, *keys):
    for key in keys:
        try:
            v = info.get(key) if hasattr(info, "get") else None
            if v is None:
                continue
            v = float(v)
            if pd.notna(v):
                return v
        except Exception:
            continue
    return None


def _fetch_fundamental_one(ticker):
    """轻量读取估值指标；失败只返回缺失，不影响主扫描。"""
    try:
        info = yf.Ticker(ticker).info
        return ticker, {
            "PE_TTM": _safe_info_float(info, "trailingPE"),
            "PE_Forward": _safe_info_float(info, "forwardPE"),
            "EPS_TTM": _safe_info_float(info, "trailingEps", "epsTrailingTwelveMonths"),
            "PB": _safe_info_float(info, "priceToBook"),
            "EPS_Forward": _safe_info_float(info, "epsForward"),
            "Earnings_Growth": _safe_info_float(info, "earningsGrowth"),
            "Revenue_Growth": _safe_info_float(info, "revenueGrowth"),
            "ROE": _safe_info_float(info, "returnOnEquity"),
            "Profit_Margin": _safe_info_float(info, "profitMargins"),
            "Operating_Cashflow": _safe_info_float(info, "operatingCashflow"),
            "Free_Cashflow": _safe_info_float(info, "freeCashflow"),
            "Market_Cap": _safe_info_float(info, "marketCap"),
        }
    except Exception as e:
        return ticker, {"error": str(e)}


def enrich_pool_with_fundamentals(pool_data, limit=80):
    """
    在技术筛选之后补充 PE / EPS / PB。
    只对技术面最强的一小部分调用 yfinance info，避免 Top300 逐只请求过慢。
    """
    if not pool_data:
        return pool_data

    ranked = sorted(pool_data, key=lambda x: x.get("技术评分", 0), reverse=True)
    targets = ranked[:max(20, min(limit, len(ranked)))]
    fund_map = {}
    workers = min(10, max(4, len(targets)))
    print(f"💰 [估值] 并行获取 {len(targets)} 只技术候选的 PE/EPS/PB...")
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_fetch_fundamental_one, x["Ticker"]) for x in targets]
        for future in as_completed(futures):
            try:
                ticker, data = future.result()
                fund_map[ticker] = data
            except Exception:
                pass

    # 先写入原始指标，再计算行业内相对估值评分
    by_sector = {}
    for item in pool_data:
        t = item["Ticker"]
        d = fund_map.get(t, {})
        for k in ("PE_TTM", "PE_Forward", "EPS_TTM", "EPS_Forward", "PB", "Earnings_Growth", "Revenue_Growth", "ROE", "Profit_Margin", "Operating_Cashflow", "Free_Cashflow", "Market_Cap"):
            item[k] = d.get(k)
        sector = _US_SECTOR_MAP.get(t, "Other")
        by_sector.setdefault(sector, []).append(item)

    for sector_items in by_sector.values():
        pe_vals = [x["PE_Forward"] for x in sector_items if isinstance(x.get("PE_Forward"), (int,float)) and x["PE_Forward"] > 0]
        pb_vals = [x["PB"] for x in sector_items if isinstance(x.get("PB"), (int,float)) and x["PB"] > 0]
        pe_ttm_vals = [x["PE_TTM"] for x in sector_items if isinstance(x.get("PE_TTM"), (int,float)) and x["PE_TTM"] > 0]
        pe_med = float(pd.Series(pe_vals).median()) if pe_vals else None
        pb_med = float(pd.Series(pb_vals).median()) if pb_vals else None
        pe_ttm_med = float(pd.Series(pe_ttm_vals).median()) if pe_ttm_vals else None

        for item in sector_items:
            fs = 0
            labels = []
            eps = item.get("EPS_TTM")
            pe_f = item.get("PE_Forward")
            pe_t = item.get("PE_TTM")
            pb = item.get("PB")
            eg = item.get("Earnings_Growth")

            if isinstance(eps, (int,float)) and eps > 0:
                fs += 5; labels.append("EPS盈利")
            elif isinstance(eps, (int,float)) and eps < 0:
                fs -= 4; labels.append("EPS为负")

            if isinstance(pe_f, (int,float)) and pe_f > 0:
                if pe_med is not None and pe_f <= pe_med * 1.15:
                    fs += 5; labels.append("远期PE低于行业中枢")
                elif pe_f <= 25:
                    fs += 3; labels.append("远期PE尚可")
                elif pe_f > 45:
                    fs -= 3; labels.append("远期PE偏高")
            
            if isinstance(pb, (int,float)) and pb > 0:
                if pb_med is not None and pb <= pb_med * 1.15:
                    fs += 4; labels.append("PB低于行业中枢")
                elif pb > 12:
                    fs -= 2; labels.append("PB偏高")

            if isinstance(pe_t, (int,float)) and pe_t > 0 and pe_ttm_med is not None and pe_t <= pe_ttm_med * 1.15:
                fs += 3; labels.append("TTM PE合理")
            if isinstance(eg, (int,float)) and eg > 0.10:
                fs += 2; labels.append("盈利增长>10%")

            item["估值评分"] = int(max(0, min(20, fs)))
            item["估值结论"] = "、".join(labels) if labels else "估值数据不足/偏贵待核实"
            item["综合基础评分"] = int(item.get("技术评分", 0)) + item["估值评分"]

    print("✅ 估值补充完成：PE / EPS / PB 已纳入候选池")
    return pool_data


# ==================== 5. K线与技术指标 ====================
def _last_completed_regular_date_us(asof=None):
    """返回本次 Scan 可以使用的最后完整美股常规交易日日期（含节假日/提前收盘）。"""
    return last_completed_regular_session(asof or get_scan_asof_us())


def _filter_completed_daily_bars(df, asof=None):
    """按 America/New_York 日期剔除当前未完成的日线 K 棒。"""
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    idx = pd.to_datetime(out.index, errors="coerce")
    valid = ~idx.isna()
    out = out.loc[valid].copy()
    idx = pd.DatetimeIndex(idx[valid])
    if idx.tz is None:
        # Yahoo/yfinance 日线的 tz-naive 索引是交易日标签（例如周一 00:00），
        # 不是 UTC 瞬时。若先当 UTC 转 ET，会把周一误标为周日 20:00，
        # 盘前又可能把当天未完成日线错误保留下来，污染技术指标/Technical_Date。
        idx_us = idx.tz_localize(US_TZ)
    else:
        # 只有明确带时区的索引才按真实时间戳转换到美东。
        idx_us = idx.tz_convert(US_TZ)
    cutoff = _last_completed_regular_date_us(asof)
    out.index = idx_us
    out.index.name = "Date"
    return out.loc[out.index.date <= cutoff].copy()


def get_kline_data(ticker):
    for attempt in range(3):
        try:
            df = yf.download(ticker, period="6mo", progress=False, auto_adjust=False, threads=False)
            if df is not None and not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                # Yahoo 在 09:30-16:00 ET 可能返回当天的未收盘日线；技术指标禁止使用它。
                df = _filter_completed_daily_bars(df, get_scan_asof_us())
                if not df.empty:
                    return df
        except Exception:
            time.sleep(1.0 + attempt)
    return pd.DataFrame()


def get_premarket_snapshot_batch(tickers):
    """只在真实 04:00-09:29 ET 窗口读取 1m 盘前成交。"""
    tickers = list(dict.fromkeys([str(t).upper() for t in (tickers or []) if str(t).strip()]))
    if not tickers or get_market_session_state(get_scan_asof_us()) != "PREMARKET":
        return {}
    now_us = get_scan_asof_us()
    end_time = now_us
    start_time = now_us.replace(hour=4, minute=0, second=0, microsecond=0)
    out = {}
    for i in range(0, len(tickers), 40):
        chunk = tickers[i:i+40]
        try:
            data = yf.download(
                chunk, period="1d", interval="1m", prepost=True,
                progress=False, auto_adjust=False, threads=True, group_by="column"
            )
            if data is None or data.empty:
                continue
            if isinstance(data.columns, pd.MultiIndex):
                if "Close" in data.columns.get_level_values(0):
                    close = data["Close"]
                elif "Close" in data.columns.get_level_values(1):
                    close = data.xs("Close", axis=1, level=1)
                else:
                    continue
            elif "Close" in data.columns:
                close = data[["Close"]].copy()
                close.columns = [chunk[0]] if len(chunk) == 1 else close.columns
            else:
                continue
            if isinstance(close, pd.Series):
                close = close.to_frame(name=chunk[0])
            idx = pd.to_datetime(close.index, errors="coerce")
            if getattr(idx, "tz", None) is None:
                idx = idx.tz_localize("UTC")
            idx_us = idx.tz_convert(US_TZ)
            filtered = close.loc[(idx_us.date == start_time.date()) & (idx_us >= start_time) & (idx_us <= end_time)]
            if filtered.empty:
                continue
            for t in chunk:
                if t not in filtered.columns:
                    continue
                series = pd.to_numeric(filtered[t], errors="coerce").dropna()
                if series.empty:
                    continue
                ts = series.index[-1]
                ts_us = (pd.Timestamp(ts, tz="UTC") if ts.tzinfo is None else pd.Timestamp(ts)).tz_convert(US_TZ)
                out[t] = {
                    "price": round(float(series.iloc[-1]), 4),
                    "time_et": ts_us.strftime("%Y-%m-%d %H:%M:%S ET"),
                    "source": "Yahoo/yfinance 1m prepost",
                }
        except Exception as e:
            print(f"⚠️ [盘前行情] 分块 {chunk[:2]}... 抓取失败: {e}")
    return out


def apply_premarket_snapshot(pool):
    state = get_market_session_state(get_scan_asof_us())
    snap = get_premarket_snapshot_batch([x.get("Ticker") for x in pool]) if state == "PREMARKET" else {}
    count = 0
    for item in pool:
        try:
            prev_close = float(item.get("Price")) if item.get("Price") not in (None, "") else None
        except Exception:
            prev_close = None
        q = snap.get(item.get("Ticker"))
        item["Prev_Close"] = prev_close
        item["Premarket_Price"] = round(float(q["price"]), 2) if q else ""
        item["Premarket_AsOf_ET"] = q.get("time_et", "") if q else ""
        item["Premarket_Source"] = q.get("source", "") if q else ""
        item["Premarket_Session_State"] = state
        if state == "PREMARKET":
            item["Premarket_Status_Display"] = "盘前实时" if q else "盘前窗口已开启，但当前未取得报价"
        elif state == "PREMARKET_NOT_STARTED":
            item["Premarket_Status_Display"] = f"盘前尚未开始（当前{get_scan_asof_us().strftime('%H:%M:%S')} ET）"
        elif state == "REGULAR_SESSION":
            item["Premarket_Status_Display"] = "盘前已结束（本次为盘中补发；不使用盘中成交冒充盘前价）"
        elif state == "AFTER_HOURS":
            item["Premarket_Status_Display"] = "盘前已结束（当前为盘后时段）"
        else:
            item["Premarket_Status_Display"] = "市场休市"
        item["Price_Reference"] = "PREMARKET" if q else "REGULAR_CLOSE"
        item["Premarket_Change_Pct"] = round((float(q["price"]) / prev_close - 1.0) * 100.0, 2) if q and prev_close else ""
        if q:
            count += 1
    if state == "PREMARKET":
        print(f"✅ [盘前行情] {count}/{len(pool)} 获得真实 04:00-09:29 ET 盘前最新成交；技术K线继续使用最后完整日线收盘。")
    elif state == "PREMARKET_NOT_STARTED":
        print(f"⏱️ [盘前行情] 当前 {get_scan_asof_us().strftime('%H:%M:%S ET')}，盘前窗口尚未开始（04:00 ET）；本次不把昨收冒充盘前价。")
    elif state == "REGULAR_SESSION":
        print(f"🔄 [盘中补发] 当前已进入常规交易时段（{get_scan_asof_us().strftime('%H:%M:%S ET')}），本次允许重跑并发送邮件；不把常规成交冒充盘前价。")
    elif state == "AFTER_HOURS":
        print(f"ℹ️ [盘前行情] 当前已进入盘后时段（{get_scan_asof_us().strftime('%H:%M:%S ET')}），本次不使用盘前字段。")
    else:
        print(f"ℹ️ [盘前行情] 当前市场休市状态：{state}")
    return pool


def build_stock_pool(tickers):
    pool = []
    print(f"📈 [技术面] 计算 {len(tickers)} 只标的日线/周线指标...")
    # Quant Factor Lab：SPY 基准日线只抓取一次，供 Beta / Stock_RS 复用（绝不逐股重复下载）。
    spy_close = _download_close_series("SPY", "6mo")
    for ticker, name in tickers.items():
        try:
            df = get_kline_data(ticker)
            if df is None or df.empty or len(df) < 40:
                continue

            # Quant Factor Lab：在 dropna 之前用完整 Close/Volume 计算扩展因子（零额外请求）。
            ext_factors = calculate_extended_quant_factors(df, spy_close)

            macd_df = ta.macd(df["Close"])
            rsi_s = ta.rsi(df["Close"], length=14)
            ma20_s = ta.sma(df["Close"], length=20)
            ma50_s = ta.sma(df["Close"], length=50)
            atr_s = ta.atr(df["High"], df["Low"], df["Close"], length=14)
            df = df.copy()
            df["MACDh"] = macd_df.iloc[:, 1]
            df["RSI"] = rsi_s
            df["MA20"] = ma20_s
            df["MA50"] = ma50_s
            df["ATR"] = atr_s
            df = df.dropna()
            if len(df) < 10:
                continue

            latest, prev, prev2 = df.iloc[-1], df.iloc[-2], df.iloc[-3]
            h_last = float(latest["MACDh"])
            h_prev = float(prev["MACDh"])
            h_prev2 = float(prev2["MACDh"])
            macd_line = macd_df.iloc[:, 0].reindex(df.index).dropna()
            signal_line = macd_df.iloc[:, 2].reindex(df.index).dropna()
            macd_cross = bool(float(macd_line.iloc[-1]) > float(signal_line.iloc[-1]) and float(macd_line.iloc[-2]) <= float(signal_line.iloc[-2])) if len(macd_line) >= 2 and len(signal_line) >= 2 else False
            macd_green_shrink = bool(h_last < 0 and h_last > h_prev and h_prev < h_prev2)

            daily_v = bool(h_prev2 > h_prev and h_prev < h_last)
            bias = ((float(latest["Close"]) - float(latest["MA20"])) / float(latest["MA20"])) * 100

            # 周线
            weekly_bullish = False
            weekly_rising = False
            weekly_v = False
            try:
                dw = yf.download(ticker, period="1y", interval="1wk", progress=False, auto_adjust=True, threads=False)
                if dw is not None and not dw.empty:
                    if isinstance(dw.columns, pd.MultiIndex):
                        dw.columns = dw.columns.get_level_values(0)
                    # 不直接使用 Yahoo 当前周的未完成周K；由已过滤的完整日线收盘重构周收盘。
                    daily_close = pd.to_numeric(df["Close"], errors="coerce").dropna()
                    if len(daily_close) >= 20:
                        daily_idx = pd.DatetimeIndex(daily_close.index)
                        if daily_idx.tz is None:
                            daily_idx = daily_idx.tz_localize(US_TZ)
                        else:
                            daily_idx = daily_idx.tz_convert(US_TZ)
                        daily_close.index = daily_idx
                        wc = daily_close.resample("W-FRI").last().dropna()
                    else:
                        wc = pd.Series(dtype=float)
                    if len(wc) >= 12:
                        wma5 = wc.rolling(5).mean().iloc[-1]
                        wma10 = wc.rolling(10).mean().iloc[-1]
                        wm1 = wc.ewm(span=12, adjust=False).mean()
                        wm2 = wc.ewm(span=26, adjust=False).mean()
                        wh = (wm1 - wm2 - (wm1 - wm2).ewm(span=9, adjust=False).mean()) * 2
                        weekly_rising = float(wh.iloc[-1]) > float(wh.iloc[-2])
                        weekly_bullish = bool(wma5 > wma10 and weekly_rising)
                        weekly_v = bool(len(wh) >= 3 and float(wh.iloc[-3]) > float(wh.iloc[-2]) < float(wh.iloc[-1]))
            except Exception:
                pass

            # KDJ
            closes = df["Close"].values.astype(float)
            highs = df["High"].values.astype(float)
            lows = df["Low"].values.astype(float)
            K, D = 50.0, 50.0
            j = []
            for i in range(len(closes)):
                if i < 8:
                    j.append(3*K - 2*D)
                    continue
                h9 = max(highs[i-8:i+1])
                l9 = min(lows[i-8:i+1])
                rsv = (closes[i] - l9) / (h9 - l9 + 1e-9) * 100
                K = 2/3*K + 1/3*rsv
                D = 2/3*D + 1/3*K
                j.append(3*K - 2*D)
            j_last, j_prev, j_prev2 = j[-1], j[-2], j[-3]

            vol = df["Volume"].values.astype(float)
            avg5 = float(pd.Series(vol[:-1]).tail(5).mean()) if len(vol) >= 6 else 0
            vol_ratio = float(vol[-1] / (avg5 + 1e-9)) if avg5 > 0 else 1.0
            avg20_vol = float(pd.Series(vol[:-1]).tail(20).mean()) if len(vol) >= 21 else avg5
            near5 = df.tail(5).copy()
            bull_volume_event = False
            max_recent_vol_ratio = 0.0
            for _, rr in near5.iterrows():
                rv = float(rr.get("Volume", 0) or 0)
                rc = float(rr.get("Close", 0) or 0)
                ro = float(rr.get("Open", 0) or 0)
                ratio = rv / (avg20_vol + 1e-9) if avg20_vol > 0 else 0
                max_recent_vol_ratio = max(max_recent_vol_ratio, ratio)
                if rc > ro and ratio >= float(TECH_PARAMS.get("recent_bull_volume_ratio", 1.5)):
                    bull_volume_event = True
            ma20_now = float(latest["MA20"])
            ma20_prev5 = float(df["MA20"].iloc[-6]) if len(df) >= 26 and pd.notna(df["MA20"].iloc[-6]) else ma20_now
            ma20_slope_pct = (ma20_now / ma20_prev5 - 1) * 100 if ma20_prev5 else 0.0
            ma50_now = float(latest["MA50"]) if pd.notna(latest["MA50"]) else ma20_now

            # 蜡烛形态
            opens = df["Open"].values.astype(float)
            o, c = opens[-1], closes[-1]
            o1, c1 = opens[-2], closes[-2]
            h, l = highs[-1], lows[-1]
            body = abs(c - o)
            rng = h - l + 1e-9
            lower = min(o, c) - l
            upper = h - max(o, c)
            patterns = []
            if c1 < o1 and c > o and o <= c1 and c >= o1:
                patterns.append("看涨吞没")
            if body/rng < 0.35 and lower >= 2*body and upper <= body*0.5:
                patterns.append("锤子线")
            if c1 < o1 and c > o and o < c1 and c > (o1+c1)/2 and c < o1:
                patterns.append("刺穿线")
            if len(opens) >= 3:
                o2, c2 = opens[-3], closes[-3]
                if c2 < o2 and abs(c2-o2) > rng*0.3 and abs(c1-o1) < abs(c2-o2)*0.4 and c > o and c > (o2+c2)/2:
                    patterns.append("启明星")

            pool.append({
                "Ticker": ticker,
                "ts_code": ticker,
                "Name": name,
                "Technical_Date": pd.Timestamp(df.index[-1]).strftime("%Y-%m-%d"),
                "Price": round(float(latest["Close"]), 2),
                "Open_Price": round(float(latest["Open"]), 2),
                "MA20": round(ma20_now, 2),
                "MA50": round(ma50_now, 2),
                "MA20_Slope_Pct_5D": round(ma20_slope_pct, 3),
                "Avg_Dollar_Volume_20D": round(avg20_vol * float(latest["Close"]), 2) if avg20_vol else None,
                "近5日最大量比": round(max_recent_vol_ratio, 2),
                "近5日放量阳线": bool(bull_volume_event),
                "RSI": round(float(latest["RSI"]), 1),
                "ATR_Pct": round(float(latest["ATR"]) / float(latest["Close"]) * 100, 2) if float(latest["Close"]) else 5.0,
                "乖离率(%)": round(bias, 2),
                "MACD趋势": "走强" if h_last > h_prev else "走弱",
                "MACD_HIST_LAST": round(h_last, 4),
                "MACD_HIST_PREV": round(h_prev, 4),
                "MACD金叉": macd_cross,
                "MACD绿柱缩短": macd_green_shrink,
                "周线共振": weekly_bullish,
                "周线MACD上升": weekly_rising,
                "周线MACD_V型反转": weekly_v,
                "日线MACD上升": h_last > h_prev,
                "日线MACD_V型反转": daily_v,
                "KDJ_J": round(float(j_last), 2),
                "KDJ_J回升": bool(j_last < 80 and j_last > j_prev and j_prev <= j_prev2),
                "KDJ_J超卖": bool(j_prev2 < 20),
                "量能放大": bool(avg5 > 0 and vol[-1] >= avg5 * 1.3),
                "量比": round(vol_ratio, 2),
                "看涨形态": patterns,
                **ext_factors,
            })
        except Exception:
            continue
    print(f"✅ 技术面完成：{len(pool)} 只")
    return pool


# ==================== 5.5 市场环境 / 相对强弱 / 透明量化评分 ====================
def _download_close_series(ticker, period="30d"):
    try:
        df = yf.download(ticker, period=period, progress=False, auto_adjust=True, threads=False)
        if df is None or df.empty:
            return pd.Series(dtype=float)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return pd.to_numeric(df["Close"], errors="coerce").dropna()
    except Exception:
        return pd.Series(dtype=float)


def get_market_regime_context():
    """用 SPY/VIX + 行业 ETF 相对强弱形成硬门控；失败时明确标记数据不足，不伪造。"""
    ctx = {
        "spy": None, "spy_ma20": None, "spy_above_ma20": None,
        "spy_5d_return": None, "vix": None, "regime": "UNKNOWN",
        "sector_rs": {}, "reason": []
    }
    spy = _download_close_series("SPY", "60d")
    if len(spy) >= 21:
        ctx["spy"] = float(spy.iloc[-1])
        ctx["spy_ma20"] = float(spy.rolling(20).mean().iloc[-1])
        ctx["spy_above_ma20"] = ctx["spy"] >= ctx["spy_ma20"] * (1 + float(REGIME_PARAMS.get("spy_ma_buffer_pct", 0))/100)
    if len(spy) >= 6:
        ctx["spy_5d_return"] = float((spy.iloc[-1] / spy.iloc[-6] - 1) * 100)
    vix = _download_close_series("^VIX", "15d")
    if len(vix):
        ctx["vix"] = float(vix.iloc[-1])
    if ctx["vix"] is None:
        ctx["regime"] = "UNKNOWN"
    elif ctx["vix"] >= float(REGIME_PARAMS["vix_panic"]):
        ctx["regime"] = "PANIC"
        ctx["reason"].append(f"VIX={ctx['vix']:.1f}≥{REGIME_PARAMS['vix_panic']}")
    elif ctx["vix"] >= float(REGIME_PARAMS["vix_tighten"]):
        ctx["regime"] = "STRESSED"
        ctx["reason"].append(f"VIX={ctx['vix']:.1f}≥{REGIME_PARAMS['vix_tighten']}")
    else:
        ctx["regime"] = "NORMAL"
    if ctx["spy_above_ma20"] is False:
        ctx["reason"].append("SPY低于MA20")
    if ctx["spy_5d_return"] is not None and ctx["spy_5d_return"] <= float(REGIME_PARAMS["recent_market_drop_pct"]):
        ctx["reason"].append(f"SPY近5日{ctx['spy_5d_return']:+.2f}%")

    etf_map = {
        "Technology":"XLK", "Communication":"XLC", "Consumer Discretionary":"XLY", "Consumer Staples":"XLP",
        "Financials":"XLF", "Healthcare":"XLV", "Industrials":"XLI", "Energy":"XLE",
        "Materials":"XLB", "Utilities":"XLU", "Real Estate":"XLRE"
    }
    for sector, etf in etf_map.items():
        s = _download_close_series(etf, "30d")
        if len(s) >= 21 and len(spy) >= 21:
            sr = float((s.iloc[-1] / s.iloc[-21] - 1) * 100)
            spr = float((spy.iloc[-1] / spy.iloc[-21] - 1) * 100)
            ctx["sector_rs"][sector] = round(sr - spr, 2)
    print(f"🧭 [Regime] {ctx['regime']} | SPY={ctx['spy']} MA20={ctx['spy_ma20']} 5D={ctx['spy_5d_return']}% | VIX={ctx['vix']} | {', '.join(ctx['reason']) or '正常'}")
    return ctx


def apply_market_context_to_pool(pool_data, market_ctx):
    for item in pool_data:
        sector = _US_SECTOR_MAP.get(item.get("Ticker"), "Other")
        item["Sector"] = sector
        item["Sector_RS_20D_Pct"] = market_ctx.get("sector_rs", {}).get(sector)
        item["SPY_Above_MA20"] = market_ctx.get("spy_above_ma20")
        item["VIX"] = market_ctx.get("vix")
        item["Market_Regime"] = market_ctx.get("regime")
    return pool_data


def _clip(v, lo, hi):
    return max(lo, min(hi, v))


def score_candidate_quality(item, market_ctx):
    """透明量化评分：基本面35 + 事件20 + 技术25 + 风险/流动性20。"""
    # ---------- Fundamental 35 ----------
    fs = 0.0
    rg = item.get("Revenue_Growth")
    eg = item.get("Earnings_Growth")
    roe = item.get("ROE")
    pm = item.get("Profit_Margin")
    ocf = item.get("Operating_Cashflow")
    fcf = item.get("Free_Cashflow")
    pe = item.get("PE_Forward")
    pb = item.get("PB")
    if isinstance(rg, (int,float)):
        fs += 8 if rg >= .15 else 5 if rg >= .08 else 2 if rg >= 0 else 0
    if isinstance(eg, (int,float)):
        fs += 7 if eg >= .15 else 4 if eg >= .08 else 2 if eg >= 0 else 0
    if isinstance(roe, (int,float)):
        fs += 7 if roe >= .15 else 4 if roe >= .08 else 2 if roe >= 0 else 0
    if isinstance(pm, (int,float)):
        fs += 4 if pm >= .10 else 2 if pm >= .05 else 0
    if isinstance(ocf, (int,float)) and ocf > 0: fs += 4
    if isinstance(fcf, (int,float)) and fcf > 0: fs += 3
    if isinstance(pe, (int,float)) and pe > 0:
        if pe <= 20: fs += 2
        elif pe <= 35: fs += 1
    if isinstance(pb, (int,float)) and pb > 0 and pb <= 5: fs += 1
    fundamental = _clip(fs, 0, 35)

    # ---------- Event 20 ----------
    news = " ".join(item.get("个股新闻", []) or []).lower()
    event_positive = sum(k in news for k in (
        "earnings beat", "guidance", "contract", "order", "approval", "upgrade", "partnership", "deal", "record revenue",
        "超预期", "订单", "批准", "合作", "上调指引", "创纪录"
    ))
    event_negative = sum(k in news for k in (
        "downgrade", "miss", "lawsuit", "investigation", "cut guidance", "warning", "recall",
        "下调指引", "诉讼", "调查", "警告", "召回"
    ))
    event = _clip(8 + event_positive * 3 - event_negative * 4, 0, 20)
    item["Event_Positive_Count"] = event_positive
    item["Event_Negative_Count"] = event_negative

    # ---------- Technical 25 ----------
    confirmations = int(item.get("技术确认数", 0))
    tech = _clip(confirmations * 5, 0, 20)
    if item.get("周线共振"): tech += 3
    if item.get("周期共振"): tech += 2
    technical = _clip(tech, 0, 25)

    # ---------- Risk / Liquidity 20 ----------
    risk = 10.0
    mcap = item.get("Market_Cap")
    adv = item.get("Avg_Dollar_Volume_20D")
    atrp = item.get("ATR_Pct")
    rs = item.get("Sector_RS_20D_Pct")
    if isinstance(mcap, (int,float)):
        risk += 2 if mcap >= 5e9 else 1 if mcap >= 5e8 else -4
    else: risk -= 2
    if isinstance(adv, (int,float)):
        risk += 4 if adv >= 2e7 else 2 if adv >= 5e6 else -4
    else: risk -= 2
    if isinstance(atrp, (int,float)):
        risk += 2 if atrp <= 5 else 0 if atrp <= 8 else -3
    if isinstance(rs, (int,float)):
        risk += 2 if rs > 0 else -3
    # 正常、浅回撤环境下，SPY跌破MA20不再直接否决非防御股；改为轻微风险扣分。
    # 只有市场进一步恶化（VIX压力或5日SPY跌幅达到硬阈值）时才走硬门槛。
    if market_ctx.get("spy_above_ma20") is False:
        risk -= 2
        item["SPY_Trend_Warning"] = True
    else:
        item["SPY_Trend_Warning"] = False
    risk = _clip(risk, 0, 20)

    quant = round(fundamental + event + technical + risk, 1)
    item["Fundamental_Score"] = round(fundamental, 1)
    item["Event_Score"] = round(event, 1)
    item["Technical_Score_25"] = round(technical, 1)
    item["Risk_Liquidity_Score"] = round(risk, 1)
    item["Quant_Score"] = quant
    return item


def apply_entry_quality_gate(pool_data, market_ctx, event_regime=None):
    out = []
    fail_counts = {}
    regime = market_ctx.get("regime", "UNKNOWN")
    event_regime = event_regime or {}
    hard_avoid = set(event_regime.get("hard_avoid_sectors", []) or [])

    def fail(item, status):
        item["Gate_Status"] = status
        fail_counts[status] = fail_counts.get(status, 0) + 1
    min_tech = int(SCORING_PARAMS.get("min_technical_confirmations", 2))
    if regime in {"STRESSED", "PANIC"}:
        min_tech = max(min_tech, int(SCORING_PARAMS.get("stressed_min_technical_confirmations", 3)))
    defensive = {"Healthcare", "Consumer Staples", "Utilities"}
    for item in pool_data:
        techn = int(item.get("技术确认数", 0))
        quant = float(item.get("Quant_Score", 0))
        if techn < min_tech:
            fail(item, "TECH_FAIL")
            continue
        if quant < float(SCORING_PARAMS.get("pre_ai_min_quant_score", 55)):
            fail(item, "QUANT_FAIL")
            continue
        if item.get("Sector") in hard_avoid:
            fail(item, "EVENT_HARD_AVOID")
            continue
        # 高置信度鹰派重定价下，不永久封杀观察行业，但提高进入AI候选池的技术确认门槛。
        # 这样宏观事件会真实改变准入质量，而不是只作为AI提示文本。
        watch_sectors = set(event_regime.get("watch_sectors", []) or [])
        if (event_regime.get("market_regime") == "HAWKISH_REPRICING"
                and event_regime.get("confidence") == "high"
                and item.get("Sector") in watch_sectors
                and techn < max(min_tech, 3)):
            fail(item, "EVENT_WATCH_TECH_FAIL")
            continue
        atrp = item.get("ATR_Pct")
        if isinstance(atrp, (int,float)) and atrp > float(TECH_PARAMS.get("atr_max_pct", 12)):
            fail(item, "ATR_FAIL")
            continue
        rs = item.get("Sector_RS_20D_Pct")
        if regime != "UNKNOWN" and isinstance(rs, (int,float)) and rs < float(REGIME_PARAMS.get("sector_rs_min_pct", 0)):
            fail(item, "SECTOR_RS_FAIL")
            continue
        # SPY仅温和跌破MA20时不再“一刀切”剔除所有非防御行业。
        # 当VIX进入压力/恐慌，或SPY近5日跌幅达到硬阈值时，再启用SPY趋势硬门槛。
        spy_hard = (
            market_ctx.get("spy_above_ma20") is False
            and (
                regime in {"STRESSED", "PANIC"}
                or (market_ctx.get("spy_5d_return") is not None and
                    market_ctx.get("spy_5d_return") <= float(REGIME_PARAMS.get("recent_market_drop_pct", -2.0)))
            )
        )
        if spy_hard and item.get("Sector") not in defensive:
            fail(item, "SPY_TREND_FAIL")
            continue
        if regime == "PANIC" and item.get("Sector") not in defensive and quant < 68:
            fail(item, "PANIC_FAIL")
            continue
        item["Gate_Status"] = "PASS_PRE_AI"
        out.append(item)
    print(f"🛡️ [硬门槛] {len(out)}/{len(pool_data)} 只通过；最低技术确认={min_tech}；Regime={regime}")
    if fail_counts:
        detail = " | ".join(f"{k}={v}" for k, v in sorted(fail_counts.items(), key=lambda kv: kv[1], reverse=True))
        print(f"   ↳ 失败原因分布：{detail}")
    return out


# ==================== 6. 技术评分 ====================
def check_period_resonance(stock):
    if not stock.get("日线MACD上升") or not stock.get("周线MACD上升"):
        return False, []
    valid = ["看涨吞没", "启明星", "刺穿线", "锤子线"]
    matched = [p for p in stock.get("看涨形态", []) if p in valid]
    return bool(matched), matched


def screen_technical_setups(pool_data):
    """透明技术确认：不只依赖经典金叉，允许 MACD 收敛/上升、KDJ、均线与放量结构参与。"""
    sector_groups = {}
    for stock in pool_data:
        reasons = []
        close = float(stock.get("Price", 0) or 0)
        ma20 = float(stock.get("MA20", close) or close)
        ma50 = float(stock.get("MA50", ma20) or ma20)
        ma20_slope = float(stock.get("MA20_Slope_Pct_5D", 0) or 0)
        h = float(stock.get("MACD_HIST_LAST", 0) or 0)
        hp = float(stock.get("MACD_HIST_PREV", 0) or 0)
        j = float(stock.get("KDJ_J", 50) or 50)
        vr = float(stock.get("量比", 1) or 1)
        confirmations = []

        # 1) 均线结构：价格站上 MA20 + MA20 不明显下斜
        if close > ma20 and ma20_slope >= float(TECH_PARAMS.get("ma20_slope_min_pct_5d", -0.2)):
            confirmations.append("MA20结构")
        # 2) MACD：经典金叉/绿柱收敛/红柱扩大三选一
        macd_improving = bool(stock.get("MACD金叉") or stock.get("MACD绿柱缩短") or h > hp)
        if macd_improving:
            confirmations.append("MACD改善")
        # 3) KDJ J 回升
        if bool(stock.get("KDJ_J回升")):
            confirmations.append("KDJ回升")
        # 4) 周线结构
        if bool(stock.get("周线共振")) or bool(stock.get("周线MACD上升")):
            confirmations.append("周线改善")
        # 5) 放量结构：不再要求“所有标的必须放量”，但作为强确认
        if bool(stock.get("量能放大")) or float(stock.get("近5日最大量比", 0) or 0) >= float(TECH_PARAMS.get("recent_volume_ratio", 1.15)):
            confirmations.append("量能确认")

        # 蜡烛形态 / 周日共振作为附加项
        if stock.get("看涨形态"):
            reasons.append("形态=" + "/".join(stock["看涨形态"]))
        if stock.get("周期共振"):
            reasons.append("周期共振")
        if stock.get("周线共振"):
            reasons.append("周线共振")

        stock["技术确认信号"] = confirmations
        stock["技术确认数"] = len(confirmations)
        stock["技术评分"] = min(40, len(confirmations) * 7 + (4 if stock.get("周线共振") else 0) + (3 if stock.get("周期共振") else 0))
        stock["技术信号"] = reasons + ["确认=" + ",".join(confirmations)]
        sector = _US_SECTOR_MAP.get(stock["Ticker"], "Other")
        sector_groups.setdefault(sector, []).append({"名称":stock["Name"],"代码":stock["Ticker"],"技术评分":stock["技术评分"],"技术确认数":len(confirmations),"技术信号":stock["技术信号"]})

    print("📊 [技术筛选] 技术确认 Top10：")
    for s in sorted(pool_data, key=lambda x: (x.get("技术确认数",0), x.get("技术评分",0)), reverse=True)[:10]:
        print(f"   {s['Name']}({s['Ticker']}) {s.get('技术评分',0)}/40 | 确认{s.get('技术确认数',0)}项 | {','.join(s.get('技术确认信号',[]))}")
    return {k: sorted(v, key=lambda x: (x.get("技术确认数",0),x.get("技术评分",0)), reverse=True) for k,v in sector_groups.items()}


# ==================== 6.5 重要人物讲话与宏观预期变化 ====================
def _rss_search_google(query, max_items=8):
    """通过 Google News RSS 抓取指定人物/政策关键词的近期新闻（段 1A 起由 news_fetch_util 实现）。"""
    from news_fetch_util import rss_search_google
    return [d["line"] for d in rss_search_google(query, max_items=max_items)]


def get_key_people_policy_news(macro_news_text=""):
    """
    重要人物/政策预期监控：重点覆盖 Fed 官员、特朗普及市场高度敏感政策表述。
    不直接把人物名字当成利空；真正的方向判断交给 Regime Gate + AI。
    Google News 产出不足 5 条时，从已抓取的宏观新闻中过滤补足。
    """
    print("🎙️ [阶段2.4] 正在抓取重要人物讲话与政策预期变化...")
    queries = [
        "Kevin Warsh Federal Reserve rate inflation speech",
        "Jerome Powell Federal Reserve speech rates inflation",
        "Christopher Waller Federal Reserve rate speech",
        "Michelle Bowman Federal Reserve rate speech",
        "Trump tariffs inflation Federal Reserve interest rates",
        "Federal Reserve officials hawkish dovish September rate decision",
        # 改动 3a：扩充查询词，提高原生命中率（实测原 6 条中有 3 条返回 0 条）
        "Janet Yellen Federal Reserve speech",
        "Scott Bessent Treasury speech",
        "Fed minutes release",
        "Treasury yields forecast",
        "rate cut odds futures",
    ]
    rows = []
    seen = set()
    for q in queries:
        for line in _rss_search_google(q, max_items=6):
            key = re.sub(r"[^a-z0-9]+", "", line.lower())
            if key in seen:
                continue
            seen.add(key)
            rows.append(line)
        time.sleep(1.0)  # 增加间隔到 1 秒，减少 503 概率

    # 改动 3c：Google News 产出不足 5 条时即从宏观新闻过滤补足。
    # 原条件为 `not rows`（全部失败才兜底），导致只抓到 3 条时也不会补，
    # 前端长期不足 5 条。补足结果沿用同一个 key 去重后追加。
    if len(rows) < 5 and macro_news_text:
        print(f"   🔄 Google News 仅 {len(rows)} 条（<5），从宏观新闻中过滤补足...")
        priority_terms = ("warsh", "powell", "waller", "bowman", "yellen", "bessent", "federal reserve", "rate", "inflation", "tariff", "hawkish", "dovish")
        for line in macro_news_text.split("\n"):
            line_lower = line.lower()
            if any(t in line_lower for t in priority_terms):
                key = re.sub(r"[^a-z0-9]+", "", line_lower)
                if key not in seen:
                    seen.add(key)
                    rows.append(line)

    # 优先保留高信息密度条目
    priority_terms = ("warsh", "powell", "waller", "bowman", "yellen", "bessent", "federal reserve", "rate", "inflation", "tariff", "hawkish", "dovish")
    rows.sort(key=lambda x: sum(t in x.lower() for t in priority_terms), reverse=True)
    rows = rows[:50]
    print(f"✅ 重要人物讲话监控完成：{len(rows)} 条")
    return "\n".join(rows) if rows else "暂无重要人物最新讲话/政策预期新闻。"


# ==================== 6.6 美联储关键经济数据（无付费 API 依赖） ====================

    """BLS 公共 API 作为 CPI/失业率等 FRED 失败时的备用数据源。增加重试。"""
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = json.dumps({
        "seriesid": [series_id],
        "startyear": str(datetime.datetime.now().year - 2),
        "endyear": str(datetime.datetime.now().year),
    })
    last_err = None
    for attempt in range(2):
        try:
            resp = get_robust_session().post(url, data=payload, timeout=timeout, headers={"Content-Type": "application/json"})
            resp.raise_for_status()
            obj = resp.json()
            rows = obj.get("Results", {}).get("series", [{}])[0].get("data", [])
            parsed = []
            for row in rows:
                try:
                    period = row.get("period", "")
                    if period.startswith("M"):
                        dt = pd.Timestamp(f"{row['year']}-{period[1:]}-01")
                    else:
                        continue
                    parsed.append((dt, float(row["value"])))
                except Exception:
                    continue
            if not parsed:
                return None, None, None
            parsed.sort(key=lambda x: x[0])
            dt, val = parsed[-1]
            prev = parsed[-2][1] if len(parsed) >= 2 else None
            return val, prev, dt
        except Exception as e:
            last_err = e
            time.sleep(1)
    print(f"   ⚠️ BLS {series_id} 最终失败: {last_err}")
    return None, None, None


def _fetch_yahoo_scalar(ticker, timeout=8):
    """Yahoo 作为利率/指数的轻量备用源。"""
    try:
        df = yf.download(ticker, period="5d", progress=False, auto_adjust=False, threads=False)
        if df is None or df.empty:
            return None, None, None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        closes = pd.to_numeric(df['Close'], errors='coerce').dropna()
        if closes.empty:
            return None, None, None
        dt = pd.Timestamp(df.index[-1])
        val = float(closes.iloc[-1])
        prev = float(closes.iloc[-2]) if len(closes) >= 2 else None
        return val, prev, dt
    except Exception:
        return None, None, None


def _fetch_bea_core_pce_webpage():
    """BEA 官方核心PCE多层读取。

    BEA 页面是动态/表格混合 HTML，不能假设抓下来后仍保留“月份 | 数值”的
    纯文本格式。因此这里同时支持：
      1) 核心PCE专题页的表格文本；
      2) BEA Personal Income and Outlays 官方新闻稿；
      3) 从专题页自动发现当前 release 链接后再解析新闻稿。
    只接受明确写有“excluding food and energy”且对应同比的数字。
    """
    page_urls = [
        "https://www.bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy",
        "https://bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy",
    ]
    months = r"January|February|March|April|May|June|July|August|September|October|November|December"

    def _extract_from_text(raw):
        # 保留表格单元格边界，避免原来“\s+”清洗后无法识别表格列。
        text = re.sub(r"<[^>]+>", " ", raw)
        text = re.sub(r"&nbsp;", " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text)
        # 专题页：Month Year ... +X.X% 的同比表格。
        pats = [
            rf"({months})\s+(20\d{{2}}).*?([+-]?[0-9]+(?:\.[0-9]+)?)%",
        ]
        # 只在核心PCE专题页的“Change From Month One Year Ago”区域附近取值。
        anchor = re.search(r"Change From Month One Year Ago", text, re.I)
        if anchor:
            window = text[anchor.start():anchor.start()+3500]
            for pat in pats:
                ms = list(re.finditer(pat, window, re.I))
                if ms:
                    m = ms[0]
                    val = float(m.group(3))
                    if 0 <= val <= 15:
                        return {
                            "value": val, "yoy": val,
                            "date": f"{m.group(1)} {m.group(2)}",
                            "source": "BEA 官方网页", "unit": "%"
                        }
        # 官方新闻稿：明确出现“From the same month one year ago ...
        # excluding food and energy ... X.X percent”。
        release_pat = rf"From the same month one year ago.*?excluding food and energy.*?(?:increased|decreased).*?([0-9]+(?:\.[0-9]+)?)\s*percent"
        m = re.search(release_pat, text, re.I)
        if m:
            val = float(m.group(1))
            if 0 <= val <= 15:
                dm = re.search(r"Personal Income and Outlays,\s*({months})\s+(20\d{{2}})".format(months=months), text, re.I)
                return {
                    "value": val, "yoy": val,
                    "date": f"{dm.group(1)} {dm.group(2)}" if dm else "最新",
                    "source": "BEA 官方新闻稿", "unit": "%"
                }
        return None

    session = get_robust_session()
    discovered_release = []
    for url in page_urls:
        try:
            resp = session.get(url, timeout=15, headers={
                "User-Agent": "Mozilla/5.0 (compatible; US-Macro-Scanner/18.0)",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            })
            resp.raise_for_status()
            result = _extract_from_text(resp.text)
            if result:
                return result
            for href in re.findall(r'href=["\']([^"\']+)["\']', resp.text, re.I):
                if re.search(r"/news/20\d{2}/personal-income-and-outlays", href, re.I):
                    if href.startswith("/"):
                        href = "https://www.bea.gov" + href
                    elif href.startswith("http"):
                        pass
                    else:
                        href = "https://www.bea.gov/" + href.lstrip("/")
                    discovered_release.append(href)
        except Exception as e:
            print(f"   ⚠️ BEA 核心PCE专题页失败({url}): {e}")

    # 自动发现的 release 优先，再用当前已知的官方 release 路径作为兜底。
    release_urls = list(dict.fromkeys(discovered_release + [
        "https://www.bea.gov/news/2026/personal-income-and-outlays-july-2026",
    ]))
    for url in release_urls:
        try:
            resp = session.get(url, timeout=15, headers={
                "User-Agent": "Mozilla/5.0 (compatible; US-Macro-Scanner/18.0)",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            })
            resp.raise_for_status()
            result = _extract_from_text(resp.text)
            if result:
                return result
        except Exception as e:
            print(f"   ⚠️ BEA 核心PCE新闻稿失败({url}): {e}")
    return None


def get_us_economic_data(combined_news_text=""):
    """
    美国经济数据获取 —— 多层备用方案：
    1. 利率：Yahoo Finance（首选，<3秒）
    2. CPI/核心CPI/失业率：FRED → BLS API → BLS 网页 → Google News 提取
    3. 核心PCE：FRED → BEA官方网页 → 新闻文本 → Google News 提取
    4. 联邦基金利率：Yahoo ^IRX → New York Fed
    每层失败立即进入下一层，不阻塞主流程。
    """
    print("📊 [阶段2.5] 正在抓取美国关键经济数据（多层备用方案）...")
    data = {}
    lines = []

    # ===== 1. 利率数据：Yahoo Finance =====
    yahoo_rates = {
        "10Y国债": "^TNX",
        "5Y国债": "^FVX",
        "13周国债": "^IRX",
    }
    for label, ticker in yahoo_rates.items():
        val, prev, dt = _fetch_yahoo_scalar(ticker)
        if val is not None:
            data[label] = {"value": val, "prev": prev, "date": dt.strftime('%Y-%m-%d'), "source": "Yahoo Finance"}
            lines.append(f"- {label}：{val:.3f}%（Yahoo Finance，数据期 {dt.strftime('%Y-%m-%d')}）")
            print(f"   ✅ {label}: Yahoo Finance {val:.3f}%")

    # ===== 2. CPI / 核心CPI / 失业率：多层备用 =====
    # 2a. FRED 快速尝试（3秒超时）
    fred_map = {
        "CPI指数": "CPIAUCSL",
        "核心CPI指数": "CPILFESL",
        "失业率": "UNRATE",
    }
    fred_missing = {}
    for label, sid in fred_map.items():
        result = _quick_fred(sid)
        if result:
            val, date, df = result["value"], result["date"], result["df"]
            item = {"value": val, "date": date, "source": "FRED"}
            if sid in {"CPIAUCSL", "CPILFESL"} and len(df) >= 13:
                prev12 = float(df.iloc[-13][sid])
                yoy = (val / prev12 - 1) * 100 if prev12 else None
                item["yoy"] = yoy
                if yoy is not None:
                    lines.append(f"- {label}：{yoy:.2f}% YoY（FRED，数据期 {date}）")
                else:
                    lines.append(f"- {label}：指数 {val:.3f}（FRED，数据期 {date}）")
            else:
                lines.append(f"- {label}：{val:.3f}（FRED，数据期 {date}）")
            data[label] = item
            print(f"   ✅ {label}: FRED 成功")
        else:
            fred_missing[label] = sid
            print(f"   ⏭️ {label}: FRED 失败，进入 BLS 备用")

    # 2b. BLS API 备用（仅对 FRED 失败的项）
    bls_map = {
        "CPI指数": "CUUR0000SA0",
        "核心CPI指数": "CUSR0000SA0L1E",
        "失业率": "LNS14000000",
    }
    bls_missing = {}
    for label, sid in fred_missing.items():
        if label in bls_map:
            val, prev, dt = _fetch_bls_api(bls_map[label])
            if val is not None:
                item = {"value": val, "date": dt.strftime('%Y-%m-%d'), "source": "BLS API", "prev": prev}
                if label in {"CPI指数", "核心CPI指数"}:
                    # 优先用 BLS API 历史序列自算同比（按同一日历月匹配，最稳）；
                    # 网页抓取只作兜底：正则容易匹配到页面上的无关百分比。
                    _series = _fetch_bls_series(bls_map[label])
                    yoy = _calc_yoy_from_series(_series)
                    if yoy is None:
                        yoy = _fetch_bls_yoy_from_web(label)
                    if yoy is None:
                        # B：最后兜底——从 Google News 提取（返回 float 或 None）
                        _gn = _fetch_macro_from_google_news(label)
                        if isinstance(_gn, dict):
                            yoy = _gn.get("yoy") or _gn.get("value")
                        elif isinstance(_gn, (int, float)):
                            yoy = _gn
                    if yoy is not None:
                        item["yoy"] = yoy
                        lines.append(f"- {label}：{yoy:.2f}% YoY（BLS API+自算/新闻，数据期 {dt.strftime('%Y-%m-%d')}）")
                    else:
                        # 同比取不到：此处 val 是 CPI **指数点位**（不是百分比）。
                        # 打标记交给 _build_macro_payload 展示为「指数 N」，
                        # 避免它按「无 yoy 的利率类」格式化成「334.98%」。
                        if _looks_like_index_level(label, val):
                            item["is_index_level"] = True
                        lines.append(f"- {label}：指数 {val:.3f}（BLS API，数据期 {dt.strftime('%Y-%m-%d')}）")
                else:
                    lines.append(f"- {label}：{val:.3f}（BLS API，数据期 {dt.strftime('%Y-%m-%d')}）")
                data[label] = item
                print(f"   ✅ {label}: BLS API 成功")
            else:
                bls_missing[label] = sid
                print(f"   ⏭️ {label}: BLS API 失败，进入网页爬取")
        else:
            bls_missing[label] = sid

    # 2c. BLS 网页爬取（仅对 BLS API 也失败的 CPI/核心CPI/失业率）
    for label in list(bls_missing.keys()):
        if label in {"CPI指数", "核心CPI指数", "失业率"}:
            result = _fetch_bls_webpage(label)
            if result:
                data[label] = result
                if result.get("yoy") is not None:
                    lines.append(f"- {label}：{result['yoy']:.2f}% YoY（BLS 网页，数据期 {result['date']}）")
                else:
                    lines.append(f"- {label}：{result['value']:.3f}（BLS 网页，数据期 {result['date']}）")
                print(f"   ✅ {label}: BLS 网页爬取成功")
                del bls_missing[label]
            else:
                print(f"   ⏭️ {label}: BLS 网页失败，进入 Google News 提取")

    # 2d. Google News 提取（最后的备用）
    for label in list(bls_missing.keys()):
        result = _fetch_macro_from_google_news(label)
        if result:
            data[label] = result
            lines.append(f"- {label}：{result['value']:.2f}{result.get('unit', '%')}（Google News 提取，数据期 {result['date']}）")
            print(f"   ✅ {label}: Google News 提取成功")
            del bls_missing[label]
        else:
            print(f"   ❌ {label}: 所有备用源均失败")

    # ===== 3. 核心PCE：FRED → BEA官方网页 → 新闻文本 → Google News =====
    pce_result = _quick_fred("PCEPILFE")
    if pce_result:
        val, date, df = pce_result["value"], pce_result["date"], pce_result["df"]
        item = {"value": val, "date": date, "source": "FRED"}
        if len(df) >= 13:
            prev12 = float(df.iloc[-13]["PCEPILFE"])
            yoy = (val / prev12 - 1) * 100 if prev12 else None
            item["yoy"] = yoy
            if yoy is not None:
                lines.append(f"- 核心PCE指数：{yoy:.2f}% YoY（FRED，数据期 {date}）")
            else:
                lines.append(f"- 核心PCE指数：指数 {val:.3f}（FRED，数据期 {date}）")
        else:
            lines.append(f"- 核心PCE指数：{val:.3f}（FRED，数据期 {date}）")
        data["核心PCE指数"] = item
        print(f"   ✅ 核心PCE指数: FRED 成功")
    else:
        # 备用 1: BEA 官方核心PCE页面
        bea_pce = _fetch_bea_core_pce_webpage()
        if bea_pce:
            data["核心PCE指数"] = bea_pce
            lines.append(f"- 核心PCE指数：{bea_pce['yoy']:.2f}% YoY（BEA 官方网页，数据期 {bea_pce['date']}）")
            print(f"   ✅ 核心PCE指数: BEA 官方网页成功")
        else:
            # 备用 2: 从已抓取的新闻文本中提取
            pce_from_news = _extract_pce_from_news(combined_news_text if 'combined_news_text' in dir() else "")
            if pce_from_news:
                data["核心PCE指数"] = pce_from_news
                lines.append(f"- 核心PCE指数：{pce_from_news['value']:.2f}%（新闻文本提取，数据期 {pce_from_news['date']}）")
                print(f"   ✅ 核心PCE指数: 新闻文本提取成功")
            else:
                # 备用 3: Google News 提取
                result = _fetch_macro_from_google_news("核心PCE指数")
                if result:
                    data["核心PCE指数"] = result
                    lines.append(f"- 核心PCE指数：{result['value']:.2f}{result.get('unit', '%')}（Google News 提取，数据期 {result['date']}）")
                    print(f"   ✅ 核心PCE指数: Google News 提取成功")
                else:
                    print(f"   ❌ 核心PCE指数: 所有备用源均失败")

    # ===== 4. 联邦基金利率：Yahoo ^IRX → New York Fed =====
    if "13周国债" not in data:
        try:
            ny_url = ("https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate="
                      + (datetime.datetime.now()-datetime.timedelta(days=10)).strftime('%Y-%m-%d')
                      + "&endDate=" + datetime.datetime.now().strftime('%Y-%m-%d'))
            resp = get_robust_session().get(ny_url, timeout=5)
            resp.raise_for_status()
            obj = resp.json()
            rows = obj.get("refRates", obj.get("rates", []))
            rows = [r for r in rows if str(r.get("type", "")).lower() in {"effr", "effective federal funds rate", ""}]
            if rows:
                r = rows[-1]
                val = r.get("percentRate", r.get("effectiveRate", r.get("rate")))
                dt = r.get("effectiveDate", r.get("date"))
                if val is not None:
                    data["联邦基金有效利率"] = {"value": float(val), "date": str(dt), "source": "New York Fed"}
                    lines.append(f"- 联邦基金有效利率：{float(val):.3f}%（New York Fed，数据期 {dt}）")
                    print(f"   ✅ 联邦基金利率: New York Fed 成功")
        except Exception as e:
            print(f"   ⏭️ New York Fed EFFR 跳过: {e}")

    # ===== 5. Regime 确认行 =====
    cpi_yoy = data.get("CPI指数", {}).get("yoy")
    core_cpi_yoy = data.get("核心CPI指数", {}).get("yoy")
    core_pce_yoy = data.get("核心PCE指数", {}).get("yoy")
    unemployment = data.get("失业率", {}).get("value")
    effr = data.get("13周国债", {}).get("value") or data.get("联邦基金有效利率", {}).get("value")
    ten_y = data.get("10Y国债", {}).get("value")

    if core_pce_yoy is not None:
        lines.append(f"【Regime确认】核心PCE同比={core_pce_yoy:.2f}%")
    if core_cpi_yoy is not None:
        lines.append(f"【Regime确认】核心CPI同比={core_cpi_yoy:.2f}%")
    if cpi_yoy is not None:
        lines.append(f"【Regime确认】CPI同比={cpi_yoy:.2f}%")
    if unemployment is not None:
        lines.append(f"【Regime确认】失业率={unemployment:.1f}%")
    if effr is not None:
        lines.append(f"【Regime确认】有效联邦基金利率={effr:.2f}%")
    if ten_y is not None:
        lines.append(f"【Regime确认】10Y国债收益率={ten_y:.2f}%")

    # ===== 6. Fear & Greed 情绪指标 =====
    fg = _fetch_fear_greed()
    if fg:
        data[fg["indicator"]] = fg
        lines.append(f"- {fg['indicator']}：{fg['value']}（{fg['source']}，{fg['date']}）")
        print(f"   ✅ Fear & Greed: 成功（{fg['value']}）")
    else:
        print("   ⏭️ Fear & Greed: 跳过")

    if not lines:
        return "暂无结构化美国宏观经济数据。", data
    print(f"✅ 美国经济数据抓取完成：{len(data)} 项（多层备用）")
    return "\n".join(lines), data


# ==================== 8.x 美股宏观板块（flag 门控，默认关闭） ====================
# ENABLE_MACRO_PANEL=1 才由 scan 落盘 macro_data.json；失败不阻断 scan。
MACRO_DATA_NAME = "macro_data.json"

# 经济指标中文标签 → 展示名（与 scan 内部 dict key 对应，仅做美化）
_MACRO_INDICATOR_NAMES = {
    "CPI指数": "CPI",
    "核心CPI指数": "核心CPI",
    "失业率": "失业率",
    "核心PCE指数": "核心PCE",
    "10Y国债": "10Y国债",
    "5Y国债": "5Y国债",
    "13周国债": "13周国债",
    "联邦基金有效利率": "联邦基金利率",
    "Fear & Greed": "Fear & Greed",
}

# 已知人物（从讲话标题尽力抽取 person；抽不到置 null）
_KNOWN_SPEAKERS = ("Powell", "Warsh", "Waller", "Bowman", "Trump", "Yellen", "Bessent")


def macro_panel_enabled():
    """宏观板块总开关：默认关闭，周一验证前不激活。"""
    return os.environ.get("ENABLE_MACRO_PANEL") == "1"


def _fmt_pct(v):
    try:
        return f"{float(v):.2f}%"
    except Exception:
        return None


# 通胀类指标（P1 缺陷：CPI 一度显示成 334.98%）。三者上游正常产出「同比百分数」，
# 合理区间 0–15 —— 与 _extract_from_google_news 里的同源护栏（CPI/核心CPI/核心PCE
# 必须 0 <= val <= 15）保持一致。
_INFLATION_LABELS = {"CPI指数", "核心CPI指数", "核心PCE指数"}

# Fear & Greed 等非百分比指标：值已是可读字符串（如 "64 (Greed)"），
# 不走 _fmt_pct 格式化，直接透传。
_PASSTHROUGH_LABELS = {"Fear & Greed"}


def _looks_like_index_level(label, v):
    """通胀类指标的值是否其实是 CPI **指数点位**，而不是同比百分数。

    上游备用链（FRED → BLS API → BLS 网页 → Google News）里只有 BLS API 返回
    指数点位（如 CUUR0000SA0 = 334.98）。一旦同比（yoy）取不到，这个点位就会被
    当成百分数渲染成「334.98%」。这里用区间把它识别出来。
    """
    if label not in _INFLATION_LABELS:
        return False
    try:
        return not (0 <= float(v) <= 15)
    except (TypeError, ValueError):
        return False


def _fmt_index(v):
    """指数点位展示：『指数 334.98』—— 明确标注这不是百分比。"""
    if v is None or v == "":
        return None
    try:
        return f"指数 {float(v):.2f}"
    except (TypeError, ValueError):
        return f"指数 {v}"


def _parse_speakers(key_people_news):
    """把 key_people_news 字符串（RSS 标题拼接）解析为结构化列表。

    单行格式（两条产出路径均为「年龄标签 + 来源」双方括号，
    见 _rss_search_google 与 get_latest_macro_news 的拼接处）：
      - ``[年龄标签][真实来源] MM-DD HH:MM - 正文``
      - ``[真实来源] MM-DD HH:MM - 正文``（无年龄标签，兼容历史/测试数据）
      - 无方括号的原始行（来源未知）
    时间戳可缺失。当第二个方括号只是聚合器「Google News」时，再尝试从正文尾部
    「 - 媒体名」取真实媒体名；取不到则保持原样。

    person/title 尽力抽取，缺则 null；content/time/source/age_tag 尽可能解析。
    """
    if not key_people_news:
        return []
    out = []
    for raw in str(key_people_news).split("\n"):
        raw = raw.strip()
        if not raw:
            continue

        # 1) 逐个剥离前导方括号（生产格式为 [年龄标签][来源]）
        rest = raw
        brackets = []
        while True:
            mb = re.match(r"^\[([^\]]*)\]\s*", rest)
            if not mb:
                break
            brackets.append(mb.group(1).strip())
            rest = rest[mb.end():]

        # 2) 可选时间戳
        ts = None
        mt = re.match(r"^(\d{2}-\d{2}\s+\d{2}:\d{2})\s*", rest)
        if mt:
            ts = mt.group(1)
            rest = rest[mt.end():]

        # 3) 可选 " - " 分隔符（无时间戳时也可能直接是正文）
        content = rest.strip()
        if content.startswith("-"):
            content = content[1:].strip()

        # 4) 判定 age_tag（年龄权重标签）与 source（真实来源）
        age_tag, source = None, None
        if len(brackets) >= 2:
            if _is_age_tag(brackets[0]):
                age_tag = brackets[0]
                source = brackets[1] or None
            else:
                source = brackets[0] or None
                if _is_age_tag(brackets[1]):
                    age_tag = brackets[1]
        elif len(brackets) == 1:
            if _is_age_tag(brackets[0]):
                age_tag = brackets[0]
            else:
                source = brackets[0] or None

        # 5) 尾部「 - 媒体名」兜底：仅当来源只是聚合器「Google News」时。
        #    不加这个限制会把「Fed cuts rates - what it means」之类正文误判成来源。
        if source == "Google News" and " - " in content:
            tail = content.rsplit(" - ", 1)[-1].strip()
            if 2 <= len(tail) <= 50 and not tail.endswith((".", "。", "!", "！", "?", "？")):
                source = tail

        # 6) person 抽取（尽力，缺则 null）
        person = None
        low = content.lower()
        for name in _KNOWN_SPEAKERS:
            if name.lower() in low:
                person = name
                break

        out.append({
            "person": person,
            "title": None,
            "content": content,
            "time": ts,
            "source": source or "未知",
            "age_tag": age_tag,
            "content_cn": None,   # 改动 2：由 _macro_ai_judge 回填中文翻译
            "sentiment": None,
            "rationale": None,
        })
    return out


def _build_macro_payload(economic_structured, key_people_news):
    """构造 economic/speakers 列表（不含 AI 判断）。"""
    economic = []
    for label, item in (economic_structured or {}).items():
        if not isinstance(item, dict):
            continue
        has_yoy = item.get("yoy") is not None
        # 指数点位优先判定：既认源头的 is_index_level 标记（BLS API 兜底路径所打），
        # 也认「通胀类 + 值超出 0–15」这一形态（防其它上游路径漏标）。
        is_index = bool(item.get("is_index_level", False)) or (
            not has_yoy and _looks_like_index_level(label, item.get("value"))
        )
        if is_index:
            # CPI 指数点位不是百分比：展示为「指数 334.98」，绝不加 %。
            value_display = _fmt_index(item.get("value"))
            prev_display = _fmt_index(item.get("prev"))
        elif label in _PASSTHROUGH_LABELS:
            # Fear & Greed 等：value 已是可读字符串，原样透传
            value_display = item.get("value")
            prev_display = item.get("prev")
        else:
            headline = item.get("yoy") if has_yoy else item.get("value")
            # 通胀类（有 yoy）prev 为上一期指数，不展示为百分比 → 置 None；
            # 利率/比率类（无 yoy）prev 为上一期利率，可展示为百分比。
            prev = item.get("prev") if not has_yoy else None
            value_display = _fmt_pct(headline) if headline is not None else None
            prev_display = _fmt_pct(prev) if prev is not None else None
        economic.append({
            "indicator": _MACRO_INDICATOR_NAMES.get(label, label),
            "value": value_display,
            "prev": prev_display,
            "date": item.get("date"),
            "source": item.get("source"),
            "sentiment": None,
            "rationale": None,
        })
    speakers = _parse_speakers(key_people_news)
    return economic, speakers


def _fetch_fear_greed():
    """CNN Fear & Greed Index。返回 economic[] 条目或 None（失败不阻断）。

    rationale 留空（None），由 _macro_ai_judge 统一生成。
    value 为可读字符串（"64 (Greed)"），_build_macro_payload 对
    _PASSTHROUGH_LABELS 中的 label 直接透传，不做百分比格式化。
    """
    try:
        import fear_greed
        data = fear_greed.get()
    except ImportError:
        print("   ⏭️ Fear & Greed: fear_greed 库未安装，跳过")
        return None
    except Exception as e:
        print(f"   ⏭️ Fear & Greed: 抓取失败 {type(e).__name__}: {e}")
        return None
    if not data:
        return None
    try:
        score = data.get("score")
        rating = data.get("rating")
        if score is None or rating is None:
            return None
        r = str(rating).lower()
        if "fear" in r:
            sentiment = "bearish"
        elif "greed" in r:
            sentiment = "bullish"
        else:
            sentiment = "neutral"
        hist = data.get("history") or {}
        prev_1w = hist.get("1w")
        return {
            "indicator": "Fear & Greed",
            "value": f"{int(round(score))} ({rating})",
            "prev": f"{int(round(prev_1w))}" if isinstance(prev_1w, (int, float)) else None,
            "date": datetime.datetime.now().strftime("%Y-%m-%d"),
            "source": "CNN",
            "sentiment": sentiment,
            "rationale": None,
        }
    except Exception as e:
        print(f"   ⏭️ Fear & Greed: 结构解析失败 {e}")
        return None


def _macro_ai_judge(client, economic, speakers):
    """批量 AI 判断利好/利空，并为人物讲话补中文翻译（content_cn）。
    返回补齐 sentiment/rationale/content_cn 后的 (economic, speakers)。
    AI 失败 / 缺 headline（combined 为空）/ 返回结构不符 → 所有字段保持 null（不阻断）。"""
    combined = []
    for e in economic:
        combined.append({"type": "economic", "text": f"{e.get('indicator')}: 值 {e.get('value')}，前值 {e.get('prev')}，来源 {e.get('source')}"})
    for s in speakers:
        combined.append({"type": "speaker", "text": s.get("content")})
    if not combined:
        return economic, speakers
    items_txt = "\n".join(
        f"{i + 1}. [{c['type']}] {c.get('text')}" for i, c in enumerate(combined)
    )
    prompt = (
        "你是美股宏观分析师。判断以下宏观事件对美股整体（大盘）的影响方向。\n"
        "规则：\n"
        "- 经济数据：CPI/PCE/核心通胀高于预期=偏利空（通胀/加息压力），低于预期=偏利好；"
        "失业率上升=偏利空（经济走弱），下降=偏利好；需结合语境（经济强+通胀可控可能利好风险资产）。\n"
        "- 人物讲话：鹰派（暗示加息/维持高利率）=偏利空；鸽派（暗示降息/宽松）=偏利好；中性表述=中性。\n"
        "- 仅基于给定文本判断，不要使用外部知识。\n"
        "返回 JSON 对象，结构：{\"items\": [ ... ]}，items 长度与输入条目数一致、顺序一致，每项：\n"
        '{"sentiment": "bullish|bearish|neutral", "rationale": "≤30字中文简要理由", '
        '"content_cn": "该条的中文翻译"}\n'
        "- content_cn：把 [speaker] 条目的英文原文翻译成简洁、准确的中文；"
        "[economic] 条目该字段留空字符串。\n"
        "只输出 JSON 对象，不要任何解释。\n\n"
        "输入条目：\n" + items_txt
    )
    try:
        txt = _model_stream_text(
            client, model=TARGET_MODEL, max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        obj = _extract_json_object(txt)
        arr = (obj or {}).get("items") if isinstance(obj, dict) else None
        if not isinstance(arr, list) or len(arr) != len(combined):
            raise ValueError(
                f"AI 返回数组长度不符（期望 {len(combined)}，实为 "
                f"{len(arr) if isinstance(arr, list) else '非数组'}）"
            )
        econ_count = len(economic)
        for i, r in enumerate(arr):
            sent = (r or {}).get("sentiment")
            rat = (r or {}).get("rationale")
            if sent not in ("bullish", "bearish", "neutral"):
                sent = None
            if i < econ_count:
                economic[i]["sentiment"] = sent
                economic[i]["rationale"] = (rat if sent else None)
            else:
                sp = speakers[i - econ_count]
                sp["sentiment"] = sent
                sp["rationale"] = (rat if sent else None)
                cn = (r or {}).get("content_cn")
                sp["content_cn"] = (str(cn).strip() or None) if cn else None
    except Exception as e:
        print(f"⚠️ 宏观 AI 判断失败（sentiment 置 null，不阻断）：{type(e).__name__}: {e}")
    return economic, speakers


def write_macro_data(economic_structured, key_people_news, client, output_dir="."):
    """落盘 macro_data.json（前端宏观板块数据源）。

    flag 由调用方（scan main）控制；本函数整体可被外层 try 包裹。
    client 为 None 时跳过 AI 判断（仅落盘经济/讲话原文）。
    返回写入路径或 None。
    """
    economic, speakers = _build_macro_payload(economic_structured, key_people_news)
    if client is not None:
        economic, speakers = _macro_ai_judge(client, economic, speakers)
    payload = {
        "schema_version": "macro.v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "economic": economic,
        "speakers": speakers,
        "error": None,
    }
    path = os.path.join(output_dir, MACRO_DATA_NAME)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"📡 宏观板块数据已落盘：{path}（经济 {len(economic)} 条 / 讲话 {len(speakers)} 条）")
    return path


def _quick_fred(sid):
    """快速单次 FRED 获取，3秒超时，零重试。"""
    try:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
        resp = get_robust_session().get(url, timeout=3)
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.text))
        if 'observation_date' not in df.columns or sid not in df.columns:
            return None
        df['observation_date'] = pd.to_datetime(df['observation_date'], errors='coerce')
        df[sid] = pd.to_numeric(df[sid], errors='coerce')
        df = df.dropna(subset=['observation_date', sid]).sort_values('observation_date')
        if df.empty:
            return None
        last = df.iloc[-1]
        return {
            "value": float(last[sid]),
            "date": last['observation_date'].strftime('%Y-%m-%d'),
            "df": df
        }
    except Exception:
        return None


def _fetch_bls_api(series_id, timeout=10):
    """BLS 公共 API。之前日志证明在此网络环境下可用。"""
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = json.dumps({
        "seriesid": [series_id],
        "startyear": str(datetime.datetime.now().year - 2),
        "endyear": str(datetime.datetime.now().year),
    })
    try:
        resp = get_robust_session().post(url, data=payload, timeout=timeout, headers={"Content-Type": "application/json"})
        resp.raise_for_status()
        obj = resp.json()
        rows = obj.get("Results", {}).get("series", [{}])[0].get("data", [])
        parsed = []
        for row in rows:
            try:
                period = row.get("period", "")
                if period.startswith("M"):
                    dt = pd.Timestamp(f"{row['year']}-{period[1:]}-01")
                else:
                    continue
                parsed.append((dt, float(row["value"])))
            except Exception:
                continue
        if not parsed:
            return None, None, None
        parsed.sort(key=lambda x: x[0])
        dt, val = parsed[-1]
        prev = parsed[-2][1] if len(parsed) >= 2 else None
        return val, prev, dt
    except Exception:
        return None, None, None


def _fetch_bls_series(series_id, timeout=10):
    """与 _fetch_bls_api 同源请求，但返回全部 [(date, value), ...]（升序）。
    用于自算同比；不改 _fetch_bls_api 契约（保留其单期返回）。
    """
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = json.dumps({
        "seriesid": [series_id],
        "startyear": str(datetime.datetime.now().year - 2),
        "endyear": str(datetime.datetime.now().year),
    })
    try:
        resp = get_robust_session().post(
            url, data=payload, timeout=timeout,
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        obj = resp.json()
        rows = obj.get("Results", {}).get("series", [{}])[0].get("data", [])
        parsed = []
        for row in rows:
            period = row.get("period", "")
            if period.startswith("M") and period != "M13":
                try:
                    dt = pd.Timestamp(f"{row['year']}-{period[1:]}-01")
                    parsed.append((dt, float(row["value"])))
                except (ValueError, TypeError):
                    continue
        parsed.sort(key=lambda x: x[0])
        if parsed:
            print(f"   [A'诊断] {series_id}: 解析 {len(parsed)} 期，"
                  f"范围 {parsed[0][0].date()} ~ {parsed[-1][0].date()}")
        else:
            print(f"   [A'诊断] {series_id}: 解析 0 期（rows={len(rows)}）")
        return parsed
    except Exception as e:
        print(f"   [A'诊断] {series_id}: 请求失败 {type(e).__name__}: {e}")
        return []


def _calc_yoy_from_series(parsed, periods_back=12):
    """从升序序列 [(date, value), ...] 算同比（与 FRED 层同款算法）。

    关键：必须匹配**同一个日历月**（latest 往前 periods_back 个月），不能用
    ``parsed[-13]`` 假设月度连续 —— BLS 序列可能缺月（如政府停摆导致某月
    未发布），按位置回退会拿到 11 个月前的基数，把 3.7% 算成 4.0%。

    不依赖 pandas：date/datetime/Timestamp 都有 year/month 属性。
    数据不足 / 找不到同月基数 / 基数非正 → None（fail-safe）。
    """
    if not parsed:
        return None
    parsed = sorted(parsed, key=lambda x: x[0])
    latest_dt, latest = parsed[-1]
    latest_year = getattr(latest_dt, "year", None)
    latest_month = getattr(latest_dt, "month", None)
    if not latest_year or not latest_month:
        return None
    total_months = latest_year * 12 + (latest_month - 1) - periods_back
    target_year, target_month = total_months // 12, total_months % 12 + 1
    for dt, val in reversed(parsed[:-1]):
        if getattr(dt, "year", None) == target_year and getattr(dt, "month", None) == target_month:
            return (latest / val - 1) * 100 if val > 0 else None
    return None


def _fetch_bls_yoy_from_web(label):
    """从 BLS CPI 首页爬取最新同比数据。"""
    try:
        session = get_robust_session()
        resp = session.get("https://www.bls.gov/cpi/", timeout=8)
        resp.raise_for_status()
        text = resp.text
        if label == "CPI指数":
            pats = [
                r"(?:over|for) the (?:last|past) 12 months[^.]{0,200}?([0-9]+(?:\.[0-9]+)?)\s*percent",
                r"([0-9]+(?:\.[0-9]+)?)\s*percent[^.]{0,120}?(?:over|for) the (?:last|past) 12 months",
            ]
        elif label == "核心CPI指数":
            pats = [
                r"(?:all items )?less food and energy[^.]{0,200}?([0-9]+(?:\.[0-9]+)?)\s*percent",
                r"([0-9]+(?:\.[0-9]+)?)\s*percent[^.]{0,120}?less food and energy",
            ]
        else:
            return None
        for pat in pats:
            m = re.search(pat, text, re.S | re.I)
            if m:
                v = float(m.group(1))
                if 0 <= v <= 15:
                    return v
    except Exception:
        pass
    return None


def _fetch_bls_webpage(label):
    """从 BLS 网页爬取 CPI/失业率数据。"""
    try:
        session = get_robust_session()
        if label == "CPI指数":
            resp = session.get("https://www.bls.gov/cpi/", timeout=8)
            resp.raise_for_status()
            text = resp.text
            # 提取 All items 12-month percent change
            m = re.search(r"All items.*?([\\d.]+)%", text)
            if m:
                yoy = float(m.group(1))
                # 尝试提取日期
                dm = re.search(r"(\w+ \d{4})", text)
                date_str = dm.group(1) if dm else "未知"
                return {"value": yoy, "yoy": yoy, "date": date_str, "source": "BLS 网页"}
        elif label == "核心CPI指数":
            resp = session.get("https://www.bls.gov/cpi/", timeout=8)
            resp.raise_for_status()
            text = resp.text
            m = re.search(r"less food and energy.*?up ([\\d.]+) percent", text, re.S|re.I)
            if m:
                yoy = float(m.group(1))
                dm = re.search(r"(\w+ \d{4})", text)
                date_str = dm.group(1) if dm else "未知"
                return {"value": yoy, "yoy": yoy, "date": date_str, "source": "BLS 网页"}
        elif label == "失业率":
            resp = session.get("https://www.bls.gov/web/empsit/cpseea01.htm", timeout=8)
            resp.raise_for_status()
            text = resp.text
            # 失业率通常在表格中
            m = re.search(r"Unemployment rate.*?([\\d.]+)", text, re.S|re.I)
            if m:
                val = float(m.group(1))
                dm = re.search(r"(\w+ \d{4})", text)
                date_str = dm.group(1) if dm else "未知"
                return {"value": val, "date": date_str, "source": "BLS 网页"}
            # 备用：从 BLS 首页 Latest Numbers 提取
            resp = session.get("https://www.bls.gov/", timeout=8)
            text = resp.text
            m = re.search(r"Unemployment Rate:\\s*([\\d.]+)%", text)
            if m:
                val = float(m.group(1))
                return {"value": val, "date": "最新", "source": "BLS 首页"}
    except Exception:
        pass
    return None


def _extract_pce_from_news(news_text):
    """从已抓取的新闻文本中提取核心PCE数据。"""
    if not news_text:
        return None
    patterns = [
        r"core\s*PCE.*?([\d.]+)\s*%",
        r"PCE\s*price\s*index.*?([\d.]+)\s*%",
        r"personal\s*consumption\s*expenditures.*?([\d.]+)\s*%",
        r"core\s*personal\s*consumption.*?([\d.]+)\s*%",
        r"excluding\s*food\s*and\s*energy.*?([\d.]+)\s*%",
    ]
    for pattern in patterns:
        m = re.search(pattern, news_text, re.I)
        if m:
            val = float(m.group(1))
            if 0 <= val <= 15:  # 合理性检查
                return {"value": val, "date": "最新", "source": "新闻文本提取", "unit": "%"}
    return None


def _fetch_macro_from_google_news(label):
    """从 Google News 搜索提取最新宏观经济数据数值。"""
    queries = {
        "CPI指数": "US CPI inflation rate latest 2026",
        "核心CPI指数": "US core CPI inflation rate latest 2026",
        "核心PCE指数": "US core PCE inflation rate latest 2026",
        "失业率": "US unemployment rate latest 2026",
    }
    query = queries.get(label)
    if not query:
        return None
    try:
        session = get_robust_session()
        q = requests.utils.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        resp = session.get(url, timeout=8)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        # 遍历前 10 条新闻，尝试提取数值
        patterns = {
            "CPI指数": [
                r"CPI.*?([\\d.]+)\\s*%",
                r"inflation.*?([\\d.]+)\\s*%",
                r"consumer price.*?([\\d.]+)\\s*%",
            ],
            "核心CPI指数": [
                r"core CPI.*?([\\d.]+)\\s*%",
                r"core inflation.*?([\\d.]+)\\s*%",
                r"excluding food and energy.*?([\\d.]+)\\s*%",
            ],
            "核心PCE指数": [
                r"core PCE.*?([\\d.]+)\\s*%",
                r"PCE.*?([\\d.]+)\\s*%",
            ],
            "失业率": [
                r"unemployment rate.*?([\\d.]+)\\s*%",
                r"jobless rate.*?([\\d.]+)\\s*%",
                r"unemployment.*?([\\d.]+)\\s*%",
            ],
        }
        for item in root.findall(".//item")[:10]:
            title = item.findtext("title", default="").strip()
            desc = item.findtext("description", default="").strip()
            combined = f"{title} {desc}".lower()
            for pattern in patterns.get(label, []):
                m = re.search(pattern, combined, re.I)
                if m:
                    val = float(m.group(1))
                    # 合理性检查
                    if label == "失业率" and not (2 <= val <= 15):
                        continue
                    if label in {"CPI指数", "核心CPI指数", "核心PCE指数"} and not (0 <= val <= 15):
                        continue
                    pub = item.findtext("pubDate", default="")
                    dt = _parse_rss_date(pub)
                    date_str = dt.strftime("%Y-%m-%d") if dt else "未知"
                    return {
                        "value": val,
                        "date": date_str,
                        "source": "Google News 提取",
                        "unit": "%",
                        "raw_title": title,
                    }
    except Exception:
        pass
    return None


    """统一使用 stream，规避长请求的 SDK 超时限制。"""
    out = []
    with client.messages.stream(**kwargs) as stream:
        for text in stream.text_stream:
            out.append(text)
    return "".join(out).strip()


def _model_text(response):
    """兼容新版 Claude 的 TextBlock / ThinkingBlock 返回结构。"""
    parts = []
    for block in getattr(response, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(str(text))
    return "\n".join(parts).strip()


def _model_stream_text(client, **kwargs):
    """统一使用 stream，规避长请求的 SDK 超时限制。"""
    out = []
    with client.messages.stream(**kwargs) as stream:
        for text in stream.text_stream:
            out.append(text)
    return "".join(out).strip()


# ==================== 6.7 事件证据汇总 ====================
def build_event_evidence_text(key_people_text, economic_text, macro_market_text):
    """将人物讲话、结构化经济数据、市场价格放入同一证据层，供 Regime Gate 与 AI 共用。"""
    return (
        "【重要人物/政策讲话】\n" + str(key_people_text or "暂无") +
        "\n\n【结构化美国经济数据】\n" + str(economic_text or "暂无") +
        "\n\n【市场价格确认】\n" + str(macro_market_text or "暂无")
    )

# ==================== 7. Regime Gate ====================
def build_event_regime_gate(macro_news_text, macro_market_text, sector_text, key_people_text="", economic_text=""):
    text = f"{macro_news_text}\n{macro_market_text}\n{sector_text}\n{key_people_text}\n{economic_text}".lower()
    gate = {
        "version": REGIME_GATE_VERSION,
        "market_regime": "NEUTRAL",
        "confidence": "low",
        "hard_avoid_sectors": [],
        "watch_sectors": [],
        "buy_dip_sectors": [],
        "reasons": [],
        "event_flags": [],
    }

    hawkish_terms = [
        "kevin warsh", "warsh", "jerome powell", "powell", "waller", "bowman",
        "hawkish", "higher for longer", "rate hike", "rate hikes", "higher rates",
        "inflation remains", "tariff inflation", "加息", "偏鹰", "高利率", "通胀仍高",
    ]
    dovish_terms = [
        "rate cut", "rate cuts", "easing", "lower rates", "dovish", "disinflation",
        "降息", "偏鸽", "货币宽松", "通胀回落",
    ]
    hawkish = any(x in text for x in hawkish_terms)
    dovish = any(x in text for x in dovish_terms)

    def num(pattern):
        m = re.search(pattern, text, re.I)
        if not m:
            return None
        try:
            return float(m.group(1))
        except Exception:
            return None

    pce = num(r"(?:core[\s]*pce|核心pce|pce)[^0-9]{0,30}([0-9]+(?:\.[0-9]+)?)[\s]*%?")
    cpi = num(r"(?:cpi|消费者价格)[^0-9]{0,30}([0-9]+(?:\.[0-9]+)?)[\s]*%?")
    ten = num(r"(?:10y|10-year|10年|10年期)[^0-9+-]{0,30}([0-9]+(?:\.[0-9]+)?)")
    vix = num(r"(?:vix)[^0-9]{0,15}([0-9]+(?:\.[0-9]+)?)")

    hawkish_confirmed = hawkish and (pce is not None or cpi is not None or ten is not None)
    if hawkish_confirmed:
        gate["market_regime"] = "HAWKISH_REPRICING"
        gate["confidence"] = "high"
        gate["event_flags"].append("Fed高等级鹰派事件")
        gate["reasons"].append("高等级政策事件与通胀/利率信息同向")
    elif hawkish:
        gate["market_regime"] = "HAWKISH_WATCH"
        gate["confidence"] = "medium"
        gate["event_flags"].append("Fed鹰派事件待价格确认")
    elif dovish:
        gate["market_regime"] = "DOVISH_WATCH"
        gate["confidence"] = "medium"
        gate["event_flags"].append("Fed鸽派事件")

    if ten is not None and ten >= 4.50 and hawkish_confirmed:
        gate["watch_sectors"] += ["Technology", "Communication"]
        gate["reasons"].append(f"10Y={ten:.2f}偏高，成长估值压力增强")

    if vix is not None and vix >= 25:
        gate["reasons"].append(f"VIX={vix:.1f}，风险偏好偏弱")

    sector_to_us = {
        "SOXX":["Technology"], "SMH":["Technology"], "XLK":["Technology"], "ARKK":["Technology","Communication"],
        "XLB":["Materials"], "XLE":["Energy"], "XLI":["Industrials"], "XLF":["Financials"],
        "XLV":["Healthcare"], "XLY":["Consumer Discretionary"],
    }
    negative = set()
    for line in str(sector_text or "").splitlines():
        m = re.search(r"(?:📉|📈)[\s]*([A-Z]+)[\s]*:[\s]*([+-]?[0-9]+(?:\.[0-9]+)?)%", line)
        if not m:
            continue
        etf, pct = m.group(1), float(m.group(2))
        if pct <= -1.5:
            negative.update(sector_to_us.get(etf, []))

    if hawkish_confirmed:
        # 这里不是永久黑名单：只在当前事件+当前行业价格同时确认时硬回避
        for sector in ["Technology", "Communication", "Materials"]:
            if sector in negative:
                gate["hard_avoid_sectors"].append(sector)

    for sector in negative:
        if sector not in gate["hard_avoid_sectors"]:
            gate["buy_dip_sectors"].append(sector)

    # 若材料/贵金属当前下跌且鹰派高等级确认，Materials 直接进入当前日硬回避
    if hawkish_confirmed and "Materials" in negative and "Materials" not in gate["hard_avoid_sectors"]:
        gate["hard_avoid_sectors"].append("Materials")
        gate["reasons"].append("鹰派重定价+材料ETF当前走弱，禁止把商品单日上涨当作主线确认")

    for key in ("hard_avoid_sectors","watch_sectors","buy_dip_sectors"):
        gate[key] = list(dict.fromkeys(gate[key]))
    return gate


def format_event_regime_gate(gate):
    return (
        "════════════════════════════════════════\n"
        "【🚦 事件驱动 Regime Gate】\n"
        f"状态={gate.get('market_regime')} | 置信度={gate.get('confidence')}\n"
        f"硬回避={', '.join(gate.get('hard_avoid_sectors', [])) or '无'}\n"
        f"观察={', '.join(gate.get('watch_sectors', [])) or '无'}\n"
        f"BUY_DIP={', '.join(gate.get('buy_dip_sectors', [])) or '无'}\n"
        f"事件={', '.join(gate.get('event_flags', [])) or '无'}\n"
        f"原因={'; '.join(gate.get('reasons', [])) or '无'}\n"
        "历史低胜率规则不形成永久黑名单；硬回避必须依赖当前事件/宏观+当前行业价格确认。\n"
        "════════════════════════════════════════"
    )

# ==================== 8. 美股板块表现 ====================
def get_us_sector_performance():
    print("🇺🇸 [板块数据] 正在抓取美股核心行业 ETF 最新表现...")
    sector_map = {
        "SOXX":"半导体", "SMH":"半导体", "XLK":"科技", "ARKK":"创新科技",
        "XLF":"金融", "XLE":"能源", "XLV":"医疗", "XLY":"非必需消费",
        "XLI":"工业", "XLB":"材料",
    }
    results = []
    for ticker, desc in sector_map.items():
        try:
            df = yf.download(ticker, period="5d", progress=False, auto_adjust=True, threads=False)
            if df is None or df.empty:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if len(df) < 2:
                continue
            c = _yf_scalar(df["Close"].iloc[-1])
            p = _yf_scalar(df["Close"].iloc[-2])
            if c is None or p in (None,0):
                continue
            pct = (c-p)/p*100
            sign = "📈" if pct > 0 else "📉"
            results.append(f"{sign} {ticker}: {pct:+.2f}% — {desc}")
        except Exception as e:
            print(f"⚠️ {ticker} 板块抓取失败: {e}")
    return "\n".join(results) if results else "暂无板块数据"

# ==================== 9. 新闻驱动市场信号 ====================
def _extract_json_object(text):
    """从 Claude 输出中提取第一个完整 JSON 对象，容忍 ```json、前后解释和字符串内花括号。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    start = raw.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = raw[start:i+1]
                try:
                    return json.loads(candidate)
                except Exception:
                    return None
    return None


def analyze_market_signals(combined_news_text, client):
    if not combined_news_text or len(combined_news_text.strip()) < 50:
        return {"signals": []}
    prompt = f"""
你是顶级跨资产策略研究员。请识别新闻背后的真实结构性信号，区分 AVOID、BUY_DIP、POSITIVE_CATALYST、ROTATION、CONTRARIAN。
不要因为短期价格下跌就自动认定基本面受损；也不要因为商品短期上涨就自动认定产业链利多。

【过去36小时新闻】
{combined_news_text[:10000]}

仅输出 JSON：
{{
  "signals": [
    {{
      "type":"AVOID|BUY_DIP|POSITIVE_CATALYST|ROTATION|CONTRARIAN",
      "sector":"英文板块",
      "sector_cn":"中文板块",
      "affected_subsectors":[],
      "unaffected_subsectors":[],
      "surface_news":"",
      "real_signal":"",
      "transmission_chain":"",
      "reasoning":"",
      "actionable":"",
      "confidence":"high|medium|low",
      "duration_days":1
    }}
  ]
}}
"""
    try:
        text = _model_stream_text(client, model=TARGET_MODEL, max_tokens=12000, messages=[{"role":"user","content":prompt}])
        data = _extract_json_object(text)
        if not isinstance(data, dict):
            print("⚠️ [市场信号] AI 返回不是有效 JSON，安全降级为空信号")
            return {"signals": []}
        signals = data.get("signals", [])
        print(f"📡 [市场信号] 识别到 {len(signals)} 个跨市场信号")
        return {"signals": signals}
    except Exception as e:
        print(f"⚠️ [市场信号] 调用失败：{e}")
        return {"signals": []}


def build_market_signal_text(analysis_result):
    signals = (analysis_result or {}).get("signals", [])
    if not signals:
        return ["【跨市场信号分析】暂无结构性信号", []]
    grouped = {}
    for s in signals:
        grouped.setdefault(s.get("type","AVOID"), []).append(s)
    sections = []
    avoid_keywords = []
    if "AVOID" in grouped:
        lines = []
        for s in grouped["AVOID"]:
            avoid_keywords += [s.get("sector",""), s.get("sector_cn","")] + s.get("affected_subsectors",[])
            lines.append(
                f"🔴 {s.get('sector_cn','')}({s.get('sector','')}) | {s.get('real_signal','')} | 传导: {s.get('transmission_chain','')} | 持续{s.get('duration_days','?')}天"
            )
        sections.append("【今日回避（AVOID）】\n" + "\n".join(lines))
    if "BUY_DIP" in grouped:
        lines = []
        for s in grouped["BUY_DIP"]:
            lines.append(f"💚 {s.get('sector_cn','')}({s.get('sector','')}) | 错杀逻辑: {s.get('real_signal','')} | 建议: {s.get('actionable','')}")
        sections.append("【逢低买入（BUY_DIP）】\n" + "\n".join(lines))
    for typ, title in [("POSITIVE_CATALYST","【正向催化】"),("ROTATION","【资金轮动】"),("CONTRARIAN","【反向机会】")]:
        if typ in grouped:
            sections.append(title + "\n" + "\n".join(f"• {s.get('sector_cn','')}：{s.get('real_signal','')} → {s.get('actionable','')}" for s in grouped[typ]))
    return ["【跨市场信号分析】\n\n" + "\n\n".join(sections), list(dict.fromkeys([x for x in avoid_keywords if x]))]

# ==================== 10. 进化规则：条件化，不永久封板 ====================
def load_conditional_evolved_rules():
    """只注入最新且数量受控的历史规则，避免多年 prompt 补丁叠加冲突。"""
    path = "strategy_evolution.json"
    if not os.path.exists(path):
        path = "evolved_rules.json"
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data if isinstance(data, list) else []
        if not entries and isinstance(data, dict):
            rules = data.get("active_rules", [])
            entries = [{"applied_rules": rules}]
        rules = []
        for entry in reversed(entries):
            for rule in entry.get("applied_rules", []) if isinstance(entry, dict) else []:
                if rule and rule.get("description"):
                    rules.append(rule)
                if len(rules) >= int(LIMIT_PARAMS.get("evolution_recent_rules", 4)):
                    break
            if len(rules) >= int(LIMIT_PARAMS.get("evolution_recent_rules", 4)):
                break
        lines = [
            "【📈 最近有效绩效规则】",
            "只使用最近少量规则；历史规则不是永久黑名单。当前数据、当前技术与市场环境优先。",
        ]
        for r in reversed(rules):
            lines.append(f"- {r.get('type','')}: {r.get('description','')} | 证据: {r.get('evidence','')} | 执行: {r.get('prompt_patch','')}")
        return "\n".join(lines)
    except Exception as e:
        print(f"⚠️ 进化规则读取失败: {e}")
        return ""


def load_evolved_rules():
    return load_conditional_evolved_rules()

# ==================== 11. 昨日止损联动警告 ====================
def _stop_statuses():
    return {
        "Stop_Loss_Hit", "Dropped", "Period_Matured", "Forced_Exit",
        "移动止损清仓", "止损触发清仓", "已超期归档", "周期到期清仓", "突发清仓暂停"
    }


def get_stop_loss_hit_warning():
    """最近一次真正完成止损/清仓的确定性提醒；不要依赖 Tag。"""
    path = "trade_history.csv"
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return ""
    try:
        df = pd.read_csv(path, keep_default_na=False, dtype=str)
        status = df.get("Status", pd.Series("", index=df.index)).astype(str).str.strip()
        risk = df.get("Review_Risk_Status", pd.Series("", index=df.index)).astype(str).str.strip()
        hits = df[status.isin(_stop_statuses()) | risk.eq("STOP_TRIGGERED")].copy()
        if hits.empty:
            return ""
        hits["_d"] = pd.to_datetime(hits.get("Review_Risk_Date", ""), errors="coerce").fillna(
            pd.to_datetime(hits.get("Exit_Date", ""), errors="coerce")
        )
        hits = hits.sort_values("_d", ascending=False).head(5)
        details = [
            f"{r.get('Name', r.get('Ticker',''))}({r.get('Ticker','')}) @{r.get('Exit_Date', r.get('Review_Risk_Date','未知'))}"
            for _, r in hits.iterrows()
        ]
        return "⚠️ 最近止损/清仓联动警告：这些标的最近触发真实退出，今日不得重新推荐：" + ", ".join(details)
    except Exception as e:
        print(f"⚠️ 最近止损警告读取失败: {e}")
        return ""

# ==================== 12. 盘前持仓审查 ====================

def get_review_risk_linkage_warning():
    """读取最近一次 Review；已退出记录同样具有下一次 Scan 的硬禁入效力。"""
    path = "trade_history.csv"
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return "", set(), set()
    try:
        df = pd.read_csv(path, keep_default_na=False, dtype=str)
    except Exception as e:
        print(f"⚠️ 读取 Review 风控联动失败: {e}")
        return "", set(), set()
    required = {"Ticker", "Status", "Review_Risk_Status", "Review_Risk_Date"}
    if not required.issubset(df.columns):
        return "", set(), set()

    status = df["Status"].astype(str).str.strip()
    risk = df["Review_Risk_Status"].astype(str).str.strip()
    risk_date = pd.to_datetime(df["Review_Risk_Date"], errors="coerce")
    exit_date = pd.to_datetime(df.get("Exit_Date", ""), format="mixed", errors="coerce")
    effective = risk_date.copy()
    fallback = effective.isna() & status.isin(_stop_statuses())
    effective.loc[fallback] = exit_date.loc[fallback]

    today = pd.Timestamp(today_us_str())
    valid_mask = effective.notna() & (effective < today)
    valid = df.loc[valid_mask].copy()
    if valid.empty:
        return "", set(), set()
    valid["_effective_risk_date"] = effective.loc[valid.index]
    latest = valid["_effective_risk_date"].dt.normalize().max()
    valid = valid[valid["_effective_risk_date"].dt.normalize().eq(latest)].copy()
    valid["_risk_rank"] = risk.loc[valid.index].map({"STOP_TRIGGERED": 3, "STOP_NEAR": 2}).fillna(0)
    valid.loc[
        (valid["_risk_rank"] == 0) & valid["Status"].astype(str).str.strip().isin(_stop_statuses()),
        "_risk_rank"
    ] = 3

    triggered, near, lines = set(), set(), []
    if "Date" in valid.columns:
        valid["_row_date"] = pd.to_datetime(valid["Date"], errors="coerce")
    else:
        valid["_row_date"] = pd.NaT
    for ticker, group in valid.groupby("Ticker", sort=False):
        group = group.sort_values(["_risk_rank", "_effective_risk_date", "_row_date"], na_position="first")
        row = group.iloc[-1]
        t = str(ticker).strip().upper()
        name = str(row.get("Name", t)).strip()
        st = str(row.get("Review_Risk_Status", "")).strip()
        status_now = str(row.get("Status", "")).strip()
        note = str(row.get("Review_Risk_Note", "")).strip()
        if st == "STOP_TRIGGERED" or (not st and status_now in _stop_statuses()):
            triggered.add(t)
            lines.append(f"🚨 {name} ({t})：最近一次 Review 已确认退出，今日禁止重新推荐。{note}")
        elif st == "STOP_NEAR":
            near.add(t)
            lines.append(f"⚠️ {name} ({t})：最近一次 Review 判定 STOP_NEAR，今日强提醒并降权。{note}")

    if not lines:
        return "", triggered, near
    return f"【最近一次 Review 风控联动｜{latest.strftime('%Y-%m-%d')}】\n" + "\n".join(lines), triggered, near

def build_review_risk_banner_html(review_risk_text, review_triggered, review_near):
    """确定性生成 Scan 邮件中的 Review→Scan 风控提醒，不能被 AI 输出覆盖或省略。"""
    if not review_risk_text and not review_triggered and not review_near:
        return ''
    rows=[]
    if review_risk_text:
        for line in review_risk_text.splitlines():
            if line.startswith('【'):
                continue
            if 'STOP_TRIGGERED' in line:
                rows.append(f'<div style="margin:8px 0;padding:10px 12px;background:#ffebee;border-left:5px solid #c62828;border-radius:5px;"><b style="color:#b71c1c;">{line}</b></div>')
            elif 'STOP_NEAR' in line:
                rows.append(f'<div style="margin:8px 0;padding:10px 12px;background:#fff8e1;border-left:5px solid #ef6c00;border-radius:5px;"><b style="color:#e65100;">{line}</b></div>')
    title='🚨 昨日 Review → 今日 Scan 风控提醒'
    summary=(f'硬禁入 {len(review_triggered)} 只｜强提醒 {len(review_near)} 只｜'
             '硬禁入标的不会进入今日 Top1-5；STOP_NEAR 标的继续参与数据分析，但必须降权。')
    return f'<div class="review-risk-banner"><h2>{title}</h2><p>{summary}</p>{"".join(rows)}</div>'

# ---- 封锁分级（2026-10-19）：只封锁风险类退出，盈利/正常退出按时解锁 ----
_BLOCK_FOREVER = {"Dropped"}
_BLOCK_RISK = {"Stop_Loss_Hit"}
_COOL_RISK_DAYS = 28       # 止损冷却 ≈20 交易日
_COOL_DROP_DAYS = 90       # 事件风险冷却 90 自然日


def build_hard_blocked(trade_df, today):
    """按 Status 分类 + 冷却期构造封锁集合。

    返回 (blocked_set, stats_dict)。stats 用于 P3 观测日志。
    规则：
      STOP_NEAR                        -> 封锁（当前状态）
      STOP_TRIGGERED / Stop_Loss_Hit   -> 冷却 _COOL_RISK_DAYS 天
      Dropped                          -> 冷却 _COOL_DROP_DAYS 天
      Status 空但有 Exit_Date          -> 封锁 + DATA_INCONSISTENT
      Trailing_Profit_Take / Period_Matured / Observation_Closed -> 不封锁
    """
    blocked, stats = set(), {}
    if trade_df is None or len(trade_df) == 0:
        return blocked, stats
    d = trade_df.copy()
    d["_dt"] = pd.to_datetime(d.get("Date"), errors="coerce", format="mixed")
    d["_exit"] = pd.to_datetime(d.get("Exit_Date"), errors="coerce", format="mixed")
    today_dt = pd.to_datetime(today, errors="coerce")
    for _, r in d.sort_values("_dt").groupby("Ticker").tail(1).iterrows():
        tk = str(r.get("Ticker", "")).upper().strip()
        st = str(r.get("Status", "")).strip()
        rs = str(r.get("Review_Risk_Status", "")).strip()
        if not tk:
            continue
        reason = None
        if rs == "STOP_NEAR":
            reason = "STOP_NEAR"
        elif rs == "STOP_TRIGGERED" or st in _BLOCK_RISK:
            ref = r["_exit"] if pd.notna(r["_exit"]) else r["_dt"]
            if pd.notna(ref) and pd.notna(today_dt) and (today_dt - ref).days <= _COOL_RISK_DAYS:
                reason = "STOP_RECENT"
        elif st in _BLOCK_FOREVER:
            ref = r["_exit"] if pd.notna(r["_exit"]) else r["_dt"]
            if pd.notna(ref) and pd.notna(today_dt) and (today_dt - ref).days <= _COOL_DROP_DAYS:
                reason = "DROPPED_RECENT"
        elif st == "" and pd.notna(r["_exit"]):
            reason = "DATA_INCONSISTENT"
        if reason:
            blocked.add(tk)
            stats[reason] = stats.get(reason, 0) + 1
    return blocked, stats


def pre_scan_portfolio_review(macro_news_text, macro_market_text):
    path = "trade_history.csv"
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return set(), {}, {}
    try:
        df = pd.read_csv(path, keep_default_na=False)
    except Exception as e:
        print(f"⚠️ 读取 trade_history.csv 失败: {e}")
        return set(), {}, {}

    for col in ["Exit_Date","Exit_Price","Status","Price"]:
        if col not in df.columns:
            df[col] = "Active" if col == "Status" else ("" if col != "Price" else 0)

    # pandas 2.x 可能将混合列推断为 StringDtype；后续风控需要向 Exit_Price 写入数值，
    # 因此这里显式使用 object，避免“Invalid value ... for dtype 'str'”崩溃。
    df["Exit_Date"] = df["Exit_Date"].astype(object)
    df["Exit_Price"] = df["Exit_Price"].astype(object)
    df["Status"] = df["Status"].astype(object)
    df["Price"] = pd.to_numeric(df["Price"], errors="coerce").fillna(0.0).astype(object)

    active = df[df["Status"].astype(str).str.strip() == "Active"].copy()
    if active.empty:
        return set(), {}, {}

    active_tickers = active["Ticker"].astype(str).unique().tolist()
    prices = {}
    for t in active_tickers:
        try:
            info = yf.Ticker(t).fast_info
            p = info.get("last_price") or info.get("lastPrice")
            if p and float(p) > 0:
                prices[t] = round(float(p),2)
        except Exception:
            pass
    missing = [t for t in active_tickers if t not in prices]
    if missing:
        try:
            batch = yf.download(missing, period="2d", progress=False, auto_adjust=True, threads=True)
            for t in missing:
                try:
                    val = batch["Close"][t].iloc[-1] if len(missing) > 1 else batch["Close"].iloc[-1]
                    val = _yf_scalar(val)
                    if val:
                        prices[t] = round(val,2)
                except Exception:
                    pass
        except Exception:
            pass
    for t in active_tickers:
        if t not in prices:
            rr = active[active["Ticker"] == t].iloc[-1]
            prices[t] = _yf_scalar(rr.get("Price",0)) or 0

    position_lines = []
    for _, r in active.iterrows():
        t = r["Ticker"]
        news = get_stock_news(t, 4)
        position_lines.append(f"- {r.get('Name',t)}({t}) | 买入${r.get('Price','N/A')} | 现价${prices.get(t,0)} | 新闻: {' | '.join(news) if news else '无'}")

    client = ClawSocketClient(api_key=os.environ["CLAWSOCKET_API_KEY"], base_url=os.environ["CLAWSOCKET_BASE_URL"])
    prompt = f"""
你是美股宏观风控总监。判断当前活跃持仓是否存在真正的突发利空/逻辑证伪。
不要因为过去止损、过去低胜率就建议未来永久退出；只处理当前真实事件风险。

宏观：\n{macro_news_text[:6000]}\n\n市场：\n{macro_market_text}\n\n持仓：\n{'\n'.join(position_lines)}\n
仅输出：{{"decision":{{"TICKER":"Dropped|Active"}},"reason":"150字以内"}}
"""
    decisions = {}
    reason = ""
    try:
        txt = _model_stream_text(client, model=TARGET_MODEL, max_tokens=3000, messages=[{"role":"user","content":prompt}])
        obj = _extract_json_object(txt)
        if not isinstance(obj, dict):
            raise ValueError("Claude 风控返回不是有效 JSON")
        decisions = obj.get("decision", {})
        reason = obj.get("reason", "")
    except Exception as e:
        print(f"⚠️ 持仓风控 AI 失败: {e}")

    dropped = {}
    restricted = set(active_tickers)
    changed = False
    for idx, row in df.iterrows():
        t = row.get("Ticker")
        if row.get("Status") == "Active" and decisions.get(t) == "Dropped":
            df.at[idx,"Status"] = "Dropped"
            df.at[idx,"Exit_Date"] = today_us_str()
            exit_price = prices.get(t, row.get("Price", 0))
            try:
                exit_price = float(exit_price)
            except (TypeError, ValueError):
                exit_price = 0.0
            df.at[idx,"Exit_Price"] = exit_price
            dropped[t] = {"name":row.get("Name",t),"reason":reason or "当前事件风险"}
            changed = True
    if changed:
        df.to_csv(path, index=False, encoding="utf-8")
        print(f"🚨 持仓风控：Dropped {len(dropped)} 只")
    else:
        print("✅ 活跃持仓通过盘前风控")
    return restricted, dropped, prices



def build_programmatic_fallback_report(pool_data, error_text):
    """AI不可用时仍输出可用的程序化报告，避免整封邮件只剩“API失败”。"""
    eligible = [x for x in pool_data if x.get("Gate_Status") == "PASS_PRE_AI"]
    eligible.sort(key=lambda x: (float(x.get("Quant_Score", 0) or 0), int(x.get("技术确认数", 0) or 0)), reverse=True)
    core_n = int(LIMIT_PARAMS.get("max_core", 5))
    obs_n = int(LIMIT_PARAMS.get("max_observation", 7))
    core = [x for x in eligible if float(x.get("Quant_Score",0) or 0) >= float(SCORING_PARAMS.get("core_min_score",65))][:core_n]
    used = {x.get("Ticker") for x in core}
    obs = [x for x in eligible if x.get("Ticker") not in used and float(x.get("Quant_Score",0) or 0) >= float(SCORING_PARAMS.get("observation_min_score",58))][:obs_n]

    def card(rank, x):
        return f'''<div class="top-card core-card">
<div class="top-title">{rank}. {html.escape(str(x.get("Name","")))} ({html.escape(str(x.get("Ticker","")))}) | RSI:{html.escape(str(x.get("RSI","N/A")))} | 乖离率:{html.escape(str(x.get("乖离率(%)","N/A")))}%</div>
<p><span class="highlight-label bg-red">🔗 产业链逻辑:</span>AI暂不可用，以下为程序化候选，不使用AI补全。</p>
<p><span class="highlight-label bg-blue">📈 技术确认:</span>{html.escape("、".join(map(str,x.get("技术确认信号",[]) or [])))} | 共{x.get("技术确认数",0)}项</p>
<p><span class="highlight-label bg-teal">⭐ 推荐评分:</span>程序 Quant {float(x.get("Quant_Score",0) or 0):.1f}/100 | AI=N/A</p>
<p><span class="highlight-label bg-blue">📊 量化拆解:</span>基本面:{x.get("Fundamental_Score",0)}/35 | 事件:{x.get("Event_Score",0)}/20 | 技术:{x.get("Technical_Score_25",0)}/25 | 风险/流动性:{x.get("Risk_Liquidity_Score",0)}/20 | MA20:{x.get("MA20","N/A")} | SectorRS20D:{x.get("Sector_RS_20D_Pct","N/A")}%</p>
<p><span class="highlight-label bg-orange">⚠️ 动态风控:</span>AI分析暂不可用；程序硬门槛已通过。不得仅凭此兜底报告扩大仓位。</p>
</div>'''

    parts = [f'<div class="header-card"><h2>⚠️ AI服务暂时不可用，以下为程序化安全兜底</h2><p>ClawSocket错误：{html.escape(str(error_text)[:500])}</p><p>本邮件仍展示程序计算的 Quant、技术确认、RSI 与乖离率，不伪造 AI 观点。</p></div>', '<h2>👑 核心精选 Top 1-5</h2>']
    if core:
        parts.extend(card(i, x) for i,x in enumerate(core,1))
    else:
        parts.append('<div class="header-card"><h3>今日没有达到 Core 硬门槛的标的</h3></div>')
    parts.append('<div class="compare-card"><div class="compare-title">🎖️ 观察池 - 程序化兜底</div><ul>')
    parts.extend(f'<li>{html.escape(str(x.get("Name","")))} ({html.escape(str(x.get("Ticker","")))}) | Quant:{float(x.get("Quant_Score",0) or 0):.1f}</li>' for x in obs)
    parts.append('</ul></div>')
    return "\n".join(parts)

# ==================== 13. 生成 AI 报告 ====================
def generate_ai_report(pool_data, combined_news, macro_market, dropped_info=None, embargo_text="", sector_tech_data=None, event_regime_text="", event_regime=None, market_signal_text="", key_people_text="", economic_text=""):
    print("🧠 [AI] 生成美股宏观穿透报告...")
    review_risk_text, _, review_near = get_review_risk_linkage_warning()
    client = ClawSocketClient(api_key=os.environ["CLAWSOCKET_API_KEY"], base_url=os.environ["CLAWSOCKET_BASE_URL"])
    pool_lines = []
    for x in pool_data:
        # 防御性兜底：下方 8 个字段为硬索引（缺失即 KeyError）。build_ai_input 已保证存在，
        # 此处再用 .get 兜底，杜绝任何路径下字段缺失导致整次 scan 崩溃。
        _name = x.get("Name", "N/A")
        _price = x.get("Price", "N/A")
        _rsi = x.get("RSI", "N/A")
        _bias = x.get("乖离率(%)", "N/A")
        _macd = x.get("MACD趋势", "N/A")
        _kdj = x.get("KDJ_J", "N/A")
        _vol = x.get("量比", "N/A")
        pool_lines.append(
            f"[{x.get('Ticker','')}] {_name} | 昨收:${_price} | 盘前:${x.get('Premarket_Price') or 'N/A'} ({x.get('Premarket_Change_Pct') or 'N/A'}%) | 盘前时间:{x.get('Premarket_AsOf_ET') or 'N/A'} | RSI:{_rsi} | Bias:{_bias}% | MA20:{x.get('MA20')} slope5d:{x.get('MA20_Slope_Pct_5D')}% | MACD:{_macd} | KDJ:{_kdj} | Vol:{_vol} recentVol:{x.get('近5日最大量比')} | 技术确认:{x.get('技术确认数',0)} | Quant:{x.get('Quant_Score',0)}/100 (F{x.get('Fundamental_Score',0)} E{x.get('Event_Score',0)} T{x.get('Technical_Score_25',0)} R{x.get('Risk_Liquidity_Score',0)}) | Market:{x.get('Market_Regime')} VIX:{x.get('VIX')} SectorRS20D:{x.get('Sector_RS_20D_Pct')} | 估值:{x.get('估值评分',0)}/20 | PE_F:{x.get('PE_Forward')} | EPS:{x.get('EPS_TTM')} | PB:{x.get('PB')} | 新闻快照:{x.get('News_AsOf_ET') or 'N/A'} | 新闻:{' | '.join(x.get('个股新闻',[]))}"
        )
    pool_ticker_list = ", ".join(str(x.get("Ticker", "")).upper() for x in pool_data)
    evolved = load_evolved_rules()
    key_people_block = str(key_people_text or "暂无重要人物讲话数据")
    economic_block = str(economic_text or "暂无结构化美国经济数据")
    stop_warn = get_stop_loss_hit_warning()
    dropped_text = ""
    if review_risk_text:
        dropped_text += "\n【Review→Scan 风控联动】\n" + review_risk_text
    if dropped_info:
        dropped_text = "\n⚠️ 今日已因当前真实风险 Dropped：" + ", ".join(dropped_info)

    hard_avoid = ", ".join((event_regime or {}).get("hard_avoid_sectors", [])) or "无"
    prompt = f"""
【最高优先级】只从通过程序硬门槛的候选中选择；Core 最终量化分至少65，Observation最终量化分至少58。若合格数量不足，不得为了凑数放宽门槛。历史低胜率不是永久黑名单。

你是顶级美股产业链+宏观事件驱动交易员。
今天是 {today_us_str()}。

【🚦事件驱动 Regime Gate】
{event_regime_text}
当前硬回避行业：{hard_avoid}

【跨市场信号】
{market_signal_text}

【宏观新闻】
{combined_news[:12000]}

【宏观市场数据】
{macro_market}

【重要人物讲话 / 政策预期】
{key_people_block}

【结构化美国经济数据】
{economic_block}

【数据可靠性纪律】FRED单项失败不得伪造数值；优先使用BLS备用或Yahoo利率代理，并标明来源。
【价格口径纪律】候选池提供“最后完整常规交易日收盘”，盘前运行时再提供“盘前最新成交”；本次运行模式为 {SCAN_RUN_MODE_LABEL}。MA20/MA50/RSI/MACD/KDJ/ATR 等技术指标只基于最后完整常规交易日。盘前运行时，盘前价只用于判断当前价格偏离、新闻事件冲击和盘前参考；盘中补发运行时，不得把盘中成交冒充盘前价格或新的日线收盘，盘前字段必须明确显示为“盘前已结束”。
【新闻口径纪律】新闻全部固定在本次 Scan 的统一快照时间；带【🆕昨收后】的是上一交易日16:00 ET后发布的新消息，带【📄历史背景】的是昨收前旧消息。不得把历史文章描述成盘前新消息。

【程序化市场环境（硬门控数据）】
SPY={getattr(locals().get("market_ctx", {}), "get", lambda *_: None)("spy") if False else "见候选池逐项字段"}
VIX/Regime 与 SPY趋势已经由程序完成硬门控；候选池中的 Market/VIX/SectorRS20D 为准。

【板块表现】
{embargo_text}

【历史规则】
{evolved}

{stop_warn}
{dropped_text}

【STOP_NEAR 标的必须降权】
{", ".join(sorted(review_near)) or "无"}

【成交活跃 Top300 候选池】
{'\n'.join(pool_lines)}

【AI评分 Map（机器可读，最高优先级）】
候选池完整 Ticker 清单（一个都不能少）：{pool_ticker_list}
AI评分 = AI 对该标的当前交易价值/风险/催化/技术状态的独立判断（0~100 整数），绝不能用 Quant 分代替、不能复制 Quant 分、不能省略任何一只。

【程序硬门槛（不可绕过）】
【封闭候选集】核心精选、观察池、诱多对照组都只能使用上方“成交活跃 Top300 候选池”中实际出现的 Ticker；候选池外股票即使新闻很强，也禁止出现在任何推荐位置。
- 技术确认通常至少2项；VIX≥25时至少3项。
- Quant_Score < 程序最低门槛不得进入最终推荐。
- SPY低于20日均线时，非防御行业不得进入Core。
- 行业20日相对SPY为负时不得进入Core；高波动/低流动性标的原则上剔除。
- AI评分只是辅助意见，不可覆盖程序硬门槛；最终分 = 70% Quant_Score + 30% AI评分。
- 推荐必须使用报告里真实展示的 Quant/Fundamental/Event/Technical/Risk 数据。

【强制决策顺序】
1. 先 Regime Gate：高等级事件+宏观价格确认优先于单一商品方向。
2. Regime Gate 是当前交易状态，不是历史黑名单；硬回避只在当前事件+行业价格共同确认时生效。
3. 行业硬回避不得进 Top1-5；但 BUY_DIP/CONTRARIAN 可以作为观察逻辑，除非当前又出现新的基本面证伪。
4. 不能因为周线共振就忽略行业当前下跌；行业价格环境是个股技术之前的确认层。
5. 先从事件得到1-2个产业链主线，再选个股。
6. 个股新闻优先于纯技术信号做排雷。
7. RSI>70、Bias>15%、5日已大涨属于追高风险，不得无条件追涨。
8. 基本面估值必须参与最终排序：至少核对 PE(TTM/Forward)、EPS、PB；估值明显过高且盈利无法匹配时降权，便宜但基本面恶化时也不得仅凭低PE加分。
9. 股票不设固定持仓天数；只要 MA20/MA50 趋势仍在、MACD/KDJ 未同步破坏且移动止损未触发，可以继续持有，避免过早卖出。
10. 过去低胜率板块只在当前同样的失败条件重新出现时降权，不允许永久封板。
11. 高等级 Fed/Warsh 鹰派事件如果与通胀/利率数据同向，必须明确降低 Technology/Communication 等高久期资产权重；若 Materials 当前也同步大跌，则不得因为单一铜价夜盘上涨而重新推荐 Materials。

【HTML 输出格式 - 严格遵循】
从第一个字符开始必须是HTML，不要输出任何 markdown 代码块标记（如 ```html）。

<div class="header-card">
<h2>🌍 今日宏观事件与 Regime Gate</h2>
<p><b>事件主线1：</b>...</p>
<p><b>事件主线2：</b>...</p>
<p><b>Regime：</b>明确说明鹰派/鸽派/中性及是否形成行业硬回避。</p>
<p><b>今日雷区：</b>...</p>
</div>

<h2>👑 核心精选 Top 1-5</h2>

<!-- 每只标的必须用这个精确格式，Ticker 必须放在括号中 -->
<div class="top-card core-card">
<div class="top-title">1. [公司名称] ([TICKER]) | RSI:[数值] | 乖离率:[数值]%</div>
<p><span class="highlight-label bg-red">🔗 产业链逻辑:</span>...</p>
<p><span class="highlight-label bg-green">📰 个股新闻核查:</span>...</p>
<p><span class="highlight-label bg-blue">📈 技术确认:</span>...</p>
<p><span class="highlight-label bg-teal">⭐ 推荐评分:</span>AI评分:[XX]/100 — ...（AI评分是 AI 对该标的交易价值/风险/催化/技术状态的独立判断，0~100 整数；最终分 = Quant 70% + AI评分 30%）</p>
<p><span class="highlight-label bg-blue">📊 量化拆解:</span>Quant:[XX]/100 | 基本面:[X]/35 | 事件:[X]/20 | 技术:[X]/25 | 风险/流动性:[X]/20 | 技术确认:[N]项 | MA20:[数值] | MA20斜率5日:[数值]% | Sector RS20D:[数值]%</p>
<p><span class="highlight-label bg-orange">⚠️ 动态风控:</span>持有:[趋势未破则继续] | 移动止损:[具体价格] | 依据:[MA20/MA50 + ATR + MACD/KDJ]</p>
<p><span class="highlight-label bg-purple">🧠 {SCAN_RUN_MODE_LABEL}结论:</span>说明为什么当前值得关注、当前价格状态是否被新闻/事件解释、以及主要不确定性；盘中补发时不得虚构盘前异动。</p>
<p><span class="highlight-label bg-purple">🚀 主要催化:</span>只写当天真实新闻/事件或已给出的基本面证据；没有就写“暂无新催化”。</p>
<p><span class="highlight-label bg-purple">⚠️ 主要风险:</span>明确写出估值、事件、技术以及价格状态方面的主要风险。</p>
<p><span class="highlight-label bg-purple">🛑 失效条件:</span>说明什么价格/技术结构/事件变化会使本次观点失效。</p>
<p><b>期权：</b>不要在AI正文中编造行权价、到期日、权利金、Delta或IV；真实期权策略由程序从期权链读取后统一插入。</p>
</div>

<!-- 重复上述 div 结构至第5只，确保每只都有 class="top-card core-card" -->

【强制内容纪律】
每只股票必须真实填写“产业链逻辑 / 个股新闻核查 / 盘前结论 / 主要催化 / 主要风险 / 失效条件”；不得用“暂无”“程序候选”“请重点关注”等模板句替代已有证据。
“个股新闻核查”必须用中文，必须引用上方提供的真实新闻；“产业链逻辑”必须体现行业→公司→业务/盈利的传导。

【AI评分强制规则（最高优先级，绝不可省略）】
- Core 与 Observation 的每只标的都必须输出「AI评分:XX/100」（XX 为 0~100 的整数）。
- 即使今日 Core=0、只有 Observation，也必须给 Observation 的每只标的输出 AI评分，绝不能因为只是“观察池”就省略 AI评分。
- AI评分 是 AI 对该标的当前交易价值/风险/催化/技术状态的独立判断，绝不能用 Quant 分代替、不能复制 Quant 分、不能省略、不能留空。
- Quant:XX/100 只是程序量化分，绝不能当作 AI评分。
- 如果证据不足以支持高分，就给较低的 AI评分，但必须输出真实评分。
- 最终 HTML 最末尾必须追加机器可读 JSON 块「AI_SCORE_MAP」（用 <!--AI_SCORE_MAP_START--> / <!--AI_SCORE_MAP_END--> 包裹），把候选池完整 Ticker 清单里的每一只都写进去，值必须是 0~100 的整数，不能有小数、单位、注释、换行省略或 markdown 代码块标记。

<div class="compare-card">
<div class="compare-title">🎖️ 观察池 - Rank 6-12</div>
<ul>
<li>[公司名称] ([TICKER]) | AI评分:XX/100 | Quant:XX/100 | 理由...</li>
<li>[公司名称] ([TICKER]) | AI评分:XX/100 | Quant:XX/100 | 理由...</li>
</ul>
</div>

<div class="trap-card">
<h3>🚨 诱多对照组</h3>
<ul>
<li>[公司名称] ([TICKER]) | 风险...</li>
<li>[公司名称] ([TICKER]) | 风险...</li>
</ul>
</div>

<!-- 机器可读 AI 评分 Map：诱多对照组之后、整个 HTML 的最末尾必须追加，覆盖上方「候选池完整 Ticker 清单」的全部标的，一个不少 -->
<!--AI_SCORE_MAP_START-->
{{"AI_SCORE_MAP": {{"AAPL": 72, "MSFT": 65, "NVDA": 58}}}}
<!--AI_SCORE_MAP_END-->

【格式纪律】
1. 核心精选每只必须用 <div class="top-card core-card"> 包裹
2. 标题行必须包含 "([TICKER])" 格式，如 "NVIDIA (NVDA)"
3. 观察池和诱多池必须用 <li> 包裹，且包含 "([TICKER])"
4. 不要输出 ```html 或 ``` 标记
5. 从第一个字符开始就是 <div
6. 整个 HTML 末尾必须追加 AI_SCORE_MAP JSON 块（以 <!--AI_SCORE_MAP_START--> 开始、<!--AI_SCORE_MAP_END--> 结束），候选池每只 Ticker 一个不少，值为 0~100 整数。

只输出HTML，不输出解释性前言。
"""
    try:
        # Claude Fable 作为运行时备用时，限制输出上限，避免长报告触发网关 524。
        live_model = os.environ.get("CLAWSOCKET_LIVE_MODEL", "")
        report_max_tokens = 8000 if live_model.lower().startswith(("claude-", "anthropic/")) else 30000
        out = _model_stream_text(client, model=TARGET_MODEL, max_tokens=report_max_tokens, messages=[{"role":"user","content":prompt}]).replace("```html","").replace("```","").strip()
        idx = out.find("<div")
        if idx > 0:
            out = out[idx:]
        print(f"✅ AI 报告生成完成：{len(out)} 字符")
        return out
    except Exception as e:
        print(f"🚨 AI 报告失败：{type(e).__name__}: {e}")
        try:
            write_ai_status("AI_FAILED", success=0, missing=len(pool_data), requested=len(pool_data), error=f"{type(e).__name__}: {e}")
        except Exception:
            pass
        return "<!-- AI_UNAVAILABLE -->" + build_programmatic_fallback_report(pool_data, f"{type(e).__name__}: {e}")

# ==================== 14. Match / 写账 ====================
def match_pool_to_report(pool_data, ai_html, default_stop_loss_pct, event_regime=None):
    ai_available = "AI_UNAVAILABLE" not in (ai_html or "")
    event_regime = event_regime or {}
    hawkish_watch = (event_regime.get("market_regime") == "HAWKISH_REPRICING"
                     and event_regime.get("confidence") == "high"
                     and str(event_regime.get("watch_sectors", "")))
    watch_sectors = set(event_regime.get("watch_sectors", []) or [])
    """
    程序验证版：AI 只负责给合格候选提供 AI_Score；候选集合、Core/Observation 标签和最终入账由程序决定。
    这样候选池外股票即使被 AI 写进 Top1-5，也不会进入 pending 或邮件 Core。
    """
    def title_hit(fragment, name, ticker):
        head = fragment[:260]
        return f"({ticker})" in head or str(name).lower() in head.lower()[:120]

    # AI 评分的真实写法不止一种（AI 输出格式可能轻微变化），全部只认「/100」的显式评分：
    #   评分:[78]/100 · 评分:78/100 · Score:78/100 · 推荐评分:78/100 · 推荐评分：[78]/100
    #   ⭐ 推荐评分:</span>评分:[78]/100 · 推荐评分：评分：[78]/100 · AI Score:78/100 · AI=78
    # 解析不到一律返回 None —— 严禁用 60 / 0 / Quant / Final 反推冒充 AI Score。
    AI_SCORE_PATTERNS = [
        r'推荐评分\s*[:：]?\s*(?:评分\s*[:：]?\s*)?\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*/\s*100',
        r'评分\s*[:：]?\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*/\s*100',
        r'Score\s*[:：]?\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*/\s*100',
        r'AI\s*Score\s*[:：]?\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*/\s*100',
        r'\bAI\s*[:：=]\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*(?:/\s*100)?',
        # 新增兼容（gpt-6-astra 输出格式漂移：评分不再固定带「/100」，常见「评分:78分」「评分:78」）：
        # 仍要求显式「评分」标签，绝不无标签裸解析数字；「(?<![\u4e00-\u9fff])」排除「技术评分/估值评分」等中文前缀误匹配。
        r'(?:推荐评分|AI\s*评分|AI\s*Score)\s*[:：]?\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*(?:分|/\s*100)?',
        r'(?<![\u4e00-\u9fff])评分\s*[:：]?\s*\[?\s*(\d{1,3}(?:\.\d+)?)\s*\]?\s*(?:分|/\s*100)?',
    ]

    def parse_ai_score(fragment):
        """只解析真实 AI 评分；解析不到返回 None（不 fallback 60 / 0，不拿 Quant 冒充）。"""
        frag = fragment or ""
        for pat in AI_SCORE_PATTERNS:
            for m in re.finditer(pat, frag, re.I):
                try:
                    v = float(m.group(1))
                except Exception:
                    continue
                if 0.0 <= v <= 100.0:
                    return round(v, 1)
        return None

    def parse_ai_score_map(ai_html):
        """提取机器可读 AI_SCORE_MAP（{"AI_SCORE_MAP": {"TICKER": 0~100, ...}}）。

        返回 dict（可能为空）表示已找到合法 JSON Map，程序将优先用 Map 赋 AI_Score；
        返回 None 表示未找到任何 Map 结构，触发回退到旧的逐 chunk 自然语言评分解析。
        """
        text = ai_html or ""
        mapping = None
        # 1) 优先显式定界符 <!--AI_SCORE_MAP_START--> ... <!--AI_SCORE_MAP_END-->
        m = re.search(r'<!--\s*AI_SCORE_MAP_START\s*-->(.*?)<!--\s*AI_SCORE_MAP_END\s*-->', text, re.S | re.I)
        if m:
            obj = _extract_json_object(m.group(1))
            if isinstance(obj, dict):
                mapping = obj.get("AI_SCORE_MAP")
        # 2) 回退：全文定位 {"AI_SCORE_MAP" 外层对象的起始花括号（容忍 markdown fence / 无定界符）
        if not isinstance(mapping, dict):
            k = re.search(r'\{\s*"AI_SCORE_MAP"\s*:', text, re.I)
            if k:
                obj = _extract_json_object(text[k.start():])
                if isinstance(obj, dict):
                    mapping = obj.get("AI_SCORE_MAP")
        if not isinstance(mapping, dict):
            return None
        out = {}
        for tk, v in mapping.items():
            tk = str(tk).strip().upper()
            if not tk:
                continue
            if isinstance(v, bool):
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            if 0.0 <= fv <= 100.0:
                out[tk] = round(fv, 1)
        return out

    def window_around_ticker(text, ticker, window=1200):
        """按精确 Ticker 定位该股票附近的文本窗口（不依赖任何 HTML class / <li> 结构）。

        右边界取「下一个其它股票的 (TICKER) 标记」或固定窗口，避免把别人的评分串过来。
        """
        if not text or not ticker:
            return ""
        m = (re.search(r'\(\s*' + re.escape(ticker) + r'\s*\)', text, re.I)
             or re.search(r'\b' + re.escape(ticker) + r'\b', text))
        if not m:
            return ""
        start = m.start()
        nxt = re.search(r'\(\s*[A-Z][A-Z0-9.\-]{1,9}\s*\)', text[start + 1:], re.I)
        end = (start + 1 + nxt.start()) if nxt else len(text)
        if end - start > window:
            end = start + window
        return text[max(0, start - 60):end]

    obs_start = ai_html.find('class="compare-card"')
    if obs_start < 0:
        obs_start = ai_html.find("观察池")
    if obs_start < 0:
        obs_start = len(ai_html)

    trap_start = ai_html.find("诱多对照组")
    if trap_start < 0 or trap_start < obs_start:
        trap_start = len(ai_html)

    core_zone = ai_html[:obs_start]
    obs_zone = ai_html[obs_start:trap_start]

    # 保留原始 HTML，后续程序校验卡可以继续拿到 AI 的说明文本。
    core_cards = [x for x in re.split(r'(?=<div class="top-card)', core_zone) if "top-card" in x]
    obs_items = [x for x in re.split(r'(?=<li>)', obs_zone) if x.strip().startswith("<li>")]

    pool_tickers = {str(x.get("Ticker", "")).upper() for x in pool_data}
    mentioned_tickers = set(re.findall(r"\(([A-Z][A-Z0-9.\-]{1,9})\)", core_zone + "\n" + obs_zone))
    invalid_ai = sorted(t for t in mentioned_tickers if t not in pool_tickers)
    if invalid_ai:
        print(f"🚫 [AI校验] 忽略候选池外推荐：{', '.join(invalid_ai)}")

    def find_chunk(item):
        name, ticker = str(item.get("Name", "")), str(item.get("Ticker", ""))
        # 1) 原有路径：AI 卡片 / 列表项标题命中
        for chunk in core_cards:
            if title_hit(chunk, name, ticker):
                return "Core_Dragon", chunk
        for chunk in obs_items:
            if title_hit(chunk, name, ticker):
                return "Observation", chunk
        # 2) 兜底：按精确 Ticker 定位附近窗口（HTML class / <li> 结构轻微变化时仍可用）
        for tag, zone in (("Core_Dragon", core_zone), ("Observation", obs_zone)):
            frag = window_around_ticker(zone, ticker)
            if frag:
                return tag, frag
        return None, None

    # 方案 C：优先读取机器可读 AI_SCORE_MAP，为所有候选统一赋 AI_Score；
    # 解析不到 Map 才回退到旧的逐 chunk 自然语言评分解析（历史兼容）。
    ai_score_map = parse_ai_score_map(ai_html)
    map_used = ai_score_map is not None
    if map_used:
        print(f"✅ [AI_SCORE_MAP] 读取成功：{len(ai_score_map)} 只候选的机器可读 AI 评分")
    else:
        print("⚠️ [AI_SCORE_MAP] 未解析到机器可读 Map，回退逐 chunk 自然语言评分解析（历史兼容）")

    candidates = []
    score_missing_core = 0
    score_missing_obs = 0
    ai_eq_quant = []
    for item in pool_data:
        ticker = str(item.get("Ticker", "")).upper()
        ai_tag, chunk = find_chunk(item)
        if map_used:
            # 优先 Map 赋分；Map 缺该候选 → None → fail-closed 排除（绝不补分）
            ai_score = ai_score_map.get(ticker)
        else:
            ai_score = parse_ai_score(chunk)
        # fail-closed：没有真实 AI 评分就绝不用 60 顶替，直接排除该候选
        if ai_score is None:
            if ai_tag == "Core_Dragon":
                score_missing_core += 1
            else:
                score_missing_obs += 1
            print(f"🚫 [AI Score Missing] {ticker} —— 未解析到真实 AI 评分，本次排除（不补 60、不伪造 Final）")
            continue
        quant = float(item.get("Quant_Score", 0) or 0)
        # 诊断：AI_Score 与 Quant_Score 相等时记录（不修改值，不影响 Final）
        if abs(float(ai_score) - quant) < 1e-9:
            ai_eq_quant.append(ticker)
        final = round(
            float(SCORING_PARAMS.get("quant_weight", 70)) / 100 * quant
            + float(SCORING_PARAMS.get("ai_weight", 30)) / 100 * ai_score,
            1,
        )
        tech_count = int(item.get("技术确认数", 0) or 0)
        gate_ok = item.get("Gate_Status") == "PASS_PRE_AI"
        core_tech_min = int(SCORING_PARAMS.get("min_technical_confirmations", 2))
        core_quant_min = float(SCORING_PARAMS.get("core_min_score", 65))
        if hawkish_watch and item.get("Sector") in watch_sectors:
            core_tech_min = max(core_tech_min, 3)
            core_quant_min = max(core_quant_min, 68)
        core_ok = (
            bool(item.get("_is_position"))
            or (ai_available
                and gate_ok
                and quant >= core_quant_min
                and final >= core_quant_min
                and tech_count >= core_tech_min)
        )
        obs_ok = (
            gate_ok
            and quant >= float(SCORING_PARAMS.get("observation_min_score", 58))
            and final >= float(SCORING_PARAMS.get("observation_min_score", 58))
            and tech_count >= 1
        )
        if not core_ok and not obs_ok:
            continue

        out = dict(item)
        out["AI_Score"] = ai_score
        out["Final_Score"] = final
        out["Score"] = str(final)
        out["_AI_Chunk"] = chunk or ""
        out["_AI_Tag"] = ai_tag or ""
        out["Tag"] = "Core_Dragon" if core_ok else "Candidate"

        if out["Tag"] == "Candidate":
            out["Hold_Period"] = "观望"
            # Observation 复用 Core 的 ATR Quant 止损（0 GPT），不再写「观望」。
            # fail-closed：ATR_Pct / Price 缺失或非正数时不默认、不猜价，直接置空(NULL)。
            try:
                _atr = float(item.get("ATR_Pct") or "")
                _px = float(item.get("Price") or "")
            except (TypeError, ValueError):
                _atr = _px = None
            if _atr is not None and _atr > 0 and _px is not None and _px > 0:
                _pct = -max(
                    float(EXIT_PARAMS.get("atr_floor_pct", 3)),
                    min(float(EXIT_PARAMS.get("atr_ceiling_pct", 12)),
                        _atr * float(EXIT_PARAMS.get("atr_multiplier", 2))),
                )
                out["Stop_Loss"] = "$" + str(round(_px * (1 + _pct / 100), 2))
            else:
                out["Stop_Loss"] = ""
        else:
            out["Hold_Period"] = "动态持有"
            _ref_price = item.get("Price")
            _ai_stop = None
            sm = re.search(r'止损\s*[:：]\s*\[?(\$?\d+(?:\.\d+)?%?)', chunk or "")
            if sm:
                _ok, _reason = _is_valid_ai_stop(sm.group(1), _ref_price)
                if _ok:
                    _ai_stop = sm.group(1)
                else:
                    # 异常 AI 止损（跨 ticker 污染 / 明显高于参考价）→ fail-closed：不写入该值。
                    print(f"[STOP_SANITY_REJECT] ticker={item.get('Ticker')} stop={sm.group(1)} reference_price={_ref_price} reason={_reason}")
            if _ai_stop is not None:
                out["Stop_Loss"] = _ai_stop
            else:
                # 无有效 AI 止损 → 走既有 ATR 技术止损，不凭空新增固定百分比策略。
                atr = float(item.get("ATR_Pct", 5) or 5)
                pct = -max(
                    float(EXIT_PARAMS.get("atr_floor_pct", 3)),
                    min(float(EXIT_PARAMS.get("atr_ceiling_pct", 12)), atr * float(EXIT_PARAMS.get("atr_multiplier", 2)))
                )
                try:
                    out["Stop_Loss"] = "$" + str(round(float(item["Price"]) * (1 + pct / 100), 2))
                except Exception:
                    out["Stop_Loss"] = ""
        candidates.append(out)

    candidates.sort(
        key=lambda x: (
            1 if x.get("Tag") == "Core_Dragon" else 0,
            float(x.get("Final_Score", 0) or 0),
            float(x.get("Quant_Score", 0) or 0),
            int(x.get("技术确认数", 0) or 0),
        ),
        reverse=True,
    )

    core = [x for x in candidates if x.get("Tag") == "Core_Dragon"][: int(LIMIT_PARAMS.get("max_core", 5))]
    used = {x["Ticker"] for x in core}
    obs = [x for x in candidates if x.get("Tag") == "Candidate" and x["Ticker"] not in used][: int(LIMIT_PARAMS.get("max_candidate", 3))]
    if score_missing_core or score_missing_obs:
        print(f"📊 [AI Score Missing 统计] Core={score_missing_core} / Candidate={score_missing_obs}")
    if ai_eq_quant:
        print(f"⚠️ [AI=Quant 诊断] {len(ai_eq_quant)} 只 AI_Score == Quant_Score（仅记录，不修改）：{', '.join(ai_eq_quant)}")
    print(f"🔒 [程序校验] Core={len(core)} / Candidate={len(obs)} / AI候选池外忽略={len(invalid_ai)}")
    return core + obs



def enrich_verified_items_with_ai_details(items, event_regime_text="", macro_market=""):
    """
    第二层“最终推荐解释器”：只处理最终入账的 Core / Observation，
    将产业链逻辑、新闻核查、盘前结论、催化、风险、失效条件统一生成成中文结构化字段。

    这样邮件渲染不再依赖初始 AI HTML 是否严格遵守标签格式。
    """
    if not items:
        return items

    def clean_fragment(v, limit=1800):
        text = re.sub(r"<[^>]+>", " ", str(v or ""))
        text = re.sub(r"\s+", " ", text).strip()
        return text[:limit]

    payload = []
    for item in items:
        is_core = item.get("Tag") == "Core_Dragon"
        entry = {
            "ticker": item.get("Ticker"),
            "name": item.get("Name"),
            "tag": item.get("Tag"),
            "sector": item.get("Sector", ""),
        }
        if is_core:
            # Core：保持完整六段所需的完整输入（不变）
            entry.update({
                "prev_close": item.get("Prev_Close", item.get("Price")),
                "premarket": item.get("Premarket_Price", ""),
                "premarket_change_pct": item.get("Premarket_Change_Pct", ""),
                "premarket_status": item.get("Premarket_Status_Display", ""),
                "fundamental": {
                    "eps": item.get("EPS_TTM"), "pe_ttm": item.get("PE_TTM"),
                    "pe_forward": item.get("PE_Forward"), "pb": item.get("PB"),
                    "revenue_growth": item.get("Revenue_Growth"),
                    "earnings_growth": item.get("Earnings_Growth"),
                },
                "technical": {
                    "rsi": item.get("RSI"), "bias": item.get("乖离率(%)"),
                    "ma20": item.get("MA20"), "ma50": item.get("MA50"),
                    "ma20_slope_5d": item.get("MA20_Slope_Pct_5D"),
                    "atr_pct": item.get("ATR_Pct"), "macd": item.get("MACD趋势"),
                    "kdj_j": item.get("KDJ_J"), "confirmations": item.get("技术确认信号", []),
                },
                "news": (item.get("个股新闻", []) or [])[:6],
                "initial_ai": clean_fragment(item.get("_AI_Chunk", "")),
            })
        else:
            # Observation：极简输入——只保留判断行业逻辑/催化/风险所需的最小数据，
            # 不发送 Core 级别的完整 fundamental/technical/news payload。
            entry.update({
                "prev_close": item.get("Prev_Close", item.get("Price")),
                "premarket_change_pct": item.get("Premarket_Change_Pct", ""),
                "rsi": item.get("RSI"),
                "bias": item.get("乖离率(%)"),
                "pe_ttm": item.get("PE_TTM"),
                "pe_forward": item.get("PE_Forward"),
                "news": (item.get("个股新闻", []) or [])[:3],
                "initial_ai": clean_fragment(item.get("_AI_Chunk", ""), limit=800),
            })
        payload.append(entry)

    prompt=f"""
你是最终推荐解释层。下面只有程序已经确定进入最终邮件的股票，不允许增加任何新Ticker。
你的工作不是重新选股，而是把已有证据整理成可靠、简洁、中文的最终解释。

【硬规则】
1. 只能使用提供的数据、新闻和已有AI草稿；禁止编造新闻、订单、财报、政策、价格或产业链关系。
2. “产业链逻辑”必须是因果链，而不是泛泛一句“基本面良好”。格式尽量：宏观/行业变化 → 产品/客户/业务 → 收入/盈利/估值 → 当前交易含义。
3. “个股新闻核查”必须使用中文总结；每只股票 1-3 条事实，明确“有/无负面”。
4. “时段结论”必须结合昨收、当前运行模式和技术结构。盘前运行时说明盘前状态；盘中补发时明确说明已经进入常规交易时段，禁止编造盘前涨跌。
5. “主要催化”必须来自已给新闻或结构化基本面；没有就写“暂无已验证的新催化”。
6. “主要风险”至少检查估值、技术、事件/行业、盘前跳空中的相关项；只写有证据的风险。
7. “失效条件”必须尽量具体到价格/技术结构/事件，不要写空泛的“市场发生变化”。
8. 只返回 JSON，不要 Markdown。

【输出粒度（务必区分 tag）】
- tag="Core_Dragon" 的股票：输出完整六字段 industry_logic / news_cn / premarket_conclusion / catalysts / risks / invalidation，每字段都必须有内容，不能输出空字符串、N/A、null。
- tag="Observation" 或 tag="Candidate" 的股票：两者都按轻量观察项处理，只输出三字段 industry_logic（简短因果链）/ catalysts（最多1-2条）/ risks（最多1-2条）；禁止输出 news_cn / premarket_conclusion / invalidation，也禁止生成 Core 级别的完整技术分析、完整基本面分析或长篇新闻分析。Candidate 是程序内部候选标签，不代表要输出另一种 schema；保留输入 ticker，不得改标签对应的股票。

【当前事件环境】
{event_regime_text[:5000]}

【宏观市场】
{macro_market[:5000]}

【最终股票】
{json.dumps(payload, ensure_ascii=False)}

输出格式（Core 输出六字段，Observation 输出三字段）：
{{"items":[{{"ticker":"AAPL","industry_logic":"...","news_cn":"...","premarket_conclusion":"...","catalysts":"...","risks":"...","invalidation":"..."}},{{"ticker":"XYZ","industry_logic":"...","catalysts":"...","risks":"..."}}]}}
"""
    try:
        client=ClawSocketClient(api_key=os.environ.get("CLAWSOCKET_API_KEY"), base_url=os.environ.get("CLAWSOCKET_BASE_URL"))
        txt=_model_stream_text(client, model=TARGET_MODEL, max_tokens=10000, messages=[{"role":"user","content":prompt}])
        obj=_extract_json_object(txt)
        if not isinstance(obj, dict):
            print(f"⚠️ [AI解释层结构诊断] JSON根对象解析失败或不是对象（type={type(obj).__name__}）")
            rows = []
        else:
            raw_rows = obj.get("items", [])
            if not isinstance(raw_rows, list):
                print(
                    "⚠️ [AI解释层结构诊断] 顶层 items 不是数组："
                    f"type={type(raw_rows).__name__}，顶层keys={list(obj.keys())[:12]}"
                )
                rows = []
            else:
                rows = raw_rows
                if not rows:
                    print(f"⚠️ [AI解释层结构诊断] items 数组为空；顶层keys={list(obj.keys())[:12]}")
        by_ticker, match_diagnostics = match_ai_rows(items, rows)
        if match_diagnostics:
            print("⚠️ [AI解释层匹配诊断] " + "；".join(match_diagnostics[:12]))
        core_required = ("industry_logic", "news_cn", "premarket_conclusion", "catalysts", "risks", "invalidation")
        obs_required = ("industry_logic", "catalysts", "risks")
        field_diagnostics = []
        for item in items:
            ticker = str(item.get("Ticker","")).strip().upper()
            d=normalize_ai_fields(by_ticker.get(ticker,{}))
            for key in ("industry_logic","news_cn","premarket_conclusion","catalysts","risks","invalidation"):
                item[f"AI_{key}"]=str(d.get(key) or "").strip()
            required = core_required if item.get("Tag") == "Core_Dragon" else obs_required
            missing_fields = [key for key in required if not item.get(f"AI_{key}")]
            if missing_fields:
                field_diagnostics.append(f"{ticker}:缺少{','.join(missing_fields)}")
        if field_diagnostics:
            print("⚠️ [AI解释层字段诊断] " + "；".join(field_diagnostics[:12]))
        if rows and not by_ticker:
            sample_keys = list(rows[0].keys())[:20] if isinstance(rows[0], dict) else [type(rows[0]).__name__]
            print(f"⚠️ [AI解释层返回样本结构] rows={len(rows)} keys={sample_keys}")
        ok_core = sum(all(bool(item.get(f"AI_{key}")) for key in core_required)
                      for item in items if item.get("Tag") == "Core_Dragon")
        # Candidate 与 Observation 共用三字段 schema；统计口径必须与上面的 required 规则一致。
        ok_obs = sum(all(bool(item.get(f"AI_{key}")) for key in obs_required)
                     for item in items if item.get("Tag") in {"Observation", "Candidate"})
        ok = ok_core + ok_obs
        try:
            write_ai_status("AI_FAILED" if ok == 0 else ("AI_CURRENT" if ok == len(items) else "AI_PARTIAL"), success=ok, missing=len(items)-ok, requested=len(items), generated_at=datetime.date.today().isoformat(), scan_date=datetime.date.today().isoformat())
        except Exception:
            pass
        print(f"✅ [AI最终解释层] {ok}/{len(items)} 只完成中文解释（Core {ok_core} 六段 / Observation+Candidate {ok_obs} 极简）")
    except Exception as e:
        print(f"⚠️ [AI最终解释层] 生成失败，邮件使用确定性字段兜底：{type(e).__name__}: {e}")
    return items

def build_verified_core_html(ai_html, verified_items):
    """用程序最终入账集合重建 Core + Observation，彻底杜绝同一股票同时出现在两栏。"""
    max_core = int(LIMIT_PARAMS.get("max_core", 5))
    max_obs = int(LIMIT_PARAMS.get("max_observation", 7))
    core_items = [x for x in verified_items if x.get("Tag") == "Core_Dragon"][:max_core]
    core_tickers = {str(x.get("Ticker", "")).upper() for x in core_items}
    obs_items = [
        x for x in verified_items
        if x.get("Tag") == "Observation" and str(x.get("Ticker", "")).upper() not in core_tickers
    ][:max_obs]

    def fmt(v, digits=2):
        try:
            if v is None or str(v).strip() == "":
                return "N/A"
            return f"{float(v):.{digits}f}"
        except Exception:
            return str(v)

    def esc(v):
        return html.escape(str(v if v not in (None, "") else "N/A"))

    def ai_summary(chunk, label, fallback):
        if not chunk:
            return fallback
        clean = re.sub(r"<[^>]+>", " ", chunk)
        clean = re.sub(r"\s+", " ", clean).strip()
        m = re.search(re.escape(label) + r"\s*(?:[:：])?\s*(.{0,300})", clean, re.I)
        if m:
            return m.group(1).strip(" -—:：")
        return fallback

    def render_meta(item, tag):
        news_items = item.get("个股新闻", []) or []
        news = "；".join(news_items[:4]) if news_items else "暂无最新新闻"
        tech = "、".join(map(str, item.get("技术确认信号", []) or [])) or "暂无"
        chunk = str(item.get("_AI_Chunk", "") or "")
        def ai_field(labels, fallback):
            clean = re.sub(r"<[^>]+>", " ", chunk)
            clean = re.sub(r"\s+", " ", clean).strip()
            for label in labels:
                m = re.search(re.escape(label) + r"\s*(?:[:：])?\s*(.{0,420}?)(?=(?:盘前结论|主要催化|主要风险|失效条件|期权：|$))", clean, re.I)
                if m:
                    text=m.group(1).strip(" -—:：")
                    if text: return text
            return fallback
        sector_cn_map = {"Technology":"科技/软件与AI", "Communication":"通信/互联网媒体", "Healthcare":"医药与医疗服务", "Financials":"金融服务", "Energy":"能源/油气", "Industrials":"工业/航空制造", "Consumer Discretionary":"可选消费/零售", "Consumer Staples":"必选消费", "Materials":"材料/化工与资源", "Utilities":"公用事业", "Real Estate":"房地产", "Other":"所属行业"}
        sector_cn = sector_cn_map.get(str(item.get("Sector") or "Other"), str(item.get("Sector") or "所属行业"))
        logic_fallback = f"{sector_cn}产业链中，{item.get('Name', item.get('Ticker'))}当前量化分为{fmt(item.get('Quant_Score'),1)}/100、技术确认{item.get('技术确认数',0)}项；最终交易逻辑基于行业环境、公司基本面与技术结构的交叉确认，不能脱离已验证新闻单独外推。"
        news_fallback = f"已抓取 {len(news_items)} 条个股新闻；中文事实摘要暂未生成，当前不对新闻内容做未经验证的延伸。"
        logic = str(item.get("AI_industry_logic") or ai_summary(chunk, "产业链逻辑", logic_fallback))
        news = str(item.get("AI_news_cn") or news_fallback)
        conclusion = str(item.get("AI_premarket_conclusion") or ai_field(["盘前结论", "盘中补发结论", "市场时段结论"], "当前缺少可验证的独立时段结论；仅按最后完整常规交易日收盘与技术结构评估。"))
        catalyst = str(item.get("AI_catalysts") or ai_field(["主要催化"], "暂无已验证的新催化。"))
        risk = str(item.get("AI_risks") or ai_field(["主要风险"], "主要风险来自当前可验证的估值、技术与事件条件。"))
        invalidation = str(item.get("AI_invalidation") or ai_field(["失效条件"], "若跌破MA20/关键技术支撑且MACD/KDJ同步转弱，本次观点失效。"))
        label = "👑 核心精选" if tag == "Core_Dragon" else "👀 Observation"
        stop = item.get("Stop_Loss", "") or ("观望" if tag == "Observation" else "N/A")
        prev = item.get("Prev_Close", item.get("Price")); pre = item.get("Premarket_Price"); pre_chg = item.get("Premarket_Change_Pct")
        pre_display = fmt(pre,2) if pre not in (None,"") else str(item.get("Premarket_Status_Display") or "N/A")
        pre_chg_display = fmt(pre_chg,2) + "%" if pre_chg not in (None,"") else "—"
        return f"""
<div class=\"{'top-card core-card' if tag == 'Core_Dragon' else 'compare-card'}\">
<div class=\"top-title\">{esc(label)} | {esc(item.get('Name'))} ({esc(item.get('Ticker'))}) | 昨收:${esc(fmt(prev,2))} | {SCAN_RUN_MODE_LABEL}参考:{esc(pre_display)} | {SCAN_RUN_MODE_LABEL}变动:{esc(pre_chg_display)} | RSI:{esc(fmt(item.get('RSI'),1))} | 乖离率:{esc(fmt(item.get('乖离率(%)'),2))}%</div>
<p><span class=\"highlight-label bg-red\">🔗 产业链逻辑:</span>{esc(logic)}</p>
<p><span class=\"highlight-label bg-green\">📰 个股新闻核查:</span>{esc(news)}</p>
<p><span class=\"highlight-label bg-blue\">📈 技术确认:</span>{esc(tech)} | 共{esc(item.get('技术确认数',0))}项 | MACD:{esc(item.get('MACD趋势','N/A'))} | KDJ_J:{esc(fmt(item.get('KDJ_J'),1))} | ATR:{esc(fmt(item.get('ATR_Pct'),2))}%</p>
<p><span class=\"highlight-label bg-teal\">⭐ 推荐评分:</span>最终 {esc(fmt(item.get('Final_Score', item.get('Score')),1))}/100 | Quant {esc(fmt(item.get('Quant_Score'),1))} | AI {esc(fmt(item.get('AI_Score'),1))}</p>
<p><span class=\"highlight-label bg-blue\">📊 基本面/估值:</span>基本面 {esc(item.get('Fundamental_Score',0))}/35 | EPS:{esc(item.get('EPS_TTM','N/A'))} | PE(TTM):{esc(item.get('PE_TTM','N/A'))} | PE(Fwd):{esc(item.get('PE_Forward','N/A'))} | PB:{esc(item.get('PB','N/A'))} | 营收增速:{esc(item.get('Revenue_Growth','N/A'))} | 盈利增速:{esc(item.get('Earnings_Growth','N/A'))}</p>
<p><span class=\"highlight-label bg-blue\">📊 技术结构:</span>技术:{esc(item.get('Technical_Score_25',0))}/25 | 风险/流动性:{esc(item.get('Risk_Liquidity_Score',0))}/20 | MA20:{esc(fmt(item.get('MA20'),2))} | MA50:{esc(fmt(item.get('MA50'),2))} | MA20斜率5日:{esc(fmt(item.get('MA20_Slope_Pct_5D'),3))}% | Sector RS20D:{esc(fmt(item.get('Sector_RS_20D_Pct'),2))}%</p>
<p><span class=\"highlight-label bg-orange\">⚠️ 事件/市场:</span>事件分:{esc(item.get('Event_Score',0))}/20 | Sector:{esc(item.get('Sector','N/A'))} | Market Regime:{esc(item.get('Market_Regime','N/A'))} | VIX:{esc(fmt(item.get('VIX'),2))} | 周期共振:{esc(item.get('周期共振','N/A'))}</p>
<p><span class=\"highlight-label bg-purple\">🧠 {SCAN_RUN_MODE_LABEL}结论:</span>{esc(conclusion)}</p>
<p><span class=\"highlight-label bg-purple\">🚀 主要催化:</span>{esc(catalyst)}</p>
<p><span class=\"highlight-label bg-purple\">⚠️ 主要风险:</span>{esc(risk)}</p>
<p><span class=\"highlight-label bg-purple\">🛑 失效条件:</span>{esc(invalidation)}</p>
<p><span class=\"highlight-label bg-orange\">🛡️ 动态风控:</span>{'观察，不执行持仓止损' if tag == 'Observation' else f'持有:{esc(item.get("Hold_Period","动态持有"))} | 移动止损:{esc(stop)}'} | 依据:MA20/MA50 + ATR + MACD/KDJ</p>
<p><span class=\"highlight-label bg-blue\">🕒 数据时间:</span>技术K线={esc(item.get('Technical_Date','N/A'))} | 运行模式={SCAN_RUN_MODE_LABEL} | 盘前状态={esc(item.get('Premarket_Status_Display') or 'N/A')} | 盘前报价={esc(item.get('Premarket_AsOf_ET') or 'N/A')} | 新闻快照={esc(item.get('News_AsOf_ET') or 'N/A')}</p>
<p style=\"color:#607d8b;font-size:13px;\"><b>程序校验：</b>{'Observation 仅作跟踪，不计入实际持仓；不会与 Core 重复。' if tag == 'Observation' else 'Core 与 pending 使用同一程序候选集合；候选池外 AI 推荐自动剔除。'}</p>
</div>
"""


    core_cards = [render_meta(x, "Core_Dragon") for x in core_items]
    obs_cards = [render_meta(x, "Observation") for x in obs_items]

    verified_block = (
        '<h2>👑 核心精选（程序校验 Top 1-5）</h2>'
        + ("".join(core_cards) if core_cards else '<div class="header-card"><h3>今日没有达到 Core 硬门槛的新增标的</h3></div>')
        + '<div style="background:#eef7ee;border-left:5px solid #2e7d32;padding:10px 14px;margin:12px 0 20px 0;border-radius:6px;color:#2e7d32;">🔒 Core 与 Observation 已由程序最终集合重建，同一 Ticker 只能进入一个栏目。</div>'
        + '<h2 style="color:#e65100;border-bottom:2px solid #e65100;padding-bottom:5px;">👀 Observation 观察池（程序校验 Rank 6-12）</h2>'
        + ("".join(obs_cards) if obs_cards else '<div class="header-card"><h3>今日没有达到 Observation 硬门槛的标的</h3></div>')
        + '<div class="compare-card"><b>说明：</b>Observation 是有效 Scan 推荐，会持续进入 Review 绩效统计，但不是实际持仓；任何已进入 Core 的 Ticker 都不会再次出现在 Observation。</div>'
    )

    # 截断原 AI 的股票推荐区，保留上方宏观/Regime/总结内容与后续“诱多对照组”等内容。
    start_candidates = [ai_html.find("<h2>👑 核心精选 Top 1-5</h2>"), ai_html.find("核心精选 Top 1-5")]
    starts = [x for x in start_candidates if x >= 0]
    if not starts:
        return ai_html + "\n" + verified_block
    start = min(starts)

    trap_text = ai_html.find("诱多对照组", start)
    trap_start = -1
    if trap_text > start:
        trap_start = ai_html.rfind('<div class="trap-card"', start, trap_text + 1)
        if trap_start < 0:
            trap_start = ai_html.rfind('<div', start, trap_text + 1)
    tail = ai_html[trap_start:] if trap_start > start else ""
    return ai_html[:start] + verified_block + "\n" + tail


# ==================== 16. HTML 样式 ====================
def build_full_email_html(ai_html):
    # Review 风控提醒必须确定性展示，不能依赖 AI 自己决定是否输出。
    review_risk_text, review_triggered, review_near = get_review_risk_linkage_warning()
    review_banner = build_review_risk_banner_html(review_risk_text, review_triggered, review_near)
    style = """
    <style>
    body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;background:#f0f2f5;padding:20px;color:#2c3e50;line-height:1.7}
    .container{max-width:1000px;margin:0 auto;background:#fff;padding:35px;border-radius:12px;box-shadow:0 10px 30px rgba(0,0,0,.08)}
    .header-card{background:#e3f2fd;border-left:6px solid #1565c0;padding:22px;margin-bottom:25px;border-radius:8px}
    .top-card{padding:25px;margin-bottom:30px;border-radius:10px;background:#fafafa;border:1px solid #e0e0e0;border-left:6px solid #78909c}
    .core-card{border-left-color:#d32f2f;background:#fffcfc}
    .compare-card{border-left:5px solid #ff9800;background:#fffdf7;padding:25px;margin-bottom:25px;border-radius:10px}
    .trap-card{border-left:5px solid #607d8b;background:#fbfcfe;padding:25px;margin-bottom:25px;border-radius:10px}
    .top-title{font-size:20px;font-weight:800;border-bottom:1px dashed #cfd8dc;padding-bottom:10px;margin-bottom:15px}
    .review-risk-banner{background:#fff3e0;border:1px solid #ffcc80;border-left:6px solid #ef6c00;padding:18px 20px;margin:0 0 25px 0;border-radius:8px}
    .highlight-label{display:inline-block;font-weight:bold;color:#fff;padding:3px 8px;border-radius:4px;margin-right:6px;font-size:13px}
    .bg-red{background:#d32f2f}.bg-green{background:#2e7d32}.bg-blue{background:#1976d2}.bg-teal{background:#00897b}.bg-orange{background:#e64a19}.bg-purple{background:#6a1b9a}
    </style>
    """
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'>{style}</head><body><div class='container'><h1>🎯 宏观驱动美股波段内参：{TARGET_REGION}</h1>{review_banner}{ai_html}<p style='text-align:center;color:#999;font-size:12px'>[END_OF_QUANT_REPORT]</p></div></body></html>"

# ==================== 17. 期权策略 ====================
def safe_float(value, default=None):
    """期权/HTML层的安全数值转换。"""
    if value is None:
        return default
    try:
        if isinstance(value, bool):
            return float(value)
        if pd.isna(value):
            return default
    except Exception:
        pass
    try:
        text = str(value).strip().replace(",", "")
        if not text:
            return default
        if text.startswith("$"):
            text = text[1:]
        if text.endswith("%"):
            text = text[:-1]
        return float(text)
    except Exception:
        return default


def clean_text(value, default=""):
    """HTML/报告层安全文本转换。"""
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except Exception:
        pass
    text = str(value).strip()
    return text if text else default


def generate_option_recommendations(chosen_items):
    """仅为本次新产生的 Core_Dragon 生成可验证期权策略。"""
    created = []
    for item in chosen_items:
        if item.get("Tag") != "Core_Dragon":
            continue
        try:
            if append_option_strategy(item):
                created.append(item)
        except Exception as e:
            print(f"⚠️ {item.get('Ticker','')} 期权策略生成失败：{e}")
    print(f"🎯 Scan→Option 联动：{len(created)} 笔")
    # Scan 邮件只展示本次扫描新生成的期权建议，避免把旧期权重复冒充成今日推荐。
    recent = get_recent_option_recommendations(limit=50)
    today = today_us_str()
    today_records = [r for r in recent if str(r.get("EntryDate", ""))[:10] == today]
    return today_records, created


def _option_wall_text(row, side):
    """
    将期权 Wall 统一格式化为可解释文本。
    side: "call" / "put"
    优先真实 OI Wall；没有 OI 时明确显示成交量代理。
    """
    side = str(side or "").strip().lower()
    if side not in {"call", "put"}:
        return "N/A"

    prefix = "Call" if side == "call" else "Put"
    strike = safe_float(row.get(f"{prefix}Wall"))
    source = clean_text(row.get(f"{prefix}WallSource"), "NO_WALL_DATA").strip().lower()
    oi = safe_float(row.get(f"{prefix}WallOI"))
    vol = safe_float(row.get(f"{prefix}WallVolume"))

    if strike is None:
        return "N/A（OI/成交量均不可用）"

    if source in {"openinterest", "oi", "open_interest"}:
        oi_text = f"OI {int(oi):,}" if oi is not None else "OI N/A"
        return f"${strike:.2f}（{oi_text}；OI Wall）"

    if source == "volume_proxy" or (oi is None and vol is not None):
        vol_text = f"成交量代理 {int(vol):,}" if vol is not None else "成交量代理 N/A"
        return f"${strike:.2f}（{vol_text}；OI不可用）"

    return f"${strike:.2f}（来源：{html.escape(source)}）"


def build_option_recommendation_html(option_records):
    if not option_records:
        return (
            '<div style="background:#fff8e1;border:1px solid #ffe082;border-left:6px solid #ffb300;'
            'padding:18px;margin:0 0 25px 0;border-radius:8px;">'
            '<h2>🎲 美股期权实战策略</h2>'
            '<p>本次没有生成可验证的期权链策略。Short Put 只有在长期价值门槛、低位执行价、Delta、流动性和财报窗口均通过时才会出现；程序不会伪造报价。</p>'
            '</div>'
        )
    cards=[]
    for r in option_records:
        strategy=str(r.get("Strategy", "CALL_DEBIT_SPREAD"))
        short_put = strategy == "SHORT_PUT"
        spread = (f'{r.get("LongStrike")} / {r.get("ShortStrike")}' if r.get("ShortStrike") else f'{r.get("LongStrike") or r.get("Strike")}')
        if short_put:
            card=(
                '<div style="background:#f7fbf7;border:1px solid #c8e6c9;border-left:6px solid #2e7d32;padding:16px;margin:0 0 12px 0;border-radius:8px;">'
                f'<div style="font-size:17px;font-weight:800;">🛡️ {html.escape(str(r.get("Name", r.get("Ticker", ""))))} ({html.escape(str(r.get("Ticker", "")))})｜现金担保 Short Put</div>'
                f'<div><b>到期日：</b>{html.escape(str(r.get("Expiry","N/A")))}（{html.escape(str(r.get("DTE","N/A")))}天）　<b>执行价：</b>${html.escape(str(r.get("Strike","N/A")))}　<b>正股：</b>${html.escape(str(r.get("UnderlyingPrice","N/A")))}</div>'
                f'<div><b>卖出权利金：</b>${html.escape(str(r.get("PremiumCollected","N/A")))}／股　<b>最大收益：</b>${html.escape(str(r.get("MaxProfit","N/A")))}　<b>最大风险：</b>${html.escape(str(r.get("MaxLoss","N/A")))}</div>'
                f'<div><b>有效接货价：</b>${html.escape(str(r.get("EffectiveEntry","N/A")))}　<b>现金担保：</b>${html.escape(str(r.get("CashSecured","N/A")))}　<b>盈亏平衡：</b>${html.escape(str(r.get("BreakEven","N/A")))}</div>'
                f'<div><b>权利金收益率：</b>{html.escape(str(r.get("PremiumYieldPct","N/A")))}%　<b>年化简单折算：</b>{html.escape(str(r.get("AnnualizedYieldPct","N/A")))}%　<b>Put Delta：</b>{html.escape(str(r.get("PutDelta",r.get("Delta","N/A"))))}</div>'
                f'<div><b>Call Wall：</b>{html.escape(_option_wall_text(r, "call"))}　<b>Put Wall：</b>{html.escape(_option_wall_text(r, "put"))}</div>'
                f'<div><b>长期价值门槛：</b>{html.escape(str(r.get("Reason","")))} </div>'
                f'<div><b>财报：</b>{html.escape(str(r.get("EarningsDate","未确认")))}　<b>事件距离：</b>{html.escape(str(r.get("EarningsDays","N/A")))}天</div>'
                '<div><b>指派纪律：</b>美国股票期权可提前指派；若到期价内，可能按执行价接收100股/张。只有愿意长期持有该股票时才采用。</div>'
                f'<div style="font-size:12px;color:#607d8b;">Put Wall来源：{html.escape(str(r.get("PutWallSource") or "无有效OI"))}；Call Wall来源：{html.escape(str(r.get("CallWallSource") or "无有效OI"))}</div>'
                '</div>'
            )
        else:
            spread=(f'{r.get("LongStrike")} / {r.get("ShortStrike")}' if r.get("ShortStrike") else f'{r.get("LongStrike")}')
            card=(
                '<div style="background:#fafafa;border:1px solid #e0e0e0;border-left:6px solid #7b1fa2;padding:16px;margin:0 0 12px 0;border-radius:8px;">'
                f'<div style="font-size:17px;font-weight:800;">🎯 {html.escape(str(r.get("Name", r.get("Ticker", ""))))} ({html.escape(str(r.get("Ticker", "")))})｜{html.escape(strategy)}</div>'
                f'<div><b>到期日：</b>{html.escape(str(r.get("Expiry","N/A")))}（{html.escape(str(r.get("DTE","N/A")))}天）　<b>执行价：</b>{html.escape(str(spread))}</div>'
                f'<div><b>权利金：</b>${html.escape(str(r.get("NetDebit","N/A")))}／股　<b>最大风险：</b>${html.escape(str(r.get("MaxLoss","N/A")))}　<b>盈亏平衡：</b>${html.escape(str(r.get("BreakEven","N/A")))}</div>'
                f'<div><b>Delta：</b>{html.escape(str(r.get("Delta","N/A")))}　<b>IV：</b>{html.escape(str(r.get("IV","N/A")))}　<b>IV状态：</b>{html.escape(str(r.get("IV_Regime","N/A")))}</div>'
                f'<div><b>Call Wall：</b>{html.escape(_option_wall_text(r, "call"))}　<b>Put Wall：</b>{html.escape(_option_wall_text(r, "put"))}</div>'
                f'<div><b>财报：</b>{html.escape(str(r.get("EarningsDate","未确认")))}　<b>事件距离：</b>{html.escape(str(r.get("EarningsDays","N/A")))}天</div>'
                f'<div><b>策略逻辑：</b>{html.escape(str(r.get("Reason","")))}</div>'
                '<div><b>仓位纪律：</b>1张起步；最大亏损以实际支付权利金为边界；若正股趋势破坏，Review重新评估。</div>'
                f'<div style="font-size:12px;color:#607d8b;">Put Wall来源：{html.escape(str(r.get("PutWallSource") or "无有效OI"))}；Call Wall来源：{html.escape(str(r.get("CallWallSource") or "无有效OI"))}</div>'
                '</div>'
            )
        cards.append(card)
    return ('<h2 style="color:#7b1fa2;border-bottom:2px solid #7b1fa2;padding-bottom:6px;">🎲 美股期权实战策略</h2>'
            '<p style="color:#607d8b;">Wall 优先使用真实 Open Interest；若 OI 不可用，则使用同一期权链的成交量最高执行价作为“成交量代理 Wall”，并明确标注来源；不会再用最低执行价冒充 Wall。</p>'
            + ''.join(cards))


# ==================== AI 文本持久化缓存 ====================
# Dashboard 云端导出（dashboard_export.py）在 GitHub Actions 上运行、不调用 GPT。
# 因此本地 scan 生成 AI 六段文本后，必须按 Ticker Upsert 到 ai_text_cache.csv 并随
# scan.yml 提交推送，云端才能按 Ticker 回填完整六段；缓存查不到才显示 pending。
AI_TEXT_CACHE_FILE = "ai_text_cache.csv"
AI_TEXT_CACHE_COLS = [
    "Ticker", "Update_Date",
    "AI_industry_logic", "AI_news_cn", "AI_premarket_conclusion",
    "AI_catalysts", "AI_risks", "AI_invalidation",
]

AI_STATUS_FILE = "ai_run_manifest.json"

def write_ai_status(status, success=0, missing=0, error="", generated_at=None, scan_date=None, requested=None, model=None):
    import json as _json
    from datetime import datetime as _dt, timezone as _tz
    doc = {"status": status, "last_scan_date": scan_date or _dt.now(_tz.utc).date().isoformat(),
           "last_scan_at": _dt.now(_tz.utc).isoformat(), "ai_generated_at": generated_at,
           "requested": int(requested if requested is not None else success + missing),
           "success": int(success), "missing": int(missing), "last_error": error or "",
           "model": model or TARGET_MODEL}
    try:
        _json.dump(doc, open(AI_STATUS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception as exc:
        print("AI status write failed: %s: %s" % (type(exc).__name__, exc))



def upsert_ai_text_cache(items, path=AI_TEXT_CACHE_FILE):
    """把本次已生成的 AI 六段文本按 Ticker Upsert 进持久化缓存。

    规则（与 Dashboard 零伪造原则一致）：
    - 只搬运 enrich_verified_items_with_ai_details() 已生成的真实文本，不改写/不摘要；
    - 某 Ticker 本次六段全为空 -> 跳过，绝不用空值覆盖缓存里的旧文本；
    - 单段为空 -> 保留缓存中该段的旧文本（部分更新，不整行清空）；
    - 使用 csv 模块正确转义，保留文本中的逗号与换行。
    返回本次写入/更新的 Ticker 数。
    """
    import csv as _csv

    updates = {}
    for item in items:
        ticker = str(item.get("Ticker", "") or "").strip().upper()
        if not ticker:
            continue
        texts = {c: str(item.get(c, "") or "").strip() for c in AI_TEXT_CACHE_COLS[2:]}
        if not any(texts.values()):
            continue
        updates[ticker] = texts
    if not updates:
        return 0

    rows = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    t = (r.get("Ticker") or "").strip().upper()
                    if t:
                        rows[t] = dict(r)
        except Exception as e:
            print(f"⚠️ 读取 {path} 失败（将以本次内容重建）：{e}")

    today = today_us_str()
    for ticker, texts in updates.items():
        old = rows.get(ticker) or {}
        merged = {"Ticker": ticker, "Update_Date": today}
        for col in AI_TEXT_CACHE_COLS[2:]:
            merged[col] = texts[col] or (old.get(col) or "")
        rows[ticker] = merged

    with open(path, "w", encoding="utf-8", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=AI_TEXT_CACHE_COLS, quoting=_csv.QUOTE_MINIMAL)
        w.writeheader()
        for ticker in sorted(rows):
            w.writerow({k: (rows[ticker].get(k) or "") for k in AI_TEXT_CACHE_COLS})
    return len(updates)


# ---------------------------------------------------------------------------
# AI Snapshot 历史快照（第 4 步）
#
# 背景：upsert_ai_text_cache() 的唯一键只有 Ticker，MGM 在 2026-09-10(Observation)
# 与 2026-09-22(Core) 两次推荐会互相覆盖，历史 AI 观点永久丢失。
# 因此新增 ai_snapshot.csv，唯一键 = Ticker|Rec_Date|Tag，每次推荐保存一条独立快照。
#
# 铁律：
# - 不新增任何 GPT 调用：只搬运 enrich_verified_items_with_ai_details() 已生成的文本；
# - 只新增 / 更新同一个 Snapshot_ID，绝不按 Ticker 覆盖旧快照；
# - 旧 ai_text_cache.csv 保留不动（当前 stocks[].ai 展示链路仍依赖它），
#   只能迁移为 legacy 快照（Rec_Date="" / Tag=""），绝不猜测它属于哪次推荐。
# ---------------------------------------------------------------------------
AI_SNAPSHOT_FILE = "ai_snapshot.csv"
AI_SNAPSHOT_COLS = [
    "Snapshot_ID", "Ticker", "Rec_Date", "Tag", "Snapshot_Type", "Update_Date",
    "AI_industry_logic", "AI_news_cn", "AI_premarket_conclusion",
    "AI_catalysts", "AI_risks", "AI_invalidation",
]
AI_SNAPSHOT_TEXT_COLS = AI_SNAPSHOT_COLS[6:]


def make_snapshot_id(ticker, rec_date, tag):
    """Snapshot 唯一键：Ticker|Rec_Date|Tag（与 review 事件主键 Ticker+Rec_Date+Tag 同构）。"""
    return "|".join([
        str(ticker or "").strip().upper(),
        str(rec_date or "").strip(),
        str(tag or "").strip(),
    ])


def _persist_candidate_snapshots(candidates, trade_date):
    """每日追加全部候选的因子快照（只记录，不评分、不改任何评分逻辑）。

    文件：candidate_factor_snapshots.csv（追加写；首行写表头）
    字段：Date, Ticker, Tag, Final_Score, Quant_Score, AI_Score,
          RSI, MACD, ATR_Pct, MA20, MA50, Price, Market_Regime
    空候选列表 → 不写文件（不产生空表头）。
    """
    import csv as _csv
    import os as _os
    if not candidates:
        return
    cols = ["Date", "Ticker", "Tag", "Final_Score", "Quant_Score", "AI_Score",
            "RSI", "MACD", "ATR_Pct", "MA20", "MA50", "Price", "Market_Regime"]
    rows = []
    for c in candidates:
        rows.append({
            "Date": trade_date,
            "Ticker": c.get("Ticker") or c.get("ticker") or "",
            "Tag": c.get("Tag") or c.get("tag") or "",
            "Final_Score": c.get("Final_Score") or "",
            "Quant_Score": c.get("Quant_Score") or "",
            "AI_Score": c.get("AI_Score") or "",
            "RSI": c.get("RSI") or "",
            "MACD": c.get("MACD") or "",
            "ATR_Pct": c.get("ATR_Pct") or "",
            "MA20": c.get("MA20") or "",
            "MA50": c.get("MA50") or "",
            "Price": c.get("Price") or c.get("Close_Price") or "",
            "Market_Regime": c.get("Market_Regime") or "",
        })
    file_exists = _os.path.exists(CANDIDATE_SNAPSHOT_FILE)
    with open(CANDIDATE_SNAPSHOT_FILE, "a", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=cols)
        if not file_exists:
            w.writeheader()
        w.writerows(rows)
    print(f"   📝 候选因子快照已追加：{len(rows)} 条 → {CANDIDATE_SNAPSHOT_FILE}")


def upsert_ai_snapshot(items, rec_date=None, path=AI_SNAPSHOT_FILE):
    """把本次 Scan 已生成的 AI 六段按 (Ticker, Rec_Date, Tag) 写入历史快照。

    规则（与 Dashboard 零伪造原则一致）：
    - 只搬运 enrich_verified_items_with_ai_details() 已生成的真实文本，不改写/不摘要；
    - 同一个 Snapshot_ID 重复运行 Scan -> 覆盖同一条（始终只有 1 条），不产生 _1 / _2；
    - 不同 Snapshot_ID（同 Ticker 不同日期 / 不同 Tag）-> 新增，绝不按 Ticker 覆盖；
    - 某条六段全为空 -> 跳过，绝不用空值覆盖已有快照文本。
    返回本次写入/更新的 Snapshot 数。
    """
    import csv as _csv

    if not rec_date:
        rec_date = today_us_str()

    updates = {}
    for item in items:
        ticker = str(item.get("Ticker", "") or "").strip().upper()
        if not ticker:
            continue
        texts = {c: str(item.get(c, "") or "").strip() for c in AI_SNAPSHOT_TEXT_COLS}
        if not any(texts.values()):
            continue
        tag = str(item.get("Tag", "") or "").strip()
        sid = make_snapshot_id(ticker, rec_date, tag)
        updates[sid] = {"Ticker": ticker, "Rec_Date": rec_date, "Tag": tag, "texts": texts}
    if not updates:
        return 0

    rows = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    sid = str(r.get("Snapshot_ID") or "").strip()
                    if sid:
                        rows[sid] = dict(r)
        except Exception as e:
            print(f"⚠️ 读取 {path} 失败（将以本次内容重建）：{e}")

    today = today_us_str()
    for sid, payload in updates.items():
        old = rows.get(sid) or {}
        merged = {
            "Snapshot_ID": sid,
            "Ticker": payload["Ticker"],
            "Rec_Date": payload["Rec_Date"],
            "Tag": payload["Tag"],
            "Snapshot_Type": "scan",
            "Update_Date": today,
        }
        # 单段为空时保留该 Snapshot 内已有的旧文本（部分更新，不整行清空）
        for col in AI_SNAPSHOT_TEXT_COLS:
            merged[col] = payload["texts"][col] or (old.get(col) or "")
        rows[sid] = merged

    with open(path, "w", encoding="utf-8", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=AI_SNAPSHOT_COLS, quoting=_csv.QUOTE_MINIMAL)
        w.writeheader()
        for sid in sorted(rows):
            w.writerow({k: (rows[sid].get(k) or "") for k in AI_SNAPSHOT_COLS})
    return len(updates)


def migrate_legacy_ai_cache(path=AI_SNAPSHOT_FILE, cache_path=AI_TEXT_CACHE_FILE):
    """把只有 Ticker、无法识别日期的旧 ai_text_cache.csv 迁移为 legacy 快照。

    迁移结果 Rec_Date="" / Tag="" / Snapshot_Type=legacy：
    只代表「该股票曾经生成过的旧 AI 文本」，绝不绑定到任何历史推荐日期或 Tag，
    因此天然不会被 Review 历史事件（Rec_Date 必非空）匹配到。
    旧 ai_text_cache.csv 一律保留不删除。
    本函数幂等：已存在同 Snapshot_ID 的 legacy 行不会重复写入。
    返回本次新增的 legacy 条数。
    """
    import csv as _csv

    if not os.path.exists(cache_path):
        return 0

    rows = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    sid = str(r.get("Snapshot_ID") or "").strip()
                    if sid:
                        rows[sid] = dict(r)
        except Exception as e:
            print(f"⚠️ 读取 {path} 失败（将以本次内容重建）：{e}")
            rows = {}
    try:
        with open(cache_path, "r", encoding="utf-8-sig", newline="") as f:
            cache_rows = [r for r in _csv.DictReader(f) if (r.get("Ticker") or "").strip()]
    except Exception as e:
        print(f"⚠️ legacy 迁移读取 {cache_path} 失败（已跳过，不影响主流程）：{e}")
        return 0

    added = 0
    for r in cache_rows:
        ticker = str(r.get("Ticker") or "").strip().upper()
        if not ticker:
            continue
        sid = make_snapshot_id(ticker, "", "")     # TICKER|| ：无日期、无 Tag
        if sid in rows:
            continue
        texts = {c: str(r.get(c) or "").strip() for c in AI_SNAPSHOT_TEXT_COLS}
        if not any(texts.values()):
            continue
        row = {
            "Snapshot_ID": sid,
            "Ticker": ticker,
            "Rec_Date": "",
            "Tag": "",
            "Snapshot_Type": "legacy",
            "Update_Date": str(r.get("Update_Date") or "").strip(),
        }
        for c in AI_SNAPSHOT_TEXT_COLS:
            row[c] = texts[c]
        rows[sid] = row
        added += 1

    if added:
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=AI_SNAPSHOT_COLS, quoting=_csv.QUOTE_MINIMAL)
            w.writeheader()
            for sid in sorted(rows):
                w.writerow({k: (rows[sid].get(k) or "") for k in AI_SNAPSHOT_COLS})
    return added


def legacy_migration_needed(snapshot_existed_before_run, cache_existed_before_run):
    """判定本次 Scan 是否允许执行 legacy 迁移。

    legacy 的语义只有一个：「无法知道推荐日期和 Tag 的历史旧 AI 文本」。
    因此它必须是【一次性兼容旧数据】的动作，而不是每日常规流程。

    只有同时满足才允许迁移：
      · 本次 Scan 开始前 ai_snapshot.csv 还不存在  —— 说明还没做过兼容迁移；
      · 本次 Scan 开始前 ai_text_cache.csv 已经存在 —— 说明确实有历史旧数据可迁。

    为什么必须卡这两个条件（2026-09-28 run #142 的真实教训）：
      旧实现把 migrate_legacy_ai_cache() 放在 upsert_ai_text_cache() 之后，
      导致本次 Scan 刚写入 ai_text_cache.csv 的 9 条新 AI 文本被当成「历史旧文本」
      迁移成了 9 条 VLO|| / GNRC|| 之类的 legacy —— 语义完全错误。
    迁移点必须位于任何写入之前，且由这两个「开始前」的标志位门控。
    """
    return (not snapshot_existed_before_run) and bool(cache_existed_before_run)


# ==================== Feature: AI 目标持仓（ENABLE_TARGET_FILE，默认关闭）====================
# 落盘逻辑在 portfolio_target.py（纯函数，可单测）；scan 仅在 flag=1 时调用，失败不阻断主流程。
from portfolio_target import build_portfolio_target_rows, write_portfolio_target_csv

# ==================== 主程序 ====================
if __name__ == "__main__":
    # --- 运行时模型使用记录（dashboard runtime 条展示「中转站实际返回了什么模型」）---
    # 用 atexit 而不是在文件末尾写：scan 是顶层脚本，中途有多处提前退出/异常路径，
    # atexit 保证「成功 / 抛异常 / exit()」任何一条路径都落盘 —— 失败场景才是最需要看模型的。
    set_context("scan")
    atexit.register(write_model_usage, ".", "scan")

    # --- AI Snapshot legacy 迁移（一次性兼容旧数据，必须在任何写入之前完成）-------
    # 先记录两个「本次 Scan 开始前」的事实，再据此决定是否迁移：
    #   snapshot_existed_before / cache_existed_before
    # legacy 只代表「无法知道推荐日期和 Tag 的历史旧 AI 文本」，
    # 本次 Scan 刚生成的 AI 文本绝不能变成 legacy。
    # 放在最开头保证迁移读到的一定是 Scan 开始前的旧 ai_text_cache.csv，
    # 不会读到本次 upsert_ai_text_cache() 刚写进去的新文本。
    snapshot_existed_before = os.path.exists(AI_SNAPSHOT_FILE)
    cache_existed_before = os.path.exists(AI_TEXT_CACHE_FILE)
    if legacy_migration_needed(snapshot_existed_before, cache_existed_before):
        try:
            legacy_n = migrate_legacy_ai_cache()
            if legacy_n:
                print(f"🗂️ 旧 AI 缓存已迁移为 legacy 快照 {legacy_n} 条 -> {AI_SNAPSHOT_FILE}")
            else:
                print("ℹ️ 旧 AI 缓存无可迁移内容（六段均为空），跳过 legacy 迁移。")
        except Exception as e:
            print(f"⚠️ legacy 迁移失败（不影响主流程）：{type(e).__name__}: {e}")
    elif snapshot_existed_before:
        print("ℹ️ ai_snapshot.csv 已存在，跳过 legacy 迁移（一次性兼容，不重复执行）")
    else:
        print("ℹ️ Scan 开始前无历史 ai_text_cache.csv，无需 legacy 迁移")

    macro_news = get_latest_macro_news()
    megacap_news = get_megacap_breaking_news()
    key_people_news = get_key_people_policy_news(macro_news)
    preliminary_news = macro_news
    if megacap_news:
        preliminary_news += "\n\n【Mega-Cap 最新动态】\n" + megacap_news
    if key_people_news:
        preliminary_news += "\n\n【重要人物讲话/政策预期】\n" + key_people_news
    economic_text, economic_structured = get_us_economic_data(preliminary_news)
    combined_news = preliminary_news
    if economic_text:
        combined_news += "\n\n【结构化美国经济数据】\n" + economic_text

    macro_market = get_macro_market_data()
    sector_text = get_us_sector_performance()

    # Regime Gate：真正进入决策流程；人物讲话 + 经济数据 + 价格三者共同确认
    event_regime = build_event_regime_gate(
        combined_news, macro_market, sector_text,
        key_people_text=key_people_news, economic_text=economic_text
    )
    event_regime_text = format_event_regime_gate(event_regime)
    print(event_regime_text)

    client = ClawSocketClient(api_key=os.environ["CLAWSOCKET_API_KEY"], base_url=os.environ["CLAWSOCKET_BASE_URL"])

    # >>> Feature: 美股宏观板块（默认关闭；ENABLE_MACRO_PANEL=1 才落盘，失败不阻断 scan）>>>
    if macro_panel_enabled():
        try:
            write_macro_data(economic_structured, key_people_news, client, output_dir=".")
        except Exception as _macro_e:
            print(f"⚠️ [Macro] 宏观数据落盘失败（不影响 scan）：{type(_macro_e).__name__}: {_macro_e}")

    signal_analysis = analyze_market_signals(combined_news, client)
    signal_block = build_market_signal_text(signal_analysis)
    market_signal_text = signal_block[0] if signal_block else ""

    restricted_tickers, dropped_info, current_prices = pre_scan_portfolio_review(combined_news, macro_market)
    review_risk_text, review_triggered, review_near = get_review_risk_linkage_warning()
    restricted_tickers = set(restricted_tickers) | set(review_triggered)
    raw_tickers = get_scan_pool()
    pool_tickers = {t:n for t,n in raw_tickers.items() if t not in restricted_tickers}
    pool_data = build_stock_pool(pool_tickers)
    if not pool_data:
        print("⚠️ 今日扫描无有效标的：行情/技术数据不足，安全退出。")
        sys.exit(0)

    # 双价格口径：技术K线=最后完整常规交易日；当前参考=盘前最新成交。两者禁止混算。
    pool_data = apply_premarket_snapshot(pool_data)
    sector_tech_data = screen_technical_setups(pool_data)
    pool_data = enrich_pool_with_fundamentals(pool_data, limit=120)
    pool_data = enrich_pool_with_news(pool_data)
    market_ctx = get_market_regime_context()
    pool_data = apply_market_context_to_pool(pool_data, market_ctx)
    for _item in pool_data:
        score_candidate_quality(_item, market_ctx)

    # Quant Factor Lab：保存完整候选池引用（gate 会原地给每项标记 Gate_Status），
    # 这样快照能记录"全候选池 + 每项是否过 gate"，避免只保留最终 Core/Observation 的 selection bias。
    snapshot_pool = pool_data
    pool_data = apply_entry_quality_gate(pool_data, market_ctx, event_regime)

    # >>> Scan 角色重定义：读持仓 + 严筛候选（零 token 硬筛），收缩 AI 输入到 ≤7 只
    # 持仓(~4) 强制纳入 AI 分析（每日重评分，支撑「评分崩塌 <60」规则）；
    # 严筛候选(≤3) 评分≥90 & R/R≥2.0 & 2%≤止损距离≤5% & ≤1只/板块。
    # 仅在编排层做网络(kline)/AI 调用；严筛与 R/R 计算本身是纯函数（见上方定义）。
    redef_positions = load_positions(POSITIONS_CSV_PATH)  # list[str] 持仓 Ticker
    redef_held = {t.upper() for t in redef_positions}
    # 严筛需要每只候选的「前20日高点」目标价（来自已完成日线 High 序列，网络只读）
    for _it in (pool_data or []):
        _t = str(_it.get("Ticker", "")).upper()
        if _t in redef_held:
            _it["target_price"] = None  # 持仓走每日重评分，不参与候选严筛
            continue
        try:
            _kdf = get_kline_data(_it.get("Ticker"))
            # 2026-10-19：target 从「20日高点」改为「ATR 外推」。
            # 原定义（20日高点）目标涨幅仅 0~3%，与 5% 止损不匹配，R/R 恒 < 0.5，
            # 导致严筛永久 0 通过（实测 17/17 被 R/R 淘汰）。新定义使目标涨幅 = 3.5×ATR，
            # 与 5% 止损形成合理 R/R（中位约 1.9）。k=3.5 经 2026-10-19 真实数据扫描：
            # 出货约 3 只/天，落在合理区间（k=3.0→1 只、k=4.0→7 只）。
            _atr_pct = float(_it.get("ATR_Pct", 0) or 0)
            _px = float(_it.get("Price", 0) or 0)
            if _atr_pct > 0 and _px > 0:
                _it["target_price"] = _px * (1 + 3.5 * _atr_pct / 100.0)
            else:
                _it["target_price"] = None
        except Exception:
            _it["target_price"] = None
    redef_eligible = [x for x in (pool_data or []) if str(x.get("Ticker", "")).upper() not in redef_held]
    redef_candidates = strict_filter(redef_eligible)
    ai_input = build_ai_input(pool_data, redef_positions, redef_candidates)
    print(f"🔎 [角色重定义] 持仓={len(redef_positions)} / 严筛候选={len(redef_candidates)} "
          f"/ AI输入={len(ai_input)}（旧：全闸口池 {len(pool_data or [])} 只）")

    # ---- Quant 契约告警（只读比对 + 日志；绝不改值、绝不改数据源、绝不阻断落盘）----
    # 契约：Technical_Date = 最后完整常规交易日（见 quant_factor_price.py:10-16）。
    # 2026-10-07 首份真实数据曾出现 Technical_Date=2026-10-05 而理论值为 2026-10-06，
    # 即契约未兑现。此处把该隐性偏差变成每日可见的显性信号，供后续判定是否为系统性滞后。
    try:
        _cutoff = _last_completed_regular_date_us(get_scan_asof_us())
        _known_dates = []
        if os.path.exists(QUANT_PRICE_HISTORY_FILE):
            _ph = pd.read_csv(QUANT_PRICE_HISTORY_FILE, dtype=str, keep_default_na=False)
            if "Date" in _ph.columns:
                _known_dates = sorted({str(x).strip() for x in _ph["Date"] if str(x).strip()})
        _t_dates = sorted({str(x.get("Technical_Date") or "").strip()
                           for x in snapshot_pool
                           if str(x.get("Technical_Date") or "").strip()})
        _diag = check_technical_date_contract(
            _t_dates[-1] if _t_dates else None,
            _cutoff,
            trading_dates=_known_dates,
        )
        if _diag.get("status") in {"STALE", "INVALID_SESSION_DATE", "NO_REFERENCE"}:
            print("⚠️ [Quant Factor Lab][契约] " + _diag["message"])
        else:
            print(f"[Quant Factor Lab][契约] Technical_Date={_t_dates[-1] if _t_dates else None} "
                  f"理论={_diag.get('expected_date')} status={_diag.get('status')} "
                  f"gap={_diag.get('gap_trading_days')}")
    except Exception as _cw_e:
        print(f"⚠️ [Quant Factor Lab] 契约告警校验异常（不影响落盘）："
              f"{type(_cw_e).__name__}: {_cw_e}")

    try:
        write_factor_snapshot(snapshot_pool, QUANT_FACTOR_SNAPSHOT_FILE, today_us_str())
    except Exception as _qf_e:
        print(f"⚠️ [Quant Factor Lab] 因子快照写入失败（不影响主流程）：{type(_qf_e).__name__}: {_qf_e}")

    if not pool_data:
        print("⚠️ 今日硬门槛后暂无合格新标的：技术/市场/评分未达准入，不凑数。")
        sys.exit(0)

    # 将 Regime Gate 硬回避行业转成 AI 明确的硬约束文字
    gate_hard = (event_regime or {}).get("hard_avoid_sectors", [])
    gate_text = event_regime_text + "\n当前硬回避行业必须阻止进入Top1-5：" + (", ".join(gate_hard) if gate_hard else "无")

    ai_html = generate_ai_report(
        ai_input,
        combined_news,
        macro_market,
        dropped_info,
        gate_text,
        sector_tech_data,
        gate_text,
        event_regime,
        market_signal_text,
        key_people_news,
        economic_text,
    )

    chosen = match_pool_to_report(ai_input, ai_html, DEFAULT_STOP_LOSS_PCT, event_regime)
    _hist = pd.read_csv("trade_history.csv", keep_default_na=False, dtype=str) \
        if os.path.exists("trade_history.csv") else None
    hard_blocked = set(restricted_tickers) | set(review_triggered)
    _by_status, _block_stats = build_hard_blocked(_hist, today_us_str())
    hard_blocked = hard_blocked & _by_status      # P2 分级收窄：仅风险类退出在冷却期内
    print(f"[风险封锁] 合计 {len(hard_blocked)} 只，分类：{_block_stats}")
    if hard_blocked:
        before_block = len(chosen)
        chosen = [x for x in chosen if str(x.get("Ticker","")).upper() not in hard_blocked]
        if before_block != len(chosen):
            print(f"🚫 [最终风控复核] 剔除 {before_block-len(chosen)} 只昨日已退出/当前受限标的：{', '.join(sorted(hard_blocked))}")

    # 安全兜底：绝不再用旧的“技术 Top10 强行凑 Core”逻辑绕过硬门槛。
    # match_pool_to_report 已经对所有程序候选执行统一 Core/Observation 准入。
    if not chosen:
        print("⚠️ 程序候选经过硬门槛后没有达到 Core/Observation 最低线，不凑数。")

    # 第二层最终解释：只对真正入账的 Core/Observation 生成中文产业链、新闻核查、盘前结论与风控解释。
    # ★ F1：六段文本生成必须覆盖【持仓】——风控只决定「入账」，
    #   不应剥夺 scan.py:3986 承诺的「持仓每日重评分」。
    #   持仓在下游 :4119 仍会被剔除（pending CSV 只写新推荐，语义不变）。
    _chosen_after_risk = list(chosen)                     # 入账语义：风控后（不变）
    _held_up = {str(t).upper() for t in (redef_positions or [])}
    _enrich_input = list(_chosen_after_risk)
    _seen_tk = {str(x.get("Ticker", "")).upper() for x in _chosen_after_risk}
    for _h in (ai_input or []):
        _tk = str(_h.get("Ticker", "")).upper()
        if _tk and _tk in _held_up and _tk not in _seen_tk:
            _h_copy = dict(_h)                      # 不修改原 dict
            for _f in ("Price", "Premarket_Price", "RSI", "ATR_Pct",
                       "Quant_Score", "AI_Score", "MA_Position_Pct", "Sector_RS_20D_Pct"):
                if _f in _h_copy and _h_copy[_f] is not None:
                    try:
                        _h_copy[_f] = float(_h_copy[_f])
                    except (ValueError, TypeError):
                        _h_copy[_f] = None
            _enrich_input.append(_h_copy)
            _seen_tk.add(_tk)
    chosen = _enrich_input                                # 供紧随其后的 enrich 调用使用
    _enriched = enrich_verified_items_with_ai_details(
        chosen,
        event_regime_text=event_regime_text,
        macro_market=macro_market,
    )

    # ★ 原方案第 4 步：恢复入账语义 —— chosen 只能含【风控后】的项。
    #   否则持仓项（池项，Price 为字符串）会流入下方 to_write 加工循环的
    #   item['Price']*(1+pct/100) -> TypeError（run #164 崩坏点 scan.py:4109）。
    _keep_tk = {str(x.get("Ticker", "")).upper() for x in _chosen_after_risk}
    chosen = [x for x in _enriched if str(x.get("Ticker", "")).upper() in _keep_tk]
    # ★ 持久化仍用全量（含持仓）
    _ai_persist_source = list(_enriched)
    _ai_persist = list(_ai_persist_source)
    log_file = "trade_history.csv"
    # ★ 防护：chosen 里的项必须是数值型 Price（防上游再次引入字符串）。
    _bad_tk = [str(_x.get("Ticker") or "?") for _x in chosen
               if _x.get("Price") is not None
               and not isinstance(_x.get("Price"), (int, float))]
    if _bad_tk:
        print("⚠️ [防御] chosen 中 %d 项 Price 类型异常，已跳过：%s"
              % (len(_bad_tk), ", ".join(_bad_tk)))
        chosen = [_x for _x in chosen
                  if _x.get("Price") is None or isinstance(_x.get("Price"), (int, float))]
    to_write = []
    for item in chosen:
        if item.get("Tag") not in {"Core_Dragon","Candidate","Observation"}:
            print(f"[Tag过滤] {item.get('Ticker')}: Tag={item.get('Tag')} 不入 pending")
            continue
        item = dict(item)
        if item.get("Tag") == "Core_Dragon":
            if not item.get("Hold_Period") or item.get("Hold_Period") in {"观望","N/A"}:
                item["Hold_Period"] = "动态持有"
            if not item.get("Stop_Loss") or item.get("Stop_Loss") in {"观望","N/A"}:
                atr = item.get("ATR_Pct",5.0)
                pct = -max(ATR_STOP_FLOOR_PCT,min(ATR_STOP_CEIL_PCT,atr*ATR_STOP_MULTIPLIER))
                item["Stop_Loss"] = f"${round(item['Price']*(1+pct/100),2)}"
            if not item.get("Score") or item.get("Score") in {"N/A","观望"}:
                # Final = 70% Quant + 30% AI；AI 缺失时不得用 60 顶替 —— 只能留空（fail-closed）
                _ai = item.get("AI_Score")
                _ai = None if _ai in (None, "", "N/A") else _ai
                try:
                    _ai = float(_ai)
                except Exception:
                    _ai = None
                item["Score"] = ("" if _ai is None else
                                 str(round(0.7*float(item.get("Quant_Score",0)) + 0.3*_ai, 1)))
        to_write.append(item)

    # ★ 方案 A：AI 持久化必须覆盖【持仓】。持仓此刻仍在 to_write 内，
    #   但下方 "跳过已在持仓中的标的" 会把它们剔除（那是为了不重复推荐）。
    #   因此在剔除之前先捕获一份，供 ai_snapshot / ai_text_cache 使用。
    # ★ F3：持久化输入取自 enrich 产物（含持仓），
    #   不再从 to_write 捕获（chosen 为空时它必定为空）。
    _ai_persist_source = list(_enriched)
    _ai_persist = list(_ai_persist_source)
    active_skipped = []
    active = set()
    if os.path.exists(log_file):
        try:
            old = pd.read_csv(log_file, keep_default_na=False, dtype=str)
            active_tags = {"Core_Double_Dragon", "Sub_Pioneer", "Core_Dragon"}
            active = (
                set(old.loc[old["Tag"].isin(active_tags), "Ticker"].astype(str).str.strip().str.upper())
                if "Tag" in old.columns else set()
            )
            before = len(to_write)
            active_skipped = [
                item for item in to_write
                if str(item.get("Ticker", "")).strip().upper() in active
            ]
            for item in active_skipped:
                print(
                    f"[pending去重/活跃持仓] {str(item.get('Ticker', '')).strip().upper()} "
                    f"Tag={item.get('Tag', '')} 已存在活跃持仓日志，跳过写入 pending"
                )
            for item in to_write:
                item["Ticker"] = str(item.get("Ticker", "")).strip().upper()
            to_write = [item for item in to_write if item["Ticker"] not in active]
            print(
                f"[pending去重统计] 输入={before} / 活跃持仓跳过={len(active_skipped)} "
                f"/ 最终to_write={len(to_write)}"
            )
        except Exception as e:
            print(f"⚠️ 持仓去重失败：{e}")
    if not to_write:
        print(
            f"[pending写入诊断] to_write=0；chosen={len(chosen)}，"
            f"活跃持仓跳过={len(active_skipped)}，当前没有待写入候选"
        )

    # 关键：先完成“实际入账集合”的确定，再用同一集合渲染邮件 Core。
    # 因此候选池外 AI 推荐、历史持仓去重等都不会再导致邮件与 pending 分裂。
    ai_html = build_verified_core_html(ai_html, to_write)

    if to_write:
        _pending_now = RUN_ASOF_US
        _pending_date = _pending_now.strftime("%Y-%m-%d")
        pending_file = f"us_stocks_pending_{_pending_now.strftime('%Y%m%d')}.csv"
        header_cols = [
            "Date","Ticker","Name","Tag","Technical_Date","Prev_Close","Premarket_Price","Premarket_Change_Pct","Premarket_AsOf_ET","Premarket_Status","Premarket_Source","News_AsOf_ET","RSI","Bias","技术评分","技术确认数","技术确认信号","估值评分","PE_TTM","PE_Forward","EPS_TTM","PB","Revenue_Growth","Earnings_Growth","ROE","Profit_Margin","Market_Cap","Avg_Dollar_Volume_20D","Fundamental_Score","Event_Score","Technical_Score_25","Risk_Liquidity_Score","Quant_Score","AI_Score","Final_Score","MACD金叉","周线共振","KDJ_J回升","量能放大","近5日放量阳线",
            "Hold_Period","Stop_Loss","Stop_Method","Score","Status","Scan_Ref_Price","ATR_Pct","周期共振","Sector_RS_20D_Pct","Market_Regime","VIX",
            # >>> Dashboard 阶段 C：把 enrich_verified_items_with_ai_details() 已生成的
            #     AI 六段文本原样持久化（不新增 GPT 调用、不改写、不摘要、不截断）
            "AI_industry_logic","AI_news_cn","AI_premarket_conclusion","AI_catalysts","AI_risks","AI_invalidation"
        ]
        new_pending_rows = []
        for item in to_write:
            vals = [
                _pending_date, item.get("Ticker",""), item.get("Name",""), item.get("Tag",""),
                item.get("Technical_Date",""), item.get("Prev_Close",item.get("Price","")), item.get("Premarket_Price",""), item.get("Premarket_Change_Pct",""), item.get("Premarket_AsOf_ET",""), item.get("Premarket_Status_Display",""), item.get("Premarket_Source",""), item.get("News_AsOf_ET",""),
                item.get("RSI",""), item.get("乖离率(%)",""), item.get("技术评分",0), item.get("技术确认数",0), ",".join(item.get("技术确认信号",[]) or []), item.get("估值评分",0),
                item.get("PE_TTM",""), item.get("PE_Forward",""), item.get("EPS_TTM",""), item.get("PB",""), item.get("Revenue_Growth",""), item.get("Earnings_Growth",""), item.get("ROE",""), item.get("Profit_Margin",""), item.get("Market_Cap",""), item.get("Avg_Dollar_Volume_20D",""),
                item.get("Fundamental_Score",0), item.get("Event_Score",0), item.get("Technical_Score_25",0), item.get("Risk_Liquidity_Score",0), item.get("Quant_Score",0), item.get("AI_Score",""), item.get("Final_Score",item.get("Score","")),
                item.get("MACD金叉",False), item.get("周线共振",False), item.get("KDJ_J回升",False), item.get("量能放大",False), item.get("近5日放量阳线",False), item.get("Hold_Period","动态持有"),
                item.get("Stop_Loss",""), item.get("Stop_Method","ATR初始保护"), item.get("Score",""), "pending", item.get("Price",item.get("Open_Price","")), item.get("ATR_Pct",""),
                item.get("周期共振",False), item.get("Sector_RS_20D_Pct",""), item.get("Market_Regime",""), item.get("VIX",""),
                # >>> Dashboard 阶段 C：AI 六段文本原样落盘（缺失即空字符串，不允许补写）
                item.get("AI_industry_logic",""), item.get("AI_news_cn",""), item.get("AI_premarket_conclusion",""),
                item.get("AI_catalysts",""), item.get("AI_risks",""), item.get("AI_invalidation","")
            ]
            safe_vals = [str(v).replace("\r"," ").replace("\n"," ").replace(","," ") for v in vals]
            if len(safe_vals) != len(header_cols):
                raise RuntimeError("pending header/value length mismatch: %d vs %d" % (len(header_cols), len(safe_vals)))
            new_pending_rows.append(dict(zip(header_cols, safe_vals)))

        try:
            _merge_stats = merge_pending_file(
                pending_file,
                new_pending_rows,
                header_cols,
                processed_path=pending_file + ".processed",
            )
        except PendingStoreError as _pending_err:
            print(f"::error::pending CSV 安全合并失败，拒绝覆盖原文件：{_pending_err}")
            sys.exit(1)

        _skipped_keys = set(_merge_stats.get("skipped_event_keys", []))
        if _skipped_keys:
            _before_skip = len(to_write)
            to_write = [
                x for x in to_write
                if (_pending_date, str(x.get("Ticker","")).upper(), str(x.get("Tag","")).strip())
                not in _skipped_keys
            ]
            print(f"ℹ️ [pending] {_before_skip - len(to_write)} 条已处理事件不再进入待审核队列")
        print(f"✅ 已合并 {len(new_pending_rows)} 条美股待确认记录：{pending_file} "
              f"（kept={_merge_stats.get('kept',0)} added={_merge_stats.get('added',0)} "
              f"updated={_merge_stats.get('updated',0)}）")

        # AI 文本持久化缓存：按 Ticker Upsert 到 ai_text_cache.csv，
        # 由 scan.yml 随 pending CSV 一并提交推送；云端 dashboard_export.py
        # 按 Ticker 直接回填完整六段，网页不再永远显示 pending。
        try:
            cached_n = upsert_ai_text_cache(to_write)
            if cached_n:
                print(f"🧠 AI 文本缓存已更新 {cached_n} 只 -> {AI_TEXT_CACHE_FILE}")
            else:
                print("⚠️ 本次无可写入的 AI 文本（六段均为空），缓存保持不变。")
        except Exception as e:
            print(f"⚠️ AI 文本缓存写入失败（不影响主流程）：{type(e).__name__}: {e}")

        # AI Snapshot 历史快照：按 (Ticker, Rec_Date, Tag) 永久保存本次已生成的六段，
        # 与按 Ticker 覆盖的 ai_text_cache.csv 明确分离。
        # 只搬运 enrich_verified_items_with_ai_details() 的产出，不新增任何 GPT 调用。
        try:
            # 注意：legacy 迁移不在这里 —— 它在 Scan 最开头（任何写入之前）一次性完成，
            # 否则本次刚写入 ai_text_cache.csv 的新 AI 文本会被误当成历史旧数据迁成 legacy。
            snap_n = upsert_ai_snapshot(to_write, rec_date=today_us_str())
            if snap_n:
                print(f"🧠 AI Snapshot 已保存 {snap_n} 条 -> {AI_SNAPSHOT_FILE}")
            else:
                print("⚠️ 本次无可写入的 AI 文本（六段均为空），Snapshot 保持不变。")
        except Exception as e:
            print(f"⚠️ AI Snapshot 写入失败（不影响主流程）：{type(e).__name__}: {e}")
    else:
        print("⚠️ 今日没有新增可入账推荐")
        try:
            _st_cnt = {}
            if _hist is not None and len(_hist) > 0 and hard_blocked:
                _m = _hist[_hist["Ticker"].astype(str).str.upper().isin(hard_blocked)]
                _last = _m.sort_values("Date").groupby("Ticker").tail(1)
                for _s, _c in _last["Status"].fillna("").astype(str).value_counts().items():
                    _st_cnt[str(_s).strip() or "(空)"] = int(_c)
            print(f"[诊断] session={_scan_session_state} "
                  f"pool={len(pool_data)} chosen={len(chosen)} "
                  f"hard_blocked={len(hard_blocked)} to_write={len(to_write)} "
                  f"block_stats={_block_stats} blocked_status={_st_cnt}")
        except Exception as _diag_e:
            print(f"[诊断] 输出失败：{type(_diag_e).__name__}: {_diag_e}")

    # ★ 方案 A：per-stock AI 持久化覆盖【持仓 + 新推荐】，不再被 `if to_write:` 门控拦住。
    #   依据 scan.py:3986 的承诺「持仓每日重评分」；pending CSV 仍只写新推荐（职责分离）。
    #   文本来自 enrich_verified_items_with_ai_details() 的既有产出，不新增任何 GPT 调用。
    #   注：上游门控内的两次 upsert 与本次为【超集关系】且幂等键相同（Ticker|Rec_Date|Tag），
    #       重复调用不会产生重复行。
    if _ai_persist:
        try:
            _cached_n = upsert_ai_text_cache(_ai_persist)
            print("🧠 AI 文本缓存已更新 %d 只（含持仓）-> %s" % (_cached_n, AI_TEXT_CACHE_FILE))
        except Exception as e:
            print(f"⚠️ AI 文本缓存写入失败（不影响主流程）：{type(e).__name__}: {e}")
        try:
            _snap_n = upsert_ai_snapshot(_ai_persist, rec_date=today_us_str())
            # 每日候选因子快照：只记录全部候选（含持仓）的因子值，不参与任何评分/止损决策。
            _persist_candidate_snapshots(_enriched, get_us_time().strftime("%Y-%m-%d"))
            print("🧠 AI Snapshot 已保存 %d 条（含持仓，Rec_Date=%s）-> %s"
                  % (_snap_n, today_us_str(), AI_SNAPSHOT_FILE))
        except Exception as e:
            print(f"⚠️ AI Snapshot 写入失败（不影响主流程）：{type(e).__name__}: {e}")

    # >>> Feature: AI 目标持仓（默认关闭；ENABLE_TARGET_FILE=1 才写，失败不阻断 scan）>>>
    if os.environ.get("ENABLE_TARGET_FILE") == "1":
        try:
            write_portfolio_target_csv(to_write, redef_positions, today_us_str())
        except Exception as _tgt_e:
            print(f"⚠️ [Target] 生成目标持仓失败（不影响 scan）：{type(_tgt_e).__name__}: {_tgt_e}")

    option_records, option_created_items = generate_option_recommendations(to_write)
    try:
        option_html = build_option_recommendation_html(option_records)
    except Exception as e:
        print(f"⚠️ 期权HTML生成失败，Scan继续完成：{e}")
        option_html = "<h2 style=\"color:#7b1fa2;\">🎲 美股期权实战策略</h2><p>本次期权数据已生成，但期权HTML渲染失败；不影响股票Scan与账本写入。</p>"

    # 邮件发送已移除（生产不再发邮件），不再构建/投递邮件专用 HTML。
    print(f"🎯 美股{SCAN_RUN_MODE_LABEL} Scan 完成。")
