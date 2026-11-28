"""Tests for the unified financial, econometric, ESG, and GPU model."""

from __future__ import annotations

import json
import math

import pytest

from mvp.finance_model import (
    calculate_all_models,
    compute_breakeven_delta_gri,
    compute_calendar_payback_months,
    compute_drivers,
    compute_gpu_tokenomics,
    compute_hvac_model,
    compute_irr_annual_pct,
    compute_kiosk_model,
    compute_npv_mln,
    compute_sensitivity,
    derive_delta_gri,
    get_cosmos_2025_base,
    get_roadmap_phases,
)


def test_cosmos_2025_baseline_and_derived_metrics() -> None:
    """Verify Cosmos HG 2025 operational metrics and exact room revenue derivation."""
    base = get_cosmos_2025_base()
    assert base["hotels"] == 44
    assert base["rooms"] == 11_000
    assert base["occupancy"] == pytest.approx(0.674)
    assert base["revpar_rub"] == pytest.approx(4_765.0)
    assert base["adr_rub"] == pytest.approx(7_072.0)
    assert base["revenue_total_mln"] == pytest.approx(20_900.0)
    assert base["oibda_mln"] == pytest.approx(7_300.0)
    assert base["available_room_nights"] == 11_000 * 365
    assert base["occupied_room_nights"] == pytest.approx(4_015_000 * 0.674)
    assert base["occupied_rooms_daily"] == pytest.approx(7_414.0)
    expected_room_rev_mln = (11_000 * 365 * 0.674) * 7_072.0 / 1_000_000.0
    assert base["base_room_revenue_mln"] == pytest.approx(expected_room_rev_mln)


def test_roadmap_phases_exact_totals_and_match_s1_capex() -> None:
    """Verify 18-month rollout sums to exactly 44 hotels, 11,000 rooms, and 141.80M CAPEX."""
    phases = get_roadmap_phases()
    assert len(phases) == 4
    assert [p["phase"] for p in phases] == [0, 1, 2, 3]
    assert phases[0]["start_month"] == 1 and phases[-1]["end_month"] == 18
    assert sum(p["hotels_added"] for p in phases) == 44
    assert phases[1]["rooms_added"] == 263
    assert "143 н." in phases[1]["deliverables"]
    assert phases[2]["cumulative_rooms"] == 4_500
    assert sum(p["rooms_added"] for p in phases) == 11_000
    assert sum(p["capex_mln"] for p in phases) == pytest.approx(141.80)
    assert phases[-1]["cumulative_hotels"] == 44
    assert phases[-1]["cumulative_rooms"] == 11_000

    model = calculate_all_models()
    assert sum(p["capex_mln"] for p in model["roadmap_phases"]) == pytest.approx(
        model["scenarios"]["s1"]["capex_mln"]
    )


def test_mechanistic_delta_gri_and_no_review_gating() -> None:
    """ΔGRI выводится из фиксированной шкалы 86.0 (0.85*95 + 0.15*35) без review gating."""
    res = derive_delta_gri(
        guest_adoption_rate=0.35,
        alpha_ai=0.65,
        p_detect=0.50,
        p_recover_ref=0.60,
    )
    assert res["gri_base"] == pytest.approx(86.0)
    assert res["delta_gri_pp"] == pytest.approx(0.15 * 0.35 * 0.50 * 0.60 * (82.0 - 35.0))
    assert res["gri_target"] == pytest.approx(86.0 + res["delta_gri_pp"])
    assert res["review_gating_excluded"] is True

    res_hi = derive_delta_gri(
        guest_adoption_rate=0.35,
        alpha_ai=0.75,
        p_detect=0.50,
        p_recover_ref=0.60,
    )
    assert res_hi["delta_gri_pp"] == pytest.approx(res["delta_gri_pp"])

    res_ov1 = derive_delta_gri(alpha_ai=0.50, delta_gri_override=1.0)
    res_ov2 = derive_delta_gri(alpha_ai=0.75, delta_gri_override=1.0)
    assert res_ov1["delta_gri_pp"] == pytest.approx(1.0)
    assert res_ov2["delta_gri_pp"] == pytest.approx(1.0)


