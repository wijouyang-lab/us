"""Unit tests for the read-only ZSF-1500 Multi-Scale Execution Blueprint Exporter."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.export_zsf1500_live_blueprint import build_zsf1500_blueprint, build_zsf2250_centennial_blueprint


def test_zsf1500_blueprint_schema_and_weights():
    bp = build_zsf1500_blueprint()
    assert bp["schema"] == "zsf1500_live_blueprint.v1"
    assert bp["phases_completed"] == 1500
    assert bp["immutable_laws_count"] == 85
    assert "X16_THERM" in bp["production_freeze_status"]

    hp = bp["headline_proofs"]
    assert hp["zsf1000_7p_10y_sr"] >= 2.55
    assert hp["zsf1100_ha50_blind_oos_sr"] >= 2.45
    assert hp["zsf1000_0opt_10y_sr"] >= 2.20
    assert hp["dsr_1500_7p_pct"] == 100.0
    assert hp["quarters_positive_7p"] == "40/40"
    assert hp["calendar_months_positive_7p"] == "12/12"
    assert hp["almgren_chriss_1b_aum_7p_sr"] >= 2.50

    sheets = bp["multiscale_execution_sheets"]
    assert len(sheets) == 4
    for key, tier in sheets.items():
        w_sum = sum(float(v) for v in tier["pillar_weights_pct"].values())
        assert 99.5 <= w_sum <= 100.5, f"{key} weights sum to {w_sum}"
        notional_sum = sum(float(v) for v in tier["pillar_notional_usd"].values())
        expected = tier["equity_capital_usd"] * tier["target_leverage"]
        assert abs(notional_sum - expected) / expected < 0.01

    eq = bp["live_2026_equity_holdings"]
    assert len(eq["us_v9_apex_top15_pct"]) == 15
    assert len(eq["us_pt_v2sym_top15_pct"]) == 15
    assert eq["avg_10y_overlap_pct"] < 20.0


def test_zsf2250_centennial_blueprint():
    bp = build_zsf2250_centennial_blueprint()
    assert bp["schema"] == "zsf2250_centennial_blueprint.v1"
    assert bp["phases_completed"] == 2250
    assert bp["immutable_laws_count"] == 100
    assert "X16_THERM" in bp["production_freeze_status"]
    hp = bp["headline_proofs"]
    assert hp["dsr_2250_7p_pct"] == 100.0
    assert hp["dsr_2250_ha50_pct"] == 100.0
    assert hp["live_2026_all_7_pillars_positive"] is True
    assert len(hp["live_2026_perfect_12of12_architectures"]) == 4
    assert len(bp["laws_95_to_100"]) == 6
    assert len(bp["laws_101_to_105"]) == 5
    assert hp["phase2500_fed_min_regime_sr_7p"] >= 2.10
    assert hp["phase2500_t_plus_5_retained_pct"] >= 94.0
    assert hp["phase2500_dsr_2500_7p_pct"] == 100.0
    assert hp["phase2500_glidepath_7pct_swr_surv"] >= 99.0
    assert len(bp["laws_106_to_111"]) == 6
    assert hp["phase3000_v9_strictly_monotonic"] is True
    assert hp["phase3000_v9_q5_minus_q1_ann_pct"] >= 8.0
    assert hp["phase3000_hoffstein_ha50_dispersion_sr"] <= 0.25
    assert hp["phase3000_hansen_spa_vs_spy_p"] <= 0.001
    assert hp["phase3000_dsr_3000_7p_pct"] == 100.0
    assert hp["phase3000_dsr_3000_ha50_pct"] == 100.0
    assert len(bp["laws_112_to_116"]) == 5
    assert hp["phase3500_megacap_top100_v9_oos"] >= 1.40
    assert hp["phase3500_zero_tech_v9_10y"] >= 1.05
    assert hp["phase3500_ha50_min_biennial_sr"] >= 1.35
    assert hp["phase3500_btc_zero_overnight_sr"] >= 1.80
    assert hp["phase3500_dsr_3500_7p_pct"] == 100.0
    assert hp["phase3500_dsr_3500_ha50_pct"] == 100.0
    assert len(bp["laws_117_to_121"]) == 5
    assert hp["phase4000_10f_unexplained_7p_pct"] >= 75.0
    assert hp["phase4000_ha50_pct_days_within_1pct_ath"] >= 98.0
    assert hp["phase4000_mintrl_7p_yrs"] <= 0.60
    assert hp["phase4000_dsr_4000_7p_pct"] == 100.0
    assert hp["phase4000_dsr_4000_ha50_pct"] == 100.0
    assert len(bp["laws_122_to_126"]) == 5
    assert hp["phase5000_panic_vix30_enb_7p"] >= 6.0
    assert hp["phase5000_annual_lazy_rebal_oos_sr"] >= 2.40
    assert hp["phase5000_dsr_5000_7p_pct"] == 100.0
    assert hp["phase5000_dsr_5000_ha50_pct"] == 100.0
    assert len(bp["laws_127_to_130"]) == 4
    assert hp["phase5600_fourzero_oos_record_sr"] >= 1.60
    assert hp["phase5600_fourzero_10y_record_sr"] >= 1.40
    assert hp["phase5600_v9_widebuf_trade_win_pct"] >= 70.0
    assert hp["phase5600_v9_widebuf_trade_rr"] >= 4.50
    assert len(bp["laws_131_to_133"]) == 3
    assert hp["phase6000_4z_wf4p_mdd_pct"] >= -5.5
    assert hp["phase6000_4z_wf4p_calmar"] >= 1.95
    assert hp["phase6000_4z_hansen_spa_vs_spy_p"] <= 0.05
    assert hp["phase6000_dsr_6000_7p_pct"] == 100.0
    assert hp["phase6000_dsr_6000_ha50_pct"] == 100.0
    assert len(bp["laws_134_to_137"]) == 4
    assert hp["phase7000_oplev_0mom_sr"] >= 0.85
    assert hp["phase7000_v9_intraday_alpha_sr"] >= 0.95
    assert hp["phase7000_dsr_7000_7p_pct"] == 100.0
    assert hp["phase7000_dsr_7000_ha50_pct"] == 100.0
    assert len(bp["laws_138_to_141"]) == 4
    assert hp["phase8000_pt_op_duo_oos_sr"] >= 1.25
    assert hp["phase8000_8p_ha50_mdd_pct"] >= -1.30
    assert hp["phase8000_4z_budget16_cagr_pct"] >= 18.0
    assert hp["phase8000_4z_budget20_cagr_pct"] >= 22.0
    assert hp["phase8000_ha50_4nightmares_all_pos"] is True
    assert hp["phase8000_dsr_8000_7p_pct"] == 100.0
    assert hp["phase8000_dsr_8000_ha50_pct"] == 100.0
    assert len(bp["laws_142_to_145"]) == 4
    assert hp["phase9000_herc_0opt_oos_sr"] >= 2.25
    assert hp["phase9000_herc_ha50_10y_sr"] >= 2.42
    assert hp["phase9000_rolling_1y_win_7p_pct"] == 100.0
    assert hp["phase9000_dsr_9000_7p_pct"] == 100.0
    assert len(bp["laws_146_to_150"]) == 5
    assert hp["phase10000_100y_8pct_surv_7p3x"] == 100.0
    assert hp["phase10000_100y_8pct_surv_4z16"] == 100.0
    assert hp["phase10000_ha50_monthly_win_pct"] >= 88.0
    assert hp["phase10000_0opt_monthly_rr"] >= 3.0
    assert hp["phase10000_dsr_10000_7p_pct"] == 100.0
    assert hp["phase10000_dsr_10000_ha50_pct"] == 100.0
    assert hp["phase10000_dsr_10000_0opt_pct"] >= 99.0
    assert len(bp["laws_151_to_158"]) == 8
    assert hp["phase11000_0opt_herc_25x_prime_oos"] >= 2.10
    assert hp["phase12000_graduation_20_80_oos_sr"] >= 2.05
    assert hp["phase12000_graduation_20_80_mdd_pct"] >= -4.80
    assert hp["phase12000_7p_pure_alpha_share_pct"] >= 65.0
    assert hp["phase12000_dsr_12000_7p_pct"] == 100.0
    assert hp["phase12000_dsr_12000_ha50_herc_pct"] == 100.0
    assert hp["phase12000_dsr_12000_0opt_herc_pct"] >= 99.0
    assert len(bp["laws_159_to_162"]) == 4
    assert hp["phase15000_7p3x_tm_gamma"] >= 0.40
    assert hp["phase15000_grad2080_gold_oz_mult"] >= 1.20
    assert hp["phase15000_4z20_gold_oz_mult"] >= 2.50
    assert hp["phase15000_dsr_15000_7p_pct"] == 100.0
    assert hp["phase15000_dsr_15000_ha50_herc_pct"] == 100.0
    assert hp["phase15000_dsr_15000_0opt_herc_pct"] >= 99.0
    assert len(bp["laws_163_to_166"]) == 4
    assert hp["phase18000_grad2080_7yr_min_pct"] >= 6.0
    assert hp["phase18000_4z16_freeze_sr"] >= 1.35
    assert hp["phase18000_4z16_us_taxable_usd"] >= 400000.0
    assert hp["phase18000_dsr_18000_7p_pct"] == 100.0
    assert hp["phase18000_dsr_18000_ha50_herc_pct"] == 100.0
    assert len(bp["laws_167_to_170"]) == 4
    assert hp["phase20000_6p_noe9_herc_oos_record"] >= 2.50
    assert hp["phase20000_0opt25_stag73_cum_pct"] >= 12.0
    assert hp["phase20000_dsr_20000_7p_pct"] == 100.0
    assert hp["phase20000_dsr_20000_ha50_herc_pct"] == 100.0
    assert hp["phase20000_dsr_20000_0opt_herc_pct"] >= 99.0
    assert len(bp["laws_171_to_183"]) == 13
    assert hp["phase22500_v9_ranklin_oos_sr"] >= 1.60
    assert hp["phase22500_4z16_vix_throttle_mdd"] >= -10.5
    assert hp["phase25000_ha50_herc_gain_to_pain"] >= 20.0
    assert hp["phase30000_7p_bayes_p_gt_1_0"] >= 95.0
    assert hp["phase30000_6p_herc_100bp_oos"] >= 2.50
    assert hp["phase30000_dsr_30000_7p_pct"] == 100.0
    assert hp["phase30000_dsr_30000_ha50_herc_pct"] == 100.0
    assert hp["phase30000_dsr_30000_0opt_herc_pct"] >= 99.0
    assert len(bp["laws_184_to_196"]) == 13
    assert hp["phase35000_6comm_top3_sr"] >= 0.55
    assert hp["phase40000_v9_noise50_retained_pct"] >= 85.0
    assert hp["phase40000_pt_noise50_retained_pct"] >= 85.0
    assert hp["phase50000_ha50_herc_vix_pos_deciles"] == 10
    assert hp["phase50000_grad2080_beat2xcpi_pct"] == 100.0
    assert hp["phase50000_dsr_50000_7p_pct"] == 100.0
    assert hp["phase50000_dsr_50000_ha50_herc_pct"] == 100.0
    assert hp["phase50000_dsr_50000_0opt_herc_pct"] >= 98.0
    assert len(bp["laws_197_to_200"]) == 4
    assert hp["phase60000_0opt25_ls_beats_12m_dca_pct"] >= 99.0
    assert hp["phase60000_grad2080_ls_worst1y_pct"] >= 3.0
    assert hp["phase60000_pt_2025_shock_pct"] >= 1.5
    assert hp["phase60000_dsr_60000_7p_pct"] == 100.0
    assert hp["phase60000_dsr_60000_ha50_herc_pct"] == 100.0
    assert hp["phase60000_dsr_60000_0opt_herc_pct"] >= 98.0
    assert len(bp["laws_201_to_215"]) == 15
    assert hp["phase70000_cross_iv_top2_sr"] >= 0.85
    assert hp["phase70000_dsr_70000_7p_pct"] == 100.0
    assert hp["phase85000_13f_fresh_add_oos_sr"] >= 0.65
    assert hp["phase85000_svxy_vvix_mdd_pct"] >= -3.5
    assert hp["phase85000_dsr_85000_7p_pct"] == 100.0
    assert hp["phase100000_4z2027d_calmar"] >= 1.80
    assert hp["phase100000_4z2027d_mdd_pct"] >= -9.5
    assert hp["phase100000_4z2027d_pos_years"] == "10/10"
    assert hp["phase100000_7p_orthogonality_pct"] >= 95.0
    assert hp["phase100000_7p_mintrl_99_yrs"] <= 1.2
    assert hp["phase100000_dsr_100000_7p_pct"] == 100.0
    assert hp["phase100000_dsr_100000_ha50_herc_pct"] >= 99.0
    assert hp["phase100000_dsr_100000_6p_herc_pct"] >= 99.0
    assert hp["phase100000_dsr_100000_0opt_herc_pct"] >= 96.5
    assert len(bp["laws_216_to_225"]) == 10
    assert hp["phase125000_etf_lazy_4z_sr"] >= 0.90
    assert hp["phase125000_4z2027d_opt7_cagr_pct"] >= 16.0
    assert hp["phase150000_6p_puregld_0crypto_oos_sr"] >= 2.50
    assert hp["phase150000_5p_puregld_0opt_0cry_oos_sr"] >= 2.20
    assert hp["phase150000_7p_puregld_mdd_pct"] >= -1.25
    assert hp["phase150000_dsr_150000_7p_pct"] >= 99.5
    assert hp["phase150000_dsr_150000_7p_ha50btc_pct"] >= 99.5
    assert hp["phase150000_dsr_150000_6p_puregld_pct"] >= 99.0
    assert len(bp["laws_226_to_235"]) == 10
    assert hp["phase175000_4z2027e_10y_sr"] >= 1.50
    assert hp["phase175000_4z2027d_100y_8pct_surv"] >= 95.0
    assert hp["phase200000_4z16_dbl25_calmar"] >= 1.90
    assert hp["phase200000_4z16_dbl25_oos_sr"] >= 1.60
    assert hp["phase200000_grad_0cry_oos_sr"] >= 2.15
    assert hp["phase200000_grad_0cry_calmar"] >= 3.00
    assert hp["phase200000_dsr_200000_7p_pct"] >= 99.5
    assert hp["phase200000_dsr_200000_7p_ha50btc_pct"] >= 99.5
    assert hp["phase200000_dsr_200000_6p_puregld_pct"] >= 98.5
    assert hp["phase200000_dsr_200000_0opt_ha50btc_pct"] >= 96.5
    assert len(bp["laws_236_to_245"]) == 10
    assert hp["phase250000_4z2027e_t2_calmar"] >= 2.00
    assert hp["phase250000_4z16_dbl_us_taxable_usd"] >= 340000.0
    assert hp["phase250000_7p_ha50_max_uw_days"] <= 90
    assert hp["phase300000_4z2027e_k12_calmar"] >= 1.90
    assert hp["phase300000_grad_0cry_min_yr_pct"] >= 6.0
    assert hp["phase300000_dsr_300000_7p_pct"] >= 99.5
    assert hp["phase300000_dsr_300000_7p_ha50btc_pct"] >= 99.5
    assert hp["phase300000_dsr_300000_6p_puregld_pct"] >= 98.5
    assert len(bp["laws_246_to_250"]) == 5
    assert hp["phase400000_4z2027e_vc12_calmar"] >= 2.00
    assert hp["phase400000_4z2027e_vc12_sr"] >= 1.52
    assert hp["phase400000_6p_rho75_loss3y_pct"] == 0.0
    assert hp["phase400000_dsr_400000_7p_pct"] >= 99.5
    assert hp["phase400000_dsr_400000_7p_ha50btc_pct"] >= 99.0
    assert hp["phase400000_dsr_400000_6p_puregld_pct"] >= 98.0
    assert len(bp["laws_251_to_255"]) == 5
    assert hp["phase500000_plateau_25pt_10of10_cnt"] == 25
    assert hp["phase500000_plateau_sr_min"] >= 1.48
    assert hp["phase500000_grad_6p_0cry_calmar"] >= 3.70
    assert hp["phase500000_grad_6p_0cry_oos_sr"] >= 2.30
    assert hp["phase500000_dsr_500000_7p_pct"] >= 99.5
    assert hp["phase500000_dsr_500000_7p_ha50btc_pct"] >= 99.0
    assert hp["phase500000_dsr_500000_6p_puregld_pct"] >= 98.0
    assert len(bp["laws_256_to_265"]) == 10
    assert hp["phase750000_4z_dual_30_10_sr"] >= 1.54
    assert hp["phase750000_4z_36m_pct_gt1"] == 100.0
    assert hp["phase750000_4z_36m_slope"] > 0.10
    assert hp["phase1000000_7p_nw_t_vs_spy"] >= 7.0
    assert hp["phase1000000_4z_nw_t_vs_dalio"] >= 5.0
    assert hp["phase1000000_7p_storm_sr"] >= 1.90
    assert hp["phase1000000_dsr_1m_7p_pct"] >= 99.5
    assert hp["phase1000000_dsr_1m_7p_ha50btc_pct"] >= 99.0
    assert hp["phase1000000_dsr_1m_6p_puregld_pct"] >= 97.5
    tiers = bp["interactive_tiers"]
    assert len(tiers) == 10
    for t in tiers:
        w_sum = sum(float(v) for v in t["weights_pct"].values())
        assert 99.5 <= w_sum <= 100.5, f"{t['id']} weights sum to {w_sum}"
