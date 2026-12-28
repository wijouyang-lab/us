#!/usr/bin/env python3
"""Unified Daily AI-PM Desk Orchestrator (Strictly Isolated Shadow Desk — NEVER Mutates X16_THERM).

Single-command end-to-end pipeline connecting ALL Phase 6-8 modules with zero fragmentation:
  1. Context Packet Builder (12 telemetry feeds + Prompt-Injection Firewall + Episodic Win/Loss Memory)
  2. 4-Role Multi-Agent Investment Committee Debate (Bull vs Bear vs Macro -> CIO)
  3. Optional Live Multi-Provider LLM Router & Dual-Model Consensus Gate (Gemini/Claude/DeepSeek/OpenAI/Ollama)
  4. 10-Rule Unbypassable Deterministic Risk Envelope
  5. Human-in-the-Loop Approval Gate (enqueues timed ticket if deviation >= 5% or ticker veto)
  6. Append-Only Decision Audit Journal + 5d/20d Realized Alpha Backfill + ai_shadow_pm.json
  7. Independent $50,000 Integer-Share 15 bps Shadow NAV Ledger (ai_shadow_ledger.json)
  8. Proactive Risk & AI Proposal Alert Monitor (deduplicated $0 mobile push)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_pm.approval_gate import QUEUE_PATH, enqueue_if_material
from ai_pm.committee import enrich_committee_with_llm, run_committee_debate
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.llm_router import ModelEndpoint, call_model_endpoint, evaluate_dual_model_consensus
from ai_pm.risk_envelope import AIDecisionProposal, RiskEnvelopeConfig
from ai_pm.shadow_ledger import LEDGER_JSON, update_ai_shadow_ledger
from ai_pm.shadow_pm import JOURNAL_PATH, PRICE_CSV, SHADOW_JSON, run_ai_shadow_cycle
from scripts.risk_alert_monitor import OUT_JSON as ALERTS_JSON, STATE_JSON as ALERT_STATE_JSON, evaluate_proactive_alerts


def _build_endpoint_from_env(prefix: str) -> Optional[ModelEndpoint]:
    prov = os.environ.get(f"{prefix}_PROVIDER", "").strip().lower()
    model = os.environ.get(f"{prefix}_MODEL", "").strip()
    api_key = os.environ.get(f"{prefix}_API_KEY", "").strip()
    base_url = os.environ.get(f"{prefix}_BASE_URL", "").strip()
    if prov and model and (prov == "ollama" or api_key):
        return ModelEndpoint(provider=prov, model=model, api_key=api_key, base_url=base_url)

    # Seamless priority fallback: prefer Gemini -> Claude -> ClawSocket -> DeepSeek
    if prefix == "AI_PM":
        gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if gem_key:
            return ModelEndpoint(
                provider="gemini",
                model=os.environ.get("GEMINI_MODEL", "gemini-2.5-pro").strip() or "gemini-2.5-pro",
                api_key=gem_key,
                timeout_sec=35,
            )
        ant_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if ant_key:
            return ModelEndpoint(
                provider="anthropic",
                model=os.environ.get("ANTHROPIC_MODEL", "claude-3-7-sonnet-latest").strip() or "claude-3-7-sonnet-latest",
                api_key=ant_key,
                timeout_sec=35,
            )
        cs_key = os.environ.get("CLAWSOCKET_API_KEY", "").strip()
        cs_url = os.environ.get("CLAWSOCKET_BASE_URL", "").strip()
        if cs_key and cs_url:
            cs_model = (
                os.environ.get("GPT_MODEL", "").strip()
                or os.environ.get("CLAWSOCKET_LIVE_MODEL", "").strip()
                or "deepseek-flash"
            )
            return ModelEndpoint(
                provider="openai_compatible",
                model=cs_model,
                api_key=cs_key,
                base_url=cs_url,
                timeout_sec=35,
            )
        ds_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if ds_key:
            return ModelEndpoint(
                provider="openai_compatible",
                model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat",
                api_key=ds_key,
                base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").strip(),
                timeout_sec=35,
            )
    elif prefix == "AI_PM_SECONDARY":
        # Auto-pair a distinct second brain for Dual-Model Consensus if both keys exist!
        gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
        ant_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        ds_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if gem_key and ant_key:
            return ModelEndpoint(
                provider="anthropic",
                model=os.environ.get("ANTHROPIC_MODEL", "claude-3-7-sonnet-latest").strip() or "claude-3-7-sonnet-latest",
                api_key=ant_key,
                timeout_sec=35,
            )
        if (gem_key or ant_key) and ds_key:
            return ModelEndpoint(
                provider="openai_compatible",
                model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat",
                api_key=ds_key,
                base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").strip(),
                timeout_sec=35,
            )
    return None


def run_daily_ai_desk(
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    use_live_llm: bool = False,
    dispatch_alerts: bool = False,
    primary_endpoint: Optional[ModelEndpoint] = None,
    secondary_endpoint: Optional[ModelEndpoint] = None,
    urlopen_fn: Optional[Callable[..., Any]] = None,
    config: Optional[RiskEnvelopeConfig] = None,
) -> Dict[str, Any]:
    """Run one complete, fault-tolerant, physically isolated daily AI Shadow Desk cycle."""
    pkt_path = data_dir / "ai_context_packet.json"
    comm_path = data_dir / "ai_committee_latest.json"
    journal_path = data_dir / "ai_decision_journal.jsonl"
    shadow_path = data_dir / "ai_shadow_pm.json"
    ledger_path = data_dir / "ai_shadow_ledger.json"
    queue_path = data_dir / "ai_approval_queue.json"
    alerts_path = data_dir / "risk_alerts.json"
    alert_state_path = data_dir / "risk_alert_state.json"
    budget_path = data_dir / "ai_llm_budget.json"

    # 0. Emergency Halt Red Button check (if halted -> ZERO LLM calls, force 100% frozen X16_THERM!)
    from scripts.emergency_halt import get_ai_halt_state
    halt_state = get_ai_halt_state(halt_path=data_dir / "ai_emergency_halt.json")

    # 1. Build sanitized + memory-enriched AI Context Packet
    pkt = build_ai_context_packet(data_dir=data_dir, out_path=pkt_path)
    asof = str(pkt.get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {"SHY": 0.98}

    if halt_state.get("halted"):
        chosen_prop = AIDecisionProposal(
            asof_date=asof,
            mode="baseline_hold",
            target_weights=dict(base_w),
            confidence=1.0,
            thesis=f"🚨 AI 紧急断电锁已开启（{halt_state.get('reason')}）：强制 100% 锁定回冻结主策略 X16_THERM。",
            invalidation="人工执行 scripts/emergency_halt.py --resume-ai 后恢复影子演练。",
            model_id="emergency_halt_lock_x16",
        )
        consensus_info: Optional[Dict[str, Any]] = None
    else:
        # 2. Run 4-role Multi-Agent Committee Debate (+ live DeepSeek/LLM deep enrichment when enabled)
        p_ep = primary_endpoint or (_build_endpoint_from_env("AI_PM") if use_live_llm else None)
        s_ep = secondary_endpoint or (_build_endpoint_from_env("AI_PM_SECONDARY") if use_live_llm else None)
        committee_res = run_committee_debate(packet=pkt, config=config)
        if p_ep is not None:
            committee_res = enrich_committee_with_llm(
                committee_res=committee_res,
                packet=pkt,
                endpoint=p_ep,
                budget_path=budget_path,
                urlopen_fn=urlopen_fn,
            )
        comm_path.write_text(json.dumps(committee_res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cio_raw = committee_res["cio_proposal"]
        chosen_prop = AIDecisionProposal(
            asof_date=cio_raw["asof_date"],
            mode=cio_raw["mode"],
            target_weights=dict(cio_raw["target_weights"]),
            confidence=float(cio_raw["confidence"]),
            thesis=str(cio_raw["thesis"]),
            invalidation=str(cio_raw["invalidation"]),
            vetoed_tickers=list(cio_raw.get("vetoed_tickers") or []),
            cited_evidence=list(cio_raw.get("cited_evidence") or []),
            model_id=str(cio_raw.get("model_id") or "committee_4role_deterministic_v1"),
        )

        # 3. Optional Live LLM / Dual-Model Consensus Override (only when explicitly configured)
        consensus_info = None

        if p_ep is not None:
            call_kw: Dict[str, Any] = {"budget_path": budget_path}
            if urlopen_fn is not None:
                call_kw["urlopen_fn"] = urlopen_fn
            p_prop = call_model_endpoint(p_ep, pkt, **call_kw)
            if s_ep is not None:
                s_prop = call_model_endpoint(s_ep, pkt, **call_kw)
                cons = evaluate_dual_model_consensus(p_prop, s_prop, base_w, asof)
                consensus_info = cons.to_dict()
                chosen_prop = cons.merged_proposal
            elif p_prop is not None:
                chosen_prop = p_prop

    # 4. Run Isolated Shadow PM (10-Rule Risk Envelope + Journal Upsert + 5d/20d Backfill)
    shadow_snap = run_ai_shadow_cycle(
        packet=pkt,
        proposer_fn=lambda _p: chosen_prop,
        journal_path=journal_path,
        out_json=shadow_path,
        price_csv=price_csv,
        config=config,
    )
    if consensus_info is not None:
        shadow_snap["dual_model_consensus"] = consensus_info
        shadow_path.write_text(json.dumps(shadow_snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 5. Enqueue Human-in-the-Loop Approval Ticket if material deviation (>=5% or veto)
    ticket = enqueue_if_material(shadow_snap["latest_decision"], queue_path=queue_path)

    # 6. Update Independent $50K Integer-Share 15bps AI Shadow NAV Ledger
    ledger_snap = update_ai_shadow_ledger(
        shadow_pm_json=shadow_path,
        ledger_json=ledger_path,
        price_csv=price_csv,
    )

    # 7. Run Proactive Risk & AI Proposal Alert Monitor
    alert_snap = evaluate_proactive_alerts(
        data_dir=data_dir,
        price_csv=price_csv,
        out_json=alerts_path,
        state_json=alert_state_path,
        dispatch=dispatch_alerts,
    )

    # 8. Update Multi-Model AI Shadow Arena + Self-Evolving AI_CIO_DYNAMIC + Live Euler Risk & Daily Brief
    try:
        from ai_pm.evolving_cio import run_evolving_ai_cio_cycle
        run_evolving_ai_cio_cycle(
            data_dir=data_dir,
            price_csv=price_csv,
            packet=pkt,
            playbook_path=data_dir / "ai_playbook_memory.json",
            out_json=data_dir / "ai_cio_dynamic.json",
            endpoint=None if halt_state.get("halted") else (primary_endpoint or (_build_endpoint_from_env("AI_PM") if use_live_llm else None)),
            urlopen_fn=urlopen_fn,
            config=config,
        )
    except Exception:
        pass
    try:
        from ai_pm.model_arena import run_model_arena_cycle
        run_model_arena_cycle(data_dir=data_dir, price_csv=price_csv, arena_json=data_dir / "ai_model_arena.json", use_env_llms=use_live_llm)
    except Exception:
        pass
    try:
        from ai_pm.daily_brief_md import DAILY_BRIEF_MD, build_live_risk_and_daily_brief
        brief_target = DAILY_BRIEF_MD if data_dir.resolve() == DATA_DIR.resolve() else (data_dir / "LATEST_AI_DAILY_BRIEF.md")
        build_live_risk_and_daily_brief(data_dir=data_dir, risk_out=data_dir / "portfolio_risk_live.json", brief_out=brief_target)
    except Exception:
        pass

    return {
        "schema": "ai_daily_desk_summary.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "model_id": shadow_snap["latest_decision"]["model_id"],
        "verdict_status": shadow_snap["latest_decision"]["verdict"]["status"],
        "checks_passed": shadow_snap["latest_decision"]["verdict"]["checks_passed"],
        "deviation_vs_x16_pct": shadow_snap["latest_decision"]["deviation_vs_x16_pct"],
        "approval_ticket_id": ticket["ticket_id"] if ticket else None,
        "shadow_equity": ledger_snap.get("equity"),
        "alert_count": alert_snap.get("alert_count", 0),
        "dual_consensus_used": consensus_info is not None,
    }


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run unified daily isolated AI-PM Shadow Desk")
    ap.add_argument("--use-live-llm", action="store_true", help="Use configured AI_PM_PROVIDER/API_KEY (+ optional dual consensus)")
    ap.add_argument("--dispatch-alerts", action="store_true", help="Dispatch deduplicated mobile alerts if configured")
    args = ap.parse_args(argv)
    res = run_daily_ai_desk(use_live_llm=bool(args.use_live_llm), dispatch_alerts=bool(args.dispatch_alerts))
    print(
        f"[OK] Daily AI Desk ({res['model_id']}) asof={res['asof_date']} "
        f"verdict={res['verdict_status']} ({res['checks_passed']}/10) "
        f"shadow_eq=${res['shadow_equity']} ticket={res['approval_ticket_id']} alerts={res['alert_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
