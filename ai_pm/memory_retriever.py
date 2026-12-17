#!/usr/bin/env python3
"""Episodic Memory Retriever for AI-PM Self-Reflection (Strictly PIT / Read-Only).

Extracts concise win/loss attribution lessons from `dashboard/data/ai_decision_journal.jsonl`
so future AI sessions learn from realized 5d/20d alpha (e.g., which vetoes saved drawdowns vs
which premature trims gave up upside) without ever overfitting or mutating X16_THERM.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JOURNAL = ROOT / "dashboard" / "data" / "ai_decision_journal.jsonl"


def build_episodic_memory(
    journal_path: Path = DEFAULT_JOURNAL,
    max_lessons: int = 8,
) -> Dict[str, Any]:
    records: List[Dict[str, Any]] = []
    if journal_path.exists():
        for ln in journal_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                records.append(json.loads(ln))
            except Exception:
                continue

    scored: List[Dict[str, Any]] = []
    for r in records:
        outc = r.get("outcomes") or {}
        a20 = outc.get("alpha_20d_pct")
        a5 = outc.get("alpha_5d_pct")
        metric = a20 if a20 is not None else a5
        horizon = "20d" if a20 is not None else ("5d" if a5 is not None else None)
        if metric is None:
            continue
        scored.append({
            "asof_date": r.get("asof_date"),
            "mode": r.get("mode"),
            "deviation_pct": r.get("deviation_vs_x16_pct"),
            "vetoed_tickers": r.get("vetoed_tickers") or [],
            "thesis": str(r.get("thesis") or "")[:140],
            "horizon": horizon,
            "alpha_pct": round(float(metric), 3),
            "outcome_tag": "WIN_ALPHA" if float(metric) > 0.1 else ("LOSS_DRAG" if float(metric) < -0.1 else "NEUTRAL"),
        })

    wins = sorted([x for x in scored if x["outcome_tag"] == "WIN_ALPHA"], key=lambda x: -x["alpha_pct"])
    losses = sorted([x for x in scored if x["outcome_tag"] == "LOSS_DRAG"], key=lambda x: x["alpha_pct"])

    top_lessons = (wins[: max_lessons // 2] + losses[: max_lessons // 2])
    if not top_lessons:
        # Include most recent pending observations cleanly
        top_lessons = [
            {
                "asof_date": r.get("asof_date"),
                "mode": r.get("mode"),
                "deviation_pct": r.get("deviation_vs_x16_pct"),
                "thesis": str(r.get("thesis") or "")[:140],
                "horizon": "pending",
                "alpha_pct": None,
                "outcome_tag": "PENDING_OUTCOME",
            }
            for r in records[-min(3, len(records)):][::-1]
        ]

    mean_alpha = round(sum(x["alpha_pct"] for x in scored) / len(scored), 3) if scored else None
    win_rate = round(100.0 * len(wins) / max(len(wins) + len(losses), 1), 1) if (wins or losses) else None

    return {
        "schema": "ai_episodic_memory.v1",
        "total_journal_entries": len(records),
        "realized_entries": len(scored),
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate_pct": win_rate,
        "mean_realized_alpha_pct": mean_alpha,
        "lessons": top_lessons,
    }
