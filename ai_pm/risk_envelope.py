#!/usr/bin/env python3
"""Unbypassable 10-Rule Deterministic Risk Envelope for AI Portfolio Management.

Core Institutional Architecture:
  AI acts strictly as Investment Director (proposes structured JSON target weights + thesis).
  THIS MODULE acts as Risk Officer (deterministically audits, clamps, or rejects any violation).

  If an LLM hallucinates tickers, exceeds 1.0x leverage, attempts shorting/leveraged ETFs,
  breaches single-stock/sector caps, violates macro shock freezes, buys into an imminent
  earnings minefield, or drops below confidence floor -> deterministic fallback / clamp protects capital.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set

# Explicitly forbidden leveraged / inverse / volatility-decay products (AI hallucination trap guard)
FORBIDDEN_LEVERAGED_INVERSE_ETFS: Set[str] = {
    "TQQQ", "SQQQ", "UPRO", "SPXU", "SPXS", "SOXL", "SOXS", "UVXY", "SVXY", "VXX",
    "VIXY", "LABU", "LABD", "TNA", "TZA", "NUGT", "DUST", "JNUG", "JDST", "BOIL",
    "KOLD", "TMF", "TMV", "FAS", "FAZ", "QLD", "QID", "SSO", "SDS", "SH", "PSQ", "DOG",
    "ARKK", "MSTX", "MSTU", "NVDL", "NVDX", "TSLL", "CONL",
}

SAFE_HARBOR_TICKER = "SHY"
DEFENSIVE_ETF_SET: Set[str] = {"SHY", "SGOV", "BIL", "SHV", "UUP", "GLD", "TLT", "IEF", "LQD", "TIP", "DBC", "SLV"}


@dataclass(frozen=True)
class RiskEnvelopeConfig:
    max_total_weight: float = 0.98          # 1.0x zero-leverage ceiling (keep >=2% cash)
    max_single_stock_weight: float = 0.10   # 10% single individual stock cap
    max_sector_weight: float = 0.25         # 25% GICS sector cap across stocks
    max_daily_turnover: float = 0.40        # 40% one-way turnover cap in normal regimes
    min_confidence: float = 0.55            # Below 0.55 -> auto-fallback to frozen X16_THERM baseline
    vix_freeze_threshold: float = 35.0      # VIX >= 35 -> block ALL new risk/equity buys
    spy_crash_freeze_pct: float = -3.0      # SPY <= -3.0% -> block ALL new risk/equity buys
    earnings_block_days: int = 3            # Block NEW stock buys within 0..3 days of earnings
    insider_dump_block_usd: float = 10_000_000.0  # Block NEW stock buys if Form 4 net insider dump > $10M & 0 buys


@dataclass
class AIDecisionProposal:
    asof_date: str
    mode: str                               # "veto_overlay" | "regime_alloc" | "baseline_hold"
    target_weights: Dict[str, float]
    confidence: float
    thesis: str
    invalidation: str
    vetoed_tickers: List[str] = field(default_factory=list)
    cited_evidence: List[str] = field(default_factory=list)
    model_id: str = "deterministic_semantic_pm_v1"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EnvelopeVerdict:
    approved: bool
    status: str                             # "APPROVED" | "CLAMPED_APPROVED" | "FALLBACK_TO_BASELINE"
    fallback_triggered: bool
    final_weights: Dict[str, float]
    violations: List[str]
    adjustments: List[str]
    checks_passed: int
    checks_total: int = 10

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_ai_proposal(
    proposal: Optional[AIDecisionProposal],
    baseline_weights: Dict[str, float],
    allowed_universe: Iterable[str],
    sector_map: Optional[Dict[str, str]] = None,
    etf_set: Optional[Iterable[str]] = None,
    vix_level: Optional[float] = None,
    spy_day_change_pct: Optional[float] = None,
    crisis_overall_level: str = "ok",
    earnings_days_map: Optional[Dict[str, int]] = None,
    insider_form4_map: Optional[Dict[str, Dict[str, Any]]] = None,
    config: Optional[RiskEnvelopeConfig] = None,
) -> EnvelopeVerdict:
    """Apply all 10 deterministic compliance rules to an AI proposal. Never raises on bad LLM input."""
    cfg = config or RiskEnvelopeConfig()
    sec_map = {str(k).upper(): str(v) for k, v in (sector_map or {}).items()}
    etfs = set(DEFENSIVE_ETF_SET) | {str(t).upper() for t in (etf_set or ())}
    allowed = {str(t).upper() for t in allowed_universe} | set(baseline_weights.keys()) | DEFENSIVE_ETF_SET
    base_clean = {
        str(k).upper(): round(float(v), 4)
        for k, v in (baseline_weights or {}).items()
        if isinstance(v, (int, float)) and math.isfinite(float(v)) and float(v) > 1e-6
    }
    if not base_clean:
        base_clean = {SAFE_HARBOR_TICKER: cfg.max_total_weight}

    violations: List[str] = []
    adjustments: List[str] = []
    failed_checks: Set[int] = set()

    def _fallback(reason: str, check_idx: int) -> EnvelopeVerdict:
        violations.append(reason)
        failed_checks.add(check_idx)
        return EnvelopeVerdict(
            approved=False,
            status="FALLBACK_TO_BASELINE",
            fallback_triggered=True,
            final_weights=dict(base_clean),
            violations=violations,
            adjustments=["Auto-reverted to frozen X16_THERM baseline weights for capital safety"],
            checks_passed=max(0, 10 - len(failed_checks)),
            checks_total=10,
        )

    # Rule 1: Schema & finite-number integrity
    if proposal is None or not isinstance(proposal.target_weights, dict) or not proposal.target_weights:
        return _fallback("R1_SCHEMA_INVALID: empty or malformed proposal target_weights", 1)
    if not str(proposal.thesis or "").strip() or not str(proposal.invalidation or "").strip():
        return _fallback("R1_SCHEMA_MISSING_RATIONALE: thesis and invalidation fields are mandatory", 1)
    try:
        conf = float(proposal.confidence)
        if not math.isfinite(conf) or not (0.0 <= conf <= 1.0):
            return _fallback(f"R1_CONFIDENCE_INVALID: {proposal.confidence!r}", 1)
    except Exception:
        return _fallback(f"R1_CONFIDENCE_PARSE_ERR: {proposal.confidence!r}", 1)

    # Rule 10 (pre-check): Confidence floor
    if conf < cfg.min_confidence:
        return _fallback(f"R10_LOW_CONFIDENCE: {conf:.2f} < min {cfg.min_confidence:.2f}", 10)

    # Rule 2 & Rule 3a: Whitelist, no leveraged/inverse ETFs, no negative weights (no shorting)
    clean_w: Dict[str, float] = {}
    for raw_tk, raw_w in proposal.target_weights.items():
        tk = str(raw_tk or "").strip().upper()
        try:
            w = float(raw_w)
        except Exception:
            return _fallback(f"R1_NON_NUMERIC_WEIGHT: {tk}={raw_w!r}", 1)
        if not math.isfinite(w):
            return _fallback(f"R1_NON_FINITE_WEIGHT: {tk}={w}", 1)
        if w < -1e-9:
            return _fallback(f"R3_SHORT_FORBIDDEN: negative weight {tk}={w:.4f} violates 1.0x long-only", 3)
        if w <= 1e-6:
            continue
        if tk in FORBIDDEN_LEVERAGED_INVERSE_ETFS:
            return _fallback(f"R2_LEVERAGED_ETF_FORBIDDEN: {tk} is banned", 2)
        if tk not in allowed:
            return _fallback(f"R2_HALLUCINATED_TICKER: {tk} not in approved PIT universe", 2)
        clean_w[tk] = clean_w.get(tk, 0.0) + w

    if not clean_w:
        return _fallback("R1_ZERO_WEIGHTS: all proposed weights <= 0", 1)

    # Rule 7: Macro shock freeze (VIX >= 35 or SPY <= -3% -> block any NEW / increased non-defensive exposure)
    macro_freeze = (
        (vix_level is not None and math.isfinite(vix_level) and vix_level >= cfg.vix_freeze_threshold)
        or (spy_day_change_pct is not None and math.isfinite(spy_day_change_pct) and spy_day_change_pct <= cfg.spy_crash_freeze_pct)
    )
    if macro_freeze:
        for tk in list(clean_w.keys()):
            if tk in DEFENSIVE_ETF_SET:
                continue
            bw = base_clean.get(tk, 0.0)
            if clean_w[tk] > bw + 1e-4:
                diff = clean_w[tk] - bw
                clean_w[tk] = bw
                if clean_w[tk] <= 1e-6:
                    del clean_w[tk]
                clean_w[SAFE_HARBOR_TICKER] = clean_w.get(SAFE_HARBOR_TICKER, 0.0) + diff
                failed_checks.add(7)
                violations.append(f"R7_MACRO_SHOCK_BUY_BLOCKED: blocked +{diff*100:.1f}% risk add in {tk} -> routed to SHY")
                adjustments.append(f"Clamped {tk} back to baseline {bw*100:.1f}% under macro shock")

    # Rule 8: Earnings minefield guard (block NEW individual stock entries within 0..3 days of earnings)
    e_map = {str(k).upper(): int(v) for k, v in (earnings_days_map or {}).items() if v is not None}
    for tk in list(clean_w.keys()):
        if tk in etfs:
            continue
        bw = base_clean.get(tk, 0.0)
        du = e_map.get(tk)
        if clean_w[tk] > bw + 1e-4 and du is not None and 0 <= du <= cfg.earnings_block_days:
            diff = clean_w[tk] - bw
            clean_w[tk] = bw
            if clean_w[tk] <= 1e-6:
                del clean_w[tk]
            clean_w[SAFE_HARBOR_TICKER] = clean_w.get(SAFE_HARBOR_TICKER, 0.0) + diff
            failed_checks.add(8)
            violations.append(f"R8_EARNINGS_MINEFIELD: blocked new entry in {tk} (earnings in T-{du}d) -> routed to SHY")
            adjustments.append(f"Deferred {tk} entry until post-earnings")

    # Rule 9: Heavy SEC Form 4 insider dump guard (block NEW stock entries with >$10M net sell & 0 buys)
    f4_map = {str(k).upper(): v for k, v in (insider_form4_map or {}).items() if isinstance(v, dict)}
    for tk in list(clean_w.keys()):
        if tk in etfs:
            continue
        bw = base_clean.get(tk, 0.0)
        f4 = f4_map.get(tk)
        if clean_w[tk] > bw + 1e-4 and f4:
            buy_cnt = int(f4.get("buy_cnt") or 0)
            sell_usd = float(f4.get("sell_usd") or 0.0)
            buy_usd = float(f4.get("buy_usd") or 0.0)
            if buy_cnt == 0 and (sell_usd - buy_usd) >= cfg.insider_dump_block_usd:
                diff = clean_w[tk] - bw
                clean_w[tk] = bw
                if clean_w[tk] <= 1e-6:
                    del clean_w[tk]
                clean_w[SAFE_HARBOR_TICKER] = clean_w.get(SAFE_HARBOR_TICKER, 0.0) + diff
                failed_checks.add(9)
                violations.append(
                    f"R9_INSIDER_DUMP_GUARD: blocked new entry in {tk} (Form 4 sell ${sell_usd/1e6:.1f}M, 0 buys)"
                )
                adjustments.append(f"Blocked {tk} due to heavy Form 4 insider selling -> routed to SHY")

    # Rule 4: Single-stock cap (<= 10%)
    for tk in list(clean_w.keys()):
        if tk in etfs:
            continue
        if clean_w[tk] > cfg.max_single_stock_weight + 1e-6:
            excess = clean_w[tk] - cfg.max_single_stock_weight
            clean_w[tk] = cfg.max_single_stock_weight
            clean_w[SAFE_HARBOR_TICKER] = clean_w.get(SAFE_HARBOR_TICKER, 0.0) + excess
            failed_checks.add(4)
            violations.append(f"R4_SINGLE_STOCK_CAP: {tk} clamped to {cfg.max_single_stock_weight*100:.0f}%")
            adjustments.append(f"Routed {excess*100:.1f}% excess from {tk} to SHY")

    # Rule 5: Single-sector cap (<= 25% across stocks)
    sec_sums: Dict[str, float] = {}
    for tk, w in clean_w.items():
        if tk not in etfs:
            s = sec_map.get(tk, "Unknown")
            sec_sums[s] = sec_sums.get(s, 0.0) + w
    for sec, sw in sec_sums.items():
        if sw > cfg.max_sector_weight + 1e-6:
            scale = cfg.max_sector_weight / sw
            excess = sw - cfg.max_sector_weight
            for tk in list(clean_w.keys()):
                if tk not in etfs and sec_map.get(tk, "Unknown") == sec:
                    clean_w[tk] *= scale
            clean_w[SAFE_HARBOR_TICKER] = clean_w.get(SAFE_HARBOR_TICKER, 0.0) + excess
            failed_checks.add(5)
            violations.append(f"R5_SECTOR_CAP: sector {sec} clamped from {sw*100:.1f}% to {cfg.max_sector_weight*100:.0f}%")
            adjustments.append(f"Pro-rata scaled sector {sec} and routed {excess*100:.1f}% to SHY")

    # Rule 3b: Total exposure <= 98% (1.0x zero leverage)
    tot = sum(clean_w.values())
    if tot > cfg.max_total_weight + 1e-4:
        scale = cfg.max_total_weight / tot
        clean_w = {k: v * scale for k, v in clean_w.items()}
        failed_checks.add(3)
        violations.append(f"R3_LEVERAGE_CAP: total weight {tot*100:.1f}% scaled down to {cfg.max_total_weight*100:.0f}%")
        adjustments.append(f"Scaled portfolio by {scale:.4f} to enforce 1.0x zero leverage")

    # Rule 6: Daily one-way turnover cap (<= 40% in non-crisis regimes)
    all_tks = set(clean_w.keys()) | set(base_clean.keys())
    one_way_to = 0.5 * sum(abs(clean_w.get(t, 0.0) - base_clean.get(t, 0.0)) for t in all_tks)
    if crisis_overall_level != "danger" and one_way_to > cfg.max_daily_turnover + 1e-4:
        alpha = cfg.max_daily_turnover / one_way_to
        blended: Dict[str, float] = {}
        for t in all_tks:
            bw = base_clean.get(t, 0.0)
            pw = clean_w.get(t, 0.0)
            nv = bw + alpha * (pw - bw)
            if nv > 1e-4:
                blended[t] = nv
        clean_w = blended
        failed_checks.add(6)
        violations.append(f"R6_TURNOVER_CAP: one-way turnover {one_way_to*100:.1f}% blended down to {cfg.max_daily_turnover*100:.0f}%")
        adjustments.append(f"Damped rebalance step (alpha={alpha:.2f}) to curb trading churn")

    final_w = {k: round(v, 4) for k, v in sorted(clean_w.items(), key=lambda x: -x[1]) if v > 1e-4}
    status = "CLAMPED_APPROVED" if violations else "APPROVED"
    return EnvelopeVerdict(
        approved=True,
        status=status,
        fallback_triggered=False,
        final_weights=final_w,
        violations=violations,
        adjustments=adjustments,
        checks_passed=max(0, 10 - len(failed_checks)),
        checks_total=10,
    )
