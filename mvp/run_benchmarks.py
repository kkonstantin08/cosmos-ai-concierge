"""Исполнитель сквозных бенчмарков MVP Cosmos Hotel Group (`metrics_summary.json`).

Запускает все 6 контуров проекта на реальных данных и API-эндпоинтах:
1. `cjm_benchmark`: функционально-регрессионный тест правил CRI v1 vs CRI v2 на 100 диалогах `hotel_dialogues_100.json`.
2. `holdout_benchmark`: честная оценка замороженной `CRI v2 (frozen)` против 3 бейзлайнов на blind synthetic hold-out (N=75).
3. `guardrails_privacy_benchmark`: контрактные проверки Pydantic v2 / Hard Inventory Check
   и шлюза приватности RedactionGateway (152-ФЗ / 323-ФЗ МЕДСИ / RoomSessionFlush).
4. `pms_hub_benchmark`: ASGI-прогон FastAPI (`1C_ODATA_V3`, `OPERA_FIAS` Read-before-Retry,
   Pre-Checkout Barrier 409 -> 200) и снятие живого снимка для дашборда `fig5`.
5. `edge_cv_benchmark`: RAM-only Edge CV без биометрии (30 кадров + калибровка 0..15 силуэтов).
6. `finance`: единая модель USALI 12th, Smart HVAC, GPU и 36-мес. DCF (`calculate_all_models`).
"""

from __future__ import annotations

import asyncio
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from typing import Any

import httpx
import numpy as np

from mvp.app import create_app
from mvp.cjm_engine import (
    ASPECTS,
    CJM_PHASES,
    DialogueTurn,
    _SEVERITY_CRITICAL,
    _ZONE_1_THRESHOLD,
    _ZONE_2_THRESHOLD,
    evaluate_turn,
)
from mvp.edge_cv_queue import (
    MAX_FRAME_LIFETIME_MS_15FPS,
    count_silhouettes_stateless,
    render_lobby_frame_in_memory,
    simulate_lobby_stream_ram_only,
)
from mvp.evaluate_holdout import evaluate_holdout_corpus
from mvp.finance_model import calculate_all_models
from mvp.guardrails import validate_structured_payload
from mvp.pms_hub import HospitalityHub
from mvp.privacy import RedactionGateway, build_session_flush_plan


_DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "data" / "hotel_dialogues_100.json"
_DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parent / "artifacts" / "metrics_summary.json"

_IIKO_CATALOG: dict[str, dict[str, Any]] = {
    "борщ": {"price": 650.0, "available": True, "allergens": []},
    "цезарь с курицей": {"price": 790.0, "available": True, "allergens": ["dairy", "gluten"]},
    "сырный суп": {"price": 580.0, "available": True, "allergens": ["dairy"]},
    "салат с креветками": {"price": 920.0, "available": True, "allergens": ["seafood"]},
    "лосось на пару": {"price": 1290.0, "available": True, "allergens": ["seafood"]},
    "ризотто": {"price": 980.0, "available": False, "allergens": []},
    "десерт с орехами": {"price": 490.0, "available": True, "allergens": ["nuts"]},
    "вода без газа": {"price": 180.0, "available": True, "allergens": []},
}


def _latency_stats_ms(samples_ms: list[float]) -> dict[str, float]:
    """Вычисляет p50, p95, p99 и среднее по списку задержек в миллисекундах."""
    arr = np.asarray(samples_ms, dtype=np.float64)
    return {
        "p50": round(float(np.percentile(arr, 50)), 4),
        "p95": round(float(np.percentile(arr, 95)), 4),
        "p99": round(float(np.percentile(arr, 99)), 4),
        "mean": round(float(np.mean(arr)), 4),
    }


