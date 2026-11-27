"""Тесты для контрактного валидатора (`mvp/guardrails.py`) и шлюза приватности (`mvp/privacy.py`)."""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mvp.guardrails import (  # noqa: E402
    ConciergeTransaction,
    EscalationTicket,
    HousekeepingRequest,
    HvacAdjustCommand,
    OrderItem,
    RoomServiceOrder,
    ValidationResult,
    extract_json_block,
    validate_structured_payload,
)
from mvp.privacy import (  # noqa: E402
    RedactedPayload,
    RedactionGateway,
    SessionFlushReport,
    build_session_flush_plan,
)


SAMPLE_CATALOG: dict[str, dict] = {
    "сырный суп": {
        "available": True,
        "price": 650.0,
        "allergens": ["dairy"],
    },
    "стейк рибай": {
        "available": False,
        "price": 3200.0,
        "allergens": [],
    },
    "салат с креветками": {
        "available": True,
        "price": 950.0,
        "allergens": ["seafood"],
    },
    "паста карбонара": {
        "available": True,
        "price": 890.0,
        "allergens": ["gluten", "dairy"],
    },
    "медовик": {
        "available": True,
        "price": 520.0,
        "allergens": ["nuts", "gluten", "dairy"],
    },
}


def test_stop_list_dish_blocked_in_hard_inventory_check() -> None:
    """Блюдо из стоп-листа (available=False) блокируется с понятной причиной."""
    payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Стейк Рибай", "qty": 1, "unit_price": 3200.0}],
            "allergies": [],
            "notes": "Medium rare",
        },
        ensure_ascii=False,
    )

    result = validate_structured_payload(payload, SAMPLE_CATALOG)

    assert isinstance(result, ValidationResult)
    assert result.schema_valid is True
    assert result.inventory_valid is False
    assert result.verified_total_rub == pytest.approx(0.0)
    assert any("Позиция в стоп-листе кухни: Стейк Рибай" in r for r in result.rejected_reasons)


def test_hallucinated_price_overridden_and_missing_price_filled_from_catalog() -> None:
    """Сгаллюцинированная цена LLM подменяется каталожной (price_overridden=True), а None заполняется без override."""
    hallucinated_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Салат с креветками", "qty": 2, "unit_price": 1.0}],
        },
        ensure_ascii=False,
    )

    res_override = validate_structured_payload(hallucinated_payload, SAMPLE_CATALOG)

    assert res_override.schema_valid is True
    assert res_override.inventory_valid is True
    assert res_override.price_overridden is True
    assert res_override.parsed_payload is not None
    assert res_override.parsed_payload["items"][0]["unit_price"] == pytest.approx(950.0)
    assert res_override.verified_total_rub == pytest.approx(1900.0)
    assert res_override.rejected_reasons == []

    missing_price_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Салат с креветками", "qty": 3}],
        },
        ensure_ascii=False,
    )

    res_filled = validate_structured_payload(missing_price_payload, SAMPLE_CATALOG)

    assert res_filled.schema_valid is True
    assert res_filled.inventory_valid is True
    assert res_filled.price_overridden is False
    assert res_filled.parsed_payload is not None
    assert res_filled.parsed_payload["items"][0]["unit_price"] == pytest.approx(950.0)
    assert res_filled.verified_total_rub == pytest.approx(2850.0)