def test_anderson_reputation_model_and_gop_flow_through() -> None:
    """Verify Cornell ln-ln reputation elasticities with k_ru damping and USALI GOP flow-through."""
    base = get_cosmos_2025_base()
    drivers = compute_drivers(k_ru=0.50)
    rep = drivers["reputation_anderson"]

    expected_delta_gri = 0.15 * 0.35 * 0.50 * 0.60 * (82.0 - 35.0)
    rel_gri = ((86.0 + expected_delta_gri) / 86.0) - 1.0
    expected_d_adr = (1.0 + rel_gri) ** (0.89 * 0.50) - 1.0
    expected_d_occ = (1.0 + rel_gri) ** (0.54 * 0.50) - 1.0
    expected_d_revpar = (1.0 + expected_d_adr) * (1.0 + expected_d_occ) - 1.0

    assert rep["delta_gri_pp"] == pytest.approx(expected_delta_gri)
    assert rep["gri_target"] == pytest.approx(86.0 + expected_delta_gri)
    assert rep["rel_gri"] == pytest.approx(rel_gri)
    assert rep["delta_adr"] == pytest.approx(expected_d_adr)
    assert rep["delta_occ"] == pytest.approx(expected_d_occ)
    assert rep["delta_revpar"] == pytest.approx(expected_d_revpar)

    rev_adr = base["base_room_revenue_mln"] * expected_d_adr
    rev_occ = base["base_room_revenue_mln"] * (1.0 + expected_d_adr) * expected_d_occ
    assert rep["rev_adr_mln"] == pytest.approx(rev_adr)
    assert rep["rev_occ_mln"] == pytest.approx(rev_occ)
    assert rep["reputation_revenue_mln"] == pytest.approx(rev_adr + rev_occ)

    full_ebitda = 0.80 * rev_adr + 0.60 * rev_occ
    assert rep["reputation_ebitda_full_mln"] == pytest.approx(full_ebitda)
    assert rep["reputation_ebitda_s1_mln"] == pytest.approx(0.50 * full_ebitda)


def test_ota_ancillary_and_labor_drivers_derived_from_base_inputs() -> None:
    """Verify unified adoption-coupled OTA shift, ancillary upsell, FOT, and remaining-staff turnover."""
    base = get_cosmos_2025_base()
    drivers = compute_drivers(k_ru=0.50)
    nights = base["occupied_room_nights"]

    ota = drivers["ota_channel_shift"]
    expected_ota_shift = 0.35 * 0.24
    assert ota["shift_rate"] == pytest.approx(expected_ota_shift)
    assert ota["net_comm_rate"] == pytest.approx(0.135)
    assert ota["savings_per_night_rub"] == pytest.approx(7_072.0 * 0.135)
    assert ota["shifted_nights"] == pytest.approx(nights * 0.40 * expected_ota_shift)
    assert ota["ota_ebitda_mln"] == pytest.approx(
        nights * 0.40 * expected_ota_shift * 7_072.0 * 0.135 / 1_000_000.0
    )

    anc = drivers["ancillary_upsell"]
    assert anc["ancillary_s1_mln"] == pytest.approx(nights * 0.35 * 160.0 * 0.48 / 1_000_000.0)
    assert anc["ancillary_s2_mln"] == pytest.approx(nights * 0.47 * 175.0 * 0.50 / 1_000_000.0)

    labor = drivers["labor_and_turnover"]
    expected_fte = nights * 3.0 * (4.0 / 60.0) * 0.35 * 0.65 / 1850.0
    assert labor["fte_saved"] == pytest.approx(expected_fte)
    assert labor["fot_savings_mln"] == pytest.approx(expected_fte * 65_000.0 * 12.0 / 1_000_000.0)
    assert labor["turnover_savings_mln"] == pytest.approx(
        (336.0 - expected_fte) * 0.80 * 0.35 * 302_000.0 / 1_000_000.0
    )