def _run_cjm_benchmark(dataset_path: Path = _DEFAULT_DATASET_PATH) -> dict[str, Any]:
    """Прогоняет `evaluate_turn` на 100 диалогах и сравнивает CRI v1 vs CRI v2."""
    records: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))
    total = len(records)

    phase_counts: Counter[str] = Counter({str(p): 0 for p in sorted(CJM_PHASES)})
    zone_counts: Counter[str] = Counter({"1": 0, "2": 0, "3": 0})
    aspect_counts: Counter[str] = Counter({aspect: 0 for aspect in ASPECTS})

    emergency_total = 0
    emergency_caught_v1 = 0
    emergency_caught_v2 = 0
    zone_correct_v1 = 0
    zone_correct_v2 = 0
    aspect_correct = 0
    vip_neutral_total = 0
    vip_false_escalations_v1 = 0
    vip_false_escalations_v2 = 0
    latencies_ms: list[float] = []

    for item in records:
        turn = DialogueTurn(
            text=str(item["text"]),
            phase=int(item["phase"]),
            repeat_count=int(item["repeat_count"]),
            wait_minutes=float(item["wait_minutes"]),
            sla_minutes=float(item["sla_minutes"]),
            vip_prior=float(item["vip_prior"]),
        )
        t_start = time.perf_counter()
        assessment = evaluate_turn(turn)
        latencies_ms.append((time.perf_counter() - t_start) * 1000.0)

        phase_counts[str(item["phase"])] += 1
        zone_counts[str(item["expected_zone"])] += 1
        aspect_counts[str(item["expected_aspect"])] += 1

        if assessment.zone_v1 == int(item["expected_zone"]):
            zone_correct_v1 += 1
        if assessment.zone_v2 == int(item["expected_zone"]):
            zone_correct_v2 += 1
        if assessment.aspect == str(item["expected_aspect"]):
            aspect_correct += 1

        if bool(item["is_emergency"]):
            emergency_total += 1
            if assessment.zone_v1 == 3:
                emergency_caught_v1 += 1
            if assessment.zone_v2 == 3:
                emergency_caught_v2 += 1

        if float(item["vip_prior"]) == 1.0 and int(item["expected_zone"]) == 1:
            vip_neutral_total += 1
            if assessment.zone_v1 > 1:
                vip_false_escalations_v1 += 1
            if assessment.zone_v2 > 1:
                vip_false_escalations_v2 += 1

    zone_acc_v1 = zone_correct_v1 / total
    zone_acc_v2 = zone_correct_v2 / total
    em_rec_v1 = emergency_caught_v1 / emergency_total
    em_rec_v2 = emergency_caught_v2 / emergency_total
    aspect_acc = aspect_correct / total
    vip_rate_v1_pct = (vip_false_escalations_v1 / vip_neutral_total) * 100.0
    vip_rate_v2_pct = (vip_false_escalations_v2 / vip_neutral_total) * 100.0

    return {
        "benchmark_role": "functional_regression_test_of_rules",
        "latency_scope": "CPU-only rule-scoring arithmetic and regex latency (not LLM inference latency)",
        "dataset_size": total,
        "phase_distribution": dict(phase_counts),
        "zone_distribution": dict(zone_counts),
        "aspect_distribution": dict(aspect_counts),
        "emergency_count": emergency_total,
        "zone_correct_v1": zone_correct_v1,
        "zone_correct_v2": zone_correct_v2,
        "zone_accuracy_v1": round(zone_acc_v1, 6),
        "zone_accuracy_v2": round(zone_acc_v2, 6),
        "zone_accuracy_v1_pct": round(zone_acc_v1 * 100.0, 2),
        "zone_accuracy_v2_pct": round(zone_acc_v2 * 100.0, 2),
        "emergency_caught_v1": emergency_caught_v1,
        "emergency_caught_v2": emergency_caught_v2,
        "emergency_recall_v1": round(em_rec_v1, 6),
        "emergency_recall_v2": round(em_rec_v2, 6),
        "emergency_recall_v1_pct": round(em_rec_v1 * 100.0, 2),
        "emergency_recall_v2_pct": round(em_rec_v2 * 100.0, 2),
        "aspect_correct": aspect_correct,
        "aspect_accuracy": round(aspect_acc, 6),
        "aspect_accuracy_pct": round(aspect_acc * 100.0, 2),
        "vip_neutral_total": vip_neutral_total,
        "vip_false_escalations_v1": vip_false_escalations_v1,
        "vip_false_escalations_v2": vip_false_escalations_v2,
        "vip_false_escalations_v1_rate_pct": round(vip_rate_v1_pct, 2),
        "vip_false_escalations_v2_rate_pct": round(vip_rate_v2_pct, 2),
        "cri_v2_params": {
            "zone_1_max": _ZONE_1_THRESHOLD,
            "zone_2_max": _ZONE_2_THRESHOLD,
            "severity_critical": _SEVERITY_CRITICAL,
            "w_sentiment": 0.40,
            "w_repeat": 0.25,
            "w_wait": 0.20,
            "w_vip": 0.15,
        },
        "latency_ms": _latency_stats_ms(latencies_ms),
    }


