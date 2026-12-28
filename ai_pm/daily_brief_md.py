#!/usr/bin/env python3
"""Live Portfolio Euler Risk Snapshot + Daily Chinese AI-CIO Briefing Generator (Read-Only).

Produces two institutional artifacts:
  1. `dashboard/data/portfolio_risk_live.json` : Real-time 60d vol, 95% VaR/CVaR, SPY beta & Euler risk decomposition
     of the current active X16_THERM holdings (powered by ai_pm/portfolio_risk_analyzer.py).
  2. `docs/LATEST_AI_DAILY_BRIEF.md`           : Crisp 1-page Chinese Daily AI-CIO Investment Committee Memo.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_pm.context_builder import DATA_DIR
from ai_pm.portfolio_risk_analyzer import analyze_portfolio_risk

LIVE_RISK_JSON = DATA_DIR / "portfolio_risk_live.json"
DAILY_BRIEF_MD = ROOT / "docs" / "LATEST_AI_DAILY_BRIEF.md"


def _load(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def build_live_risk_and_daily_brief(
    data_dir: Path = DATA_DIR,
    risk_out: Path = LIVE_RISK_JSON,
    brief_out: Path = DAILY_BRIEF_MD,
) -> Dict[str, Any]:
    mom = _load(data_dir / "mom_stop12_5.json")
    bp = _load(data_dir / "broker_paper.json")
    mq = _load(data_dir / "macro_surprise_quadrant.json")
    cm = _load(data_dir / "ai_committee_latest.json")
    s8k = _load(data_dir / "sec_8k_alerts.json")
    arena = _load(data_dir / "ai_model_arena.json")
    evo = _load(data_dir / "ai_cio_dynamic.json")
    pb = _load(data_dir / "ai_playbook_memory.json")
    vrp = _load(data_dir / "options_vrp_shadow_ledger.json")
    p3 = _load(data_dir / "path3_ibkr_blueprint.json")

    weights: Dict[str, float] = {}
    raw_positions = (mom.get("portfolio") or {}).get("positions") or mom.get("positions") or []
    for p in raw_positions:
        if str(p.get("status", "OPEN")).upper() != "OPEN":
            continue
        tk = str(p.get("ticker") or "").upper()
        w = float(p.get("weight_pct") or 0.0) / 100.0
        if tk and w > 1e-4:
            weights[tk] = round(w, 4)
    if not weights:
        for p in (bp.get("positions") or []):
            tk = str(p.get("symbol") or "").upper()
            w = float(p.get("weight_pct") or 0.0) / 100.0
            if tk and w > 1e-4:
                weights[tk] = round(w, 4)
    if not weights:
        weights = {"SHY": 0.98}

    eq = float(
        (bp.get("account") or {}).get("equity")
        or (mom.get("portfolio") or {}).get("equity")
        or (mom.get("account") or {}).get("total_equity")
        or 50000.0
    )
    risk = analyze_portfolio_risk(weights, equity_usd=eq)
    risk["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    risk["asof_date"] = str((mom.get("signals") or {}).get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    risk_out.parent.mkdir(parents=True, exist_ok=True)
    risk_out.write_text(json.dumps(risk, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build 1-page Chinese AI-CIO Daily Brief
    asof = risk["asof_date"]
    cio = (cm.get("cio_proposal") or {})
    vd = (cm.get("risk_verdict") or {})
    memos = cm.get("memos") or []
    eb = risk.get("euler_risk_contributions") or []
    lb = arena.get("leaderboard") or []

    lines = [
        f"# 🧠 每日 AI-CIO 投委会简报（截至 {asof}）",
        "",
        f"> 生成时间：`{risk['generated_at']}` · 现役主策略：`X16_THERM`（100% 冻结）· 实盘模拟净值：`${eq:,.2f}`",
        "",
        "## 1. 宏观体制与桥水四象限",
        f"- **主策略状态**：`{mom.get('regime', '—')}`",
        f"- **桥水全天候四象限**：**`{mq.get('quadrant', '—')}`** — {mq.get('quadrant_label_zh', '—')}",
        f"- **宏观意外 / 增长 / 通胀冲量**：意外 `{mq.get('macro_surprise_index', '—')}` · 增长 `{mq.get('growth_impulse', '—')}` · 通胀 `{mq.get('inflation_impulse', '—')}`",
        f"- **建议优先武器库**：`{', '.join(mq.get('favored_arsenal_etfs') or []) or '—'}`（{mq.get('caution_note', '')}）",
        "",
        "## 2. 当前实盘组合定量风险与欧拉贡献分解",
        f"- **60 日年化波动**：`{risk.get('ann_vol_pct', '—')}%` · **对 SPY Beta**：`{risk.get('beta_vs_spy', '—')}`",
        f"- **95% 单日 VaR / CVaR**：`${risk.get('var_95_1d_usd', '—')}` (`{risk.get('var_95_1d_pct', '—')}%`) / `${risk.get('cvar_95_1d_usd', '—')}` (`{risk.get('cvar_95_1d_pct', '—')}%`)",
        *(
            [f"- **{x['ticker']}**：权重 `{x['weight_pct']}%` · **欧拉风险贡献 `{x['risk_contrib_pct']}%`** · 单标年化波动 `{x['asset_vol_ann_pct']}%`" for x in eb]
            or ["- 无风险分解明细"]
        ),
        "",
        "## 3. 4 角色投委会辩论与 10 道硬风控裁决",
        f"- **CIO 裁决**：`{cio.get('mode', '—')}` · 风控状态 **`{vd.get('status', '—')}` (`{vd.get('checks_passed', 0)}/10`)**",
        f"- **核心逻辑**：{cio.get('thesis', '—')}",
        *(
            [f"- `{mm.get('role')}` → **{mm.get('stance')}** ({int(float(mm.get('conviction', 0))*100)}%)：{'；'.join((mm.get('key_points') or [])[:2])}" for mm in memos]
            or []
        ),
        "",
        "## 4. SEC 8-K 突发公告与多模型竞技场榜首",
        f"- **近 30 日官方 SEC 8-K**：扫描 `{s8k.get('tickers_scanned', 0)}` 只龙头，命中 `{len(s8k.get('events') or [])}` 条（高危 `{s8k.get('critical_count', 0)}` 条）",
        *(
            [f"- 竞技场 #{i+1} **{x['contestant_id']}**：净值 `${x['equity']:,.2f}` (`{x['return_pct']:+.2f}%`) · 合规率 `{x['compliance_rate_pct']}%`" for i, x in enumerate(lb[:5])]
            or ["- 等待竞技场首次排名"]
        ),
        "",
        "## 5. AI_CIO_DYNAMIC 自主进化策略引擎（vs 纯机械 X16_THERM）",
        *(
            [
                f"- **当前 Playbook 版本**：`v{evo.get('playbook_version', pb.get('version', 1))}` · 模式 `{(evo.get('latest_decision') or {}).get('mode', '—')}` · 硬风控 `{(evo.get('latest_decision') or {}).get('envelope_checks_passed', 0)}/10 {(evo.get('latest_decision') or {}).get('envelope_status', '—')}`",
                f"- **独立影子净值**：`${(evo.get('ledger') or {}).get('equity', 50000):,.2f}` (`{(evo.get('ledger') or {}).get('return_pct', 0):+.2f}%`) · **相对 X16 实时 Alpha**：`{(evo.get('vs_x16_comparison') or {}).get('live_alpha_pct', 0):+.2f}%`（主动偏离 `{(evo.get('latest_decision') or {}).get('deviation_vs_x16_pct', 0)}%`）",
                f"- **自主逻辑**：{(evo.get('latest_decision') or {}).get('thesis_zh', '—')}",
            ]
            if evo.get("latest_decision")
            else ["- 暂未初始化 AI_CIO_DYNAMIC"]
        ),
        "",
        "## 6. 三指数真实期权链 VRP 交易台 & Phase 42 TWAP 执行微结构",
        *(
            [
                f"- **期权影子净值**：`${(vrp.get('summary') or {}).get('nav', 50000):,.2f}` · 在仓 `{(vrp.get('summary') or {}).get('open_spreads_count', 0)}` 组 · 组合 Greeks：`Δ {(vrp.get('portfolio_greeks') or {}).get('net_delta', 0):+.2f}` / `Θ +${(vrp.get('portfolio_greeks') or {}).get('net_theta_usd_day', 0):.2f}/日` / `均胜率 POP {(vrp.get('portfolio_greeks') or {}).get('avg_pop_pct', '—')}%`",
            ]
            + [
                f"- **{ix.get('symbol')}**：现价 `${ix.get('price')}` · ATM IV `{ix.get('atm_iv_pct')}%` vs 20D RV `{ix.get('rv20_pct')}%` (VRP `{ix.get('vrp_spread_pct')}%`) · Put/Call 墙 `${ix.get('put_wall')}/${ix.get('call_wall')}` · `{ix.get('gate_reason')}`"
                for ix in (vrp.get("index_diagnostics") or [])
            ]
            if vrp.get("summary")
            else ["- 暂无期权 VRP 快照"]
        ),
        f"- **Phase 42 TWAP 执行规划**：`{(p3.get('execution_microstructure_plan') or {}).get('algo', 'TWAP_3SLICE_1005_1105_ET')}` · 预计单次调仓较 09:30 开盘省 `${(p3.get('execution_microstructure_plan') or {}).get('est_usd_saved_this_rebalance', 0):.2f}`（`+28.8 bps/笔` 经验基准）",
        "",
    ]
    brief_out.parent.mkdir(parents=True, exist_ok=True)
    brief_out.write_text("\n".join(lines), encoding="utf-8")
    return {"risk": risk, "brief_path": str(brief_out)}


def main() -> int:
    res = build_live_risk_and_daily_brief()
    rk = res["risk"]
    print(f"[OK] Live Euler Risk -> {LIVE_RISK_JSON} (vol={rk.get('ann_vol_pct')}%, VaR95=${rk.get('var_95_1d_usd')}, beta={rk.get('beta_vs_spy')}) & {DAILY_BRIEF_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