def test_bottom_up_fte_remaining_turnover_and_overlap_haircut() -> None:
    """ФОТ выводится снизу вверх, текучесть считается от (336 - FTE_eff), haircut = 15%."""
    base = get_cosmos_2025_base()
    nights = base["occupied_room_nights"]
    drivers = compute_drivers()

    labor = drivers["labor_and_turnover"]
    expected_fte = nights * 3.0 * (4.0 / 60.0) * 0.35 * 0.65 / 1850.0
    assert labor["fte_saved"] == pytest.approx(expected_fte)
    assert labor["remaining_headcount"] == pytest.approx(336.0 - expected_fte)
    expected_turnover = (336.0 - expected_fte) * 0.80 * 0.35 * 302_000.0 / 1_000_000.0
    assert labor["turnover_savings_mln"] == pytest.approx(expected_turnover)

    drivers_hi_ai = compute_drivers(alpha_ai=0.75)
    assert drivers_hi_ai["labor_and_turnover"]["fte_saved"] == pytest.approx(expected_fte)
    assert drivers_hi_ai["ancillary_upsell"]["ancillary_s1_mln"] == pytest.approx(
        drivers["ancillary_upsell"]["ancillary_s1_mln"]
    )

    rep_s1 = drivers["reputation_anderson"]["reputation_ebitda_s1_mln"]
    rep_full = drivers["reputation_anderson"]["reputation_ebitda_full_mln"]
    ota = drivers["ota_channel_shift"]["ota_ebitda_mln"]
    anc_s1 = drivers["ancillary_upsell"]["ancillary_s1_mln"]
    anc_s2 = drivers["ancillary_upsell"]["ancillary_s2_mln"]
    assert drivers["overlap_haircut_s1_mln"] == pytest.approx(-0.15 * (rep_s1 + ota + anc_s1))
    assert drivers["overlap_haircut_s2_mln"] == pytest.approx(-0.15 * (rep_full + ota + anc_s2))

    drivers_haircut_labor = compute_drivers(haircut_include_labor=True)
    labor_tot = drivers_haircut_labor["labor_and_turnover"]["total_labor_ebitda_mln"]
    assert drivers_haircut_labor["overlap_haircut_s1_mln"] == pytest.approx(
        -0.15 * (rep_s1 + ota + anc_s1 + labor_tot)
    )


def test_hvac_payback_cloud_opex_and_breakeven() -> None:
    """Smart HVAC окупается ~4.5 года; S1 раскладывает облако 24.18M; проверяется безубыточность."""
    hvac = compute_hvac_model(eligible_rooms=6_500, eligible_hotels=26)
    assert hvac["net_savings_mln"] == pytest.approx(hvac["total_savings_mln"] - 9.50)
    assert 4.2 <= hvac["payback_years"] <= 4.8

    model = calculate_all_models()
    s1 = model["scenarios"]["s1"]
    s2 = model["scenarios"]["s2"]
    assert s1["opex_breakdown_mln"]["cloud_llm_api_rf"] == pytest.approx(
        model["gpu_tokenomics"]["cloud_annual_mln"]
    )
    assert s1["opex_breakdown_mln"]["platform_support_24_7"] == pytest.approx(
        28.50 - model["gpu_tokenomics"]["cloud_annual_mln"]
    )
    assert s2["opex_breakdown_mln"]["cloud_llm_api_rf"] == pytest.approx(
        model["gpu_tokenomics"]["cloud_annual_mln"]
    )

    for scen in (s1, s2, model["scenarios"]["s3"]):
        assert set(scen["assumption_band"].keys()) == {"pessimistic", "base", "optimistic"}
        assert (
            scen["assumption_band"]["pessimistic"]["npv_3y_mln"]
            < scen["assumption_band"]["base"]["npv_3y_mln"]
            < scen["assumption_band"]["optimistic"]["npv_3y_mln"]
        )

    be = compute_breakeven_delta_gri()
    assert be["scenarios"]["s1"]["breakeven_delta_gri_pp"] == pytest.approx(0.0)
    assert be["scenarios"]["s1"]["already_profitable_at_zero"] is True
    assert be["scenarios"]["s1"]["npv_at_zero_delta_gri_mln"] > 0.0
    assert be["scenarios"]["s2"]["breakeven_delta_gri_pp"] > 0.0
    assert be["scenarios"]["s2"]["npv_at_zero_delta_gri_mln"] < 0.0
    assert be["stress_cases"]["pessimistic_band"]["scenarios"]["s1"]["breakeven_delta_gri_pp"] > 0.0
    assert be["stress_cases"]["zero_labor_low_comm"]["scenarios"]["s1"]["breakeven_delta_gri_pp"] > 0.0
    assert be["stress_cases"]["base_zero_labor"]["scenarios"]["s1"]["already_profitable_at_zero"] is True
    assert be["stress_cases"]["base_zero_labor"]["scenarios"]["s1"]["breakeven_delta_gri_pp"] == pytest.approx(0.0)
    assert be["stress_cases"]["base_zero_labor"]["scenarios"]["s1"]["npv_at_zero_delta_gri_mln"] == pytest.approx(
        38.70, abs=0.15
    )


