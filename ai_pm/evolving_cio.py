#!/usr/bin/env python3
"""AI_CIO_DYNAMIC — Bounded Self-Thinking & Self-Evolving Live Shadow Strategy Engine.

Replaces rigid mechanical buy/stop rules INSIDE an unbypassable 10-rule Hard Safety Cage:
  1. Reads versioned `ai_playbook_memory.json` (its own evolved lessons & bounded parameters)
  2. Evaluates live telemetry: 5-Factor Thermometer, Bridgewater Macro Quadrant, SEC 8-K/Form 4,
     AI Asset Research (ETF/Sector/Stock scores), News Sentiment, and Track A SPY/QQQ/IWM Options VRP + Put/Call Walls
  3. Produces 4 active intelligence layers (NEVER mutating frozen X16_THERM or broker orders!):
       a) Dynamic Stop-Loss & Partial Profit-Take Actions (tightens stops or takes partial profit on extended
          winners near earnings/Call Wall; NEVER relaxes below -15% stock / -10% ETF hard cage!)
       b) Bounded Right-Side AI Leader Scout Sleeve (when X16_THERM is still Bear/Cash on SMA200 lag,
          but SPY > SMA50 & VIX/VIX3M < contango floor & Crisis Radar != danger, deploys bounded 10-20%
          into top 2-3 high-conviction clean S&P 500 leaders instead of sitting 0% equity!)
       c) Conviction Weight Tilt + Event/8-K/Form 4 Veto
       d) Optional Live LLM CIO Deep Co-Reasoning (DeepSeek / Gemini / Claude)
  4. Passes EVERY resulting portfolio through `ai_pm/risk_envelope.py` (10-Rule Unbypassable Cage)
  5. Compounds an independent $50,000 Integer-Share 15 bps Shadow Ledger & tracks live Alpha vs X16_THERM!

Output: dashboard/data/ai_cio_dynamic.json
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.llm_router import ModelEndpoint, call_model_endpoint
from ai_pm.playbook_memory import (
    HARD_SAFETY_CAGE,
    PLAYBOOK_JSON,
    load_or_init_playbook,
    reflect_and_evolve_playbook,
)
from ai_pm.risk_envelope import (
    AIDecisionProposal,
    DEFENSIVE_ETF_SET,
    RiskEnvelopeConfig,
    SAFE_HARBOR_TICKER,
    evaluate_ai_proposal,
)

DYNAMIC_JSON = DATA_DIR / "ai_cio_dynamic.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"
INITIAL_CAPITAL = 50000.0
ONE_WAY_FRICTION = 0.0015  # 15 bps realistic friction
REBALANCE_DEADBAND = 0.015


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


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _latest_prices_and_vol(price_csv: Path) -> Tuple[Dict[str, float], Dict[str, float]]:
    if not price_csv.exists():
        return {}, {}
    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna().sort_values("Date")
    last_px = df.groupby("Ticker")["Close"].last().to_dict()
    vol20: Dict[str, float] = {}
    for tk, grp in df.groupby("Ticker"):
        c = grp["Close"].tail(25)
        if len(c) >= 10:
            r = c.pct_change().dropna()
            vol20[tk] = round(float(r.std(ddof=1) * math.sqrt(252.0) * 100.0), 2)
    return last_px, vol20


def _evaluate_dynamic_stops(
    positions: Dict[str, Dict[str, Any]],
    px_map: Dict[str, float],
    vol_map: Dict[str, float],
    params: Dict[str, Any],
    earnings_map: Dict[str, int],
    vix_ratio: Optional[float],
    spy_call_wall: Optional[float],
    spy_price: Optional[float],
) -> List[Dict[str, Any]]:
    """Compute AI dynamic stop-loss & partial profit-taking instructions per held position.
    NEVER loosens past the hard safety cage (-15% stock / -10% ETF)!"""
    actions: List[Dict[str, Any]] = []
    rally_trig = float(params.get("stock_stop_tighten_trigger_pct", 25.0))
    tight_stop = float(params.get("tightened_stop_pct", -7.5))
    calm_floor = float(params.get("vix_contango_relax_floor", 0.86))
    near_call_wall = bool(spy_call_wall and spy_price and spy_call_wall > 0 and (spy_call_wall - spy_price) / spy_price < 0.025)

    for tk, pos in sorted(positions.items()):
        sh = int(pos.get("shares", 0))
        if sh <= 0:
            continue
        avg_p = float(pos.get("avg_price") or 0.0)
        cur_p = float(px_map.get(tk) or pos.get("last_price") or avg_p)
        pnl_pct = round((cur_p / avg_p - 1.0) * 100.0, 2) if avg_p > 0 else 0.0
        is_etf = (tk in DEFENSIVE_ETF_SET) or (tk in m.X11_ETF_SET)
        hard_floor_pct = float(HARD_SAFETY_CAGE["etf_hard_stop_floor_pct"] if is_etf else HARD_SAFETY_CAGE["stock_hard_stop_floor_pct"])

        if tk == SAFE_HARBOR_TICKER:
            actions.append({
                "ticker": tk,
                "asset_type": "CASH_ETF",
                "pnl_pct": pnl_pct,
                "action": "CASH_ANCHOR_EXEMPT",
                "dynamic_stop_pct": None,
                "dynamic_stop_price": None,
                "hard_cage_floor_pct": None,
                "reason_zh": "短债现金避风港，豁免止损并持续赚取国债无风险利息。",
            })
            continue

        du = earnings_map.get(tk)
        v20 = vol_map.get(tk)
        if not is_etf and pnl_pct >= rally_trig and ((du is not None and du <= 5) or near_call_wall):
            dyn_stop = max(hard_floor_pct, tight_stop)
            act = "PARTIAL_TAKE_PROFIT_AND_TIGHTEN"
            reason = f"个股浮盈 {pnl_pct:+.1f}% 达止盈阈值且临近财报/阻力位，AI 主动兑现 {int(params.get('partial_profit_trim_pct', 30))}% 利润并将移动止损收紧至 {dyn_stop:.1f}%。"
        elif not is_etf and du is not None and 0 <= du <= 3:
            dyn_stop = max(hard_floor_pct, tight_stop)
            act = "TIGHTEN_PRE_EARNINGS"
            reason = f"距财报仅 T-{du} 天，收紧移动止损至 {dyn_stop:.1f}% 防范财报跳空（硬底线 {hard_floor_pct:.0f}% 不可撤销）。"
        elif not is_etf and vix_ratio is not None and vix_ratio < calm_floor and pnl_pct > -4.0:
            dyn_stop = max(hard_floor_pct, -12.5)
            act = "CALM_CONTANGO_HOLD"
            reason = f"期限结构温和正基差（VIX/VIX3M={vix_ratio:.2f} < {calm_floor:.2f}），避免被低波噪声洗盘，维持 {dyn_stop:.1f}% 标准追踪止损。"
        elif is_etf:
            dyn_stop = hard_floor_pct
            act = "ETF_BLACKSWAN_GUARD"
            reason = f"宏观防御 ETF 启用黑天鹅 {dyn_stop:.0f}% 硬止损保护（20D 年化波动 {v20 if v20 is not None else '—'}%）。"
        else:
            dyn_stop = max(hard_floor_pct, -12.0)
            act = "ADAPTIVE_TRAILING_STOP"
            reason = f"常规波动追踪止损 {dyn_stop:.1f}%（物理硬止损底线 {hard_floor_pct:.0f}% 锁定）。"

        actions.append({
            "ticker": tk,
            "asset_type": "ETF" if is_etf else "STOCK",
            "pnl_pct": pnl_pct,
            "action": act,
            "dynamic_stop_pct": round(dyn_stop, 2),
            "dynamic_stop_price": round(cur_p * (1.0 + dyn_stop / 100.0), 2) if cur_p > 0 else None,
            "hard_cage_floor_pct": hard_floor_pct,
            "reason_zh": reason,
        })
    return actions


def run_evolving_ai_cio_cycle(
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    packet: Optional[Dict[str, Any]] = None,
    playbook_path: Optional[Path] = None,
    out_json: Optional[Path] = None,
    endpoint: Optional[ModelEndpoint] = None,
    urlopen_fn: Optional[Callable[..., Any]] = None,
    config: Optional[RiskEnvelopeConfig] = None,
) -> Dict[str, Any]:
    """Run one complete self-thinking + self-evolving cycle for `AI_CIO_DYNAMIC`."""
    pb_path = playbook_path or (data_dir / "ai_playbook_memory.json")
    dyn_path = out_json or (data_dir / "ai_cio_dynamic.json")

    pkt = packet or build_ai_context_packet(data_dir=data_dir, out_path=None)
    asof = str(pkt.get("asof_date") or datetime.now(timezone.utc).date().isoformat())

    # Load existing dynamic state + Track A Options VRP diagnostics + AI Asset Research
    prev_state = _read_json(dyn_path)
    opt_vrp = _read_json(data_dir / "options_vrp_shadow_ledger.json")
    ai_res = _read_json(data_dir / "ai_sector_stock_research.json")
    mom = _read_json(data_dir / "mom_stop12_5.json")
    px_map, vol_map = _latest_prices_and_vol(price_csv)

    # 1. Self-Reflection & Playbook Evolution BEFORE generating today's decision
    pb = reflect_and_evolve_playbook(
        asof_date=asof,
        journal_path=data_dir / "ai_decision_journal.jsonl",
        dynamic_state=prev_state,
        options_vrp_state=opt_vrp,
        playbook_path=pb_path,
        endpoint=endpoint,
        urlopen_fn=urlopen_fn,
    )
    params = dict(pb["active_params"])

    # 2. Gather grounded market signals (5-Factor Regime + Options VRP + AI Research + Catalysts)
    port = pkt.get("portfolio") or {}
    macro = pkt.get("macro_and_crisis") or {}
    sent = pkt.get("sentiment_and_policy") or {}
    cat = pkt.get("catalysts_14d") or {}
    f4_map = pkt.get("smart_money_form4") or {}
    sec_8k = pkt.get("sec_8k_material_events") or []

    base_w: Dict[str, float] = {
        str(k).upper(): float(v)
        for k, v in (port.get("baseline_x16_weights") or {}).items()
        if float(v or 0.0) > 1e-6
    }
    if not base_w:
        base_w = {SAFE_HARBOR_TICKER: 0.98}

    target_w = dict(base_w)
    decision_tags: List[str] = []
    evidence: List[str] = []
    vetoed: List[str] = []

    crisis_lv = str(macro.get("crisis_overall_level") or "ok").lower()
    vix_ratio = macro.get("vix_vix3m_ratio")
    vrp_reg = opt_vrp.get("regime") or {}
    if vix_ratio is None and vrp_reg.get("vix_ratio") is not None:
        vix_ratio = float(vrp_reg["vix_ratio"])
    spy_above_sma50 = bool(vrp_reg.get("spy_above_sma50"))
    spy_price = vrp_reg.get("spy_price")
    idx_diags = {str(x.get("symbol")): x for x in (opt_vrp.get("index_diagnostics") or [])}
    spy_diag = idx_diags.get("SPY") or {}
    qqq_diag = idx_diags.get("QQQ") or {}
    spy_call_wall = spy_diag.get("call_wall")
    neg_vrp = bool(
        params.get("respect_negative_vrp_caution", True)
        and spy_diag.get("vrp_spread_pct") is not None
        and float(spy_diag["vrp_spread_pct"]) < 0.0
    )

    earnings_map = {
        str(e.get("ticker") or "").upper(): int(e.get("days_until", 99))
        for e in (cat.get("earnings_minefield_14d") or [])
    }
    severe_8k_tks = {
        str(e.get("ticker") or "").upper()
        for e in sec_8k
        if str(e.get("severity") or "").lower() in {"high", "critical", "danger"}
    }

    # 3A. Event & SEC 8-K / Form 4 Veto on any held stock in baseline
    for tk in list(target_w.keys()):
        if tk in DEFENSIVE_ETF_SET or tk in m.X11_ETF_SET:
            continue
        reasons = []
        du = earnings_map.get(tk)
        if du is not None and 0 <= du <= 3:
            reasons.append(f"财报 T-{du}d")
        if tk in severe_8k_tks:
            reasons.append("SEC 8-K 高危公告")
        f4 = f4_map.get(tk) or {}
        if int(f4.get("buy_cnt") or 0) == 0 and float(f4.get("sell_usd") or 0.0) >= 15_000_000.0:
            reasons.append("高管 Form4 巨额抛售")
        if reasons:
            cut = target_w[tk] * 0.50
            target_w[tk] = round(target_w[tk] - cut, 4)
            target_w[SAFE_HARBOR_TICKER] = round(target_w.get(SAFE_HARBOR_TICKER, 0.0) + cut, 4)
            vetoed.append(tk)
            decision_tags.append(f"EVENT_VETO:{tk}")
            evidence.append(f"事件排雷减半 {tk}（{' / '.join(reasons)}）转入 SHY")

    # 3B. Bounded Right-Side AI Leader Scout Sleeve (solves Bear->Bull SMA200 lag responsibly!)
    base_stock_w = sum(w for k, w in target_w.items() if k not in DEFENSIVE_ETF_SET and k not in m.X11_ETF_SET)
    calm_floor = float(params.get("vix_contango_relax_floor", 0.86))
    scout_cap = float(params.get("right_side_scout_max_pct", 0.20))
    if neg_vrp:
        scout_cap = round(scout_cap * 0.75, 4)  # Playbook L004: respect negative VRP caution!

    # Collect clean high-conviction S&P 500 leaders from AI Research + candidate shortlist
    raw_candidates = list(ai_res.get("stocks") or []) or list(pkt.get("candidate_shortlist") or [])
    clean_leaders: List[Dict[str, Any]] = []
    for c in raw_candidates:
        tk = str(c.get("ticker") or "").upper()
        if not tk or tk in DEFENSIVE_ETF_SET or tk in m.X11_ETF_SET:
            continue
        if tk not in px_map or float(px_map.get(tk) or 0.0) <= 5.0:
            continue
        if tk in severe_8k_tks:
            continue
        du = earnings_map.get(tk)
        if du is not None and 0 <= du <= 3:
            continue
        f4 = f4_map.get(tk) or {}
        if int(f4.get("buy_cnt") or 0) == 0 and float(f4.get("sell_usd") or 0.0) >= 15_000_000.0:
            continue
        sc = float(c.get("composite_score") or 65.0)
        if bool(c.get("passes_x16_filter", True)) and sc >= 62.0:
            clean_leaders.append({"ticker": tk, "score": sc, "sector": c.get("sector") or "Other"})
    clean_leaders.sort(key=lambda x: -x["score"])

    scout_allocated: List[str] = []
    if (
        base_stock_w < 0.05
        and spy_above_sma50
        and crisis_lv != "danger"
        and (vix_ratio is None or float(vix_ratio) < calm_floor)
        and len(clean_leaders) >= 2
        and scout_cap >= 0.08
    ):
        # Pick up to 3 diversified leaders (max 1 per sector for scout sleeve, each <= 7.5%)
        picked: List[Dict[str, Any]] = []
        seen_sec = set()
        for cand in clean_leaders:
            if len(picked) >= 3:
                break
            if cand["sector"] in seen_sec and len(clean_leaders) >= 4:
                continue
            seen_sec.add(cand["sector"])
            picked.append(cand)
        if picked:
            per_w = round(min(0.075, scout_cap / len(picked)), 4)
            need = round(per_w * len(picked), 4)
            # Fund scout sleeve proportionally from defensive ETFs (UUP/SHY) keeping total <= 0.98
            fund_pool = [k for k in sorted(target_w.keys(), key=lambda x: -target_w[x]) if k in (DEFENSIVE_ETF_SET | m.X11_ETF_SET)]
            funded = 0.0
            for fk in fund_pool:
                if funded >= need - 1e-4:
                    break
                avail = max(0.0, target_w[fk] - (0.15 if fk == SAFE_HARBOR_TICKER else 0.10))
                take = min(avail, need - funded)
                if take > 0.005:
                    target_w[fk] = round(target_w[fk] - take, 4)
                    funded += take
            if funded >= 0.06:
                actual_per = round(funded / len(picked), 4)
                for p_it in picked:
                    target_w[p_it["ticker"]] = actual_per
                    scout_allocated.append(f"{p_it['ticker']}({actual_per*100:.1f}%/{p_it['score']:.0f}分)")
                decision_tags.append("RIGHT_SIDE_AI_SCOUT")
                evidence.append(
                    f"触发法则 L001 右侧侦察仓：SPY 站上 SMA50 且 VIX/VIX3M={vix_ratio:.2f} 温和正基差"
                    f"{'（叠加 L004 负 VRP 75折降额）' if neg_vrp else ''}，部署 {funded*100:.1f}% 至强股龙头：{'、'.join(scout_allocated)}"
                )

    # 3C. Defensive ETF Conviction Tilt (e.g., GLD/UUP/SHY based on AI ETF scores + Bridgewater quadrant)
    etf_scores = {str(e.get("ticker") or "").upper(): float(e.get("composite_score") or 50.0) for e in (ai_res.get("etfs") or [])}
    tilt_k = float(params.get("conviction_tilt_strength", 0.20))
    if not scout_allocated and len([k for k in target_w if k in etf_scores]) >= 2 and crisis_lv != "danger":
        # Mildly tilt defensive ETF weights toward higher AI composite score (bounded +/- tilt_k)
        scored_etfs = [k for k in target_w if k in etf_scores and k != SAFE_HARBOR_TICKER]
        if scored_etfs and SAFE_HARBOR_TICKER in target_w:
            gld_sc = etf_scores.get("GLD", 50.0)
            uup_sc = etf_scores.get("UUP", 50.0)
            if gld_sc >= 65.0 and "GLD" not in target_w and "UUP" in target_w and target_w["UUP"] >= 0.30:
                shift = round(min(0.12, target_w["UUP"] * tilt_k), 4)
                target_w["UUP"] = round(target_w["UUP"] - shift, 4)
                target_w["GLD"] = shift
                decision_tags.append("AI_MACRO_ETF_TILT:GLD")
                evidence.append(f"AI ETF 评分显示 GLD({gld_sc:.0f}分) 强于 UUP({uup_sc:.0f}分)，将 {shift*100:.1f}% 美元防御仓分散至黄金 GLD。")

    # Normalize to <= 0.98
    tot_w = sum(v for v in target_w.values() if v > 0)
    if tot_w > 0.98:
        sc = 0.98 / tot_w
        target_w = {k: round(v * sc, 4) for k, v in target_w.items() if v > 0.001}

    mode = "right_side_scout" if scout_allocated else ("veto_overlay" if vetoed else ("regime_alloc" if decision_tags else "baseline_hold"))
    thesis_zh = (
        f"【AI_CIO_DYNAMIC v{pb['version']} 自主决策】"
        + ("；".join(evidence) if evidence else f"当前市场处于 {macro.get('regime')}，尊重冻结 X16_THERM 基准防线并持续监测右侧拐点。")
    )
    invalidation_zh = (
        "若 SPY 跌破 SMA50、VIX/VIX3M 突破 0.96 倒挂、或任意侦察龙头触及动态止损线（硬底线 -15% 永不撤销），立即平仓回撤至 SHY。"
    )

    proposal = AIDecisionProposal(
        asof_date=asof,
        mode=mode,
        target_weights=target_w,
        confidence=0.80 if decision_tags else 0.84,
        thesis=thesis_zh,
        invalidation=invalidation_zh,
        vetoed_tickers=vetoed,
        cited_evidence=evidence or [f"Playbook v{pb['version']} aligned with {macro.get('regime')}"],
        model_id=f"ai_cio_dynamic_v{pb['version']}",
    )

    # 4. Optional Live LLM CIO Refinement (strictly bounded & sanitized!)
    llm_used = False
    if endpoint is not None:
        llm_kw: Dict[str, Any] = {"budget_path": data_dir / "ai_llm_budget.json"}
        if urlopen_fn is not None:
            llm_kw["urlopen_fn"] = urlopen_fn
        llm_prop = call_model_endpoint(endpoint, pkt, **llm_kw)
        if llm_prop is not None and llm_prop.target_weights:
            # Blend 50% deterministic playbook proposal + 50% live LLM proposal to prevent single-shot hallucination!
            blended: Dict[str, float] = {}
            for tk in set(proposal.target_weights) | set(llm_prop.target_weights):
                w = 0.5 * float(proposal.target_weights.get(tk, 0.0)) + 0.5 * float(llm_prop.target_weights.get(tk, 0.0))
                if w >= 0.005:
                    blended[tk] = round(w, 4)
            proposal = AIDecisionProposal(
                asof_date=asof,
                mode=llm_prop.mode or proposal.mode,
                target_weights=blended,
                confidence=round(0.5 * proposal.confidence + 0.5 * float(llm_prop.confidence or 0.75), 3),
                thesis=f"{thesis_zh} ｜ [Live LLM {endpoint.model} 协同判断] {llm_prop.thesis}",
                invalidation=llm_prop.invalidation or invalidation_zh,
                vetoed_tickers=sorted(set(vetoed) | set(llm_prop.vetoed_tickers or [])),
                cited_evidence=list(proposal.cited_evidence) + list(llm_prop.cited_evidence or [])[:3],
                model_id=f"ai_cio_dynamic_v{pb['version']}+{endpoint.model}",
            )
            llm_used = True

    # 5. UNBYPASSABLE 10-Rule Deterministic Hard Safety Cage!
    allowed_u = set(base_w.keys()) | set(DEFENSIVE_ETF_SET) | set(m.X11_ETF_SET) | set(px_map.keys())
    sec_map = {str(c.get("ticker") or "").upper(): str(c.get("sector") or "Other") for c in raw_candidates if c.get("ticker")}
    env_cfg = config or RiskEnvelopeConfig(max_daily_turnover=0.35, max_single_stock_weight=0.10, max_sector_weight=0.25)
    verdict = evaluate_ai_proposal(
        proposal,
        baseline_weights=base_w,
        allowed_universe=allowed_u,
        sector_map=sec_map,
        vix_level=float(vrp_reg.get("vix")) if vrp_reg.get("vix") is not None else None,
        earnings_days_map=earnings_map,
        insider_form4_map=f4_map,
        config=env_cfg,
    )
    final_w = dict(verdict.final_weights)

    # 6. Compound Independent $50K Integer-Share 15 bps Shadow Ledger (idempotent per asof_date!)
    ledger = dict(prev_state.get("ledger") or {})
    cash = float(ledger.get("cash", INITIAL_CAPITAL))
    positions: Dict[str, Dict[str, Any]] = dict(ledger.get("positions") or {})
    history: List[Dict[str, Any]] = list(ledger.get("nav_history") or [])
    trades: List[Dict[str, Any]] = list(ledger.get("trades") or [])
    last_rebal = str(ledger.get("last_asof_date") or "")

    mv_pre = 0.0
    for tk, pos in positions.items():
        px = float(px_map.get(tk) or pos.get("last_price") or 0.0)
        pos["last_price"] = round(px, 4)
        pos["market_value"] = round(int(pos["shares"]) * px, 2)
        mv_pre += pos["market_value"]
    eq_pre = cash + mv_pre

    if final_w and asof != last_rebal:
        # Sell exits & trims first
        for tk in list(positions.keys()):
            px = float(px_map.get(tk) or positions[tk].get("last_price") or 0.0)
            if px <= 0:
                continue
            cur_w = (int(positions[tk]["shares"]) * px) / max(eq_pre, 1.0)
            tw = final_w.get(tk, 0.0)
            if tw <= 1e-4:
                qty = int(positions[tk]["shares"])
                proceeds = qty * px * (1.0 - ONE_WAY_FRICTION)
                cash += proceeds
                del positions[tk]
                trades.append({"date": asof, "side": "SELL", "ticker": tk, "shares": qty, "price": round(px, 4), "net_usd": round(proceeds, 2), "tag": "AI_EXIT"})
            elif (cur_w - tw) >= REBALANCE_DEADBAND:
                trim_qty = min(int(positions[tk]["shares"]), int(math.floor(((cur_w - tw) * eq_pre) / px)))
                if trim_qty >= 1:
                    proceeds = trim_qty * px * (1.0 - ONE_WAY_FRICTION)
                    cash += proceeds
                    positions[tk]["shares"] = int(positions[tk]["shares"]) - trim_qty
                    trades.append({"date": asof, "side": "SELL", "ticker": tk, "shares": trim_qty, "price": round(px, 4), "net_usd": round(proceeds, 2), "tag": "AI_TRIM"})
        # Buy integer shares strictly within cash (1.0x zero leverage!)
        for tk, tw in sorted(final_w.items(), key=lambda x: -x[1]):
            px = float(px_map.get(tk) or 0.0)
            if px <= 0:
                continue
            cur_qty = int((positions.get(tk) or {}).get("shares", 0))
            cur_w = (cur_qty * px) / max(eq_pre, 1.0)
            if (tw - cur_w) < REBALANCE_DEADBAND and cur_qty > 0:
                continue
            buy_usd = min(max(0.0, (tw - cur_w) * eq_pre), cash / (1.0 + ONE_WAY_FRICTION))
            buy_qty = int(math.floor(buy_usd / px))
            if buy_qty >= 1:
                cost = buy_qty * px * (1.0 + ONE_WAY_FRICTION)
                if cost <= cash + 1e-6:
                    cash -= cost
                    old_avg = float((positions.get(tk) or {}).get("avg_price", px))
                    new_sh = cur_qty + buy_qty
                    new_avg = ((cur_qty * old_avg) + (buy_qty * px)) / new_sh
                    positions[tk] = {
                        "shares": new_sh,
                        "avg_price": round(new_avg, 4),
                        "last_price": round(px, 4),
                        "market_value": round(new_sh * px, 2),
                    }
                    trades.append({"date": asof, "side": "BUY", "ticker": tk, "shares": buy_qty, "price": round(px, 4), "net_usd": round(-cost, 2), "tag": "AI_ALLOC"})

    mv_final = 0.0
    for tk, pos in positions.items():
        px = float(px_map.get(tk) or pos.get("last_price") or 0.0)
        pos["last_price"] = round(px, 4)
        pos["market_value"] = round(int(pos["shares"]) * px, 2)
        pos["unrealized_pnl_pct"] = round((px / float(pos["avg_price"]) - 1.0) * 100.0, 2) if float(pos.get("avg_price") or 0) > 0 else 0.0
        mv_final += pos["market_value"]
    final_eq = round(cash + mv_final, 2)
    ret_pct = round((final_eq / INITIAL_CAPITAL - 1.0) * 100.0, 2)

    # 7. Compute Dynamic Stop-Loss & Profit-Take Rules for every live position!
    dynamic_stops = _evaluate_dynamic_stops(
        positions=positions,
        px_map=px_map,
        vol_map=vol_map,
        params=params,
        earnings_map=earnings_map,
        vix_ratio=float(vix_ratio) if vix_ratio is not None else None,
        spy_call_wall=float(spy_call_wall) if spy_call_wall is not None else None,
        spy_price=float(spy_price) if spy_price is not None else None,
    )

    # Compare head-to-head vs frozen mechanical X16_THERM since start of AI_CIO_DYNAMIC tracking
    x16_eq_now = float((mom.get("portfolio") or {}).get("equity") or (mom.get("account") or {}).get("total_equity") or INITIAL_CAPITAL)
    x16_base_eq = float((prev_state.get("vs_x16_comparison") or {}).get("x16_start_equity") or x16_eq_now)
    x16_since_ret = round((x16_eq_now / max(x16_base_eq, 1.0) - 1.0) * 100.0, 2)
    live_alpha_pct = round(ret_pct - x16_since_ret, 2)
    dev_l1 = round(0.5 * sum(abs(final_w.get(k, 0.0) - base_w.get(k, 0.0)) for k in set(final_w) | set(base_w)) * 100.0, 2)

    history = [h for h in history if h.get("date") != asof]
    history.append({
        "date": asof,
        "equity": final_eq,
        "return_pct": ret_pct,
        "x16_since_return_pct": x16_since_ret,
        "alpha_vs_x16_pct": live_alpha_pct,
        "deviation_pct": dev_l1,
        "playbook_version": pb["version"],
    })
    history = sorted(history, key=lambda h: str(h.get("date")))[-365:]

    out: Dict[str, Any] = {
        "schema": "ai_cio_dynamic.v1",
        "strategy_id": "AI_CIO_DYNAMIC",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "isolated_shadow_only": True,
        "never_mutates_x16_therm": True,
        "playbook_version": pb["version"],
        "llm_co_reasoned": llm_used,
        "latest_decision": {
            "asof_date": asof,
            "mode": mode,
            "model_id": proposal.model_id,
            "confidence": proposal.confidence,
            "decision_tags": decision_tags or ["ALIGNED_MONITORING"],
            "thesis_zh": proposal.thesis,
            "invalidation_zh": proposal.invalidation,
            "cited_evidence": proposal.cited_evidence,
            "vetoed_tickers": proposal.vetoed_tickers,
            "baseline_x16_weights": base_w,
            "final_weights": final_w,
            "deviation_vs_x16_pct": dev_l1,
            "envelope_status": verdict.status,
            "envelope_checks_passed": verdict.checks_passed,
            "envelope_violations": verdict.violations,
        },
        "dynamic_stop_rules": dynamic_stops,
        "vs_x16_comparison": {
            "tracking_start_date": history[0]["date"] if history else asof,
            "sessions_tracked": len(history),
            "ai_return_pct": ret_pct,
            "x16_start_equity": round(x16_base_eq, 2),
            "x16_current_equity": round(x16_eq_now, 2),
            "x16_since_return_pct": x16_since_ret,
            "live_alpha_pct": live_alpha_pct,
        },
        "ledger": {
            "last_asof_date": asof,
            "initial_capital": INITIAL_CAPITAL,
            "equity": final_eq,
            "cash": round(cash, 2),
            "market_value": round(mv_final, 2),
            "return_pct": ret_pct,
            "friction_bps_one_way": int(ONE_WAY_FRICTION * 10000),
            "positions": positions,
            "nav_history": history,
            "trades": trades[-100:],
        },
    }
    _atomic_write(dyn_path, out)
    return out


if __name__ == "__main__":
    res = run_evolving_ai_cio_cycle()
    ld = res["latest_decision"]
    print(json.dumps({
        "asof_date": res["asof_date"],
        "playbook_version": res["playbook_version"],
        "mode": ld["mode"],
        "envelope": f"{ld['envelope_status']} ({ld['envelope_checks_passed']}/10)",
        "deviation_vs_x16_pct": ld["deviation_vs_x16_pct"],
        "final_weights": ld["final_weights"],
        "equity": res["ledger"]["equity"],
        "dynamic_stop_rules": res["dynamic_stop_rules"],
    }, ensure_ascii=False, indent=2))