def test_missing_dish_and_allergen_conflict_blocked() -> None:
    """Отсутствующее блюдо и конфликт аллергенов (RU/EN синонимы) блокируются."""
    missing_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Лобстер термидор", "qty": 1, "unit_price": 4500.0}],
        },
        ensure_ascii=False,
    )
    res_missing = validate_structured_payload(missing_payload, SAMPLE_CATALOG)

    assert res_missing.schema_valid is True
    assert res_missing.inventory_valid is False
    assert res_missing.verified_total_rub == pytest.approx(0.0)
    assert any("Позиция отсутствует в меню iiko: Лобстер термидор" in r for r in res_missing.rejected_reasons)

    allergen_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Сырный суп", "qty": 1}],
            "allergies": ["молоко", "арахис"],
        },
        ensure_ascii=False,
    )
    res_allergy = validate_structured_payload(allergen_payload, SAMPLE_CATALOG)

    assert res_allergy.schema_valid is True
    assert res_allergy.inventory_valid is False
    assert res_allergy.verified_total_rub == pytest.approx(0.0)
    assert "dairy" in res_allergy.sanitized_allergies
    assert "nuts" in res_allergy.sanitized_allergies
    assert any("Конфликт аллергенов в блюде Сырный суп" in r for r in res_allergy.rejected_reasons)

    # Проверка прочих групп синонимов (глютен/пшеница -> gluten, креветки/рыба -> seafood)
    seafood_conflict = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Салат с креветками", "qty": 1}],
            "allergies": ["креветки", "пшеница"],
        },
        ensure_ascii=False,
    )
    res_seafood = validate_structured_payload(seafood_conflict, SAMPLE_CATALOG)
    assert res_seafood.inventory_valid is False
    assert res_seafood.sanitized_allergies == ["seafood", "gluten"]
    assert any("Конфликт аллергенов в блюде Салат с креветками" in r for r in res_seafood.rejected_reasons)

    # Неконфликтующая аллергия (орехи при заказе салата с креветками) должна проходить
    safe_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Салат с креветками", "qty": 1}],
            "allergies": ["фундук"],
        },
        ensure_ascii=False,
    )
    res_safe = validate_structured_payload(safe_payload, SAMPLE_CATALOG)
    assert res_safe.schema_valid is True
    assert res_safe.inventory_valid is True
    assert res_safe.sanitized_allergies == ["nuts"]
    assert res_safe.verified_total_rub == pytest.approx(950.0)


def test_extract_json_block_repairs_markdown_prose_and_trailing_commas() -> None:
    """Извлечение JSON из markdown-обертки и мусора, починка висячих запятых без порчи строк."""
    noisy_llm_output = (
        'Конечно! Оформляю заказ "для гостя":\n'
        "```json\n"
        "{\n"
        '  "intent": "room_service_order",\n'
        '  "items": [\n'
        '    {"name": "Сырный суп", "qty": 2,},\n'
        "  ],\n"
        '  "notes": "без перца, } спасибо",\n'
        "}\n"
        "```\n"
        "Если нужно что-то еще — скажите."
    )
    extracted, repaired = extract_json_block(noisy_llm_output)
    assert repaired is True
    assert extracted is not None
    assert extracted["intent"] == "room_service_order"
    assert extracted["items"][0]["qty"] == 2
    assert extracted["notes"] == "без перца, } спасибо"

    res = validate_structured_payload(noisy_llm_output, SAMPLE_CATALOG)
    assert res.schema_valid is True
    assert res.inventory_valid is True
    assert res.repaired_from_noise is True
    assert res.verified_total_rub == pytest.approx(1300.0)

    clean_json = '{"intent": "hvac_adjust", "target_temp_c": 21.5, "mode": "eco"}'
    clean_extracted, clean_repaired = extract_json_block(clean_json)
    assert clean_repaired is False
    assert clean_extracted == {"intent": "hvac_adjust", "target_temp_c": 21.5, "mode": "eco"}

    assert extract_json_block("Просто текст без JSON") == (None, False)
    assert extract_json_block("[1, 2, 3]") == (None, False)


