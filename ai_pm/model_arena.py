#!/usr/bin/env python3
"""Multi-Model AI Shadow Arena (Independent $50,000 Compounding Contestants + Leaderboard).

Runs multiple AI models side-by-side on the exact same sanitized `ai_context_packet.json` every day:
  - Always benchmarks 3 built-in contestants:
      1. X16_THERM_BASELINE  (Frozen mathematical anchor)
      2. COMMITTEE_4ROLE     (4-Role Bull/Bear/Macro -> CIO debate)
      3. SEMANTIC_VETO_PM    ($0 Event/Crisis veto overlay)
  - Automatically adds any configured live LLM contestants (AI_PM_* / AI_PM_SECONDARY_*) or custom ones.
  - Every contestant goes through the 10-rule Risk Envelope, integer-share sizing & 15 bps one-way friction.
  - Persists `dashboard/data/ai_model_arena.json` with transparent net return, compliance rate & ranking.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.committee import run_committee_debate
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.llm_router import ModelEndpoint, call_model_endpoint
from ai_pm.risk_envelope import AIDecisionProposal, DEFENSIVE_ETF_SET, evaluate_ai_proposal
from ai_pm.shadow_pm import PRICE_CSV, deterministic_semantic_pm

ARENA_JSON = DATA_DIR / "ai_model_arena.json"
INITIAL_CAP = 50000.0
FRICTION = 0.0015
DEADBAND = 0.02


def _latest_px(price_csv: Path) -> Dict[str, float]:
    if not price_csv.exists():
        return {}
    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    return df.dropna().sort_values("Date").groupby("Ticker")["Close"].last().to_dict()


def _step_book(
    book: Dict[str, Any],
    asof: str,
    target_w: Dict[str, float],
    px_map: Dict[str, float],
    checks_passed: int,
    fallback: bool,
) -> Dict[str, Any]:
    cash = float(book.get("cash", INITIAL_CAP))
    pos: Dict[str, Dict[str, Any]] = dict(book.get("positions") or {})
    hist: List[Dict[str, Any]] = list(book.get("nav_history") or [])
    last_asof = str(book.get("last_asof_date") or "")

    mv = 0.0
    for tk, p in pos.items():
        px = float(px_map.get(tk) or p.get("last_price") or 0.0)
        p["last_price"] = round(px, 4)
        p["market_value"] = round(int(p["shares"]) * px, 2)
        mv += p["market_value"]
    eq = cash + mv

    if target_w and asof != last_asof:
        for tk in list(pos.keys()):
            px = float(px_map.get(tk) or pos[tk].get("last_price") or 0.0)
            if px <= 0:
                continue
            cw = (int(pos[tk]["shares"]) * px) / max(eq, 1.0)
            tw = target_w.get(tk, 0.0)
            if tw <= 1e-4:
                cash += int(pos[tk]["shares"]) * px * (1.0 - FRICTION)
                del pos[tk]
            elif (cw - tw) >= DEADBAND:
                tq = min(int(pos[tk]["shares"]), int(math.floor(((cw - tw) * eq) / px)))
                if tq >= 1:
                    cash += tq * px * (1.0 - FRICTION)
                    pos[tk]["shares"] = int(pos[tk]["shares"]) - tq
        for tk, tw in sorted(target_w.items(), key=lambda x: -x[1]):
            px = float(px_map.get(tk) or 0.0)
            if px <= 0:
                continue
            cq = int((pos.get(tk) or {}).get("shares", 0))
            cw = (cq * px) / max(eq, 1.0)
            if (tw - cw) < DEADBAND and cq > 0:
                continue
            b_usd = min(max(0.0, (tw - cw) * eq), cash / (1.0 + FRICTION))
            bq = int(math.floor(b_usd / px))
            if bq >= 1:
                cost = bq * px * (1.0 + FRICTION)
                if cost <= cash + 1e-6:
                    cash -= cost
                    pos[tk] = {"shares": cq + bq, "last_price": round(px, 4), "market_value": round((cq + bq) * px, 2)}

    mv2 = 0.0
    for tk, p in pos.items():
        px = float(px_map.get(tk) or p.get("last_price") or 0.0)
        p["last_price"] = round(px, 4)
        p["market_value"] = round(int(p["shares"]) * px, 2)
        mv2 += p["market_value"]
    final_eq = round(cash + mv2, 2)
    ret_pct = round((final_eq / INITIAL_CAP - 1.0) * 100.0, 2)

    hist = [h for h in hist if h.get("date") != asof]
    hist.append({"date": asof, "equity": final_eq, "return_pct": ret_pct})
    hist = sorted(hist, key=lambda h: str(h.get("date")))[-365:]

    runs = int(book.get("sessions_logged", 0)) + (1 if asof != last_asof else 0)
    full_pass = int(book.get("full_compliance_sessions", 0)) + (1 if (asof != last_asof and checks_passed == 10 and not fallback) else 0)
    return {
        "last_asof_date": asof,
        "equity": final_eq,
        "cash": round(cash, 2),
        "return_pct": ret_pct,
        "sessions_logged": max(1, runs),
        "full_compliance_sessions": full_pass,
        "compliance_rate_pct": round(100.0 * full_pass / max(1, runs), 1),
        "latest_checks_passed": checks_passed,
        "latest_fallback": fallback,
        "latest_weights": target_w,
        "positions": pos,
        "nav_history": hist,
    }


def run_model_arena_cycle(
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    arena_json: Path = ARENA_JSON,
    extra_contestants: Optional[Dict[str, Callable[[Dict[str, Any]], Optional[AIDecisionProposal]]]] = None,
    use_env_llms: bool = False,
) -> Dict[str, Any]:
    """Run one side-by-side daily cycle across all Arena contestants and update leaderboard."""
    pkt = build_ai_context_packet(data_dir=data_dir, out_path=None)
    asof = str(pkt.get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {"SHY": 0.98}
    px_map = _latest_px(price_csv)

    allowed = set(m.X11_ETF_SET) | set(base_w.keys()) | DEFENSIVE_ETF_SET | {
        str(c.get("ticker") or "").upper() for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    sec_map = {
        str(c.get("ticker") or "").upper(): str(c.get("sector") or "Unknown")
        for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    e_map = {str(e.get("ticker") or "").upper(): int(e.get("days_until", 99)) for e in ((pkt.get("catalysts_14d") or {}).get("earnings_minefield_14d") or [])}
    macro = pkt.get("macro_and_crisis") or {}

    # Build contestant roster
    roster: Dict[str, Callable[[Dict[str, Any]], Optional[AIDecisionProposal]]] = {
        "X16_THERM_BASELINE": lambda p: AIDecisionProposal(
            asof_date=asof, mode="baseline_hold", target_weights=dict(base_w), confidence=1.0,
            thesis="Frozen X16_THERM mathematical benchmark.", invalidation="Regime flip", model_id="X16_THERM",
        ),
        "COMMITTEE_4ROLE": lambda p: AIDecisionProposal(**run_committee_debate(p)["cio_proposal"]),
        "SEMANTIC_VETO_PM": deterministic_semantic_pm,
    }
    if use_env_llms:
        for prefix in ("AI_PM", "AI_PM_SECONDARY"):
            prov = os.environ.get(f"{prefix}_PROVIDER", "").strip().lower()
            mdl = os.environ.get(f"{prefix}_MODEL", "").strip()
            key = os.environ.get(f"{prefix}_API_KEY", "").strip()
            burl = os.environ.get(f"{prefix}_BASE_URL", "").strip()
            if prov and mdl and (prov == "ollama" or key):
                ep = ModelEndpoint(provider=prov, model=mdl, api_key=key, base_url=burl)
                cid = f"LLM_{prov.upper()}_{mdl}".replace(":", "_")[:32]
                roster[cid] = lambda p, _ep=ep: call_model_endpoint(_ep, p, budget_path=data_dir / "ai_llm_budget.json")
    if extra_contestants:
        roster.update(extra_contestants)

    prev = {}
    if arena_json.exists():
        try:
            prev = json.loads(arena_json.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    books: Dict[str, Dict[str, Any]] = dict(prev.get("books") or {})

    for cid, fn in roster.items():
        prop = None
        try:
            prop = fn(pkt)
        except Exception:
            prop = None
        verdict = evaluate_ai_proposal(
            proposal=prop,
            baseline_weights=base_w,
            allowed_universe=allowed,
            sector_map=sec_map,
            etf_set=m.X11_ETF_SET,
            crisis_overall_level=str(macro.get("crisis_overall_level") or "ok"),
            earnings_days_map=e_map,
            insider_form4_map=pkt.get("smart_money_form4") or {},
        )
        books[cid] = _step_book(
            books.get(cid, {}),
            asof=asof,
            target_w=verdict.final_weights,
            px_map=px_map,
            checks_passed=verdict.checks_passed,
            fallback=verdict.fallback_triggered,
        )

    leaderboard = [
        {
            "contestant_id": cid,
            "equity": b["equity"],
            "return_pct": b["return_pct"],
            "sessions_logged": b["sessions_logged"],
            "compliance_rate_pct": b["compliance_rate_pct"],
            "latest_checks_passed": b["latest_checks_passed"],
            "latest_weights": b["latest_weights"],
        }
        for cid, b in books.items()
    ]
    leaderboard.sort(key=lambda x: (-x["return_pct"], -x["compliance_rate_pct"], x["contestant_id"]))

    payload = {
        "schema": "ai_model_arena.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "initial_capital": INITIAL_CAP,
        "friction_bps_one_way": int(FRICTION * 10000),
        "contestant_count": len(leaderboard),
        "leaderboard": leaderboard,
        "books": books,
    }
    arena_json.parent.mkdir(parents=True, exist_ok=True)
    arena_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    res = run_model_arena_cycle(use_env_llms=True)
    top = res["leaderboard"][0] if res["leaderboard"] else {}
    print(f"[OK] Multi-Model AI Arena -> {ARENA_JSON} | contestants={res['contestant_count']} | leader={top.get('contestant_id')} (${top.get('equity')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
