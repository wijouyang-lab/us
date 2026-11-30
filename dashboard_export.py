#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
dashboard_export.py
===================
Dashboard 真实数据导出层（第三阶段 A）

职责
----
只做一件事：读取现有系统已经产出的数据文件，生成 Dashboard 前端使用的
dashboard/data/dashboard_data.json。

输入（只读）
-----------
- us_stocks_pending_YYYYMMDD.csv   最新 pending 扫描结果（Core / Observation）
- trade_history.csv                推荐事件账本
- option_strategies.csv            期权策略账本
- review_history.csv               Review 每日快照（可选，用于价格兜底 + history）
- strategy_params.json             策略参数（可选，仅写入 meta）

输出
----
dashboard/data/dashboard_data.json

硬性约束（本阶段）
------------------
1. 不修改 scan.py / review.py / evolve.py / scan_us_option_engine.py / strategy_params.json
2. 不改变任何选股 / 评分 / 止损 / Review / Options 逻辑
3. 不执行 scan.py 主程序、不触发完整 Scan
4. 不调用任何 GPT / AI 接口（AI 六段文本留到下一阶段）
5. 数据取不到时输出 null 并明确记录原因，绝不伪造

为什么没有 import scan.py / review.py
-------------------------------------
scan.py 在模块顶层执行 `from clawsocket_compat import ClawSocketClient` 等副作用导入，
import 即可能触发网络/主流程风险，且 scan.py 依赖 pandas / yfinance / 自有配置。
因此本脚本 **不 import 任何现有交易模块**，而是把需要的纯计算逻辑按 review.py 原实现
逐行复制到本文件（见下方 indicator 注释，标注了来源行号），保证算法口径一致。

运行
----
    python dashboard_export.py                        # 默认：脚本所在目录读取/输出
    python dashboard_export.py --data-dir /path/repo  # 指定数据目录
    python dashboard_export.py --out /path/file.json  # 指定输出文件
    python dashboard_export.py --no-network           # 完全跳过行情抓取（只导出 CSV 派生数据）
    python dashboard_export.py --kline-bars 120       # K 线保留交易日数量（默认 180）
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from scripts.ai_coverage import summarize_ai_coverage

# ============================================================
# 0. 常量
# ============================================================

SCRIPT_DIR = Path(__file__).resolve().parent

PENDING_RE = re.compile(r"^us_stocks_pending_(\d{8})\.csv$")
TRADE_HISTORY_NAME = "trade_history.csv"
OPTION_CSV_NAME = "option_strategies.csv"
PARAMS_NAME = "strategy_params.json"
REVIEW_HISTORY_NAME = "review_history.csv"

# AI 六段文本：CSV 列名 -> JSON 字段名
# 来源为 scan.py 的 enrich_verified_items_with_ai_details() 已生成内容，本脚本只做透传：
# 不调用 GPT、不改写、不摘要、不截断；列缺失或为空时输出空字符串。
def _fmt_ai_staleness(score, update_date_str):
    """15 自然日时效分级显示。
    ≤5 天："{score}（{date}）"
    6-10 天："{score}（{date}）⚠️"
    11-15 天："{score}（{date}）⏸"
    >15 天："AI 数据已过期（最后 {date}）"
    """
    if score is None:
        return None
    if not update_date_str:
        return str(score)
    try:
        from datetime import datetime as _dt
        upd = _dt.strptime(str(update_date_str)[:10], "%Y-%m-%d").date()
        days = (_dt.now().date() - upd).days
    except (ValueError, TypeError):
        return str(score)
    d = str(update_date_str)[:10]
    if days <= 5:
        return f"{score}（{d}）"
    if days <= 10:
        return f"{score}（{d}）⚠️"
    if days <= 15:
        return f"{score}（{d}）⏸"
    return f"AI 数据已过期（最后 {d}）"


AI_FIELD_MAP = [
    ("AI_industry_logic", "industry_logic"),
    ("AI_news_cn", "news_cn"),
    ("AI_premarket_conclusion", "premarket_conclusion"),
    ("AI_catalysts", "catalysts"),
    ("AI_risks", "risks"),
    ("AI_invalidation", "invalidation"),
]

# AI 六段历史回填：从这些历史 CSV 中按 Ticker 检索同名股票此前已生成的 AI 文本。
# 只做检索 + 复制，绝不生成、改写或补写任何文案；检索不到就保持空字符串。
AI_HISTORY_PATTERNS = (
    "us_stocks_pending_*.csv",
    "scan_results*.csv",
    "scan_result*.csv",
)

# AI 文本持久化缓存：scan.py 在本地生成六段后按 Ticker Upsert 到该文件并提交入库。
# 优先级高于历史 CSV——它是唯一保证"只要 GPT 生成过就永久可查"的来源。
# 注意：它按 Ticker 覆盖，只能用于【当前股票】AI 展示，禁止作为 Review 历史 AI 来源。
AI_CACHE_NAME = "ai_text_cache.csv"

# AI Snapshot 历史快照：scan.py 按 (Ticker, Rec_Date, Tag) 永久保存，每次推荐一条。
# 它是【Review 历史 AI 的唯一合法来源】，索引键必须是三元组，禁止 Ticker-only 匹配。
AI_SNAPSHOT_NAME = "ai_snapshot.csv"

# 单位提示（只做说明，不改数值）
UNIT_HINT = {
    "roe": "ratio (0.177 = 17.7%)",
    "revenue_growth": "ratio (0.55 = 55%)",
    "earnings_growth": "ratio (0.59 = 59%)",
    "profit_margin": "ratio (0.177 = 17.7%)",
    "market_cap": "usd",
    "atr_pct": "percent",
    "price": "usd",
}

# 全球市场资产：(输出名, 主抓 symbol, 备用 symbol, 分组, 单位, CNBC 符号, 仅常规时段)
# 口径设计（与东方财富 / 同花顺 100% 对齐）：
# - 三大股指：现货指数 ^DJI / ^GSPC / ^IXIC（点位与国内终端一致）。
#   regular_hours_only=True —— 仅在美股常规时段（美东 09:30-16:00）实时更新，
#   盘前/盘后/周末/节假日保持“上一常规交易日收盘”静态不变（price_kind=daily_close）。
# - 美债收益率：优先 CNBC 现货接口（Tradeweb 实时，24h），失败回退 Yahoo 并手动重算涨跌幅。
# - 大宗商品 / 外汇：24h 高频跳动（期货/现货连续合约），不受常规时段限制。
MARKET_ASSETS = [
    ("Dow Jones",  "^DJI",     None,    "index",      "index point",   None,    True),
    ("S&P 500",    "^GSPC",    None,    "index",      "index point",   None,    True),
    ("Nasdaq",     "^IXIC",    None,    "index",      "index point",   None,    True),
    ("VIX",        "^VIX",     None,    "volatility", "index point",   None,    False),
    ("US10Y",      "^TNX",     None,    "rate",       "percent yield", "US10Y", False),
    ("US2Y",       "2YY=F",    None,    "rate",       "percent yield", "US2Y",  False),
    ("US5Y",       "^FVX",     None,    "rate",       "percent yield", "US5Y",  False),
    ("US30Y",      "^TYX",     None,    "rate",       "percent yield", "US30Y", False),
    ("DXY",        "DX-Y.NYB", None,    "fx",         "index point",   None,    False),
    ("Gold",       "XAUUSD=X", "GC=F",  "commodity",  "usd/oz",        None,    False),
    ("Silver",     "XAGUSD=X", "SI=F",  "commodity",  "usd/oz",        None,    False),
    ("Copper",     "HG=F",     None,    "commodity",  "usd/lb",        None,    False),
    ("WTI",        "CL=F",     None,    "energy",     "usd/bbl",       None,    False),
    ("Brent",      "BZ=F",     None,    "energy",     "usd/bbl",       None,    False),
    ("Natural Gas","NG=F",     None,    "energy",     "usd/mmbtu",     None,    False),
]

# review.py:2317 CLOSED_STOCK_STATUSES —— 原样复制，不改变口径
CLOSED_STOCK_STATUSES = {
    "Trailing_Profit_Take",
    "Stop_Loss_Hit",
    "Dropped",
    "Period_Matured",
    "Forced_Exit",
    "移动止损清仓",
    "止损触发清仓",
    "已超期归档",
    "周期到期清仓",
    "突发清仓暂停",
    "Observation_Closed",
}

# review.py:1554 active_list 允许的开放状态（trade_history 口径）
ACTIVE_STATUSES = {"", "Active", "pending"}
# review_history.csv 中对应的“仍在跟踪”状态
OPEN_TRACK_STATUSES = {"持仓中", "观察推荐", "", "Active", "pending"}

TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

REQUEST_TIMEOUT = 10
UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
}


# ============================================================
# 1. 通用工具
# ============================================================

def log(msg: str) -> None:
    print(msg, flush=True)


def clean_text(v) -> str:
    if v is None:
        return ""
    return str(v).strip()


def parse_num(v):
    """把 CSV 里的 '$76.33' / '3.43' / '' / 'None' / 'nan' 统一转成 float 或 None。"""
    if v is None:
        return None
    s = str(v).strip()
    if s == "" or s.lower() in {"none", "nan", "null", "n/a", "na", "-"}:
        return None
    s = s.replace(",", "").replace("$", "").replace("%", "")
    try:
        f = float(s)
    except ValueError:
        return None
    if f != f:  # NaN
        return None
    return f


def round_num(v, nd=4):
    if v is None:
        return None
    try:
        return round(float(v), nd)
    except Exception:
        return None


def is_valid_stop_loss(value):
    """Stop_Loss 是否为有效止损价：可解析为 float 且 > 0。

    空 / None / NaN / 非数字 / <= 0（如「观望」「N/A」「绝对规避」「-5%」等文本）
    均视为「无有效止损」，返回 False。本函数只做「当前展示池是否允许进入」的判断，
    绝不推算 / 替换止损价本身，也不使用当前价或 Rec_Price 代替。
    """
    f = parse_num(value)
    return f is not None and f > 0


def parse_date(v):
    """接受 YYYY-MM-DD / YYYY-MM-DD HH:MM:SS / YYYYMMDD，返回 date 或 None。"""
    s = clean_text(v)
    if not s:
        return None
    s = s.split(" ")[0]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def read_csv_rows(path: Path):
    """读取 CSV，返回 DictReader 行列表；文件缺失抛 FileNotFoundError。"""
    if not path.exists():
        raise FileNotFoundError(str(path))
    if path.stat().st_size == 0:
        return []
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with path.open("r", encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", b"", 0, 1, f"无法解码 {path}")


# ---- 美东时间：优先 zoneinfo，Windows 无 tzdata 时手工 DST 兜底 ----
def _us_eastern_offset(d: dt.date) -> int:
    """返回美东相对 UTC 的分钟偏移（含夏令时判定）。"""
    # 3 月第二个周日 02:00 -> 11 月第一个周日 02:00 为夏令时
    dst_start = dt.date(d.year, 3, 1)
    dst_start += dt.timedelta(days=(6 - dst_start.weekday()) % 7)  # 第一个周日
    dst_start += dt.timedelta(days=7)                              # 第二个周日
    dst_end = dt.date(d.year, 11, 1)
    dst_end += dt.timedelta(days=(6 - dst_end.weekday()) % 7)      # 第一个周日
    return -240 if dst_start <= d < dst_end else -300


def now_us() -> dt.datetime:
    try:
        from zoneinfo import ZoneInfo  # noqa
        return dt.datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        utc = dt.datetime.now(dt.timezone.utc)
        off = _us_eastern_offset(utc.date())
        return (utc + dt.timedelta(minutes=off)).replace(tzinfo=None)


def last_completed_regular_date_us(asof=None) -> dt.date:
    """scan.py:703 _last_completed_regular_date_us —— 原样复制。"""
    now = asof or now_us()
    if now.time() < dt.time(16, 0):
        return now.date() - dt.timedelta(days=1)
    return now.date()


def us_regular_session_open(asof=None) -> bool:
    """判断当前是否处于美股常规交易时段（美东周一~周五 09:30-16:00）。

    用于股指：常规时段内实时更新；盘前/盘后/周末/节假日保持静态收盘价。
    严格按美东本地时间判定（含夏令时），不依赖行情源返回的市场状态。
    """
    now = asof or now_us()
    if now.weekday() >= 5:          # 周六/周日
        return False
    t = now.time()
    return dt.time(9, 30) <= t < dt.time(16, 0)


# ============================================================
# 2. 技术指标（纯计算）
#    来源：review.py:1151-1180 _calc_atr / _calc_macd / _calc_kdj
#    本文件用纯 python 复刻，算法与参数完全一致
# ============================================================

def sma(vals, n):
    if len(vals) < n:
        return None
    return sum(vals[-n:]) / n


def calc_atr(bars, length=14):
    """review.py:1151 _calc_atr —— TR 的 14 日简单移动平均（非 Wilder 平滑）。"""
    if len(bars) < length + 1:
        return None
    trs = []
    for i in range(1, len(bars)):
        h, l = bars[i]["high"], bars[i]["low"]
        pc = bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < length:
        return None
    return sum(trs[-length:]) / length


def _ema(vals, span):
    if not vals:
        return []
    a = 2.0 / (span + 1.0)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(a * v + (1 - a) * out[-1])
    return out


def calc_macd(closes, fast=12, slow=26, signal=9):
    """review.py:1157 _calc_macd —— EMA(adjust=False)。"""
    if len(closes) < slow + signal:
        return None
    ef = _ema(closes, fast)
    es = _ema(closes, slow)
    macd = [f - s for f, s in zip(ef, es)]
    sig = _ema(macd, signal)
    return {"macd": macd[-1], "signal": sig[-1], "hist": macd[-1] - sig[-1]}


def calc_kdj(bars, n=9):
    """review.py:1164 _calc_kdj —— K=D=50 起步，RSV 分母 +1e-9。"""
    if not bars:
        return {"k": None, "d": None, "j": None}
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    K = D = 50.0
    k = d = j = None
    for i in range(len(closes)):
        if i < n - 1:
            rsv = 50.0
        else:
            hn = max(highs[max(0, i - n + 1):i + 1])
            ln = min(lows[max(0, i - n + 1):i + 1])
            rsv = (closes[i] - ln) / (hn - ln + 1e-9) * 100 if hn != ln else 50.0
        K = 2 / 3 * K + 1 / 3 * rsv
        D = 2 / 3 * D + 1 / 3 * K
        k, d, j = K, D, 3 * K - 2 * D
    return {"k": k, "d": d, "j": j}


def calc_rsi_wilder(closes, length=14):
    """标准 Wilder RSI。仅当 CSV 未提供 RSI 时才用，避免与 scan.py 口径冲突。"""
    if len(closes) < length + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        gains.append(max(ch, 0.0))
        losses.append(max(-ch, 0.0))
    avg_g = sum(gains[:length]) / length
    avg_l = sum(losses[:length]) / length
    for i in range(length, len(gains)):
        avg_g = (avg_g * (length - 1) + gains[i]) / length
        avg_l = (avg_l * (length - 1) + losses[i]) / length
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100.0 - 100.0 / (1.0 + rs)


# ============================================================
# 3. 行情抓取
#    顺序：yfinance（与 scan.py 同源） -> Yahoo HTTP -> Stooq（备用源）
#    任一源成功即写入真实数值，并在 JSON 中记录 source；
#    全部失败则输出 null + 真实 error 文本，绝不伪造、绝不硬编码价格。
# ============================================================

# 备用源（Stooq）符号映射；只有前序源都失败时才用到，来源会如实写入 JSON
STOOQ_SYMBOL_MAP = {
    "^GSPC": "^spx", "^IXIC": "^ndq", "^DJI": "^dji", "^VIX": "^vix",
    "^TNX": "10usy.b", "^FVX": "5usy.b", "^TYX": "30usy.b", "DX-Y.NYB": "usdidx",
    "GC=F": "gc.f", "SI=F": "si.f", "HG=F": "hg.f",
    "CL=F": "cl.f", "BZ=F": "bz.f", "NG=F": "ng.f",
    "XAUUSD=X": "xauusd", "XAGUSD=X": "xagusd",
}

# CNBC 公开接口（quote-html-webservice）：美债现货收益率（Tradeweb 实时）。
# 多 symbol 逗号拼接会被当成单一非法 symbol，故逐个轻量请求。
CNBC_QUOTE_URL = ("https://quote.cnbc.com/quote-html-webservice/restQuote/"
                  "symbolType/symbol?symbols={sym}&requestMethod=itv&output=json")


def fetch_cnbc_rates(symbols, timeout=REQUEST_TIMEOUT):
    """从 CNBC 公开接口抓取美国国债现货收益率。

    返回 {symbol: {"price": float, "change_pct": float|None, "asof": str|None}}；
    每个 symbol 独立成败，失败的不出现在结果中（由调用方 fallback）。
    只解析真实返回的 last / change_pct，不做任何推算或编造。
    """
    out = {}
    for sym in symbols:
        try:
            url = CNBC_QUOTE_URL.format(sym=urllib.parse.quote(sym))
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = json.load(r)
            quotes = (payload.get("FormattedQuoteResult") or {}).get("FormattedQuote") or []
            if isinstance(quotes, dict):
                quotes = [quotes]
            q = next((x for x in quotes
                      if x.get("symbol") == sym and str(x.get("code")) == "0"), None)
            if not q:
                continue
            last = parse_num(q.get("last"))            # "5.129%" -> 5.129
            chg = parse_num(q.get("change_pct"))       # "+0.2933%" -> 0.2933
            if last is None or last <= 0:
                continue
            out[sym] = {"price": last, "change_pct": chg,
                        "asof": q.get("last_time") or None}
        except Exception:
            continue
    return out

# Yahoo -> 备用源
def stooq_symbol(symbol: str) -> str:
    return STOOQ_SYMBOL_MAP.get(symbol, symbol.lower() + ".us")


class QuoteProvider:
    """多后端行情提供者。

    - backends：按优先级排列的可用数据源
    - last_source / last_error：最近一次请求的真实来源与错误（写入 JSON，便于排查）
    - error_log：{symbol: ["backend: 错误", ...]}，全部失败时原样落盘
    """

    def __init__(self, mode="auto", timeout=REQUEST_TIMEOUT, allow_stooq=True, retries=2):
        self.mode = mode            # auto | yf | yahoo | none
        self.timeout = timeout
        self.retries = max(1, retries)
        self.allow_stooq = allow_stooq
        self.name = "none"
        self.backends = []
        self.network_error = None
        self.last_source = None
        self.last_error = None
        self.error_log = {}
        self._yf = None
        self._init()

    # ---------- 初始化 / 探测 ----------
    def _init(self):
        if self.mode == "none":
            self.network_error = "--no-network 已禁用行情抓取"
            return

        yf_ok = False
        if self.mode in ("auto", "yf"):
            try:
                import yfinance as yf  # noqa
                self._yf = yf
                self.backends.append("yfinance")
                yf_ok = True
            except Exception as e:
                self._yf = None
                self._note("global", "yfinance", f"import 失败：{e}")
                if self.mode == "yf":
                    self.network_error = f"yfinance 不可用：{e}"
                    return

        if self.mode in ("auto", "yahoo") or not yf_ok:
            # 连通性预检：避免 20+ 次请求逐个超时
            if self._probe_yahoo():
                self.backends.append("yahoo_http")
            elif self.mode == "yahoo":
                self.network_error = self.network_error or "Yahoo 连通性预检失败"
                return

        if self.allow_stooq and self.mode in ("auto", "yahoo", "yf"):
            self.backends.append("stooq")

        if not self.backends:
            self.network_error = self.network_error or "无任何可用行情源"
            return
        self.name = self.backends[0]

    def _note(self, symbol, backend, err):
        self.error_log.setdefault(symbol, []).append(f"{backend}: {err}")

    def _probe_yahoo(self) -> bool:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=5d&interval=1d"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                r.read(64)
            return True
        except Exception as e:
            self.network_error = self.network_error or f"Yahoo 连通性预检失败：{type(e).__name__}: {e}"
            return False

    @property
    def available(self) -> bool:
        return bool(self.backends)

    # ---------- 日线 ----------
    def daily_bars(self, symbol: str, days: int = 260):
        """返回 [{'date','open','high','low','close','volume'}, ...]（升序），全部失败返回 []。"""
        self.last_source, self.last_error = None, None
        if not self.backends:
            return []
        for backend in self.backends:
            try:
                if backend == "yfinance":
                    bars = self._bars_yf(symbol, days)
                elif backend == "yahoo_http":
                    bars = self._bars_yahoo(symbol, days)
                else:
                    bars = self._bars_stooq(symbol, days)
            except Exception as e:
                bars = []
                self._note(symbol, backend, f"{type(e).__name__}: {e}")
            if bars:
                self.last_source = backend
                return bars
            self._note(symbol, backend, "无可用日线")
            self.last_error = f"{backend} 无可用日线"
        self.last_error = "; ".join(self.error_log.get(symbol, [])) or "全部行情源失败"
        return []

    # ---------- 实时报价 ----------
    def quote(self, symbol: str):
        """返回 {'price': float, 'ts': epoch|None, 'source': str} 或 None。"""
        for backend in self.backends:
            try:
                if backend == "yahoo_http":
                    q = self._quote_yahoo(symbol)
                elif backend == "yfinance":
                    q = self._quote_yf(symbol)
                else:
                    q = None
            except Exception as e:
                q = None
                self._note(symbol + "#quote", backend, f"{type(e).__name__}: {e}")
            if q:
                q["source"] = backend
                return q
        return None

    def _quote_yahoo(self, symbol):
        url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
               f"{urllib.parse.quote(symbol)}?range=1d&interval=1d&includePrePost=true")
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            payload = json.load(r)
        meta = payload["chart"]["result"][0]["meta"]
        price = parse_num(meta.get("regularMarketPrice"))
        # 盘前 / 盘后：常规时段价缺失或市场未开时，用 pre/postMarketPrice
        if price is None:
            price = parse_num(meta.get("postMarketPrice"))
        if price is None:
            price = parse_num(meta.get("preMarketPrice"))
        if price is None:
            return None
        ts = meta.get("regularMarketTime") or meta.get("postMarketTime") or meta.get("preMarketTime")
        return {"price": float(price), "ts": ts}

    def _quote_yf(self, symbol):
        if self._yf is None:
            return None
        t = self._yf.Ticker(symbol)

        # prepost=True：1m 粒度会包含盘前 / 盘后（Extended Hours）成交，
        # 这样美东 04:00-09:30 与 16:00-20:00 也能取到真实变动的价格。
        # （日线 interval="1d" 情况下 Yahoo 会忽略 prepost，故这里必须用 1m。）
        try:
            h = t.history(period="1d", interval="1m",
                          prepost=True, auto_adjust=False)
            if h is not None and not h.empty:
                price = parse_num(h["Close"].iloc[-1])
                ts_epoch = None
                try:
                    ts_epoch = int(h.index[-1].timestamp())
                except Exception:
                    ts_epoch = None
                if price is not None:
                    return {"price": float(price), "ts": ts_epoch, "prepost": True}
        except Exception as e:
            self._note(symbol + "#quote", "yfinance",
                       f"prepost 1m 报价失败：{type(e).__name__}: {e}")

        # 回退：fast_info（无时间戳，仅常规时段）
        price = parse_num(getattr(t.fast_info, "last_price", None))
        if price is None:
            price = parse_num(getattr(t.fast_info, "previous_close", None))
        if price is None:
            return None
        return {"price": float(price), "ts": None}

    # ---------- yfinance 日线 ----------
    def _bars_yf(self, symbol, days):
        period = "2y" if days > 250 else ("1y" if days > 130 else "6mo")
        df = self._yf.download(
            symbol, period=period, interval="1d",
            progress=False, auto_adjust=False, threads=False,
            prepost=True,   # 仅对 intraday 生效；1d 日线下 Yahoo 会忽略此参数
        )
        if df is None or df.empty:
            return []
        if hasattr(df.columns, "get_level_values"):
            try:
                df.columns = df.columns.get_level_values(0)
            except Exception:
                pass
        out = []
        for idx, row in df.iterrows():
            d = parse_date(idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else idx)
            o = parse_num(row.get("Open"))
            h = parse_num(row.get("High"))
            l = parse_num(row.get("Low"))
            c = parse_num(row.get("Close"))
            v = parse_num(row.get("Volume"))
            if d is None or None in (o, h, l, c):
                continue
            out.append({"date": d, "open": o, "high": h, "low": l,
                        "close": c, "volume": int(v) if v else 0})
        return self._filter_completed(out)[-days:]

    # ---------- Yahoo HTTP 日线 ----------
    def _bars_yahoo(self, symbol, days):
        rng = "2y" if days > 250 else ("1y" if days > 130 else "6mo")
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{urllib.parse.quote(symbol)}?range={rng}&interval=1d&includePrePost=false"
        )
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    payload = json.load(r)
                res = payload["chart"]["result"][0]
                ts = res.get("timestamp") or []
                q = res["indicators"]["quote"][0]
                opens = q.get("open") or []
                highs = q.get("high") or []
                lows = q.get("low") or []
                closes = q.get("close") or []
                vols = q.get("volume") or []
                out = []
                for i, t in enumerate(ts):
                    try:
                        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
                    except IndexError:
                        break
                    if None in (o, h, l, c):
                        continue
                    d = dt.datetime.fromtimestamp(int(t), tz=dt.timezone.utc).date()
                    v = vols[i] if i < len(vols) else 0
                    out.append({"date": d, "open": float(o), "high": float(h),
                                "low": float(l), "close": float(c),
                                "volume": int(v) if v else 0})
                return self._filter_completed(out)[-days:]
            except Exception as e:
                self._note(symbol, "yahoo_http", f"第{attempt + 1}次：{type(e).__name__}: {e}")
                if attempt + 1 < self.retries:
                    time.sleep(1.0)
        return []

    # ---------- Stooq 备用源日线 ----------
    def _bars_stooq(self, symbol, days):
        sym = stooq_symbol(symbol)
        url = f"https://stooq.com/q/d/l/?s={urllib.parse.quote(sym)}&i=d"
        req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            text = r.read().decode("utf-8", "ignore")
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if len(lines) < 2 or not lines[0].lower().startswith("date,"):
            # 反爬页面 / 无此符号：明确拒绝，不解析成数据
            raise RuntimeError(f"Stooq 返回非 CSV（疑似反爬或无此符号 {sym}）")
        out = []
        for line in lines[1:]:
            parts = line.split(",")
            if len(parts) < 5:
                continue
            d = parse_date(parts[0])
            o, h, l, c = parse_num(parts[1]), parse_num(parts[2]), parse_num(parts[3]), parse_num(parts[4])
            v = parse_num(parts[5]) if len(parts) > 5 else 0
            if d is None or None in (o, h, l, c):
                continue
            out.append({"date": d, "open": o, "high": h, "low": l, "close": c,
                        "volume": int(v) if v else 0})
        return self._filter_completed(out)[-days:]

    @staticmethod
    def _filter_completed(bars):
        """scan.py:711 _filter_completed_daily_bars —— 剔除未完成/当天 K 棒。"""
        if not bars:
            return []
        cutoff = last_completed_regular_date_us()
        return [b for b in bars if b["date"] <= cutoff]