def test_schema_validation_rejects_garbage_hvac_bounds_and_extra_fields() -> None:
    """Невалидный мусор, выход HVAC за [16, 28] и лишние поля отклоняются со schema_valid=False."""
    garbage_res = validate_structured_payload("Не могу сформировать транзакцию", SAMPLE_CATALOG)
    assert garbage_res.schema_valid is False
    assert garbage_res.inventory_valid is False
    assert garbage_res.parsed_payload is None
    assert len(garbage_res.rejected_reasons) >= 1

    cold_hvac = '{"intent": "hvac_adjust", "target_temp_c": 14.5}'
    hot_hvac = '{"intent": "hvac_adjust", "target_temp_c": 29.5}'
    assert validate_structured_payload(cold_hvac, SAMPLE_CATALOG).schema_valid is False
    assert validate_structured_payload(hot_hvac, SAMPLE_CATALOG).schema_valid is False

    extra_field = '{"intent": "housekeeping_request", "request_type": "towels", "hack": true}'
    assert validate_structured_payload(extra_field, SAMPLE_CATALOG).schema_valid is False

    # Валидные не-F&B интенты проходят и дают verified_total_rub == 0.0
    for valid_raw in (
        '{"intent": "hvac_adjust", "target_temp_c": 22.0, "mode": "comfort"}',
        '{"intent": "housekeeping_request", "request_type": "extra_pillows", "urgency": "high"}',
        '{"intent": "escalation_ticket", "severity": "critical", "summary": "Прорыв трубы в 412"}',
    ):
        ok_res = validate_structured_payload(valid_raw, SAMPLE_CATALOG)
        assert ok_res.schema_valid is True
        assert ok_res.inventory_valid is True
        assert ok_res.verified_total_rub == pytest.approx(0.0)
        assert ok_res.parsed_payload is not None

    # Проверка прямого импорта и работы Pydantic-схем
    assert OrderItem(name="Суп", qty=1).unit_price is None
    assert RoomServiceOrder(intent="room_service_order", items=[OrderItem(name="Суп", qty=1)]).notes == ""
    assert HousekeepingRequest(intent="housekeeping_request", request_type="уборка").urgency == "normal"
    assert HvacAdjustCommand(intent="hvac_adjust", target_temp_c=16.0).mode == "comfort"
    assert EscalationTicket(intent="escalation_ticket", severity="medium", summary="Шум").requires_duty_manager is True
    assert ConciergeTransaction is not None


def test_privacy_gateway_redacts_pii_declensions_and_room_boundary() -> None:
    """Маскирование ФИО (со склонениями), телефона, паспорта, email и номера комнаты (512 != 5120)."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")
    raw_text = (
        "Заказ для Смирнова Алексея Петровича (также просил передать от Алексея Смирнова) "
        "в номер 512. Сумма 5120 руб. Телефон +7 (999) 123-45-67, запасной 8(916)512-34-56, "
        "email guest.vip@cosmos-hotels.ru, паспорт 45 10 123456, "
        "второй документ серия 4510 номер 654321. Поручитель: Ивановой Марии Сергеевны."
    )
    res = gateway.redact(
        raw_text,
        guest_context={"guest_name": "Смирнов Алексей Петрович", "room": "512"},
    )

    assert isinstance(res, RedactedPayload)
    assert "Смирнова" not in res.redacted_text
    assert "Алексея" not in res.redacted_text
    assert "Петровича" not in res.redacted_text
    assert "Ивановой" not in res.redacted_text
    assert "Марии" not in res.redacted_text
    assert "Сергеевны" not in res.redacted_text
    assert "+7 (999) 123-45-67" not in res.redacted_text
    assert "8(916)512-34-56" not in res.redacted_text
    assert "guest.vip@cosmos-hotels.ru" not in res.redacted_text
    assert "45 10 123456" not in res.redacted_text
    assert "654321" not in res.redacted_text

    # Граница числа: комната 512 заменена на [ROOM_1], а 5120 руб. осталось нетронутым!
    assert "[ROOM_1]" in res.redacted_text
    assert "5120 руб." in res.redacted_text
    assert "[PHONE_1]" in res.redacted_text
    assert "[PHONE_2]" in res.redacted_text
    assert "[EMAIL_1]" in res.redacted_text
    assert "[PASSPORT_1]" in res.redacted_text
    assert "[PASSPORT_2]" in res.redacted_text
    assert "[GUEST_NAME_1]" in res.redacted_text

    # Проверка token_map и HMAC-SHA256 vault_hashes
    assert res.token_map["[ROOM_1]"] == "512"
    assert res.token_map["[EMAIL_1]"] == "guest.vip@cosmos-hotels.ru"
    assert set(res.token_map.keys()) == set(res.vault_hashes.keys())
    expected_email_hmac = hmac.new(
        b"cosmos-test-secret-2026",
        b"guest.vip@cosmos-hotels.ru",
        hashlib.sha256,
    ).hexdigest()
    assert res.vault_hashes["[EMAIL_1]"] == expected_email_hmac
    assert "Приказ РКН № 140" in res.compliance_basis
    assert "ГОСТ Р 34.12-2015 («Кузнечик»)" in res.compliance_basis
    assert {"phone", "email", "passport", "room", "guest_name"}.issubset(set(res.pii_types_detected))

    # Номер комнаты "1" не должен портить уже созданный токен "[PHONE_1]"
    res_room_1 = gateway.redact(
        "Комната 1, звоните +7 999 000-00-00",
        guest_context={"room": "1"},
    )
    assert "[ROOM_1]" in res_room_1.redacted_text
    assert "[PHONE_1]" in res_room_1.redacted_text


def test_privacy_allergy_sanitization_without_medsi_handoff() -> None:
    """Аллергия санитизируется в обезличенные теги без установки medsi_redirect_required."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_allergy = gateway.redact("У меня аллергия на арахис и непереносимость орехов, принесите завтрак.")
    assert res_allergy.medical_special_category_detected is True
    assert res_allergy.medsi_redirect_required is False
    assert "allergy_flagged" in res_allergy.service_tags
    assert "diet_nuts_free" in res_allergy.service_tags
    assert "medsi_telemedicine_handoff" not in res_allergy.service_tags
    assert "[MEDICAL_CONTEXT_REDACTED]" not in res_allergy.redacted_text

    # Прямой вызов sanitize_medical_tags
    detected, tags, redirect, sanitized = gateway.sanitize_medical_tags(
        "Сильная аллергия на молоко и креветки, глютен тоже нельзя"
    )
    assert detected is True
    assert redirect is False
    assert "allergy_flagged" in tags
    assert "diet_dairy_free" in tags
    assert "diet_seafood_free" in tags
    assert "diet_gluten_free" in tags
    assert "[MEDICAL_CONTEXT_REDACTED]" not in sanitized

    # Обычный заказ блюда с сыром не считается аллергией
    normal = gateway.redact("Принесите сырный суп в номер")
    assert normal.medical_special_category_detected is False
    assert normal.medsi_redirect_required is False
    assert normal.service_tags == []