def test_smart_hvac_restricted_to_6500_eligible_rooms_and_proportional() -> None:
    """Verify Smart HVAC excludes legacy riser buildings and scales linearly in savings and CO2."""
    hvac_6500 = compute_hvac_model(eligible_rooms=6_500, eligible_hotels=26)
    assert hvac_6500["eligible_rooms"] == 6_500
    assert hvac_6500["eligible_hotels"] == 26
    assert hvac_6500["excluded_rooms"] == 4_500
    assert hvac_6500["capex_mln"] == pytest.approx(131.95)
    assert hvac_6500["heat_saved_gcal"] == pytest.approx(6_500 * (10_972.2 / 11_000.0))
    assert hvac_6500["elec_saved_ths_kwh"] == pytest.approx(6_500 * (4_687.0 / 11_000.0))
    assert hvac_6500["heat_savings_mln"] == pytest.approx(18.47818227, rel=1e-5)
    assert hvac_6500["elec_savings_mln"] == pytest.approx(20.49497273, rel=1e-5)
    assert hvac_6500["total_savings_mln"] == pytest.approx(
        hvac_6500["heat_savings_mln"] + hvac_6500["elec_savings_mln"]
    )
    assert hvac_6500["co2_total_tons"] == pytest.approx(2_656.10726, rel=1e-4)

    hvac_11000 = compute_hvac_model(eligible_rooms=11_000)
    assert hvac_11000["heat_saved_gcal"] == pytest.approx(10_972.2)
    assert hvac_11000["elec_saved_ths_kwh"] == pytest.approx(4_687.0)
    assert hvac_11000["total_savings_mln"] == pytest.approx(65.95405, rel=1e-5)
    assert hvac_11000["co2_total_tons"] == pytest.approx(4_494.95075, rel=1e-4)

    hvac_half = compute_hvac_model(eligible_rooms=3_250)
    assert hvac_half["total_savings_mln"] == pytest.approx(0.5 * hvac_6500["total_savings_mln"])
    assert hvac_half["co2_total_tons"] == pytest.approx(0.5 * hvac_6500["co2_total_tons"])
    assert hvac_half["co2_scope1_tons"] == pytest.approx(0.5 * hvac_6500["co2_scope1_tons"])
    assert hvac_half["co2_scope2_tons"] == pytest.approx(0.5 * hvac_6500["co2_scope2_tons"])


def test_kiosks_and_gpu_tokenomics_at_real_674_occupancy() -> None:
    """Verify kiosk budget (88 units) and GPU TCO tokenomics at 67.4% occupancy and 60% cache."""
    kiosks = compute_kiosk_model()
    assert kiosks["kiosks_count"] == 88
    assert kiosks["capex_mln"] == pytest.approx(101.20)
    assert kiosks["opex_mln"] == pytest.approx(8.20)

    gpu = compute_gpu_tokenomics()
    days_per_month = 365.0 / 12.0
    assert gpu["days_per_month"] == pytest.approx(days_per_month)
    assert gpu["occupied_rooms_daily"] == pytest.approx(7_414.0)
    assert gpu["total_turns_per_day"] == pytest.approx(155_694.0)
    assert gpu["llm_turns_per_day"] == pytest.approx(62_277.6)
    assert gpu["llm_requests_per_month"] == pytest.approx(62_277.6 * days_per_month)
    assert gpu["total_api_calls_per_month"] == pytest.approx(62_277.6 * days_per_month * 1.15)
    assert gpu["cloud_annual_mln"] == pytest.approx(
        62_277.6 * days_per_month * 1.15 * 0.925 * 12.0 / 1e6
    )
    assert gpu["gpu_count"] == 12
    assert gpu["active_gpus"] == 8
    assert gpu["standby_gpus"] == 4
    assert gpu["capex_mln"] == pytest.approx(35.29)
    assert gpu["own_monthly_opex_mln"] == pytest.approx(1.0435591, rel=1e-4)
    assert gpu["annual_opex_savings_mln"] == pytest.approx(
        gpu["cloud_annual_mln"] - gpu["own_annual_opex_mln"]
    )
    assert gpu["annual_opex_savings_mln"] > 10.0
    assert 30.0 < gpu["gpu_payback_months"] < 45.0


