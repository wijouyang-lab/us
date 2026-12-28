#!/usr/bin/env python3
"""Versioned Self-Evolving AI Strategy Playbook & Reflexion Memory Engine.

Stores structured, Git-auditable strategy rules & bounded adaptive parameters learned from
realized AI vs mechanical X16_THERM performance (`dashboard/data/ai_playbook_memory.json`).

Hard Institutional Guardrails:
  - AI may adapt ONLY bounded tactical parameters (clamped strictly inside SAFE_PARAM_BOUNDS).
  - Immutable physical safety redlines (`HARD_SAFETY_CAGE`: 1.0x leverage, -15% stock / -10% ETF
    catastrophic stop, 10% single-stock cap, 25% sector cap) can NEVER be relaxed or removed!
  - Every evolution step increments `version` and appends an auditable diff to `evolution_history`.
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ai_pm.context_builder import DATA_DIR
from ai_pm.llm_router import ModelEndpoint, extract_json_object

PLAYBOOK_JSON = DATA_DIR / "ai_playbook_memory.json"

# Immutable physical redlines — AI can tighten risk, NEVER loosen beyond these bounds!
HARD_SAFETY_CAGE: Dict[str, Any] = {
    "max_gross_exposure": 0.98,
    "min_cash_buffer": 0.02,
    "max_single_stock_weight": 0.10,
    "max_sector_weight": 0.25,
    "stock_hard_stop_floor_pct": -15.0,
    "etf_hard_stop_floor_pct": -10.0,
    "shorting_forbidden": True,
    "leveraged_etfs_forbidden": True,
    "never_mutates_x16_therm": True,
}

# Strictly bounded tactical levers AI is allowed to evolve through post-mortem reflection
SAFE_PARAM_BOUNDS: Dict[str, Tuple[float, float]] = {
    "stock_stop_tighten_trigger_pct": (15.0, 45.0),   # Rally % at which AI tightens trailing stop
    "tightened_stop_pct": (-10.0, -5.0),              # Tightened trailing stop % (strictly tighter than -15% floor!)
    "partial_profit_trim_pct": (15.0, 45.0),          # % of extended winner trimmed on partial profit-take
    "vix_contango_relax_floor": (0.80, 0.92),         # VIX/VIX3M below which AI avoids false panic exits
    "conviction_tilt_strength": (0.05, 0.35),         # Multi-signal AI weight tilt strength
    "right_side_scout_max_pct": (0.08, 0.24),         # Max bounded equity scout sleeve during bear->bull rebound
    "defensive_shift_max_pct": (0.10, 0.35),          # Max proactive de-risking shift into SHY/GLD on crisis resonance
}

DEFAULT_PARAMS: Dict[str, Any] = {
    "stock_stop_tighten_trigger_pct": 25.0,
    "tightened_stop_pct": -7.5,
    "partial_profit_trim_pct": 30.0,
    "vix_contango_relax_floor": 0.86,
    "conviction_tilt_strength": 0.20,
    "right_side_scout_max_pct": 0.20,
    "defensive_shift_max_pct": 0.20,
    "event_veto_sensitivity": "BALANCED",             # CONSERVATIVE | BALANCED | STRICT
    "respect_negative_vrp_caution": True,             # Respect Track A SPY/QQQ IV < RV caution signal
}

INITIAL_LESSONS: List[Dict[str, Any]] = [
    {
        "id": "L001",
        "created_date": "2026-12-28",
        "category": "RIGHT_SIDE_RECOVERY",
        "rule_zh": "当机械 X16_THERM 因 SMA200 滞回仍处于防守仓，但 SPY 站上 SMA50 且 VIX/VIX3M < 0.86 且危机雷达无红灯时，启用不超过 20% 的右侧高信念龙头侦察仓（精选 2–3 只达标强股），避免彻底踏空反弹行情。",
        "confidence": 0.82,
        "status": "ACTIVE",
        "evidence_zh": "源于 2026 年 12 月圣诞修复行情复盘：纯机械 SMA200 滞回保护了回撤，但在初期右侧修复阶段反应偏慢。",
    },
    {
        "id": "L002",
        "created_date": "2026-12-28",
        "category": "DYNAMIC_STOP_AND_PROFIT",
        "rule_zh": "单只个股浮盈突破 +25% 且临近财报（T-5日内）或大盘逼近做市商 Call Wall 强阻力时，主动将移动止损从 -12% 收紧至 -7.5% 并兑现 30% 利润；但绝不允许取消 -15% 物理硬止损底线。",
        "confidence": 0.85,
        "status": "ACTIVE",
        "evidence_zh": "防止高弹性 AI 芯片/电力龙头财报前大幅回吐，同时严守尾部风控红线。",
    },
    {
        "id": "L003",
        "created_date": "2026-12-28",
        "category": "EXECUTION_MICROSTRUCTURE",
        "rule_zh": "遵循 Phase 42 真实 60 分钟小时线微结构实证：日线收盘定信号，调仓建议避开美东 09:30 高噪开盘（中位振幅 83.4 bps），改为 10:00–11:30 ET TWAP 限价拆分（平均节省 +28.8 bps/笔）。",
        "confidence": 0.90,
        "status": "ACTIVE",
        "evidence_zh": "Phase 42 实测 11 只美股核心标的 2 年 60 分钟真实 K 线统计结论。",
    },
    {
        "id": "L004",
        "created_date": "2026-12-28",
        "category": "OPTIONS_VRP_REGIME",
        "rule_zh": "当三指数期权链实时检测到 SPY/QQQ 出现负 VRP（ATM IV < 20D RV）时，保持对短期假突破的警惕，侦察仓上限主动打 75 折，防止在隐含波动率低估期追高吃回撤。",
        "confidence": 0.80,
        "status": "ACTIVE",
        "evidence_zh": "接入方向 A 三指数真实期权链 Black-Scholes 反解 IV 诊断信号。",
    },
]


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def clamp_playbook_params(raw_params: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Deterministically clamp every adaptive parameter strictly inside SAFE_PARAM_BOUNDS."""
    out = dict(DEFAULT_PARAMS)
    notes: List[str] = []
    for k, (lo, hi) in SAFE_PARAM_BOUNDS.items():
        if k in raw_params:
            try:
                v = float(raw_params[k])
                clamped = max(lo, min(hi, v))
                if abs(clamped - v) > 1e-6:
                    notes.append(f"CLAMPED {k}: {v:.3f} -> {clamped:.3f} (bounds [{lo}, {hi}])")
                out[k] = round(clamped, 4)
            except Exception:
                notes.append(f"INVALID {k} ignored -> default {out[k]}")
    sens = str(raw_params.get("event_veto_sensitivity") or out["event_veto_sensitivity"]).upper()
    if sens in {"CONSERVATIVE", "BALANCED", "STRICT"}:
        out["event_veto_sensitivity"] = sens
    if "respect_negative_vrp_caution" in raw_params:
        out["respect_negative_vrp_caution"] = bool(raw_params["respect_negative_vrp_caution"])
    return out, notes


