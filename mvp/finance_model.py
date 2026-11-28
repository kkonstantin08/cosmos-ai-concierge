"""Unified financial, econometric, ESG (Smart HVAC), and GPU tokenomics model.

Implements the Single Source of Truth calculator for the Cosmos Hotel Group
AI Concierge project under USALI 12th Revised Edition accounting discipline:
- Cosmos Hotel Group 2025 operational baseline (44 hotels, 11,000 rooms)
- 18-month phased IT Core rollout schedule (exact sum: 141.80M RUB)
- Unified guest adoption & AI autonomy (alpha_AI) coupled across:
  * Mechanistic ΔGRI derivation without review gating
  * Anderson (2012, Cornell ln-ln) reputation elasticity with RF damping k_RU
    and USALI GOP flow-through (80% price / 60% occupancy)
  * OTA channel disintermediation & ancillary upsell
  * Bottom-up front-desk FTE savings and remaining-headcount turnover savings
  * Expert overlap_haircut on overlapping commercial revenue channels
- Smart HVAC retrofit & GHG Scope 1/2 model restricted to 6,500 eligible rooms
- Sovereign 12x NVIDIA L40S 48GB GPU cluster tokenomics vs RF cloud LLM API
- 36-month phased DCF, NPV, bisection IRR, calendar payback, assumption bands,
  break-even ΔGRI, and multi-dimensional sensitivity matrices
"""

from __future__ import annotations

import json
import math
from typing import Any


# ---------------------------------------------------------------------------
# Explicit Base Assumptions (Zero Hidden Adjustments / No Reverse-Fitting)
# ---------------------------------------------------------------------------

COSMOS_HOTELS: int = 44
COSMOS_ROOMS: int = 11_000  # Year-end 2025 room stock (>11,000 rooms; ~10% YoY expansion)
COSMOS_OCCUPANCY: float = 0.674  # Reported 2025 occupancy (+2 p.p. YoY per 15.04.2026 release)
COSMOS_REVPAR_RUB: float = 4_765.0  # Reported 2025 RevPAR (+11% YoY vs 4,297 RUB in 2024 per Cosmos HG release)
COSMOS_ADR_RUB: float = 7_072.0  # Reported 2025 ADR (+8% YoY vs 6,549 RUB in 2024 per Cosmos HG release)
COSMOS_REVENUE_TOTAL_MLN: float = 20_900.0
COSMOS_OIBDA_MLN: float = 7_300.0
DAYS_PER_YEAR: int = 365

ROADMAP_PHASE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "phase": 0,
        "name": "Фаза 0: R&D и коннекторы",
        "months": "1–3",
        "start_month": 1,
        "end_month": 3,
        "hotels_added": 0,
        "rooms_added": 0,
        "capex_mln": 18.2,
        "deliverables": (
            "R&D, коннекторы 1С:Отель / TravelLine / Opera FIAS, "
            "движок CRI v2, аттестация 152-ФЗ"
        ),
    },
    {
        "phase": 1,
        "name": "Фаза 1: Контрастный пилот",
        "months": "4–6",
        "start_month": 4,
        "end_month": 6,
        "hotels_added": 2,
        "rooms_added": 263,
        "capex_mln": 24.5,
        "deliverables": (
            "Контрастный пилот IT Core (Cosmos Smart Семеновская 120 н. + "
            "Cosmos Collection Изумрудный Лес 143 н.)"
        ),
    },
    {
        "phase": 2,
        "name": "Фаза 2: Кластер Москва",
        "months": "7–12",
        "start_month": 7,
        "end_month": 12,
        "hotels_added": 12,
        "rooms_added": 4_237,
        "capex_mln": 48.6,
        "deliverables": (
            "Масштабирование IT Core на кластер Москва (включая ГК «Космос» ВДНХ 1 777 н.)"
        ),
    },
    {
        "phase": 3,
        "name": "Фаза 3: Регионы РФ",
        "months": "13–18",
        "start_month": 13,
        "end_month": 18,
        "hotels_added": 30,
        "rooms_added": 6_500,
        "capex_mln": 50.5,
        "deliverables": "Полное тиражирование платформы на региональные отели сети РФ",
    },
)

# Unified guest adoption & AI autonomy reference assumptions (pre-fixed)
GUEST_ADOPTION_RATE_DEFAULT: float = 0.35
ALPHA_AI_REF: float = 0.65

# Mechanistic ΔGRI scale (no review gating) and Anderson (2012) elasticities
GRI_POS_SHARE: float = 0.85
GRI_POS_SCORE: float = 95.0
GRI_NEG_SHARE: float = 0.15
GRI_NEG_SCORE: float = 35.0
GRI_RECOVERED_SCORE: float = 82.0
GRI_DETECT_RATE_DEFAULT: float = 0.50
GRI_RECOVER_REF_DEFAULT: float = 0.60
GRI_BASE_SCORE: float = GRI_POS_SHARE * GRI_POS_SCORE + GRI_NEG_SHARE * GRI_NEG_SCORE

ANDERSON_BETA_ADR: float = 0.89
ANDERSON_BETA_OCC: float = 0.54
GOP_MARGIN_ADR: float = 0.80
GOP_MARGIN_OCC: float = 0.60
S1_REPUTATION_CAPTURE_SHARE: float = 0.50

# OTA channel disintermediation (coupled to guest_adoption_rate)
OTA_CHANNEL_SHARE: float = 0.40
OTA_REPEAT_DIRECT_CONVERSION: float = 0.24
OTA_GROSS_COMMISSION: float = 0.18
ACQUIRING_COST_RATE: float = 0.015
LOYALTY_COST_RATE: float = 0.030

# Ancillary upsell (Scenario 1 digital vs Scenario 2-3 digital + kiosks)
ANCILLARY_S1_UPLIFT_RUB: float = 160.0
ANCILLARY_S1_GOP_MARGIN: float = 0.48
ANCILLARY_S2_KIOSK_INCREMENT_MAX: float = 0.65
ANCILLARY_S2_KIOSK_INCREMENT: float = 0.12
ANCILLARY_S2_UPLIFT_RUB: float = 175.0
ANCILLARY_S2_GOP_MARGIN: float = 0.50

# Bottom-up labor optimization & remaining-headcount turnover reduction
ROUTINE_DESK_REQUESTS_PER_ROOM_DAY: float = 3.0
AVG_HANDLING_MINUTES_SAVED: float = 4.0
PRODUCTIVE_HOURS_PER_FTE_YEAR: float = 1850.0
MAX_ROUTINE_HEADCOUNT_SHARE: float = 0.35
LABOR_MONTHLY_COST_RUB: float = 65_000.0
FRONT_DESK_HEADCOUNT: int = 336
BASE_TURNOVER_RATE: float = 0.80
TURNOVER_REDUCTION_RATE: float = 0.35
REPLACEMENT_COST_RUB: float = 302_000.0

# Commercial channel overlap haircut (expert assumption, not empirical)
OVERLAP_HAIRCUT_DEFAULT: float = 0.15

# Assumption bands derived strictly from causal chain parameter ranges
ASSUMPTION_PROFILES: dict[str, dict[str, float]] = {
    "pessimistic": {
        "guest_adoption_rate": 0.25,
        "alpha_ai": 0.50,
        "p_detect": 0.45,
        "p_recover_ref": 0.50,
        "k_ru": 0.25,
        "k_labor": 0.50,
        "overlap_haircut": 0.25,
    },
    "base": {
        "guest_adoption_rate": 0.35,
        "alpha_ai": 0.65,
        "p_detect": 0.50,
        "p_recover_ref": 0.60,
        "k_ru": 0.50,
        "k_labor": 1.00,
        "overlap_haircut": 0.15,
    },
    "optimistic": {
        "guest_adoption_rate": 0.50,
        "alpha_ai": 0.75,
        "p_detect": 0.60,
        "p_recover_ref": 0.70,
        "k_ru": 0.75,
        "k_labor": 1.00,
        "overlap_haircut": 0.10,
    },
}

# Smart HVAC norms (network 11,000-room physical base)
HVAC_ELIGIBLE_ROOMS_DEFAULT: int = 6_500
HVAC_ELIGIBLE_HOTELS_DEFAULT: int = 26
HVAC_HEAT_BASE_NETWORK_GCAL: float = 46_550.0
HVAC_HEAT_SAVED_NETWORK_GCAL: float = 10_972.2
HVAC_ELEC_BASE_NETWORK_THS_KWH: float = 16_562.0
HVAC_ELEC_SAVED_NETWORK_THS_KWH: float = 4_687.0
HVAC_HEAT_TARIFF_RUB_PER_GCAL: float = 2_850.0
HVAC_ELEC_TARIFF_RUB_PER_THS_KWH: float = 7_400.0
HVAC_BOILER_SCOPE1_SHARE: float = 0.25
HVAC_CHP_SCOPE2_SHARE: float = 0.75
CO2_BOILER_TONS_PER_GCAL: float = 0.235
CO2_CHP_TONS_PER_GCAL: float = 0.260
CO2_ELEC_TONS_PER_KWH: float = 0.000365
HVAC_ROOM_RETROFIT_CAPEX_RUB: float = 18_500.0
HVAC_BMS_GATEWAY_CAPEX_RUB: float = 450_000.0
HVAC_ANNUAL_OPEX_MLN: float = 9.50

# Cosmos Kiosk Pro rollout across 44 hotels
KIOSKS_PER_HOTEL: int = 2
KIOSK_UNIT_CAPEX_MLN: float = 1.15
KIOSK_ANNUAL_OPEX_MLN: float = 8.20

# GPU cluster BOM and Cloud API tokenomics (67.4% occupancy)
GPU_CONTACTS_PER_OCCUPIED_ROOM_DAY: float = 6.0
GPU_TURNS_PER_CONTACT: float = 3.5
GPU_CACHE_HIT_RATE_DEFAULT: float = 0.60
DAYS_PER_MONTH: float = 365.0 / 12.0
GPU_RAG_OVERHEAD_FACTOR: float = 1.15
CLOUD_PROMPT_TOKENS: int = 1_200
CLOUD_COMPLETION_TOKENS: int = 250
CLOUD_COST_PER_CALL_RUB: float = 0.925

GPU_SERVERS_COUNT: int = 3
GPU_COUNT: int = 12
GPU_ACTIVE_COUNT: int = 8
GPU_STANDBY_COUNT: int = 4
GPU_SERVER_UNIT_RUB: float = 2_800_000.0
GPU_CARD_UNIT_RUB: float = 1_750_000.0
GPU_SWITCH_BUNDLE_RUB: float = 2_200_000.0
GPU_NVME_COUNT: int = 12
GPU_NVME_UNIT_RUB: float = 95_000.0
GPU_OS_SECURITY_PER_SERVER_RUB: float = 350_000.0
GPU_COMMISSIONING_RUB: float = 1_500_000.0

GPU_COLOCATION_MONTHLY_RUB: float = 210_000.0
GPU_CLUSTER_IT_POWER_KW: float = 5.2
GPU_DC_PUE: float = 1.35
GPU_HOURS_PER_MONTH: float = 730.0
GPU_POWER_TARIFF_RUB_KWH: float = 8.50
GPU_MLOPS_MONTHLY_RUB: float = 650_000.0
GPU_SLA_MONTHLY_RUB: float = 140_000.0