# ============================================================
# 4. 输入文件定位
# ============================================================

def find_latest_pending(data_dir: Path):
    """找到最新的 us_stocks_pending_YYYYMMDD.csv（忽略 *.processed）。"""
    candidates = []
    for p in glob.glob(str(data_dir / "us_stocks_pending_*.csv")):
        name = os.path.basename(p)
        m = PENDING_RE.match(name)
        if not m:
            continue
        try:
            d = dt.datetime.strptime(m.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        candidates.append((d, os.path.getmtime(p), Path(p)))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (x[0], x[1]))
    return candidates[-1][2]


def require_file(path: Path, what: str) -> Path:
    if not path.exists():
        raise SystemExit(
            f"[ERROR] 缺少必需输入文件 {what}：{path}\n"
            f"        dashboard_export.py 不会静默跳过该文件，请先确认数据目录是否正确"
            f"（可用 --data-dir 指定），或确认该文件是否应由 scan.py / review.py 生成。"
        )
    return path


# ============================================================
# 5. STOCKS
# ============================================================

BUCKET_MAP = {"Core_Dragon": "Core", "Observation": "Observation", "Candidate": "Candidate"}


def load_ai_history(data_dir, skip_paths=()):
    """扫描 data_dir 下的历史 pending / scan_results CSV，建立 Ticker -> AI 六段 的索引。

    - 只收录 AI_HISTORY_PATTERNS 命中的文件，按名称倒序（新日期优先）
    - 已存在内容的字段不覆盖
    - 返回 {TICKER: {json_key: text}}；没有任何可用历史时返回 {}
    """
    files = []
    for pat in AI_HISTORY_PATTERNS:
        files.extend(glob.glob(os.path.join(str(data_dir), pat)))
    skip = {os.path.abspath(str(p)) for p in skip_paths}
    files = sorted({os.path.abspath(f) for f in files} - skip, reverse=True)

    index = {}
    for path in files:
        try:
            rows = read_csv_rows(Path(path))
        except Exception:
            continue
        for row in rows:
            ticker = clean_text(row.get("Ticker")).upper()
            if not ticker:
                continue
            entry = index.setdefault(ticker, {})
            for csv_col, json_key in AI_FIELD_MAP:
                if csv_col not in row:
                    continue
                text = clean_text(row.get(csv_col))
                if text and not entry.get(json_key):
                    entry[json_key] = text
    return index


def load_ai_cache(data_dir):
    """读取 ai_text_cache.csv（scan.py 本地生成 GPT 文本后按 Ticker Upsert 的持久化缓存）。

    返回 {TICKER: {"texts": {json_key: text}, "update_date": str}}；
    文件不存在或为空返回 {}。只搬运真实已生成文本，绝不生成/改写。
    """
    path = Path(data_dir) / AI_CACHE_NAME
    if not path.exists():
        return {}
    try:
        rows = read_csv_rows(path)
    except Exception:
        return {}
    index = {}
    for row in rows:
        ticker = clean_text(row.get("Ticker")).upper()
        if not ticker:
            continue
        texts = {}
        for csv_col, json_key in AI_FIELD_MAP:
            text = clean_text(row.get(csv_col))
            if text:
                texts[json_key] = text
        if texts:
            index[ticker] = {
                "texts": texts,
                "update_date": clean_text(row.get("Update_Date")) or None,
            }
    return index



_AI_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$")

def _parse_ai_generated_at(value):
    """Only a strict UTC ISO timestamp from Snapshot Generated_At is accepted."""
    text = clean_text(value)
    if not text or not _AI_UTC_RE.fullmatch(text):
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        return None
    return text

def _trading_days_since(day):
    try:
        start = dt.date.fromisoformat(str(day)[:10])
    except Exception:
        return None
    end = dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo("America/New_York")).date()
    if end <= start: return 0
    try:
        import exchange_calendars as xc
        cal = xc.get_calendar("XNYS")
        return max(0, len([s for s in cal.sessions_in_range(start.isoformat(), end.isoformat()) if s.date() > start]))
    except Exception:
        return None

def load_ai_snapshots(data_dir):
    """读取 ai_snapshot.csv（scan.py 按 Ticker+Rec_Date+Tag 永久保存的 AI 历史快照）。

    返回 {(TICKER, REC_DATE, TAG): {"snapshot_id", "snapshot_type", "update_date", "texts"}}。
    文件不存在或为空返回 {}。只搬运真实已生成文本，绝不生成 / 改写 / 补写。

    硬性约束：索引键必须是 (Ticker, Rec_Date, Tag) 三元组。
    - 禁止 Ticker-only 匹配（会把 MGM|2026-09-22|Core 的文本错配到 MGM|2026-09-10|Observation）；
    - legacy 行的 Rec_Date/Tag 为空字符串，其键天然不可能命中任何 Review 事件。
    """
    path = Path(data_dir) / AI_SNAPSHOT_NAME
    if not path.exists():
        return {}
    try:
        rows = read_csv_rows(path)
    except Exception:
        return {}
    index = {}
    for row in rows:
        ticker = clean_text(row.get("Ticker")).upper()
        if not ticker:
            continue
        d = parse_date(row.get("Rec_Date"))
        rec_date = d.strftime("%Y-%m-%d") if d else ""
        tag = clean_text(row.get("Tag"))
        texts = {}
        for csv_col, json_key in AI_FIELD_MAP:
            text = clean_text(row.get(csv_col))
            if text:
                texts[json_key] = text
        if not texts:
            continue
        index[(ticker, rec_date, tag)] = {
            "snapshot_id": clean_text(row.get("Snapshot_ID")) or None,
            "snapshot_type": clean_text(row.get("Snapshot_Type")) or None,
            "update_date": clean_text(row.get("Update_Date")) or None,
            "generated_at": _parse_ai_generated_at(row.get("Generated_At")),
            "texts": texts,
        }
    return index


def backfill_ai_fields(stocks, data_dir, current_pending=None, notes=None):
    """（已停用）Core / Observation 股票的 AI 六段若为空，按优先级回填同名 Ticker 的真实文本。

    注意：自「当前有效股票池」改造后，本函数不再被 main() 调用——
    stocks[] 的 AI 改由 build_current_event_rows() 按 ai_snapshot.csv 的
    (Ticker, Rec_Date, Tag) 三元组精确匹配（+ 当天 pending CSV 直写），
    禁止 Ticker-only 回退到 ai_text_cache.csv / 历史 pending CSV。
    本函数保留仅作历史参考，不再参与 AI 回填。

    硬性约束：本函数**不生成、不改写、不补写任何文案**，只搬运已生成的真实文本。
    回填优先级与 stock['ai_source'] 取值：
      scan_pending_csv  本次 pending CSV 自带
      ai_text_cache     ai_text_cache.csv 持久化缓存（scan 生成后 Upsert 入库，永久可查）
      history_backfill  历史 pending / scan_results CSV
      none              三处都没有（前端显示 pending 是正确的）
    """
    skip = [str(current_pending)] if current_pending else []
    try:
        cache = load_ai_cache(data_dir)
    except Exception as e:
        cache = {}
        if notes is not None:
            notes.append(f"AI 文本缓存读取失败：{type(e).__name__}: {e}")
    try:
        history = load_ai_history(data_dir, skip_paths=skip)
    except Exception as e:
        history = {}
        if notes is not None:
            notes.append(f"AI 历史索引构建失败：{type(e).__name__}: {e}")

    backfilled = []
    for s in stocks:
        ai = s.get("ai") or {}
        if all(ai.get(k) for _c, k in AI_FIELD_MAP):
            s["ai_source"] = "scan_pending_csv"
            continue
        ticker = s.get("ticker")
        changed = False
        # 第一优先级：持久化缓存（scan.py 生成后 Upsert，永久保留）
        cached = cache.get(ticker)
        if cached:
            for _csv_col, key in AI_FIELD_MAP:
                if not ai.get(key) and cached["texts"].get(key):
                    ai[key] = cached["texts"][key]
                    changed = True
            if changed:
                if cached.get("update_date"):
                    s["ai_update_date"] = cached["update_date"]
                s["ai"] = ai
                s["ai_source"] = "ai_text_cache"
                backfilled.append(ticker)
                continue
        # 第二优先级：历史 pending / scan_results CSV
        src = history.get(ticker)
        if src:
            for _csv_col, key in AI_FIELD_MAP:
                if not ai.get(key) and src.get(key):
                    ai[key] = src[key]
                    changed = True
        s["ai"] = ai
        if changed:
            s["ai_source"] = "history_backfill"
            backfilled.append(ticker)
        elif any(ai.get(k) for _c, k in AI_FIELD_MAP):
            s["ai_source"] = "scan_pending_csv"
        else:
            s["ai_source"] = "none"

    if notes is not None:
        if cache:
            notes.append(f"AI 文本缓存索引：{AI_CACHE_NAME} 命中 {len(cache)} 个 Ticker")
        else:
            notes.append(f"未找到可用的 {AI_CACHE_NAME}（scan 尚未生成或尚未入库）。")
        if history:
            notes.append(f"AI 历史回填索引：命中 {len(history)} 个 Ticker 的历史 AI 文本")
        if backfilled:
            notes.append("AI 六段已回填：" + "、".join(sorted(set(backfilled))))
        elif stocks:
            notes.append("AI 六段无文本可回填（缓存与历史 CSV 中均未找到同名 Ticker）。")
    return backfilled


def load_fallback_stock_rows(data_dir):
    """无 pending CSV 时，从仓库已有的 dashboard_data.json 复原 Core / Observation 名单。

    把上一版导出 JSON 的 stocks[] 反向映射成 pending CSV 形态的 dict，供
    build_stocks 原样消费——分数 / 止损 / 基本面 / AI 文本全部原样保留，
    行情（价格 / K线 / 技术指标）仍由 build_stocks 重新抓取刷新。

    返回 (rows, source_path)；找不到文件或列表为空返回 ([], None)。
    """
    path = Path(data_dir) / "dashboard" / "data" / "dashboard_data.json"
    if not path.exists():
        return [], None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], None
    stocks = data.get("stocks") or []

    rows = []
    for s in stocks:
        ticker = clean_text(s.get("ticker")).upper()
        if not ticker:
            continue
        ai = s.get("ai") or {}
        row = {
            "Ticker": ticker,
            "Name": s.get("name") or ticker,
            "Tag": s.get("tag_raw") or (
                "Core_Dragon" if s.get("bucket") == "Core" else "Observation"),
            "Prev_Close": s.get("prev_close") or "",
            "Price": s.get("price") or "",
            "Scan_Ref_Price": s.get("pending_price") or "",
            "RSI": s.get("rsi") or "", "ATR_Pct": s.get("atr_pct") or "",
            "Stop_Loss": s.get("stop_loss") or "",
            "Stop_Method": s.get("stop_method") or "",
            "Final_Score": s.get("final_score") or "",
            "Quant_Score": s.get("quant_score") or "",
            "AI_Score": s.get("ai_score") or _resolve_hist_ai_score(trade_rows, ticker) or "",
            "Fundamental_Score": s.get("fundamental_score") or "",
            "Technical_Score_25": s.get("technical_score") or "",
            "Risk_Liquidity_Score": s.get("risk_liquidity_score") or "",
            "PE_TTM": s.get("pe_ttm") or "", "PE_Forward": s.get("pe_forward") or "",
            "PB": s.get("pb") or "", "EPS_TTM": s.get("eps_ttm") or "",
            "ROE": s.get("roe") or "", "Revenue_Growth": s.get("revenue_growth") or "",
            "Earnings_Growth": s.get("earnings_growth") or "",
            "Profit_Margin": s.get("profit_margin") or "",
            "Market_Cap": s.get("market_cap") or "",
            "Market_Regime": s.get("market_regime") or "", "VIX": s.get("vix") or "",
            "Status": s.get("status") or "",
            "Technical_Date": s.get("technical_date") or "",
            "Date": s.get("scan_date") or "",
            "Avg_Dollar_Volume_20D": s.get("avg_dollar_volume_20d") or "",
            "Sector_RS_20D_Pct": s.get("sector_rs_20d_pct") or "",
            "Bias": s.get("bias") or "", "Event_Score": s.get("event_score") or "",
            "技术确认数": s.get("technical_confirmations") or "",
            "技术确认信号": s.get("technical_confirmation_signals") or "",
        }
        for csv_col, json_key in AI_FIELD_MAP:
            if ai.get(json_key):
                row[csv_col] = ai[json_key]
        rows.append(row)
    return rows, path


# ============================================================
# 5.5 当前有效股票池（Core / Observation 完整集合）
# ============================================================

# trade_history 列 -> pending CSV 形态列（build_stocks 消费的列名）
_TRADE_TO_PENDING = {
    "Name": "Name", "Tag": "Tag",
    "RSI": "RSI", "Bias": "Bias", "ATR_Pct": "ATR_Pct",
    "Stop_Loss": "Stop_Loss", "Stop_Method": "Stop_Method", "Score": "Score",
    "Final_Score": "Final_Score", "Quant_Score": "Quant_Score", "AI_Score": "AI_Score",
    "Fundamental_Score": "Fundamental_Score", "Technical_Score_25": "Technical_Score_25",
    "Risk_Liquidity_Score": "Risk_Liquidity_Score", "Event_Score": "Event_Score",
    "PE_TTM": "PE_TTM", "PE_Forward": "PE_Forward", "EPS_TTM": "EPS_TTM", "PB": "PB",
    "Revenue_Growth": "Revenue_Growth", "Earnings_Growth": "Earnings_Growth",
    "ROE": "ROE", "Profit_Margin": "Profit_Margin", "Market_Cap": "Market_Cap",
    "Avg_Dollar_Volume_20D": "Avg_Dollar_Volume_20D",
    "MACD金叉": "MACD金叉", "周线共振": "周线共振", "KDJ_J回升": "KDJ_J回升",
    "量能放大": "量能放大", "周期共振": "周期共振",
    "技术评分": "技术评分", "技术确认数": "技术确认数",
    "技术确认信号": "技术确认信号", "估值评分": "估值评分",
    "Sector_RS_20D_Pct": "Sector_RS_20D_Pct",
    # 上下文/元数据透传（来自 pending CSV，review.py 已纳入 TRADE_COLUMNS）
    "Market_Regime": "Market_Regime",
    "VIX": "VIX",
    "Status": "Status",
}


def _resolve_hist_ai_score(trade_rows, ticker):
    """从 trade_history 行取该 ticker 最近的非空 AI_Score（按 Date 降序）。
    用于 s（pending）无 AI_Score 时回退到历史值。
    返回 "" 或字符串分数。
    """
    if not trade_rows:
        return ""
    tk = str(ticker or "").upper().strip()
    if not tk:
        return ""
    best_date = None
    best_val = ""
    for r in trade_rows:
        if str(r.get("Ticker") or "").upper().strip() != tk:
            continue
        v = str(r.get("AI_Score") or "").strip()
        if not v:
            continue
        d = str(r.get("Date") or "")[:10]
        if best_date is None or d > best_date:
            best_date = d
            best_val = v
    return best_val


def _attach_snapshot_ai(row, ticker, rec_date, tag, snapshots):
    """把 ai_snapshot.csv 的快照匹配结果写入 row。

    硬约束：匹配以 (Ticker, Rec_Date, Tag) 三元组为准，禁止 Ticker-only；匹配不到 AI 文本时
    保留 row 原值（pending 当天直写的 AI 六段，或 trade_history 事件本就为空），绝不回退到
    ai_text_cache.csv（Ticker 级缓存，会污染历史事件）。

    G2b'：**始终优先「该 (Ticker, Tag) 组内 Rec_Date 最新的快照」**，精确三元组仅作 fallback。
    原因：持仓事件的 Rec_Date 是【历史推荐日】，而持仓快照按【当日】写入（scan.py 每日重评分）；
    若只在「精确匹配失败」时回退，命中旧行会把该行锁死在旧文本上（实测 2026-10-07 永不刷新）。
    因此无论精确匹配是否成功，只要同组存在更晚的快照（> rec_date）就改用最新的，并把实际
    使用的快照日期写入 Snapshot_Used_Date（供 scan_date 跟随）。语义 = 「显示该标的最新分析」。
    """
    row["Recommendation_ID"] = f"{ticker}|{rec_date}|{tag}"
    row["Snapshot_ID"] = ""
    row["Snapshot_Update_Date"] = ""
    row["Snapshot_Generated_At"] = ""
    snap_used_date = rec_date
    snap = snapshots.get((ticker, rec_date, tag))
    # G2b'：不设 `if not snap` 门控 —— 精确匹配命中旧行时也必须检查是否有更新的快照
    _cands = [(k[1], v) for k, v in snapshots.items()
              if k[0] == ticker and k[2] == tag]
    if _cands:
        _cands.sort(key=lambda x: str(x[0]), reverse=True)
        for _d, _sn in _cands:
            if str(_d) <= str(rec_date):
                break
            _texts = _sn.get("texts") or {}
            if any(_texts.values()):
                snap = _sn
                snap_used_date = _d
                break
    if snap:
        row["Snapshot_ID"] = snap.get("snapshot_id") or ""
        row["Snapshot_Update_Date"] = snap.get("update_date") or ""
        row["Snapshot_Generated_At"] = snap.get("generated_at") or ""
        row["Snapshot_Used_Date"] = snap_used_date
        if snap.get("texts"):
            for csv_col, json_key in AI_FIELD_MAP:
                _v = snap["texts"].get(json_key)
                if _v:
                    row[csv_col] = _v
def build_current_event_rows(trade_rows, pending_rows, snapshots=None):
    """构建「当前有效 Core / Observation 推荐事件」的 rows（对齐 pending CSV 列名）。

    彻底分离「当前股票池」与「当天新推荐」：
    - 当前股票池 = trade_history 中仍有效的 Core_Dragon + Observation 事件
      + 当天 pending CSV 新推荐（补充，去重）。旧的有效 Core 不会因当天无 Scan 而消失。
    - pending CSV 只代表「本次 Scan 新产生的推荐事件」，不再是完整股票池的唯一来源。

    口径（复用 review.py:1526-1712 active_list / observation_list，不另造生命周期）：
    - 只认 Status ∈ ACTIVE_STATUSES（{"", "Active", "pending"}）
    - 只认 Tag ∈ BUCKET_MAP（Core_Dragon / Observation）；Trap_Warning 等历史遗留 Tag 排除
    - rec_price > 0（否则无法作为持仓跟踪）
    - 同一 (Ticker, Rec_Date, Tag) 去重取最新，绝不按 Ticker 合并两个不同事件
    """
    snapshots = snapshots or {}
    rows = []
    seen = set()

    # 来源 1：trade_history 的当前有效事件（按 Date 升序遍历，seen 去重保证同键取最新）
    ordered = sorted(
        trade_rows,
        key=lambda r: parse_date(r.get("Date")) or dt.date.min,
    )
    for r in ordered:
        ticker = clean_text(r.get("Ticker")).upper()
        if not ticker or not TICKER_RE.match(ticker):
            continue
        tag = clean_text(r.get("Tag"))
        if tag not in BUCKET_MAP:
            continue
        status = clean_text(r.get("Status"))
        if status not in ACTIVE_STATUSES:
            continue
        rec_date = parse_date(r.get("Date"))
        if rec_date is None:
            continue
        # 正式买入价 = trade_history 的 Price（推荐日真实 Open）。
        # 禁止 fallback 到 Scan_Ref_Price / Close_Price / Prev_Close —— 那些不是买入价。
        rec_price = parse_num(r.get("Price"))
        if not rec_price or rec_price <= 0:
            continue
        rec_date_str = rec_date.strftime("%Y-%m-%d")
        key = (ticker, rec_date_str, tag)
        if key in seen:
            continue
        seen.add(key)

        row = {"Ticker": ticker, "Date": rec_date_str}
        for tcol, pcol in _TRADE_TO_PENDING.items():
            row[pcol] = r.get(tcol, "")
        # rec_price 作为 Scan_Ref_Price（build_stocks 的价格回退链会用到）—— 保留旧逻辑，勿删
        row["Scan_Ref_Price"] = str(rec_price)
        # 独立买入价字段：正式买入价 = trade_history 的 Price（推荐日真实 Open）。
        # 与 Scan_Ref_Price（价格回退链）分离，供 stocks[].rec_price 与前端展示使用；
        # 不替代 Scan_Ref_Price，也不参与任何价格回退/回算。
        row["Rec_Price"] = str(rec_price)
        row["Prev_Close"] = r.get("Close_Price", "") or r.get("Price", "")
        if not row.get("Name"):
            row["Name"] = ticker
        _attach_snapshot_ai(row, ticker, rec_date_str, tag, snapshots)
        rows.append(row)

    # 来源 2：pending CSV 当天新推荐（补充；trade_history 已覆盖的同键跳过）
    for r in pending_rows:
        ticker = clean_text(r.get("Ticker")).upper()
        if not ticker:
            continue
        tag = clean_text(r.get("Tag"))
        if tag not in BUCKET_MAP:
            continue
        rec_date = parse_date(r.get("Date"))
        if rec_date is None:
            continue
        rec_date_str = rec_date.strftime("%Y-%m-%d")
        key = (ticker, rec_date_str, tag)
        if key in seen:
            continue
        seen.add(key)
        r = dict(r)
        r["Ticker"] = ticker
        r["Date"] = rec_date_str
        _attach_snapshot_ai(r, ticker, rec_date_str, tag, snapshots)
        rows.append(r)

    # 第三步去重：同一 (Ticker, bucket) 只保留最新 Rec_Date 的事件。
    # 依据 review.py 再次推荐语义：当前 card 使用最新的有效 Recommendation Event
    # （旧事件仍保留在 review.records[] / Review History，绝不合并删除）。
    final = {}
    for r in rows:
        bucket = BUCKET_MAP.get(r.get("Tag"), r.get("Tag"))
        key = (r.get("Ticker"), bucket)
        cur_date = r.get("Date") or ""
        existing = final.get(key)
        if existing is None or cur_date > (existing.get("Date") or ""):
            final[key] = r

    # 第四步过滤：只保留「有有效评分」的当前事件。
    # 有效评分 = Score 能成功解析为数字（parse_num 非 None）；N/A / 科技 / 空 / nan 等
    # 无法解析的均视为无有效评分，属于老推荐，从【当前展示池】排除。
    # 注意：这不是删除历史数据——被排除的事件仍完整保留在 review.records[] / Review History，
    # 其 AI Snapshot（ai_snapshot.csv）也原样保留；本步只影响 Dashboard 当前 Core/Observation 展示。
    scored = [r for r in final.values() if parse_num(r.get("Score")) is not None]

    # 第五步过滤（fail-closed）：只保留「有有效止损」的当前事件。
    # Stop_Loss 必须可解析为 float 且 > 0；空 / None / NaN / 非数字 / <= 0
    # （如「观望」「N/A」「绝对规避」等文本）均视为无有效止损，从【当前展示池】排除。
    # 注意：这不是删除历史数据——被排除的事件仍完整保留在 review.records[] / Review History，
    # 止损价本身不做任何推算/替换，也不使用当前价或 Rec_Price 代替；
    # 本步只影响 Dashboard 当前 Core/Observation 展示池。
    scored = [r for r in scored if is_valid_stop_loss(r.get("Stop_Loss"))]
    return sorted(scored, key=lambda r: (r.get("Ticker") or "", r.get("Date") or ""))