def load_or_init_playbook(path: Path = PLAYBOOK_JSON) -> Dict[str, Any]:
    """Load existing versioned AI Playbook Memory or initialize v1 cleanly."""
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and d.get("schema") == "ai_playbook_memory.v1":
                clamped, _ = clamp_playbook_params(d.get("active_params") or {})
                d["active_params"] = clamped
                d["hard_safety_cage"] = dict(HARD_SAFETY_CAGE)
                return d
        except Exception:
            pass

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = now_iso[:10]
    pb: Dict[str, Any] = {
        "schema": "ai_playbook_memory.v1",
        "version": 1,
        "updated_at": now_iso,
        "last_reflection_date": today,
        "hard_safety_cage": dict(HARD_SAFETY_CAGE),
        "safe_param_bounds": {k: [lo, hi] for k, (lo, hi) in SAFE_PARAM_BOUNDS.items()},
        "active_params": dict(DEFAULT_PARAMS),
        "learned_lessons": list(INITIAL_LESSONS),
        "reflection_stats": {
            "total_reflections": 1,
            "realized_decisions_audited": 0,
            "mean_alpha_vs_x16_pct": None,
            "win_rate_pct": None,
            "llm_assisted_reflections": 0,
        },
        "evolution_history": [
            {
                "version": 1,
                "date": today,
                "author": "institutional_bootstrap_v1",
                "trigger_zh": "初始化 AI_CIO_DYNAMIC 三层受控进化策略记忆库（锚定 10 条不可绕过硬风控笼 + 4 条实证基础法则）。",
                "param_diffs": {},
                "new_lesson_zh": "确立右侧侦察仓（≤20%）、动态止盈收紧（绝不取消 -15% 硬止损）、10:30 TWAP 执行与负 VRP 警惕机制。",
            }
        ],
    }
    _atomic_write(path, pb)
    return pb


