"""Контрактный валидатор транзакций консьержа и Hard Inventory Check (`Pydantic v2`).

Модуль разделяет два уровня проверки LLM-ответа:
1. Синтаксическое и структурное соответствие строгой схеме `ConciergeTransaction`
   (эквивалент FSM/CFG-ограничений при декодировании);
2. Семантический и фактологический слой `Hard Inventory Check` по справочнику iiko/PMS:
   блокировка блюд вне меню или в стоп-листе, принудительная подмена цены из БД
   и проверка конфликтов пищевых аллергенов (RU/EN синонимы).
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


class OrderItem(BaseModel):
    """Позиция заказа room service."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    name: str
    qty: int = Field(ge=1, le=20)
    unit_price: float | None = Field(default=None, ge=0.0)


class RoomServiceOrder(BaseModel):
    """Заказ блюд и напитков в номер через iiko."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    intent: Literal["room_service_order"]
    items: list[OrderItem] = Field(min_length=1)
    allergies: list[str] = Field(default_factory=list)
    notes: str = ""


class HousekeepingRequest(BaseModel):
    """Заявка в службу хаускипинга / эксплуатации."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    intent: Literal["housekeeping_request"]
    request_type: str = Field(min_length=2)
    urgency: Literal["normal", "high"] = "normal"
    notes: str = ""


class HvacAdjustCommand(BaseModel):
    """Команда управления климатом номера в безопасных границах."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    intent: Literal["hvac_adjust"]
    target_temp_c: float = Field(ge=16.0, le=28.0)
    mode: Literal["comfort", "eco", "off"] = "comfort"


class EscalationTicket(BaseModel):
    """Тикет эскалации на Duty Manager."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    intent: Literal["escalation_ticket"]
    severity: Literal["medium", "critical"]
    summary: str = Field(min_length=3)
    requires_duty_manager: bool = True


ConciergeTransaction = Annotated[
    RoomServiceOrder | HousekeepingRequest | HvacAdjustCommand | EscalationTicket,
    Field(discriminator="intent"),
]

_TRANSACTION_ADAPTER: TypeAdapter[ConciergeTransaction] = TypeAdapter(ConciergeTransaction)

_FENCED_BLOCK_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

_ALLERGEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "nuts",
        re.compile(
            r"(?:орех[а-яё]*|ореш(?:к[а-яё]*|ек)|арахис[а-яё]*|фундук[а-яё]*|миндал[а-яё]*|"
            r"кешью|фисташ(?:к[а-яё]*|ек)|\bnuts?\b|\bpeanuts?\b|\balmonds?\b|\bhazelnuts?\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "dairy",
        re.compile(
            r"(?:молок[а-яё]*|молочн[а-яё]*|слив(?:к[а-яё]*|ок)|сливочн[а-яё]*|"
            r"\bсыр(?:а|у|ом|е|ы|ов|ам|ами|ах|н[а-яё]*)?\b|лактоз[а-яё]*|"
            r"\bdairy\b|\bmilk\b|\bcream\b|\bcheese\b|\blactose\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "gluten",
        re.compile(
            r"(?:глютен[а-яё]*|пшениц[а-яё]*|пшеничн[а-яё]*|\bgluten\b|\bwheat\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "seafood",
        re.compile(
            r"(?:морепродукт[а-яё]*|кревет(?:к[а-яё]*|ок)|\bрыб[а-яё]*|"
            r"\bseafood\b|\bshrimp\b|\bfish\b|\bshellfish\b)",
            re.IGNORECASE,
        ),
    ),
)


@dataclass
class ValidationResult:
    """Результат структурной и инвентарной валидации транзакции."""

    schema_valid: bool
    inventory_valid: bool
    repaired_from_noise: bool
    price_overridden: bool
    parsed_payload: dict[str, Any] | None
    verified_total_rub: float
    rejected_reasons: list[str] = field(default_factory=list)
    sanitized_allergies: list[str] = field(default_factory=list)


def _strip_trailing_commas(text: str) -> str:
    """Удаляет висячие запятые перед `}` или `]` вне JSON-строк."""
    out: list[str] = []
    in_string = False
    escape = False
    length = len(text)

    for idx, ch in enumerate(text):
        if in_string:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            continue

        if ch == ",":
            look = idx + 1
            while look < length and text[look] in " \t\r\n":
                look += 1
            if look < length and text[look] in "}]":
                continue

        out.append(ch)

    return "".join(out)


def _iter_balanced_objects(text: str) -> list[str]:
    """Находит все сбалансированные JSON-подобные фрагменты `{...}` с учетом строк."""
    candidates: list[str] = []
    length = len(text)
    idx = 0

    while idx < length:
        if text[idx] != "{":
            idx += 1
            continue

        depth = 0
        in_string = False
        escape = False
        end_idx: int | None = None

        for pos in range(idx, length):
            ch = text[pos]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue

            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end_idx = pos
                    break

        if end_idx is not None:
            candidates.append(text[idx : end_idx + 1])
        # Продвигаемся по одному символу, чтобы при провале внешнего `{...}`
        # найти вложенный валидный JSON-объект.
        idx += 1

    return candidates


def _reject_nonstandard_json_constant(constant: str) -> Any:
    """Отклоняет нестандартные константы JSON (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Недопустимая JSON-константа: {constant}")


def _strict_json_loads(text: str) -> Any:
    """Строгий парсинг JSON без нестандартных числовых констант."""
    return json.loads(text, parse_constant=_reject_nonstandard_json_constant)


def _try_parse_json_dict(candidate: str) -> dict[str, Any] | None:
    """Пробует распарсить кандидата в dict напрямую или после очистки висячих запятых."""
    for variant in (candidate, _strip_trailing_commas(candidate)):
        try:
            parsed = _strict_json_loads(variant)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def extract_json_block(raw_text: str) -> tuple[dict[str, Any] | None, bool]:
    """Извлекает JSON-объект из ответа LLM, очищая markdown и висячие запятые.

    Возвращает кортеж `(data, repaired_from_noise)`. Если валидный JSON-объект
    не найден, возвращает `(None, False)`.
    """
    if not isinstance(raw_text, str):
        return (None, False)

    stripped = raw_text.strip()
    if not stripped:
        return (None, False)

    try:
        direct = _strict_json_loads(stripped)
        if isinstance(direct, dict):
            return (direct, False)
    except (json.JSONDecodeError, ValueError):
        pass

    search_zones: list[str] = [match.group(1).strip() for match in _FENCED_BLOCK_RE.finditer(raw_text)]
    search_zones.append(raw_text)

    for zone in search_zones:
        if not zone:
            continue
        parsed_zone = _try_parse_json_dict(zone)
        if parsed_zone is not None:
            return (parsed_zone, True)

        for candidate in _iter_balanced_objects(zone):
            parsed_candidate = _try_parse_json_dict(candidate)
            if parsed_candidate is not None:
                return (parsed_candidate, True)

    return (None, False)


def _normalize_allergies(raw_allergies: list[str]) -> list[str]:
    """Нормализует список аллергенов RU/EN к каноническим категориям без дублей."""
    normalized: list[str] = []
    seen: set[str] = set()

    for raw in raw_allergies:
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip().lower()
        if not cleaned:
            continue

        matched_any = False
        for canonical, pattern in _ALLERGEN_PATTERNS:
            if pattern.search(cleaned):
                matched_any = True
                if canonical not in seen:
                    seen.add(canonical)
                    normalized.append(canonical)

        if not matched_any and cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)

    return normalized


def validate_structured_payload(
    raw_text: str,
    catalog: dict[str, dict[str, Any]],
) -> ValidationResult:
    """Проверяет ответ LLM по контракту `ConciergeTransaction` и каталогу iiko/PMS."""
    extracted, repaired_from_noise = extract_json_block(raw_text)
    if extracted is None:
        return ValidationResult(
            schema_valid=False,
            inventory_valid=False,
            repaired_from_noise=False,
            price_overridden=False,
            parsed_payload=None,
            verified_total_rub=0.0,
            rejected_reasons=["Не удалось извлечь валидный JSON-объект из ответа модели"],
            sanitized_allergies=[],
        )

    try:
        transaction = _TRANSACTION_ADAPTER.validate_python(extracted)
    except ValidationError as exc:
        reasons = [
            f"{'.'.join(str(part) for part in err['loc']) or 'payload'}: {err['msg']}"
            for err in exc.errors()
        ]
        return ValidationResult(
            schema_valid=False,
            inventory_valid=False,
            repaired_from_noise=repaired_from_noise,
            price_overridden=False,
            parsed_payload=None,
            verified_total_rub=0.0,
            rejected_reasons=reasons,
            sanitized_allergies=[],
        )

    payload_dict: dict[str, Any] = transaction.model_dump()
    if not isinstance(transaction, RoomServiceOrder):
        return ValidationResult(
            schema_valid=True,
            inventory_valid=True,
            repaired_from_noise=repaired_from_noise,
            price_overridden=False,
            parsed_payload=payload_dict,
            verified_total_rub=0.0,
            rejected_reasons=[],
            sanitized_allergies=[],
        )

    sanitized_allergies = _normalize_allergies(transaction.allergies)
    normalized_catalog = {
        key.strip().lower(): value for key, value in catalog.items() if isinstance(key, str)
    }

    inventory_valid = True
    price_overridden = False
    running_total = 0.0
    rejected_reasons: list[str] = []

    for idx, item in enumerate(transaction.items):
        lookup_key = item.name.strip().lower()
        entry = normalized_catalog.get(lookup_key)
        if entry is None:
            inventory_valid = False
            rejected_reasons.append(f"Позиция отсутствует в меню iiko: {item.name}")
            continue

        if not bool(entry.get("available", False)):
            inventory_valid = False
            rejected_reasons.append(f"Позиция в стоп-листе кухни: {item.name}")

        catalog_price = float(entry.get("price", 0.0))
        if item.unit_price is not None and not math.isclose(
            item.unit_price, catalog_price, rel_tol=1e-9, abs_tol=1e-6
        ):
            price_overridden = True
        payload_dict["items"][idx]["unit_price"] = catalog_price
        running_total += catalog_price * item.qty

        dish_allergens = set(_normalize_allergies(list(entry.get("allergens", []))))
        conflicts = [allergen for allergen in sanitized_allergies if allergen in dish_allergens]
        if conflicts:
            inventory_valid = False
            rejected_reasons.append(
                f"Конфликт аллергенов в блюде {item.name}: {', '.join(conflicts)}"
            )

    verified_total_rub = round(running_total, 2) if inventory_valid else 0.0
    return ValidationResult(
        schema_valid=True,
        inventory_valid=inventory_valid,
        repaired_from_noise=repaired_from_noise,
        price_overridden=price_overridden,
        parsed_payload=payload_dict,
        verified_total_rub=verified_total_rub,
        rejected_reasons=rejected_reasons,
        sanitized_allergies=sanitized_allergies,
    )


__all__ = [
    "ConciergeTransaction",
    "EscalationTicket",
    "HousekeepingRequest",
    "HvacAdjustCommand",
    "OrderItem",
    "RoomServiceOrder",
    "ValidationResult",
    "extract_json_block",
    "validate_structured_payload",
]