# Scenario OPEX / Partner Synergy parameters
IT_CORE_ANNUAL_OPEX_MLN: float = 28.50
PARTNER_GATEWAYS_CAPEX_MLN: float = 12.00
PARTNER_API_OPEX_MLN: float = 3.50

PARTNER_SYNERGY_SPECS: tuple[dict[str, Any], ...] = (
    {
        "partner": "ГК «МЕДСИ»",
        "segment": "Телемедицина, чекапы и wellness-программы",
        "gmv_mln": 280.0,
        "cosmos_take_rate": 0.075,
    },
    {
        "partner": "Агрохолдинг «Степь»",
        "segment": "Farm-to-Table поставки F&B и гастрономия",
        "gmv_mln": 300.0,
        "cosmos_take_rate": 0.050,
    },
    {
        "partner": "Bronevik B2B",
        "segment": "Корпоративное бронирование и MICE-лиды",
        "gmv_mln": 340.0,
        "cosmos_take_rate": 0.045,
    },
    {
        "partner": "Ozon fresh",
        "segment": "Коммерческое партнерство: экспресс-доставка в номера",
        "gmv_mln": 200.0,
        "cosmos_take_rate": 0.086,
    },
)

# 36-month phased DCF configuration
DEFAULT_DISCOUNT_RATE: float = 0.18
DCF_HORIZON_MONTHS: int = 36
STABILIZATION_LAG_MONTHS: int = 2
ROLLOUT_OPEX_FIXED_FLOOR: float = 0.35
HARDWARE_DEPLOY_START_MONTH: int = 4
HARDWARE_DEPLOY_END_MONTH: int = 18
S3_INFRA_ACTIVATION_MONTH: int = 7


# ---------------------------------------------------------------------------
# Strict Input Validation Helpers
# ---------------------------------------------------------------------------


def _require_non_bool_int(
    value: Any,
    name: str,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
) -> int:
    """Validate an integer argument, explicitly rejecting booleans and out-of-range values."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    if min_value is not None and value < min_value:
        raise ValueError(f"{name} must be >= {min_value}, got {value}")
    if max_value is not None and value > max_value:
        raise ValueError(f"{name} must be <= {max_value}, got {value}")
    return value


def _require_finite_float(
    value: Any,
    name: str,
    *,
    min_value: float | None = None,
    max_value: float | None = None,
    strict_min: bool = False,
) -> float:
    """Validate a finite numeric argument, rejecting booleans, NaN, Inf, and bad ranges."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be finite, got {value}")
    if min_value is not None:
        if strict_min and fval <= min_value:
            raise ValueError(f"{name} must be > {min_value}, got {fval}")
        if not strict_min and fval < min_value:
            raise ValueError(f"{name} must be >= {min_value}, got {fval}")
    if max_value is not None and fval > max_value:
        raise ValueError(f"{name} must be <= {max_value}, got {fval}")
    return fval


def _require_bool(value: Any, name: str) -> bool:
    """Validate a strict boolean argument."""
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean, got {type(value).__name__}")
    return value


# ---------------------------------------------------------------------------
# Core Building Blocks
# ---------------------------------------------------------------------------


def get_cosmos_2025_base() -> dict[str, Any]:
    """Return Cosmos Hotel Group 2025 operational and financial baseline."""
    available_room_nights = COSMOS_ROOMS * DAYS_PER_YEAR
    occupied_room_nights = available_room_nights * COSMOS_OCCUPANCY
    occupied_rooms_daily = COSMOS_ROOMS * COSMOS_OCCUPANCY
    base_room_revenue_mln = occupied_room_nights * COSMOS_ADR_RUB / 1_000_000.0
    other_revenue_mln = COSMOS_REVENUE_TOTAL_MLN - base_room_revenue_mln
    oibda_margin_pct = COSMOS_OIBDA_MLN / COSMOS_REVENUE_TOTAL_MLN * 100.0

    return {
        "hotels": COSMOS_HOTELS,
        "rooms": COSMOS_ROOMS,
        "occupancy": COSMOS_OCCUPANCY,
        "revpar_rub": COSMOS_REVPAR_RUB,
        "adr_rub": COSMOS_ADR_RUB,
        "revenue_total_mln": COSMOS_REVENUE_TOTAL_MLN,
        "oibda_mln": COSMOS_OIBDA_MLN,
        "oibda_margin_pct": oibda_margin_pct,
        "available_room_nights": available_room_nights,
        "occupied_room_nights": occupied_room_nights,
        "occupied_rooms_daily": occupied_rooms_daily,
        "base_room_revenue_mln": base_room_revenue_mln,
        "other_revenue_mln": other_revenue_mln,
    }


def get_roadmap_phases() -> list[dict[str, Any]]:
    """Return the 18-month IT Core deployment roadmap across all 44 hotels and 11,000 rooms."""
    phases: list[dict[str, Any]] = []
    cum_hotels = 0
    cum_rooms = 0
    cum_capex = 0.0
    for spec in ROADMAP_PHASE_SPECS:
        cum_hotels += int(spec["hotels_added"])
        cum_rooms += int(spec["rooms_added"])
        cum_capex += float(spec["capex_mln"])
        phases.append(
            {
                "phase": int(spec["phase"]),
                "name": str(spec["name"]),
                "months": str(spec["months"]),
                "start_month": int(spec["start_month"]),
                "end_month": int(spec["end_month"]),
                "hotels_added": int(spec["hotels_added"]),
                "rooms_added": int(spec["rooms_added"]),
                "cumulative_hotels": cum_hotels,
                "cumulative_rooms": cum_rooms,
                "capex_mln": float(spec["capex_mln"]),
                "cumulative_capex_mln": cum_capex,
                "deliverables": str(spec["deliverables"]),
            }
        )
    return phases


def compute_hvac_model(
    eligible_rooms: int = HVAC_ELIGIBLE_ROOMS_DEFAULT,
    eligible_hotels: int | None = None,
) -> dict[str, Any]:
    """Calculate Smart HVAC energy savings, Scope 1/2 CO2 reduction, CAPEX, and payback.

    Restricted by default to the 6,500 fan-coil/BMS rooms across 26 hotels, excluding
    legacy 1970s central-riser buildings (such as GK Cosmos VDNH).
    """
    rooms = _require_non_bool_int(
        eligible_rooms,
        "eligible_rooms",
        min_value=0,
        max_value=COSMOS_ROOMS,
    )
    if eligible_hotels is None:
        if rooms == HVAC_ELIGIBLE_ROOMS_DEFAULT:
            hotels_count: float = float(HVAC_ELIGIBLE_HOTELS_DEFAULT)
        else:
            avg_rooms_per_hotel = COSMOS_ROOMS / COSMOS_HOTELS
            hotels_count = rooms / avg_rooms_per_hotel
    else:
        hotels_int = _require_non_bool_int(
            eligible_hotels,
            "eligible_hotels",
            min_value=0,
            max_value=COSMOS_HOTELS,
        )
        hotels_count = float(hotels_int)

    heat_base_per_room_gcal = HVAC_HEAT_BASE_NETWORK_GCAL / COSMOS_ROOMS
    heat_saving_pct = HVAC_HEAT_SAVED_NETWORK_GCAL / HVAC_HEAT_BASE_NETWORK_GCAL
    heat_saved_per_room_gcal = HVAC_HEAT_SAVED_NETWORK_GCAL / COSMOS_ROOMS

    elec_base_per_room_ths_kwh = HVAC_ELEC_BASE_NETWORK_THS_KWH / COSMOS_ROOMS
    elec_saving_pct = HVAC_ELEC_SAVED_NETWORK_THS_KWH / HVAC_ELEC_BASE_NETWORK_THS_KWH
    elec_saved_per_room_ths_kwh = HVAC_ELEC_SAVED_NETWORK_THS_KWH / COSMOS_ROOMS

    heat_saved_gcal = rooms * heat_saved_per_room_gcal
    elec_saved_ths_kwh = rooms * elec_saved_per_room_ths_kwh

    heat_savings_mln = heat_saved_gcal * HVAC_HEAT_TARIFF_RUB_PER_GCAL / 1_000_000.0
    elec_savings_mln = elec_saved_ths_kwh * HVAC_ELEC_TARIFF_RUB_PER_THS_KWH / 1_000_000.0
    total_savings_mln = heat_savings_mln + elec_savings_mln

    co2_scope1_tons = (
        heat_saved_gcal * HVAC_BOILER_SCOPE1_SHARE * CO2_BOILER_TONS_PER_GCAL
    )
    co2_scope2_heat_tons = (
        heat_saved_gcal * HVAC_CHP_SCOPE2_SHARE * CO2_CHP_TONS_PER_GCAL
    )
    co2_scope2_elec_tons = elec_saved_ths_kwh * 1_000.0 * CO2_ELEC_TONS_PER_KWH
    co2_scope2_tons = co2_scope2_heat_tons + co2_scope2_elec_tons
    co2_total_tons = co2_scope1_tons + co2_scope2_tons

    rooms_capex_mln = rooms * HVAC_ROOM_RETROFIT_CAPEX_RUB / 1_000_000.0
    gateways_capex_mln = hotels_count * HVAC_BMS_GATEWAY_CAPEX_RUB / 1_000_000.0
    capex_mln = rooms_capex_mln + gateways_capex_mln

    net_savings_mln = total_savings_mln - HVAC_ANNUAL_OPEX_MLN
    payback_years: float | None = (
        capex_mln / net_savings_mln if net_savings_mln > 0.0 else None
    )

    return {
        "total_network_rooms": COSMOS_ROOMS,
        "eligible_rooms": rooms,
        "eligible_hotels": int(hotels_count) if hotels_count.is_integer() else hotels_count,
        "excluded_rooms": COSMOS_ROOMS - rooms,
        "heat_base_per_room_gcal": heat_base_per_room_gcal,
        "heat_saving_pct": heat_saving_pct,
        "heat_saved_per_room_gcal": heat_saved_per_room_gcal,
        "heat_tariff_rub_per_gcal": HVAC_HEAT_TARIFF_RUB_PER_GCAL,
        "heat_saved_gcal": heat_saved_gcal,
        "heat_savings_mln": heat_savings_mln,
        "elec_base_per_room_ths_kwh": elec_base_per_room_ths_kwh,
        "elec_saving_pct": elec_saving_pct,
        "elec_saved_per_room_ths_kwh": elec_saved_per_room_ths_kwh,
        "elec_tariff_rub_per_ths_kwh": HVAC_ELEC_TARIFF_RUB_PER_THS_KWH,
        "elec_saved_ths_kwh": elec_saved_ths_kwh,
        "elec_savings_mln": elec_savings_mln,
        "total_savings_mln": total_savings_mln,
        "hvac_ebitda_mln": total_savings_mln,
        "net_savings_mln": net_savings_mln,
        "payback_years": payback_years,
        "co2_scope1_tons": co2_scope1_tons,
        "co2_scope2_heat_tons": co2_scope2_heat_tons,
        "co2_scope2_elec_tons": co2_scope2_elec_tons,
        "co2_scope2_tons": co2_scope2_tons,
        "co2_total_tons": co2_total_tons,
        "room_retrofit_capex_rub": HVAC_ROOM_RETROFIT_CAPEX_RUB,
        "hotel_bms_gateway_capex_rub": HVAC_BMS_GATEWAY_CAPEX_RUB,
        "rooms_capex_mln": rooms_capex_mln,
        "gateways_capex_mln": gateways_capex_mln,
        "capex_mln": capex_mln,
        "opex_mln": HVAC_ANNUAL_OPEX_MLN,
    }