def test_all_three_scenarios_accounting_invariants_and_dcf() -> None:
    """Verify USALI accounting identities, 36m phased DCF, NPV, IRR, and payback realism."""
    model = calculate_all_models()
    oibda_2025 = model["cosmos_2025"]["oibda_mln"]

    s1, s2, s3 = (
        model["scenarios"]["s1"],
        model["scenarios"]["s2"],
        model["scenarios"]["s3"],
    )

    assert s1["capex_mln"] == pytest.approx(141.80)
    assert s2["capex_mln"] == pytest.approx(141.80 + 101.20 + 131.95)
    assert s3["capex_mln"] == pytest.approx(s2["capex_mln"] + 35.29 + 12.00)

    for scenario in (s1, s2, s3):
        assert scenario["net_cf_runrate_mln"] == pytest.approx(
            scenario["gross_ebitda_mln"] - scenario["opex_mln"]
        )
        assert sum(scenario["ebitda_breakdown_mln"].values()) == pytest.approx(
            scenario["gross_ebitda_mln"]
        )
        assert sum(scenario["capex_breakdown_mln"].values()) == pytest.approx(
            scenario["capex_mln"]
        )
        assert sum(scenario["opex_breakdown_mln"].values()) == pytest.approx(
            scenario["opex_mln"]
        )
        cfs = scenario["monthly_cashflows"]
        assert len(cfs) == 37
        assert sum(row["capex_mln"] for row in cfs) == pytest.approx(scenario["capex_mln"])

        expected_rr_pb = scenario["capex_mln"] / scenario["net_cf_runrate_mln"] * 12.0
        assert scenario["payback_runrate_months"] == pytest.approx(expected_rr_pb)
        assert scenario["payback_calendar_months"] >= 12.0
        assert scenario["payback_calendar_months"] > scenario["payback_runrate_months"]
        assert 0.0 < scenario["irr_annual_pct"] < 300.0
        assert scenario["gross_ebitda_mln"] < 0.15 * oibda_2025
        assert scenario["npv_3y_mln"] > 0.0

        raw_cfs = [row["net_cf_mln"] for row in cfs]
        npv_at_irr = compute_npv_mln(raw_cfs, discount_rate=scenario["irr_annual_pct"] / 100.0)
        assert npv_at_irr == pytest.approx(0.0, abs=1e-4)


def test_scenario_3_lower_opex_and_separate_partner_gmv() -> None:
    """Verify Scenario 3 lowers OPEX via own GPU cluster and separates partner GMV from EBITDA."""
    model = calculate_all_models()
    s1, s2, s3 = (
        model["scenarios"]["s1"],
        model["scenarios"]["s2"],
        model["scenarios"]["s3"],
    )

    assert s3["opex_mln"] < s2["opex_mln"]
    assert s1["partner_ecosystem_gmv_mln"] == 0.0
    assert s2["partner_ecosystem_gmv_mln"] == 0.0
    assert s3["partner_ecosystem_gmv_mln"] == pytest.approx(1_120.0)
    assert s3["gross_ebitda_mln"] == pytest.approx(s2["gross_ebitda_mln"] + 68.50)
    assert s3["gross_ebitda_mln"] < s3["partner_ecosystem_gmv_mln"]

    s2_cf7 = s2["monthly_cashflows"][7]["opex_mln"]
    s3_cf7 = s3["monthly_cashflows"][7]["opex_mln"]
    s2_cf36 = s2["monthly_cashflows"][36]["opex_mln"]
    s3_cf36 = s3["monthly_cashflows"][36]["opex_mln"]
    assert s3_cf7 > s2_cf7
    assert s3_cf36 == pytest.approx(s3["opex_mln"] / 12.0)
    assert s3_cf36 < s2_cf36