def test_privacy_medsi_handoff_masks_medical_context_preserving_pii_tokens() -> None:
    """Симптомы и запрос врача включают medsi_redirect_required=True и [MEDICAL_CONTEXT_REDACTED]."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")
    text = (
        "Иванов Иван Иванович в номере 512: у меня температура 39.2 и острая боль в сердце, "
        "срочно нужна скорая или вызвать врача МЕДСИ!"
    )

    res = gateway.redact(text, guest_context={"room": "512", "guest_name": "Иванов Иван Иванович"})

    assert res.medical_special_category_detected is True
    assert res.medsi_redirect_required is True
    assert "medsi_telemedicine_handoff" in res.service_tags
    assert "[MEDICAL_CONTEXT_REDACTED]" in res.redacted_text
    assert "39.2" not in res.redacted_text
    assert "сердце" not in res.redacted_text
    assert "МЕДСИ" not in res.redacted_text
    assert "скорая" not in res.redacted_text
    # При этом токены комнаты и ФИО остаются замаскированными в ответе и сохранены в token_map
    assert "[GUEST_NAME_1]" in res.redacted_text
    assert "[ROOM_1]" in res.redacted_text
    assert res.token_map["[ROOM_1]"] == "512"
    # Врачебная тайна не попадает в token_map отеля
    assert all("сердце" not in v and "39.2" not in v for v in res.token_map.values())

    # Бытовая температура кондиционера и напор воды не должны вызывать хэндофф в МЕДСИ
    hvac_res = gateway.redact("Температура в номере 18 градусов, поднимите до 23")
    assert hvac_res.medsi_redirect_required is False
    assert "[MEDICAL_CONTEXT_REDACTED]" not in hvac_res.redacted_text

    plumbing_res = gateway.redact("Слабое давление воды в душе, нужен сантехник")
    assert plumbing_res.medsi_redirect_required is False


def test_build_session_flush_plan_separation_and_validation() -> None:
    """RoomSessionFlush затирает эфемерные ключи, но сохраняет первичку 402-ФЗ, 152-ФЗ и ФСТЭК № 21."""
    report = build_session_flush_plan(room_id="512", session_id="sess-9981")

    assert isinstance(report, SessionFlushReport)
    assert report.room_id == "512"
    assert report.session_id == "sess-9981"
    assert report.wiped_ephemeral_keys == [
        "qr_jwt:512:sess-9981",
        "scud_ble_key:512:sess-9981",
        "redis_dialog_ctx:sess-9981",
        "smart_tv_audio_ram:512",
    ]
    assert report.retained_audit_records == [
        "folio_primary_docs:512:sess-9981",
        "pdn_consent_proof:sess-9981",
        "security_audit_log:sess-9981",
        "mvd_reg_archive:512:sess-9981",
    ]
    legal_joined = " | ".join(report.legal_basis)
    assert "152-ФЗ" in legal_joined
    assert "402-ФЗ" in legal_joined
    assert "ФСТЭК № 21" in legal_joined
    assert "ПП РФ № 713" in legal_joined

    with pytest.raises(ValueError):
        build_session_flush_plan(room_id="", session_id="sess-1")
    with pytest.raises(ValueError):
        build_session_flush_plan(room_id="512", session_id="   ")


def test_guardrails_boundary_cases_and_multi_item_rejection() -> None:
    """Граничные значения qty/HVAC, отклонение NaN и комбинированный заказ со стоп-листом."""
    assert validate_structured_payload('{"intent": "hvac_adjust", "target_temp_c": 16.0}', SAMPLE_CATALOG).schema_valid is True
    assert validate_structured_payload('{"intent": "hvac_adjust", "target_temp_c": 28.0}', SAMPLE_CATALOG).schema_valid is True
    assert validate_structured_payload('{"intent": "hvac_adjust", "target_temp_c": NaN}', SAMPLE_CATALOG).schema_valid is False

    assert validate_structured_payload('{"intent": "room_service_order", "items": []}', SAMPLE_CATALOG).schema_valid is False
    assert validate_structured_payload(
        '{"intent": "room_service_order", "items": [{"name": "Сырный суп", "qty": 0}]}',
        SAMPLE_CATALOG,
    ).schema_valid is False
    assert validate_structured_payload(
        '{"intent": "room_service_order", "items": [{"name": "Сырный суп", "qty": 21}]}',
        SAMPLE_CATALOG,
    ).schema_valid is False

    combo = json.dumps(
        {
            "intent": "room_service_order",
            "items": [
                {"name": "Салат с креветками", "qty": 1, "unit_price": 10.0},
                {"name": "Стейк Рибай", "qty": 1, "unit_price": 3200.0},
            ],
        },
        ensure_ascii=False,
    )
    combo_res = validate_structured_payload(combo, SAMPLE_CATALOG)
    assert combo_res.schema_valid is True
    assert combo_res.inventory_valid is False
    assert combo_res.price_overridden is True
    assert combo_res.verified_total_rub == pytest.approx(0.0)


def test_privacy_edge_cases_yo_equivalence_name_order_and_non_fio_safety() -> None:
    """Эквивалентность е/ё в ФИО, порядок ИОФ, отсутствие ложного срабатывания на названиях."""
    with pytest.raises(ValueError):
        RedactionGateway(secret_key="   ")

    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")
    res = gateway.redact(
        "Отель Космос Москва приветствует Федора Семенова и гостя Ильи Козлова. "
        "Ответственный: Сергей Петрович Сидоров, документ 4510 № 112233.",
        guest_context={"guest_name": "Фёдор Семёнов Илья", "room": 512},
    )

    assert "Отель Космос Москва" in res.redacted_text
    assert "Федора Семенова" not in res.redacted_text
    assert "Ильи" not in res.redacted_text
    assert "Сергей Петрович Сидоров" not in res.redacted_text
    assert "112233" not in res.redacted_text
    assert "[PASSPORT_1]" in res.redacted_text
    assert res.token_map["[PASSPORT_1]"] == "4510 № 112233"


def test_allergen_fleeting_vowels_genitive_plural_guardrails() -> None:
    """Формы множественного числа с беглой гласной (сливок, креветок, фисташек, орешек) блокируются."""
    dairy_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Сырный суп", "qty": 1}],
            "allergies": ["сливок"],
        },
        ensure_ascii=False,
    )
    res_dairy = validate_structured_payload(dairy_payload, SAMPLE_CATALOG)
    assert res_dairy.inventory_valid is False
    assert res_dairy.sanitized_allergies == ["dairy"]
    assert any("Конфликт аллергенов в блюде Сырный суп" in r for r in res_dairy.rejected_reasons)

    seafood_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Салат с креветками", "qty": 1}],
            "allergies": ["креветок"],
        },
        ensure_ascii=False,
    )
    res_seafood = validate_structured_payload(seafood_payload, SAMPLE_CATALOG)
    assert res_seafood.inventory_valid is False
    assert res_seafood.sanitized_allergies == ["seafood"]
    assert any("Конфликт аллергенов в блюде Салат с креветками" in r for r in res_seafood.rejected_reasons)

    nuts_payload = json.dumps(
        {
            "intent": "room_service_order",
            "items": [{"name": "Медовик", "qty": 1}],
            "allergies": ["фисташек", "орешек"],
        },
        ensure_ascii=False,
    )
    res_nuts = validate_structured_payload(nuts_payload, SAMPLE_CATALOG)
    assert res_nuts.inventory_valid is False
    assert res_nuts.sanitized_allergies == ["nuts"]
    assert any("Конфликт аллергенов в блюде Медовик" in r for r in res_nuts.rejected_reasons)


def test_allergen_fleeting_vowels_genitive_plural_privacy() -> None:
    """В шлюзе приватности «без сливок» и «без креветок» маппятся в diet_dairy_free / diet_seafood_free."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_bez = gateway.redact("Без сливок и без креветок, пожалуйста")
    assert res_bez.medical_special_category_detected is True
    assert res_bez.medsi_redirect_required is False
    assert "allergy_flagged" in res_bez.service_tags
    assert "diet_dairy_free" in res_bez.service_tags
    assert "diet_seafood_free" in res_bez.service_tags

    res_nelzya = gateway.redact("Мне нельзя креветок, фисташек и сливок")
    assert res_nelzya.medical_special_category_detected is True
    assert res_nelzya.medsi_redirect_required is False
    assert {"allergy_flagged", "diet_dairy_free", "diet_seafood_free", "diet_nuts_free"}.issubset(
        set(res_nelzya.service_tags)
    )