def compute_kiosk_model(
    hotels: int = COSMOS_HOTELS,
    kiosks_per_hotel: int = KIOSKS_PER_HOTEL,
) -> dict[str, Any]:
    """Calculate Cosmos Kiosk Pro fleet sizing, CAPEX, and annual OPEX."""
    hotels_val = _require_non_bool_int(hotels, "hotels", min_value=0)
    per_hotel_val = _require_non_bool_int(kiosks_per_hotel, "kiosks_per_hotel", min_value=0)
    kiosks_count = hotels_val * per_hotel_val
    capex_mln = kiosks_count * KIOSK_UNIT_CAPEX_MLN
    opex_scale = kiosks_count / (COSMOS_HOTELS * KIOSKS_PER_HOTEL)
    return {
        "hotels": hotels_val,
        "kiosks_per_hotel": per_hotel_val,
        "kiosks_count": kiosks_count,
        "unit_capex_mln": KIOSK_UNIT_CAPEX_MLN,
        "capex_mln": capex_mln,
        "opex_mln": KIOSK_ANNUAL_OPEX_MLN * opex_scale,
    }


def compute_gpu_tokenomics(
    rooms: int = COSMOS_ROOMS,
    occupancy: float = COSMOS_OCCUPANCY,
    cache_hit_rate: float = GPU_CACHE_HIT_RATE_DEFAULT,
) -> dict[str, Any]:
    """Compare Cloud API vs sovereign 12x NVIDIA L40S 48GB cluster (N+1 in MWS DC)."""
    rooms_val = _require_non_bool_int(rooms, "rooms", min_value=1)
    occ_val = _require_finite_float(occupancy, "occupancy", min_value=0.0, max_value=1.0, strict_min=True)
    cache_val = _require_finite_float(cache_hit_rate, "cache_hit_rate", min_value=0.0, max_value=1.0)

    occupied_rooms_daily = rooms_val * occ_val
    total_turns_per_day = (
        occupied_rooms_daily * GPU_CONTACTS_PER_OCCUPIED_ROOM_DAY * GPU_TURNS_PER_CONTACT
    )
    llm_turns_per_day = total_turns_per_day * (1.0 - cache_val)
    llm_requests_per_month = llm_turns_per_day * DAYS_PER_MONTH
    total_api_calls_per_month = llm_requests_per_month * GPU_RAG_OVERHEAD_FACTOR

    cloud_monthly_mln = total_api_calls_per_month * CLOUD_COST_PER_CALL_RUB / 1_000_000.0
    cloud_annual_mln = cloud_monthly_mln * 12.0

    servers_rub = GPU_SERVERS_COUNT * GPU_SERVER_UNIT_RUB
    gpus_rub = GPU_COUNT * GPU_CARD_UNIT_RUB
    switches_rub = GPU_SWITCH_BUNDLE_RUB
    nvme_rub = GPU_NVME_COUNT * GPU_NVME_UNIT_RUB
    os_sec_rub = GPU_SERVERS_COUNT * GPU_OS_SECURITY_PER_SERVER_RUB
    commissioning_rub = GPU_COMMISSIONING_RUB
    capex_mln = (
        servers_rub + gpus_rub + switches_rub + nvme_rub + os_sec_rub + commissioning_rub
    ) / 1_000_000.0

    power_monthly_rub = (
        GPU_CLUSTER_IT_POWER_KW * GPU_DC_PUE * GPU_HOURS_PER_MONTH * GPU_POWER_TARIFF_RUB_KWH
    )
    own_monthly_rub = (
        GPU_COLOCATION_MONTHLY_RUB
        + power_monthly_rub
        + GPU_MLOPS_MONTHLY_RUB
        + GPU_SLA_MONTHLY_RUB
    )
    own_monthly_opex_mln = own_monthly_rub / 1_000_000.0
    own_annual_opex_mln = own_monthly_opex_mln * 12.0

    annual_opex_savings_mln = cloud_annual_mln - own_annual_opex_mln
    if annual_opex_savings_mln > 0.0:
        gpu_payback_years: float | None = capex_mln / annual_opex_savings_mln
        gpu_payback_months: float | None = gpu_payback_years * 12.0
    else:
        gpu_payback_years = None
        gpu_payback_months = None

    return {
        "rooms": rooms_val,
        "occupancy": occ_val,
        "occupied_rooms_daily": occupied_rooms_daily,
        "contacts_per_occupied_room_day": GPU_CONTACTS_PER_OCCUPIED_ROOM_DAY,
        "turns_per_contact": GPU_TURNS_PER_CONTACT,
        "total_turns_per_day": total_turns_per_day,
        "cache_hit_rate": cache_val,
        "llm_turns_per_day": llm_turns_per_day,
        "days_per_month": DAYS_PER_MONTH,
        "llm_requests_per_month": llm_requests_per_month,
        "rag_overhead_factor": GPU_RAG_OVERHEAD_FACTOR,
        "total_api_calls_per_month": total_api_calls_per_month,
        "prompt_tokens_avg": CLOUD_PROMPT_TOKENS,
        "completion_tokens_avg": CLOUD_COMPLETION_TOKENS,
        "cloud_cost_per_call_rub": CLOUD_COST_PER_CALL_RUB,
        "cloud_monthly_mln": cloud_monthly_mln,
        "cloud_annual_mln": cloud_annual_mln,
        "cluster_topology": "12x NVIDIA L40S 48GB (3x4 GPU: 8 Active + 4 Standby N+1, ЦОД MWS)",
        "servers_count": GPU_SERVERS_COUNT,
        "gpu_count": GPU_COUNT,
        "active_gpus": GPU_ACTIVE_COUNT,
        "standby_gpus": GPU_STANDBY_COUNT,
        "capex_breakdown_mln": {
            "servers_2u_3x": servers_rub / 1_000_000.0,
            "nvidia_l40s_12x": gpus_rub / 1_000_000.0,
            "switches_100gbe": switches_rub / 1_000_000.0,
            "nvme_ssd_12x": nvme_rub / 1_000_000.0,
            "astra_fstek_licenses": os_sec_rub / 1_000_000.0,
            "commissioning": commissioning_rub / 1_000_000.0,
        },
        "capex_mln": capex_mln,
        "opex_monthly_breakdown_rub": {
            "colocation": GPU_COLOCATION_MONTHLY_RUB,
            "electricity_pue_135": power_monthly_rub,
            "mlops_sre_1_5_fte": GPU_MLOPS_MONTHLY_RUB,
            "hardware_sla_24_7": GPU_SLA_MONTHLY_RUB,
        },
        "own_monthly_opex_mln": own_monthly_opex_mln,
        "own_annual_opex_mln": own_annual_opex_mln,
        "annual_opex_savings_mln": annual_opex_savings_mln,
        "gpu_payback_years": gpu_payback_years,
        "gpu_payback_months": gpu_payback_months,
    }


def compute_partner_synergy() -> dict[str, Any]:
    """Compute Scenario 3 AFK Sistema & commercial partner commissions and separate GMV."""
    partners: list[dict[str, Any]] = []
    total_gmv_mln = 0.0
    total_ebitda_mln = 0.0
    for spec in PARTNER_SYNERGY_SPECS:
        gmv = float(spec["gmv_mln"])
        take_rate = float(spec["cosmos_take_rate"])
        ebitda = gmv * take_rate
        total_gmv_mln += gmv
        total_ebitda_mln += ebitda
        partners.append(
            {
                "partner": str(spec["partner"]),
                "segment": str(spec["segment"]),
                "gmv_mln": gmv,
                "cosmos_take_rate": take_rate,
                "cosmos_ebitda_mln": ebitda,
            }
        )
    return {
        "partners": partners,
        "partner_ecosystem_gmv_mln": total_gmv_mln,
        "partner_ebitda_mln": total_ebitda_mln,
        "partner_gateways_capex_mln": PARTNER_GATEWAYS_CAPEX_MLN,
        "partner_api_opex_mln": PARTNER_API_OPEX_MLN,
    }


def derive_delta_gri(
    guest_adoption_rate: float = GUEST_ADOPTION_RATE_DEFAULT,
    alpha_ai: float = ALPHA_AI_REF,
    p_detect: float = GRI_DETECT_RATE_DEFAULT,
    p_recover_ref: float = GRI_RECOVER_REF_DEFAULT,
    delta_gri_override: float | None = None,
) -> dict[str, Any]:
    """Derive ΔGRI purely from in-stay Golden 15 Minutes service recovery (no review gating).

    When ``delta_gri_override`` is provided, it is returned directly without extra
    multiplication by ``alpha_ai`` or ``guest_adoption_rate``.
    """
    adoption_val = _require_finite_float(
        guest_adoption_rate, "guest_adoption_rate", min_value=0.0, max_value=1.0
    )
    alpha_val = _require_finite_float(alpha_ai, "alpha_ai", min_value=0.0, max_value=1.0)
    p_detect_val = _require_finite_float(p_detect, "p_detect", min_value=0.0, max_value=1.0)
    p_recover_ref_val = _require_finite_float(
        p_recover_ref, "p_recover_ref", min_value=0.0, max_value=1.0
    )

    gri_base = GRI_POS_SHARE * GRI_POS_SCORE + GRI_NEG_SHARE * GRI_NEG_SCORE
    alpha_scale = min(1.0, alpha_val / ALPHA_AI_REF)
    p_recover = p_recover_ref_val * alpha_scale

    if delta_gri_override is not None:
        delta_gri_pp = _require_finite_float(
            delta_gri_override,
            "delta_gri_override",
            min_value=0.0,
            max_value=100.0 - gri_base,
        )
        is_override = True
    else:
        delta_gri_pp = (
            GRI_NEG_SHARE
            * adoption_val
            * p_detect_val
            * p_recover
            * (GRI_RECOVERED_SCORE - GRI_NEG_SCORE)
        )
        is_override = False

    gri_target = gri_base + delta_gri_pp
    return {
        "gri_base": gri_base,
        "gri_target": gri_target,
        "delta_gri_pp": delta_gri_pp,
        "guest_adoption_rate": adoption_val,
        "alpha_ai": alpha_val,
        "alpha_scale": alpha_scale,
        "p_detect": p_detect_val,
        "p_recover_ref": p_recover_ref_val,
        "p_recover": p_recover,
        "gri_pos_share": GRI_POS_SHARE,
        "gri_pos_score": GRI_POS_SCORE,
        "gri_neg_share": GRI_NEG_SHARE,
        "gri_neg_score": GRI_NEG_SCORE,
        "gri_recovered_score": GRI_RECOVERED_SCORE,
        "is_override": is_override,
        "review_gating_excluded": True,
    }