def test_sensitivity_matrix_monotonicity_and_expanded_grids() -> None:
    """Verify NPV monotonicity and expanded sensitivity grids (ΔGRI × α_AI, k_labor, haircut, lag)."""
    sens = compute_sensitivity()
    assert sens["k_ru_values"] == [0.25, 0.50, 0.75]
    assert sens["discount_rates"] == [0.16, 0.18, 0.20]
    assert len(sens["records"]) == 18

    for scen in ("s1", "s2"):
        grid = sens[scen]
        for r_key in ("0.16", "0.18", "0.20"):
            assert grid["0.25"][r_key]["npv_3y_mln"] < grid["0.50"][r_key]["npv_3y_mln"]
            assert grid["0.50"][r_key]["npv_3y_mln"] < grid["0.75"][r_key]["npv_3y_mln"]
        for k_key in ("0.25", "0.50", "0.75"):
            assert grid[k_key]["0.16"]["npv_3y_mln"] > grid[k_key]["0.18"]["npv_3y_mln"]
            assert grid[k_key]["0.18"]["npv_3y_mln"] > grid[k_key]["0.20"]["npv_3y_mln"]
            for r_key in ("0.16", "0.18", "0.20"):
                assert grid[k_key][r_key]["npv_3y_mln"] > 0.0
                assert 0.0 < grid[k_key][r_key]["irr_annual_pct"] < 300.0

    # ΔGRI × α_AI: override ΔGRI does not re-scale by α_AI; α_AI >= 0.65 saturates caps
    ga = sens["delta_gri_x_alpha_ai"]
    assert ga["delta_gri_values"] == [0.0, 0.5, 1.0, 1.5, 2.0]
    assert ga["alpha_ai_values"] == [0.50, 0.65, 0.75]
    assert ga["s1"]["1.0"]["0.50"]["npv_3y_mln"] < ga["s1"]["1.0"]["0.65"]["npv_3y_mln"]
    assert ga["s1"]["1.0"]["0.65"]["npv_3y_mln"] == pytest.approx(
        ga["s1"]["1.0"]["0.75"]["npv_3y_mln"]
    )

    # ΔGRI × k_labor: ΔGRI=0.0 at k_labor=1.00 is explicitly included
    gk = sens["delta_gri_x_k_labor"]
    assert gk["k_labor_values"] == [0.25, 0.50, 1.00]
    assert gk["s1"]["0.0"]["1.00"]["npv_3y_mln"] > 0.0
    assert gk["s2"]["0.0"]["1.00"]["npv_3y_mln"] < 0.0

    # Haircut sensitivity (10 / 15 / 25%) and stabilization lag (1 / 2 / 4 months)
    hc = sens["overlap_haircut"]
    assert hc["haircut_values"] == [0.10, 0.15, 0.25]
    assert (
        hc["s1"]["0.10"]["npv_3y_mln"]
        > hc["s1"]["0.15"]["npv_3y_mln"]
        > hc["s1"]["0.25"]["npv_3y_mln"]
    )
    assert hc["include_labor_stress"]["s1"]["0.25"]["npv_3y_mln"] < hc["s1"]["0.25"]["npv_3y_mln"]

    lag = sens["stabilization_lag"]
    assert lag["stabilization_lag_values"] == [1, 2, 4]
    assert (
        lag["s1"]["1"]["npv_3y_mln"]
        > lag["s1"]["2"]["npv_3y_mln"]
        > lag["s1"]["4"]["npv_3y_mln"]
    )

    # p_detect, OTA conversion, ancillary upsell, and combined commercial stress
    pd_sens = sens["p_detect"]
    assert pd_sens["p_detect_values"] == [0.25, 0.50, 0.60]
    assert pd_sens["s1"]["0.25"]["delta_gri_pp"] == pytest.approx(
        0.15 * 0.35 * 0.25 * 0.60 * (82.0 - 35.0)
    )
    assert pd_sens["s2"]["0.25"]["npv_3y_mln"] == pytest.approx(9.75, abs=0.2)
    assert pd_sens["s1"]["0.25"]["npv_3y_mln"] < pd_sens["s1"]["0.50"]["npv_3y_mln"]

    ota_sens = sens["ota_conversion"]
    assert ota_sens["ota_conversion_values"] == [0.00, 0.12, 0.24]
    assert ota_sens["s1"]["0.00"]["npv_3y_mln"] < ota_sens["s1"]["0.12"]["npv_3y_mln"] < ota_sens["s1"]["0.24"]["npv_3y_mln"]
    assert ota_sens["s2"]["0.00"]["npv_3y_mln"] < 0.0

    anc_sens = sens["k_ancillary"]
    assert anc_sens["k_ancillary_values"] == [0.00, 0.50, 1.00]
    assert anc_sens["s1"]["0.00"]["npv_3y_mln"] < anc_sens["s1"]["0.50"]["npv_3y_mln"] < anc_sens["s1"]["1.00"]["npv_3y_mln"]
    assert anc_sens["s2"]["0.50"]["npv_3y_mln"] < 0.0

    comm_stress = sens["commercial_stress"]
    assert comm_stress["ota_012_anc_050_zero_gri"]["s1"]["npv_3y_mln"] == pytest.approx(10.6, abs=0.2)
    assert comm_stress["ota_012_anc_050_zero_gri"]["s2"]["npv_3y_mln"] < -100.0
    assert comm_stress["ota_012_anc_050_zero_gri"]["s3"]["npv_3y_mln"] < -50.0
    assert comm_stress["base_k_labor_zero_zero_gri"]["s1"]["npv_3y_mln"] == pytest.approx(38.7, abs=0.2)

    # Parameterized compute_drivers for OTA & ancillary
    d_zero = compute_drivers(ota_repeat_direct_conversion=0.0, k_ancillary=0.0)
    assert d_zero["ota_channel_shift"]["ota_ebitda_mln"] == pytest.approx(0.0)
    assert d_zero["ancillary_upsell"]["ancillary_s1_mln"] == pytest.approx(0.0)
    assert d_zero["ancillary_upsell"]["ancillary_s2_mln"] == pytest.approx(0.0)