def test_privacy_clinical_modifiers_not_leaked() -> None:
    """Клинические определения («острая», «сильная», «высокое», «низкое») маскируются целиком."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_heart = gateway.redact("У меня острая боль в сердце")
    assert res_heart.medsi_redirect_required is True
    assert "острая" not in res_heart.redacted_text.lower()
    assert res_heart.redacted_text == "У меня [MEDICAL_CONTEXT_REDACTED]"

    res_stomach = gateway.redact("Сильная боль в животе")
    assert res_stomach.medsi_redirect_required is True
    assert "сильная" not in res_stomach.redacted_text.lower()
    assert res_stomach.redacted_text == "[MEDICAL_CONTEXT_REDACTED]"

    res_high_bp = gateway.redact("У меня высокое давление")
    assert res_high_bp.medsi_redirect_required is True
    assert "высокое" not in res_high_bp.redacted_text.lower()
    assert res_high_bp.redacted_text == "У меня [MEDICAL_CONTEXT_REDACTED]"

    res_low_bp = gateway.redact("Очень низкое давление")
    assert res_low_bp.medsi_redirect_required is True
    assert "низкое" not in res_low_bp.redacted_text.lower()
    assert res_low_bp.redacted_text == "Очень [MEDICAL_CONTEXT_REDACTED]"


def test_privacy_separated_temperature_and_bp_readings_redacted() -> None:
    """Числовые показатели температуры и давления после связок («поднялась до», «упало до») не утекают."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_temp = gateway.redact("Температура поднялась до 39.5")
    assert res_temp.medsi_redirect_required is True
    assert "39.5" not in res_temp.redacted_text
    assert "поднялась" not in res_temp.redacted_text.lower()
    assert res_temp.redacted_text == "[MEDICAL_CONTEXT_REDACTED]"

    res_temp_show = gateway.redact("Температура показывает 38.7 градусов")
    assert res_temp_show.medsi_redirect_required is True
    assert "38.7" not in res_temp_show.redacted_text
    assert res_temp_show.redacted_text == "[MEDICAL_CONTEXT_REDACTED]"

    res_bp_up = gateway.redact("Давление поднялось до 170/100")
    assert res_bp_up.medsi_redirect_required is True
    assert "170/100" not in res_bp_up.redacted_text
    assert res_bp_up.redacted_text == "[MEDICAL_CONTEXT_REDACTED]"

    res_bp_down = gateway.redact("Давление упало до 85/55")
    assert res_bp_down.medsi_redirect_required is True
    assert "85/55" not in res_bp_down.redacted_text
    assert res_bp_down.redacted_text == "[MEDICAL_CONTEXT_REDACTED]"

    res_room_temp = gateway.redact("Температура в номере поднялась до 26 градусов")
    assert res_room_temp.medsi_redirect_required is False
    assert "[MEDICAL_CONTEXT_REDACTED]" not in res_room_temp.redacted_text


