#!/usr/bin/env python3
"""AI Investment Committee Context Packet Builder (Strictly Read-Only, Low-Token, PIT-Stamped).

Aggregates all 12 repository telemetry JSONs into a single machine-readable briefing packet:
  dashboard/data/ai_context_packet.json

Design goals for future AI Portfolio Management:
  - Strict anti-lookahead metadata (`asof_date`, `generated_at`, per-feed freshness age).
  - Compact token budget (~1,800-2,500 tokens when rendered via `render_compact_prompt`).
  - Explicit allowed universe, frozen X16_THERM mathematical baseline weights, active stop cushions,
    macro liquidity, 3-in-1 crisis radar, policy/news sentiment, SEC Form 4/13F smart money,
    and 14-day earnings minefield warnings.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_PATH = DATA_DIR / "ai_context_packet.json"


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _age_hours(iso_ts: Optional[str], now_utc: datetime) -> Optional[float]:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(str(iso_ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return round((now_utc - dt).total_seconds() / 3600.0, 2)
    except Exception:
        return None


def build_ai_context_packet(
    data_dir: Path = DATA_DIR,
    out_path: Optional[Path] = OUT_PATH,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Assemble standardized, compact, PIT-stamped AI Investment Committee context packet."""
    now = now_utc or datetime.now(timezone.utc)

    mom = _read_json(data_dir / "mom_stop12_5.json")
    bp = _read_json(data_dir / "broker_paper.json")
    risk = _read_json(data_dir / "macro_risk_radar.json")
    macro_ind = _read_json(data_dir / "macro_indicators.json")
    policy = _read_json(data_dir / "policy_radar.json")
    news = _read_json(data_dir / "news_data.json")
    sec_sm = _read_json(data_dir / "sec_smart_money.json")
    leaders = _read_json(data_dir / "sp500_leaders.json")
    sectors = _read_json(data_dir / "sector_rotation.json")
    catalysts = _read_json(data_dir / "catalyst_timeline.json")
    reconcile = _read_json(data_dir / "reconcile_audit.json")
    race = _read_json(data_dir / "x11_shadow_race.json")

    sig = mom.get("signals") or {}
    asof_date = str(
        sig.get("asof_date")
        or race.get("asof_date")
        or leaders.get("asof_date")
        or now.date().isoformat()
    )

    # 1. Frozen X16_THERM mathematical baseline weights & live positions
    baseline_weights: Dict[str, float] = {}
    open_positions: List[Dict[str, Any]] = []
    raw_mom_pos = (mom.get("portfolio") or {}).get("positions") or mom.get("positions") or []
    for p in raw_mom_pos:
        if str(p.get("status", "OPEN")).upper() != "OPEN":
            continue
        tk = str(p.get("ticker") or "").upper()
        w = round(float(p.get("weight_pct") or 0.0) / 100.0, 4)
        if tk and w > 0:
            baseline_weights[tk] = w
            open_positions.append({
                "ticker": tk,
                "weight": w,
                "shares": p.get("shares"),
                "entry_price": p.get("entry_price"),
                "last_price": p.get("last_price"),
                "unrealized_pnl": p.get("unrealized_pnl"),
                "stop_price": p.get("stop_price"),
            })
    if not baseline_weights:
        for p in (bp.get("positions") or []):
            tk = str(p.get("symbol") or "").upper()
            w = round(float(p.get("weight_pct") or 0.0) / 100.0, 4)
            if tk and w > 0:
                baseline_weights[tk] = w

    broker_positions = [
        {
            "symbol": p.get("symbol"),
            "qty": p.get("qty"),
            "weight_pct": p.get("weight_pct"),
            "unrealized_plpc": p.get("unrealized_plpc"),
            "stop_policy": p.get("stop_policy"),
            "open_stop_price": p.get("open_stop_price"),
            "stop_cushion_pct": p.get("stop_cushion_pct"),
        }
        for p in (bp.get("positions") or [])
    ]

    # 2. Macro Liquidity & 3-in-1 Crisis Radar
    fl = (macro_ind.get("fed_net_liquidity") or {}).get("latest") or {}
    ar_latest = (sectors.get("absorption_ratio") or {}).get("latest") or {}
    macro_brief = {
        "regime": mom.get("regime") or sig.get("regime") or "UNKNOWN",
        "thermometer": mom.get("thermometer") or sig.get("thermometer") or {},
        "crisis_overall_level": (risk.get("overall") or {}).get("level", "unknown"),
        "crisis_overall_label": (risk.get("overall") or {}).get("label_zh", "—"),
        "hy_oas_pct": (risk.get("hy_oas") or {}).get("latest"),
        "yield_curve_10y2y_pct": (risk.get("yield_curve_10y2y") or {}).get("latest"),
        "vix_vix3m_ratio": (risk.get("vix_term_structure") or {}).get("latest"),
        "kritzman_ar_pct": ar_latest.get("ar_pct"),
        "fed_net_liquidity_t": fl.get("net_liquidity_t"),
        "fed_net_liq_4w_chg_b": fl.get("chg_4w_b"),
        "fed_net_liq_13w_chg_b": fl.get("chg_13w_b"),
        "spy_ret_20d_pct": leaders.get("spy_ret_20d_pct"),
        "spy_ret_63d_pct": leaders.get("spy_ret_63d_pct"),
        "sp500_above_sma200_pct": (leaders.get("summary") or {}).get("above_sma200_pct"),
    }

    # 3. High-signal News & Policy Sentiment (compressed top directional items)
    mkt_news = [
        x for x in (news.get("market_news") or [])
        if x.get("sentiment") in ("bullish", "bearish") and x.get("market_relevant") is not False
    ]
    n_bull = sum(1 for x in mkt_news if x.get("sentiment") == "bullish")
    n_bear = sum(1 for x in mkt_news if x.get("sentiment") == "bearish")
    top_news = [
        {
            "sentiment": x.get("sentiment"),
            "source": x.get("source"),
            "headline": x.get("headline"),
            "headline_cn": x.get("headline_cn"),
        }
        for x in mkt_news[:8]
    ]
    high_policy = [
        {
            "date": x.get("date"),
            "source": x.get("source_label"),
            "tags": x.get("tags", []),
            "title": x.get("title_zh") or x.get("title"),
        }
        for x in (policy.get("items") or [])
        if x.get("impact") == "high"
    ][:6]

    # 4. Smart Money (SEC Form 4 net buying/selling by ticker) & 14d Earnings Minefield
    insider_net_by_tk: Dict[str, Dict[str, Any]] = {}
    for x in (sec_sm.get("form4_insiders") or []):
        tk = str(x.get("ticker") or "").upper()
        if not tk:
            continue
        val = float(x.get("value_usd") or 0.0)
        if val <= 0.0:
            continue  # Skip $0 non-cash RSU/option awards so CIO prompt shows real open-market cash trades only
        rec = insider_net_by_tk.setdefault(tk, {"buy_usd": 0.0, "sell_usd": 0.0, "buy_cnt": 0, "sell_cnt": 0})
        if str(x.get("action") or "").upper() == "BUY":
            rec["buy_usd"] += val
            rec["buy_cnt"] += 1
        else:
            rec["sell_usd"] += val
            rec["sell_cnt"] += 1

    earnings_minefield_14d: List[Dict[str, Any]] = []
    upcoming_macro: List[Dict[str, Any]] = []
    for ev in (catalysts.get("events") or []):
        du = ev.get("days_until")
        if ev.get("category") == "earnings" and du is not None and 0 <= int(du) <= 14:
            earnings_minefield_14d.append({
                "ticker": str(ev.get("ticker") or "").upper(),
                "date": ev.get("date"),
                "days_until": int(du),
            })
        elif ev.get("impact") == "high" and du is not None and 0 <= int(du) <= 14:
            upcoming_macro.append({
                "date": ev.get("date"),
                "days_until": int(du),
                "category": ev.get("category"),
                "title": ev.get("title"),
            })

    # 5. Candidate Shortlist (X16 candidates + Bear Resilient + Global Arsenal ETFs)
    shortlist = []
    seen_tk = set()
    for it in (leaders.get("x16_candidates") or [])[:12] + (leaders.get("bear_resilient") or [])[:8]:
        tk = str(it.get("ticker") or "").upper()
        if not tk or tk in seen_tk:
            continue
        seen_tk.add(tk)
        shortlist.append({
            "ticker": tk,
            "sector": it.get("sector"),
            "close": it.get("close"),
            "ret_20d_pct": it.get("ret_20d_pct"),
            "ret_63d_pct": it.get("ret_63d_pct"),
            "vs_sma200_pct": it.get("vs_sma200_pct"),
            "vol60_pct": it.get("vol60_pct"),
            "x16_score": it.get("x16_score"),
            "passes_x16_filter": it.get("passes_x16_filter"),
            "earnings_minefield_14d": bool(it.get("earnings_minefield_14d")),
            "earnings_days_until": it.get("earnings_days_until"),
        })

    sector_ranks = [
        {
            "ticker": s.get("ticker"),
            "name_zh": s.get("name_zh"),
            "ret_20d_pct": s.get("ret_20d_pct"),
            "ret_63d_pct": s.get("ret_63d_pct"),
            "above_sma200": s.get("above_sma200"),
        }
        for s in (sectors.get("sectors") or [])[:10]
    ]

    # 6. Freshness audit so AI knows if any feed is stale
    feed_ages_h = {
        "mom_stop12_5": _age_hours(mom.get("generated_at"), now),
        "broker_paper": _age_hours(bp.get("generated_at"), now),
        "macro_risk_radar": _age_hours(risk.get("generated_at"), now),
        "news_data": _age_hours(news.get("generated_at"), now),
        "policy_radar": _age_hours(policy.get("generated_at"), now),
        "sp500_leaders": _age_hours(leaders.get("generated_at"), now),
    }
    stale_feeds = [k for k, v in feed_ages_h.items() if v is None or v > 48.0]

    # 7. Episodic self-reflection memory (past realized AI vs X16 wins/losses) & SEC 8-K material alerts
    try:
        from ai_pm.memory_retriever import build_episodic_memory
        ep_mem = build_episodic_memory(journal_path=data_dir / "ai_decision_journal.jsonl", max_lessons=6)
    except Exception:
        ep_mem = {"total_journal_entries": 0, "lessons": []}
    try:
        from ai_pm.playbook_memory import load_or_init_playbook
        pb_mem = load_or_init_playbook(path=data_dir / "ai_playbook_memory.json")
        playbook_brief = {
            "version": pb_mem.get("version", 1),
            "active_params": pb_mem.get("active_params") or {},
            "top_lessons": [
                {"id": l.get("id"), "category": l.get("category"), "rule_zh": l.get("rule_zh")}
                for l in (pb_mem.get("learned_lessons") or [])[:4]
            ],
        }
    except Exception:
        playbook_brief = {"version": 1, "active_params": {}, "top_lessons": []}
    sec_8k = _read_json(data_dir / "sec_8k_alerts.json")
    sec_8k_events = [
        {
            "ticker": e.get("ticker"),
            "filing_date": e.get("filing_date"),
            "severity": e.get("severity"),
            "items": e.get("items"),
            "summary_zh": e.get("summary_zh"),
        }
        for e in (sec_8k.get("events") or [])[:8]
    ]
    try:
        from ai_pm.macro_surprise_engine import compute_macro_surprise_quadrant
        macro_quad = compute_macro_surprise_quadrant(data_dir=data_dir, out_path=data_dir / "macro_surprise_quadrant.json")
    except Exception:
        macro_quad = {}
    try:
        from ai_pm.market_calendar import check_market_calendar_and_blackout
        mkt_cal = check_market_calendar_and_blackout(data_dir=data_dir)
    except Exception:
        mkt_cal = {}
    opt_intel = _read_json(data_dir / "options_intel.json")
    opt_pulse = {
        "opex": opt_intel.get("opex") or {},
        "summary": opt_intel.get("summary") or {},
        "spy_options": (opt_intel.get("tickers") or {}).get("SPY") or {},
    } if opt_intel else {}
    sec_cat = news.get("sector_impact_summary") or {}
    news_sec_brief = {
        "top_bullish": [{"ticker": x.get("ticker"), "name_zh": x.get("name_zh"), "net": x.get("net_score")} for x in (sec_cat.get("top_bullish") or [])[:3]],
        "top_bearish": [{"ticker": x.get("ticker"), "name_zh": x.get("name_zh"), "net": x.get("net_score")} for x in (sec_cat.get("top_bearish") or [])[:3]],
    } if sec_cat else {}
    ai_res = _read_json(data_dir / "ai_sector_stock_research.json")
    live_risk = _read_json(data_dir / "portfolio_risk_live.json")
    asset_research_brief = {
        "executive_brief_zh": ai_res.get("executive_brief_zh"),
        "top_etfs": [
            {
                "ticker": e.get("ticker"), "name_zh": e.get("name_zh"), "held_weight_pct": e.get("held_weight_pct"),
                "score": e.get("composite_score"), "rating_zh": e.get("rating_zh"), "ret_20d_pct": e.get("ret_20d_pct"),
                "ret_63d_pct": e.get("ret_63d_pct"), "above_sma200": e.get("above_sma200"),
                "bull_thesis_zh": e.get("bull_thesis_zh"), "bear_risk_zh": e.get("bear_risk_zh"),
            }
            for e in (ai_res.get("etfs") or [])[:8]
        ],
        "top_sectors": [
            {
                "ticker": s.get("ticker"), "name_zh": s.get("name_zh"), "score": s.get("composite_score"),
                "rating_zh": s.get("rating_zh"), "ret_20d_pct": s.get("ret_20d_pct"), "rel_spy_63d_pct": s.get("rel_spy_63d_pct"),
                "bull_thesis_zh": s.get("bull_thesis_zh"), "bear_risk_zh": s.get("bear_risk_zh"),
            }
            for s in (ai_res.get("sectors") or [])[:4]
        ],
        "weak_sectors": [
            {
                "ticker": s.get("ticker"), "name_zh": s.get("name_zh"), "score": s.get("composite_score"),
                "rating_zh": s.get("rating_zh"), "ret_20d_pct": s.get("ret_20d_pct"),
            }
            for s in sorted(ai_res.get("sectors") or [], key=lambda x: float(x.get("composite_score") or 50))[:3]
        ],
        "top_stocks": [
            {
                "ticker": st.get("ticker"), "sector": st.get("sector"), "sector_etf": st.get("sector_etf"),
                "score": st.get("composite_score"), "rating_zh": st.get("rating_zh"), "ret_63d_pct": st.get("ret_63d_pct"),
                "passes_x16_filter": st.get("passes_x16_filter"), "bull_thesis_zh": st.get("bull_thesis_zh"),
            }
            for st in (ai_res.get("stocks") or [])[:6]
        ],
    } if ai_res else {}
    euler_risk_brief = {
        "ann_vol_pct": live_risk.get("ann_vol_pct"),
        "beta_vs_spy": live_risk.get("beta_vs_spy"),
        "var_95_1d_usd": live_risk.get("var_95_1d_usd"),
        "cvar_95_1d_usd": live_risk.get("cvar_95_1d_usd"),
        "euler_risk_contributions": live_risk.get("euler_risk_contributions") or [],
    } if live_risk else {}
    sec_edgar_deep = _read_json(data_dir / "sec_edgar_deep.json")
    sec_edgar_brief = [
        {
            "ticker": c.get("ticker"),
            "form": c.get("latest_periodic_form"),
            "rev_yoy_pct": c.get("revenue_yoy_pct"),
            "net_margin_pct": c.get("net_margin_pct"),
            "fcf_b": c.get("fcf_b"),
            "quality_score": c.get("quality_score"),
            "verdict_zh": c.get("verdict_zh"),
            "latest_8k_desc_zh": c.get("latest_8k_desc_zh"),
        }
        for c in (sec_edgar_deep.get("companies") or [])[:8]
    ] if sec_edgar_deep else []

    packet: Dict[str, Any] = {
        "schema": "ai_context_packet.v1",
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof_date,
        "strict_pit_no_lookahead": True,
        "frozen_live_strategy": "X16_THERM",
        "portfolio": {
            "csv_equity": (mom.get("portfolio") or {}).get("equity") or (mom.get("account") or {}).get("total_equity"),
            "broker_equity": (bp.get("account") or {}).get("equity"),
            "broker_cash": (bp.get("account") or {}).get("cash"),
            "reconcile_health": reconcile.get("health_status"),
            "kill_switch_triggered": bool((bp.get("kill_switch") or {}).get("triggered")),
            "baseline_x16_weights": baseline_weights,
            "open_positions": open_positions,
            "broker_positions": broker_positions,
        },
        "macro_and_crisis": {
            **macro_brief,
            "bridgewater_quadrant": macro_quad.get("quadrant"),
            "bridgewater_quadrant_zh": macro_quad.get("quadrant_label_zh"),
            "macro_surprise_index": macro_quad.get("macro_surprise_index"),
            "growth_impulse": macro_quad.get("growth_impulse"),
            "inflation_impulse": macro_quad.get("inflation_impulse"),
        },
        "sentiment_and_policy": {
            "news_bullish_count": n_bull,
            "news_bearish_count": n_bear,
            "news_net_tilt": round((n_bull - n_bear) / max(n_bull + n_bear, 1), 3),
            "top_directional_news": top_news,
            "high_impact_policy": high_policy,
        },
        "catalysts_14d": {
            "market_calendar": mkt_cal,
            "upcoming_macro_high_impact": upcoming_macro,
            "earnings_minefield_14d": earnings_minefield_14d,
        },
        "smart_money_form4": insider_net_by_tk,
        "sec_8k_material_events": sec_8k_events,
        "sec_edgar_fundamentals": sec_edgar_brief,
        "sector_rotation": sector_ranks,
        "options_pulse": opt_pulse,
        "news_sector_catalysts": news_sec_brief,
        "asset_research": asset_research_brief,
        "euler_risk": euler_risk_brief,
        "candidate_shortlist": shortlist,
        "episodic_memory": ep_mem,
        "ai_playbook_memory": playbook_brief,
        "telemetry_freshness": {
            "feed_ages_hours": feed_ages_h,
            "stale_feeds": stale_feeds,
        },
    }

    try:
        from ai_pm.prompt_sanitizer import sanitize_context_packet
        packet, _ = sanitize_context_packet(packet)
    except Exception:
        pass

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return packet


