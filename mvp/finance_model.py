"""Unified financial, econometric, ESG (Smart HVAC), and GPU tokenomics model.

Implements the Single Source of Truth calculator for the Cosmos Hotel Group
AI Concierge project under USALI 12th Revised Edition accounting discipline:
- Cosmos Hotel Group 2025 operational baseline (44 hotels, 11,000 rooms)
- 18-month phased IT Core rollout schedule (exact sum: 141.80M RUB)
- Anderson (2012, Cornell ln-ln) reputation elasticity with RF damping k_RU
  and USALI GOP flow-through (80% price / 60% occupancy)
- OTA channel disintermediation, ancillary upsell, labor & turnover savings
- Smart HVAC retrofit & GHG Scope 1/2 model restricted to 6,500 eligible rooms
- Sovereign 12x NVIDIA L40S 48GB GPU cluster tokenomics at 67.4% occupancy
- 36-month phased DCF, NPV, bisection IRR, calendar payback, and sensitivity grid
"""

from __future__ import annotations

import json
import math
from typing import Any


# ---------------------------------------------------------------------------
# Explicit Base Assumptions (Zero Hidden Adjustments / No Hardcoded Totals)
# ---------------------------------------------------------------------------

COSMOS_HOTELS: int = 44
COSMOS_ROOMS: int = 11_000
COSMOS_OCCUPANCY: float = 0.674
COSMOS_REVPAR_RUB: float = 4_765.0
COSMOS_ADR_RUB: float = 7_070.0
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

# Anderson (2012, Cornell) GRI ln-ln elasticities and USALI GOP flow-through
GRI_BASE_SCORE: float = 86.0
GRI_TARGET_SCORE: float = 88.0
ANDERSON_BETA_ADR: float = 0.89
ANDERSON_BETA_OCC: float = 0.54
GOP_MARGIN_ADR: float = 0.80
GOP_MARGIN_OCC: float = 0.60
S1_REPUTATION_CAPTURE_SHARE: float = 0.50

# OTA channel disintermediation
OTA_CHANNEL_SHARE: float = 0.40
OTA_SHIFT_RATE: float = 0.085
OTA_GROSS_COMMISSION: float = 0.18
ACQUIRING_COST_RATE: float = 0.015
LOYALTY_COST_RATE: float = 0.030

# Ancillary upsell (Scenario 1 digital vs Scenario 2-3 digital + kiosks)
ANCILLARY_S1_PENETRATION: float = 0.38
ANCILLARY_S1_UPLIFT_RUB: float = 160.0
ANCILLARY_S1_GOP_MARGIN: float = 0.48
ANCILLARY_S2_PENETRATION: float = 0.50
ANCILLARY_S2_UPLIFT_RUB: float = 175.0
ANCILLARY_S2_GOP_MARGIN: float = 0.50

# Labor optimization & front-desk turnover reduction
LABOR_FTE_SAVED: int = 73
LABOR_MONTHLY_COST_RUB: float = 65_000.0
FRONT_DESK_HEADCOUNT: int = 336
BASE_TURNOVER_RATE: float = 0.80
TURNOVER_REDUCTION_RATE: float = 0.35
REPLACEMENT_COST_RUB: float = 302_000.0

# Smart HVAC norms from agent_16 (network 11,000-room physical base)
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