def effective_score(row):
    """Dashboard 展示用的综合分：优先 Final_Score，Final_Score 无法解析时回落到推荐评分 Score。

    trade_history.csv 里一部分旧事件只写了推荐评分 Score、没有综合分 Final_Score，
    若直接用 Final_Score，这些事件的 Final ring 会显示 N/A（明明 Score 有真实数字）。

    只影响 Dashboard 的展示字段 final_score，**不改变任何业务逻辑**：
    - build_current_event_rows() 的股票池过滤仍只看 Score 是否可解析（第 10B 规则不变）
    - 不影响 Core / Observation 生命周期、ACTIVE_STATUSES、Ticker+Rec_Date+Tag、
      AI Snapshot、Review milestone
    - 两者都不可解析时仍然返回 None（前端显示 N/A，绝不补 0）
    """
    fs = parse_num(row.get("Final_Score"))
    if fs is not None:
        return fs
    return parse_num(row.get("Score"))


def build_stocks(pending_rows, provider, kline_bars, anomalies, warnings=None):
    stocks = []
    kline_ok, kline_fail = 0, 0
    realtime_count, last_close_count = 0, 0
    warnings = warnings if warnings is not None else []

    for row in pending_rows:
        ticker = clean_text(row.get("Ticker")).upper()
        name = clean_text(row.get("Name")) or ticker
        raw_tag = clean_text(row.get("Tag"))
        bucket = BUCKET_MAP.get(raw_tag, raw_tag or "Unknown")

        if not TICKER_RE.match(ticker or ""):
            anomalies.append(f"pending 中出现异常 Ticker：{ticker!r}（Tag={raw_tag!r}）")
        if raw_tag not in BUCKET_MAP:
            anomalies.append(f"Ticker {ticker} 的 Tag 未识别：{raw_tag!r}（已原样写入 bucket）")

        prev_close = parse_num(row.get("Prev_Close"))
        ref_price = parse_num(row.get("Scan_Ref_Price"))
        pre_price = parse_num(row.get("Premarket_Price"))

        # 价格优先级与 scan.py 一致：盘前价 > 扫描参考价 > 前收
        if pre_price and pre_price > 0:
            price, price_src = pre_price, "Premarket_Price"
        elif ref_price and ref_price > 0:
            price, price_src = ref_price, "Scan_Ref_Price"
        elif prev_close and prev_close > 0:
            price, price_src = prev_close, "Prev_Close"
        else:
            price, price_src = None, None

        pre_chg = parse_num(row.get("Premarket_Change_Pct"))
        if pre_chg is not None:
            pending_change, pending_chg_src = pre_chg, "Premarket_Change_Pct"
        elif price and prev_close and prev_close > 0:
            pending_change = (price - prev_close) / prev_close * 100
            pending_chg_src = "computed(price vs Prev_Close)"
        else:
            pending_change, pending_chg_src = None, None

        stop = parse_num(row.get("Stop_Loss"))  # 兼容 "$76.33" / "观望"

        stock = {
            "ticker": ticker,
            "name": name,
            "bucket": bucket,
            "tag_raw": raw_tag,

            # 推荐事件标识（当前有效股票池口径）：AI 属于 Recommendation Event，
            # 用 recommendation_id = Ticker|Rec_Date|Tag 精确定位，禁止 Ticker-only。
            "recommendation_id": clean_text(row.get("Recommendation_ID")) or (
                f"{ticker}|{clean_text(row.get('Date')) or ''}|{raw_tag}" if raw_tag else None
            ),
            "recommendation_date": clean_text(row.get("Date")) or None,
            # 正式买入价 = trade_history 的 Price（推荐日真实 Open），经 Rec_Price 独立透传。
            # 与 price（当前价）/ prev_close（前收）语义严格区分，三者互不等同；
            # 仅用于展示，不参与任何价格回退、止损、PnL 或胜率计算。缺失时为 None（前端显示 —）。
            "rec_price": round_num(parse_num(row.get("Rec_Price")), 2),
            "recommendation_tag": raw_tag,
            "ai_snapshot_id": clean_text(row.get("Snapshot_ID")) or None,
            "ai_snapshot_date": clean_text(row.get("Snapshot_Update_Date")) or None,
            "ai_generated_at": clean_text(row.get("Snapshot_Generated_At")) or None,

            # price / price_source 在下面按「实时 > 最新完整收盘 > pending CSV」覆盖
            "price": None,
            "price_source": None,
            "current_price": None,
            "current_price_updated_at": None,
            "pending_price": round_num(price),
            "pending_price_source": price_src,
            "prev_close": round_num(prev_close),
            "change_1d": None,
            "change_1d_source": None,
            "pending_change_1d": round_num(pending_change, 4),
            "pending_change_1d_source": pending_chg_src,

            # 综合分兜底：Final_Score 缺失时回落到推荐评分 Score（见 effective_score 说明）
            "final_score": round_num(effective_score(row), 2),
            "quant_score": round_num(parse_num(row.get("Quant_Score")), 2),
            "ai_score": round_num(parse_num(row.get("AI_Score")), 2),
            "ai_score_display": _fmt_ai_staleness(
                round_num(parse_num(row.get("AI_Score")), 2),
                clean_text(row.get("Snapshot_Update_Date")) or None
            ),

            "fundamental_score": round_num(parse_num(row.get("Fundamental_Score")), 2),
            "technical_score": round_num(parse_num(row.get("Technical_Score_25")), 2),
            "risk_liquidity_score": round_num(parse_num(row.get("Risk_Liquidity_Score")), 2),

            "rsi": round_num(parse_num(row.get("RSI")), 2),
            "atr_pct": round_num(parse_num(row.get("ATR_Pct")), 4),
            "stop_loss": round_num(stop),
            "stop_method": clean_text(row.get("Stop_Method")) or None,

            "pe_ttm": round_num(parse_num(row.get("PE_TTM"))),
            "pe_forward": round_num(parse_num(row.get("PE_Forward"))),
            "pb": round_num(parse_num(row.get("PB"))),
            "eps_ttm": round_num(parse_num(row.get("EPS_TTM"))),
            "roe": round_num(parse_num(row.get("ROE"))),
            "revenue_growth": round_num(parse_num(row.get("Revenue_Growth"))),
            "earnings_growth": round_num(parse_num(row.get("Earnings_Growth"))),
            "profit_margin": round_num(parse_num(row.get("Profit_Margin"))),
            "market_cap": round_num(parse_num(row.get("Market_Cap")), 2),

            "market_regime": clean_text(row.get("Market_Regime")) or None,
            "vix": round_num(parse_num(row.get("VIX")), 4),

            "status": clean_text(row.get("Status")) or None,
            "technical_date": clean_text(row.get("Technical_Date")) or None,
            # G2b：持仓回退到最新快照时，scan_date 跟随快照日期（否则 UI 仍显示旧推荐日）
            "scan_date": (clean_text(row.get("Snapshot_Used_Date"))
                          or clean_text(row.get("Date")) or None),
            "avg_dollar_volume_20d": round_num(parse_num(row.get("Avg_Dollar_Volume_20D")), 2),
            "sector_rs_20d_pct": round_num(parse_num(row.get("Sector_RS_20D_Pct")), 4),
            "bias": round_num(parse_num(row.get("Bias")), 4),
            "event_score": round_num(parse_num(row.get("Event_Score")), 2),
            "technical_confirmations": clean_text(row.get("技术确认数")) or None,
            "technical_confirmation_signals": clean_text(row.get("技术确认信号")) or None,

            # AI 六段：直接透传 pending CSV 中 Scan 已生成的文本（本脚本不生成任何文案）
            "ai": {
                json_key: clean_text(row.get(csv_col))
                for csv_col, json_key in AI_FIELD_MAP
            },
        }

        # ---------- K 线 + 技术指标（先取，供当前价与涨跌幅使用） ----------
        bars = provider.daily_bars(ticker, days=max(kline_bars * 2, 260)) if provider.available else []
        # 二次防御：无论上游是否已过滤，这里再剔除未完成/未来 K 棒
        bars = QuoteProvider._filter_completed(bars)
        bars = bars[-kline_bars:] if bars else []
        if bars:
            kline_ok += 1
            if len(bars) < 60:
                warnings.append(
                    f"{ticker}: 仅取得 {len(bars)} 个完整交易日（目标 {kline_bars}，下限 60），"
                    f"MA50 等技术指标可靠性下降"
                )
        else:
            kline_fail += 1

        # ---------- 当前价补齐：实时报价 > 最新完整交易日 close > pending CSV ----------
        current_price, cur_src, cur_ts = None, None, None
        if provider.available:
            q = provider.quote(ticker)
            if q and q.get("price"):
                q_day = None
                if q.get("ts"):
                    try:
                        q_day = dt.datetime.fromtimestamp(
                            int(q["ts"]), tz=dt.timezone.utc
                        ).astimezone(dt.timezone(dt.timedelta(hours=-4))).date()
                    except Exception:
                        q_day = None
                if q.get("ts") is None:
                    cur_src = "realtime_unverified"   # yfinance fast_info 未返回时间戳
                    cur_ts = None
                elif q_day == now_us().date():
                    cur_src = "realtime"
                    cur_ts = dt.datetime.fromtimestamp(
                        int(q["ts"]), tz=dt.timezone.utc
                    ).strftime("%Y-%m-%dT%H:%M:%SZ")
                else:
                    cur_src = None                    # 报价已过期 -> 退回完整收盘价
                if cur_src in ("realtime", "realtime_unverified"):
                    current_price = q["price"]
                    if cur_src == "realtime":
                        realtime_count += 1
        if current_price is None and bars:
            current_price = bars[-1]["close"]
            cur_src = "last_close"
            cur_ts = bars[-1]["date"].strftime("%Y-%m-%d")
            last_close_count += 1

        live_change, live_chg_src = None, None
        if current_price and bars:
            if cur_src in ("realtime", "realtime_unverified"):
                base = bars[-1]["close"]          # 最近一个完整交易日收盘
                live_chg_src = "computed(current vs last completed close)"
            else:
                base = bars[-2]["close"] if len(bars) >= 2 else None
                live_chg_src = "computed(last close vs previous close)"
            if base:
                live_change = (current_price - base) / base * 100

        if live_change is not None:
            change_1d, chg_src = live_change, live_chg_src
        else:
            change_1d, chg_src = pending_change, pending_chg_src

        if current_price:
            display_price, display_price_src = current_price, cur_src
        else:
            display_price, display_price_src = price, "pending_csv"

        stock["price"] = round_num(display_price)
        stock["price_source"] = display_price_src
        stock["current_price"] = round_num(current_price)
        stock["current_price_updated_at"] = cur_ts
        stock["change_1d"] = round_num(change_1d, 4)
        stock["change_1d_source"] = chg_src

        if bars:
            closes = [b["close"] for b in bars]
            macd = calc_macd(closes)
            kdj = calc_kdj(bars)
            atr = calc_atr(bars)
            csv_rsi = parse_num(row.get("RSI"))
            stock["ohlcv"] = [
                {
                    "date": b["date"].strftime("%Y-%m-%d"),
                    "open": round_num(b["open"]),
                    "high": round_num(b["high"]),
                    "low": round_num(b["low"]),
                    "close": round_num(b["close"]),
                    "volume": b["volume"],
                }
                for b in bars
            ]
            stock["technical"] = {
                "ma20": round_num(sma(closes, 20)),
                "ma50": round_num(sma(closes, 50)),
                "kdj_j": round_num(kdj["j"], 2),
                "kdj_k": round_num(kdj["k"], 2),
                "kdj_d": round_num(kdj["d"], 2),
                "macd_hist": round_num(macd["hist"], 4) if macd else None,
                "macd": round_num(macd["macd"], 4) if macd else None,
                "macd_signal": round_num(macd["signal"], 4) if macd else None,
                "atr_abs": round_num(atr, 4),
                "atr_pct_computed": round_num((atr / closes[-1] * 100) if atr else None, 4),
                "rsi": round_num(csv_rsi if csv_rsi is not None else calc_rsi_wilder(closes), 2),
                "rsi_source": "pending_csv" if csv_rsi is not None else "computed_wilder_14",
                "bars_used": len(bars),
                "last_bar_date": bars[-1]["date"].strftime("%Y-%m-%d"),
                "bars_source": provider.last_source,
                "computed_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "status": "ok" if len(bars) >= 60 else "insufficient",
            }
            stock["ohlcv_status"] = "ok" if len(bars) >= 60 else f"insufficient({len(bars)} bars)"
        else:
            stock["ohlcv"] = []
            stock["technical"] = {
                "ma20": None, "ma50": None, "kdj_j": None, "kdj_k": None, "kdj_d": None,
                "macd_hist": None, "macd": None, "macd_signal": None,
                "atr_abs": None, "atr_pct_computed": None,
                "rsi": round_num(parse_num(row.get("RSI")), 2),
                "rsi_source": "pending_csv" if parse_num(row.get("RSI")) is not None else None,
                "bars_used": 0, "last_bar_date": None,
                "bars_source": None,
                "status": "unavailable",
                "reason": provider.network_error or "行情不可用",
                "error_log": provider.error_log.get(ticker),
            }
            stock["ohlcv_status"] = "unavailable"

        stocks.append(stock)

    stats = {
        "kline_ok": kline_ok,
        "kline_fail": kline_fail,
        "price_realtime": realtime_count,
        "price_last_close": last_close_count,
    }
    return stocks, stats


# ============================================================
# 6. GLOBAL MARKET
# ============================================================

def build_market(provider, regular_open=None):
    """全球市场资产：无论正常导出还是兜底降级流程，都必须实时抓取。

    数据口径（与东方财富 / Bloomberg 终端对齐）：
    - 美债收益率（US10Y/US2Y/US30Y）：优先 CNBC 现货收益率（Tradeweb 实时），
      直接采用其 last / change_pct；CNBC 失败回退 Yahoo 收益率指数实时报价，
      涨跌幅一律用 (现价 - 前收) / 前收 手动重算，不采用 yfinance 异常涨跌幅。
    - 三大股指：主抓 CME E-mini 期货（ES=F/NQ=F/YM=F，~23h 连续），
      盘外时段真实跳动；期货不可用回退现货指数。
    - 金 / 银：主抓伦敦现货（XAUUSD=X/XAGUSD=X），回退 COMEX 期货。
    - 实时报价不可用时回退最近一根已完成日线收盘价（明确标记 price_kind）；
      任何情况下都不读取、不复用旧 dashboard_data.json 里的宏观缓存。
    - JSON 记录 symbol_used：实际提供数据的 symbol（主抓 / 备用 / CNBC），
      主备切换全程透明可查。
    """
    updated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assets = []
    ok = 0
    regular_open = us_regular_session_open() if regular_open is None else regular_open

    # CNBC 现货收益率：每次运行批量抓一次（逐 symbol 轻量请求，独立成败）
    cnbc_wanted = [c for *_rest, c in MARKET_ASSETS if c]
    cnbc_rates = {}
    if provider.available and cnbc_wanted:
        try:
            cnbc_rates = fetch_cnbc_rates(cnbc_wanted)
        except Exception:
            cnbc_rates = {}

    for label, primary, fallback, group, unit, cnbc_sym, regular_only in MARKET_ASSETS:
        item = {
            "symbol": primary,
            "symbol_used": None,
            "name": label,
            "group": group,
            "unit": unit,
            "price": None,
            "change_1d": None,
            "change_5d": None,
            "change_20d": None,
            "updated_at": updated_at if provider.available else None,
            "available": False,
            "source": None,
            "price_kind": None,
            "error": provider.network_error,
        }
        if provider.available:
            # ---- 日线（5d/20d 基准与前收）：主抓 -> 备用 ----
            bars = provider.daily_bars(primary, days=40)
            bars_used = primary
            if not bars and fallback:
                bars = provider.daily_bars(fallback, days=40)
                bars_used = fallback if bars else primary
            closes = [b["close"] for b in bars] if bars else []

            # ---- 实时报价：主抓 -> 备用 ----
            quote = provider.quote(primary)
            quote_used = primary
            if not quote and fallback:
                quote = provider.quote(fallback)
                quote_used = fallback if quote else primary
            live_price = parse_num(quote.get("price")) if quote else None

            # ---- CNBC 现货收益率优先（美债）----
            rate = cnbc_rates.get(cnbc_sym) if cnbc_sym else None

            def chg_from(base_price, n):
                if len(closes) > n and closes[-(n + 1)]:
                    return (base_price / closes[-(n + 1)] - 1) * 100
                return None

            if rate:
                # CNBC：last 与 change_pct 直接采用（Tradeweb 实时口径）
                item.update({
                    "price": round_num(rate["price"]),
                    "change_1d": round_num(rate["change_pct"], 4),
                    "price_kind": "live",
                    "source": "cnbc",
                    "symbol_used": f"CNBC:{cnbc_sym}",
                    "quote_ts": rate.get("asof"),
                })
            elif regular_only and not regular_open:
                # 股指盘外：保持“上一常规交易日收盘”静态不变，绝不取盘前/盘后跳动
                if closes:
                    item.update({
                        "price": round_num(closes[-1]),
                        "change_1d": round_num(chg_from(closes[-1], 1), 4),
                        "price_kind": "daily_close_frozen",
                        "source": provider.last_source,
                        "symbol_used": bars_used,
                        "frozen_outside_session": True,
                    })
                else:
                    errs = provider.error_log.get(primary) or []
                    item["error"] = " | ".join(errs[-3:]) if errs else (provider.network_error or "无可用日线")
            elif live_price and live_price > 0:
                # 实时报价：涨跌幅手动重算 = (现价 - 前收) / 前收，不用 yfinance 异常涨跌幅
                # 前收 = 最近一根已完成日线收盘（closes[-1]），避免相对前前日
                prev_close = closes[-1] if closes else None
                chg1 = ((live_price / prev_close - 1) * 100) if prev_close else None
                item.update({
                    "price": round_num(live_price),
                    "change_1d": round_num(chg1, 4),
                    "price_kind": "live",
                    "source": quote.get("source") or provider.last_source,
                    "symbol_used": quote_used,
                    "quote_ts": quote.get("ts"),
                })
            elif closes:
                item.update({
                    "price": round_num(closes[-1]),
                    "change_1d": round_num(chg_from(closes[-1], 1), 4),
                    "price_kind": "daily_close",
                    "source": provider.last_source,
                    "symbol_used": bars_used,
                })

            if item["price"] is not None:
                item.update({
                    "change_5d": round_num(chg_from(item["price"], 5), 4),
                    "change_20d": round_num(chg_from(item["price"], 20), 4),
                    "available": True,
                    "error": None,
                })
                if bars:
                    item["last_bar_date"] = bars[-1]["date"].strftime("%Y-%m-%d")
                ok += 1
            else:
                # 记录该 symbol 在每个后端的真实失败原因，不编造价格
                errs = provider.error_log.get(primary) or []
                item["error"] = " | ".join(errs[-3:]) if errs else (provider.network_error or "无可用行情")
        assets.append(item)
    return assets, ok


# ============================================================
# 7. OPTIONS
# ============================================================

def classify_wall(value, source, oi):
    """
    严格区分真实 OI Wall / 成交量代理 Wall / OI 不可用。
    返回 (value, source, is_true_oi, note)
    """
    src = clean_text(source).upper()
    v = parse_num(value)
    oi_v = parse_num(oi)
    if v is None:
        if src and "INVALID" in src:
            return None, clean_text(source) or None, False, "源数据标记为无效 Wall，不可作为 OI 使用"
        if src:
            return None, clean_text(source), False, f"Wall 数值为空（源={clean_text(source)}）"
        return None, None, False, "无 Wall 数据"
    if "INVALID" in src:
        return v, clean_text(source), False, "源数据标记为无效 Wall，数值不可信"
    if "VOLUME" in src or "PROXY" in src:
        return v, clean_text(source), False, "成交量代理 Wall，不是真实 OI"
    if "OI" in src:
        return v, clean_text(source), True, "真实 OI Wall" + (f"（OI={oi_v}）" if oi_v else "")
    return v, clean_text(source) or None, False, "Wall 来源未知，无法确认是否为真实 OI"


# ============================================================
# Options 最终交易资格门槛（与 scan_us_option_engine.MIN_REWARD_RISK 同口径）
#
# 仅用于 Dashboard「Actionable Options」展示层过滤：
#   · 底层 option_strategies.csv 仍完整保留 Rejected 记录（审计/统计/历史分析）
#   · 只有 Status=Active 且 Reward/Risk >= 2.0 才进入用户可见的 Actionable 列表
#   · Reward/Risk 无法可靠计算时绝不默认 Active
# ============================================================
MIN_ACTIONABLE_REWARD_RISK = 2.0


def is_actionable_option(option):
    """判断一条期权记录是否属于最终可执行的 Actionable 推荐。"""
    if not option:
        return False
    status = str(option.get("status") or "").strip().lower()
    if status != "active":
        return False
    rr = parse_num(option.get("reward_risk"))
    if rr is None:
        return False
    try:
        rr = float(rr)
    except (TypeError, ValueError):
        return False
    if rr != rr:  # NaN
        return False
    return rr >= MIN_ACTIONABLE_REWARD_RISK


def build_options(option_rows, anomalies):
    out = []
    for row in option_rows:
        ticker = clean_text(row.get("Ticker")).upper()
        if not ticker:
            anomalies.append("option_strategies.csv 存在空 Ticker 行，已跳过")
            continue
        if not TICKER_RE.match(ticker):
            anomalies.append(f"option_strategies.csv 异常 Ticker：{ticker!r}")

        # premium 字段按优先级取，并记录来源，避免张冠李戴
        premium, premium_field = None, None
        for col in ("NetDebit", "EntryPrice", "PremiumCollected"):
            v = parse_num(row.get(col))
            if v is not None:
                premium, premium_field = v, col
                break

        call_wall, call_src, call_true, call_note = classify_wall(
            row.get("CallWall"), row.get("CallWallSource"), row.get("CallWallOI"))
        put_wall, put_src, put_true, put_note = classify_wall(
            row.get("PutWall"), row.get("PutWallSource"), row.get("PutWallOI"))

        out.append({
            "ticker": ticker,
            "name": clean_text(row.get("Name")) or ticker,
            "strategy": clean_text(row.get("Strategy")) or None,
            "option_type": clean_text(row.get("OptionType")) or None,
            "strategy_side": clean_text(row.get("StrategySide")) or None,
            "direction": clean_text(row.get("Direction")) or None,

            "strike": round_num(parse_num(row.get("Strike"))),
            "long_strike": round_num(parse_num(row.get("LongStrike"))),
            "short_strike": round_num(parse_num(row.get("ShortStrike"))),
            "expiry": clean_text(row.get("Expiry")) or None,
            "dte": int(parse_num(row.get("DTE"))) if parse_num(row.get("DTE")) is not None else None,

            "premium": round_num(premium),
            "premium_field": premium_field,
            "delta": round_num(parse_num(row.get("Delta")), 4),
            "put_delta": round_num(parse_num(row.get("PutDelta")), 4),
            "iv": round_num(parse_num(row.get("IV")), 4),
            "iv_regime": clean_text(row.get("IV_Regime")) or None,

            "break_even": round_num(parse_num(row.get("BreakEven"))),
            "max_loss": round_num(parse_num(row.get("MaxLoss"))),
            "max_profit": round_num(parse_num(row.get("MaxProfit"))),

            "entry_date": clean_text(row.get("EntryDate")) or None,
            "underlying_price": round_num(parse_num(row.get("UnderlyingPrice"))),
            "status": clean_text(row.get("Status")) or None,
            "reject_reason": clean_text(row.get("Reject_Reason")) or None,
            # gating 专用：保留原始精度，绝不 round（round 会把 1.99999 抹成 2.0 而误判 Active）
            "reward_risk": parse_num(row.get("RewardRisk")),
            "quantity": int(parse_num(row.get("Quantity"))) if parse_num(row.get("Quantity")) is not None else None,
            "stop_loss": clean_text(row.get("StopLoss")) or None,
            "reason": clean_text(row.get("Reason")) or None,
            "earnings_date": clean_text(row.get("EarningsDate")) or None,
            "earnings_days": int(parse_num(row.get("EarningsDays"))) if parse_num(row.get("EarningsDays")) is not None else None,
            "scan_score": round_num(parse_num(row.get("ScanScore")), 2),

            "call_wall": call_wall,
            "put_wall": put_wall,
            "wall_source": call_src or put_src,
            "call_wall_source": call_src,
            "put_wall_source": put_src,
            "call_wall_oi": round_num(parse_num(row.get("CallWallOI")), 2),
            "put_wall_oi": round_num(parse_num(row.get("PutWallOI")), 2),
            "call_wall_unavailable": False,
            "put_wall_unavailable": False,
            "wall_is_true_oi": bool(call_true and put_true),
            "wall_note": " | ".join([x for x in (f"CALL: {call_note}", f"PUT: {put_note}") if x]),
        })
    return out


