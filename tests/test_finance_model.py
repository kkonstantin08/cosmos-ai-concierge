"""Tests for the unified financial, econometric, ESG, and GPU model (Task 5)."""

from __future__ import annotations

import json
import math

import pytest

from mvp.finance_model import (
    calculate_all_models,
    compute_calendar_payback_months,
    compute_drivers,
    compute_gpu_tokenomics,
    compute_hvac_model,
    compute_irr_annual_pct,
    compute_kiosk_model,
    compute_npv_mln,
    compute_sensitivity,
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
    assert base["adr_rub"] == pytest.approx(7_070.0)
    assert base["revenue_total_mln"] == pytest.approx(20_900.0)
    assert base["oibda_mln"] == pytest.approx(7_300.0)
    assert base["available_room_nights"] == 11_000 * 365
    assert base["occupied_room_nights"] == pytest.approx(4_015_000 * 0.674)
    assert base["occupied_rooms_daily"] == pytest.approx(7_414.0)
    expected_room_rev_mln = (11_000 * 365 * 0.674) * 7_070.0 / 1_000_000.0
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


def test_anderson_reputation_model_and_gop_flow_through() -> None:
    """Verify Cornell ln-ln reputation elasticities with k_ru damping and USALI GOP flow-through."""
    base = get_cosmos_2025_base()
    drivers = compute_drivers(k_ru=0.50)
    rep = drivers["reputation_anderson"]

    rel_gri = (88.0 / 86.0) - 1.0
    expected_d_adr = (1.0 + rel_gri) ** (0.89 * 0.50) - 1.0
    expected_d_occ = (1.0 + rel_gri) ** (0.54 * 0.50) - 1.0
    expected_d_revpar = (1.0 + expected_d_adr) * (1.0 + expected_d_occ) - 1.0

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
    """Verify OTA shift, ancillary upsell, FOT, and turnover formulas."""
    base = get_cosmos_2025_base()
    drivers = compute_drivers(k_ru=0.50)
    nights = base["occupied_room_nights"]

    ota = drivers["ota_channel_shift"]
    assert ota["net_comm_rate"] == pytest.approx(0.135)
    assert ota["savings_per_night_rub"] == pytest.approx(7_070.0 * 0.135)
    assert ota["shifted_nights"] == pytest.approx(nights * 0.40 * 0.085)
    assert ota["ota_ebitda_mln"] == pytest.approx(
        nights * 0.40 * 0.085 * 7_070.0 * 0.135 / 1_000_000.0
    )

    anc = drivers["ancillary_upsell"]
    assert anc["ancillary_s1_mln"] == pytest.approx(nights * 0.38 * 160.0 * 0.48 / 1_000_000.0)
    assert anc["ancillary_s2_mln"] == pytest.approx(nights * 0.50 * 175.0 * 0.50 / 1_000_000.0)

    labor = drivers["labor_and_turnover"]
    assert labor["fot_savings_mln"] == pytest.approx(73 * 65_000.0 * 12.0 / 1_000_000.0)
    assert labor["turnover_savings_mln"] == pytest.approx(
        336 * 0.80 * 0.35 * 302_000.0 / 1_000_000.0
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

    # Proportionality check against agent_16 11,000-room baseline and half-scale 3,250 rooms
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

    # С 7-го месяца (запуск собственного GPU-кластера) фиксированный OPEX ЦОД не масштабируется долей раскатки (~2%):
    # в месяце 7 S3 несет полный месячный OPEX своего кластера поверх масштабируемой доли -> выше S2, а в steady-state (мес. 36) ниже S2.
    s2_cf7 = s2["monthly_cashflows"][7]["opex_mln"]
    s3_cf7 = s3["monthly_cashflows"][7]["opex_mln"]
    s2_cf36 = s2["monthly_cashflows"][36]["opex_mln"]
    s3_cf36 = s3["monthly_cashflows"][36]["opex_mln"]
    assert s3_cf7 > s2_cf7
    assert s3_cf36 == pytest.approx(s3["opex_mln"] / 12.0)
    assert s3_cf36 < s2_cf36


def test_sensitivity_matrix_monotonicity() -> None:
    """Verify NPV rises with k_ru and falls with discount_rate for both S1 and S2."""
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