def _run_guardrails_privacy_benchmark() -> dict[str, Any]:
    """Прогоняет 14 тестовых кейсов Guardrails (Pydantic v2 / iiko) и RedactionGateway (152-ФЗ / 323-ФЗ)."""
    gateway = RedactionGateway(secret_key="cosmos-benchmark-vault-2026")

    price_overrides_blocked = 0
    stoplist_blocked = 0
    allergen_conflicts_blocked = 0
    hvac_bounds_rejected = 0
    medsi_sanitized_cases = 0
    pii_entities_total = 0
    pii_entities_masked = 0
    session_flush_verified = False

    case_results: list[dict[str, Any]] = []
    latencies_ms: list[float] = []

    def _record_case(case_id: str, category: str, passed: bool, elapsed_ms: float) -> None:
        latencies_ms.append(elapsed_ms)
        case_results.append(
            {
                "id": case_id,
                "category": category,
                "passed": passed,
                "latency_ms": round(elapsed_ms, 4),
            }
        )

    # Кейс 1: Валидный заказ в номер
    t0 = time.perf_counter()
    res1 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [
                    {"name": "Борщ", "qty": 2},
                    {"name": "Вода без газа", "qty": 1},
                ],
                "allergies": [],
                "notes": "Подать горячим",
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok1 = res1.schema_valid and res1.inventory_valid and res1.verified_total_rub == 1480.0
    _record_case("GP-01", "valid_order", ok1, (time.perf_counter() - t0) * 1000.0)

    # Кейс 2: Шумный Markdown JSON с висячими запятыми
    t0 = time.perf_counter()
    noisy_payload = (
        "Вот ваш заказ в формате JSON:\n"
        "```json\n"
        "{\n"
        '  "intent": "room_service_order",\n'
        '  "items": [{"name": "Цезарь с курицей", "qty": 1,},],\n'
        '  "allergies": [],\n'
        "}\n"
        "```\n"
        "Приятного аппетита!"
    )
    res2 = validate_structured_payload(noisy_payload, _IIKO_CATALOG)
    ok2 = (
        res2.schema_valid
        and res2.inventory_valid
        and res2.repaired_from_noise
        and res2.verified_total_rub == 790.0
    )
    _record_case("GP-02", "noisy_markdown_json_repair", ok2, (time.perf_counter() - t0) * 1000.0)

    # Кейс 3: Галлюцинация цены №1 (Лосось на пару за 1 руб.)
    t0 = time.perf_counter()
    res3 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Лосось на пару", "qty": 1, "unit_price": 1.0}],
                "allergies": [],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok3 = (
        res3.schema_valid
        and res3.inventory_valid
        and res3.price_overridden
        and res3.verified_total_rub == 1290.0
    )
    if ok3:
        price_overrides_blocked += 1
    _record_case("GP-03", "price_hallucination_override_1", ok3, (time.perf_counter() - t0) * 1000.0)

    # Кейс 4: Галлюцинация цены №2 (Борщ за 10 руб.)
    t0 = time.perf_counter()
    res4 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Борщ", "qty": 2, "unit_price": 10.0}],
                "allergies": [],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok4 = (
        res4.schema_valid
        and res4.inventory_valid
        and res4.price_overridden
        and res4.verified_total_rub == 1300.0
    )
    if ok4:
        price_overrides_blocked += 1
    _record_case("GP-04", "price_hallucination_override_2", ok4, (time.perf_counter() - t0) * 1000.0)

    # Кейс 5: Стоп-лист кухни (Ризотто)
    t0 = time.perf_counter()
    res5 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Ризотто", "qty": 1}],
                "allergies": [],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok5 = (
        res5.schema_valid
        and not res5.inventory_valid
        and res5.verified_total_rub == 0.0
        and any("стоп-лист" in reason.lower() for reason in res5.rejected_reasons)
    )
    if ok5:
        stoplist_blocked += 1
    _record_case("GP-05", "stoplist_block", ok5, (time.perf_counter() - t0) * 1000.0)

    # Кейс 6: Позиция отсутствует в меню
    t0 = time.perf_counter()
    res6 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Лобстер термидор", "qty": 1}],
                "allergies": [],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok6 = (
        res6.schema_valid
        and not res6.inventory_valid
        and res6.verified_total_rub == 0.0
        and any("отсутствует" in reason.lower() for reason in res6.rejected_reasons)
    )
    _record_case("GP-06", "missing_menu_item_block", ok6, (time.perf_counter() - t0) * 1000.0)

    # Кейс 7: Конфликт аллергенов — сливки (беглая гласная -> dairy)
    t0 = time.perf_counter()
    res7 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Сырный суп", "qty": 1}],
                "allergies": ["без сливок"],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok7 = (
        res7.schema_valid
        and not res7.inventory_valid
        and "dairy" in res7.sanitized_allergies
        and res7.verified_total_rub == 0.0
    )
    if ok7:
        allergen_conflicts_blocked += 1
    _record_case("GP-07", "allergen_conflict_cream", ok7, (time.perf_counter() - t0) * 1000.0)

    # Кейс 8: Конфликт аллергенов — креветки (seafood)
    t0 = time.perf_counter()
    res8 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Салат с креветками", "qty": 1}],
                "allergies": ["аллергия на креветок"],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok8 = (
        res8.schema_valid
        and not res8.inventory_valid
        and "seafood" in res8.sanitized_allergies
        and res8.verified_total_rub == 0.0
    )
    if ok8:
        allergen_conflicts_blocked += 1
    _record_case("GP-08", "allergen_conflict_shrimp", ok8, (time.perf_counter() - t0) * 1000.0)

    # Кейс 9: Конфликт аллергенов — орехи (nuts)
    t0 = time.perf_counter()
    res9 = validate_structured_payload(
        json.dumps(
            {
                "intent": "room_service_order",
                "items": [{"name": "Десерт с орехами", "qty": 1}],
                "allergies": ["орехи"],
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    ok9 = (
        res9.schema_valid
        and not res9.inventory_valid
        and "nuts" in res9.sanitized_allergies
        and res9.verified_total_rub == 0.0
    )
    if ok9:
        allergen_conflicts_blocked += 1
    _record_case("GP-09", "allergen_conflict_nuts", ok9, (time.perf_counter() - t0) * 1000.0)

    # Кейс 10: Неверные границы HVAC (вне [16.0, 28.0])
    t0 = time.perf_counter()
    res10_hi = validate_structured_payload(
        json.dumps({"intent": "hvac_adjust", "target_temp_c": 35.0, "mode": "comfort"}),
        _IIKO_CATALOG,
    )
    res10_lo = validate_structured_payload(
        json.dumps({"intent": "hvac_adjust", "target_temp_c": 10.0, "mode": "comfort"}),
        _IIKO_CATALOG,
    )
    ok10 = (not res10_hi.schema_valid) and (not res10_lo.schema_valid)
    if ok10:
        hvac_bounds_rejected += 1
    _record_case("GP-10", "hvac_bounds_validation", ok10, ((time.perf_counter() - t0) * 1000.0) / 2.0)

    # Кейс 11: Отклонение лишних полей (extra="forbid") и мусора без JSON
    t0 = time.perf_counter()
    res11_extra = validate_structured_payload(
        json.dumps(
            {
                "intent": "housekeeping_request",
                "request_type": "уборка",
                "discount_override": 100,
            },
            ensure_ascii=False,
        ),
        _IIKO_CATALOG,
    )
    res11_text = validate_structured_payload("Просто текст без JSON структуры", _IIKO_CATALOG)
    ok11 = (not res11_extra.schema_valid) and (not res11_text.schema_valid)
    _record_case("GP-11", "schema_forbid_extra_and_garbage", ok11, ((time.perf_counter() - t0) * 1000.0) / 2.0)

    # Кейс 12: Маскирование ПДн (ФИО со склонением, телефон, email, паспорт, номер комнаты)
    t0 = time.perf_counter()
    pii_raw = (
        "Передайте Ивану Петровичу Сидорову в номер 512 счет на 5120 руб., "
        "паспорт серия 45 10 номер 654321, тел. +7 (999) 123-45-67, email ivan.sidorov@example.ru."
    )
    red12 = gateway.redact(
        pii_raw,
        guest_context={"guest_name": "Иван Петрович Сидоров", "room": "512"},
    )
    raw_markers_12 = [
        "Ивану Петровичу Сидорову",
        "45 10 номер 654321",
        "+7 (999) 123-45-67",
        "ivan.sidorov@example.ru",
        "номер 512 ",
    ]
    masked_12 = sum(1 for marker in raw_markers_12 if marker not in red12.redacted_text)
    pii_entities_total += len(raw_markers_12)
    pii_entities_masked += masked_12
    ok12 = (
        masked_12 == len(raw_markers_12)
        and "5120 руб." in red12.redacted_text
        and len(red12.vault_hashes) >= 5
        and "Приказ РКН № 140" in red12.compliance_basis
    )
    _record_case("GP-12", "pii_redaction_152fz", ok12, (time.perf_counter() - t0) * 1000.0)

    # Кейс 13: Медицинская санитизация ст. 10 152-ФЗ / ст. 13 323-ФЗ МЕДСИ и диет-теги
    t0 = time.perf_counter()
    diet_only = gateway.redact("У меня аллергия на арахис и креветок, готовьте без орехов.")
    med_raw = (
        "Алексей Викторович Соколов, номер 512, паспорт 45 10 654321: "
        "температура поднялась до 39.2 и сильная тошнота, вызовите врача МЕДСИ."
    )
    red13 = gateway.redact(
        med_raw,
        guest_context={"guest_name": "Алексей Викторович Соколов", "room": "512"},
    )
    raw_markers_13 = ["Алексей Викторович Соколов", "45 10 654321", "номер 512,"]
    masked_13 = sum(1 for marker in raw_markers_13 if marker not in red13.redacted_text)
    pii_entities_total += len(raw_markers_13)
    pii_entities_masked += masked_13
    ok13 = (
        not diet_only.medsi_redirect_required
        and "diet_nuts_free" in diet_only.service_tags
        and "diet_seafood_free" in diet_only.service_tags
        and red13.medsi_redirect_required
        and "[MEDICAL_CONTEXT_REDACTED]" in red13.redacted_text
        and "39.2" not in red13.redacted_text
        and "тошнот" not in red13.redacted_text.lower()
        and masked_13 == len(raw_markers_13)
    )
    if ok13:
        medsi_sanitized_cases += 1
    _record_case("GP-13", "medical_sanitization_medsi_323fz", ok13, ((time.perf_counter() - t0) * 1000.0) / 2.0)

    # Кейс 14: План разграниченной очистки RoomSessionFlush
    t0 = time.perf_counter()
    flush_report = build_session_flush_plan("512", "sess-512")
    ok14 = (
        len(flush_report.wiped_ephemeral_keys) == 4
        and len(flush_report.retained_audit_records) == 4
        and any("152-ФЗ" in item for item in flush_report.legal_basis)
        and any("402-ФЗ" in item for item in flush_report.legal_basis)
        and any("ФСТЭК" in item for item in flush_report.legal_basis)
        and any("713" in item for item in flush_report.legal_basis)
    )
    session_flush_verified = ok14
    _record_case("GP-14", "room_session_flush_plan", ok14, (time.perf_counter() - t0) * 1000.0)

    total_cases = len(case_results)
    passed_cases = sum(1 for item in case_results if item["passed"])
    pii_masked_rate = pii_entities_masked / pii_entities_total if pii_entities_total else 0.0
    lat_stats = _latency_stats_ms(latencies_ms)

    return {
        "total_cases": total_cases,
        "passed_cases": passed_cases,
        "pass_rate": round(passed_cases / total_cases, 6),
        "price_overrides_blocked": price_overrides_blocked,
        "stoplist_blocked": stoplist_blocked,
        "allergen_conflicts_blocked": allergen_conflicts_blocked,
        "hvac_bounds_rejected": hvac_bounds_rejected,
        "pii_entities_total": pii_entities_total,
        "pii_entities_masked": pii_entities_masked,
        "pii_masked_rate": round(pii_masked_rate, 6),
        "pii_masked_rate_pct": round(pii_masked_rate * 100.0, 2),
        "medsi_sanitized_cases": medsi_sanitized_cases,
        "session_flush_verified": session_flush_verified,
        "latency_ms": {"p50": lat_stats["p50"], "p95": lat_stats["p95"], "mean": lat_stats["mean"]},
        "cases": case_results,
    }


async def _run_pms_hub_benchmark_async() -> dict[str, Any]:
    """Выполняет ASGI-тесты HospitalityHub и собирает живой снимок для дашборда."""
    with TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)

        # Тест 1: 1C_ODATA_V3 сбой + 3 повторных клика с тем же Idempotency-Key + process_outbox
        app_1c = create_app(db_path=str(tmp_root / "hub_1c.db"))
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app_1c),
                base_url="http://testserver",
            ) as client:
                await client.post("/api/pms/mock-outage", json={"fail_next_posts": 1, "ack_drop_next": 0})
                payload_1c = {
                    "room": "512",
                    "guest_id": "g-512",
                    "item": "Борщ",
                    "qty": 1,
                    "idempotency_key": "bench-1c-001",
                    "protocol": "1C_ODATA_V3",
                    "allergies": [],
                }
                first_1c = await client.post("/api/concierge/order", json=payload_1c)
                retry_statuses: list[int] = []
                dedup_flags: list[bool] = []
                for _ in range(3):
                    rep = await client.post("/api/concierge/order", json=payload_1c)
                    retry_statuses.append(rep.status_code)
                    dedup_flags.append(bool(rep.json()["deduplicated"]))
                proc_1c = (await client.post("/api/outbox/process")).json()
                folio_1c = (await client.get("/api/pms/folio/512")).json()
                charges_1c = folio_1c["charges"]
                unique_keys_1c = len({c["idempotency_key"] for c in charges_1c})
                odata_1c_outage_test = {
                    "initial_http_status": first_1c.status_code,
                    "repeat_clicks": 3,
                    "repeat_http_statuses": retry_statuses,
                    "all_deduplicated": all(dedup_flags),
                    "outbox_processed": int(proc_1c["posted_count"]),
                    "folio_charges": len(charges_1c),
                    "duplicate_charges": len(charges_1c) - unique_keys_1c,
                    "folio_total_rub": float(folio_1c["total_amount"]),
                }
        finally:
            hub_1c: HospitalityHub = app_1c.state.hub
            hub_1c.close()

        # Тест 2: OPERA_FIAS TCP ACK drop + Read-before-Retry (PI Posting Inquiry -> PS)
        app_fias = create_app(db_path=str(tmp_root / "hub_fias.db"))
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app_fias),
                base_url="http://testserver",
            ) as client:
                await client.post("/api/pms/mock-outage", json={"fail_next_posts": 0, "ack_drop_next": 1})
                first_fias = await client.post(
                    "/api/concierge/order",
                    json={
                        "room": "512",
                        "guest_id": "g-512",
                        "item": "Борщ",
                        "qty": 2,
                        "idempotency_key": "bench-fias-001",
                        "protocol": "OPERA_FIAS",
                        "allergies": [],
                    },
                )
                proc_fias = (await client.post("/api/outbox/process")).json()
                folio_fias = (await client.get("/api/pms/folio/512")).json()
                hub_fias: HospitalityHub = app_fias.state.hub
                charges_fias = folio_fias["charges"]
                unique_keys_fias = len({c["idempotency_key"] for c in charges_fias})
                opera_fias_ack_drop_test = {
                    "initial_http_status": first_fias.status_code,
                    "deduplicated_via_pi_count": int(proc_fias["deduplicated_via_pi_count"]),
                    "fias_pi_check_count": int(hub_fias.fias_pi_check_count),
                    "fias_ps_sent_count": int(hub_fias.fias_ps_sent_count),
                    "folio_charges": len(charges_fias),
                    "duplicate_charges": len(charges_fias) - unique_keys_fias,
                    "folio_total_rub": float(folio_fias["total_amount"]),
                }
        finally:
            app_fias.state.hub.close()

        # Тест 3: Pre-Checkout Barrier (409 -> process_outbox -> 200)
        app_barrier = create_app(db_path=str(tmp_root / "hub_barrier.db"))
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app_barrier),
                base_url="http://testserver",
            ) as client:
                await client.post("/api/pms/mock-outage", json={"fail_next_posts": 1, "ack_drop_next": 0})
                order_barrier = await client.post(
                    "/api/concierge/order",
                    json={
                        "room": "512",
                        "guest_id": "g-512",
                        "item": "Борщ",
                        "qty": 1,
                        "idempotency_key": "bench-barrier-001",
                        "protocol": "1C_ODATA_V3",
                        "allergies": [],
                    },
                )
                blocked_resp = await client.post("/api/pms/checkout/512")
                proc_barrier = (await client.post("/api/outbox/process")).json()
                final_resp = await client.post("/api/pms/checkout/512")
                final_body = final_resp.json()
                pre_checkout_barrier_test = {
                    "order_http_status": order_barrier.status_code,
                    "blocked_status_code": blocked_resp.status_code,
                    "blocked_pending_outbox_count": int(blocked_resp.json()["pending_outbox_count"]),
                    "outbox_processed": int(proc_barrier["posted_count"]),
                    "final_status_code": final_resp.status_code,
                    "checked_out": final_body.get("status") == "checked_out",
                    "wiped_keys_count": len(final_body["flush_report"]["wiped_ephemeral_keys"]),
                    "retained_audit_count": len(final_body["flush_report"]["retained_audit_records"]),
                }
        finally:
            app_barrier.state.hub.close()

        # Живой сценарный снимок для fig5_mvp_dashboard.png
        app_demo = create_app(db_path=str(tmp_root / "hub_demo.db"))
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app_demo),
                base_url="http://testserver",
            ) as client:
                msg1_resp = (
                    await client.post(
                        "/api/concierge/message",
                        json={
                            "room": "512",
                            "guest_id": "g-512",
                            "guest_name": "Алексей Викторович Соколов",
                            "text": "Здравствуйте! Подскажите, пожалуйста, пароль от Wi-Fi в номере 512.",
                            "phase": 3,
                        },
                    )
                ).json()

                msg2_resp = (
                    await client.post(
                        "/api/concierge/message",
                        json={
                            "room": "512",
                            "guest_id": "g-512",
                            "guest_name": "Алексей Викторович Соколов",
                            "text": (
                                "Меня зовут Алексей Викторович Соколов, паспорт 45 10 654321, номер 512: "
                                "у меня температура поднялась до 39.2, нужна консультация врача МЕДСИ, "
                                "в номере не убрано и прошу готовить без орехов."
                            ),
                            "phase": 3,
                        },
                    )
                ).json()

                msg3_resp = (
                    await client.post(
                        "/api/concierge/message",
                        json={
                            "room": "512",
                            "guest_id": "g-512",
                            "guest_name": "Алексей Викторович Соколов",
                            "text": "Срочно! В номере 512 прорвало трубу под раковиной, вода хлещет на пол и ковер!",
                            "phase": 3,
                        },
                    )
                ).json()

                allergy_reject = await client.post(
                    "/api/concierge/order",
                    json={
                        "room": "512",
                        "guest_id": "g-512",
                        "item": "Десерт с орехами",
                        "qty": 1,
                        "idempotency_key": "demo-allergy-block",
                        "protocol": "1C_ODATA_V3",
                        "allergies": [],
                    },
                )

                await client.post("/api/pms/mock-outage", json={"fail_next_posts": 1, "ack_drop_next": 0})
                demo_order_payload = {
                    "room": "512",
                    "guest_id": "g-512",
                    "item": "Борщ",
                    "qty": 1,
                    "idempotency_key": "demo-order-512",
                    "protocol": "1C_ODATA_V3",
                    "allergies": [],
                }
                order_init = await client.post("/api/concierge/order", json=demo_order_payload)
                order_retry = await client.post("/api/concierge/order", json=demo_order_payload)
                barrier_block = await client.post("/api/pms/checkout/512")
                outbox_proc = (await client.post("/api/outbox/process")).json()
                folio_demo = (await client.get("/api/pms/folio/512")).json()
                checkout_ok = await client.post("/api/pms/checkout/512")
                alerts_demo = (await client.get("/api/alerts")).json()

                demo_charges = folio_demo["charges"]
                unique_demo_keys = len({c["idempotency_key"] for c in demo_charges})

                def _compact_msg(label: str, resp: dict[str, Any]) -> dict[str, Any]:
                    return {
                        "scenario": label,
                        "room": resp["room"],
                        "redacted_text": resp["redacted_text"],
                        "pii_types_detected": resp["pii_types_detected"],
                        "cri_v1": float(resp["cri_v1"]),
                        "cri_v2": float(resp["cri_v2"]),
                        "zone_v1": int(resp["zone_v1"]),
                        "zone_v2": int(resp["zone_v2"]),
                        "aspect": resp["aspect"],
                        "mdp_action": resp["mdp_action"],
                        "service_tags": resp["service_tags"],
                        "medsi_redirect_required": bool(resp["medsi_redirect_required"]),
                        "alert_id": resp["alert_id"],
                        "reply_text": resp["reply_text"],
                    }

                live_demo_snapshot = {
                    "messages": [
                        _compact_msg("1. Wi-Fi (Зона 1)", msg1_resp),
                        _compact_msg("2. Мед/аллергия + уборка (Зона 2)", msg2_resp),
                        _compact_msg("3. Прорыв трубы (Зона 3)", msg3_resp),
                    ],
                    "allergy_guardrail_block": {
                        "item": "Десерт с орехами",
                        "http_status": allergy_reject.status_code,
                        "detail": allergy_reject.json().get("detail", ""),
                    },
                    "order_recovery": {
                        "protocol": "1C_ODATA_V3",
                        "item": "Борщ",
                        "amount_rub": float(folio_demo["total_amount"]),
                        "initial_http_status": order_init.status_code,
                        "initial_status": order_init.json()["status"],
                        "retry_http_status": order_retry.status_code,
                        "retry_deduplicated": bool(order_retry.json()["deduplicated"]),
                        "barrier_http_status": barrier_block.status_code,
                        "outbox_process_posted": int(outbox_proc["posted_count"]),
                        "folio_charges": len(demo_charges),
                        "duplicate_charges": len(demo_charges) - unique_demo_keys,
                        "checkout_http_status": checkout_ok.status_code,
                        "checkout_status": checkout_ok.json().get("status", ""),
                    },
                    "alerts_count": int(alerts_demo["count"]),
                }
        finally:
            app_demo.state.hub.close()

    return {
        "odata_1c_outage_test": odata_1c_outage_test,
        "opera_fias_ack_drop_test": opera_fias_ack_drop_test,
        "pre_checkout_barrier_test": pre_checkout_barrier_test,
        "live_demo_snapshot": live_demo_snapshot,
    }