def compute_drivers(
    k_ru: float = 0.50,
    eligible_hvac_rooms: int = HVAC_ELIGIBLE_ROOMS_DEFAULT,
    eligible_hvac_hotels: int | None = None,
    guest_adoption_rate: float = GUEST_ADOPTION_RATE_DEFAULT,
    alpha_ai: float = ALPHA_AI_REF,
    p_detect: float = GRI_DETECT_RATE_DEFAULT,
    p_recover_ref: float = GRI_RECOVER_REF_DEFAULT,
    k_labor: float = 1.0,
    overlap_haircut: float = OVERLAP_HAIRCUT_DEFAULT,
    delta_gri_override: float | None = None,
    haircut_include_labor: bool = False,
    ota_repeat_direct_conversion: float = OTA_REPEAT_DIRECT_CONVERSION,
    k_ancillary: float = 1.0,
) -> dict[str, Any]:
    """Compute all operational, econometric, ESG, and GPU drivers from unified assumptions."""
    k_ru_val = _require_finite_float(k_ru, "k_ru", min_value=0.0, max_value=2.0)
    adoption_val = _require_finite_float(
        guest_adoption_rate, "guest_adoption_rate", min_value=0.0, max_value=1.0
    )
    alpha_val = _require_finite_float(alpha_ai, "alpha_ai", min_value=0.0, max_value=1.0)
    p_detect_val = _require_finite_float(p_detect, "p_detect", min_value=0.0, max_value=1.0)
    p_recover_ref_val = _require_finite_float(
        p_recover_ref, "p_recover_ref", min_value=0.0, max_value=1.0
    )
    k_labor_val = _require_finite_float(k_labor, "k_labor", min_value=0.0, max_value=1.0)
    haircut_val = _require_finite_float(
        overlap_haircut, "overlap_haircut", min_value=0.0, max_value=1.0
    )
    haircut_labor_flag = _require_bool(haircut_include_labor, "haircut_include_labor")
    ota_conv_val = _require_finite_float(
        ota_repeat_direct_conversion, "ota_repeat_direct_conversion", min_value=0.0, max_value=1.0
    )
    k_anc_val = _require_finite_float(k_ancillary, "k_ancillary", min_value=0.0, max_value=2.0)

    base = get_cosmos_2025_base()
    occupied_nights = float(base["occupied_room_nights"])
    base_room_revenue_mln = float(base["base_room_revenue_mln"])

    # 1. Mechanistic ΔGRI -> Anderson (Cornell ln-ln) reputation effect + USALI GOP flow-through
    gri_info = derive_delta_gri(
        guest_adoption_rate=adoption_val,
        alpha_ai=alpha_val,
        p_detect=p_detect_val,
        p_recover_ref=p_recover_ref_val,
        delta_gri_override=delta_gri_override,
    )
    gri_base = float(gri_info["gri_base"])
    gri_target = float(gri_info["gri_target"])
    delta_gri_pp = float(gri_info["delta_gri_pp"])

    rel_gri = (gri_target / gri_base) - 1.0
    delta_adr = (1.0 + rel_gri) ** (ANDERSON_BETA_ADR * k_ru_val) - 1.0
    delta_occ = (1.0 + rel_gri) ** (ANDERSON_BETA_OCC * k_ru_val) - 1.0
    delta_revpar = (1.0 + delta_adr) * (1.0 + delta_occ) - 1.0

    rev_adr_mln = base_room_revenue_mln * delta_adr
    rev_occ_mln = base_room_revenue_mln * (1.0 + delta_adr) * delta_occ
    reputation_revenue_mln = rev_adr_mln + rev_occ_mln

    reputation_ebitda_full_mln = (
        GOP_MARGIN_ADR * rev_adr_mln + GOP_MARGIN_OCC * rev_occ_mln
    )
    reputation_ebitda_s1_mln = S1_REPUTATION_CAPTURE_SHARE * reputation_ebitda_full_mln

    reputation_anderson = {
        "gri_base": gri_base,
        "gri_target": gri_target,
        "delta_gri_pp": delta_gri_pp,
        "rel_gri": rel_gri,
        "beta_adr": ANDERSON_BETA_ADR,
        "beta_occ": ANDERSON_BETA_OCC,
        "k_ru": k_ru_val,
        "delta_adr": delta_adr,
        "delta_occ": delta_occ,
        "delta_revpar": delta_revpar,
        "rev_adr_mln": rev_adr_mln,
        "rev_occ_mln": rev_occ_mln,
        "reputation_revenue_mln": reputation_revenue_mln,
        "gop_margin_adr": GOP_MARGIN_ADR,
        "gop_margin_occ": GOP_MARGIN_OCC,
        "reputation_ebitda_full_mln": reputation_ebitda_full_mln,
        "s1_capture_share": S1_REPUTATION_CAPTURE_SHARE,
        "reputation_ebitda_s1_mln": reputation_ebitda_s1_mln,
        "gri_derivation": gri_info,
    }

    # 2. OTA channel disintermediation (coupled to guest_adoption_rate)
    net_comm_rate = OTA_GROSS_COMMISSION - ACQUIRING_COST_RATE - LOYALTY_COST_RATE
    savings_per_night_rub = COSMOS_ADR_RUB * net_comm_rate
    ota_nights = occupied_nights * OTA_CHANNEL_SHARE
    ota_shift_rate = adoption_val * ota_conv_val
    shifted_nights = ota_nights * ota_shift_rate
    ota_ebitda_mln = shifted_nights * savings_per_night_rub / 1_000_000.0

    ota_channel_shift = {
        "ota_share": OTA_CHANNEL_SHARE,
        "guest_adoption_rate": adoption_val,
        "repeat_direct_conversion": ota_conv_val,
        "shift_rate": ota_shift_rate,
        "ota_commission": OTA_GROSS_COMMISSION,
        "acquiring_cost": ACQUIRING_COST_RATE,
        "loyalty_cost": LOYALTY_COST_RATE,
        "net_comm_rate": net_comm_rate,
        "adr_rub": COSMOS_ADR_RUB,
        "savings_per_night_rub": savings_per_night_rub,
        "ota_nights": ota_nights,
        "shifted_nights": shifted_nights,
        "ota_ebitda_mln": ota_ebitda_mln,
    }

    # 3. Ancillary upsell (coupled to adoption, capped alpha_AI, and k_ancillary)
    alpha_cap = min(1.0, alpha_val / ALPHA_AI_REF)
    s1_penetration = adoption_val
    s2_penetration = min(
        ANCILLARY_S2_KIOSK_INCREMENT_MAX,
        adoption_val + ANCILLARY_S2_KIOSK_INCREMENT,
    )
    ancillary_s1_mln = (
        occupied_nights
        * s1_penetration
        * ANCILLARY_S1_UPLIFT_RUB
        * ANCILLARY_S1_GOP_MARGIN
        * alpha_cap
        * k_anc_val
        / 1_000_000.0
    )
    ancillary_s2_mln = (
        occupied_nights
        * s2_penetration
        * ANCILLARY_S2_UPLIFT_RUB
        * ANCILLARY_S2_GOP_MARGIN
        * alpha_cap
        * k_anc_val
        / 1_000_000.0
    )
    ancillary_upsell = {
        "alpha_scale": alpha_cap,
        "k_ancillary": k_anc_val,
        "s1": {
            "penetration": s1_penetration,
            "uplift_rub": ANCILLARY_S1_UPLIFT_RUB * k_anc_val,
            "gop_margin": ANCILLARY_S1_GOP_MARGIN,
            "alpha_scale": alpha_cap,
            "ebitda_mln": ancillary_s1_mln,
        },
        "s2_s3": {
            "penetration": s2_penetration,
            "uplift_rub": ANCILLARY_S2_UPLIFT_RUB * k_anc_val,
            "gop_margin": ANCILLARY_S2_GOP_MARGIN,
            "alpha_scale": alpha_cap,
            "ebitda_mln": ancillary_s2_mln,
        },
        "ancillary_s1_mln": ancillary_s1_mln,
        "ancillary_s2_mln": ancillary_s2_mln,
    }

    # 4. Bottom-up labor FOT & remaining-headcount turnover reduction
    alpha_for_labor = min(alpha_val, ALPHA_AI_REF)
    raw_fte_saved = (
        occupied_nights
        * ROUTINE_DESK_REQUESTS_PER_ROOM_DAY
        * (AVG_HANDLING_MINUTES_SAVED / 60.0)
        * adoption_val
        * alpha_for_labor
        / PRODUCTIVE_HOURS_PER_FTE_YEAR
    )
    max_shift_fte = float(FRONT_DESK_HEADCOUNT) * MAX_ROUTINE_HEADCOUNT_SHARE
    effective_fte_saved = min(max_shift_fte, k_labor_val * raw_fte_saved)
    fot_savings_mln = effective_fte_saved * LABOR_MONTHLY_COST_RUB * 12.0 / 1_000_000.0

    remaining_headcount = float(FRONT_DESK_HEADCOUNT) - effective_fte_saved
    turnover_savings_mln = (
        remaining_headcount
        * BASE_TURNOVER_RATE
        * TURNOVER_REDUCTION_RATE
        * REPLACEMENT_COST_RUB
        / 1_000_000.0
    )
    total_labor_ebitda_mln = fot_savings_mln + turnover_savings_mln
    labor_and_turnover = {
        "routine_requests_per_room_day": ROUTINE_DESK_REQUESTS_PER_ROOM_DAY,
        "avg_handling_minutes_saved": AVG_HANDLING_MINUTES_SAVED,
        "productive_hours_per_fte_year": PRODUCTIVE_HOURS_PER_FTE_YEAR,
        "max_routine_headcount_share": MAX_ROUTINE_HEADCOUNT_SHARE,
        "alpha_for_labor": alpha_for_labor,
        "k_labor": k_labor_val,
        "raw_fte_saved": raw_fte_saved,
        "max_shift_fte": max_shift_fte,
        "fte_saved": effective_fte_saved,
        "monthly_fte_cost_rub": LABOR_MONTHLY_COST_RUB,
        "fot_savings_mln": fot_savings_mln,
        "front_desk_headcount": FRONT_DESK_HEADCOUNT,
        "remaining_headcount": remaining_headcount,
        "base_turnover_rate": BASE_TURNOVER_RATE,
        "turnover_reduction_rate": TURNOVER_REDUCTION_RATE,
        "replacement_cost_rub": REPLACEMENT_COST_RUB,
        "turnover_savings_mln": turnover_savings_mln,
        "total_labor_ebitda_mln": total_labor_ebitda_mln,
    }

    # 5. Commercial channel overlap haircut
    haircut_labor_extra = total_labor_ebitda_mln if haircut_labor_flag else 0.0
    overlap_haircut_s1_mln = -haircut_val * (
        reputation_ebitda_s1_mln + ota_ebitda_mln + ancillary_s1_mln + haircut_labor_extra
    )
    overlap_haircut_s2_mln = -haircut_val * (
        reputation_ebitda_full_mln + ota_ebitda_mln + ancillary_s2_mln + haircut_labor_extra
    )
    overlap_haircut_s3_mln = overlap_haircut_s2_mln

    # 6. Smart HVAC, Kiosks, GPU, Partner synergy
    hvac_model = compute_hvac_model(
        eligible_rooms=eligible_hvac_rooms,
        eligible_hotels=eligible_hvac_hotels,
    )
    kiosk_capex = compute_kiosk_model()
    gpu_tokenomics = compute_gpu_tokenomics()
    partner_synergy = compute_partner_synergy()

    return {
        "assumptions": {
            "guest_adoption_rate": adoption_val,
            "alpha_ai": alpha_val,
            "p_detect": p_detect_val,
            "p_recover_ref": p_recover_ref_val,
            "k_ru": k_ru_val,
            "k_labor": k_labor_val,
            "overlap_haircut": haircut_val,
            "haircut_include_labor": haircut_labor_flag,
            "delta_gri_override": delta_gri_override,
            "ota_repeat_direct_conversion": ota_conv_val,
            "k_ancillary": k_anc_val,
        },
        "reputation_anderson": reputation_anderson,
        "ota_channel_shift": ota_channel_shift,
        "ancillary_upsell": ancillary_upsell,
        "labor_and_turnover": labor_and_turnover,
        "overlap_haircut_rate": haircut_val,
        "haircut_include_labor": haircut_labor_flag,
        "overlap_haircut_s1_mln": overlap_haircut_s1_mln,
        "overlap_haircut_s2_mln": overlap_haircut_s2_mln,
        "overlap_haircut_s3_mln": overlap_haircut_s3_mln,
        "hvac_model": hvac_model,
        "kiosk_capex": kiosk_capex,
        "gpu_tokenomics": gpu_tokenomics,
        "partner_synergy": partner_synergy,
    }