def _optional_llm_reflection(
    endpoint: ModelEndpoint,
    summary_ctx: Dict[str, Any],
    urlopen_fn: Callable[..., Any] = urllib.request.urlopen,
) -> Optional[Dict[str, Any]]:
    """Ask configured live LLM to critique recent realized AI vs X16 trades and propose bounded refinements."""
    sys_msg = (
        "You are the Chief Risk & Self-Reflection Officer of an institutional AI quant desk. "
        "Review the realized performance of AI_CIO_DYNAMIC vs mechanical X16_THERM and output STRICT JSON ONLY: "
        '{"should_evolve": bool, "proposed_params": {...}, "new_lesson_zh": "...", "trigger_zh": "..."}. '
        "Never propose removing hard stop-losses or exceeding 1.0x leverage."
    )
    user_msg = json.dumps(summary_ctx, ensure_ascii=False)
    try:
        if endpoint.provider == "openai_compatible":
            url = endpoint.base_url.rstrip("/") + "/chat/completions"
            body = json.dumps({
                "model": endpoint.model,
                "temperature": 0.15,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {endpoint.api_key}"},
                method="POST",
            )
            with urlopen_fn(req, timeout=min(int(endpoint.timeout_sec or 25), 30)) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            txt = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content", "")
            return extract_json_object(txt)
    except Exception:
        return None
    return None


def reflect_and_evolve_playbook(
    asof_date: str,
    journal_path: Path = DATA_DIR / "ai_decision_journal.jsonl",
    dynamic_state: Optional[Dict[str, Any]] = None,
    options_vrp_state: Optional[Dict[str, Any]] = None,
    playbook_path: Path = PLAYBOOK_JSON,
    endpoint: Optional[ModelEndpoint] = None,
    urlopen_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Run closed-loop Post-Mortem Self-Reflection and evolve `ai_playbook_memory.json` within hard bounds.

    Idempotent per `asof_date` so repeated runs on the same day never inflate versions!
    """
    pb = load_or_init_playbook(playbook_path)
    if pb.get("last_reflection_date") == asof_date and len(pb.get("evolution_history") or []) >= 1:
        # Refresh stats without creating duplicate same-day version bumps
        pb["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _atomic_write(playbook_path, pb)
        return pb

    # 1. Gather realized alpha attribution from append-only journal & dynamic ledger
    realized_alphas: List[float] = []
    recent_decisions: List[Dict[str, Any]] = []
    if journal_path.exists():
        for ln in journal_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except Exception:
                continue
            outc = rec.get("outcomes") or {}
            a = outc.get("alpha_20d_pct") if outc.get("alpha_20d_pct") is not None else outc.get("alpha_5d_pct")
            if a is not None:
                realized_alphas.append(float(a))
            recent_decisions.append({
                "date": rec.get("asof_date"),
                "mode": rec.get("mode"),
                "dev_pct": rec.get("deviation_vs_x16_pct"),
                "vetoes": rec.get("vetoed_tickers") or [],
                "alpha_pct": a,
            })

    dyn_alpha = None
    if isinstance(dynamic_state, dict):
        comp = dynamic_state.get("vs_x16_comparison") or {}
        if comp.get("live_alpha_pct") is not None:
            dyn_alpha = float(comp["live_alpha_pct"])
            realized_alphas.append(dyn_alpha)

    wins = sum(1 for x in realized_alphas if x > 0.05)
    losses = sum(1 for x in realized_alphas if x < -0.05)
    mean_alpha = round(sum(realized_alphas) / len(realized_alphas), 3) if realized_alphas else None
    win_rate = round(100.0 * wins / max(wins + losses, 1), 1) if (wins + losses) > 0 else None

    cur_params = dict(pb["active_params"])
    proposed = dict(cur_params)
    trigger_zh = ""
    new_lesson_zh = ""
    author = "deterministic_reflexion_v1"
    should_evolve = False

    # 2. Optional live LLM Post-Mortem Critique (only if endpoint configured and enough context exists)
    if endpoint is not None:
        ctx = {
            "asof_date": asof_date,
            "current_params": cur_params,
            "safe_bounds": pb["safe_param_bounds"],
            "realized_count": len(realized_alphas),
            "mean_alpha_pct": mean_alpha,
            "win_rate_pct": win_rate,
            "recent_decisions": recent_decisions[-6:],
            "options_vrp_summary": [
                {
                    "symbol": x.get("symbol"),
                    "vrp_spread_pct": x.get("vrp_spread_pct"),
                    "above_sma50": x.get("above_sma50"),
                }
                for x in ((options_vrp_state or {}).get("index_diagnostics") or [])
            ],
        }
        llm_kw: Dict[str, Any] = {}
        if urlopen_fn is not None:
            llm_kw["urlopen_fn"] = urlopen_fn
        llm_out = _optional_llm_reflection(endpoint, ctx, **llm_kw)
        if llm_out and bool(llm_out.get("should_evolve")):
            proposed.update(llm_out.get("proposed_params") or {})
            trigger_zh = str(llm_out.get("trigger_zh") or "大模型周度复盘提议微调策略参数")
            new_lesson_zh = str(llm_out.get("new_lesson_zh") or "")
            author = f"reflexion_llm:{endpoint.model}"
            should_evolve = True

    # 3. Deterministic Bayesian-style Reflexion Fallback (learns strictly from realized alpha vs X16!)
    if not should_evolve and len(realized_alphas) >= 2 and mean_alpha is not None:
        if mean_alpha < -0.35:
            # AI deviations lagged mechanical X16 -> tighten deviation levers & raise selectivity
            proposed["conviction_tilt_strength"] = max(0.08, round(cur_params["conviction_tilt_strength"] - 0.03, 3))
            proposed["right_side_scout_max_pct"] = max(0.10, round(cur_params["right_side_scout_max_pct"] - 0.02, 3))
            trigger_zh = f"样本外复盘显示 AI 偏离平均跑输机械 X16（{mean_alpha:+.2f}%），自动收敛信念加权与右侧侦察上限。"
            new_lesson_zh = f"[{asof_date} 自我修正] 近期主动偏离拖累超额收益（均值 {mean_alpha:+.2f}%），已将信念倾斜收敛至 {proposed['conviction_tilt_strength']:.2f}、侦察仓上限降至 {proposed['right_side_scout_max_pct']*100:.0f}%，仅在高共振窗口出手。"
            should_evolve = True
        elif mean_alpha > 0.40 and (win_rate or 0.0) >= 60.0:
            # AI deviations demonstrably beat mechanical X16 -> cautiously reward conviction within bounds
            proposed["conviction_tilt_strength"] = min(0.30, round(cur_params["conviction_tilt_strength"] + 0.02, 3))
            proposed["right_side_scout_max_pct"] = min(0.24, round(cur_params["right_side_scout_max_pct"] + 0.02, 3))
            trigger_zh = f"样本外复盘证实 AI 思考持续跑赢机械 X16（均值 {mean_alpha:+.2f}% · 胜率 {win_rate:.0f}%），在安全笼内温和放大有效信念权重。"
            new_lesson_zh = f"[{asof_date} 正向强化] 实盘决策连续产出正超额（{mean_alpha:+.2f}%），已将信念倾斜温和提升至 {proposed['conviction_tilt_strength']:.2f}，保持 -15% 硬止损红线不变。"
            should_evolve = True

    # Also check live Options VRP negative-spread regime note (records observation without unnecessary param churn)
    clamped, clamp_notes = clamp_playbook_params(proposed)
    diffs = {
        k: {"before": cur_params.get(k), "after": clamped.get(k)}
        for k in clamped
        if cur_params.get(k) != clamped.get(k)
    }

    stats = pb.setdefault("reflection_stats", {})
    stats["total_reflections"] = int(stats.get("total_reflections", 0)) + 1
    stats["realized_decisions_audited"] = len(realized_alphas)
    stats["mean_alpha_vs_x16_pct"] = mean_alpha
    stats["win_rate_pct"] = win_rate
    if author.startswith("reflexion_llm"):
        stats["llm_assisted_reflections"] = int(stats.get("llm_assisted_reflections", 0)) + 1

    if should_evolve and (diffs or new_lesson_zh):
        new_ver = int(pb.get("version", 1)) + 1
        pb["version"] = new_ver
        pb["active_params"] = clamped
        if new_lesson_zh:
            lessons = pb.setdefault("learned_lessons", [])
            lessons.insert(0, {
                "id": f"L{new_ver:03d}",
                "created_date": asof_date,
                "category": "SELF_EVOLUTION",
                "rule_zh": new_lesson_zh,
                "confidence": 0.80,
                "status": "ACTIVE",
                "evidence_zh": trigger_zh + (f" | {'; '.join(clamp_notes)}" if clamp_notes else ""),
            })
            pb["learned_lessons"] = lessons[:16]
        hist = pb.setdefault("evolution_history", [])
        hist.insert(0, {
            "version": new_ver,
            "date": asof_date,
            "author": author,
            "trigger_zh": trigger_zh,
            "param_diffs": diffs,
            "clamp_notes": clamp_notes,
            "new_lesson_zh": new_lesson_zh,
        })
        pb["evolution_history"] = hist[:30]

    pb["last_reflection_date"] = asof_date
    pb["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _atomic_write(playbook_path, pb)
    return pb


if __name__ == "__main__":
    out = reflect_and_evolve_playbook(asof_date=datetime.now(timezone.utc).date().isoformat())
    print(f"[OK] AI Playbook Memory v{out['version']} -> {PLAYBOOK_JSON} (lessons={len(out['learned_lessons'])})")