# 期权 Wall 筛选阀门（可调参数）
MIN_WALL_OI = 100          # 单 Strike 最小持仓量阈值（张）；区间内最大 OI 低于此值视为无机构流动性
WALL_SPOT_LO = 0.5         # 现价合理区间下界系数：spot * 0.5
WALL_SPOT_HI = 1.5         # 现价合理区间上界系数：spot * 1.5


def _iter_chain_rows(df, col):
    """通用迭代 (strike, oi) 对，跳过 None/NaN。兼容 pandas Series 与测试用 fake。"""
    if df is None or col is None:
        return
    try:
        strikes = df["strike"]
        ois = df[col]
        sl = strikes.tolist() if hasattr(strikes, "tolist") else list(strikes)
        ol = ois.tolist() if hasattr(ois, "tolist") else list(ois)
    except Exception:
        return
    for s, oi in zip(sl, ol):
        if s is None or oi is None:
            continue
        try:
            s = float(s)
            oi = float(oi)
        except Exception:
            continue
        if s != s or oi != oi:  # NaN
            continue
        yield s, oi


def _max_oi_strike(df, spot=None, min_oi=MIN_WALL_OI):
    """返回 (strike, openInterest)：期权链中“现价合理区间 + 满足最小 OI”的未平仓量最大的那一行。

    两道过滤阀门（避免把低持仓散单 / 拆股遗留非标合约误判为主墙）：
      1. 现价合理区间：若给定 spot>0，仅保留 [spot*WALL_SPOT_LO, spot*WALL_SPOT_HI] 内的 strike。
      2. 最小持仓量阈值：区间内 OI 最大值 < min_oi（默认 100 张）视为无机构流动性 -> (None, None)。

    无效 / 全 0 / 越界 / 流动性不足 -> (None, None)，绝不返回任意 strike。
    """
    if df is None or getattr(df, "empty", True):
        return None, None
    col = None
    for c in ("openInterest", "open_interest", "OI"):
        if c in df.columns:
            col = c
            break
    if col is None or "strike" not in df.columns:
        return None, None

    lo = hi = None
    if spot is not None and spot > 0:
        lo, hi = spot * WALL_SPOT_LO, spot * WALL_SPOT_HI

    best_s = best_oi = None
    for s, oi in _iter_chain_rows(df, col):
        if lo is not None and not (lo <= s <= hi):   # 阀门 1：偏离现价过远
            continue
        if best_oi is None or oi > best_oi:
            best_s, best_oi = s, oi
    if best_oi is None:
        return None, None
    if best_oi < min_oi:                              # 阀门 2：区间内最大 OI 仍低于阈值
        return None, None
    return best_s, best_oi


def _fetch_option_chain(yf, symbol, expiry, tries=3, sleep_base=1.0):
    """带重试地抓取期权链；任何失败都抛异常由上层捕获，绝不伪造。

    - 请求到期日不在可用列表时，回退到“最近的可用的 >= 该日”的到期日，仍取不到则抛错。
    - 网络/限流等瞬时错误重试最多 tries 次，指数退避。
    """
    last = None
    for attempt in range(1, tries + 1):
        try:
            tk = yf.Ticker(symbol)
            avail = list(getattr(tk, "options", None) or [])
            use_expiry = expiry
            if expiry and expiry not in avail:
                cand = sorted([e for e in avail if e >= expiry]) if avail else []
                use_expiry = cand[0] if cand else (avail[0] if avail else None)
            if not use_expiry:
                raise ValueError(f"无可用到期日（请求 {expiry or 'N/A'}）")
            chain = tk.option_chain(use_expiry)
            return chain, use_expiry
        except Exception as e:  # noqa: BLE001 - yfinance 异常类型不可枚举，统一重试/上报
            last = e
            if attempt < tries:
                time.sleep(sleep_base * attempt)
    raise last or RuntimeError("期权链获取失败")


def _is_monthly_expiry(date_str):
    """标准月度期权到期日 = 当月第 3 个星期五（weekday==4 且 15<=day<=21）。

    月度合约通常是持仓量最集中的“主力量化墙”，作为特定到期日 OI 为空时的回退参考。
    """
    try:
        d = dt.datetime.strptime(str(date_str), "%Y-%m-%d").date()
    except Exception:
        return False
    return d.weekday() == 4 and 15 <= d.day <= 21


def _find_primary_monthly_wall(yf, symbol, preferred_expiry, tries=3, max_scan=12, spot=None):
    """特定到期日 OI 为空时的主力月度合约回退。

    流程：
      1. 取该标的全部可用到期日，筛出月度合约（第 3 周五），按离 preferred_expiry 由近到远排序。
      2. 先试最近的 1-2 个；若仍无 OI，再扫描其余月度（上限 max_scan 个）找任一有 OI 的。
      3. 返回 (call_strike, call_oi, put_strike, put_oi, used_expiry)；两侧任一有效即返回，
         仅当所有月度合约 OI 全为空 / 均不满足 Wall 筛选阀门才返回 None。

    绝不伪造数值：所有到期日都无有效 OI 时返回 None，交由上层标记 N/A。
    """
    try:
        tk = yf.Ticker(symbol)
        avail = list(getattr(tk, "options", None) or [])
    except Exception:
        return None
    if not avail:
        return None
    monthlies = sorted([e for e in avail if _is_monthly_expiry(e)])
    if not monthlies:  # 无法识别月度时用全部到期日兜底
        monthlies = sorted(avail)

    def _dist(e):
        try:
            ed = dt.datetime.strptime(e, "%Y-%m-%d").date()
        except Exception:
            return 1 << 30
        ref = preferred_expiry
        if ref:
            try:
                return abs((ed - dt.datetime.strptime(ref, "%Y-%m-%d").date()).days)
            except Exception:
                pass
        return abs((ed - dt.date.today()).days)

    ordered = sorted(monthlies, key=_dist)
    ordered = [e for e in ordered if e != preferred_expiry]  # 排除已尝试过的请求到期日

    scanned = 0
    for e in ordered:
        if scanned >= max_scan:
            break
        scanned += 1
        try:
            chain, _ = _fetch_option_chain(yf, symbol, e, tries=tries)
        except Exception:
            continue
        cs, co = _max_oi_strike(getattr(chain, "calls", None), spot=spot)
        ps, po = _max_oi_strike(getattr(chain, "puts", None), spot=spot)
        if cs is not None or ps is not None:   # 两侧任一通过 Wall 筛选阀门即采用
            return cs, co, ps, po, e
    return None


def _is_real_oi_source(src):
    """判断 wall 来源是否为“真实 OI”（期权链最大 OI 或主力月度合约回退）。"""
    return bool(src) and ("max_oi" in src or "near_month_primary" in src)


def enrich_option_walls(options, provider, anomalies, notes=None):
    """用 yfinance 真实期权链补齐缺失 / LEGACY_INVALID_WALL 的 Call Wall / Put Wall。

    口径（严格按 Open Interest，不用成交量代理）：
      Call Wall = 该到期日 Call 链中 openInterest 最大的 strike
      Put  Wall = 该到期日 Put  链中 openInterest 最大的 strike

    特定到期日 OI 为空（远期/薄合约常态）时的回退：
      自动取该标的全部到期日，筛选月度合约（第 3 周五），回退到离请求到期日最近的
      1-2 个主力月度合约作为参考 Wall，wall_source 标 "yfinance_near_month_primary"。
      仅当所有到期日 OI 全为空才标记 N/A，**绝不伪造数值**。

    只处理 wall 为空或来源标记含 INVALID 的条目；已有真实 OI 的不动。
    取不到期权链时保留原标记并记入 anomalies，**绝不伪造数值**。
    """
    yf = getattr(provider, "_yf", None)
    if yf is None:
        if notes is not None:
            notes.append("yfinance 不可用，跳过期权 Wall 计算，保留源数据原标记（不伪造）。")
        return []

    def _needs(o, key, src_key):
        return o.get(key) is None or "INVALID" in ((o.get(src_key) or "").upper())

    fixed = []
    for o in options:
        need_call = _needs(o, "call_wall", "call_wall_source")
        need_put = _needs(o, "put_wall", "put_wall_source")
        if not (need_call or need_put):
            continue

        symbol = o.get("ticker")
        expiry = o.get("expiry")
        spot = parse_num(o.get("underlying_price"))   # 现价：用于 Wall 合理区间过滤
        try:
            chain, used_expiry = _fetch_option_chain(yf, symbol, expiry, tries=3)
        except Exception as e:
            anomalies.append(
                f"{symbol}: 期权链获取失败（{type(e).__name__}: {e}），保留原 Wall 标记，不伪造数值")
            continue

        call_strike, call_oi = (None, None)
        put_strike, put_oi = (None, None)
        if need_call:
            call_strike, call_oi = _max_oi_strike(getattr(chain, "calls", None), spot=spot)
        if need_put:
            put_strike, put_oi = _max_oi_strike(getattr(chain, "puts", None), spot=spot)

        # ---- 主力月度合约回退：特定到期日 OI 为空时不直接放弃 ----
        primary_used = None
        primary_note = None
        if (need_call and call_strike is None) or (need_put and put_strike is None):
            primary = _find_primary_monthly_wall(yf, symbol, expiry, tries=3, spot=spot)
            if primary:
                pcs, pco, pps, ppo, pexp = primary
                if need_call and call_strike is None:
                    call_strike, call_oi = pcs, pco
                if need_put and put_strike is None:
                    put_strike, put_oi = pps, ppo
                primary_used = pexp
                primary_note = (
                    f"原始到期日 {expiry or 'N/A'} OI 为空，已自动回退主力月度合约 "
                    f"{pexp}（NEAR_MONTH_PRIMARY）")

        changed = False
        parts = []
        if primary_note:
            parts.append(primary_note)
        # ---- Call Wall：仅在拿到真实 OI 时赋值；否则显式标记 N/A，绝不给默认数值 ----
        if need_call:
            if call_strike is not None:
                o["call_wall"] = round_num(call_strike)
                o["call_wall_oi"] = round_num(call_oi)
                o["call_wall_source"] = ("yfinance_near_month_primary" if primary_used
                                         else "yfinance_option_chain_max_oi")
                parts.append(f"CALL: 真实期权链 OI 最大 strike={call_strike}（OI={call_oi}）")
                changed = True
            else:
                o["call_wall"] = None
                o["call_wall_oi"] = None
                o["call_wall_unavailable"] = True
                parts.append("CALL: 所有到期日期权链均无有效 OI，Call Wall = N/A，不伪造数值")
        # ---- Put Wall：同上 ----
        if need_put:
            if put_strike is not None:
                o["put_wall"] = round_num(put_strike)
                o["put_wall_oi"] = round_num(put_oi)
                o["put_wall_source"] = ("yfinance_near_month_primary" if primary_used
                                        else "yfinance_option_chain_max_oi")
                parts.append(f"PUT: 真实期权链 OI 最大 strike={put_strike}（OI={put_oi}）")
                changed = True
            else:
                o["put_wall"] = None
                o["put_wall_oi"] = None
                o["put_wall_unavailable"] = True
                parts.append("PUT: 所有到期日期权链均无有效 OI，Put Wall = N/A，不伪造数值")

        if changed:
            o["wall_source"] = ("yfinance_near_month_primary" if primary_used
                                else "yfinance_option_chain_max_oi")
            o["wall_is_true_oi"] = bool(
                _is_real_oi_source(o.get("call_wall_source"))
                and _is_real_oi_source(o.get("put_wall_source")))
            o["wall_expiry_used"] = primary_used or used_expiry
        if parts:
            o["wall_note"] = " | ".join(parts)
        if changed or parts:
            fixed.append(symbol)

    if notes is not None:
        if fixed:
            notes.append("期权 Wall 已按真实期权链 OI 重算：" + "、".join(sorted(set(fixed))))
        else:
            notes.append("期权 Wall 本次未重算（无缺失项或期权链不可用）。")
    return fixed


# ============================================================
# 8. REVIEW
# ============================================================

def _event_key(ticker, rec_date, tag):
    return (str(ticker).upper(), str(rec_date), str(tag))


def build_events(trade_rows, review_rows, anomalies):
    """
    复刻 review.py 的推荐事件账本（review.py:2100-2248）：
    - 主键 = (Ticker, Rec_Date, Tag)
    - 来源优先级：review_history.csv（含 Cur_Price 兜底） > trade_history.csv 补充
    同时返回 price_lookup：key -> 该推荐最近一次有价格的 Review 快照价
    """
    events = {}
    price_lookup = {}
    # 价格兜底：最新一条的 Cur_Price 为空时，回退到该推荐最近一次「有 Cur_Price」的快照
    # （trade_history.Close_Price 是建仓快照价，不能当现价用，故不采用）
    groups = {}
    for r in review_rows:
        ticker = clean_text(r.get("Ticker")).upper()
        rec_date = parse_date(r.get("Rec_Date"))
        tag = clean_text(r.get("Tag"))
        if not ticker or rec_date is None:
            continue
        key = _event_key(ticker, rec_date.strftime("%Y-%m-%d"), tag)
        rv_date = parse_date(r.get("Review_Date")) or dt.date.min
        groups.setdefault(key, []).append((rv_date, r))

    for key, items in groups.items():
        items.sort(key=lambda x: x[0])
        latest_row = items[-1][1]
        priced = [r for _, r in items if parse_num(r.get("Cur_Price")) is not None]
        row = priced[-1] if priced else latest_row
        ticker, rec_date_str, tag = key
        rec_price = parse_num(row.get("Rec_Price"))
        cur = parse_num(row.get("Cur_Price"))
        pnl = parse_num(row.get("PnL_Pct"))
        if pnl is None and cur is not None and rec_price and rec_price > 0:
            pnl = round((cur - rec_price) / rec_price * 100, 2)
        status = clean_text(row.get("Status"))
        events[key] = {
            "ticker": ticker,
            "name": clean_text(row.get("Name")) or ticker,
            "rec_date": rec_date_str,
            "tag": tag,
            "status": status,
            "rec_price": rec_price,
            "cur_price": cur,
            "pnl": pnl,
            # 明细展示用（review_history.csv 原始列，不做任何推算/不触碰 AI 文本）
            "days_held": parse_num(row.get("Days_Held")),
            "stop_loss": parse_num(row.get("Stop_Loss")),
            "score": clean_text(row.get("Score")) or None,
            "source": "review_history",
            # 里程碑（5D/10D/20D + Review_Stage）：只透传 review_history.csv 原值，绝不重算。
            # 取该事件「最新快照」latest_row——里程碑随交易日推移单调补齐，最新行最完整。
            "price_5d": parse_num(latest_row.get("Price_5D")),
            "pnl_5d": parse_num(latest_row.get("PnL_5D")),
            "price_10d": parse_num(latest_row.get("Price_10D")),
            "pnl_10d": parse_num(latest_row.get("PnL_10D")),
            "price_20d": parse_num(latest_row.get("Price_20D")),
            "pnl_20d": parse_num(latest_row.get("PnL_20D")),
            "review_stage": clean_text(latest_row.get("Review_Stage")) or None,
        }
        if cur is not None:
            price_lookup[key] = cur

    # 来源 2：trade_history.csv 补充（不覆盖来源 1）
    for r in trade_rows:
        ticker = clean_text(r.get("Ticker")).upper()
        rec_date = parse_date(r.get("Date"))
        tag = clean_text(r.get("Tag"))
        if not ticker or rec_date is None:
            continue
        if not TICKER_RE.match(ticker):
            anomalies.append(f"trade_history.csv 异常 Ticker：{ticker!r}")
        key = _event_key(ticker, rec_date.strftime("%Y-%m-%d"), tag)
        if key in events:
            continue
        # 正式买入价 = trade_history 的 Price（推荐日真实 Open）；不 fallback 到其它价格列。
        rec_price = parse_num(r.get("Price"))
        status = clean_text(r.get("Status"))
        exit_price = parse_num(r.get("Exit_Price"))
        cur = exit_price if (status in CLOSED_STOCK_STATUSES and exit_price is not None) else None
        pnl = ((cur - rec_price) / rec_price * 100) if (cur and rec_price and rec_price > 0) else None
        # 明细展示用（trade_history.csv 原始列；该表无 Days_Held，按 Exit_Date/今日与 Rec_Date 的天数差计算，
        # 与 review.py:1651 (REVIEW_SESSION_DATE - rec_date).days 的口径一致）
        days_held = None
        end_date = parse_date(r.get("Exit_Date")) or now_us().date()
        if rec_date is not None:
            days_held = (end_date - rec_date).days
        events[key] = {
            "ticker": ticker,
            "name": clean_text(r.get("Name")) or ticker,
            "rec_date": rec_date.strftime("%Y-%m-%d"),
            "tag": tag,
            "status": status,
            "rec_price": rec_price,
            "cur_price": cur,
            "pnl": round(pnl, 2) if pnl is not None else None,
            "days_held": days_held,
            "stop_loss": parse_num(r.get("Stop_Loss")),
            "score": clean_text(r.get("Score")) or None,
            "source": "trade_history",
        }
    return list(events.values()), price_lookup


def build_review_records(events, asof=None, snapshots=None):
    """把 build_events() 的推荐事件账本「原样展开」为 Review 历史明细。

    设计约束（不改变任何既有口径）：
    - 不重新计算 Review：只是把 build_events() 已算好的事件对象映射成展示字段；
    - 去重复用现有 _event_key(ticker, rec_date, tag)，不新造第二套 key；
    - 排序 rec_date DESC（同日按 ticker ASC）；
    - AI 文本只来自 ai_snapshot.csv 的 (Ticker, Rec_Date, Tag) 精确匹配；
      匹配不到就是 null，绝不按 Ticker 回退到 ai_text_cache.csv 或历史 pending CSV。
    """
    if asof is None:
        asof = now_us()
    snapshots = snapshots or {}
    base_date = asof.date() if isinstance(asof, dt.datetime) else asof

    seen = {}
    for e in events:
        ticker = clean_text(e.get("ticker")).upper()
        rec_date = parse_date(e.get("rec_date"))
        tag = clean_text(e.get("tag"))
        if not ticker or rec_date is None:
            continue
        key = _event_key(ticker, rec_date.strftime("%Y-%m-%d"), tag)
        if key in seen:
            continue

        days_held = e.get("days_held")
        if days_held is None:
            days_held = (base_date - rec_date).days   # 与 review.py:1651 同口径的天数差
        try:
            days_held = int(days_held)
        except (TypeError, ValueError):
            days_held = None

        # AI Snapshot：只用 (Ticker, Rec_Date, Tag) 三元组精确匹配，匹配不到就是 null。
        # 禁止 Ticker-only 回退——否则 MGM|2026-09-22|Core 的文本会错配到 MGM|2026-09-10|Observation。
        snap = snapshots.get(key)
        ai_snapshot = None
        if snap:
            ai_snapshot = {
                "snapshot_id": snap.get("snapshot_id"),
                "snapshot_type": snap.get("snapshot_type"),
                "update_date": snap.get("update_date"),
            }
            ai_snapshot.update({k: v for k, v in (snap.get("texts") or {}).items() if v})

        seen[key] = {
            "event_id": f"{key[0]}|{key[1]}|{key[2]}",
            "ticker": key[0],
            "name": e.get("name") or key[0],
            "rec_date": key[1],
            "tag": key[2],
            "status": e.get("status") or None,
            "rec_price": e.get("rec_price"),
            "cur_price": e.get("cur_price"),
            "pnl_pct": e.get("pnl"),
            "days_held": days_held,
            "stop_loss": e.get("stop_loss"),
            "score": e.get("score"),
            "source": e.get("source"),
            "ai_snapshot": ai_snapshot,
            # 里程碑：只透传 build_events() 从 review_history.csv 读到的原值，不在此重算。
            "price_5d": e.get("price_5d"),
            "pnl_5d": e.get("pnl_5d"),
            "price_10d": e.get("price_10d"),
            "pnl_10d": e.get("pnl_10d"),
            "price_20d": e.get("price_20d"),
            "pnl_20d": e.get("pnl_20d"),
            "review_stage": e.get("review_stage"),
        }

    records = list(seen.values())
    records.sort(key=lambda r: r["ticker"] or "")
    records.sort(key=lambda r: r["rec_date"] or "", reverse=True)
    return records


def build_active_positions(trade_rows, cutoff, price_lookup, stock_price_map):
    """
    实际持仓候选：完全按 review.py:1542-1557 的口径 ——
    只认 trade_history 中 status ∈ {"", "Active", "pending"} 的非 Observation 推荐事件，
    （trade_history.Close_Price 是建仓快照价，不能当现价，故不作为价格来源）
    """
    out = []
    for r in trade_rows:
        ticker = clean_text(r.get("Ticker")).upper()
        rec_date = parse_date(r.get("Date"))
        tag = clean_text(r.get("Tag"))
        if not ticker or rec_date is None or rec_date < cutoff:
            continue
        if tag == "Observation":
            continue
        status = clean_text(r.get("Status"))
        if status not in ACTIVE_STATUSES:
            continue
        # 正式买入价 = trade_history 的 Price（推荐日真实 Open）；不 fallback 到其它价格列。
        rec_price = parse_num(r.get("Price"))
        if not rec_price or rec_price <= 0:
            continue
        key = _event_key(ticker, rec_date.strftime("%Y-%m-%d"), tag)
        cur = stock_price_map.get(ticker)
        if cur is None:
            cur = price_lookup.get(key)
        pnl = round((cur - rec_price) / rec_price * 100, 2) if (cur and rec_price > 0) else None
        out.append({"ticker": ticker, "tag": tag, "status": status, "rec_date": key[1],
                    "rec_price": rec_price, "cur_price": cur, "pnl": pnl})
    return out


def backfill_event_prices(events, provider, price_map, notes=None, max_symbols=80):
    """为缺少当前价的推荐事件补价（Review 口径不变，只补价格这一项输入）。

    事件记账里有很多历史推荐标的，它们不在当期 pending 池内，只补当期 8 只
    并不能解决 partial。因此这里按事件 ticker 单独取价：
    实时报价优先，其次最新完整交易日 close。取不到就不补（保持 null）。
    """
    if not provider.available:
        return {"fetched": 0, "attempted": 0, "sources": {}}

    need = sorted({e["ticker"] for e in events
                   if e["pnl"] is None and e["ticker"] not in price_map
                   and TICKER_RE.match(e["ticker"] or "")})
    if not need:
        return {"fetched": 0, "attempted": 0, "sources": {}}

    if len(need) > max_symbols:
        if notes is not None:
            notes.append(f"需要补价的历史标的 {len(need)} 个，本次按上限只处理前 {max_symbols} 个")
        need = need[:max_symbols]

    sources = {}
    for t in need:
        q = provider.quote(t)
        if q and q.get("price"):
            price_map[t] = q["price"]
            sources[t] = "realtime"
            continue
        bars = provider.daily_bars(t, days=5)
        if bars:
            price_map[t] = bars[-1]["close"]
            sources[t] = "last_close"
    return {"fetched": len(sources), "attempted": len(need), "sources": sources}