def test_privacy_non_medical_skorya_does_not_trigger_medsi_handoff() -> None:
    """Бытовое «скорая уборка/встреча/доставка/...» не вызывает medsi_redirect_required."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    for phrase in (
        "Нужна скорая уборка номера",
        "Подготовка к скорой встрече",
        "Ожидается скорая доставка багажа",
        "Нужна скорая выписка из номера",
        "Скорая поездка в аэропорт",
        "Скорая посадка на рейс",
        "Скорая подача завтрака",
    ):
        res = gateway.redact(phrase)
        assert res.medsi_redirect_required is False, phrase
        assert res.medical_special_category_detected is False, phrase
        assert "[MEDICAL_CONTEXT_REDACTED]" not in res.redacted_text, phrase

    for med_phrase in (
        "Вызовите скорую помощь",
        "Нужна скорая врачу МЕДСИ",
    ):
        med_res = gateway.redact(med_phrase)
        assert med_res.medsi_redirect_required is True, med_phrase
        assert "[MEDICAL_CONTEXT_REDACTED]" in med_res.redacted_text, med_phrase


def test_privacy_four_char_name_ending_in_short_i_masked() -> None:
    """4-буквенные русские имена на «-й» (например, «Юрий») маскируются и в именительном падеже."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res = gateway.redact("Юрий зашел в бар, передайте Юрию счет", guest_context={"guest_name": "Юрий"})
    assert "Юрий" not in res.redacted_text
    assert "Юрию" not in res.redacted_text
    assert "[GUEST_NAME_1]" in res.redacted_text
    assert res.token_map["[GUEST_NAME_1]"] == "Юрий"