# ---------------------------------------------------------------------------
# 36-Month Phased DCF, Payback, NPV, and Bisection IRR
# ---------------------------------------------------------------------------


def _effective_active_rooms(
    month: int,
    phases: list[dict[str, Any]],
    stabilization_lag_months: int = STABILIZATION_LAG_MONTHS,
) -> float:
    """Compute effective monetized rooms in month m with linear intra-phase ramp and lag."""
    eff_m = month - stabilization_lag_months
    if eff_m <= 0:
        return 0.0

    prev_rooms = 0.0
    for phase in phases:
        start_m = int(phase["start_month"])
        end_m = int(phase["end_month"])
        added_rooms = float(phase["rooms_added"])
        if eff_m < start_m:
            return prev_rooms
        if eff_m <= end_m:
            duration = end_m - start_m + 1
            progress = (eff_m - start_m + 1) / float(duration)
            return prev_rooms + added_rooms * progress
        prev_rooms += added_rooms
    return prev_rooms


def compute_npv_mln(
    cashflows: list[float],
    discount_rate: float = DEFAULT_DISCOUNT_RATE,
) -> float:
    """Compute Net Present Value over cashflows CF_0..CF_N using effective monthly rate."""
    if not isinstance(cashflows, list) or len(cashflows) == 0:
        raise ValueError("cashflows must be a non-empty list")
    rate = _require_finite_float(
        discount_rate,
        "discount_rate",
        min_value=-1.0,
        strict_min=True,
    )
    monthly_rate = (1.0 + rate) ** (1.0 / 12.0) - 1.0
    total = 0.0
    for month_idx, raw_cf in enumerate(cashflows):
        cf = _require_finite_float(raw_cf, f"cashflows[{month_idx}]")
        total += cf / ((1.0 + monthly_rate) ** month_idx)
    return total


def compute_irr_annual_pct(cashflows: list[float]) -> float:
    """Solve annualized IRR (%) by bisection over monthly cashflows CF_0..CF_N."""
    if not isinstance(cashflows, list) or len(cashflows) < 2:
        raise ValueError("cashflows must contain at least two periods (CF_0 and CF_1)")
    validated = [_require_finite_float(cf, f"cashflows[{idx}]") for idx, cf in enumerate(cashflows)]
    has_neg = any(cf < 0.0 for cf in validated)
    has_pos = any(cf > 0.0 for cf in validated)
    if not (has_neg and has_pos):
        raise ValueError("cashflows must contain both negative and positive entries for IRR")

    def _npv_monthly(r_m: float) -> float:
        return sum(cf / ((1.0 + r_m) ** idx) for idx, cf in enumerate(validated))

    lo = -0.95
    hi = 5.0
    f_lo = _npv_monthly(lo)
    f_hi = _npv_monthly(hi)
    while f_lo * f_hi > 0.0 and hi < 100.0:
        hi *= 2.0
        f_hi = _npv_monthly(hi)
    if f_lo * f_hi > 0.0:
        raise ValueError("Unable to bracket IRR within monthly rate [-0.95, 100.0]")

    for _ in range(200):
        mid = 0.5 * (lo + hi)
        f_mid = _npv_monthly(mid)
        if f_mid == 0.0:
            lo = hi = mid
            break
        if (f_lo > 0.0 and f_mid > 0.0) or (f_lo < 0.0 and f_mid < 0.0):
            lo = mid
            f_lo = f_mid
        else:
            hi = mid

    monthly_irr = 0.5 * (lo + hi)
    return ((1.0 + monthly_irr) ** 12 - 1.0) * 100.0


def compute_calendar_payback_months(cashflows: list[float]) -> float:
    """Compute cumulative breakeven month with linear intra-month interpolation."""
    if not isinstance(cashflows, list) or len(cashflows) < 2:
        raise ValueError("cashflows must contain at least CF_0 and CF_1")
    validated = [_require_finite_float(cf, f"cashflows[{idx}]") for idx, cf in enumerate(cashflows)]

    cumulative = 0.0
    for month_idx, cf in enumerate(validated):
        prev = cumulative
        cumulative += cf
        if month_idx >= 1 and prev < 0.0 <= cumulative:
            fraction = (-prev) / cf
            return (month_idx - 1) + fraction
    raise ValueError("Cashflows do not reach cumulative breakeven within the horizon")


def _build_monthly_capex_schedule(
    phases: list[dict[str, Any]],
    *,
    include_hardware: bool,
    kiosk_capex_mln: float,
    hvac_capex_mln: float,
    include_s3_infra: bool,
    gpu_capex_mln: float,
    partner_gateways_capex_mln: float,
) -> dict[int, float]:
    """Distribute scenario CAPEX cleanly across Month 0 and rollout months 1..18."""
    schedule: dict[int, float] = {}

    for phase in phases:
        p_idx = int(phase["phase"])
        capex = float(phase["capex_mln"])
        target_month = 0 if p_idx == 0 else int(phase["start_month"])
        schedule[target_month] = schedule.get(target_month, 0.0) + capex

    if include_hardware:
        hw_months = HARDWARE_DEPLOY_END_MONTH - HARDWARE_DEPLOY_START_MONTH + 1
        monthly_hw_tranche = (kiosk_capex_mln + hvac_capex_mln) / float(hw_months)
        for month in range(HARDWARE_DEPLOY_START_MONTH, HARDWARE_DEPLOY_END_MONTH + 1):
            schedule[month] = schedule.get(month, 0.0) + monthly_hw_tranche

    if include_s3_infra:
        schedule[S3_INFRA_ACTIVATION_MONTH] = (
            schedule.get(S3_INFRA_ACTIVATION_MONTH, 0.0)
            + gpu_capex_mln
            + partner_gateways_capex_mln
        )

    return schedule


def _build_scenario_result(
    *,
    scenario_id: str,
    name: str,
    phases: list[dict[str, Any]],
    capex_breakdown_mln: dict[str, float],
    opex_breakdown_mln: dict[str, float],
    ebitda_breakdown_mln: dict[str, float],
    capex_schedule: dict[int, float],
    discount_rate: float,
    stabilization_lag_months: int = STABILIZATION_LAG_MONTHS,
    partner_ecosystem_gmv_mln: float = 0.0,
    pre_m7_gross_ebitda_mln: float | None = None,
    pre_m7_opex_mln: float | None = None,
    post_m7_fixed_opex_mln: float = 0.0,
) -> dict[str, Any]:
    """Assemble full scenario metrics and 36-month phased DCF series."""
    capex_mln = sum(capex_breakdown_mln.values())
    opex_mln = sum(opex_breakdown_mln.values())
    gross_ebitda_mln = sum(ebitda_breakdown_mln.values())
    net_cf_runrate_mln = gross_ebitda_mln - opex_mln
    payback_runrate_months: float | None = (
        capex_mln / net_cf_runrate_mln * 12.0 if net_cf_runrate_mln > 0.0 else None
    )

    monthly_rate = (1.0 + discount_rate) ** (1.0 / 12.0) - 1.0
    monthly_cashflows: list[dict[str, Any]] = []
    raw_cfs: list[float] = []
    cumulative_cf = 0.0

    for month in range(0, DCF_HORIZON_MONTHS + 1):
        capex_m = capex_schedule.get(month, 0.0)
        if month == 0:
            active_rooms = 0.0
            rollout_share = 0.0
            rev_m = 0.0
            opex_m = 0.0
        else:
            active_rooms = _effective_active_rooms(
                month,
                phases,
                stabilization_lag_months=stabilization_lag_months,
            )
            rollout_share = active_rooms / float(COSMOS_ROOMS)
            if (
                pre_m7_gross_ebitda_mln is not None
                and pre_m7_opex_mln is not None
                and month < S3_INFRA_ACTIVATION_MONTH
            ):
                active_gross_rate = pre_m7_gross_ebitda_mln
                active_opex_rate = pre_m7_opex_mln
            else:
                active_gross_rate = gross_ebitda_mln
                active_opex_rate = opex_mln

            rev_m = (active_gross_rate / 12.0) * rollout_share
            opex_share = (
                ROLLOUT_OPEX_FIXED_FLOOR
                if month < HARDWARE_DEPLOY_START_MONTH
                else ROLLOUT_OPEX_FIXED_FLOOR
                + (1.0 - ROLLOUT_OPEX_FIXED_FLOOR) * rollout_share
            )
            if post_m7_fixed_opex_mln > 0.0 and month >= S3_INFRA_ACTIVATION_MONTH:
                scaled_opex_rate = active_opex_rate - post_m7_fixed_opex_mln
                opex_m = (post_m7_fixed_opex_mln / 12.0) + (scaled_opex_rate / 12.0) * opex_share
            else:
                opex_m = (active_opex_rate / 12.0) * opex_share

        net_cf_m = rev_m - opex_m - capex_m
        cumulative_cf += net_cf_m
        discounted_cf_m = net_cf_m / ((1.0 + monthly_rate) ** month)
        raw_cfs.append(net_cf_m)
        monthly_cashflows.append(
            {
                "month": month,
                "active_rooms": active_rooms,
                "rollout_share": rollout_share,
                "revenue_ebitda_mln": rev_m,
                "opex_mln": opex_m,
                "capex_mln": capex_m,
                "net_cf_mln": net_cf_m,
                "cumulative_cf_mln": cumulative_cf,
                "discounted_cf_mln": discounted_cf_m,
            }
        )

    npv_3y_mln = compute_npv_mln(raw_cfs, discount_rate=discount_rate)
    try:
        irr_annual_pct: float | None = compute_irr_annual_pct(raw_cfs)
    except ValueError:
        irr_annual_pct = None

    try:
        payback_calendar_months: float | None = compute_calendar_payback_months(raw_cfs)
    except ValueError:
        payback_calendar_months = None

    return {
        "id": scenario_id,
        "name": name,
        "capex_mln": capex_mln,
        "opex_mln": opex_mln,
        "gross_ebitda_mln": gross_ebitda_mln,
        "net_cf_runrate_mln": net_cf_runrate_mln,
        "ebitda_share_of_oibda_2025_pct": gross_ebitda_mln / COSMOS_OIBDA_MLN * 100.0,
        "discount_rate": discount_rate,
        "payback_runrate_months": payback_runrate_months,
        "payback_calendar_months": payback_calendar_months,
        "npv_3y_mln": npv_3y_mln,
        "irr_annual_pct": irr_annual_pct,
        "partner_ecosystem_gmv_mln": partner_ecosystem_gmv_mln,
        "capex_breakdown_mln": capex_breakdown_mln,
        "opex_breakdown_mln": opex_breakdown_mln,
        "ebitda_breakdown_mln": ebitda_breakdown_mln,
        "monthly_cashflows": monthly_cashflows,
    }


