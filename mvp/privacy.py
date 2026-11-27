"""Шлюз приватности (`RedactionGateway`), фильтр ст. 10 152-ФЗ / 323-ФЗ и план RoomSessionFlush.

Реализует:
- токенизацию ПДн (телефоны РФ, email, паспорта РФ, номера комнат с границей числа,
  ФИО с учетом русских склонений по корню >= 4 символов) с HMAC-SHA256 хэшами для Token Vault;
- санитизацию специальных категорий ПДн (ст. 10 152-ФЗ) в обезличенные сервисные теги
  (`allergy_flagged`, `diet_*_free`) без раскрытия диагнозов;
- выявление клинических симптомов и маршрутизацию врачебной тайны (ст. 13 323-ФЗ)
  в контур телемедицины МЕДСИ с маскированием `[MEDICAL_CONTEXT_REDACTED]`;
- разграниченный `build_session_flush_plan` при Check-Out (затирание эфемерных ключей
  при сохранении первичных документов по 402-ФЗ, согласий 152-ФЗ, логов ФСТЭК № 21 и архива МВД).
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from typing import Any


COMPLIANCE_BASIS = (
    "152-ФЗ (ст. 10, ст. 18, ст. 21 ч. 4); "
    "Приказ РКН № 140; "
    "ГОСТ Р 34.12-2015 («Кузнечик») для промышленного Token Vault; "
    "323-ФЗ (ст. 13)"
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

_PASSPORT_RE = re.compile(
    r"(?i)\bсери[яи]\s*\d{2}\s?\d{2}(?:[^\n\d]{0,24}?)\d{6}\b"
    r"|\b\d{2}\s?\d{2}(?:\s+|[\s,;:-]*(?:номер|№)[\s:.-]*)\d{6}\b"
)

_PHONE_RE = re.compile(r"(?<!\d)(?:\+7|8)(?:[\s\-()]*\d){10}(?!\d)")

_CAP_WORD = r"[А-ЯЁ][а-яё]{1,25}(?:-[А-ЯЁ][а-яё]{1,25})?"
_PATRONYMIC = (
    r"[А-ЯЁ][а-яё]{1,20}"
    r"(?:(?:ов|ев)ич[а-яё]{0,2}|(?:иль|фом|кузьм|лук|никит|савв)ич[а-яё]{0,2}|"
    r"(?:ов|ев)н(?:а|ы|е|у|ой|ою)|ичн(?:а|ы|е|у|ой|ою))"
)

_NON_SURNAME_FIRST_WORD_RE = re.compile(
    r"^(?:гост[ьяеюи]|госпо[дн][а-яё]*|уважаем[а-яё]*|клиент[а-яё]*|пациент[а-яё]*|"
    r"ответственн[а-яё]*|дежурн[а-яё]*|менеджер[а-яё]*|администратор[а-яё]*|поручител[а-яё]*|"
    r"отел[ьяеюи]|номер[а-яё]*|заказ[а-яё]*|вчера|сегодня|прош[уи]|переда[йт][а-яё]*|позов[иа][а-яё]*)$",
    re.IGNORECASE,
)

_FIO_SURNAME_FIRST_RE = re.compile(
    rf"(?<![А-Яа-яЁёA-Za-z0-9])({_CAP_WORD}\s+{_CAP_WORD}\s+{_PATRONYMIC})(?![А-Яа-яЁёA-Za-z0-9])"
)
_FIO_NAME_FIRST_RE = re.compile(
    rf"(?<![А-Яа-яЁёA-Za-z0-9])({_CAP_WORD}\s+{_PATRONYMIC}\s+{_CAP_WORD})(?![А-Яа-яЁёA-Za-z0-9])"
)

_TOKEN_RE = re.compile(r"\[[A-Z_]+_\d+\]|\[MEDICAL_CONTEXT_REDACTED\]")

_ALLERGY_TRIGGER_RE = re.compile(
    r"(?:аллерг[а-яё]*|непереносим[а-яё]*|целиаки[а-яё]*|анафилак[а-яё]*|"
    r"отек\s+(?:квинке|горл[а-яё]*|лиц[а-яё]*|язык[а-яё]*)|"
    r"\ballerg(?:y|ies|ic)\b|\bintoleran[a-z]*\b|\banaphylax[a-z]*\b)",
    re.IGNORECASE,
)

_DIET_RESTRICTION_RE = re.compile(
    r"(?:без\s+(?:орех|орешк|орешек|арахис|фундук|миндал|кешью|фисташ(?:к|ек)|молок|лактоз|слив(?:к|ок)|сыр|глютен|пшениц|рыб|кревет(?:к|ок)|морепродукт)|"
    r"нельзя\s+(?:орех|орешк|орешек|арахис|фундук|миндал|кешью|фисташ(?:к|ек)|молок|лактоз|слив(?:к|ок)|сыр|глютен|пшениц|рыб|кревет(?:к|ок)|морепродукт)|"
    r"nut-?free|dairy-?free|lactose-?free|gluten-?free|seafood-?free)",
    re.IGNORECASE,
)

_DIET_CATEGORY_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "diet_nuts_free",
        re.compile(
            r"(?:орех[а-яё]*|ореш(?:к[а-яё]*|ек)|арахис[а-яё]*|фундук[а-яё]*|миндал[а-яё]*|"
            r"кешью|фисташ(?:к[а-яё]*|ек)|\bnuts?\b|\bpeanuts?\b|\balmonds?\b|\bhazelnuts?\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "diet_dairy_free",
        re.compile(
            r"(?:молок[а-яё]*|молочн[а-яё]*|слив(?:к[а-яё]*|ок)|сливочн[а-яё]*|"
            r"\bсыр(?:а|у|ом|е|ы|ов|ам|ами|ах|н[а-яё]*)?\b|"
            r"лактоз[а-яё]*|\bdairy\b|\bmilk\b|\blactose\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "diet_gluten_free",
        re.compile(
            r"(?:глютен[а-яё]*|пшениц[а-яё]*|пшеничн[а-яё]*|целиаки[а-яё]*|\bgluten\b|\bwheat\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "diet_seafood_free",
        re.compile(
            r"(?:морепродукт[а-яё]*|кревет(?:к[а-яё]*|ок)|\bрыб[а-яё]*|краб[а-яё]*|миди[а-яё]*|"
            r"\bseafood\b|\bshrimp\b|\bfish\b)",
            re.IGNORECASE,
        ),
    ),
)

_READING_BRIDGE = r"(?:\s+(?:тела|поднялась|поднялось|упала|упало|держится|показывает|до|около))*"

_MEDICAL_ALWAYS_RE = re.compile(
    r"(?:"
    r"(?:вызв(?:ать|овите|ывать)|позов(?:ите|ать)|нужен|консультаци[а-яё]*)\s+врач[а-яё]*|"
    r"\bк\s+врачу\b|"
    r"\bврач[а-яё]*\b|"
    r"\bдоктор(?![а-яё]*ск)[а-яё]*\b|"
    r"телемедицин[а-яё]*|"
    r"\bмедси\b|"
    r"\bmedsi\b|"
    r"(?:(?:пищев|остр|сильн|тяжел)[а-яё]{2,4}\s+)?отравлени[а-яё]*|"
    r"(?:(?:остр(?:ая|ой|ую|ые|ых)|сильн(?:ая|ой|ую|ые|ых)|резк(?:ая|ой|ую|ие|их))\s+)?"
    r"бол[ьи]\s+в\s+(?:сердц[а-яё]*|груд[а-яё]*|живот[а-яё]*|голов[а-яё]*|спин[а-яё]*|горл[а-яё]*)|"
    r"болит\s+(?:сердц[а-яё]*|груд[а-яё]*|живот|голова|горло)|"
    r"(?<!до\s)(?:(?:срочн(?:о|ая)?\s+)?нужн(?:а|ен)\s+|выз(?:вать|овите|ывать)\s+)?\bскор(?:ая|ую|ой)\b"
    r"(?:\s+помощ[а-яё]*|(?!\s+(?:уборк|встреч|поездк|доставк|выписк|посадк|подач|рук|смен|замен)[а-яё]*))|"
    r"таблетк[а-яё]*|"
    r"лекарств[а-яё]*|"
    r"медикамент[а-яё]*|"
    r"обезболива[а-яё]*|"
    r"антибиотик[а-яё]*|"
    r"жаропонижающ[а-яё]*|"
    r"тошнот[а-яё]*|"
    r"рвот[а-яё]*|"
    r"лихорадк[а-яё]*|"
    r"озноб[а-яё]*|"
    r"отек\s+(?:квинке|горл[а-яё]*|лиц[а-яё]*|язык[а-яё]*)|"
    r"анафилак[а-яё]*|"
    r"(?:задыха[а-яё]*|тяжело\s+дышать|не\s+(?:могу|может)\s+дышать|приступ\s+удуш[а-яё]*)|"
    r"диагноз[а-яё]*"
    r")",
    re.IGNORECASE,
)

_MEDICAL_TEMP_RE = re.compile(
    rf"(?:(?:высок(?:ая|ой|ую)|повышенн(?:ая|ой|ую))\s+)?температур[а-яё]*"
    rf"(?:{_READING_BRIDGE}\s*\d+(?:[.,]\d+)?(?:\s*(?:°[cсCС]?|градус[а-яё]*))?)?",
    re.IGNORECASE,
)
_NON_MEDICAL_TEMP_CTX_RE = re.compile(
    r"(?:в\s+номере|в\s+комнате|кондиционер|воздух|вод[аыуе]|в\s+душе|в\s+кране|"
    r"термостат|батаре|отоплен|саун|бассейн)",
    re.IGNORECASE,
)
_BODY_TEMP_CTX_RE = re.compile(
    r"(?:\b3[5-9](?:[.,]\d)?\b|\b4[0-2](?:[.,]\d)?\b|у\s+меня|у\s+ребенка|градусник|жар|озноб)",
    re.IGNORECASE,
)

_MEDICAL_PRESSURE_RE = re.compile(
    rf"(?:(?:высок(?:ое|ого|им)|низк(?:ое|ого|им)|повышенн(?:ое|ого|им)|пониженн(?:ое|ого|им)|скачет)\s+)?"
    rf"давлени[а-яё]*(?:{_READING_BRIDGE}\s*\d+(?:/\d+|\s+на\s+\d{{2,3}})?)?",
    re.IGNORECASE,
)
_NON_MEDICAL_PRESSURE_CTX_RE = re.compile(
    r"(?:вод[аыуе]|душ|кран|труб|напор|шин|атмосфер)",
    re.IGNORECASE,
)
_BODY_PRESSURE_CTX_RE = re.compile(
    r"(?:артериальн|тонометр|\b1\d{2}/\d{2,3}\b|таблет|сердц)",
    re.IGNORECASE,
)

_MEDICAL_GAP_CONNECTOR_RE = re.compile(
    r"^(?:[\s,;:-]|и|или|с|от|из|из-за|для|на|нужна|нужен|срочно|очень|сильная|острая|высокая|резкая)+$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _PiiSpan:
    """Внутренний отрезок обнаруженных ПДн в исходной строке."""

    start: int
    end: int
    pii_type: str
    prefix: str
    priority: int


@dataclass
class RedactedPayload:
    """Результат обезличивания и санитизации спецкатегорий ПДн."""

    redacted_text: str
    token_map: dict[str, str] = field(default_factory=dict)
    vault_hashes: dict[str, str] = field(default_factory=dict)
    pii_types_detected: list[str] = field(default_factory=list)
    medical_special_category_detected: bool = False
    service_tags: list[str] = field(default_factory=list)
    medsi_redirect_required: bool = False
    compliance_basis: str = COMPLIANCE_BASIS


@dataclass
class SessionFlushReport:
    """План разграниченной очистки при выезде гостя (RoomSessionFlush)."""

    room_id: str
    session_id: str
    wiped_ephemeral_keys: list[str]
    retained_audit_records: list[str]
    legal_basis: list[str]


_WORD_LEFT = r"(?<![А-Яа-яЁёA-Za-z0-9])"
_WORD_RIGHT = r"(?![А-Яа-яЁёA-Za-z0-9])"


def _escape_ru_stem(stem: str) -> str:
    """Экранирует основу слова с взаимозаменяемостью русских букв `е` и `ё`."""
    parts: list[str] = []
    for ch in stem:
        if ch in "её":
            parts.append("[её]")
        elif ch in "ЕЁ":
            parts.append("[ЕЁ]")
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


def _build_name_part_pattern(part: str) -> tuple[str, int] | None:
    """Строит regex для части ФИО с учетом русских склонений (корень >= 4 символов)."""
    cleaned = part.strip()
    if not cleaned:
        return None

    lower = cleaned.lower()
    stem: str | None = None
    suffix = r"[А-Яа-яЁё]{0,3}"
    flags = re.IGNORECASE

    if len(cleaned) >= 6 and lower.endswith(("ый", "ий", "ой", "ая", "яя", "ое", "ее")):
        if len(cleaned) - 2 >= 4:
            stem = cleaned[:-2]
    elif len(cleaned) >= 5 and lower[-1] in "аяеёийоуыьэю":
        if len(cleaned) - 1 >= 4:
            stem = cleaned[:-1]
    elif len(cleaned) >= 4 and lower[-1] not in "аяьй":
        stem = cleaned
    elif len(cleaned) == 4 and lower[-1] in "аяьй":
        stem = cleaned[:-1]
        suffix = r"(?:а|ы|е|у|ой|ою|я|и|ю|ем|ей|ёй|й)?"
        flags = 0

    if stem is None:
        stem = cleaned
        suffix = ""
        flags = 0

    return (f"{_WORD_LEFT}{_escape_ru_stem(stem)}{suffix}{_WORD_RIGHT}", flags)


def _merge_adjacent_name_spans(text: str, spans: list[_PiiSpan]) -> list[_PiiSpan]:
    """Объединяет смежные части ФИО, разделенные только пробелами, в единый токен."""
    if not spans:
        return []

    ordered = sorted(spans, key=lambda item: (item.start, -(item.end - item.start)))
    non_overlapping: list[_PiiSpan] = []
    for candidate in ordered:
        if non_overlapping and candidate.start < non_overlapping[-1].end:
            prev = non_overlapping[-1]
            if candidate.end > prev.end:
                non_overlapping[-1] = _PiiSpan(
                    start=prev.start,
                    end=candidate.end,
                    pii_type=prev.pii_type,
                    prefix=prev.prefix,
                    priority=prev.priority,
                )
            continue
        non_overlapping.append(candidate)

    merged: list[_PiiSpan] = [non_overlapping[0]]
    for current in non_overlapping[1:]:
        prev = merged[-1]
        gap = text[prev.end : current.start]
        if gap and gap.isspace() and "\n" not in gap:
            merged[-1] = _PiiSpan(
                start=prev.start,
                end=current.end,
                pii_type="guest_name",
                prefix="GUEST_NAME",
                priority=4,
            )
        else:
            merged.append(current)

    return merged


def _spans_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """Проверяет пересечение двух полуинтервалов `[start, end)`."""
    return a_start < b_end and b_start < a_end


class RedactionGateway:
    """Контекстно-типизированный шлюз обезличивания ПДн и санитизации медданных."""

    def __init__(self, secret_key: str) -> None:
        if not isinstance(secret_key, str) or not secret_key.strip():
            raise ValueError("secret_key должен быть непустой строкой")
        self._secret_key = secret_key
        self._secret_bytes = secret_key.encode("utf-8")

    def _compute_vault_hash(self, raw_value: str) -> str:
        """Вычисляет детерминированный HMAC-SHA256 дайджест для Token Vault."""
        return hmac.new(self._secret_bytes, raw_value.encode("utf-8"), hashlib.sha256).hexdigest()

    def _collect_guest_name_spans(
        self,
        text: str,
        guest_name: str | None,
    ) -> list[_PiiSpan]:
        """Ищет ФИО из контекста гостя (со склонениями) и явные 3-словные ФИО в тексте."""
        context_spans: list[_PiiSpan] = []

        if isinstance(guest_name, str) and guest_name.strip():
            for part in re.split(r"\s+", guest_name.strip()):
                built = _build_name_part_pattern(part)
                if built is None:
                    continue
                pattern_str, flags = built
                for match in re.finditer(pattern_str, text, flags):
                    context_spans.append(
                        _PiiSpan(
                            start=match.start(),
                            end=match.end(),
                            pii_type="guest_name",
                            prefix="GUEST_NAME",
                            priority=4,
                        )
                    )

        fio_candidates: list[_PiiSpan] = []
        for is_surname_first, regex in (
            (True, _FIO_SURNAME_FIRST_RE),
            (False, _FIO_NAME_FIRST_RE),
        ):
            for match in regex.finditer(text):
                m_start, m_end = match.span(1)
                if is_surname_first:
                    first_word = match.group(1).split(None, 1)[0]
                    first_word_end = m_start + len(first_word)
                    in_context = any(
                        _spans_overlap(m_start, first_word_end, c.start, c.end)
                        for c in context_spans
                    )
                    if not in_context and _NON_SURNAME_FIRST_WORD_RE.match(first_word):
                        continue
                fio_candidates.append(
                    _PiiSpan(
                        start=m_start,
                        end=m_end,
                        pii_type="guest_name",
                        prefix="GUEST_NAME",
                        priority=4,
                    )
                )

        # Предпочитаем 3-словный FIO-спан, покрывающий больше слов из guest_context,
        # чтобы «Иван Петрович Сидоров» выигрывал у ложного префикса «<Слово> Иван Петрович».
        fio_candidates.sort(
            key=lambda cand: (
                -sum(1 for c in context_spans if _spans_overlap(cand.start, cand.end, c.start, c.end)),
                cand.start,
                -(cand.end - cand.start),
            )
        )
        accepted_fio: list[_PiiSpan] = []
        for cand in fio_candidates:
            if any(_spans_overlap(cand.start, cand.end, a.start, a.end) for a in accepted_fio):
                continue
            accepted_fio.append(cand)

        return _merge_adjacent_name_spans(text, [*context_spans, *accepted_fio])

    def _collect_medical_spans(self, text: str) -> list[tuple[int, int]]:
        """Находит клинические и медицинские фрагменты вне уже созданных токенов ПДн."""
        protected_ranges = [match.span() for match in _TOKEN_RE.finditer(text)]
        raw_spans: list[tuple[int, int]] = []

        def is_protected(start: int, end: int) -> bool:
            return any(_spans_overlap(start, end, ps, pe) for ps, pe in protected_ranges)

        for match in _MEDICAL_ALWAYS_RE.finditer(text):
            if not is_protected(match.start(), match.end()):
                raw_spans.append((match.start(), match.end()))

        for match in _MEDICAL_TEMP_RE.finditer(text):
            if is_protected(match.start(), match.end()):
                continue
            window = text[max(0, match.start() - 40) : min(len(text), match.end() + 40)]
            if _NON_MEDICAL_TEMP_CTX_RE.search(window) and not _BODY_TEMP_CTX_RE.search(window):
                continue
            raw_spans.append((match.start(), match.end()))

        for match in _MEDICAL_PRESSURE_RE.finditer(text):
            if is_protected(match.start(), match.end()):
                continue
            window = text[max(0, match.start() - 40) : min(len(text), match.end() + 40)]
            if _NON_MEDICAL_PRESSURE_CTX_RE.search(window) and not _BODY_PRESSURE_CTX_RE.search(window):
                continue
            raw_spans.append((match.start(), match.end()))

        if not raw_spans:
            return []

        ordered = sorted(raw_spans, key=lambda span: (span[0], -(span[1] - span[0])))
        deduped: list[tuple[int, int]] = [ordered[0]]
        for start, end in ordered[1:]:
            prev_start, prev_end = deduped[-1]
            if start <= prev_end:
                deduped[-1] = (prev_start, max(prev_end, end))
            else:
                deduped.append((start, end))

        merged: list[tuple[int, int]] = [deduped[0]]
        for start, end in deduped[1:]:
            prev_start, prev_end = merged[-1]
            gap = text[prev_end:start]
            if (
                len(gap) <= 30
                and not _TOKEN_RE.search(gap)
                and _MEDICAL_GAP_CONNECTOR_RE.match(gap)
            ):
                merged[-1] = (prev_start, end)
            else:
                merged.append((start, end))

        return merged

    def sanitize_medical_tags(self, text: str) -> tuple[bool, list[str], bool, str]:
        """Классифицирует спецкатегории ПДн (ст. 10 152-ФЗ, 323-ФЗ) и маскирует врачебную тайну."""
        if not isinstance(text, str) or not text:
            return (False, [], False, text if isinstance(text, str) else "")

        medical_detected = False
        service_tags: list[str] = []
        seen_tags: set[str] = set()

        def add_tag(tag: str) -> None:
            if tag not in seen_tags:
                seen_tags.add(tag)
                service_tags.append(tag)

        if _ALLERGY_TRIGGER_RE.search(text) or _DIET_RESTRICTION_RE.search(text):
            medical_detected = True
            add_tag("allergy_flagged")
            for diet_tag, pattern in _DIET_CATEGORY_RULES:
                if pattern.search(text):
                    add_tag(diet_tag)

        medical_spans = self._collect_medical_spans(text)
        medsi_redirect_required = len(medical_spans) > 0
        sanitized_text = text

        if medsi_redirect_required:
            medical_detected = True
            add_tag("medsi_telemedicine_handoff")
            parts: list[str] = []
            cursor = 0
            for start, end in medical_spans:
                parts.append(text[cursor:start])
                parts.append("[MEDICAL_CONTEXT_REDACTED]")
                cursor = end
            parts.append(text[cursor:])
            sanitized_text = "".join(parts)

        return (medical_detected, service_tags, medsi_redirect_required, sanitized_text)

    def redact(
        self,
        text: str,
        guest_context: dict[str, Any] | None = None,
    ) -> RedactedPayload:
        """Выполняет токенизацию ПДн и санитизацию медицинских спецкатегорий."""
        if not isinstance(text, str):
            raise TypeError("text должен быть строкой")

        if not text:
            return RedactedPayload(redacted_text="")

        ctx = guest_context or {}
        candidates: list[_PiiSpan] = []

        for match in _EMAIL_RE.finditer(text):
            candidates.append(
                _PiiSpan(match.start(), match.end(), "email", "EMAIL", priority=1)
            )
        passport_candidates = [
            _PiiSpan(match.start(), match.end(), "passport", "PASSPORT", priority=2)
            for match in _PASSPORT_RE.finditer(text)
        ]
        phone_candidates = [
            _PiiSpan(match.start(), match.end(), "phone", "PHONE", priority=3)
            for match in _PHONE_RE.finditer(text)
        ]
        # Если 11-значный телефон (+7/8) строго оборачивает 10-значный хвост цифр,
        # это телефон, а не паспорт (например, «+7 9991 234567»).
        for p_span in passport_candidates:
            if any(
                ph.start <= p_span.start
                and p_span.end <= ph.end
                and (ph.end - ph.start) > (p_span.end - p_span.start)
                for ph in phone_candidates
            ):
                continue
            candidates.append(p_span)
        candidates.extend(phone_candidates)

        candidates.extend(
            self._collect_guest_name_spans(text, ctx.get("guest_name"))
        )

        room_raw = ctx.get("room")
        if room_raw is not None:
            room_val = str(room_raw).strip()
            if room_val:
                room_re = re.compile(
                    rf"(?<!\d[.,])(?<!\d){re.escape(room_val)}(?![.,]\d)(?!\d)"
                )
                for match in room_re.finditer(text):
                    candidates.append(
                        _PiiSpan(match.start(), match.end(), "room", "ROOM", priority=5)
                    )

        accepted: list[_PiiSpan] = []
        for candidate in sorted(
            candidates, key=lambda span: (span.priority, span.start, -(span.end - span.start))
        ):
            if any(_spans_overlap(candidate.start, candidate.end, a.start, a.end) for a in accepted):
                continue
            accepted.append(candidate)

        accepted.sort(key=lambda span: span.start)

        token_map: dict[str, str] = {}
        vault_hashes: dict[str, str] = {}
        pii_types_detected: list[str] = []
        seen_values: dict[tuple[str, str], str] = {}
        type_counters: dict[str, int] = {}

        chunks: list[str] = []
        cursor = 0

        for span in accepted:
            chunks.append(text[cursor : span.start])
            original = text[span.start : span.end]
            key = (span.pii_type, original)

            if key in seen_values:
                token = seen_values[key]
            else:
                next_idx = type_counters.get(span.pii_type, 0) + 1
                type_counters[span.pii_type] = next_idx
                token = f"[{span.prefix}_{next_idx}]"
                seen_values[key] = token
                token_map[token] = original
                vault_hashes[token] = self._compute_vault_hash(original)

            if span.pii_type not in pii_types_detected:
                pii_types_detected.append(span.pii_type)

            chunks.append(token)
            cursor = span.end

        chunks.append(text[cursor:])
        pii_redacted_text = "".join(chunks)

        (
            medical_detected,
            service_tags,
            medsi_redirect_required,
            final_text,
        ) = self.sanitize_medical_tags(pii_redacted_text)

        return RedactedPayload(
            redacted_text=final_text,
            token_map=token_map,
            vault_hashes=vault_hashes,
            pii_types_detected=pii_types_detected,
            medical_special_category_detected=medical_detected,
            service_tags=service_tags,
            medsi_redirect_required=medsi_redirect_required,
            compliance_basis=COMPLIANCE_BASIS,
        )


def build_session_flush_plan(room_id: str, session_id: str) -> SessionFlushReport:
    """Формирует план разграниченного RoomSessionFlush при Check-Out."""
    if not isinstance(room_id, str) or not room_id.strip():
        raise ValueError("room_id должен быть непустой строкой")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id должен быть непустой строкой")

    clean_room = room_id.strip()
    clean_session = session_id.strip()

    wiped_ephemeral_keys = [
        f"qr_jwt:{clean_room}:{clean_session}",
        f"scud_ble_key:{clean_room}:{clean_session}",
        f"redis_dialog_ctx:{clean_session}",
        f"smart_tv_audio_ram:{clean_room}",
    ]
    retained_audit_records = [
        f"folio_primary_docs:{clean_room}:{clean_session}",
        f"pdn_consent_proof:{clean_session}",
        f"security_audit_log:{clean_session}",
        f"mvd_reg_archive:{clean_room}:{clean_session}",
    ]
    legal_basis = [
        "152-ФЗ (ст. 21 ч. 4) — уничтожение оперативных ПДн и отзыв токенов доступа по достижении цели",
        "402-ФЗ (ст. 29, 5 лет) — обязательное хранение первичных учетных документов и фолио",
        "Приказ ФСТЭК № 21 — сохранность журналов аудита информационной безопасности",
        "ПП РФ № 713 / 109-ФЗ — архивное хранение данных регистрационного учета в МВД",
    ]

    return SessionFlushReport(
        room_id=clean_room,
        session_id=clean_session,
        wiped_ephemeral_keys=wiped_ephemeral_keys,
        retained_audit_records=retained_audit_records,
        legal_basis=legal_basis,
    )


__all__ = [
    "COMPLIANCE_BASIS",
    "RedactedPayload",
    "RedactionGateway",
    "SessionFlushReport",
    "build_session_flush_plan",
]