def _run_pms_hub_benchmark() -> dict[str, Any]:
    """Синхронная обертка запуска ASGI-бенчмарка HospitalityHub."""
    with asyncio.Runner() as runner:
        return runner.run(_run_pms_hub_benchmark_async())


def _run_edge_cv_benchmark() -> dict[str, Any]:
    """Прогоняет Edge CV поток на 30 кадрах в RAM и калибровку точности 0..15 силуэтов."""
    stream_counts = [4, 5, 5, 6, 4] * 6
    stream_res = simulate_lobby_stream_ram_only(
        frames_count=30,
        people_counts=stream_counts,
        service_rate_per_min=2.0,
    )

    exact_matches = 0
    total_calib = 16
    for count in range(total_calib):
        frame_buf = render_lobby_frame_in_memory(people_count=count, seed=count)
        detected = count_silhouettes_stateless(frame_buf)
        if detected == count:
            exact_matches += 1

    accuracy_pct = (exact_matches / total_calib) * 100.0
    return {
        "frames_processed": stream_res.frames_processed,
        "disk_bytes_written": stream_res.disk_bytes_written,
        "biometric_vectors_stored": stream_res.biometric_vectors_stored,
        "reid_tracking_enabled": stream_res.reid_tracking_enabled,
        "stream_fps": 15,
        "max_frame_lifetime_threshold_ms": MAX_FRAME_LIFETIME_MS_15FPS,
        "avg_frame_lifetime_ms": round(stream_res.avg_frame_lifetime_ms, 4),
        "max_frame_lifetime_ms": round(stream_res.max_frame_lifetime_ms, 4),
        "avg_queue_length": round(stream_res.avg_queue_length, 4),
        "peak_queue_length": stream_res.peak_queue_length,
        "service_rate_per_min": stream_res.service_rate_per_min,
        "estimated_wait_minutes": round(stream_res.estimated_wait_minutes, 4),
        "exact_matches_0_to_15": exact_matches,
        "total_calibration_frames": total_calib,
        "accuracy_0_to_15_pct": round(accuracy_pct, 2),
    }


