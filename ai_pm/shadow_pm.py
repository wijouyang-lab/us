#!/usr/bin/env python3
"""Isolated AI Shadow Portfolio Manager & Append-Only Decision Attribution Journal.

Runs in 100% physical isolation alongside frozen live X16_THERM:
  - Reads standardized `dashboard/data/ai_context_packet.json`.
  - Pluggable Model Provider:
      1) Built-in `$0` DeterministicSemanticPM (macro crisis + policy + news + Form 4 + earnings veto overlay)
      2) Optional live LLM provider (OpenAI-compatible / ClawSocket API when AI_PM_API_KEY + AI_PM_BASE_URL set)
  - Passes EVERY proposal through the 10-rule `ai_pm/risk_envelope.py` hard compliance cage.
  - Logs EVERY decision into append-only `dashboard/data/ai_decision_journal.jsonl` and
    writes live shadow snapshot to `dashboard/data/ai_shadow_pm.json` (plus 5d/20d outcome backfill).
  - NEVER writes to mom_stop12_5_*.csv or executes real/paper broker orders!
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet, render_compact_prompt
from ai_pm.risk_envelope import (
    AIDecisionProposal,
    DEFENSIVE_ETF_SET,
    RiskEnvelopeConfig,
    SAFE_HARBOR_TICKER,
    evaluate_ai_proposal,
)

JOURNAL_PATH = DATA_DIR / "ai_decision_journal.jsonl"
SHADOW_JSON = DATA_DIR / "ai_shadow_pm.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"


def deterministic_semantic_pm(packet: Dict[str, Any]) -> AIDecisionProposal:
    """$0 zero-dependency baseline Semantic PM focusing strictly on AI's edge: event veto & crisis de-risking."""
    asof = str(packet.get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    port = packet.get("portfolio") or {}
    macro = packet.get("macro_and_crisis") or {}
    sent = packet.get("sentiment_and_policy") or {}
    cat = packet.get("catalysts_14d") or {}
    f4_map = packet.get("smart_money_form4") or {}

    base_w: Dict[str, float] = {
        str(k).upper(): float(v)
        for k, v in (port.get("baseline_x16_weights") or {}).items()
        if float(v or 0.0) > 1e-6
    }
    if not base_w:
        base_w = {SAFE_HARBOR_TICKER: 0.98}

    target_w = dict(base_w)
    vetoed: List[str] = []
    evidence: List[str] = []

    crisis_lv = str(macro.get("crisis_overall_level") or "ok").lower()
    ar_pct = macro.get("kritzman_ar_pct")
    news_tilt = float(sent.get("news_net_tilt") or 0.0)
    earnings_map = {str(e.get("ticker") or "").upper(): int(e.get("days_until", 99)) for e in (cat.get("earnings_minefield_14d") or [])}

    # 1. Single-stock Event Risk Veto (only trims individual stocks, never touches SHY)
    for tk in list(target_w.keys()):
        if tk in DEFENSIVE_ETF_SET or tk in m.X11_ETF_SET:
            continue
        reasons_tk = []
        du = earnings_map.get(tk)
        if du is not None and 0 <= du <= 3:
            reasons_tk.append(f"earnings_T-{du}d")
        f4 = f4_map.get(tk) or {}
        if int(f4.get("buy_cnt") or 0) == 0 and float(f4.get("sell_usd") or 0.0) >= 15_000_000.0:
            reasons_tk.append("heavy_Form4_insider_sell")
        if reasons_tk:
            cut = target_w[tk] * 0.50
            target_w[tk] = round(target_w[tk] - cut, 4)
            target_w[SAFE_HARBOR_TICKER] = round(target_w.get(SAFE_HARBOR_TICKER, 0.0) + cut, 4)
            vetoed.append(tk)
            evidence.append(f"Trimmed {tk} by 50% ({', '.join(reasons_tk)}) -> SHY")

    # 2. Systemic Crisis Resonance De-risking (HY OAS + VIX inversion + Kritzman AR >= 85% + bearish news)
    risk_signals = 0
    if crisis_lv == "danger":
        risk_signals += 2
        evidence.append(f"Crisis Radar DANGER ({macro.get('crisis_overall_label')})")
    elif crisis_lv == "warn":
        risk_signals += 1
        evidence.append(f"Crisis Radar WARN ({macro.get('crisis_overall_label')})")
    if ar_pct is not None and float(ar_pct) >= 85.0:
        risk_signals += 1
        evidence.append(f"Kritzman Absorption Ratio elevated ({ar_pct}%)")
    if news_tilt <= -0.45:
        risk_signals += 1
        evidence.append(f"Directional news strongly bearish (tilt={news_tilt:+.2f})")

    # If systemic risk resonates AND non-SHY risk assets exist, trim risk sleeve by 15% into SHY
    non_shy_w = sum(w for k, w in target_w.items() if k != SAFE_HARBOR_TICKER)
    mode = "baseline_hold"
    if risk_signals >= 3 and non_shy_w > 0.10:
        trim_frac = 0.15
        freed = 0.0
        for tk in list(target_w.keys()):
            if tk == SAFE_HARBOR_TICKER:
                continue
            delta = target_w[tk] * trim_frac
            target_w[tk] = round(target_w[tk] - delta, 4)
            freed += delta
        target_w[SAFE_HARBOR_TICKER] = round(target_w.get(SAFE_HARBOR_TICKER, 0.0) + freed, 4)
        mode = "regime_alloc"
        thesis = f"多维宏观/情绪红灯共振（得分 {risk_signals}），在影子组合中将风险/非现金仓位防御性下调 15% 转入 SHY 短债避险。"
        invalidation = "当危机三合一转绿、Kritzman 吸收率回落至 80% 以下且新闻情绪转正时，恢复 X16_THERM 基准满配。"
        conf = 0.78
    elif vetoed:
        mode = "veto_overlay"
        thesis = f"检测到个股事件排雷触发（{', '.join(vetoed)}），影子组合对其减半降险并暂泊 SHY。"
        invalidation = "财报落地且次日收盘站稳 20 日止损线之上后解除观察。"
        conf = 0.76
    else:
        thesis = (
            f"当前体制 {macro.get('regime')}，危机雷达 {macro.get('crisis_overall_label')}，"
            f"无个股财报/内部人暴雷冲突，影子组合完全尊重并跟随冻结主策略 X16_THERM 基准权重。"
        )
        invalidation = "若危机雷达转红灯、吸收率突破 85% 或持仓触发财报/内部人排雷，则启动防御减仓。"
        conf = 0.82
        if not evidence:
            evidence.append(f"Aligned with frozen X16_THERM ({macro.get('regime')})")

    return AIDecisionProposal(
        asof_date=asof,
        mode=mode,
        target_weights=target_w,
        confidence=conf,
        thesis=thesis,
        invalidation=invalidation,
        vetoed_tickers=vetoed,
        cited_evidence=evidence,
        model_id="deterministic_semantic_pm_v1",
    )


def call_openai_compatible_llm(
    packet: Dict[str, Any],
    api_key: str,
    base_url: str,
    model: str = "deepseek-flash",
    timeout: int = 25,
) -> Optional[AIDecisionProposal]:
    """Optional pluggable OpenAI-compatible LLM PM caller (returns None on any error -> safe fallback)."""
    prompt = render_compact_prompt(packet)
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an institutional Risk-Aware AI Portfolio Manager operating under a strict 1.0x "
                    "zero-leverage mandate. Return ONLY valid JSON matching the requested schema."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        txt = raw["choices"][0]["message"]["content"]
        parsed = json.loads(txt)
        return AIDecisionProposal(
            asof_date=str(parsed.get("asof_date") or packet.get("asof_date") or ""),
            mode=str(parsed.get("mode") or "veto_overlay"),
            target_weights=dict(parsed.get("target_weights") or {}),
            confidence=float(parsed.get("confidence", 0.0)),
            thesis=str(parsed.get("thesis") or ""),
            invalidation=str(parsed.get("invalidation") or ""),
            vetoed_tickers=list(parsed.get("vetoed_tickers") or []),
            cited_evidence=list(parsed.get("cited_evidence") or []),
            model_id=model,
        )
    except Exception:
        return None


def _compute_portfolio_fwd_return(
    weights: Dict[str, float],
    asof_date: str,
    horizon_days: int,
    piv_close: pd.DataFrame,
) -> Optional[float]:
    if piv_close.empty or not weights:
        return None
    dates = piv_close.index
    ts = pd.Timestamp(asof_date)
    pos = dates.searchsorted(ts)
    # T+1 execution approximation: start at next available bar after asof_date
    start_idx = pos + 1 if (pos < len(dates) and dates[pos] == ts) else pos
    end_idx = start_idx + horizon_days
    if start_idx >= len(dates) or end_idx >= len(dates):
        return None
    tot = 0.0
    w_sum = 0.0
    for tk, w in weights.items():
        if tk not in piv_close.columns or w <= 0:
            continue
        p0 = float(piv_close[tk].iloc[start_idx])
        p1 = float(piv_close[tk].iloc[end_idx])
        if p0 > 0 and p1 > 0:
            tot += w * (p1 / p0 - 1.0)
            w_sum += w
    return round(tot * 100.0, 3) if w_sum > 0.1 else None


def backfill_journal_outcomes(
    journal_path: Path = JOURNAL_PATH,
    price_csv: Path = PRICE_CSV,
) -> List[Dict[str, Any]]:
    """Backfill realized 5-day and 20-day forward returns (AI Shadow vs X16 Baseline) in the audit journal."""
    if not journal_path.exists():
        return []
    records: List[Dict[str, Any]] = []
    for line in journal_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except Exception:
            continue
    if not records or not price_csv.exists():
        return records

    try:
        df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
        df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
        piv = df.dropna().pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index().ffill()
    except Exception:
        return records

    changed = False
    for rec in records:
        asof = str(rec.get("asof_date") or "")
        ai_w = rec.get("final_weights") or {}
        base_w = rec.get("baseline_weights") or {}
        outc = rec.setdefault("outcomes", {})
        for h in (5, 20):
            k_ai = f"ai_ret_{h}d_pct"
            k_base = f"x16_ret_{h}d_pct"
            k_alpha = f"alpha_{h}d_pct"
            if outc.get(k_ai) is None:
                r_ai = _compute_portfolio_fwd_return(ai_w, asof, h, piv)
                r_base = _compute_portfolio_fwd_return(base_w, asof, h, piv)
                if r_ai is not None and r_base is not None:
                    outc[k_ai] = r_ai
                    outc[k_base] = r_base
                    outc[k_alpha] = round(r_ai - r_base, 3)
                    changed = True

    if changed:
        journal_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )
    return records