def _build_all_scenarios(
    *,
    phases: list[dict[str, Any]],
    drivers: dict[str, Any],
    discount_rate: float,
    stabilization_lag_months: int = STABILIZATION_LAG_MONTHS,
) -> dict[str, dict[str, Any]]:
    """Build Scenarios s1, s2, and s3 strictly from computed drivers and phase CAPEX."""
    it_core_capex_mln = sum(float(p["capex_mln"]) for p in phases)
    rep = drivers["reputation_anderson"]
    ota = drivers["ota_channel_shift"]
    anc = drivers["ancillary_upsell"]
    labor = drivers["labor_and_turnover"]
    hvac = drivers["hvac_model"]
    kiosks = drivers["kiosk_capex"]
    gpu = drivers["gpu_tokenomics"]
    partner = drivers["partner_synergy"]

    cloud_llm_opex_mln = float(gpu["cloud_annual_mln"])
    platform_support_opex_mln = IT_CORE_ANNUAL_OPEX_MLN - cloud_llm_opex_mln

    # Scenario 1: IT Core (no kiosks, no Smart HVAC)
    s1_capex = {"it_core_platform": it_core_capex_mln}
    s1_opex = {
        "cloud_llm_api_rf": cloud_llm_opex_mln,
        "platform_support_24_7": platform_support_opex_mln,
    }
    s1_ebitda = {
        "reputation": float(rep["reputation_ebitda_s1_mln"]),
        "ota_shift": float(ota["ota_ebitda_mln"]),
        "ancillary": float(anc["ancillary_s1_mln"]),
        "fot_optimization": float(labor["fot_savings_mln"]),
        "turnover_reduction": float(labor["turnover_savings_mln"]),
        "overlap_haircut": float(drivers["overlap_haircut_s1_mln"]),
    }
    s1_sched = _build_monthly_capex_schedule(
        phases,
        include_hardware=False,
        kiosk_capex_mln=0.0,
        hvac_capex_mln=0.0,
        include_s3_infra=False,
        gpu_capex_mln=0.0,
        partner_gateways_capex_mln=0.0,
    )
    s1 = _build_scenario_result(
        scenario_id="s1",
        name="Сценарий 1: IT Core (без киосков и HVAC)",
        phases=phases,
        capex_breakdown_mln=s1_capex,
        opex_breakdown_mln=s1_opex,
        ebitda_breakdown_mln=s1_ebitda,
        capex_schedule=s1_sched,
        discount_rate=discount_rate,
        stabilization_lag_months=stabilization_lag_months,
        partner_ecosystem_gmv_mln=0.0,
    )

    # Scenario 2: Hospitality Full (IT Core + 88 Kiosks + Smart HVAC on 6,500 eligible rooms)
    s2_capex = {
        "it_core_platform": it_core_capex_mln,
        "kiosks_88_units": float(kiosks["capex_mln"]),
        "smart_hvac_6500_rooms": float(hvac["capex_mln"]),
    }
    s2_opex = {
        "cloud_llm_api_rf": cloud_llm_opex_mln,
        "platform_support_24_7": platform_support_opex_mln,
        "kiosks_maintenance": float(kiosks["opex_mln"]),
        "smart_hvac_telemetry_sla": float(hvac["opex_mln"]),
    }
    s2_ebitda = {
        "reputation": float(rep["reputation_ebitda_full_mln"]),
        "ota_shift": float(ota["ota_ebitda_mln"]),
        "ancillary": float(anc["ancillary_s2_mln"]),
        "fot_optimization": float(labor["fot_savings_mln"]),
        "turnover_reduction": float(labor["turnover_savings_mln"]),
        "smart_hvac": float(hvac["total_savings_mln"]),
        "overlap_haircut": float(drivers["overlap_haircut_s2_mln"]),
    }
    s2_sched = _build_monthly_capex_schedule(
        phases,
        include_hardware=True,
        kiosk_capex_mln=float(kiosks["capex_mln"]),
        hvac_capex_mln=float(hvac["capex_mln"]),
        include_s3_infra=False,
        gpu_capex_mln=0.0,
        partner_gateways_capex_mln=0.0,
    )
    s2 = _build_scenario_result(
        scenario_id="s2",
        name="Сценарий 2: Hospitality Full (IT + Киоски + Smart HVAC)",
        phases=phases,
        capex_breakdown_mln=s2_capex,
        opex_breakdown_mln=s2_opex,
        ebitda_breakdown_mln=s2_ebitda,
        capex_schedule=s2_sched,
        discount_rate=discount_rate,
        stabilization_lag_months=stabilization_lag_months,
        partner_ecosystem_gmv_mln=0.0,
    )

    # Scenario 3: Holding Synergy (Full + 12x L40S Sovereign GPU + Partner Ecosystem)
    gpu_savings = float(gpu["annual_opex_savings_mln"])
    s3_capex = {
        **s2_capex,
        "gpu_cluster_12x_l40s": float(gpu["capex_mln"]),
        "partner_api_gateways": float(partner["partner_gateways_capex_mln"]),
    }
    s3_opex = {
        **s2_opex,
        "sovereign_gpu_net_savings": -gpu_savings,
        "partner_api_support": float(partner["partner_api_opex_mln"]),
    }
    s3_ebitda = {
        **s2_ebitda,
        "partner_synergy": float(partner["partner_ebitda_mln"]),
    }
    s3_sched = _build_monthly_capex_schedule(
        phases,
        include_hardware=True,
        kiosk_capex_mln=float(kiosks["capex_mln"]),
        hvac_capex_mln=float(hvac["capex_mln"]),
        include_s3_infra=True,
        gpu_capex_mln=float(gpu["capex_mln"]),
        partner_gateways_capex_mln=float(partner["partner_gateways_capex_mln"]),
    )
    s3 = _build_scenario_result(
        scenario_id="s3",
        name="Сценарий 3: Holding Synergy (Full + 12x L40S + Экосистема)",
        phases=phases,
        capex_breakdown_mln=s3_capex,
        opex_breakdown_mln=s3_opex,
        ebitda_breakdown_mln=s3_ebitda,
        capex_schedule=s3_sched,
        discount_rate=discount_rate,
        stabilization_lag_months=stabilization_lag_months,
        partner_ecosystem_gmv_mln=float(partner["partner_ecosystem_gmv_mln"]),
        pre_m7_gross_ebitda_mln=float(s2["gross_ebitda_mln"]),
        pre_m7_opex_mln=float(s2["opex_mln"]),
        post_m7_fixed_opex_mln=float(gpu["own_annual_opex_mln"]),
    )

    return {"s1": s1, "s2": s2, "s3": s3}


def _scenario_summary_entry(scen: dict[str, Any]) -> dict[str, Any]:
    """Extract compact financial summary metrics from a built scenario dict."""
    return {
        "gross_ebitda_mln": float(scen["gross_ebitda_mln"]),
        "opex_mln": float(scen["opex_mln"]),
        "net_cf_runrate_mln": float(scen["net_cf_runrate_mln"]),
        "npv_3y_mln": float(scen["npv_3y_mln"]),
        "irr_annual_pct": (
            float(scen["irr_annual_pct"]) if scen["irr_annual_pct"] is not None else None
        ),
        "payback_calendar_months": (
            float(scen["payback_calendar_months"])
            if scen["payback_calendar_months"] is not None
            else None
        ),
        "payback_runrate_months": (
            float(scen["payback_runrate_months"])
            if scen["payback_runrate_months"] is not None
            else None
        ),
    }


def _solve_breakeven_for_profile(
    *,
    phases: list[dict[str, Any]],
    k_ru: float,
    discount_rate: float,
    guest_adoption_rate: float,
    alpha_ai: float,
    k_labor: float,
    overlap_haircut: float,
    haircut_include_labor: bool,
    stabilization_lag_months: int,
    max_delta_gri_pp: float,
) -> dict[str, Any]:
    """Solve break-even ΔGRI (NPV_3Y = 0) per scenario for a fixed parameter profile."""

    def _run_at_delta_gri(delta_gri_val: float) -> dict[str, dict[str, Any]]:
        drivers = compute_drivers(
            k_ru=k_ru,
            guest_adoption_rate=guest_adoption_rate,
            alpha_ai=alpha_ai,
            k_labor=k_labor,
            overlap_haircut=overlap_haircut,
            delta_gri_override=delta_gri_val,
            haircut_include_labor=haircut_include_labor,
        )
        return _build_all_scenarios(
            phases=phases,
            drivers=drivers,
            discount_rate=discount_rate,
            stabilization_lag_months=stabilization_lag_months,
        )

    scens_zero = _run_at_delta_gri(0.0)
    scens_max = _run_at_delta_gri(max_delta_gri_pp)
    per_scenario: dict[str, Any] = {}

    for scen_id in ("s1", "s2", "s3"):
        npv_zero = float(scens_zero[scen_id]["npv_3y_mln"])
        npv_max = float(scens_max[scen_id]["npv_3y_mln"])
        if npv_zero >= 0.0:
            be_pp: float | None = 0.0
            gri_be: float | None = GRI_BASE_SCORE
            npv_at_be: float | None = npv_zero
            already_profitable = True
        elif k_ru == 0.0 or npv_max < 0.0:
            be_pp = None
            gri_be = None
            npv_at_be = None
            already_profitable = False
        else:
            lo = 0.0
            hi = max_delta_gri_pp
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                npv_mid = float(_run_at_delta_gri(mid)[scen_id]["npv_3y_mln"])
                if npv_mid < 0.0:
                    lo = mid
                else:
                    hi = mid
            be_pp = 0.5 * (lo + hi)
            gri_be = GRI_BASE_SCORE + be_pp
            npv_at_be = float(_run_at_delta_gri(be_pp)[scen_id]["npv_3y_mln"])
            already_profitable = False

        per_scenario[scen_id] = {
            "npv_at_zero_delta_gri_mln": npv_zero,
            "already_profitable_at_zero": already_profitable,
            "breakeven_delta_gri_pp": be_pp,
            "gri_target_breakeven": gri_be,
            "npv_at_breakeven_mln": npv_at_be,
        }

    return {
        "parameters": {
            "k_ru": k_ru,
            "discount_rate": discount_rate,
            "guest_adoption_rate": guest_adoption_rate,
            "alpha_ai": alpha_ai,
            "k_labor": k_labor,
            "overlap_haircut": overlap_haircut,
            "haircut_include_labor": haircut_include_labor,
            "stabilization_lag_months": stabilization_lag_months,
        },
        "scenarios": per_scenario,
    }