def build_review(events, price_lookup, trade_rows, stock_price_map, notes, missing):
    asof = now_us()
    cutoff = asof.date() - dt.timedelta(days=30)   # review.py:2267 近 30 天窗口

    def in_window(e):
        d = parse_date(e["rec_date"])
        return d is not None and d >= cutoff

    # 用本次 K 线抓到的最后收盘价刷新当前价（与 review.py price_map_today 作用一致）
    refreshed = 0
    for e in events:
        if e["cur_price"] is None and e["ticker"] in stock_price_map:
            e["cur_price"] = stock_price_map[e["ticker"]]
            refreshed += 1
        if e["pnl"] is None and e["cur_price"] is not None and e["rec_price"]:
            e["pnl"] = round((e["cur_price"] - e["rec_price"]) / e["rec_price"] * 100, 2)

    win = [e for e in events if in_window(e)]
    core_events = [e for e in win if e["tag"] != "Observation"]      # review.py:2302
    obs_events = [e for e in win if e["tag"] == "Observation"]       # review.py:2307

    def split(events_):
        closed_all = [e for e in events_ if e["status"] in CLOSED_STOCK_STATUSES]
        open_all = [e for e in events_ if e["status"] not in CLOSED_STOCK_STATUSES]
        closed = [e for e in closed_all if e["pnl"] is not None]
        opened = [e for e in open_all if e["pnl"] is not None]
        return closed, opened, closed_all, open_all

    core_closed, core_open, core_closed_all, core_open_all = split(core_events)
    obs_closed, obs_open, obs_closed_all, obs_open_all = split(obs_events)

    # 实际持仓：review.py:1542-1557 口径（见 build_active_positions）
    active_candidates = build_active_positions(trade_rows, cutoff, price_lookup, stock_price_map)
    active = [e for e in active_candidates if e["pnl"] is not None]

    def kpi(resolved, total_all):
        """
        返回 (value, status, unresolved)。
        缺当前价导致一条都算不出来时输出 null —— 绝不把「没数据」伪装成 0。
        """
        unresolved = max(0, total_all - len(resolved))
        if len(resolved) > 0:
            return len(resolved), ("complete" if unresolved == 0 else "partial"), unresolved
        if unresolved > 0:
            return None, f"unavailable：{unresolved} 条事件缺当前价，未计入", unresolved
        return 0, "complete", 0

    core_closed_v, core_closed_s, core_closed_u = kpi(core_closed, len(core_closed_all))
    core_open_v, core_open_s, core_open_u = kpi(core_open, len(core_open_all))
    obs_closed_v, obs_closed_s, obs_closed_u = kpi(obs_closed, len(obs_closed_all))
    obs_open_v, obs_open_s, obs_open_u = kpi(obs_open, len(obs_open_all))
    active_v, active_s, active_u = kpi(active, len(active_candidates))

    def win_rate(items):
        if not items:
            return None
        w = sum(1 for e in items if (e["pnl"] or 0) > 0)
        return round(w / len(items) * 100, 2)

    unresolved = sum(1 for e in win if e["pnl"] is None)
    if unresolved:
        notes.append(
            f"近30天 {len(win)} 条推荐事件中有 {unresolved} 条无法取得当前价"
            f"（未平仓且无 Cur_Price 兜底、本次也未抓到行情），这些事件不计入 Completed/Current 计数；"
            f"受影响的 KPI 已标记 partial / unavailable。"
        )
    for name, st in (("core_closed_count", core_closed_s), ("core_open_count", core_open_s),
                     ("observation_closed_count", obs_closed_s), ("observation_open_count", obs_open_s),
                     ("actual_active_count", active_s)):
        if st != "complete":
            missing.append(f"review.{name} ({st})")

    review = {
        "window_days": 30,
        "as_of_us": asof.strftime("%Y-%m-%d %H:%M:%S"),
        "window_start": cutoff.strftime("%Y-%m-%d"),

        "core_closed_count": core_closed_v,
        "core_open_count": core_open_v,
        "observation_closed_count": obs_closed_v,
        "observation_open_count": obs_open_v,
        "actual_active_count": active_v,

        "core_closed_count_status": core_closed_s,
        "core_open_count_status": core_open_s,
        "observation_closed_count_status": obs_closed_s,
        "observation_open_count_status": obs_open_s,
        "actual_active_count_status": active_s,
        "core_closed_unresolved": core_closed_u,
        "core_open_unresolved": core_open_u,
        "observation_closed_unresolved": obs_closed_u,
        "observation_open_unresolved": obs_open_u,
        "actual_active_unresolved": active_u,

        "core_event_count": len(core_events),
        "observation_event_count": len(obs_events),
        "actual_active_candidate_count": len(active_candidates),

        "core_closed_win_rate": win_rate(core_closed),
        "core_open_win_rate": win_rate(core_open),
        "observation_closed_win_rate": win_rate(obs_closed),
        "observation_open_win_rate": win_rate(obs_open),
        "actual_active_win_rate": win_rate(active),

        "stop_loss_hit_count": sum(
            1 for e in win
            if e["status"] in {"Stop_Loss_Hit", "移动止损清仓", "止损触发清仓"}
        ),
        "price_source": "ohlcv_last_close" if stock_price_map else "review_history_Cur_Price / Exit_Price",
        "price_refreshed_count": refreshed,
        "unresolved_pnl_events": unresolved,
        "notes": notes,
        "missing_fields": missing,
    }
    return review


# ============================================================
# 9. HISTORY
# ============================================================

def build_history(review_rows, notes):
    """以 review_history.csv 的每日快照构造基础 history。"""
    if not review_rows:
        notes.append("history：缺少 review_history.csv，无法构造历史序列（留空，不伪造）。")
        return []

    by_date = {}
    for r in review_rows:
        d = parse_date(r.get("Review_Date"))
        ticker = clean_text(r.get("Ticker")).upper()
        rec_date = parse_date(r.get("Rec_Date"))
        tag = clean_text(r.get("Tag"))
        status = clean_text(r.get("Status"))
        if d is None or not ticker:
            continue
        slot = by_date.setdefault(d, {"Core_Dragon": set(), "Observation": set()})
        if tag in ("Core_Dragon", "Observation") and status in OPEN_TRACK_STATUSES:
            slot[tag].add((ticker, rec_date.strftime("%Y-%m-%d") if rec_date else ""))

    hist = []
    for d in sorted(by_date.keys()):
        slot = by_date[d]
        hist.append({
            "date": d.strftime("%Y-%m-%d"),
            "core_count": len(slot["Core_Dragon"]),
            "observation_count": len(slot["Observation"]),
        })
    notes.append(
        "history：基于 review_history.csv 的每日快照，统计口径=当日仍在跟踪(持仓中/观察推荐)"
        "的去重推荐事件数（Ticker+Rec_Date），非当日新增数。"
    )
    return hist


# ============================================================
# 10. 主流程
# ============================================================

def count_nulls(stocks, keys):
    """统计指定字段为 null 的股票数量。"""
    res = {}
    for k in keys:
        res[k] = sum(1 for s in stocks if s.get(k) is None)
    return res


def _read_exit_rules(data_dir: Path):
    """读取 strategy_params.json 的 exit 段 → 前端展示用的风控阈值（只读透传）。

    为什么需要：前端要说明「止盈价何时激活」。真实规则是
    浮盈 ≥ breakeven_trigger_pct 后把止损抬到保本，≥ profit_lock_N_pct 锁利；
    这些阈值来自 strategy_params.json，绝不在前端硬编码。
    """
    p = data_dir / "strategy_params.json"
    if not p.exists():
        return None
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] strategy_params.json 解析失败（{e}），exit_rules 输出 null")
        return None
    ex = cfg.get("exit") or {}
    keys = (
        "breakeven_trigger_pct", "breakeven_floor_multiplier",
        "profit_lock_1_pct", "profit_lock_1_drawdown_pct",
        "profit_lock_2_pct", "profit_lock_2_drawdown_pct",
        "profit_lock_3_pct", "profit_lock_3_drawdown_pct",
        "early_stop_pct",
    )
    out = {k: round_num(parse_num(ex.get(k)), 2) for k in keys}
    return out if any(v is not None for v in out.values()) else None


def _augment_target_actuals(target, positions):
    """给「AI 目标持仓」补上账本实际执行情况（只读对比，不改目标文件）。

    目标行语义：BUY = 本轮计划建仓（Target_Shares 为目标股数）；HOLD = 目标股数=当前持股。
    实际值全部来自 positions（OPEN 持仓）：
      actual_shares / actual_entry_price / actual_entry_date / actual_stop_loss_price
    派生：
      shares_delta         = 目标股数 − 实际持股（正=还差多少股，负=超配）
      entry_price_diff_pct = 实际入场价相对参考价的偏离（%）
      fill_status          = pending / partial / aligned / over / exit_pending
    """
    pos_by = {str(p.get("ticker") or "").upper(): p for p in (positions or [])}
    for t in target or []:
        tk = str(t.get("ticker") or "").upper()
        p = pos_by.get(tk)
        actual_shares = int(p.get("shares") or 0) if p else 0
        target_shares = int(t.get("target_shares") or 0)
        t["actual_shares"] = actual_shares
        t["actual_entry_price"] = p.get("entry_price") if p else None
        t["actual_entry_date"] = p.get("entry_date") if p else None
        t["actual_stop_loss_price"] = p.get("stop_loss_price") if p else None
        t["shares_delta"] = target_shares - actual_shares

        ref = parse_num(t.get("ref_price"))
        entry = parse_num(t.get("actual_entry_price"))
        t["entry_price_diff_pct"] = round_num((entry / ref - 1) * 100, 2) if (ref and entry) else None

        act = str(t.get("action") or "").upper()
        if act == "SELL":
            t["fill_status"] = "exit_pending" if actual_shares > 0 else "aligned"
        elif actual_shares == 0 and target_shares > 0:
            t["fill_status"] = "pending"
        elif actual_shares < target_shares:
            t["fill_status"] = "partial"
        elif actual_shares == target_shares:
            t["fill_status"] = "aligned"
        else:
            t["fill_status"] = "over"
    return target


def _read_portfolio_target(data_dir: Path):
    """读 portfolio_50000_target.csv → 目标持仓列表（前端「AI 目标持仓」板块用）。

    文件不存在返回 None；解析失败返回 None。字段映射到前端友好命名。
    """
    p = data_dir / "portfolio_50000_target.csv"
    if not p.exists():
        return None
    try:
        rows = read_csv_rows(p)
    except Exception as e:
        log(f"[WARN] 目标持仓读取失败（{e}），target 输出 null")
        return None
    out = []
    for r in rows:
        out.append({
            "scan_date": clean_text(r.get("Scan_Date")) or None,
            "ticker": clean_text(r.get("Ticker")).upper() or None,
            "action": clean_text(r.get("Action")).upper() or None,
            "target_shares": int(parse_num(r.get("Target_Shares")) or 0),
            "ref_price": round_num(parse_num(r.get("Ref_Price")), 2),
            "stop_loss": clean_text(r.get("Stop_Loss")) or None,
            "stop_loss_price": round_num(parse_num(r.get("Stop_Loss")), 2),
            "ai_reason": clean_text(r.get("AI_Reason")) or None,
        })
    return out


# 哨兵：market_indicators.json 不存在（flag 关 / 两源失败未写文件）时返回，
# 用于「不注入键」——保证 flag 关时 dashboard_data.json 与现在逐字节一致。
_MARKET_INDICATORS_MISSING = object()


def _read_market_indicators(data_dir: Path):
    """读 market_indicators.json → 注入 dashboard_data.json 的 market_indicators。

    设计（与 macro/portfolio.target 的 fail-closed 一致）：
      · 文件不存在（flag 关，或两源都失败未写文件）→ 返回哨兵，调用方**不注入键**，
        从而 dashboard_data.json 与现在逐字节一致（frontend 板块始终隐藏）。
      · 文件存在但解析失败 → 返回 None（前端板块隐藏，但不改变「键存在」这一事实，
        因为 flag 开且至少一源成功才会写文件）。
      · 文件正常 → 返回其 dict（fear_greed / fedwatch 各自可能为 null）。
    """
    p = data_dir / "dashboard" / "data" / "market_indicators.json"
    if not p.exists():
        return _MARKET_INDICATORS_MISSING
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 市场情绪指标读取失败（{e}），market_indicators 输出 null")
        return None


# 哨兵：market_ai_commentary.json 不存在 → 不注入键（前端显示「AI 解读 pending」）。
_MARKET_AI_MISSING = object()


def _read_market_ai(data_dir: Path):
    """读「市场情绪 AI 解读」→ 注入 dashboard_data.json 的 `market_ai`。

    数据由**外部研究**（GPT）写入 `dashboard/data/market_ai_commentary.json`；
    导出层只做透传与清洗，**绝不调用任何 AI**（与 fetch_market_indicators.py 的
    「纯行情/概率数据」边界一致）。

    fail-closed：
      · 文件不存在 → 哨兵（不注入键 → 前端显示 pending 占位）；
      · 解析失败/非对象 → None；
      · 正常 → {generated_at, model, summary, sections[{title,text}]}（最多 10 段）。
    """
    p = data_dir / "dashboard" / "data" / "market_ai_commentary.json"
    if not p.exists():
        return _MARKET_AI_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 市场 AI 解读读取失败（{e}），market_ai 输出 null")
        return None
    if not isinstance(raw, dict):
        return None
    sections = []
    for s in (raw.get("sections") or [])[:10]:
        if not isinstance(s, dict):
            continue
        text = clean_text(s.get("text"))
        if not text:
            continue
        sections.append({
            "title": clean_text(s.get("title")) or None,
            "text": text,
        })
    return {
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "model": clean_text(raw.get("model")) or None,
        "summary": clean_text(raw.get("summary")) or None,
        "sections": sections,
    }


# 哨兵：serenity_verified.json 不存在时返回，用于「不注入键」。
_SERENITY_VERIFIED_MISSING = object()


def _read_serenity_verified(data_dir: Path):
    """读 serenity 供应链研究优先级的**联网核验层**（只补证据，不改排名）。"""
    p = data_dir / "dashboard" / "data" / "serenity_verified.json"
    if not p.exists():
        return _SERENITY_VERIFIED_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    items = []
    for r in (raw.get("items") or [])[:20]:
        if not isinstance(r, dict):
            continue
        items.append({
            "ticker": (clean_text(r.get("ticker")) or "").upper() or None,
            "earnings_date": clean_text(r.get("earnings_date")) or None,
            "missing": [clean_text(x) for x in (r.get("missing") or []) if clean_text(x)],
            "status": clean_text(r.get("status")) or None,
            "filings": [
                {
                    "form": clean_text(f.get("form")) or None,
                    "date": clean_text(f.get("date")) or None,
                    "url": clean_text(f.get("url")) or None,
                }
                for f in (r.get("filings") or [])[:3] if isinstance(f, dict)
            ],
            "news": [
                {
                    "title": clean_text(n.get("title"))[:160] or None,
                    "url": clean_text(n.get("url")) or None,
                }
                for n in (r.get("news") or [])[:3] if isinstance(n, dict)
            ],
        })
    return {
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "source": clean_text(raw.get("source")) or None,
        "count": len(items),
        "items": items,
    }


# 哨兵：skill_serenity.json 不存在（flag 关 / 全部失败未写文件）时返回，用于「不注入键」。
_SKILL_SERENITY_MISSING = object()


def _read_skill_serenity(data_dir: Path):
    """读 serenity-skill 产物 → 注入 dashboard_data.json 的 `skill_serenity`。

    设计（与 market_indicators 的 fail-closed 完全一致）：
      · 文件不存在（flag 关 / 全部失败）→ 返回哨兵，调用方**不注入键**，
        因此 dashboard_data.json 与加此功能之前**逐字节一致**（前端板块始终隐藏）。
      · 文件存在但解析失败 → 返回 None（前端隐藏，但保留「键存在」这一事实）。
      · 文件正常 → 返回其 dict。

    路径与 dashboard_export 的输出目录一致（`<data-dir>/dashboard/data/`），
    与 `skills/run_serenity.py` 的默认 `--out` 对齐。
    """
    p = data_dir / "dashboard" / "data" / "skill_serenity.json"
    if not p.exists():
        return _SKILL_SERENITY_MISSING
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 技能数据读取失败（{e}），skill_serenity 输出 null")
        return None


# 哨兵：decision_inputs.json 不存在 → 不注入键（前端隐藏总览面板）。
_DECISION_INPUTS_MISSING = object()


def _read_decision_inputs(data_dir: Path):
    """读「决策输入快照」（只读聚合层，不含权重/买卖规则）。"""
    p = data_dir / "dashboard" / "data" / "decision_inputs.json"
    if not p.exists():
        return _DECISION_INPUTS_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    feats = []
    for f in (raw.get("features") or [])[:40]:
        if not isinstance(f, dict) or not f.get("key"):
            continue
        feats.append({
            "key": clean_text(f.get("key")),
            "label": clean_text(f.get("label")) or None,
            "group": clean_text(f.get("group")) or None,
            "value": round_num(parse_num(f.get("value")), 2),
            "unit": clean_text(f.get("unit")) or "",
            "status": clean_text(f.get("status")) or "missing",
            "source": clean_text(f.get("source")) or None,
        })
    return {
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "asof": clean_text(raw.get("asof")) or None,
        "note": clean_text(raw.get("note")) or None,
        "count": len(feats),
        "features": feats,
    }


# 哨兵：macro_cpi_ai.json 不存在 → 不注入键（前端不显示 CPI AI 解读）。
_MACRO_CPI_AI_MISSING = object()


def _read_macro_cpi_ai(data_dir: Path):
    """读 CPI 预期差 AI 解读（只在数据变化时由脚本重生成）。"""
    p = data_dir / "dashboard" / "data" / "macro_cpi_ai.json"
    if not p.exists():
        return _MACRO_CPI_AI_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    analysis = clean_text(raw.get("analysis"))
    analyses = {}
    for k, v in (raw.get("analyses") or {}).items():
        t = clean_text(v)
        if t:
            analyses[clean_text(k)] = t[:400]
    if not analysis and not analyses:
        return None
    return {
        "signature": clean_text(raw.get("signature")) or None,
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "model": clean_text(raw.get("model")) or None,
        "analysis": (analysis or "")[:800] or None,
        "analyses": analyses,
    }


# 哨兵：macro_indicators.json 不存在 → 不注入键（前端沿用旧宏观数据）。
_MACRO_IND_MISSING = object()


def _read_macro_indicators(data_dir: Path):
    """读「美股宏观九项指标」→ 注入 `macro_indicators`（只透传，不计算）。"""
    p = data_dir / "dashboard" / "data" / "macro_indicators.json"
    if not p.exists():
        return _MACRO_IND_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 宏观指标读取失败（{e}），macro_indicators 输出 null")
        return None
    if not isinstance(raw, dict):
        return None
    items = []
    for r in (raw.get("items") or [])[:20]:
        if not isinstance(r, dict):
            continue
        items.append({
            "key": clean_text(r.get("key")) or None,
            "name": clean_text(r.get("name")) or None,
            "value": round_num(parse_num(r.get("value")), 2),
            "unit": clean_text(r.get("unit")) or "",
            "date": clean_text(r.get("date")) or None,
            "prev": round_num(parse_num(r.get("prev")), 2),
            "change": round_num(parse_num(r.get("change")), 2),
            "source": clean_text(r.get("source")) or None,
            "source_status": clean_text(r.get("source_status")) or None,
            "note": clean_text(r.get("note")) or None,
        })
    return {
        "schema": int(parse_num(raw.get("schema")) or 1),
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "count": len(items),
        "ok": int(parse_num(raw.get("ok")) or 0),
        "items": items,
    }


# 哨兵：macro_forecast.json 不存在 → 不注入键（前端隐藏「预期 vs 实际」）。
_MACRO_FORECAST_MISSING = object()


def _read_macro_forecast(data_dir: Path):
    """读「宏观数据预期 vs 实际」→ 注入 dashboard_data.json 的 `macro_forecast`。

    数据由维护者/外部研究写入 `dashboard/data/macro_forecast.json`；
    导出层只做透传与差值计算（actual − forecast = surprise，单位 pp），
    不抓日历、不推断一致预期、不调用 AI。

    fail-closed：文件缺失 → 哨兵；解析失败/非对象 → None；缺 forecast/actual 的条目丢弃。
    """
    p = data_dir / "dashboard" / "data" / "macro_forecast.json"
    if not p.exists():
        return _MACRO_FORECAST_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 宏观预期数据读取失败（{e}），macro_forecast 输出 null")
        return None
    if not isinstance(raw, dict):
        return None
    items = []
    for r in (raw.get("items") or [])[:30]:
        if not isinstance(r, dict):
            continue
        indicator = clean_text(r.get("indicator"))
        forecast = parse_num(r.get("forecast"))
        actual = parse_num(r.get("actual"))
        if not indicator or forecast is None or actual is None:
            continue
        items.append({
            "key": clean_text(r.get("key")) or None,
            "indicator": indicator,
            "period": clean_text(r.get("period")) or None,
            "forecast": round_num(forecast, 2),
            "actual": round_num(actual, 2),
            "previous": round_num(parse_num(r.get("previous")), 2),
            "surprise": round_num(actual - forecast, 2),
            "unit": clean_text(r.get("unit")) or "%",
            "released_at": clean_text(r.get("released_at")) or None,
            "impact": clean_text(r.get("impact")) or None,
        })
    return {
        "schema": int(parse_num(raw.get("schema")) or 1),
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "as_of": clean_text(raw.get("as_of")) or None,
        "source": clean_text(raw.get("source")) or None,
        "count": len(items),
        "items": items,
    }


# 哨兵：oversold_candidates.json 不存在时返回，用于「不注入键」（前端整块隐藏）。
_OVERSOLD_MISSING = object()


def _read_oversold(data_dir: Path):
    """读「超跌观察候选」→ 注入 dashboard_data.json 的 `oversold`。

    数据由**外部研究**（GPT / 量化）写入 `dashboard/data/oversold_candidates.json`，
    本导出层只做透传与字段清洗，绝不计算任何超跌分数、阈值或信号。

    fail-closed 约定（与 skill_serenity / market_indicators 一致）：
      · 文件不存在 → 返回哨兵，调用方不注入键 → 前端板块隐藏；
      · 文件损坏/结构不对 → 返回 None（键存在但为空 → 前端显示空态）；
      · 文件正常 → 返回规范化后的 dict（最多 20 条候选）。
    """
    p = data_dir / "dashboard" / "data" / "oversold_candidates.json"
    if not p.exists():
        return _OVERSOLD_MISSING
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 超跌候选读取失败（{e}），oversold 输出 null")
        return None
    if not isinstance(raw, dict):
        return None
    out = []
    for r in (raw.get("candidates") or [])[:20]:
        if not isinstance(r, dict):
            continue
        tk = clean_text(r.get("ticker")).upper()
        if not tk:
            continue
        ai_raw = r.get("ai") if isinstance(r.get("ai"), dict) else None
        ai = None
        if ai_raw:
            verdict = clean_text(ai_raw.get("verdict")) or ""
            if verdict not in {"关注", "观察", "谨慎", "回避"}:
                verdict = "观察"
            ai = {
                "verdict": verdict,
                "technical": clean_text(ai_raw.get("technical"))[:160] or None,
                "fundamental": clean_text(ai_raw.get("fundamental"))[:160] or None,
                "news": clean_text(ai_raw.get("news"))[:160] or None,
                "risk": clean_text(ai_raw.get("risk"))[:160] or None,
                "summary": clean_text(ai_raw.get("summary"))[:160] or None,
            }
        out.append({
            "ticker": tk,
            "name": clean_text(r.get("name")) or None,
            "sector": clean_text(r.get("sector")) or None,
            "score": round_num(parse_num(r.get("score")), 1),
            "tag": clean_text(r.get("tag")) or None,
            "rsi": round_num(parse_num(r.get("rsi")), 1),
            "bias_pct": round_num(parse_num(r.get("bias_pct")), 2),
            "drawdown_pct": round_num(parse_num(r.get("drawdown_pct")), 2),
            "ref_price": round_num(parse_num(r.get("ref_price")), 2),
            "stop_loss": round_num(parse_num(r.get("stop_loss")), 2),
            "confirm": clean_text(r.get("confirm")) or None,
            "invalid": clean_text(r.get("invalid")) or None,
            "observe_until": clean_text(r.get("observe_until")) or None,
            "reason": clean_text(r.get("reason")) or None,
            "ai": ai,
        })
    return {
        "schema": int(parse_num(raw.get("schema")) or 1),
        "generated_at": clean_text(raw.get("generated_at")) or None,
        "asof": clean_text(raw.get("asof")) or None,
        "source": clean_text(raw.get("source")) or None,
        "note": clean_text(raw.get("note")) or None,
        "ai_model": clean_text(raw.get("ai_model")) or None,
        "ai_count": int(parse_num(raw.get("ai_count")) or 0),
        "count": len(out),
        "candidates": out,
    }