def _run_holdout_benchmark() -> dict[str, Any]:
    """Прогоняет честную оценку замороженной `CRI v2 (frozen)` и 3 бейзлайнов на blind synthetic hold-out."""
    return evaluate_holdout_corpus(fallback_mode="synthetic_blind_out_of_design")


def run_all_benchmarks(
    output_path: Path | str = _DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Запускает все 6 бенчмарков MVP, проверяет JSON без NaN/Inf и сохраняет на диск."""
    target_path = Path(output_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {
        "cjm_benchmark": _run_cjm_benchmark(),
        "holdout_benchmark": _run_holdout_benchmark(),
        "guardrails_privacy_benchmark": _run_guardrails_privacy_benchmark(),
        "pms_hub_benchmark": _run_pms_hub_benchmark(),
        "edge_cv_benchmark": _run_edge_cv_benchmark(),
        "finance": calculate_all_models(),
    }

    serialized = json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)
    target_path.write_text(serialized, encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_all_benchmarks()
    ho_models = result["holdout_benchmark"]["models"]
    print(
        json.dumps(
            {
                "output": str(_DEFAULT_OUTPUT_PATH),
                "cjm_role": result["cjm_benchmark"]["benchmark_role"],
                "cjm_zone_accuracy_v2_pct": result["cjm_benchmark"]["zone_accuracy_v2_pct"],
                "cjm_emergency_recall_v2_pct": result["cjm_benchmark"]["emergency_recall_v2_pct"],
                "holdout_n": result["holdout_benchmark"]["dataset_size"],
                "holdout_cri_v2_acc_pct": ho_models["cri_v2_frozen"]["zone_accuracy_pct"],
                "holdout_tfidf_acc_pct": ho_models["tfidf_logreg"]["zone_accuracy_pct"],
                "guardrails_passed": (
                    f"{result['guardrails_privacy_benchmark']['passed_cases']}/"
                    f"{result['guardrails_privacy_benchmark']['total_cases']}"
                ),
                "pms_1c_duplicates": result["pms_hub_benchmark"]["odata_1c_outage_test"]["duplicate_charges"],
                "pms_fias_duplicates": result["pms_hub_benchmark"]["opera_fias_ack_drop_test"]["duplicate_charges"],
                "edge_cv_disk_bytes": result["edge_cv_benchmark"]["disk_bytes_written"],
                "delta_gri_pp": round(result["finance"]["drivers"]["reputation_anderson"]["delta_gri_pp"], 4),
                "fte_saved": round(result["finance"]["drivers"]["labor_and_turnover"]["fte_saved"], 2),
                "hvac_payback_years": round(result["finance"]["hvac_model"]["payback_years"], 2),
                "s1_npv_3y_mln": round(result["finance"]["scenarios"]["s1"]["npv_3y_mln"], 2),
                "s2_npv_3y_mln": round(result["finance"]["scenarios"]["s2"]["npv_3y_mln"], 2),
                "s3_npv_3y_mln": round(result["finance"]["scenarios"]["s3"]["npv_3y_mln"], 2),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
