#!/usr/bin/env python3
"""AI Confidence Calibration & Behavioral Bias Auditor (MCP Tool #14).

Detects hidden LLM trading failure modes from `dashboard/data/ai_decision_journal.jsonl`:
  1. Brier Calibration Score & Overconfidence Gap (mean stated confidence vs realized alpha win rate).
  2. Directional / Chronic Bear Bias (share of deviations reducing equity/risk vs increasing).
  3. Churn / Turnover Drag (estimated cumulative friction drag in bps from AI deviations).
  4. Automated Meta-Governance Recommendation (tighten min_confidence floor if miscalibrated over >=15 trades).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JOURNAL = ROOT / "dashboard" / "data" / "ai_decision_journal.jsonl"
ONE_WAY_FRICTION_BPS = 15.0


def audit_ai_calibration(journal_path: Path = DEFAULT_JOURNAL) -> Dict[str, Any]:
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

    dev_records = [r for r in records if float(r.get("deviation_vs_x16_pct") or 0.0) >= 1.0]
    realized = []
    brier_terms: List[float] = []
    confs: List[float] = []
    bear_tilts = 0
    bull_tilts = 0
    est_churn_bps = 0.0

    for r in dev_records:
        dev_pct = float(r.get("deviation_vs_x16_pct") or 0.0)
        est_churn_bps += (dev_pct / 100.0) * (2.0 * ONE_WAY_FRICTION_BPS)
        bw = r.get("baseline_weights") or {}
        fw = r.get("final_weights") or {}
        if float(fw.get("SHY", 0.0)) > float(bw.get("SHY", 0.0)) + 1e-4:
            bear_tilts += 1
        elif float(fw.get("SHY", 0.0)) < float(bw.get("SHY", 0.0)) - 1e-4:
            bull_tilts += 1

        outc = r.get("outcomes") or {}
        alpha = outc.get("alpha_20d_pct") if outc.get("alpha_20d_pct") is not None else outc.get("alpha_5d_pct")
        if alpha is not None:
            c = max(0.0, min(1.0, float(r.get("confidence") or 0.5)))
            y = 1.0 if float(alpha) > 0.0 else 0.0
            brier_terms.append((c - y) ** 2)
            confs.append(c)
            realized.append({"alpha_pct": float(alpha), "confidence": c, "win": bool(y > 0.5)})

    n_real = len(realized)
    mean_conf = round(sum(confs) / n_real, 3) if n_real else None
    win_rate = round(sum(1 for x in realized if x["win"]) / n_real, 3) if n_real else None
    brier = round(sum(brier_terms) / n_real, 4) if n_real else None
    overconf_gap = round((mean_conf - win_rate), 3) if (mean_conf is not None and win_rate is not None) else None

    # Meta-governance action
    if n_real < 15:
        gov_status = "OBSERVING_INSUFFICIENT_SAMPLE"
        rec_min_conf = 0.55
        advice = f"已实现偏离样本仅 {n_real}/15 笔，继续保持冻结 X16_THERM 并观察影子归因。"
    elif win_rate is not None and win_rate < 0.45:
        gov_status = "THROTTLE_RECOMMENDED"
        rec_min_conf = 0.75
        advice = f"AI 偏离胜率偏低 ({win_rate*100:.1f}% < 45%)，建议将硬风控最低置信度从 0.55 上调至 0.75 或暂停非排雷偏离。"
    elif overconf_gap is not None and overconf_gap > 0.20:
        gov_status = "OVERCONFIDENT_CALIBRATE"
        rec_min_conf = 0.70
        advice = f"AI 存在明显过度自信（平均置信度 {mean_conf*100:.1f}% vs 实际胜率 {win_rate*100:.1f}%），建议收紧置信度门槛至 0.70。"
    else:
        gov_status = "WELL_CALIBRATED"
        rec_min_conf = 0.55
        advice = f"AI 置信度校准健康（Brier={brier}，胜率={win_rate*100:.1f}%），可按晋升梯队继续积累满 60 天。"

    return {
        "schema": "ai_calibration_audit.v1",
        "total_sessions": len(records),
        "deviation_sessions": len(dev_records),
        "realized_deviation_samples": n_real,
        "mean_stated_confidence": mean_conf,
        "realized_win_rate": win_rate,
        "overconfidence_gap": overconf_gap,
        "brier_score": brier,
        "bear_tilt_count": bear_tilts,
        "bull_tilt_count": bull_tilts,
        "est_cumulative_churn_bps": round(est_churn_bps, 2),
        "governance_status": gov_status,
        "recommended_min_confidence": rec_min_conf,
        "advice_zh": advice,
    }