# 哨兵：model_usage.json 不存在（从未跑过 / 被清理）时返回，用于「不注入键」。
_MODEL_USAGE_MISSING = object()


def _read_model_usage(data_dir: Path):
    """读运行时模型使用记录 → 注入 dashboard_data.json 的 `model_usage`。

    设计（与 market_indicators / skill_serenity 的 fail-closed 完全一致）：
      · 文件不存在（三支 workflow 都还没跑过 / 记录被清理）→ 返回哨兵，
        调用方**不注入键** ⇒ dashboard_data.json 与加此功能之前逐字节一致。
      · 文件存在但解析失败 → 返回 None（前端隐藏 model 小字，但保留「键存在」这一事实）。
      · 文件正常 → 返回其 dict（{scan|review|evolve: {model, requested, fallback, updated_at}}）。

    路径与 `clawsocket_compat.write_model_usage()` 的落盘位置一致
    （`<data-dir>/dashboard/data/model_usage.json`）。
    """
    p = data_dir / "dashboard" / "data" / "model_usage.json"
    if not p.exists():
        return _MODEL_USAGE_MISSING
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] 模型使用记录读取失败（{e}），model_usage 输出 null")
        return None


def _build_trade_stats(txn_rows, open_positions):
    """交易观测统计：交易频率 + 胜率 + 平均持仓 + 累计已实现盈亏。

    只读透传 portfolio_50000_transactions.csv / positions.csv，绝不重算盈亏；
    缺失字段（如已平仓 unit 的 entry_date 不在 OPEN 持仓中）跳过不伪造，而非捏造。

    口径（与前端 renderStopped 一致）：
      · 胜率 = 盈利平仓笔数(SELL 且 realized_pnl>0) / 有效平仓笔数(SELL 且有 realized_pnl)；
        所有卖出都算（止损 / 换股 / 止盈）；realized_pnl 缺失的笔跳过、不计入分母。
      · 平均收益率 = realized_pnl / (amount - realized_pnl) * 100（入场成本由成交额反推）。
      · 平均持仓天数 = 每笔 SELL 的 (锚点日期 − entry_date) 平均；entry 取不到则跳过。
      · 锚点日期 = 流水最新日期（不依赖本地时钟，避免跨时区漂移）。
    返回 dict；输入全空时返回全 0 / null。计算异常 → 返回 None（fail-closed）。
    """
    try:
        # 入场日映射：仅当前 OPEN 持仓可用（已平仓无 entry 记录，缺则跳过）
        entry_map = {}
        for p in (open_positions or []):
            uid = p.get("unit_id") or None
            ed = p.get("entry_date") or None
            if uid and ed:
                entry_map[uid] = ed

        def _act(r):
            return clean_text(r.get("Action")).upper() or ""

        buys = [r for r in txn_rows if _act(r) == "BUY"]
        sells = [r for r in txn_rows if _act(r) == "SELL"]

        # 锚点：流水最新日期
        valid_dates = [clean_text(r.get("Date")) or "" for r in txn_rows]
        valid_dates = [d for d in valid_dates if d]
        anchor = max(valid_dates) if valid_dates else None
        anchor_d = None
        if anchor:
            try:
                anchor_d = dt.date.fromisoformat(anchor)
            except Exception:
                anchor_d = None

        def _within(r, days):
            if not anchor_d:
                return False
            d = clean_text(r.get("Date")) or ""
            if not d:
                return False
            try:
                dd = dt.date.fromisoformat(d)
            except Exception:
                return False
            return 0 <= (anchor_d - dd).days <= days

        def _cnt(action, window):
            return sum(1 for r in txn_rows
                       if _act(r) == action and _within(r, window))

        total_buys = len(buys)
        total_sells = len(sells)
        buys_7 = _cnt("BUY", 7)
        buys_30 = _cnt("BUY", 30)
        sells_7 = _cnt("SELL", 7)
        sells_30 = _cnt("SELL", 30)

        # 累计已实现盈亏（所有流水；BUY 通常为 0）
        total_realized = 0.0
        for r in txn_rows:
            rp = parse_num(r.get("Realized_PnL"))
            if rp is not None:
                total_realized += rp

        # 胜率：所有 SELL，realized_pnl > 0 为赢；缺失 realized_pnl 的笔跳过（不计入分母）
        closed = []  # (realized_pnl, return_pct, holding_days)
        for r in sells:
            rp = parse_num(r.get("Realized_PnL"))
            if rp is None:
                continue
            amt = parse_num(r.get("Amount"))
            cost = (amt - rp) if amt is not None else None  # 入场成本 = 成交额 - 已实现（与 renderStopped 一致）
            pct = (rp / cost * 100) if (cost is not None and cost > 0) else None
            uid = clean_text(r.get("Unit_ID")) or None
            hd = None
            if uid and uid in entry_map and anchor_d is not None:
                try:
                    ed = dt.date.fromisoformat(entry_map[uid])
                    hd = max((anchor_d - ed).days, 0)
                except Exception:
                    hd = None
            closed.append((rp, pct, hd))

        closed_count = len(closed)
        wins = sum(1 for rp, _, _ in closed if rp > 0)
        win_rate = (wins / closed_count * 100) if closed_count else None
        win_pcts = [p for rp, p, _ in closed if rp > 0 and p is not None]
        loss_pcts = [p for rp, p, _ in closed if rp < 0 and p is not None]
        avg_win_pct = (sum(win_pcts) / len(win_pcts)) if win_pcts else None
        avg_loss_pct = (sum(loss_pcts) / len(loss_pcts)) if loss_pcts else None
        holding_days = [hd for _, _, hd in closed if hd is not None]
        avg_holding_days = (sum(holding_days) / len(holding_days)) if holding_days else None

        return {
            "total_buys": total_buys,
            "total_sells": total_sells,
            "buys_last_7d": buys_7,
            "buys_last_30d": buys_30,
            "sells_last_7d": sells_7,
            "sells_last_30d": sells_30,
            "avg_holding_days": round_num(avg_holding_days, 1),
            "win_rate": round_num(win_rate, 1),
            "wins": wins,
            "closed_count": closed_count,
            "avg_win_pct": round_num(avg_win_pct, 2),
            "avg_loss_pct": round_num(avg_loss_pct, 2),
            "total_realized_pnl": round_num(total_realized, 2),
        }
    except Exception as e:
        log(f"[WARN] 交易统计计算失败（{e}），trade_stats 输出 null")
        return None


# ---------------------------------------------------------------- 成交时刻 / 持有时间
# 数据来源：portfolio_50000.py 旁路写出的侧车 portfolio_50000_txn_time.csv
#   Txn_ID,Execution_Time,Trade_Date
# 该侧车只记录「账本落账时刻」（美东），不改 transactions.csv 任何列。
# 历史交易若没有侧车行 → time 为 None，前端只显示日期，绝不猜时刻。
def _split_exec_time(value):
    """'2026-10-13 18:26:54' / '2026-10-13T22:26:54Z' -> ('2026-10-13', '18:26')。

    注意：侧车里的时刻必须是美东时间（portfolio_50000.us_now_str 保证），
    这里只做切片，不做时区换算。解析失败返回 (None, None)。
    """
    s = clean_text(value)
    if not s:
        return None, None
    s = s.replace("T", " ").strip()
    parts = s.split(" ")
    d = parse_date(parts[0]) if parts else None
    hhmm = None
    if len(parts) > 1:
        m = re.match(r"^(\d{1,2}):(\d{2})", parts[1])
        if m:
            hhmm = "%02d:%02d" % (int(m.group(1)), int(m.group(2)))
    return (d.isoformat() if d else None), hhmm


def _load_txn_times(data_dir: Path) -> dict:
    """读取成交时刻侧车 → {Txn_ID: Execution_Time}。文件缺失/损坏一律降级为空表。"""
    path = data_dir / "portfolio_50000_txn_time.csv"
    out = {}
    if not path.exists():
        return out
    try:
        for r in read_csv_rows(path):
            tid = clean_text(r.get("Txn_ID"))
            ts = clean_text(r.get("Execution_Time"))
            if tid and ts:
                out[tid] = ts
    except Exception as e:
        log(f"[WARN] 成交时刻侧车解析失败（{e}），transactions.time 输出 null")
    return out


def _holding_span(entry_date, entry_hhmm, exit_date, exit_hhmm):
    """持有时间 → (净天数, 总小时数)。小时数仅在首尾两端都有时刻时给出。"""
    try:
        d1 = dt.date.fromisoformat(str(entry_date))
        d2 = dt.date.fromisoformat(str(exit_date))
    except Exception:
        return None, None
    days = max((d2 - d1).days, 0)
    hours = None
    if entry_hhmm and exit_hhmm:
        try:
            t1 = dt.datetime.combine(d1, dt.time.fromisoformat(str(entry_hhmm)))
            t2 = dt.datetime.combine(d2, dt.time.fromisoformat(str(exit_hhmm)))
            hours = max(int((t2 - t1).total_seconds() // 3600), 0)
        except Exception:
            hours = None
    return days, hours


def _link_txn_holding(txns, asof):
    """为流水平补「买入日/时 → 卖出日/时 + 持有时间」（只读计算，不改账本）。

    配对规则（确定性）：
      · SELL 回溯同一 Unit_ID + Ticker 的最近一笔未配对 BUY（Unit 为空时退化为 Ticker）；
      · 买入日不得晚于卖出日；配对成功后 BUY/SELL 两行共享同一段持有时间；
      · 未卖出的 BUY：holding_open=True，holding_days 以 asof（最新快照日）为基准，
        与持仓卡片口径一致；绝不臆造时刻。
    """
    for t in txns:
        t.setdefault("entry_date", None)
        t.setdefault("entry_time", None)
        t.setdefault("exit_date", None)
        t.setdefault("exit_time", None)
        t.setdefault("entry_price", None)
        t.setdefault("exit_price", None)
        t.setdefault("holding_days", None)
        t.setdefault("holding_hours", None)
        t.setdefault("holding_open", None)

    order = sorted(range(len(txns)), key=lambda i: (txns[i].get("date") or "", i))
    pending = []
    for i in order:
        t = txns[i]
        act = (t.get("action") or "").upper()
        d = t.get("date") or ""
        if act == "BUY":
            t["entry_date"] = d or None
            t["entry_time"] = t.get("time")
            t["entry_price"] = t.get("price")
            t["holding_open"] = True
            pending.append(t)
        elif act == "SELL":
            t["exit_date"] = d or None
            t["exit_time"] = t.get("time")
            match = None
            for b in reversed(pending):
                if (b.get("ticker") or "") != (t.get("ticker") or ""):
                    continue
                if b.get("unit_id") and t.get("unit_id") and b["unit_id"] != t["unit_id"]:
                    continue
                if (b.get("entry_date") or "") > d:
                    continue
                match = b
                break
            if match is None:
                continue
            pending.remove(match)
            match["holding_open"] = False
            match["exit_date"] = t["exit_date"]
            match["exit_time"] = t["exit_time"]
            match["exit_price"] = t.get("price")
            days, hours = _holding_span(
                match.get("entry_date"), match.get("entry_time"),
                t.get("exit_date"), t.get("exit_time"))
            for x in (match, t):
                x["entry_date"] = match.get("entry_date")
                x["entry_time"] = match.get("entry_time")
                x["entry_price"] = match.get("price")
                x["exit_price"] = t.get("price")
                x["holding_days"] = days
                x["holding_hours"] = hours

    # 仍持仓的 BUY：持有天数按最新快照日计算（与 position.holding_days 同口径）
    for b in pending:
        days, _ = _holding_span(b.get("entry_date"), None, asof, None)
        b["holding_days"] = days
    return txns


def _classify_exit_kind(reason):
    """离场归类的展示口径（不改策略、不改账本 Reason）。

    · profit_take：移动止盈离场（Trailing_Profit_Take / Profit Take）
    · stop_loss  ：止损离场（Stop_Loss_Hit / Intraday Stop Loss / Stop Loss）
    · other      ：其它离场原因（不进入止盈/止损两个板块的统计）

    注意：止损离场也可能是盈利的（止损线被抬高到入场价上方后触发），
    这里只归类「离场机制」，盈亏由 realized_pnl 单独表达。
    """
    r = clean_text(reason).lower().replace("_", " ").replace("-", " ")
    if "profit" in r and "take" in r:
        return "profit_take"
    if "stop" in r and "loss" in r:
        return "stop_loss"
    return "other"


def _closed_months(txns, anchor, days=30):
    """全量流水 → 月度聚合（近 N 天窗口内，按 profit_take / stop_loss 分桶）。

    输出：[{month, profit:{n,pnl}, stop:{n,pnl}}]，月份降序。
    为什么放后端：前端 transactions 只保留最近 20 条，月度汇总会被截断。
    """
    if not anchor:
        return []
    try:
        d_anchor = dt.date.fromisoformat(str(anchor))
    except Exception:
        return []
    threshold = (d_anchor - dt.timedelta(days=days)).isoformat()
    agg = {}
    for t in txns:
        if (t.get("action") or "").upper() != "SELL":
            continue
        d = t.get("date") or ""
        if not d or d < threshold:
            continue
        kind = t.get("exit_kind") or "other"
        if kind == "other":
            continue
        month = d[:7]
        slot = agg.setdefault(month, {
            "month": month,
            "profit": {"n": 0, "pnl": 0.0},
            "stop": {"n": 0, "pnl": 0.0},
        })
        bucket = slot["profit"] if kind == "profit_take" else slot["stop"]
        bucket["n"] += 1
        bucket["pnl"] += parse_num(t.get("realized_pnl")) or 0.0
    out = []
    for month in sorted(agg, reverse=True):
        slot = agg[month]
        slot["profit"]["pnl"] = round_num(slot["profit"]["pnl"], 2)
        slot["stop"]["pnl"] = round_num(slot["stop"]["pnl"], 2)
        out.append(slot)
    return out


def _read_intraday_bars(ticker: str):
    """当日 5 分钟 K 线（最多 78 根）；失败返回 None，绝不补假数据。"""
    try:
        import yfinance as yf
        df = yf.Ticker(ticker).history(period="1d", interval="5m", prepost=False,
                                       auto_adjust=False)
        if df is None or df.empty:
            return None
        bars = []
        for ts, row in df.tail(78).iterrows():
            try:
                bars.append([
                    ts.strftime("%H:%M"),
                    round(float(row["Open"]), 2),
                    round(float(row["High"]), 2),
                    round(float(row["Low"]), 2),
                    round(float(row["Close"]), 2),
                ])
            except Exception:
                continue
        if not bars:
            return None
        return {"date": str(df.index[-1].date()), "bars": bars}
    except Exception:
        return None


def build_paper_status(data_dir: Path) -> dict:
    """Read-only Paper status. Never reads the long-term account or writes ledgers."""
    import csv as _csv, io as _io, math as _math, re as _re
    base=Path(data_dir); ledger=base/"portfolio_paper_transactions.csv"
    obs=base/"portfolio_paper_observation_dates.csv"; state=base/"portfolio_paper_eod_state.json"
    try:
        from scripts.paper_trading import INITIAL_CAPITAL as _ic, COLUMNS as _cols
        initial=float(_ic); schema=list(_cols)
    except Exception:
        initial=None; schema=[]
    out={"available":False,"source":"paper_ledger","initial_capital":initial,
         "cash_estimate":None,"cash_basis":"initial_capital_less_recorded_fills",
         "cash_is_estimated":True,"positions":[],"pending":0,"expired":0,
         "latest_fill":None,"last_eod":None,"eod_status":"missing",
         "observation_days":None,"observation_status":"missing",
         "realized_pnl":None,"status":"ledger_missing","ledger_state":"missing",
         "note":"No reliable Paper valuation/PnL source"}
    if not ledger.exists(): return out
    if initial is None or not schema:
        out.update(status="initial_capital_unavailable", ledger_state="unavailable"); return out
    try:
        raw=ledger.read_text(encoding="utf-8-sig")
    except Exception as exc:
        out.update(status="ledger_unreadable", ledger_state="unreadable", note=f"Paper ledger unreadable: {type(exc).__name__}"); return out
    if not raw.strip():
        out.update(status="ledger_unreadable", ledger_state="empty_file", note="Paper ledger is zero bytes/blank"); return out
    try:
        parsed=list(_csv.reader(_io.StringIO(raw), strict=True))
    except Exception as exc:
        out.update(status="ledger_unreadable", ledger_state="csv_unparseable", note=f"Paper CSV unparseable: {type(exc).__name__}"); return out
    if not parsed:
        out.update(status="ledger_schema_invalid", ledger_state="no_header", note="Paper ledger has no header"); return out
    header=[x.strip() for x in parsed[0]]
    if len(header)!=len(set(header)):
        out.update(status="ledger_schema_invalid", ledger_state="duplicate_header", note="Paper ledger duplicate header"); return out
    if set(header)!=set(schema) or len(header)!=len(schema):
        missing=sorted(set(schema)-set(header)); extra=sorted(set(header)-set(schema))
        out.update(status="ledger_schema_invalid", ledger_state="header_mismatch", note=f"header mismatch missing={missing} extra={extra}"); return out
    body=parsed[1:]
    if any(len(row)!=len(header) for row in body):
        out.update(status="ledger_schema_invalid", ledger_state="row_width_mismatch", note="Paper ledger row width mismatch"); return out
    out["available"]=True; out["ledger_state"]="initialized_empty" if not body else "records"
    cash=initial; open_pos={}; errors=[]; latest=None; seen_ids=set(); seen_sigs={}
    ALLOWED={"PENDING","EXPIRED","VOID","BUY","SELL"}
    def num(v, allow_empty=False):
        if v is None or str(v).strip()=="": return 0.0 if allow_empty else None
        try:
            x=float(v); return x if _math.isfinite(x) else None
        except (TypeError,ValueError): return None
    def valid_date(v):
        t=str(v or "")
        if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}",t): return False
        try: dt.date.fromisoformat(t); return True
        except ValueError: return False
    for fields in body:
        r=dict(zip(header,fields)); action=(r.get("Action") or "").strip().upper(); ticker=(r.get("Ticker") or "").strip().upper()
        if action not in ALLOWED:
            errors.append(f"unknown_action:{action or 'EMPTY'}:{ticker or '?'}"); continue
        tid=(r.get("Txn_ID") or "").strip()
        if tid:
            if tid in seen_ids: errors.append(f"duplicate_txn_id:{tid}")
            seen_ids.add(tid)
        else:
            sig=(ticker,action,str(r.get("Signal_Date") or "").strip(),str(r.get("Shares") or "").strip(),str(r.get("Entry_Price") or "").strip(),str(r.get("Exit_Price") or "").strip(),str(r.get("Entry_Date") or "").strip(),str(r.get("Exit_Date") or "").strip(),str(r.get("Entry_Commission") or "").strip(),str(r.get("Exit_Commission") or "").strip())
            if sig in seen_sigs: errors.append(f"duplicate_candidate:blank_txn:{ticker}:{action}")
            seen_sigs[sig]=True
        if action=="PENDING": out["pending"]+=1; continue
        if action=="EXPIRED": out["expired"]+=1; continue
        if action=="VOID": continue
        sh=num(r.get("Shares")); px=num(r.get("Entry_Price") if action=="BUY" else r.get("Exit_Price"))
        raw_fee=r.get("Entry_Commission") if action=="BUY" else r.get("Exit_Commission"); fee=num(raw_fee,allow_empty=True)
        txdate=r.get("Entry_Date") if action=="BUY" else r.get("Exit_Date")
        if not ticker or sh is None or px is None or sh<=0 or px<=0 or fee is None or fee<0 or not valid_date(txdate):
            errors.append(f"invalid_{action}:{ticker or '?'}"); continue
        if action=="BUY":
            cash-=sh*px+fee; open_pos[ticker]=open_pos.get(ticker,0)+sh
            latest={"ticker":ticker,"date":txdate,"price":px,"shares":sh}
        else:
            held=open_pos.get(ticker,0)
            if sh>held+1e-9: errors.append(f"oversell:{ticker}")
            cash+=sh*px-fee; open_pos[ticker]=max(0.0,held-sh)
            if open_pos[ticker]<=1e-9: open_pos.pop(ticker,None)
            latest={"ticker":ticker,"date":txdate,"price":px,"shares":sh}
    if cash < -1e-6: errors.append("negative_cash")
    out["latest_fill"]=latest
    out["positions"]=[{"ticker":k,"shares":round(v,4)} for k,v in sorted(open_pos.items()) if v>0]
    if errors:
        out["status"]="ledger_anomaly"; out["errors"]=errors; out["cash_estimate"]=None
    else:
        out["status"]="ok"; out["cash_estimate"]=round(cash,2)
    # strict EOD state schema
    if not state.exists(): out["eod_status"]="missing"
    else:
        try:
            st=json.loads(state.read_text(encoding="utf-8")); allowed={"last_completed_et_date","completed_at_utc","run_id"}
            if not isinstance(st,dict) or set(st)-allowed: raise ValueError("schema")
            d=st.get("last_completed_et_date")
            if not isinstance(d,str) or not valid_date(d): raise ValueError("date")
            if dt.date.fromisoformat(d)>dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo("America/New_York")).date(): raise ValueError("future")
            if "completed_at_utc" in st:
                v=st["completed_at_utc"]
                if not isinstance(v,str) or not _re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)",v): raise ValueError("generated")
            if "run_id" in st and not isinstance(st["run_id"],str): raise ValueError("run_id")
            out["last_eod"]=d; out["eod_status"]="valid"
        except Exception: out["eod_status"]="invalid"
    # strict observation dates
    if not obs.exists(): out["observation_status"]="missing"
    else:
        try:
            text=obs.read_text(encoding="utf-8-sig")
            if any(not line.strip() for line in text.splitlines()[1:]): raise ValueError("empty")
            rd=_csv.DictReader(text.splitlines())
            if "Run_Date" not in (rd.fieldnames or []): raise ValueError("missing")
            dates=[]
            for x in rd:
                t=(x.get("Run_Date") or "").strip()
                if not valid_date(t): raise ValueError("bad")
                dates.append(t)
            out["observation_days"]=len(set(dates)); out["observation_status"]="ok"
        except Exception: out["observation_status"]="invalid"
    return out