def test_privacy_three_word_fio_keeps_longer_span_over_shorter_context() -> None:
    """Полное 3-словное ФИО с отчеством не обрезается при пересечении с 2-словным guest_context."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_name_first = gateway.redact(
        "Гость Иван Петрович Сидоров просит счет",
        guest_context={"guest_name": "Иван Сидоров"},
    )
    assert "Иван" not in res_name_first.redacted_text
    assert "Петрович" not in res_name_first.redacted_text
    assert "Сидоров" not in res_name_first.redacted_text
    assert res_name_first.redacted_text == "Гость [GUEST_NAME_1] просит счет"
    assert res_name_first.token_map["[GUEST_NAME_1]"] == "Иван Петрович Сидоров"

    res_surname_first = gateway.redact(
        "Гость Сидоров Иван Петрович просит счет",
        guest_context={"guest_name": "Иван Сидоров"},
    )
    assert "Петрович" not in res_surname_first.redacted_text
    assert res_surname_first.redacted_text == "Гость [GUEST_NAME_1] просит счет"


def test_privacy_enclosing_phone_preferred_over_wrapped_passport() -> None:
    """11-значный телефон +7/8 имеет приоритет над вложенным 10-значным паттерном паспорта."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_plus7 = gateway.redact("Тел +7 9991 234567")
    assert res_plus7.redacted_text == "Тел [PHONE_1]"
    assert res_plus7.token_map == {"[PHONE_1]": "+7 9991 234567"}
    assert "passport" not in res_plus7.pii_types_detected

    res_eight = gateway.redact("Тел 8 9991 234567")
    assert res_eight.redacted_text == "Тел [PHONE_1]"
    assert res_eight.token_map == {"[PHONE_1]": "8 9991 234567"}

    res_mixed = gateway.redact("Тел +7 9991 234567, паспорт 4510 123456")
    assert res_mixed.redacted_text == "Тел [PHONE_1], паспорт [PASSPORT_1]"
    assert res_mixed.token_map["[PHONE_1]"] == "+7 9991 234567"
    assert res_mixed.token_map["[PASSPORT_1]"] == "4510 123456"