def compute_breakeven_delta_gri(
    k_ru: float = 0.50,
    discount_rate: float = DEFAULT_DISCOUNT_RATE,
    guest_adoption_rate: float = GUEST_ADOPTION_RATE_DEFAULT,
    alpha_ai: float = ALPHA_AI_REF,
    k_labor: float = 1.0,
    overlap_haircut: float = OVERLAP_HAIRCUT_DEFAULT,
    haircut_include_labor: bool = False,
    stabilization_lag_months: int = STABILIZATION_LAG_MONTHS,
    max_delta_gri_pp: float = 14.0,
) -> dict[str, Any]:
    """Compute break-even ΔGRI (NPV_3Y = 0) across scenarios and stress profiles."""
    k_ru_val = _require_finite_float(k_ru, "k_ru", min_value=0.0, max_value=2.0)
    r_val = _require_finite_float(discount_rate, "discount_rate", min_value=0.0, max_value=0.99)
    adoption_val = _require_finite_float(
        guest_adoption_rate, "guest_adoption_rate", min_value=0.0, max_value=1.0
    )
    alpha_val = _require_finite_float(alpha_ai, "alpha_ai", min_value=0.0, max_value=1.0)
    k_labor_val = _require_finite_float(k_labor, "k_labor", min_value=0.0, max_value=1.0)
    haircut_val = _require_finite_float(
        overlap_haircut, "overlap_haircut", min_value=0.0, max_value=1.0
    )
    haircut_labor_flag = _require_bool(haircut_include_labor, "haircut_include_labor")
    lag_val = _require_non_bool_int(
        stabilization_lag_months, "stabilization_lag_months", min_value=0, max_value=12
    )
    max_pp_val = _require_finite_float(
        max_delta_gri_pp,
        "max_delta_gri_pp",
        min_value=0.0,
        max_value=100.0 - GRI_BASE_SCORE,
        strict_min=True,
    )

    phases = get_roadmap_phases()
    base_be = _solve_breakeven_for_profile(
        phases=phases,
        k_ru=k_ru_val,
        discount_rate=r_val,
        guest_adoption_rate=adoption_val,
        alpha_ai=alpha_val,
        k_labor=k_labor_val,
        overlap_haircut=haircut_val,
        haircut_include_labor=haircut_labor_flag,
        stabilization_lag_months=lag_val,
        max_delta_gri_pp=max_pp_val,
    )

    pess = ASSUMPTION_PROFILES["pessimistic"]
    stress_pessimistic = _solve_breakeven_for_profile(
        phases=phases,
        k_ru=pess["k_ru"],
        discount_rate=r_val,
        guest_adoption_rate=pess["guest_adoption_rate"],
        alpha_ai=pess["alpha_ai"],
        k_labor=pess["k_labor"],
        overlap_haircut=pess["overlap_haircut"],
        haircut_include_labor=False,
        stabilization_lag_months=lag_val,
        max_delta_gri_pp=max_pp_val,
    )
    stress_zero_labor = _solve_breakeven_for_profile(
        phases=phases,
        k_ru=pess["k_ru"],
        discount_rate=r_val,
        guest_adoption_rate=pess["guest_adoption_rate"],
        alpha_ai=pess["alpha_ai"],
        k_labor=0.0,
        overlap_haircut=pess["overlap_haircut"],
        haircut_include_labor=False,
        stabilization_lag_months=lag_val,
        max_delta_gri_pp=max_pp_val,
    )
    stress_base_zero_labor = _solve_breakeven_for_profile(
        phases=phases,
        k_ru=k_ru_val,
        discount_rate=r_val,
        guest_adoption_rate=adoption_val,
        alpha_ai=alpha_val,
        k_labor=0.0,
        overlap_haircut=haircut_val,
        haircut_include_labor=haircut_labor_flag,
        stabilization_lag_months=lag_val,
        max_delta_gri_pp=max_pp_val,
    )

    return {
        **base_be,
        "stress_cases": {
            "pessimistic_band": stress_pessimistic,
            "zero_labor_low_comm": stress_zero_labor,
            "base_zero_labor": stress_base_zero_labor,
        },
    }


def compute_sensitivity(
    k_ru_values: tuple[float, ...] = (0.25, 0.50, 0.75),
    discount_rates: tuple[float, ...] = (0.16, 0.18, 0.20),
    delta_gri_values: tuple[float, ...] = (0.0, 0.5, 1.0, 1.5, 2.0),
    alpha_ai_values: tuple[float, ...] = (0.50, 0.65, 0.75),
    k_labor_values: tuple[float, ...] = (0.25, 0.50, 1.00),
    haircut_values: tuple[float, ...] = (0.10, 0.15, 0.25),
    stabilization_lag_values: tuple[int, ...] = (1, 2, 4),
    p_detect_values: tuple[float, ...] = (0.25, 0.50, 0.60),
    ota_conversion_values: tuple[float, ...] = (0.00, 0.12, 0.24),
    k_ancillary_values: tuple[float, ...] = (0.00, 0.50, 1.00),
) -> dict[str, Any]:
    """Build baseline k_ru x discount_rate matrix plus multi-dimensional stress grids."""
    k_vals = [
        _require_finite_float(k, f"k_ru_values[{i}]", min_value=0.0, max_value=2.0)
        for i, k in enumerate(k_ru_values)
    ]
    r_vals = [
        _require_finite_float(r, f"discount_rates[{i}]", min_value=0.0, max_value=0.99)
        for i, r in enumerate(discount_rates)
    ]
    d_gri_vals = [
        _require_finite_float(d, f"delta_gri_values[{i}]", min_value=0.0, max_value=14.0)
        for i, d in enumerate(delta_gri_values)
    ]
    a_vals = [
        _require_finite_float(a, f"alpha_ai_values[{i}]", min_value=0.0, max_value=1.0)
        for i, a in enumerate(alpha_ai_values)
    ]
    kl_vals = [
        _require_finite_float(kl, f"k_labor_values[{i}]", min_value=0.0, max_value=1.0)
        for i, kl in enumerate(k_labor_values)
    ]
    hc_vals = [
        _require_finite_float(hc, f"haircut_values[{i}]", min_value=0.0, max_value=1.0)
        for i, hc in enumerate(haircut_values)
    ]
    lag_vals = [
        _require_non_bool_int(lag, f"stabilization_lag_values[{i}]", min_value=0, max_value=12)
        for i, lag in enumerate(stabilization_lag_values)
    ]
    pd_vals = [
        _require_finite_float(pd, f"p_detect_values[{i}]", min_value=0.0, max_value=1.0)
        for i, pd in enumerate(p_detect_values)
    ]
    ota_vals = [
        _require_finite_float(oc, f"ota_conversion_values[{i}]", min_value=0.0, max_value=1.0)
        for i, oc in enumerate(ota_conversion_values)
    ]
    anc_vals = [
        _require_finite_float(ka, f"k_ancillary_values[{i}]", min_value=0.0, max_value=2.0)
        for i, ka in enumerate(k_ancillary_values)
    ]

    phases = get_roadmap_phases()

    # 1. Backward-compatible k_ru x discount_rate matrix for S1 and S2
    records: list[dict[str, Any]] = []
    matrix: dict[str, dict[str, dict[str, dict[str, Any]]]] = {"s1": {}, "s2": {}}

    for k_val in k_vals:
        k_key = f"{k_val:.2f}"
        matrix["s1"][k_key] = {}
        matrix["s2"][k_key] = {}
        drivers = compute_drivers(k_ru=k_val)
        for r_val in r_vals:
            r_key = f"{r_val:.2f}"
            scenarios = _build_all_scenarios(
                phases=phases,
                drivers=drivers,
                discount_rate=r_val,
            )
            for scen_id in ("s1", "s2"):
                entry = _scenario_summary_entry(scenarios[scen_id])
                matrix[scen_id][k_key][r_key] = entry
                records.append(
                    {
                        "scenario": scen_id,
                        "k_ru": k_val,
                        "discount_rate": r_val,
                        **entry,
                    }
                )

    # 2. Exogenous stress grid: ΔGRI x α_AI (override ΔGRI is NOT re-scaled by α_AI)
    ga_grid: dict[str, dict[str, dict[str, dict[str, Any]]]] = {"s1": {}, "s2": {}, "s3": {}}
    ga_records: list[dict[str, Any]] = []
    for d_val in d_gri_vals:
        d_key = f"{d_val:.1f}"
        for scen_id in ("s1", "s2", "s3"):
            ga_grid[scen_id][d_key] = {}
        for a_val in a_vals:
            a_key = f"{a_val:.2f}"
            drivers = compute_drivers(alpha_ai=a_val, delta_gri_override=d_val)
            scenarios = _build_all_scenarios(
                phases=phases,
                drivers=drivers,
                discount_rate=DEFAULT_DISCOUNT_RATE,
            )
            for scen_id in ("s1", "s2", "s3"):
                entry = _scenario_summary_entry(scenarios[scen_id])
                ga_grid[scen_id][d_key][a_key] = entry
                ga_records.append(
                    {
                        "scenario": scen_id,
                        "delta_gri_pp": d_val,
                        "alpha_ai": a_val,
                        **entry,
                    }
                )

    # 3. Exogenous stress grid: ΔGRI x k_labor (including ΔGRI=0.0 at k_labor=1.00)
    gk_grid: dict[str, dict[str, dict[str, dict[str, Any]]]] = {"s1": {}, "s2": {}, "s3": {}}
    gk_records: list[dict[str, Any]] = []
    for d_val in d_gri_vals:
        d_key = f"{d_val:.1f}"
        for scen_id in ("s1", "s2", "s3"):
            gk_grid[scen_id][d_key] = {}
        for kl_val in kl_vals:
            kl_key = f"{kl_val:.2f}"
            drivers = compute_drivers(k_labor=kl_val, delta_gri_override=d_val)
            scenarios = _build_all_scenarios(
                phases=phases,
                drivers=drivers,
                discount_rate=DEFAULT_DISCOUNT_RATE,
            )
            for scen_id in ("s1", "s2", "s3"):
                entry = _scenario_summary_entry(scenarios[scen_id])
                gk_grid[scen_id][d_key][kl_key] = entry
                gk_records.append(
                    {
                        "scenario": scen_id,
                        "delta_gri_pp": d_val,
                        "k_labor": kl_val,
                        **entry,
                    }
                )

    # 4. Overlap haircut sensitivity (commercial-only and include-labor stress)
    hc_comm: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    hc_labor: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    for hc_val in hc_vals:
        hc_key = f"{hc_val:.2f}"
        for include_labor, target in ((False, hc_comm), (True, hc_labor)):
            drivers = compute_drivers(
                overlap_haircut=hc_val,
                haircut_include_labor=include_labor,
            )
            scenarios = _build_all_scenarios(
                phases=phases,
                drivers=drivers,
                discount_rate=DEFAULT_DISCOUNT_RATE,
            )
            for scen_id in ("s1", "s2", "s3"):
                target[scen_id][hc_key] = _scenario_summary_entry(scenarios[scen_id])

    # 5. Stabilization lag sensitivity (1 / 2 / 4 months)
    lag_grid: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    base_drivers = compute_drivers()
    for lag_val in lag_vals:
        lag_key = str(lag_val)
        scenarios = _build_all_scenarios(
            phases=phases,
            drivers=base_drivers,
            discount_rate=DEFAULT_DISCOUNT_RATE,
            stabilization_lag_months=lag_val,
        )
        for scen_id in ("s1", "s2", "s3"):
            lag_grid[scen_id][lag_key] = _scenario_summary_entry(scenarios[scen_id])

    # 6. Detection recall sensitivity (p_detect = 0.25 measured rules vs 0.50 Phase-1 target vs 0.60)
    pd_grid: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    for pd_val in pd_vals:
        pd_key = f"{pd_val:.2f}"
        drivers = compute_drivers(p_detect=pd_val)
        delta_gri_val = float(drivers["reputation_anderson"]["delta_gri_pp"])
        scenarios = _build_all_scenarios(
            phases=phases,
            drivers=drivers,
            discount_rate=DEFAULT_DISCOUNT_RATE,
        )
        for scen_id in ("s1", "s2", "s3"):
            pd_grid[scen_id][pd_key] = {
                "delta_gri_pp": delta_gri_val,
                **_scenario_summary_entry(scenarios[scen_id]),
            }

    # 7. Largest commercial channel stress: OTA repeat direct conversion (0.00 / 0.12 / 0.24)
    ota_grid: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    for ota_val in ota_vals:
        ota_key = f"{ota_val:.2f}"
        drivers = compute_drivers(ota_repeat_direct_conversion=ota_val)
        scenarios = _build_all_scenarios(
            phases=phases,
            drivers=drivers,
            discount_rate=DEFAULT_DISCOUNT_RATE,
        )
        for scen_id in ("s1", "s2", "s3"):
            ota_grid[scen_id][ota_key] = _scenario_summary_entry(scenarios[scen_id])

    # 8. Largest commercial channel stress: Ancillary upsell multiplier (0.00 / 0.50 / 1.00)
    anc_grid: dict[str, dict[str, dict[str, Any]]] = {"s1": {}, "s2": {}, "s3": {}}
    for anc_val in anc_vals:
        anc_key = f"{anc_val:.2f}"
        drivers = compute_drivers(k_ancillary=anc_val)
        scenarios = _build_all_scenarios(
            phases=phases,
            drivers=drivers,
            discount_rate=DEFAULT_DISCOUNT_RATE,
        )
        for scen_id in ("s1", "s2", "s3"):
            anc_grid[scen_id][anc_key] = _scenario_summary_entry(scenarios[scen_id])

    # 9. Combined commercial & zero-labor stress slices for Table 7 & narrative
    combined_specs: tuple[tuple[str, dict[str, Any]], ...] = (
        ("ota_012_anc_050_base_gri", {"ota_repeat_direct_conversion": 0.12, "k_ancillary": 0.50}),
        (
            "ota_012_anc_050_zero_gri",
            {"ota_repeat_direct_conversion": 0.12, "k_ancillary": 0.50, "delta_gri_override": 0.0},
        ),
        (
            "ota_000_anc_000_zero_gri",
            {"ota_repeat_direct_conversion": 0.0, "k_ancillary": 0.0, "delta_gri_override": 0.0},
        ),
        ("base_k_labor_zero_zero_gri", {"k_labor": 0.0, "delta_gri_override": 0.0}),
    )
    commercial_stress: dict[str, dict[str, dict[str, Any]]] = {}
    for label, kwargs in combined_specs:
        drivers = compute_drivers(**kwargs)
        scenarios = _build_all_scenarios(
            phases=phases,
            drivers=drivers,
            discount_rate=DEFAULT_DISCOUNT_RATE,
        )
        commercial_stress[label] = {
            scen_id: _scenario_summary_entry(scenarios[scen_id])
            for scen_id in ("s1", "s2", "s3")
        }

    return {
        "k_ru_values": k_vals,
        "discount_rates": r_vals,
        "records": records,
        "s1": matrix["s1"],
        "s2": matrix["s2"],
        "delta_gri_x_alpha_ai": {
            "delta_gri_values": d_gri_vals,
            "alpha_ai_values": a_vals,
            "records": ga_records,
            **ga_grid,
        },
        "delta_gri_x_k_labor": {
            "delta_gri_values": d_gri_vals,
            "k_labor_values": kl_vals,
            "records": gk_records,
            **gk_grid,
        },
        "overlap_haircut": {
            "haircut_values": hc_vals,
            **hc_comm,
            "include_labor_stress": hc_labor,
        },
        "stabilization_lag": {
            "stabilization_lag_values": lag_vals,
            **lag_grid,
        },
        "p_detect": {
            "p_detect_values": pd_vals,
            **pd_grid,
        },
        "ota_conversion": {
            "ota_conversion_values": ota_vals,
            **ota_grid,
        },
        "k_ancillary": {
            "k_ancillary_values": anc_vals,
            **anc_grid,
        },
        "commercial_stress": commercial_stress,
    }