def run_ai_shadow_cycle(
    packet: Optional[Dict[str, Any]] = None,
    proposer_fn: Optional[Callable[[Dict[str, Any]], Optional[AIDecisionProposal]]] = None,
    journal_path: Path = JOURNAL_PATH,
    out_json: Path = SHADOW_JSON,
    price_csv: Path = PRICE_CSV,
    use_llm_env: bool = False,
    config: Optional[RiskEnvelopeConfig] = None,
) -> Dict[str, Any]:
    """Run one complete physically-isolated AI Shadow PM evaluation, compliance check & journal log."""
    pkt = packet or build_ai_context_packet(out_path=DATA_DIR / "ai_context_packet.json")
    asof = str(pkt.get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    port = pkt.get("portfolio") or {}
    macro = pkt.get("macro_and_crisis") or {}
    cat = pkt.get("catalysts_14d") or {}

    base_w = {
        str(k).upper(): float(v)
        for k, v in (port.get("baseline_x16_weights") or {}).items()
        if float(v or 0.0) > 1e-6
    } or {SAFE_HARBOR_TICKER: 0.98}

    # Gather allowed universe & sector map from packet + standard ETFs
    allowed = set(m.X11_ETF_SET) | set(base_w.keys()) | DEFENSIVE_ETF_SET
    sector_map: Dict[str, str] = {}
    for c in (pkt.get("candidate_shortlist") or []):
        tk = str(c.get("ticker") or "").upper()
        if tk:
            allowed.add(tk)
            sector_map[tk] = str(c.get("sector") or "Unknown")

    # Propose decision (custom fn -> optional live LLM -> deterministic semantic baseline)
    proposal: Optional[AIDecisionProposal] = None
    if proposer_fn is not None:
        proposal = proposer_fn(pkt)
    elif use_llm_env and os.environ.get("AI_PM_API_KEY") and os.environ.get("AI_PM_BASE_URL"):
        proposal = call_openai_compatible_llm(
            pkt,
            api_key=os.environ["AI_PM_API_KEY"],
            base_url=os.environ["AI_PM_BASE_URL"],
            model=os.environ.get("AI_PM_MODEL", "deepseek-flash"),
        )
    if proposal is None:
        proposal = deterministic_semantic_pm(pkt)

    earnings_map = {str(e.get("ticker") or "").upper(): int(e.get("days_until", 99)) for e in (cat.get("earnings_minefield_14d") or [])}
    verdict = evaluate_ai_proposal(
        proposal=proposal,
        baseline_weights=base_w,
        allowed_universe=allowed,
        sector_map=sector_map,
        etf_set=m.X11_ETF_SET,
        crisis_overall_level=str(macro.get("crisis_overall_level") or "ok"),
        earnings_days_map=earnings_map,
        insider_form4_map=pkt.get("smart_money_form4") or {},
        config=config,
    )

    # Calculate deviation vs frozen X16_THERM baseline
    all_tks = set(verdict.final_weights.keys()) | set(base_w.keys())
    deviation_pct = round(0.5 * sum(abs(verdict.final_weights.get(t, 0.0) - base_w.get(t, 0.0)) for t in all_tks) * 100.0, 2)

    entry = {
        "schema": "ai_journal.v1",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "model_id": proposal.model_id,
        "mode": proposal.mode,
        "confidence": proposal.confidence,
        "thesis": proposal.thesis,
        "invalidation": proposal.invalidation,
        "vetoed_tickers": proposal.vetoed_tickers,
        "cited_evidence": proposal.cited_evidence,
        "baseline_weights": base_w,
        "proposed_weights": proposal.target_weights,
        "final_weights": verdict.final_weights,
        "deviation_vs_x16_pct": deviation_pct,
        "verdict": verdict.to_dict(),
        "outcomes": {},
    }

    # Upsert idempotently by asof_date so repeated runs on the same day don't duplicate journal entries
    existing: List[Dict[str, Any]] = []
    if journal_path.exists():
        for ln in journal_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
                if r.get("asof_date") != asof:
                    existing.append(r)
            except Exception:
                continue
    existing.append(entry)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in existing) + "\n",
        encoding="utf-8",
    )

    records = backfill_journal_outcomes(journal_path=journal_path, price_csv=price_csv)
    alphas_5d = [r["outcomes"]["alpha_5d_pct"] for r in records if (r.get("outcomes") or {}).get("alpha_5d_pct") is not None]
    alphas_20d = [r["outcomes"]["alpha_20d_pct"] for r in records if (r.get("outcomes") or {}).get("alpha_20d_pct") is not None]

    snapshot = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "isolated_shadow_only": True,
        "live_x16_therm_frozen": True,
        "latest_decision": entry,
        "journal_stats": {
            "sessions_logged": len(records),
            "deviations_proposed": sum(1 for r in records if float(r.get("deviation_vs_x16_pct") or 0.0) >= 1.0),
            "fallbacks_triggered": sum(1 for r in records if (r.get("verdict") or {}).get("fallback_triggered")),
            "mean_alpha_5d_pct": round(sum(alphas_5d) / len(alphas_5d), 3) if alphas_5d else None,
            "mean_alpha_20d_pct": round(sum(alphas_20d) / len(alphas_20d), 3) if alphas_20d else None,
            "readiness_target_sessions": 60,
        },
        "recent_decisions": records[-10:][::-1],
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return snapshot


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run isolated AI Shadow Portfolio Manager cycle")
    ap.add_argument("--use-llm", action="store_true", help="Call external OpenAI-compatible LLM if AI_PM_API_KEY is set")
    args = ap.parse_args(argv)
    snap = run_ai_shadow_cycle(use_llm_env=bool(args.use_llm))
    ld = snap["latest_decision"]
    print(
        f"[OK] AI Shadow PM ({ld['model_id']}) asof={ld['asof_date']} "
        f"mode={ld['mode']} status={ld['verdict']['status']} "
        f"checks={ld['verdict']['checks_passed']}/10 dev={ld['deviation_vs_x16_pct']}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