# GPU cluster BOM and Cloud API tokenomics (agent_11 topology + 67.4% occupancy)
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
    """Calculate Smart HVAC energy savings, Scope 1/2 CO2 reduction, and honest CAPEX.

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


def compute_drivers(
    k_ru: float = 0.50,
    eligible_hvac_rooms: int = HVAC_ELIGIBLE_ROOMS_DEFAULT,
    eligible_hvac_hotels: int | None = None,
) -> dict[str, Any]:
    """Compute all operational, econometric, ESG, and GPU drivers from base assumptions."""
    k_ru_val = _require_finite_float(k_ru, "k_ru", min_value=0.0, max_value=2.0)
    base = get_cosmos_2025_base()
    occupied_nights = float(base["occupied_room_nights"])
    base_room_revenue_mln = float(base["base_room_revenue_mln"])

    # 1. Anderson (Cornell ln-ln) reputation effect + USALI GOP flow-through
    rel_gri = (GRI_TARGET_SCORE / GRI_BASE_SCORE) - 1.0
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
        "gri_base": GRI_BASE_SCORE,
        "gri_target": GRI_TARGET_SCORE,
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
    }

    # 2. OTA channel disintermediation
    net_comm_rate = OTA_GROSS_COMMISSION - ACQUIRING_COST_RATE - LOYALTY_COST_RATE
    savings_per_night_rub = COSMOS_ADR_RUB * net_comm_rate
    ota_nights = occupied_nights * OTA_CHANNEL_SHARE
    shifted_nights = ota_nights * OTA_SHIFT_RATE
    ota_ebitda_mln = shifted_nights * savings_per_night_rub / 1_000_000.0

    ota_channel_shift = {
        "ota_share": OTA_CHANNEL_SHARE,
        "shift_rate": OTA_SHIFT_RATE,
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

    # 3. Ancillary upsell
    ancillary_s1_mln = (
        occupied_nights
        * ANCILLARY_S1_PENETRATION
        * ANCILLARY_S1_UPLIFT_RUB
        * ANCILLARY_S1_GOP_MARGIN
        / 1_000_000.0
    )
    ancillary_s2_mln = (
        occupied_nights
        * ANCILLARY_S2_PENETRATION
        * ANCILLARY_S2_UPLIFT_RUB
        * ANCILLARY_S2_GOP_MARGIN
        / 1_000_000.0
    )
    ancillary_upsell = {
        "s1": {
            "penetration": ANCILLARY_S1_PENETRATION,
            "uplift_rub": ANCILLARY_S1_UPLIFT_RUB,
            "gop_margin": ANCILLARY_S1_GOP_MARGIN,
            "ebitda_mln": ancillary_s1_mln,
        },
        "s2_s3": {
            "penetration": ANCILLARY_S2_PENETRATION,
            "uplift_rub": ANCILLARY_S2_UPLIFT_RUB,
            "gop_margin": ANCILLARY_S2_GOP_MARGIN,
            "ebitda_mln": ancillary_s2_mln,
        },
        "ancillary_s1_mln": ancillary_s1_mln,
        "ancillary_s2_mln": ancillary_s2_mln,
    }

    # 4. Labor FOT & turnover reduction
    fot_savings_mln = LABOR_FTE_SAVED * LABOR_MONTHLY_COST_RUB * 12.0 / 1_000_000.0
    turnover_savings_mln = (
        FRONT_DESK_HEADCOUNT
        * BASE_TURNOVER_RATE
        * TURNOVER_REDUCTION_RATE
        * REPLACEMENT_COST_RUB
        / 1_000_000.0
    )
    labor_and_turnover = {
        "fte_saved": LABOR_FTE_SAVED,
        "monthly_fte_cost_rub": LABOR_MONTHLY_COST_RUB,
        "fot_savings_mln": fot_savings_mln,
        "front_desk_headcount": FRONT_DESK_HEADCOUNT,
        "base_turnover_rate": BASE_TURNOVER_RATE,
        "turnover_reduction_rate": TURNOVER_REDUCTION_RATE,
        "replacement_cost_rub": REPLACEMENT_COST_RUB,
        "turnover_savings_mln": turnover_savings_mln,
        "total_labor_ebitda_mln": fot_savings_mln + turnover_savings_mln,
    }

    # 5. Smart HVAC, Kiosks, GPU, Partner synergy
    hvac_model = compute_hvac_model(
        eligible_rooms=eligible_hvac_rooms,
        eligible_hotels=eligible_hvac_hotels,
    )
    kiosk_capex = compute_kiosk_model()
    gpu_tokenomics = compute_gpu_tokenomics()
    partner_synergy = compute_partner_synergy()

    return {
        "reputation_anderson": reputation_anderson,
        "ota_channel_shift": ota_channel_shift,
        "ancillary_upsell": ancillary_upsell,
        "labor_and_turnover": labor_and_turnover,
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

    # Phase 0 IT Core starts at t=0; Phases 1-3 at their phase start months (4, 7, 13)
    for phase in phases:
        p_idx = int(phase["phase"])
        capex = float(phase["capex_mln"])
        target_month = 0 if p_idx == 0 else int(phase["start_month"])
        schedule[target_month] = schedule.get(target_month, 0.0) + capex

    # Kiosks & Smart HVAC deploy uniformly across Months 4..18 (15 months)
    if include_hardware:
        hw_months = HARDWARE_DEPLOY_END_MONTH - HARDWARE_DEPLOY_START_MONTH + 1
        monthly_hw_tranche = (kiosk_capex_mln + hvac_capex_mln) / float(hw_months)
        for month in range(HARDWARE_DEPLOY_START_MONTH, HARDWARE_DEPLOY_END_MONTH + 1):
            schedule[month] = schedule.get(month, 0.0) + monthly_hw_tranche

    # Sovereign GPU cluster 12x L40S and partner API gateways deploy at Month 7 (Phase 2 start)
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
    if net_cf_runrate_mln <= 0.0:
        raise ValueError(
            f"Scenario {scenario_id} net_cf_runrate_mln must be positive, got {net_cf_runrate_mln}"
        )
    payback_runrate_months = capex_mln / net_cf_runrate_mln * 12.0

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
            active_rooms = _effective_active_rooms(month, phases)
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
    irr_annual_pct = compute_irr_annual_pct(raw_cfs)
    payback_calendar_months = compute_calendar_payback_months(raw_cfs)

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

    # Scenario 1: IT Core (no kiosks, no Smart HVAC)
    s1_capex = {"it_core_platform": it_core_capex_mln}
    s1_opex = {"it_core_cloud_and_support": IT_CORE_ANNUAL_OPEX_MLN}
    s1_ebitda = {
        "reputation": float(rep["reputation_ebitda_s1_mln"]),
        "ota_shift": float(ota["ota_ebitda_mln"]),
        "ancillary": float(anc["ancillary_s1_mln"]),
        "fot_optimization": float(labor["fot_savings_mln"]),
        "turnover_reduction": float(labor["turnover_savings_mln"]),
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
        partner_ecosystem_gmv_mln=0.0,
    )

    # Scenario 2: Hospitality Full (IT Core + 88 Kiosks + Smart HVAC on 6,500 eligible rooms)
    s2_capex = {
        "it_core_platform": it_core_capex_mln,
        "kiosks_88_units": float(kiosks["capex_mln"]),
        "smart_hvac_6500_rooms": float(hvac["capex_mln"]),
    }
    s2_opex = {
        "it_core_cloud_and_support": IT_CORE_ANNUAL_OPEX_MLN,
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
        partner_ecosystem_gmv_mln=float(partner["partner_ecosystem_gmv_mln"]),
        pre_m7_gross_ebitda_mln=float(s2["gross_ebitda_mln"]),
        pre_m7_opex_mln=float(s2["opex_mln"]),
        post_m7_fixed_opex_mln=float(gpu["own_annual_opex_mln"]),
    )

    return {"s1": s1, "s2": s2, "s3": s3}


def compute_sensitivity(
    k_ru_values: tuple[float, ...] = (0.25, 0.50, 0.75),
    discount_rates: tuple[float, ...] = (0.16, 0.18, 0.20),
) -> dict[str, Any]:
    """Build sensitivity matrix across k_ru and discount_rate for Scenarios 1 and 2."""
    k_vals = [
        _require_finite_float(k, f"k_ru_values[{i}]", min_value=0.0, max_value=2.0)
        for i, k in enumerate(k_ru_values)
    ]
    r_vals = [
        _require_finite_float(r, f"discount_rates[{i}]", min_value=0.0, max_value=0.99)
        for i, r in enumerate(discount_rates)
    ]
    phases = get_roadmap_phases()

    records: list[dict[str, Any]] = []
    matrix: dict[str, dict[str, dict[str, dict[str, float]]]] = {"s1": {}, "s2": {}}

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
                scen = scenarios[scen_id]
                entry = {
                    "gross_ebitda_mln": float(scen["gross_ebitda_mln"]),
                    "net_cf_runrate_mln": float(scen["net_cf_runrate_mln"]),
                    "npv_3y_mln": float(scen["npv_3y_mln"]),
                    "irr_annual_pct": float(scen["irr_annual_pct"]),
                    "payback_calendar_months": float(scen["payback_calendar_months"]),
                }
                matrix[scen_id][k_key][r_key] = entry
                records.append(
                    {
                        "scenario": scen_id,
                        "k_ru": k_val,
                        "discount_rate": r_val,
                        **entry,
                    }
                )

    return {
        "k_ru_values": k_vals,
        "discount_rates": r_vals,
        "records": records,
        "s1": matrix["s1"],
        "s2": matrix["s2"],
    }


def calculate_all_models(
    k_ru: float = 0.50,
    discount_rate: float = DEFAULT_DISCOUNT_RATE,
) -> dict[str, Any]:
    """Compute the full financial, econometric, ESG, GPU, and sensitivity model."""
    k_ru_val = _require_finite_float(k_ru, "k_ru", min_value=0.0, max_value=2.0)
    r_val = _require_finite_float(discount_rate, "discount_rate", min_value=0.0, max_value=0.99)

    cosmos_2025 = get_cosmos_2025_base()
    roadmap_phases = get_roadmap_phases()
    drivers = compute_drivers(k_ru=k_ru_val)
    scenarios = _build_all_scenarios(
        phases=roadmap_phases,
        drivers=drivers,
        discount_rate=r_val,
    )
    sensitivity = compute_sensitivity()

    return {
        "accounting_standard": "USALI 12th Revised Edition",
        "parameters": {
            "k_ru": k_ru_val,
            "discount_rate": r_val,
            "dcf_horizon_months": DCF_HORIZON_MONTHS,
            "stabilization_lag_months": STABILIZATION_LAG_MONTHS,
        },
        "cosmos_2025": cosmos_2025,
        "roadmap_phases": roadmap_phases,
        "drivers": drivers,
        "hvac_model": drivers["hvac_model"],
        "kiosk_capex": drivers["kiosk_capex"],
        "gpu_tokenomics": drivers["gpu_tokenomics"],
        "partner_synergy": drivers["partner_synergy"],
        "scenarios": scenarios,
        "sensitivity": sensitivity,
    }


__all__ = [
    "calculate_all_models",
    "compute_calendar_payback_months",
    "compute_drivers",
    "compute_gpu_tokenomics",
    "compute_hvac_model",
    "compute_irr_annual_pct",
    "compute_kiosk_model",
    "compute_npv_mln",
    "compute_partner_synergy",
    "compute_sensitivity",
    "get_cosmos_2025_base",
    "get_roadmap_phases",
]


if __name__ == "__main__":
    summary = calculate_all_models()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