def _compute_assumption_bands(
    *,
    phases: list[dict[str, Any]],
    discount_rate: float,
    stabilization_lag_months: int,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Compute pessimistic / base / optimistic bands per scenario from ASSUMPTION_PROFILES."""
    bands_by_scenario: dict[str, dict[str, dict[str, Any]]] = {
        "s1": {},
        "s2": {},
        "s3": {},
    }
    for band_name, profile in ASSUMPTION_PROFILES.items():
        band_drivers = compute_drivers(
            k_ru=profile["k_ru"],
            guest_adoption_rate=profile["guest_adoption_rate"],
            alpha_ai=profile["alpha_ai"],
            p_detect=profile["p_detect"],
            p_recover_ref=profile["p_recover_ref"],
            k_labor=profile["k_labor"],
            overlap_haircut=profile["overlap_haircut"],
        )
        band_scenarios = _build_all_scenarios(
            phases=phases,
            drivers=band_drivers,
            discount_rate=discount_rate,
            stabilization_lag_months=stabilization_lag_months,
        )
        for scen_id in ("s1", "s2", "s3"):
            bands_by_scenario[scen_id][band_name] = {
                "profile": dict(profile),
                "delta_gri_pp": float(band_drivers["reputation_anderson"]["delta_gri_pp"]),
                "fte_saved": float(band_drivers["labor_and_turnover"]["fte_saved"]),
                **_scenario_summary_entry(band_scenarios[scen_id]),
            }
    return bands_by_scenario


def calculate_all_models(
    k_ru: float = 0.50,
    discount_rate: float = DEFAULT_DISCOUNT_RATE,
    guest_adoption_rate: float = GUEST_ADOPTION_RATE_DEFAULT,
    alpha_ai: float = ALPHA_AI_REF,
    p_detect: float = GRI_DETECT_RATE_DEFAULT,
    p_recover_ref: float = GRI_RECOVER_REF_DEFAULT,
    k_labor: float = 1.0,
    overlap_haircut: float = OVERLAP_HAIRCUT_DEFAULT,
    delta_gri_override: float | None = None,
    haircut_include_labor: bool = False,
    stabilization_lag_months: int = STABILIZATION_LAG_MONTHS,
    ota_repeat_direct_conversion: float = OTA_REPEAT_DIRECT_CONVERSION,
    k_ancillary: float = 1.0,
) -> dict[str, Any]:
    """Compute the full financial, econometric, ESG, GPU, break-even, and sensitivity model."""
    k_ru_val = _require_finite_float(k_ru, "k_ru", min_value=0.0, max_value=2.0)
    r_val = _require_finite_float(discount_rate, "discount_rate", min_value=0.0, max_value=0.99)
    adoption_val = _require_finite_float(
        guest_adoption_rate, "guest_adoption_rate", min_value=0.0, max_value=1.0
    )
    alpha_val = _require_finite_float(alpha_ai, "alpha_ai", min_value=0.0, max_value=1.0)
    p_detect_val = _require_finite_float(p_detect, "p_detect", min_value=0.0, max_value=1.0)
    p_recover_ref_val = _require_finite_float(
        p_recover_ref, "p_recover_ref", min_value=0.0, max_value=1.0
    )
    k_labor_val = _require_finite_float(k_labor, "k_labor", min_value=0.0, max_value=1.0)
    haircut_val = _require_finite_float(
        overlap_haircut, "overlap_haircut", min_value=0.0, max_value=1.0
    )
    haircut_labor_flag = _require_bool(haircut_include_labor, "haircut_include_labor")
    lag_val = _require_non_bool_int(
        stabilization_lag_months, "stabilization_lag_months", min_value=0, max_value=12
    )
    ota_conv_val = _require_finite_float(
        ota_repeat_direct_conversion, "ota_repeat_direct_conversion", min_value=0.0, max_value=1.0
    )
    k_anc_val = _require_finite_float(k_ancillary, "k_ancillary", min_value=0.0, max_value=2.0)

    cosmos_2025 = get_cosmos_2025_base()
    roadmap_phases = get_roadmap_phases()
    drivers = compute_drivers(
        k_ru=k_ru_val,
        guest_adoption_rate=adoption_val,
        alpha_ai=alpha_val,
        p_detect=p_detect_val,
        p_recover_ref=p_recover_ref_val,
        k_labor=k_labor_val,
        overlap_haircut=haircut_val,
        delta_gri_override=delta_gri_override,
        haircut_include_labor=haircut_labor_flag,
        ota_repeat_direct_conversion=ota_conv_val,
        k_ancillary=k_anc_val,
    )
    scenarios = _build_all_scenarios(
        phases=roadmap_phases,
        drivers=drivers,
        discount_rate=r_val,
        stabilization_lag_months=lag_val,
    )
    bands = _compute_assumption_bands(
        phases=roadmap_phases,
        discount_rate=r_val,
        stabilization_lag_months=lag_val,
    )
    for scen_id in ("s1", "s2", "s3"):
        scenarios[scen_id]["assumption_band"] = bands[scen_id]

    breakeven_delta_gri = compute_breakeven_delta_gri(
        k_ru=k_ru_val,
        discount_rate=r_val,
        guest_adoption_rate=adoption_val,
        alpha_ai=alpha_val,
        k_labor=k_labor_val,
        overlap_haircut=haircut_val,
        haircut_include_labor=haircut_labor_flag,
        stabilization_lag_months=lag_val,
    )
    sensitivity = compute_sensitivity()

    return {
        "accounting_standard": "USALI 12th Revised Edition",
        "parameters": {
            "k_ru": k_ru_val,
            "discount_rate": r_val,
            "dcf_horizon_months": DCF_HORIZON_MONTHS,
            "stabilization_lag_months": lag_val,
            "guest_adoption_rate": adoption_val,
            "alpha_ai": alpha_val,
            "p_detect": p_detect_val,
            "p_recover_ref": p_recover_ref_val,
            "k_labor": k_labor_val,
            "overlap_haircut": haircut_val,
            "haircut_include_labor": haircut_labor_flag,
            "delta_gri_override": delta_gri_override,
            "ota_repeat_direct_conversion": ota_conv_val,
            "k_ancillary": k_anc_val,
        },
        "cosmos_2025": cosmos_2025,
        "roadmap_phases": roadmap_phases,
        "drivers": drivers,
        "hvac_model": drivers["hvac_model"],
        "kiosk_capex": drivers["kiosk_capex"],
        "gpu_tokenomics": drivers["gpu_tokenomics"],
        "partner_synergy": drivers["partner_synergy"],
        "scenarios": scenarios,
        "breakeven_delta_gri": breakeven_delta_gri,
        "sensitivity": sensitivity,
    }


__all__ = [
    "ASSUMPTION_PROFILES",
    "calculate_all_models",
    "compute_breakeven_delta_gri",
    "compute_calendar_payback_months",
    "compute_drivers",
    "compute_gpu_tokenomics",
    "compute_hvac_model",
    "compute_irr_annual_pct",
    "compute_kiosk_model",
    "compute_npv_mln",
    "compute_partner_synergy",
    "compute_sensitivity",
    "derive_delta_gri",
    "get_cosmos_2025_base",
    "get_roadmap_phases",
]


if __name__ == "__main__":
    summary = calculate_all_models()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
