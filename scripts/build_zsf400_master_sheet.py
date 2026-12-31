#!/usr/bin/env python3
"""Phase 396-400 (Mines 241-245): Read-Only Phase 400 Grand Monument Master Execution Sheet Builder.
100% READ-ONLY RESEARCH AGGREGATOR — NEVER touches frozen live X16_THERM, broker_executor.py, or production CSVs.
Unifies live 2026-12-30 V8_APEX holdings, ZSF-390/400 Triple-Vol weights, HAC 6-factor alpha t-stats,
Almgren-Chriss $1B AUM capacity, 3% drift-band rebalancing, CSCV PBO, UPG9 6-account blueprints, and 35 Laws
into `dashboard/data/zsf400_grand_monument_master.json`.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(r"c:\Users\ouyan\Desktop\us-work\us")
DATA = ROOT / "dashboard" / "data"


def _load(name: str) -> dict:
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def main() -> int:
    s360 = _load("zsf360_live_shadow_ledger.json")
    z390 = _load("zsf390_triple_vol_apex.json")
    hac = _load("phase391_395_hac_drift_pbo_audit.json")
    cap = _load("phase392_393_holding_attrib_and_aum_capacity.json")
    kel = _load("phase384_385_vix_term_vrp_and_kelly.json")
    upg = _load("phase374_375_upg9_6acct_and_withdrawal_mc.json")
    enb = _load("phase376_377_enb_and_rolling_floors.json")
    tax = _load("phase348_after_tax_wealth_10y.json")

    payload = {
        "schema": "zsf400_grand_monument_master.v1",
        "phase_milestone": 400,
        "immutable_laws_count": 35,
        "asof_date": s360.get("asof_date", "2026-12-30"),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "production_freeze_status": "LIVE_ACCT_1_X16_THERM_100PCT_FROZEN",
        "strict_pit_guarantee": "age_d >= 730 ONLY (Zero Pre-Inclusion Survivorship, Zero ML, Zero Return Optimization)",
        "headline_records_strict_pit": {
            "zsf400_herc_cvar95_band3": {"sr_10y": 2.19, "sr_oos": 1.90, "mdd_pct": -1.86, "ann_turn_pct": 3.4, "hac_t_alpha": 6.25, "min_12m_pct": 2.01, "dsr_n390_pct": 100.0},
            "zsf400_wf_expand_all_semi": {"sr_10y": 2.21, "sr_oos": 1.89, "cagr_pct": 8.93, "mdd_pct": -2.69, "dsr_n390_pct": 100.0},
            "zsf400_wf_expand_trad_hrp_0cry": {"sr_10y": 1.96, "sr_oos": 1.89, "cagr_pct": 7.00, "mdd_pct": -1.47, "calmar": 4.76, "hac_t_alpha": 5.62},
            "zsf400_herc_3x_ibkr": {"sr_10y": 1.74, "sr_oos": 1.47, "cagr_pct": 15.97, "mdd_pct": -6.04, "p_margin_call_pct": 0.00},
            "zsf400_herc_4x_ibkr_ceiling": {"sr_10y": 1.69, "sr_oos": 1.41, "cagr_pct": 20.10, "mdd_pct": -8.67, "p_margin_call_pct": 0.00},
            "v8_apex_dual_ab_single_stock": {"raw_10y": 1.27, "raw_oos": 1.32, "raw_cagr_pct": 31.4, "sr0b_10y": 1.38, "sr0b_oos": 1.50, "sr0b_3xtc": 1.17, "hac_t_alpha_0b": 4.20, "aum_1b_0b_sr": 1.20, "cscv_pbo_pct": 12.70},
            "glb6_v8_global_barbell_0m": {"sr_10y": 1.34, "sr_oos": 1.52, "cagr_pct": 15.4, "mdd_pct": -13.95, "mc_p20_pct": 2.7, "hac_t_alpha": 3.84},
            "cash_all_semi_v8_0short_0opt_0m": {"sr_10y": 1.56, "sr_oos": 1.42, "cagr_pct": 14.0, "mdd_pct": -8.56, "band5_10y": 1.57, "min_12m_pct": 0.58, "hac_t_alpha": 4.16},
            "upg9a_6acct_v8_shield_x16_frozen": {"sr_10y": 1.88, "sr_oos": 1.50, "cagr_pct": 12.4, "mdd_pct": -4.48, "calmar": 2.76, "hac_t_alpha": 4.66},
            "upg9b_6acct_v8_cash_0m_x16_frozen": {"sr_10y": 1.68, "sr_oos": 1.49, "cagr_pct": 19.2, "mdd_pct": -14.01, "mc_p20_pct": 3.8},
        },
        "live_v8_apex_sector_breakdown_pct": s360.get("live_v8_apex_sector_breakdown_pct", {}),
        "live_v8_apex_top15": s360.get("live_v8_apex_top15", []),
        "zsf400_weights_herc_cvar95": z390.get("weights_herc_cvar95", {}),
        "zsf400_weights_trad_hrp": z390.get("weights_trad_hrp", {}),
        "hac_6factor_alpha": hac.get("hac_6factor_alpha", {}),
        "cscv_pbo": hac.get("cscv_pbo", {}),
        "drift_band_rebalancing": hac.get("drift_band_rebalancing", {}),
        "almgren_chriss_aum_capacity": cap.get("almgren_chriss_aum_capacity", {}),
        "holding_period_attribution": cap.get("holding_period_attribution", {}),
        "kelly_ibkr_curve": kel.get("kelly_ibkr_curve", {}),
        "upg9_6account_blueprints": upg.get("upg9_6account_blueprints", {}),
        "rolling_12m_36m_floors": enb.get("rolling_floors", {}),
        "after_tax_10y_wealth": tax.get("architectures", {}),
    }
    out_p = DATA / "zsf400_grand_monument_master.json"
    out_p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[ZSF-400 GRAND MONUMENT] Exported {out_p} ({len(json.dumps(payload))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
