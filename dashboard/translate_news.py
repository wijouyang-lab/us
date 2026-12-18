#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把金融新闻标题翻译成中文（带缓存，只翻新增）。

输入：dashboard/data/news_data.json（market_news + ticker_news）
缓存：dashboard/data/news_translations.json（原文 → 中文）
输出：回写 news_data.json 的 headline_cn（前端优先显示中文）

行为：
  · 先套用缓存，已有的不再调用 AI；
  · 只把「缓存里没有」的标题批量交给 ClawSocket 翻译（每次最多 40 条）；
  · 无密钥 / 模型失败 → 只套缓存，退出 0，绝不清空已有翻译。
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

REPO = Path(__file__).resolve().parent.parent
NEWS = REPO / "dashboard" / "data" / "news_data.json"
CACHE = REPO / "dashboard" / "data" / "news_translations.json"
BATCH = 50

SYSTEM = (
    "你是资深美股财经翻译与行业研究分析师。把用户给的英文新闻标题逐条翻译为简洁中文（不超过 40 字，保留公司名/代码/数字），"
    "并判断对美股大盘的情绪（bullish/bearish/neutral）以及直接受影响的 GICS 行业 ETF（仅限 XLK/XLC/XLF/XLE/XLV/XLI/XLY/XLP/XLU/XLB/XLRE，最多 2 个）。"
    "严格只输出 JSON 数组，顺序与输入一致，每项格式："
    '{"cn":"中文标题","sentiment":"bullish|bearish|neutral","sector_impacts":[{"ticker":"XLK","dir":"bullish|bearish","reason":"10字内理由"}]}。不要解释。'
)


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _atomic_write(path: Path, payload):
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def iter_items(news):
    for it in news.get("market_news") or []:
        if isinstance(it, dict):
            yield it
    for items in (news.get("ticker_news") or {}).values():
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    yield it


def translate_batch(titles):
    try:
        from ai_router import gpt_generate_text
        text = gpt_generate_text(
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": json.dumps(titles, ensure_ascii=False)}],
            max_tokens=6000,
            reasoning_effort="low",
            model=os.environ.get("NEWS_TRANSLATE_MODEL") or None,
        )
        m = re.search(r"\[.*\]", text or "", re.S)
        arr = json.loads(m.group(0)) if m else []
        out = []
        for x in arr:
            if isinstance(x, dict):
                out.append({
                    "cn": str(x.get("cn") or x.get("headline_cn") or "").strip(),
                    "sentiment": str(x.get("sentiment") or "").lower().strip(),
                    "sector_impacts": x.get("sector_impacts") if isinstance(x.get("sector_impacts"), list) else [],
                })
            else:
                out.append({"cn": str(x).strip(), "sentiment": "", "sector_impacts": []})
        return out
    except Exception as exc:
        print(f"[WARN] 翻译失败：{exc}", file=sys.stderr)
        return []


def main(argv=None) -> int:
    news = _load(NEWS, None)
    if not isinstance(news, dict):
        print("[WARN] news_data.json 缺失/损坏，跳过", file=sys.stderr)
        return 0
    cache = _load(CACHE, {})
    if not isinstance(cache, dict):
        cache = {}

    items = list(iter_items(news))
    # 重要人物讲话（macro_data.json）也走同一缓存
    try:
        macro = _load(REPO / "macro_data.json", {}) or {}
        for sp in (macro.get("speakers") or []):
            if isinstance(sp, dict) and sp.get("content"):
                items.append({"headline": sp["content"], "content_cn": sp.get("content_cn")})
    except Exception:
        pass
    pending = []
    for it in items:
        h = (it.get("headline") or "").strip()
        if not h:
            continue
        if not it.get("headline_cn") and cache.get(h):
            it["headline_cn"] = cache[h]
        if not it.get("headline_cn") and h not in pending:
            pending.append(h)

    todo = pending[:BATCH]
    meta_by_src = {}
    if todo:
        arr = translate_batch(todo)
        for src, entry in zip(todo, arr):
            cn = entry.get("cn") if isinstance(entry, dict) else str(entry)
            if cn:
                cache[src] = cn
                meta_by_src[src] = entry if isinstance(entry, dict) else {"cn": cn}
        for it in items:
            h = (it.get("headline") or "").strip()
            if h and not it.get("headline_cn") and cache.get(h):
                it["headline_cn"] = cache[h]
            if h in meta_by_src:
                ent = meta_by_src[h]
                if ent.get("sentiment") in ("bullish", "bearish", "neutral"):
                    it["sentiment"] = ent["sentiment"]
                if ent.get("sector_impacts"):
                    it["sector_impacts"] = ent["sector_impacts"]

    try:
        from dashboard.news_sector_mapper import enrich_news_payload_with_sectors
        enrich_news_payload_with_sectors(news)
        _atomic_write(NEWS, news)
    except Exception as exc:
        print(f"[WARN] 行业影响汇总回写跳过：{exc}", file=sys.stderr)

    if not pending and not any(it.get("headline_cn") for it in items):
        print("[SKIP] 没有可翻译的标题", file=sys.stderr)
        return 0

    _atomic_write(CACHE, cache)
    done = sum(1 for it in items if it.get("headline_cn") or cache.get((it.get("headline") or "").strip()))
    print(f"[OK] 标题中文 {done}/{len(items)}（本次新增 {len(todo)}）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