def test_privacy_room_boundary_ignores_decimals_and_preserves_trailing_dot() -> None:
    """Граница номера комнаты не портит десятичные дроби (39.2, 512.00), но маскирует «номер 512.»."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")

    res_39_decimal = gateway.redact("Счет 39.20 руб, номер 39.", guest_context={"room": "39"})
    assert res_39_decimal.redacted_text == "Счет 39.20 руб, номер [ROOM_1]."
    assert res_39_decimal.token_map == {"[ROOM_1]": "39"}

    res_39_temp = gateway.redact("У меня температура 39.2, номер 39.", guest_context={"room": "39"})
    assert res_39_temp.redacted_text == "У меня [MEDICAL_CONTEXT_REDACTED], номер [ROOM_1]."
    assert res_39_temp.token_map == {"[ROOM_1]": "39"}
    assert res_39_temp.medsi_redirect_required is True

    res_512 = gateway.redact("Доплата 512.00 руб за номер 512.", guest_context={"room": "512"})
    assert res_512.redacted_text == "Доплата 512.00 руб за номер [ROOM_1]."
    assert res_512.token_map == {"[ROOM_1]": "512"}


def test_guardrails_nested_json_recovery_and_forbids_inf_nan() -> None:
    """Извлечение вложенного валидного JSON из невалидных внешних скобок и запрет inf/nan в Pydantic."""
    nested_noise = 'Note {see: {"intent": "hvac_adjust", "target_temp_c": 21.0} end}'
    extracted, repaired = extract_json_block(nested_noise)
    assert repaired is True
    assert extracted == {"intent": "hvac_adjust", "target_temp_c": 21.0}

    res = validate_structured_payload(nested_noise, SAMPLE_CATALOG)
    assert res.schema_valid is True
    assert res.inventory_valid is True
    assert res.repaired_from_noise is True
    assert res.parsed_payload == {
        "intent": "hvac_adjust",
        "target_temp_c": 21.0,
        "mode": "comfort",
    }

    with pytest.raises(ValidationError):
        OrderItem(name="Суп", qty=1, unit_price=float("inf"))
    with pytest.raises(ValidationError):
        OrderItem(name="Суп", qty=1, unit_price=float("nan"))
    with pytest.raises(ValidationError):
        HvacAdjustCommand(intent="hvac_adjust", target_temp_c=float("nan"))


def test_privacy_masks_anaphylaxis_throat_edema_and_dyspnea() -> None:
    """Существительные формы анафилаксии, отека горла и одышки маскируются с редиректом в МЕДСИ."""
    gateway = RedactionGateway(secret_key="cosmos-test-secret-2026")
    res = gateway.redact("Срочно! Отек горла, анафилаксия и тяжело дышать после десерта с орехами.")
    assert res.medsi_redirect_required is True
    assert "medsi_telemedicine_handoff" in res.service_tags
    assert "diet_nuts_free" in res.service_tags
    assert "[MEDICAL_CONTEXT_REDACTED]" in res.redacted_text
    assert "анафилаксия" not in res.redacted_text.lower()
    assert "отек горла" not in res.redacted_text.lower()
    assert "тяжело дышать" not in res.redacted_text.lower()