def render_compact_prompt(packet: Dict[str, Any]) -> str:
    """Render packet into a clean, token-efficient Investment Committee prompt string (~1.5k-2.2k tokens)."""
    p = packet.get("portfolio") or {}
    m = packet.get("macro_and_crisis") or {}
    sp = packet.get("sentiment_and_policy") or {}
    cat = packet.get("catalysts_14d") or {}

    lines = [
        f"=== AI INVESTMENT COMMITTEE BRIEFING (ASOF {packet.get('asof_date')}) ===",
        f"Regime: {m.get('regime')} | Crisis Radar: {m.get('crisis_overall_level')} ({m.get('crisis_overall_label')})",
        f"Macro: HY_OAS={m.get('hy_oas_pct')}% | 10Y-2Y={m.get('yield_curve_10y2y_pct')}% | VIX/VIX3M={m.get('vix_vix3m_ratio')}x | AR={m.get('kritzman_ar_pct')}% | FedNetLiq=${m.get('fed_net_liquidity_t')}T (4w {m.get('fed_net_liq_4w_chg_b')}B)",
        f"Equities Breadth: SPY 20d={m.get('spy_ret_20d_pct')}% / 63d={m.get('spy_ret_63d_pct')}% | SP500>SMA200={m.get('sp500_above_sma200_pct')}%",
        f"Baseline X16_THERM Weights: {json.dumps(p.get('baseline_x16_weights') or {}, ensure_ascii=False)}",
        f"News Sentiment: bull={sp.get('news_bullish_count')} / bear={sp.get('news_bearish_count')} (net={sp.get('news_net_tilt')})",
        "Top Headlines:",
    ]
    for it in (sp.get("top_directional_news") or [])[:5]:
        lines.append(f"  - [{it.get('sentiment')}] {it.get('headline_cn') or it.get('headline')}")
    if sp.get("high_impact_policy"):
        lines.append("High-Impact Policy:")
        for po in sp["high_impact_policy"][:4]:
            lines.append(f"  - ({po.get('date')}) {po.get('title')}")
    if cat.get("earnings_minefield_14d"):
        lines.append(
            "14d Earnings Minefield: "
            + ", ".join(f"{e['ticker']}(T-{e['days_until']}d)" for e in cat["earnings_minefield_14d"][:10])
        )
    if cat.get("upcoming_macro_high_impact"):
        lines.append(
            "14d Macro Catalysts: "
            + ", ".join(f"{e['date']} {e['title']}" for e in cat["upcoming_macro_high_impact"][:5])
        )
    pb = packet.get("ai_playbook_memory") or {}
    if pb.get("top_lessons"):
        lines.append(f"Evolved AI Playbook (v{pb.get('version', 1)}):")
        for l in pb["top_lessons"][:3]:
            lines.append(f"  - [{l.get('id')}] {l.get('rule_zh')}")
    lines.append(
        "CONSTRAINTS: Output strict JSON {asof_date, mode, target_weights, vetoed_tickers, confidence, thesis, invalidation, cited_evidence}. "
        "1.0x zero leverage (sum<=0.98), single stock<=0.10, sector<=0.25, no shorting, no leveraged ETFs."
    )
    return "\n".join(lines)


def main() -> int:
    pkt = build_ai_context_packet()
    prompt_txt = render_compact_prompt(pkt)
    est_tokens = max(1, len(prompt_txt) // 3)
    print(
        f"[OK] AI Context Packet -> {OUT_PATH} "
        f"(asof={pkt['asof_date']}, shortlist={len(pkt['candidate_shortlist'])}, "
        f"est_prompt_tokens~{est_tokens}, stale={pkt['telemetry_freshness']['stale_feeds']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