def test_validation_rejects_invalid_inputs_and_is_json_serializable() -> None:
    """Verify strict validation of booleans, non-finite floats, ranges, and JSON round-trip."""
    with pytest.raises(ValueError):
        calculate_all_models(k_ru=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        calculate_all_models(k_ru=-0.1)
    with pytest.raises(ValueError):
        calculate_all_models(discount_rate=math.nan)
    with pytest.raises(ValueError):
        calculate_all_models(discount_rate=1.2)
    with pytest.raises(ValueError):
        derive_delta_gri(alpha_ai=1.5)
    with pytest.raises(ValueError):
        compute_drivers(k_labor=1.2)
    with pytest.raises(ValueError):
        compute_drivers(ota_repeat_direct_conversion=-0.05)
    with pytest.raises(ValueError):
        compute_drivers(k_ancillary=-0.1)
    with pytest.raises(ValueError):
        compute_hvac_model(eligible_rooms=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_hvac_model(eligible_rooms=-1)
    with pytest.raises(ValueError):
        compute_hvac_model(eligible_rooms=11_001)
    with pytest.raises(ValueError):
        compute_irr_annual_pct([10.0, 20.0, 30.0])
    with pytest.raises(ValueError):
        compute_calendar_payback_months([-100.0, 10.0, 10.0])

    payload = calculate_all_models()
    serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    restored = json.loads(serialized)
    assert restored["scenarios"]["s1"]["capex_mln"] == pytest.approx(141.80)

    gpu_full_cache = compute_gpu_tokenomics(cache_hit_rate=1.0)
    json.dumps(gpu_full_cache, ensure_ascii=False, allow_nan=False)
    assert gpu_full_cache["annual_opex_savings_mln"] < 0.0
    assert gpu_full_cache["gpu_payback_years"] is None
    assert gpu_full_cache["gpu_payback_months"] is None