def build_portfolio(data_dir: Path):
    """$50,000 长期模拟投资组合（Portfolio Ledger）。

    只读消费 portfolio_50000_*.csv / meta.json —— 本导出层绝不写回、绝不重算盈亏。
    文件不存在（尚未初始化）时返回 None，前端显示「尚未初始化」。
    """
    meta_p = data_dir / "portfolio_50000_meta.json"
    pos_p = data_dir / "portfolio_50000_positions.csv"
    txn_p = data_dir / "portfolio_50000_transactions.csv"
    his_p = data_dir / "portfolio_50000_history.csv"
    if not meta_p.exists():
        log("[INFO] 未发现 portfolio_50000_meta.json，Portfolio 尚未初始化，输出 null")
        return None
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"[WARN] portfolio meta 解析失败（{e}），Portfolio 输出 null")
        return None

    hist_rows = read_csv_rows(his_p)
    hist_rows = sorted(hist_rows, key=lambda r: clean_text(r.get("Date")))
    last = hist_rows[-1] if hist_rows else {}
    asof = clean_text(last.get("Date")) or None

    def _days(entry_date):
        """持仓天数：以最近一次快照日为基准（不依赖本地时钟，避免跨时区漂移）。"""
        if not asof or not entry_date:
            return None
        try:
            d1 = dt.date.fromisoformat(entry_date)
            d2 = dt.date.fromisoformat(asof)
            return max((d2 - d1).days, 0)
        except Exception:
            return None

    positions = []
    for r in read_csv_rows(pos_p):
        if clean_text(r.get("Status")).upper() != "OPEN":
            continue
        entry_date = clean_text(r.get("Entry_Date")) or None
        positions.append({
            "portfolio_id": clean_text(r.get("Portfolio_ID")) or None,
            "unit_id": clean_text(r.get("Unit_ID")) or None,
            "ticker": clean_text(r.get("Ticker")).upper() or None,
            "shares": int(parse_num(r.get("Shares")) or 0),
            "entry_price": round_num(parse_num(r.get("Entry_Price")), 2),
            "entry_date": entry_date,
            "cost_basis": round_num(parse_num(r.get("Cost_Basis")), 2),
            "current_price": round_num(parse_num(r.get("Current_Price")), 2),
            "extended_price": round_num(parse_num(clean_text(r.get("Extended_Price")) or ""), 2)
            if clean_text(r.get("Extended_Price")) else None,
            "extended_time": clean_text(r.get("Extended_Time")) or None,
            "market_value": round_num(parse_num(r.get("Market_Value")), 2),
            "unrealized_pnl": round_num(parse_num(r.get("Unrealized_PnL")), 2),
            "unrealized_pnl_pct": round_num(parse_num(r.get("Unrealized_PnL_Pct")), 2),
            "weight_pct": round_num(parse_num(r.get("Weight_Pct")), 2),
            "stop_loss": clean_text(r.get("Stop_Loss")) or None,
            # 止损/移动止盈线的数值形态（CSV 里是 "$197.69" 这类字符串，前端不能直接算）
            "stop_loss_price": round_num(parse_num(r.get("Stop_Loss")), 2),
            "holding_days": _days(entry_date),
        })

    # 持仓卡片：当日 5 分钟 K 线（逐只抓取，失败则无该字段）
    for pos in positions:
        if pos.get("ticker"):
            pos["intraday"] = _read_intraday_bars(pos["ticker"])

    txn_raw = read_csv_rows(txn_p)
    # 交易观测统计：从完整流水计算（不被下方 20 条截断窗口影响）
    trade_stats = _build_trade_stats(txn_raw, positions)
    txn_times = _load_txn_times(data_dir)
    txns = []
    for r in txn_raw:
        txn_id = clean_text(r.get("Txn_ID")) or None
        # 时刻优先级：侧车（精确落账时刻）→ 盘中止损行的 Quote_As_Of（触发 K 线时间）
        sidecar_ts = txn_times.get(txn_id) if txn_id else None
        quote_as_of = clean_text(r.get("Quote_As_Of")) or None
        exec_ts = sidecar_ts or quote_as_of
        exec_date, exec_hhmm = _split_exec_time(exec_ts)
        txns.append({
            "txn_id": txn_id,
            "date": clean_text(r.get("Date")) or None,
            "ticker": clean_text(r.get("Ticker")).upper() or None,
            "action": clean_text(r.get("Action")).upper() or None,
            "shares": int(parse_num(r.get("Shares")) or 0),
            "price": round_num(parse_num(r.get("Price")), 2),
            "amount": round_num(parse_num(r.get("Amount")), 2),
            "realized_pnl": round_num(parse_num(r.get("Realized_PnL")), 2),
            "reason": clean_text(r.get("Reason")) or None,
            "unit_id": clean_text(r.get("Unit_ID")) or None,
            # 成交时刻（美东）：两处来源都缺失 → None，前端只显示日期，绝不补造
            "time": exec_hhmm,
            "execution_time": exec_ts or None,
            "execution_date": exec_date,
            "time_source": ("sidecar" if sidecar_ts else ("quote_as_of" if quote_as_of else None)),
        })
    # 买卖配对 + 持有时间：必须在 20 条截断之前，基于完整流水配对
    txns = _link_txn_holding(txns, asof)
    # 离场归类（展示口径，不改策略）：
    #   profit_take = 移动止盈离场（Reason 含 Profit Take）
    #   stop_loss   = 止损/盘中止损离场（含保本以上卖出的情形）
    for t in txns:
        if (t.get("action") or "").upper() == "SELL":
            t["exit_kind"] = _classify_exit_kind(t.get("reason"))
    # 全量流水的月度聚合（不受下方 20 条展示窗口截断）
    _anchor = max((t.get("date") or "" for t in txns), default="")
    closed_months = _closed_months(txns, _anchor)
    # 快照之后发生了几笔成交（用于页面提示「已按流水滚动」）
    _rolled_txns = sum(1 for t in txns
                       if (t.get("date") or "") and asof and t["date"] > asof)
    txns = sorted(txns, key=lambda t: (t["date"] or ""), reverse=True)[:20]

    curve = [{
        "date": clean_text(r.get("Date")) or None,
        "total_equity": round_num(parse_num(r.get("Total_Equity")), 2),
        "cash": round_num(parse_num(r.get("Cash")), 2),
        "stock_value": round_num(parse_num(r.get("Stock_Value")), 2),
    } for r in hist_rows]

    # Equity Curve 原点必须是 $50,000：账户起始日的真实状态就是"全现金、无持仓"。
    # 起始日快照会被同日 upsert 覆盖（当日已有浮动盈亏），因此这里显式补齐原点，
    # 保证曲线永远从 Initial Capital 出发，而不是从当日盯市后的数值出发。
    initial = round_num(parse_num(meta.get("initial_capital")), 2)
    start = clean_text(meta.get("start_date")) or None
    if initial is not None:
        if not curve or curve[0]["date"] != start or curve[0]["total_equity"] != initial:
            curve.insert(0, {
                "date": start,
                "total_equity": initial,
                "cash": initial,
                "stock_value": 0.0,
            })

    # >>> Feature: AI 目标持仓（ENABLE_TARGET_FILE，默认关闭；关闭时 target=None）>>>
    target = None
    if os.environ.get("ENABLE_TARGET_FILE") == "1":
        target = _read_portfolio_target(data_dir)
        if target:
            _augment_target_actuals(target, positions)

    # 风控阈值（只读透传，供前端解释「止盈价何时激活」；缺失时前端不硬编码）
    exit_rules = _read_exit_rules(data_dir)

    # >>> 汇总字段单一数据源 <<<
    # 持仓市值/浮盈 → positions.csv（最新，Review / price-only 每轮刷新）。
    # 现金/已实现盈亏 → history 末行 + 该快照【之后】的流水滚动。
    # 背景：盘中止损（--intraday-stop）曾经只写 transactions、不写 history，
    # 若直接读 history 里的 Cash，就会把刚卖出回笼的现金当成"蒸发"，
    # 出现 Total PnL -$9,503（-19%）这类假亏损。这里按账本把快照之后的买卖补上，
    # 不猜价格、不造流水，只做确定性加减。
    _stock_value = round_num(sum(p["market_value"] for p in positions), 2)
    _unrealized_pnl = round_num(sum(p["unrealized_pnl"] for p in positions), 2)
    _initial = round_num(parse_num(meta.get("initial_capital")), 2)
    _snap_asof = asof
    _asof = asof
    _cash = parse_num(last.get("Cash"))
    _cash = float(_cash) if _cash is not None else (float(_initial) if _initial else 0.0)
    _realized = parse_num(last.get("Realized_PnL"))
    _realized = float(_realized) if _realized is not None else 0.0
    for t in txn_raw:
        td = clean_text(t.get("Date"))
        if not td or (_snap_asof and td <= _snap_asof):
            continue
        amt = parse_num(t.get("Amount")) or 0.0
        act = clean_text(t.get("Action")).upper()
        if act == "BUY":
            _cash -= amt
        elif act == "SELL":
            _cash += amt
            _realized += parse_num(t.get("Realized_PnL")) or 0.0
        if not _asof or td > _asof:
            _asof = td
    _cash = round_num(_cash, 2)
    _realized = round_num(_realized, 2)
    _total_equity = round_num(_cash + _stock_value, 2)  # 不变量：total_equity = cash + stock_value
    _total_pnl = round_num(_total_equity - _initial, 2)
    _return_pct = round_num((_total_pnl / _initial * 100) if _initial else 0.0, 2)  # 百分比量纲，与历史 Return_Pct 一致
    _open_pct = round_num(
        (_stock_value / _total_equity * 100) if (_total_equity and _total_equity > 0) else 0.0, 2)

    # 账本已推进到快照日之后（上面的滚动生效）→ 曲线补一个"当前权益"点，
    # 保证「曲线终点 == 汇总 Total Equity」不变量，且不是凭空的点：
    # 现金来自账本滚动、市值来自 positions 最新快照。
    if _asof and curve and (curve[-1].get("date") or "") < _asof:
        curve.append({
            "date": _asof,
            "total_equity": _total_equity,
            "cash": _cash,
            "stock_value": _stock_value,
        })

    return {
        "portfolio_id": clean_text(meta.get("portfolio_id")) or None,
        "target": target,
        "exit_rules": exit_rules,
        "initial_capital": round_num(parse_num(meta.get("initial_capital")), 2),
        "start_date": clean_text(meta.get("start_date")) or None,
        "unit_dollars": round_num(parse_num(meta.get("unit_dollars")), 2),
        "max_open_positions": int(parse_num(meta.get("max_open_positions")) or 0) or None,
        "asof": _asof,
        "snapshot_asof": asof,
        "rolled_txns": _rolled_txns,
        "cash": _cash,
        "stock_value": _stock_value,
        "total_equity": _total_equity,
        "realized_pnl": _realized,
        "unrealized_pnl": _unrealized_pnl,
        "total_pnl": _total_pnl,
        "return_pct": _return_pct,
        "open_positions": len(positions),
        "open_pct": _open_pct,
        "positions": positions,
        "transactions": txns,
        "closed_months": closed_months,
        "trade_stats": trade_stats,
        "equity_curve": curve,
    }


# ============================================================================
# Quant Research Phase 1–7 —— Dashboard 展示层（只读、纯标准库、零假数据）
# ============================================================================
# 本函数只做一件事：把 Quant Phase 1–7 的【真实研究状态】接到 Dashboard 上。
# 它绝不 import 任何 quant 模块（quant_factor_lab / backtest / validation /
# score_v2 / walk_forward / shadow / production），也绝不生产任何 Quant 数据。
#
# 状态判定规则（确定性，全部由「数据文件是否存在」+「设计常量」推出）：
#   · Phase 1/2/3/5 依赖真实数据文件 —— 文件缺失/为空 → NOT_ENOUGH_DATA。
#   · Phase 4 Quant Score V2 —— 恒 enabled=false（对应 quant_score_v2.py 的
#     QUANT_SCORE_V2_ENABLED=False，硬编码，绝不自动 enable）→ DISABLED。
#   · Phase 6 Shadow —— 恒 enabled=false（对应 quant_shadow.py 的 SHADOW_ENABLE=False）→ SHADOW_DISABLED。
#   · Phase 7 Production —— 当前生产模型恒 V1（CURRENT_EXISTING_QUANT_SCORE），
#     V2 恒 DISABLED，Production Gate 恒 NOT_READY（research/walk-forward/shadow 三 gate
#     均 NOT_ENOUGH_DATA 且无 Human Approval）。V2 不能替换 V1。
#
# 禁止输出任何伪造数字：IC / Sharpe / Return / Win Rate / 因子得分 / 样本收益 / 回测收益
# 一律不出现，除非真实数据文件已经存在（本阶段它们都不存在，故绝不输出）。
#
# 常量锚定源（若未来这些设计常量改变，需同步此处）：
#   quant_score_v2.py: QUANT_SCORE_V2_ENABLED = False
#   quant_shadow.py:   SHADOW_ENABLE = False, BENCHMARK_MODEL = "CURRENT_EXISTING_QUANT_SCORE"
#   quant_production.py: PRODUCTION_MODEL = "CURRENT_EXISTING_QUANT_SCORE", PRODUCTION_VERSION = "V1"
#   quant_factor_backtest.py: HORIZONS = (5, 10, 20), ALL_FACTORS 共 24 个（19 RAW + 1 Composite + 4 Existing Score）
#   quant_factor_validation.py: 24 factor × 3 horizon = 72 行
# ============================================================================

# 8 个扩展因子（Phase 1）—— id 与 quant_factor_lab.calculate_extended_quant_factors 严格一致
QUANT_FACTORS = [
    {"id": "Momentum_5D_Pct", "label": "Momentum 5D"},
    {"id": "Momentum_20D_Pct", "label": "Momentum 20D"},
    {"id": "Momentum_60D_Pct", "label": "Momentum 60D"},
    {"id": "Realized_Volatility_20D_Pct", "label": "Realized Volatility 20D"},
    {"id": "Volume_Ratio_20D", "label": "Volume Ratio 20D"},
    {"id": "ZScore_20D", "label": "Z-Score 20D"},
    {"id": "Beta_60D_SPY", "label": "Beta 60D SPY"},
    {"id": "Stock_RS_20D_vs_SPY", "label": "Stock RS 20D vs SPY"},
]

# 3 个研究候选模型（Phase 4）—— id/描述与 quant_score_v2.CANDIDATE_MODELS 严格一致
QUANT_CANDIDATE_MODELS = [
    {"id": "MODEL_A_CONSERVATIVE", "label": "Model A — Conservative",
     "description": "保守：TREND + FUNDAMENTAL + LIQUIDITY，低动量暴露"},
    {"id": "MODEL_B_BALANCED", "label": "Model B — Balanced",
     "description": "均衡：各 Group 接近等权"},
    {"id": "MODEL_C_MOMENTUM", "label": "Model C — Momentum",
     "description": "动量：MOMENTUM + RELATIVE_STRENGTH 为主"},
]

# 生产基准模型（V1）—— id 与 quant_production.PRODUCTION_MODEL 严格一致
QUANT_BENCHMARK_MODEL = "CURRENT_EXISTING_QUANT_SCORE"


def _quant_csv_rows(data_dir: Path, name: str) -> int:
    """返回 quant 数据文件的行数（文件缺失/为空/不可解析均返回 0，绝不抛异常）。"""
    p = data_dir / name
    if not p.exists():
        return 0
    try:
        return len(read_csv_rows(p))
    except Exception:
        return 0


def build_quant(data_dir: Path):
    """构建 payload["quant"]：Quant Phase 1–7 的真实研究状态。

    纯标准库、只读、确定性。只判断数据文件存在性 + 输出设计常量，
    不 import quant 模块、不联网、不跑回测、不算因子、不写回任何 Quant 数据。
    """
    # ---- 真实数据文件存在性（只读判断，绝不读取/计算因子值）----
    snapshot_rows = _quant_csv_rows(data_dir, "quant_factor_snapshot.csv")          # Phase 1
    backtest_rows = _quant_csv_rows(data_dir, "quant_factor_backtest.csv")          # Phase 2
    validation_rows = _quant_csv_rows(data_dir, "quant_factor_validation.csv")      # Phase 3
    wf_rows = _quant_csv_rows(data_dir, "quant_walk_forward_results.csv")           # Phase 5
    shadow_rows = _quant_csv_rows(data_dir, "quant_shadow_performance.csv")         # Phase 6

    # 数据可用性：Phase 1/2/3/5 任一存在真实数据即视为「部分可用」；
    # 当前这 4 个文件全部缺失 → NOT_ENOUGH_DATA。
    any_research_data = (snapshot_rows > 0 or backtest_rows > 0
                         or validation_rows > 0 or wf_rows > 0)
    data_availability = "NOT_ENOUGH_DATA" if not any_research_data else "PARTIAL"

    def _research_status(rows):
        # 研究类 Phase 的状态只由数据文件是否存在决定，缺失即 NOT_ENOUGH_DATA。
        return "NOT_ENOUGH_DATA" if rows <= 0 else "DATA_AVAILABLE"

    quant = {
        # 整个 Quant 流水线仍处于研究态，未进入生产
        "status": "RESEARCH",
        "data_availability": data_availability,
        "note": ("Research ≠ Production：本页只展示 Quant Phase 1–7 的当前研究状态，"
                 "不改变现有生产 Scan 策略，也不生产任何 Quant 数据。"),
    }

    # ---- Phase 1 · Factor Library ----
    quant["factor_lab"] = {
        "phase": 1,
        "label": "Factor Library",
        "status": _research_status(snapshot_rows),
        "factor_count": len(QUANT_FACTORS),
        "factors": [{"id": f["id"], "label": f["label"]} for f in QUANT_FACTORS],
        "snapshot_file": "quant_factor_snapshot.csv",
        "snapshot_rows": snapshot_rows,
    }

    # ---- Phase 2 · Backtest ----
    quant["backtest"] = {
        "phase": 2,
        "label": "Backtest",
        "status": _research_status(backtest_rows),
        "factors": 24,                       # 19 RAW + Quant_Score + 4 Existing Scan Score
        "horizons": [
            {"days": 5, "label": "5D"},
            {"days": 10, "label": "10D"},
            {"days": 20, "label": "20D"},
        ],
    }

    # ---- Phase 3 · Validation ----
    quant["validation"] = {
        "phase": 3,
        "label": "Validation",
        "status": _research_status(validation_rows),
        "factors": 24,
        "horizons": 3,
        "combos": 72,                        # 24 factors × 3 horizons
        "combo_label": "24 Factors × 3 Horizons",
    }

    # ---- Phase 4 · Quant Score 2.0（候选模型，恒 disabled）----
    quant["score_v2"] = {
        "phase": 4,
        "label": "Quant Score 2.0",
        "status": "DISABLED",                # QUANT_SCORE_V2_ENABLED 恒 False
        "enabled": False,
        "models": [{"id": m["id"], "label": m["label"], "description": m["description"]}
                   for m in QUANT_CANDIDATE_MODELS],
        "note": "研究候选模型，非生产模型。",
    }

    # ---- Phase 5 · Walk-Forward / OOS ----
    quant["walk_forward"] = {
        "phase": 5,
        "label": "Walk-Forward / OOS",
        "status": _research_status(wf_rows),
        "models": [{"id": m["id"], "label": m["label"], "role": "candidate"}
                   for m in QUANT_CANDIDATE_MODELS]
                  + [{"id": QUANT_BENCHMARK_MODEL, "label": "V1 (Benchmark)", "role": "benchmark"}],
    }

    # ---- Phase 6 · Shadow Mode（恒 disabled）----
    quant["shadow"] = {
        "phase": 6,
        "label": "Shadow Mode",
        "status": "SHADOW_DISABLED",         # SHADOW_ENABLE 恒 False
        "enabled": False,
        "note": "Shadow testing is currently disabled.",
    }

    # ---- Phase 7 · Production Governance（恒 V1 ACTIVE / V2 DISABLED / gate NOT_READY）----
    quant["production"] = {
        "phase": 7,
        "label": "Production Governance",
        "status": "V1_ACTIVE",
        "active_model": QUANT_BENCHMARK_MODEL,
        "active_version": "V1",
        "v2_enabled": False,
        "v2_status": "DISABLED",
        "production_gate": "NOT_READY",
        "note": ("当前生产仍使用 V1；Quant V2 尚未满足进入生产的研究/OOS/Shadow 条件，"
                 "V2 当前不能替换 V1。"),
    }

    return quant


def build_news(data_dir: Path) -> dict | None:
    """读取 dashboard/data/news_data.json（由 dashboard/fetch_news.py 生成）。

    文件不存在 / 解析失败 / 非字典 → 返回 None（前端显示「暂无新闻」，不报错）。
    本函数只读、不写、不触发任何网络请求。
    """
    p = data_dir / "dashboard" / "data" / "news_data.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    # 注入当前持仓 ticker 列表（前端「持仓联动」只显示这些，空仓显示「暂无持仓」）
    d["positions"] = _open_position_tickers(data_dir)
    return d


def build_macro(data_dir: Path) -> dict | None:
    """读取 macro_data.json（由 scan.py 在 ENABLE_MACRO_PANEL=1 时生成）。

    文件不存在 / 解析失败 / 非字典 → 返回 None（前端显示「宏观板块尚未开启」，不报错）。
    本函数只读、不写、不触发任何网络请求。
    schema：macro.v1 —— {schema_version, generated_at, economic[], speakers[], error}。
    """
    p = data_dir / "macro_data.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    return d


def _open_position_tickers(data_dir: Path) -> list[str]:
    """读 portfolio_50000_positions.csv，返回 Status=OPEN 的 ticker（大写去重去空）。

    文件缺失 / 解析异常 → 返回 []（按空仓处理，不报错）。
    """
    pos_p = data_dir / "portfolio_50000_positions.csv"
    if not pos_p.exists():
        return []
    out: list[str] = []
    try:
        for r in read_csv_rows(pos_p):
            if clean_text(r.get("Status")).upper() != "OPEN":
                continue
            tk = clean_text(r.get("Ticker")).upper()
            if tk and tk not in out:
                out.append(tk)
    except Exception:
        return []
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 Dashboard 使用的 dashboard_data.json（只读导出层）")
    ap.add_argument("--data-dir", default=str(SCRIPT_DIR),
                    help="数据目录（默认脚本所在目录），需包含 us_stocks_pending_*.csv / trade_history.csv")
    ap.add_argument("--out", default=None,
                    help="输出 JSON 路径（默认 <data-dir>/dashboard/data/dashboard_data.json）")
    ap.add_argument("--kline-bars", type=int, default=180, help="K 线保留的完整交易日数量（默认 180）")
    ap.add_argument("--no-network", action="store_true", help="完全跳过行情抓取")
    ap.add_argument("--provider", default="auto", choices=["auto", "yf", "yahoo", "stooq", "none"],
                    help="行情提供者：auto=yfinance -> Yahoo HTTP -> Stooq 依次降级")
    ap.add_argument("--no-stooq", action="store_true",
                    help="禁用 Stooq 备用源（默认在前两个源都失败时启用）")
    ap.add_argument("--timeout", type=int, default=REQUEST_TIMEOUT, help="单次行情请求超时秒数")
    ap.add_argument("--retries", type=int, default=2, help="单个 symbol 的 HTTP 重试次数")
    ap.add_argument("--mirror", action="store_true",
                    help="显式把 JSON 同步写入 us-market-terminal/dashboard/data/；"
                         "默认关闭——该目录为已停止维护的旧前端，继续同步会让 dashboard-data "
                         "的同一批数据在多次运行间产生无意义的重提交冲突。")
    ap.add_argument("--no-mirror", action="store_true",
                    help="兼容旧参数（当前已是默认行为）：不写入 us-market-terminal 同步副本")
    ap.add_argument("--runtimes", default=None,
                    help="GitHub Actions workflow 运行元数据 JSON 路径（scan/review/evolve 最近成功 run），"
                         "由 dashboard/fetch_runtimes.py 生成；缺失时输出 runtimes=null")
    args = ap.parse_args(argv)

    data_dir = Path(args.data_dir).resolve()
    if args.out:
        out_path = Path(args.out).resolve()
    else:
        # 前端通过 dashboard/data/dashboard_data.json 读取（见 app.js:16 DATA_URL），
        # 默认直接写到 data_dir 下同一路径，与前端读取路径一致。
        out_path = data_dir / "dashboard" / "data" / "dashboard_data.json"

    log("=" * 62)
    log("dashboard_export.py —— Dashboard 真实数据导出（只读）")
    log("=" * 62)
    log(f"数据目录：{data_dir}")

    # ---- 采集容器（提前初始化，输入文件阶段的降级提示也要记录）----
    anomalies = []
    notes = []
    missing = []
    warnings = []

    # ---- 输入文件 ----
    pending_path = find_latest_pending(data_dir)
    # pending 只代表「本次 Scan 新产生的推荐事件」，不再是 stocks 股票池的唯一来源。
    # 当前股票池改由 trade_history 仍有效事件 + pending 新推荐共同构建（见下方 current_rows）。
    if pending_path is None:
        log("[WARN] 未找到任何 us_stocks_pending_YYYYMMDD.csv"
            "（通常是盘后复盘已消费当日文件，或当日尚未扫描）。"
            "当前股票池将从 trade_history 仍有效事件构建，不受影响。")
        pending_rows = []
    else:
        log(f"pending CSV（本次 Scan 新推荐）：{pending_path.name}")
        pending_rows = read_csv_rows(pending_path)

    trade_path = require_file(data_dir / TRADE_HISTORY_NAME, "推荐事件账本")
    option_path = data_dir / OPTION_CSV_NAME
    params_path = data_dir / PARAMS_NAME
    review_hist_path = data_dir / REVIEW_HISTORY_NAME

    trade_rows = read_csv_rows(trade_path)
    option_rows = read_csv_rows(option_path) if option_path.exists() else None
    review_rows = read_csv_rows(review_hist_path) if review_hist_path.exists() else []

    if option_rows is None:
        log(f"[WARN] 未找到 {OPTION_CSV_NAME}，options 输出为空数组（不会伪造期权数据）")
        option_rows = []
    if not review_rows:
        log(f"[WARN] 未找到或为空：{REVIEW_HISTORY_NAME}（history 将为空，Review 仅用 trade_history 口径）")

    # ---- 当前有效股票池（Core + Observation 完整集合）----
    # 与「当天新推荐」彻底分离：来自 trade_history 仍有效事件 + pending 新推荐补充，
    # 复用 review.py active_list / observation_list 同口径，不另造生命周期。
    # 旧的仍持仓 Core 即使当天没有 Scan，也会继续显示（修复此前会消失的问题）。
    ai_snapshots = load_ai_snapshots(data_dir)   # 提前加载，供股票池 AI 三元组匹配
    current_rows = build_current_event_rows(trade_rows, pending_rows, ai_snapshots)
    if current_rows:
        stocks_source = "active_events"
        log(f"当前有效股票池：{len(current_rows)} 个事件"
            f"（trade_history 有效持仓 + pending 新推荐，非「当天新推荐」）")
    else:
        stocks_source = None
        log("[WARN] trade_history 无有效事件且无 pending 新推荐，股票池为空，稍后走兜底。")

    params = None
    if params_path.exists():
        try:
            params = json.loads(params_path.read_text(encoding="utf-8"))
        except Exception as e:
            log(f"[WARN] 读取 {PARAMS_NAME} 失败：{e}")
    else:
        log(f"[WARN] 未找到 {PARAMS_NAME}（仅影响 meta，不影响主数据）")

    # ---- 行情 ----
    provider = QuoteProvider(
        mode=("none" if args.no_network else args.provider),
        timeout=args.timeout,
        allow_stooq=(not args.no_stooq),
        retries=args.retries,
    )
    if provider.available:
        log(f"行情提供者优先级    ： {' -> '.join(provider.backends)}")
    else:
        log(f"[WARN] 行情不可用：{provider.network_error or '未知原因'}。"
            f"K线/技术指标与全球市场行情将输出 null（不伪造、不硬编码）。")

    # ---- STOCKS ----
    # 股票池 = 当前有效 Core + Observation 事件（current_rows），不是「当天 pending 新推荐」。
    stocks, kstats = build_stocks(current_rows, provider, args.kline_bars, anomalies, warnings)
    if not stocks:
        # 自愈守卫：current_rows 为空（trade_history 无有效事件且无 pending）时，
        # 回退复用上一版 dashboard_data.json 的名单，杜绝把持仓清空成 []。
        fb_rows, _ = load_fallback_stock_rows(data_dir)
        if fb_rows:
            log(f"[WARN] 当前有效事件为空，回退复用上一版 JSON 名单（{len(fb_rows)} 只），"
                f"行情 / 技术指标照常刷新。")
            notes.append(
                f"trade_history 无有效持仓事件且无 pending 新推荐，已回退复用上一版 "
                f"dashboard_data.json 的名单（{len(fb_rows)} 只）并刷新行情；stocks 未写空。"
            )
            stocks, kstats = build_stocks(
                fb_rows, provider, args.kline_bars, anomalies, warnings)
            stocks_source = "existing_dashboard_json"
    kline_ok, kline_fail = kstats["kline_ok"], kstats["kline_fail"]
    technical_ok = sum(1 for s in stocks if s["technical"]["status"] == "ok")
    price_live = sum(1 for s in stocks if s["price_source"] in ("realtime", "realtime_unverified", "last_close"))
    core_count = sum(1 for s in stocks if s["bucket"] == "Core")
    obs_count = sum(1 for s in stocks if s["bucket"] == "Observation")

    # ---- AI 六段：已在 build_current_event_rows 里按 (Ticker, Rec_Date, Tag) 三元组
    # 精确匹配 ai_snapshot.csv（+ 当天 pending CSV 直写）。禁止 Ticker-only 回退到
    # ai_text_cache.csv / 历史 pending CSV（会把 A 事件的 AI 错配给 B 事件）。
    ai_backfilled = sorted({
        clean_text(r.get("Ticker")).upper()
        for r in current_rows if clean_text(r.get("Snapshot_ID"))
    })

    # ---- AI 六段状态（只统计，不生成内容）----
    first_row = pending_rows[0] if pending_rows else {}
    # Only inspect the pending CSV header when a pending row actually exists.
    # A missing pending file is normal after Review consumes it; it is not a six-column schema failure.
    ai_cols_present = (
        [c for c, _ in AI_FIELD_MAP if c in first_row]
        if pending_rows else []
    )
    ai_cols_missing = (
        [c for c, _ in AI_FIELD_MAP if c not in first_row]
        if pending_rows else []
    )
    ai_summary = summarize_ai_coverage(stocks)
    ai_filled = ai_summary["any_text"]
    ai_complete = ai_summary["complete"]
    ai_missing_details = ai_summary["missing"]
    ai_scan_date = clean_text(first_row.get("Date")) or None
    ai_status = ai_summary["status"]
    ai_snapshot_dates = sorted({clean_text(x.get("ai_snapshot_date")) for x in stocks if clean_text(x.get("ai_snapshot_date"))})
    ai_snapshot_date = ai_snapshot_dates[-1] if ai_snapshot_dates else None
    ai_generated_values = sorted({clean_text(x.get("ai_generated_at")) for x in stocks if _parse_ai_generated_at(x.get("ai_generated_at"))})
    ai_generated_at = ai_generated_values[-1] if ai_generated_values else None
    ai_stale_days = _trading_days_since(ai_snapshot_date) if ai_snapshot_date else None

    # ---- MARKET ----
    # 无论正常导出还是兜底降级（stocks_source == existing_dashboard_json），
    # 宏观指标都走到这里通过行情源强制实时抓取，绝不复用旧 JSON 的宏观缓存。
    market_assets, market_ok = build_market(provider)
    live_count = sum(1 for a in market_assets if a.get("price_kind") == "live")
    frozen_count = sum(1 for a in market_assets if a.get("price_kind") == "daily_close_frozen")
    cnbc_count = sum(1 for a in market_assets if a.get("source") == "cnbc")
    log(f"全球市场：{market_ok}/{len(market_assets)} 可用，实时 {live_count} 只"
        f"（CNBC 现货收益率 {cnbc_count} 只；盘外静态收盘 {frozen_count} 只；"
        f"绝不使用旧 JSON 宏观缓存）")
    regime_market = None
    regime_vix = None
    for s in stocks:
        if s.get("market_regime") and regime_market is None:
            regime_market = s["market_regime"]
        if s.get("vix") is not None and regime_vix is None:
            regime_vix = s["vix"]
    if regime_market is None:
        missing.append("regime.market")
        notes.append("Market_Regime 在 pending CSV 中为空，regime.market 输出 null。")
    if regime_vix is None:
        missing.append("regime.vix")

    market = {
        "regime": {"market": regime_market, "vix": regime_vix,
                   "source": "pending CSV Market_Regime / VIX 列（不重新设计 Regime 规则）"},
        "assets": market_assets,
        "available_count": market_ok,
        "total_count": len(market_assets),
        "live_quote_count": live_count,
        "frozen_outside_session_count": frozen_count,
        "provider": provider.name,
        "source_used": sorted({a["source"] for a in market_assets if a.get("source")}),
        "refresh_policy": "indices_frozen_outside_session; rates_cnbc_24h; commodities_forex_24h（禁止复用旧 JSON 宏观缓存）",
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    # ---- OPTIONS ----
    all_options = build_options(option_rows, anomalies)
    # Actionable Options 只保留通过 Reward/Risk 门槛的记录；
    # Rejected 仍完整保留在 option_strategies.csv 与 all_options 中，仅不进入展示层。
    options = [o for o in all_options if is_actionable_option(o)]
    # Wall 为空或标记为 LEGACY_INVALID_WALL 时，用 yfinance 真实期权链 OI 重算
    wall_fixed = enrich_option_walls(options, provider, anomalies, notes)
    active_options = sum(1 for o in all_options if is_actionable_option(o))
    rejected_options = sum(1 for o in all_options if not is_actionable_option(o))

    # ---- REVIEW ----
    # 用本次抓到的行情补齐当前价（实时价优先，其次最新完整交易日收盘），
    # 与 review.py price_map_today 的作用一致，不改变 Review 的任何口径。
    events, price_lookup = build_events(trade_rows, review_rows, anomalies)
    stock_price_map = {}
    for s in stocks:
        if s.get("current_price"):
            stock_price_map[s["ticker"]] = s["current_price"]
        elif s.get("ohlcv"):
            stock_price_map[s["ticker"]] = s["ohlcv"][-1]["close"]
    # 历史推荐标的（不在当期池内）也要补价，否则 Review 一直是 partial
    backfill = backfill_event_prices(events, provider, stock_price_map, notes)
    review = build_review(events, price_lookup, trade_rows, stock_price_map, notes, missing)
    review["price_backfill_count"] = backfill["fetched"]
    review["price_backfill_attempted"] = backfill["attempted"]
    review["price_backfill_sources"] = backfill["sources"]
    review["active_options_count"] = active_options
    # Rejected 仅作统计口径，与 Active 严格分开；Rejected 不进入 Actionable Options
    review["rejected_options_count"] = rejected_options

    # Review 历史明细：复用 build_events() 的同一批事件（已按本次行情刷新 cur_price/pnl），
    # 只做字段映射 + rec_date DESC 排序，不重算 Review 口径、不含任何 AI 文本。
    # AI Snapshot：只按 (Ticker, Rec_Date, Tag) 三元组精确匹配，禁止 Ticker-only 回退。
    # （ai_snapshots 已在 STOCKS 阶段提前加载，此处复用，不重复读盘。）
    review_records = build_review_records(events, snapshots=ai_snapshots)
    snap_matched = sum(1 for r in review_records if r.get("ai_snapshot"))
    review["records"] = review_records
    review["records_count"] = len(review_records)
    review["records_fields"] = ["event_id", "ticker", "name", "rec_date", "tag", "status",
                                "rec_price", "cur_price", "pnl_pct", "days_held",
                                "stop_loss", "score", "source", "ai_snapshot",
                                "price_5d", "pnl_5d", "price_10d", "pnl_10d",
                                "price_20d", "pnl_20d", "review_stage"]
    review["records_note"] = (
        "review.records[] = build_events() 事件账本原样展开；去重 key 复用 _event_key(Ticker,Rec_Date,Tag)；"
        "按 rec_date DESC 排序；ai_snapshot 只来自 ai_snapshot.csv 的 (Ticker,Rec_Date,Tag) 精确匹配，"
        "匹配不到为 null，禁止按 Ticker 回退到 ai_text_cache.csv。"
        "price_5d/10d/20d 与 review_stage 只透传 review_history.csv 原值（review.py 按 OHLCV 交易日历计算），"
        "本导出器不重算、不补值。"
    )
    review["ai_snapshot_total"] = len(ai_snapshots)
    review["ai_snapshot_matched"] = snap_matched
    review["ai_snapshot_source"] = (
        AI_SNAPSHOT_NAME if ai_snapshots else f"未找到 {AI_SNAPSHOT_NAME}（scan 尚未生成）"
    )
    if ai_snapshots:
        legacy_n = sum(1 for v in ai_snapshots.values() if v.get("snapshot_type") == "legacy")
        notes.append(
            f"AI Snapshot 索引：{AI_SNAPSHOT_NAME} 命中 {len(ai_snapshots)} 个三元组"
            f"（其中 legacy {legacy_n} 条，不绑定任何历史推荐）"
            f" · Review 历史精确匹配 {snap_matched}/{len(review_records)} 条"
        )

    # ---- HISTORY ----
    history = build_history(review_rows, notes)

    # ---- workflow runtimes（scan/review/evolve 最近成功 run，来自 GitHub Actions API）----
    runtimes = None
    if args.runtimes:
        rt_path = Path(args.runtimes)
        if rt_path.exists():
            try:
                runtimes = json.loads(rt_path.read_text(encoding="utf-8"))
                log(f"已读取 workflow runtimes：{rt_path.name}")
            except Exception as e:
                log(f"[WARN] 读取 runtimes 失败（{e}），runtimes 置 null")
        else:
            log(f"[WARN] runtimes 文件不存在：{args.runtimes}，runtimes 置 null")

    # ---- $50,000 长期模拟投资组合（只读消费 portfolio_50000_*.csv，不写回）----
    portfolio = build_portfolio(data_dir)

    # ---- Quant Research Phase 1–7 研究状态（只读判断文件存在性，不生产任何 Quant 数据）----
    quant = build_quant(data_dir)

    # ---- 金融新闻板块（只读 dashboard/data/news_data.json；缺失则 null，前端显示「暂无新闻」）----
    news = build_news(data_dir)

    # ---- 美股宏观板块（只读 macro_data.json；ENABLE_MACRO_PANEL=1 时由 scan 生成，缺失则 null）----
    macro = build_macro(data_dir)

    # ---- 组装 ----
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stocks": stocks,
        "market": market,
        "options": options,
        "review": review,
        "history": history,
        "runtimes": runtimes,
        "portfolio": portfolio,
        "paper": build_paper_status(data_dir),
        "quant": quant,
        "news": None,   # 已拆到 dashboard/data/news_data.json（前端按需加载）
        "macro": macro,
        "meta": {
            "data_source": (
                f"{(pending_path.name + ' + ') if pending_path else ''}"
                f"{TRADE_HISTORY_NAME} + {OPTION_CSV_NAME}"
                + (f" + {REVIEW_HISTORY_NAME}" if review_rows else "")
            ),
            "ai_generated_at": ai_generated_at,
            "ai_snapshot_date": ai_snapshot_date,
            "ai_stale_trading_days": ai_stale_days,
            "ai_status": ai_status,
            "ai_stocks_filled": ai_filled,
            "ai_fields_present": ai_cols_present,
            "ai_fields_pending": ai_cols_missing,
            "ai_backfilled": sorted(set(ai_backfilled)),
            "ai_backfilled_count": len(set(ai_backfilled)),
            "ai_calls": 0,
            "pending_csv": (pending_path.name if pending_path else None),
            "stocks_source": stocks_source,
            "pending_scan_date": (clean_text(pending_rows[0].get("Date")) if pending_rows else None),
            "quote_provider": provider.name,
            "quote_backends": provider.backends,
            "network_status": "ok" if provider.available else f"unavailable: {provider.network_error}",
            "kline_bars_target": args.kline_bars,
            "market_updated_at": market["updated_at"] if market_ok else None,
            "technical_updated_at": (
                dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if technical_ok else None
            ),
            "counts": {
                "core": core_count,
                "observation": obs_count,
                "market_available": market_ok,
                "market_total": len(market_assets),
                "kline_ok": kline_ok,
                "kline_fail": kline_fail,
                "technical_ok": technical_ok,
                "price_live": price_live,
                "price_realtime": kstats["price_realtime"],
                "price_last_close": kstats["price_last_close"],
                "wall_recomputed": len(set(wall_fixed)),
                "wall_true_oi": sum(1 for o in options if o.get("wall_is_true_oi")),
            },
            "warnings": warnings,
            "unit_hints": UNIT_HINT,
            "strategy_params": params,
            "anomalies": anomalies,
            "notes": notes,
            "missing_fields": missing,
            "schema_hint": {
                "stocks[]": ("当前有效 Core + Observation 事件派生（trade_history 仍有效事件 + pending 新推荐，"
                             "复用 review.py active_list/observation_list 同口径）；"
                             "recommendation_id=Ticker|Rec_Date|Tag；technical 为 OHLCV 计算值；"
                             "ohlcv 为完整日线（已剔除未完成 K 棒）"),
                "market.assets[]": "13 项全球市场资产；price/change_* 未取到时为 null",
                "options[]": "option_strategies.csv 原样字段；Wall 缺失或 LEGACY_INVALID_WALL 时用 yfinance 期权链 OI 最大值重算（wall_source=yfinance_option_chain_max_oi）",
                "review": "口径与 review.py 一致（近30天，closed 需 CLOSED_STOCK_STATUSES 且有 pnl）",
                "review.records[]": ("Review 历史明细：build_events() 事件账本原样展开（去重 key = Ticker+Rec_Date+Tag），"
                                     "按 rec_date DESC 排序；pnl_pct 来自 PnL_Pct 或 (cur-rec)/rec；"
                                     "days_held 来自 Days_Held 列（缺失时按 今日-Rec_Date 天数差）；"
                                     "stop_loss/score 来自 review_history.csv / trade_history.csv 原始列；"
                                     "ai_snapshot 只来自 ai_snapshot.csv 的 (Ticker,Rec_Date,Tag) 精确匹配，无匹配为 null；"
                                     "不含任何 Ticker-only 回退的 AI 文本"),
                "history[]": "review_history.csv 每日快照的仍在跟踪事件数",
                "stocks[].ai": ("AI 属于 Recommendation Event：只按 ai_snapshot.csv 的 (Ticker,Rec_Date,Tag) 三元组"
                                "精确匹配 + 当天 pending CSV 直写；禁止 Ticker-only 回退到 ai_text_cache.csv。"
                                "无 Snapshot 时为 null（前端显示 AI analysis pending）"),
            },
        },
    }

    # ---- 市场情绪指标（F&G + FedWatch；flag 关 / 文件缺失 → 不注入键，保持逐字节一致）----
    mi = _read_market_indicators(data_dir)
    if mi is not _MARKET_INDICATORS_MISSING:
        payload["market_indicators"] = mi

    # ---- 市场情绪 AI 解读（外部研究写入；缺失 → 不注入键，前端显示 pending）----
    mai = _read_market_ai(data_dir)
    if mai is not _MARKET_AI_MISSING:
        payload["market_ai"] = mai

    # ---- 宏观数据「预期 vs 实际」（数据文件缺失 → 不注入键，前端隐藏）----
    mf = _read_macro_forecast(data_dir)
    if mf is not _MACRO_FORECAST_MISSING:
        payload["macro_forecast"] = mf

    # ---- 美股宏观九项指标（文件缺失 → 不注入键，前端沿用旧数据）----
    mi = _read_macro_indicators(data_dir)
    if mi is not _MACRO_IND_MISSING:
        payload["macro_indicators"] = mi

    # ---- 决策输入快照（只读聚合；文件缺失 → 不注入键）----
    di = _read_decision_inputs(data_dir)
    if di is not _DECISION_INPUTS_MISSING:
        payload["decision_inputs"] = di

    # ---- CPI 预期差 AI 解读（文件缺失 → 不注入键）----
    cai = _read_macro_cpi_ai(data_dir)
    if cai is not _MACRO_CPI_AI_MISSING:
        payload["macro_cpi_ai"] = cai

    # ---- serenity-skill 供应链分析（flag 关 / 文件缺失 → 不注入键，保持逐字节一致）----
    sk = _read_skill_serenity(data_dir)
    if sk is not _SKILL_SERENITY_MISSING:
        payload["skill_serenity"] = sk

    # ---- serenity 研究优先级的联网核验层（只补证据，不改排名）----
    sv = _read_serenity_verified(data_dir)
    if sv is not _SERENITY_VERIFIED_MISSING:
        payload["serenity_verified"] = sv

    # ---- 运行时模型使用记录（文件缺失 → 不注入键，保持逐字节一致）----
    mu = _read_model_usage(data_dir)
    if mu is not _MODEL_USAGE_MISSING:
        payload["model_usage"] = mu

    # ---- 超跌观察候选（外部研究写入；文件缺失 → 不注入键，前端整块隐藏）----
    ov = _read_oversold(data_dir)
    if ov is not _OVERSOLD_MISSING:
        payload["oversold"] = ov

    if ai_status == "pending":
        notes.append(
            "AI 六段：当前股票池中没有任何事件命中 ai_snapshot.csv 的 (Ticker,Rec_Date,Tag) 三元组，"
            "且当天 pending CSV 也未直写 AI 文本，前端显示 AI analysis pending；"
            "本脚本未调用任何 AI 接口，也未生成替代文案，且不按 Ticker 回退到 ai_text_cache.csv。"
        )

    # ---- 拆分：日线 K 线单独成文件（dashboard_data.json 的主要体积来源）----
    ohlcv_map = {}
    for _s in (payload.get("stocks") or []):
        _bars = _s.pop("ohlcv", None)
        _tk = str(_s.get("ticker") or "").upper()
        if _tk and _bars:
            ohlcv_map[_tk] = _bars
            _s["has_ohlcv"] = True
        elif _tk:
            _s["has_ohlcv"] = False
    (out_path.parent / "ohlcv.json").write_text(
        json.dumps({"schema": 1, "positions": ohlcv_map}, ensure_ascii=False,
                   separators=(",", ":")),
        encoding="utf-8",
    )

    # ---- 写出 ----
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    out_path.write_text(text, encoding="utf-8")
    mirror_path = None
    # 默认不再向已停止维护的旧前端 us-market-terminal/ 写同步副本（需显式 --mirror 才写）。
    # 原因：该副本与正式 dashboard/data/dashboard_data.json 构成两个同源提交目标，
    # dashboard-data workflow 多次运行时会在 rebase 阶段产生必然冲突，导致正确数据丢失。
    if args.mirror:
        mirror_path = SCRIPT_DIR / "us-market-terminal" / "dashboard" / "data" / "dashboard_data.json"
        if mirror_path.resolve() != out_path.resolve() and (SCRIPT_DIR / "us-market-terminal").is_dir():
            mirror_path.parent.mkdir(parents=True, exist_ok=True)
            mirror_path.write_text(text, encoding="utf-8")

    # ---- 日志 ----
    log("-" * 62)
    log(f"pending CSV          : {pending_path.name if pending_path else '（无）'}   股票名单来源：{stocks_source}")
    log(f"Core 数量            : {core_count}")
    log(f"Observation 数量     : {obs_count}")
    log(f"Options 数量         : {len(options)}（Active {active_options}）")
    log(f"Market 数据数量      : {market_ok}/{len(market_assets)} 可用"
        + (f"（来源 {market['source_used']}）" if market_ok else ""))
    log(f"K线成功 / 失败       : {kline_ok} / {kline_fail}"
        + (f"   技术指标成功 {technical_ok}/{len(stocks)}" if len(stocks) else ""))
    log(f"当前价来源           : 实时 {kstats['price_realtime']} · "
        f"最新收盘 {kstats['price_last_close']} · 合计可取 {price_live}/{len(stocks)}")
    if warnings:
        log(f"[WARN] 行情告警       : {len(warnings)} 条")
        for w in warnings[:10]:
            log(f"   ! {w}")
    log("Review 数据状态      :")
    for k in ("core_closed_count", "core_open_count", "observation_closed_count",
              "observation_open_count", "actual_active_count"):
        log(f"   · {k:<28} = {review[k]}  [{review[k + '_status']}]"
            + (f"  未计入 {review[k.replace('_count', '_unresolved')]} 条" if review[k + '_status'] != "complete" else ""))
    log(f"history 条数         : {len(history)}")
    log(f"Quant 研究状态       : {quant['status']} · 数据可用性 {quant['data_availability']} · "
        f"生产 {quant['production']['active_version']} {quant['production']['status']} · "
        f"V2 {quant['production']['v2_status']} · Gate {quant['production']['production_gate']}")
    log(f"AI 六段状态          : {ai_status}（{ai_filled}/{len(stocks)} 只至少有一段内容；"
        f"完整解释 {ai_complete}/{len(stocks)}）"
        + (f"，当前 pending CSV 缺失列 {len(ai_cols_missing)} 个" if ai_cols_missing else "")
        + (f"，Scan 日期 {ai_scan_date}" if ai_scan_date else "，当前无 pending CSV 日期（通常已由 Review 消费）")
    )
    if ai_missing_details:
        labels = [
            f"{x['ticker']}[{x['recommendation_id'] or '事件ID未知'}]:"
            f"{','.join(x['missing_fields'])}"
            for x in ai_missing_details[:12]
        ]
        more = f" 等{len(ai_missing_details)}条" if len(ai_missing_details) > len(labels) else ""
        log("AI 缺失/不完整事件  : " + "；".join(labels) + more)
    log("AI / GPT             : 未调用（本脚本只透传 Scan 已落盘的 AI 文本）")
    log(f"输出 JSON 路径       : {out_path}"
        + (f"\n同步副本             : {mirror_path}" if mirror_path else ""))

    null_stats = count_nulls(stocks, [
        "price", "change_1d", "final_score", "quant_score", "ai_score",
        "fundamental_score", "technical_score", "risk_liquidity_score",
        "rsi", "atr_pct", "stop_loss", "pe_ttm", "pe_forward", "pb",
        "eps_ttm", "roe", "revenue_growth", "earnings_growth",
        "profit_margin", "market_cap", "market_regime", "vix",
    ])
    heavy = {k: v for k, v in null_stats.items() if v}
    log(f"字段 null 统计       : {heavy if heavy else '无 null'}")
    for s in stocks:
        if s["technical"]["status"] != "ok":
            log(f"   · {s['ticker']} 技术指标不可用：{s['technical'].get('reason')}")
            break
    if anomalies:
        log(f"异常记录             : {len(anomalies)} 条")
        for a in anomalies[:10]:
            log(f"   ! {a}")
    if missing:
        log(f"缺失字段             : {missing}")
    log("GPT / LLM            : 全程 0 次调用（AI 文本来自 Scan 已落盘内容，本脚本只透传）")
    log("=" * 62)
    return 0


if __name__ == "__main__":
    sys.exit(main())
