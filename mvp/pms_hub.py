"""Транзакционный Hospitality Hub на FastAPI + SQLite (Outbox, 1С OData v3, Opera FIAS, Pre-Checkout Barrier).

Объединяет компоненты Задач 1 и 2 в единый контур обслуживания гостя:
- шлюз приватности `RedactionGateway` (152-ФЗ / 323-ФЗ) и очистку `build_session_flush_plan`;
- оценку риска `evaluate_turn` и маршрутизацию `select_mdp_action` (`CRI v1` vs `CRI v2`);
- контрактный валидатор `validate_structured_payload` по живому справочнику `iiko_catalog`;
- протоколы PMS (`1C_ODATA_V3` и `OPERA_FIAS` с Read-before-Retry) поверх `Transactional Outbox`;
- `Pre-Checkout Reconciliation Barrier`, блокирующий выезд до закрытия отложенных начислений.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from mvp.cjm_engine import (
    ACTION_DUTY_MANAGER_ESCALATION,
    ACTION_SUPERVISOR_DRAFT,
    DialogueTurn,
    evaluate_turn,
    select_mdp_action,
)
from mvp.guardrails import ValidationResult, extract_json_block, validate_structured_payload
from mvp.privacy import RedactionGateway, build_session_flush_plan

ProtocolType = Literal["1C_ODATA_V3", "OPERA_FIAS"]

_SEED_MENU: tuple[tuple[str, str, float, int, list[str]], ...] = (
    ("борщ", "Борщ", 650.0, 1, []),
    ("цезарь с курицей", "Цезарь с курицей", 790.0, 1, ["dairy", "gluten"]),
    ("сырный суп", "Сырный суп", 580.0, 1, ["dairy"]),
    ("салат с креветками", "Салат с креветками", 920.0, 1, ["seafood"]),
    ("лосось на пару", "Лосось на пару", 1290.0, 1, ["seafood"]),
    ("ризотто", "Ризотто", 980.0, 0, []),
    ("десерт с орехами", "Десерт с орехами", 490.0, 1, ["nuts"]),
    ("вода без газа", "Вода без газа", 180.0, 1, []),
)

_MAX_OUTBOX_ATTEMPTS = 5


class PmsTransientError(RuntimeError):
    """Контролируемая сетевая/протокольная ошибка связи с PMS."""


class OrderValidationError(ValueError):
    """Ошибка контрактной или инвентарной валидации заказа (Hard Inventory Check)."""

    def __init__(
        self,
        rejected_reasons: list[str],
        sanitized_allergies: list[str] | None = None,
    ) -> None:
        self.rejected_reasons = list(rejected_reasons)
        self.sanitized_allergies = list(sanitized_allergies or [])
        super().__init__("; ".join(self.rejected_reasons))


class PreCheckoutBarrierError(RuntimeError):
    """Исключение барьера сверки при наличии незавершенных записей Outbox перед Check-Out."""

    def __init__(self, room: str, pending_count: int, failed_count: int) -> None:
        self.room = room
        self.pending_count = pending_count
        self.failed_count = failed_count
        state_label = "PENDING" if pending_count > 0 else "FAILED"
        self.detail = (
            f"Pre-Checkout Barrier: обнаружены незавершенные начисления ({state_label}) в Outbox "
            f"для номера {room} (PENDING={pending_count}, FAILED={failed_count})"
        )
        super().__init__(self.detail)


class IdempotencyConflictError(RuntimeError):
    """Исключение при повторном использовании idempotency_key с другими параметрами заказа."""

    def __init__(self, idempotency_key: str, detail: str) -> None:
        self.idempotency_key = idempotency_key
        self.detail = detail
        super().__init__(self.detail)


def _now_iso() -> str:
    """Возвращает текущую метку времени UTC в формате ISO 8601."""
    return datetime.now(timezone.utc).isoformat()


def _extract_diet_allergens(service_tags: list[str]) -> list[str]:
    """Извлекает канонические имена аллергенов из тегов вида `diet_*_free`."""
    allergens: list[str] = []
    for tag in service_tags:
        if tag.startswith("diet_") and tag.endswith("_free"):
            allergen = tag.removeprefix("diet_").removesuffix("_free")
            if allergen and allergen not in allergens:
                allergens.append(allergen)
    return allergens


class HospitalityHub:
    """Транзакционный центр маршрутизации диалогов, меню iiko и интеграций PMS/POS."""

    def __init__(
        self,
        db_path: str = "mvp/artifacts/cosmos_hub.db",
        secret_key: str = "cosmos-hotel-vault-key-2026",
    ) -> None:
        self.db_path = str(db_path)
        self._is_memory = self.db_path == ":memory:"
        self._lock = threading.RLock()
        self._redactor = RedactionGateway(secret_key=secret_key)
        self._fail_next_posts = 0
        self._ack_drop_next = 0
        self.fias_ps_sent_count = 0
        self.fias_pi_check_count = 0
        self._mem_conn: sqlite3.Connection | None = None

        if not self._is_memory:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        else:
            self._mem_conn = sqlite3.connect(":memory:", timeout=10.0, check_same_thread=False)
            self._mem_conn.row_factory = sqlite3.Row

        self._init_schema()

    def close(self) -> None:
        """Закрывает постоянное соединение SQLite (актуально для режима `:memory:`)."""
        with self._lock:
            if self._mem_conn is not None:
                self._mem_conn.close()
                self._mem_conn = None

    @contextmanager
    def _tx(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """Открывает и гарантированно закрывает транзакцию SQLite без утечки дескрипторов."""
        if self._is_memory:
            if self._mem_conn is None:
                raise RuntimeError("Соединение :memory: SQLite уже закрыто")
            conn = self._mem_conn
            if immediate:
                conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            return

        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            if immediate:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        """Создает таблицы SQLite и засевает стартовый справочник iiko и демо-сессию номера 512."""
        with self._lock:
            if not self._is_memory:
                wal_conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
                try:
                    wal_conn.execute("PRAGMA busy_timeout=5000")
                    wal_conn.execute("PRAGMA journal_mode=WAL")
                finally:
                    wal_conn.close()

            with self._tx(immediate=True) as conn:
                ddl_statements = (
                    """
                    CREATE TABLE IF NOT EXISTS iiko_catalog (
                        item_key TEXT PRIMARY KEY,
                        display_name TEXT NOT NULL,
                        price_rub REAL NOT NULL,
                        available INTEGER NOT NULL,
                        allergens_json TEXT NOT NULL
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS outbox_charges (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        idempotency_key TEXT UNIQUE NOT NULL,
                        room TEXT NOT NULL,
                        guest_id TEXT NOT NULL,
                        protocol TEXT NOT NULL,
                        item_name TEXT NOT NULL,
                        qty INTEGER NOT NULL,
                        amount_rub REAL NOT NULL,
                        status TEXT NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        created_at TEXT NOT NULL
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS folio_charges (
                        tx_id TEXT PRIMARY KEY,
                        idempotency_key TEXT UNIQUE NOT NULL,
                        room TEXT NOT NULL,
                        guest_id TEXT NOT NULL,
                        protocol TEXT NOT NULL,
                        description TEXT NOT NULL,
                        amount_rub REAL NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS guest_sessions (
                        room TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        guest_id TEXT NOT NULL,
                        guest_name TEXT NOT NULL,
                        vip_prior REAL NOT NULL DEFAULT 0.0,
                        checked_out INTEGER NOT NULL DEFAULT 0
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS hitl_alerts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        room TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        zone INTEGER NOT NULL,
                        cri_v2 REAL NOT NULL,
                        aspect TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        sanitized_text TEXT NOT NULL,
                        service_tags_json TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_type TEXT NOT NULL,
                        room TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        details_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """,
                    """
                    CREATE TABLE IF NOT EXISTS room_diet_tags (
                        room TEXT NOT NULL,
                        allergen TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (room, allergen)
                    )
                    """,
                )
                for stmt in ddl_statements:
                    conn.execute(stmt)

                for item_key, display_name, price_rub, available, allergens in _SEED_MENU:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO iiko_catalog
                        (item_key, display_name, price_rub, available, allergens_json)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            item_key,
                            display_name,
                            price_rub,
                            available,
                            json.dumps(allergens, ensure_ascii=False),
                        ),
                    )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO guest_sessions
                    (room, session_id, guest_id, guest_name, vip_prior, checked_out)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    ("512", "sess-512", "g-512", "Алексей Викторович Соколов", 0.2, 0),
                )

    def _write_audit_tx(
        self,
        conn: sqlite3.Connection,
        event_type: str,
        room: str,
        session_id: str,
        details: dict[str, Any],
    ) -> None:
        """Записывает обезличенное событие аудита в рамках открытой транзакции."""
        conn.execute(
            """
            INSERT INTO audit_logs (event_type, room, session_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                event_type,
                room,
                session_id,
                json.dumps(details, ensure_ascii=False),
                _now_iso(),
            ),
        )

    def _get_session_id_tx(self, conn: sqlite3.Connection, room: str) -> str:
        """Возвращает актуальный session_id комнаты из guest_sessions или фолбэк sess-<room>."""
        clean_room = room.strip()
        row = conn.execute(
            "SELECT session_id FROM guest_sessions WHERE room = ?",
            (clean_room,),
        ).fetchone()
        return str(row["session_id"]) if row is not None else f"sess-{clean_room}"

    def _ensure_session_tx(
        self,
        conn: sqlite3.Connection,
        room: str,
        guest_id: str | None = None,
        guest_name: str | None = None,
        vip_prior: float | None = None,
        reactivate: bool = True,
    ) -> dict[str, Any]:
        """Гарантирует наличие активной сессии номера в guest_sessions и возвращает ее."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        row = conn.execute(
            "SELECT * FROM guest_sessions WHERE room = ?",
            (clean_room,),
        ).fetchone()

        if row is None:
            session_id = f"sess-{clean_room}"
            eff_guest_id = (guest_id.strip() if guest_id and guest_id.strip() else f"g-{clean_room}")
            eff_guest_name = (guest_name or "").strip()
            eff_vip = float(vip_prior) if vip_prior is not None else 0.0
            conn.execute(
                """
                INSERT INTO guest_sessions
                (room, session_id, guest_id, guest_name, vip_prior, checked_out)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (clean_room, session_id, eff_guest_id, eff_guest_name, eff_vip),
            )
            return {
                "room": clean_room,
                "session_id": session_id,
                "guest_id": eff_guest_id,
                "guest_name": eff_guest_name,
                "vip_prior": eff_vip,
                "checked_out": 0,
            }

        session_id = str(row["session_id"])
        was_checked_out = int(row["checked_out"]) == 1
        if reactivate and was_checked_out:
            session_id = f"sess-{clean_room}-{uuid4().hex[:6]}"
            eff_guest_id = (
                guest_id.strip() if guest_id and guest_id.strip() else f"g-{clean_room}"
            )
            eff_guest_name = guest_name.strip() if guest_name and guest_name.strip() else ""
            eff_vip = float(vip_prior) if vip_prior is not None else 0.0
        else:
            eff_guest_id = (
                guest_id.strip() if guest_id and guest_id.strip() else str(row["guest_id"])
            )
            eff_guest_name = (
                guest_name.strip() if guest_name and guest_name.strip() else str(row["guest_name"])
            )
            eff_vip = float(vip_prior) if vip_prior is not None else float(row["vip_prior"])
        checked_out = 0 if reactivate else int(row["checked_out"])
        conn.execute(
            """
            UPDATE guest_sessions
            SET session_id = ?, guest_id = ?, guest_name = ?, vip_prior = ?, checked_out = ?
            WHERE room = ?
            """,
            (session_id, eff_guest_id, eff_guest_name, eff_vip, checked_out, clean_room),
        )
        return {
            "room": clean_room,
            "session_id": session_id,
            "guest_id": eff_guest_id,
            "guest_name": eff_guest_name,
            "vip_prior": eff_vip,
            "checked_out": checked_out,
        }

    def get_menu(self) -> list[dict[str, Any]]:
        """Возвращает актуальное меню iiko_catalog со статусами стоп-листа и аллергенами."""
        with self._lock, self._tx() as conn:
            rows = conn.execute(
                "SELECT item_key, display_name, price_rub, available, allergens_json "
                "FROM iiko_catalog ORDER BY display_name ASC"
            ).fetchall()
        return [
            {
                "item_key": row["item_key"],
                "display_name": row["display_name"],
                "price_rub": float(row["price_rub"]),
                "available": bool(row["available"]),
                "allergens": json.loads(row["allergens_json"]),
            }
            for row in rows
        ]

    def _build_guardrails_catalog_tx(self, conn: sqlite3.Connection) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
        """Формирует словарь каталога в контракте `mvp.guardrails` и карту отображаемых названий."""
        rows = conn.execute(
            "SELECT item_key, display_name, price_rub, available, allergens_json FROM iiko_catalog"
        ).fetchall()
        catalog: dict[str, dict[str, Any]] = {}
        display_map: dict[str, str] = {}
        for row in rows:
            key = str(row["item_key"]).strip().lower()
            catalog[key] = {
                "price": float(row["price_rub"]),
                "available": bool(row["available"]),
                "allergens": json.loads(row["allergens_json"]),
            }
            display_map[key] = str(row["display_name"])
        return catalog, display_map

    def set_mock_outage(self, fail_next_posts: int, ack_drop_next: int = 0) -> dict[str, int]:
        """Настраивает эмулятор сетевых сбоев и разрывов TCP ACK для следующих записей в PMS."""
        if fail_next_posts < 0 or ack_drop_next < 0:
            raise ValueError("Счетчики сбоев не могут быть отрицательными")
        with self._lock:
            self._fail_next_posts = int(fail_next_posts)
            self._ack_drop_next = int(ack_drop_next)
            return {
                "fail_next_posts": self._fail_next_posts,
                "ack_drop_next": self._ack_drop_next,
            }

    def set_mock_ack_drop(self, ack_drop_next: int) -> dict[str, int]:
        """Включает имитацию разрыва TCP ACK после успешного приема пакета PS стороной Opera FIAS."""
        if ack_drop_next < 0:
            raise ValueError("ack_drop_next не может быть отрицательным")
        with self._lock:
            self._ack_drop_next = int(ack_drop_next)
            return {
                "fail_next_posts": self._fail_next_posts,
                "ack_drop_next": self._ack_drop_next,
            }

    def get_mock_fault_state(self) -> dict[str, int]:
        """Возвращает текущие счетчики имитации сбоев PMS."""
        with self._lock:
            return {
                "fail_next_posts": self._fail_next_posts,
                "ack_drop_next": self._ack_drop_next,
            }

    def check_fias_posting_exists(self, room: str, idempotency_key: str) -> str | None:
        """Выполняет FIAS-запрос PI (Posting Inquiry) по таблице фолио перед повторной отправкой PS (Posting Simple)."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        with self._lock, self._tx(immediate=True) as conn:
            self.fias_pi_check_count += 1
            row = conn.execute(
                "SELECT tx_id FROM folio_charges WHERE room = ? AND idempotency_key = ?",
                (clean_room, idempotency_key),
            ).fetchone()
            found_tx = str(row["tx_id"]) if row is not None else None
            self._write_audit_tx(
                conn,
                event_type="FIAS_PI_CHECK",
                room=clean_room,
                session_id=self._get_session_id_tx(conn, clean_room),
                details={
                    "frame": f"PI|RN{clean_room}|ID{idempotency_key}|",
                    "found_tx_id": found_tx,
                },
            )
            return found_tx

    def post_1c_odata_v3(
        self,
        *,
        room: str,
        guest_id: str,
        description: str,
        amount_rub: float,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Эмулирует проведение начисления через 1С:Отель OData v3 с регистром уникальности external_tx_id."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        with self._lock:
            if self._fail_next_posts > 0:
                self._fail_next_posts -= 1
                raise PmsTransientError(
                    "1C_ODATA_V3: Таймаут соединения с контуром 1С:Предприятие 8. Отель"
                )

            with self._tx(immediate=True) as conn:
                session_id = self._get_session_id_tx(conn, clean_room)
                existing = conn.execute(
                    "SELECT tx_id, amount_rub FROM folio_charges WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    tx_id = str(existing["tx_id"])
                    self._write_audit_tx(
                        conn,
                        event_type="1C_ODATA_DEDUP",
                        room=clean_room,
                        session_id=session_id,
                        details={
                            "external_tx_id": idempotency_key,
                            "existing_tx_id": tx_id,
                        },
                    )
                    return {
                        "odata.metadata": (
                            "http://1c-hotel.local/odata/standard.odata/"
                            "$metadata#Document_НачислениеФолио/@Element"
                        ),
                        "Ref_Key": tx_id,
                        "external_tx_id": idempotency_key,
                        "Room": clean_room,
                        "Amount_RUB": float(existing["amount_rub"]),
                        "Status": "Posted",
                        "deduplicated": True,
                    }

                tx_id = f"1C-{uuid4().hex[:10].upper()}"
                conn.execute(
                    """
                    INSERT INTO folio_charges
                    (tx_id, idempotency_key, room, guest_id, protocol, description, amount_rub, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx_id,
                        idempotency_key,
                        clean_room,
                        guest_id,
                        "1C_ODATA_V3",
                        description,
                        float(amount_rub),
                        _now_iso(),
                    ),
                )
                self._write_audit_tx(
                    conn,
                    event_type="1C_ODATA_POST",
                    room=clean_room,
                    session_id=session_id,
                    details={
                        "external_tx_id": idempotency_key,
                        "tx_id": tx_id,
                        "amount_rub": float(amount_rub),
                    },
                )
                return {
                    "odata.metadata": (
                        "http://1c-hotel.local/odata/standard.odata/"
                        "$metadata#Document_НачислениеФолио/@Element"
                    ),
                    "Ref_Key": tx_id,
                    "external_tx_id": idempotency_key,
                    "Room": clean_room,
                    "Amount_RUB": float(amount_rub),
                    "Status": "Posted",
                    "deduplicated": False,
                }

    def post_opera_fias(
        self,
        *,
        room: str,
        guest_id: str,
        description: str,
        amount_rub: float,
        idempotency_key: str,
        read_before_retry: bool = False,
    ) -> dict[str, Any]:
        """Эмулирует протокол Opera FIAS с шаблоном Read-before-Retry (PI Posting Inquiry -> PS Posting Simple)."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        with self._lock:
            if self._fail_next_posts > 0:
                self._fail_next_posts -= 1
                raise PmsTransientError("OPERA_FIAS: Сетевой разрыв сокета до отправки пакета PS")

            if read_before_retry:
                existing_tx_id = self.check_fias_posting_exists(
                    room=clean_room,
                    idempotency_key=idempotency_key,
                )
                if existing_tx_id is not None:
                    with self._tx(immediate=True) as conn:
                        self._write_audit_tx(
                            conn,
                            event_type="FIAS_READ_BEFORE_RETRY_DEDUP",
                            room=clean_room,
                            session_id=self._get_session_id_tx(conn, clean_room),
                            details={
                                "idempotency_key": idempotency_key,
                                "existing_tx_id": existing_tx_id,
                                "ps_skipped": True,
                            },
                        )
                    return {
                        "protocol": "OPERA_FIAS",
                        "tx_id": existing_tx_id,
                        "fias_pi": f"PI|RN{clean_room}|ID{idempotency_key}|",
                        "fias_ps": None,
                        "deduplicated": True,
                        "deduplicated_via_pi": True,
                    }

            with self._tx(immediate=True) as conn:
                session_id = self._get_session_id_tx(conn, clean_room)
                existing_any = conn.execute(
                    "SELECT tx_id FROM folio_charges WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing_any is not None:
                    existing_tx = str(existing_any["tx_id"])
                    return {
                        "protocol": "OPERA_FIAS",
                        "tx_id": existing_tx,
                        "fias_pi": f"PI|RN{clean_room}|ID{idempotency_key}|" if read_before_retry else None,
                        "fias_ps": None,
                        "deduplicated": True,
                        "deduplicated_via_pi": bool(read_before_retry),
                    }

                tx_id = f"FIAS-{uuid4().hex[:10].upper()}"
                ps_frame = f"PS|RN{clean_room}|P#{tx_id}|TA{float(amount_rub):.2f}|"
                conn.execute(
                    """
                    INSERT INTO folio_charges
                    (tx_id, idempotency_key, room, guest_id, protocol, description, amount_rub, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx_id,
                        idempotency_key,
                        clean_room,
                        guest_id,
                        "OPERA_FIAS",
                        description,
                        float(amount_rub),
                        _now_iso(),
                    ),
                )
                self.fias_ps_sent_count += 1
                self._write_audit_tx(
                    conn,
                    event_type="FIAS_PS_POST",
                    room=clean_room,
                    session_id=session_id,
                    details={
                        "frame": ps_frame,
                        "tx_id": tx_id,
                        "idempotency_key": idempotency_key,
                        "amount_rub": float(amount_rub),
                    },
                )

            if self._ack_drop_next > 0:
                self._ack_drop_next -= 1
                with self._tx(immediate=True) as conn:
                    self._write_audit_tx(
                        conn,
                        event_type="FIAS_ACK_LOST",
                        room=clean_room,
                        session_id=self._get_session_id_tx(conn, clean_room),
                        details={
                            "tx_id": tx_id,
                            "idempotency_key": idempotency_key,
                        },
                    )
                raise PmsTransientError(
                    "OPERA_FIAS: Пакет PS зафиксирован на стороне PMS, но TCP ACK оборвался"
                )

            return {
                "protocol": "OPERA_FIAS",
                "tx_id": tx_id,
                "fias_pi": f"PI|RN{clean_room}|ID{idempotency_key}|" if read_before_retry else None,
                "fias_ps": ps_frame,
                "deduplicated": False,
                "deduplicated_via_pi": False,
            }

    def _dispatch_outbox_entry(
        self,
        outbox_id: int,
        *,
        read_before_retry: bool,
    ) -> tuple[bool, dict[str, Any] | None, str | None]:
        """Выполняет отправку одной записи Outbox в выбранный коннектор PMS."""
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM outbox_charges WHERE id = ?",
                (outbox_id,),
            ).fetchone()
        if row is None:
            raise ValueError(f"Запись Outbox id={outbox_id} не найдена")

        protocol = str(row["protocol"])
        clean_room = str(row["room"]).strip()
        description = f"{row['item_name']} x{row['qty']}"
        try:
            if protocol == "1C_ODATA_V3":
                pms_resp = self.post_1c_odata_v3(
                    room=clean_room,
                    guest_id=str(row["guest_id"]),
                    description=description,
                    amount_rub=float(row["amount_rub"]),
                    idempotency_key=str(row["idempotency_key"]),
                )
            elif protocol == "OPERA_FIAS":
                pms_resp = self.post_opera_fias(
                    room=clean_room,
                    guest_id=str(row["guest_id"]),
                    description=description,
                    amount_rub=float(row["amount_rub"]),
                    idempotency_key=str(row["idempotency_key"]),
                    read_before_retry=read_before_retry,
                )
            else:
                raise ValueError(f"Неподдерживаемый протокол PMS: {protocol}")
        except PmsTransientError as exc:
            err_msg = str(exc)
            with self._tx(immediate=True) as conn:
                new_attempts = int(row["attempts"]) + 1
                new_status = "FAILED" if new_attempts >= _MAX_OUTBOX_ATTEMPTS else "PENDING"
                conn.execute(
                    """
                    UPDATE outbox_charges
                    SET status = ?, attempts = ?, last_error = ?
                    WHERE id = ?
                    """,
                    (new_status, new_attempts, err_msg, outbox_id),
                )
                self._write_audit_tx(
                    conn,
                    event_type="OUTBOX_POST_DEFERRED",
                    room=clean_room,
                    session_id=self._get_session_id_tx(conn, clean_room),
                    details={
                        "outbox_id": outbox_id,
                        "idempotency_key": str(row["idempotency_key"]),
                        "status": new_status,
                        "attempts": new_attempts,
                        "error": err_msg,
                    },
                )
            return False, None, err_msg

        with self._tx(immediate=True) as conn:
            new_attempts = int(row["attempts"]) + 1
            conn.execute(
                """
                UPDATE outbox_charges
                SET status = 'POSTED', attempts = ?, last_error = NULL
                WHERE id = ?
                """,
                (new_attempts, outbox_id),
            )
            self._write_audit_tx(
                conn,
                event_type="OUTBOX_POSTED",
                room=clean_room,
                session_id=self._get_session_id_tx(conn, clean_room),
                details={
                    "outbox_id": outbox_id,
                    "idempotency_key": str(row["idempotency_key"]),
                    "protocol": protocol,
                    "deduplicated_via_pi": bool(pms_resp.get("deduplicated_via_pi", False)),
                },
            )
        return True, pms_resp, None

    def submit_order(
        self,
        *,
        room: str,
        guest_id: str,
        item: str,
        qty: int = 1,
        idempotency_key: str | None = None,
        protocol: ProtocolType = "1C_ODATA_V3",
        allergies: list[str] | None = None,
    ) -> dict[str, Any]:
        """Принимает заказ в номер: проверяет идемпотентность, Hard Inventory Check и пишет в Outbox."""
        clean_room = room.strip()
        clean_guest = guest_id.strip()
        if not clean_room or not clean_guest:
            raise ValueError("room и guest_id обязательны")
        if protocol not in ("1C_ODATA_V3", "OPERA_FIAS"):
            raise ValueError(f"Неподдерживаемый протокол PMS: {protocol}")

        if idempotency_key is None:
            idem_key = f"ord-{uuid4().hex[:12]}"
        else:
            idem_key = idempotency_key.strip()
            if not idem_key:
                raise ValueError("idempotency_key не может быть пустым")

        with self._lock:
            # 1. Дедупликация по outbox_charges или folio_charges с проверкой неизменности payload
            with self._tx() as conn:
                _, pre_display_map = self._build_guardrails_catalog_tx(conn)
                requested_canonical_item = pre_display_map.get(item.strip().lower(), item.strip())

                existing_outbox = conn.execute(
                    "SELECT * FROM outbox_charges WHERE idempotency_key = ?",
                    (idem_key,),
                ).fetchone()
                if existing_outbox is not None:
                    if (
                        str(existing_outbox["room"]) != clean_room
                        or str(existing_outbox["item_name"]).casefold() != requested_canonical_item.casefold()
                        or int(existing_outbox["qty"]) != int(qty)
                    ):
                        raise IdempotencyConflictError(
                            idem_key,
                            f"Конфликт идемпотентности: ключ {idem_key!r} уже использован для другого заказа "
                            f"(room={existing_outbox['room']}, item={existing_outbox['item_name']}, qty={existing_outbox['qty']}).",
                        )
                    folio_row = conn.execute(
                        "SELECT tx_id FROM folio_charges WHERE idempotency_key = ?",
                        (idem_key,),
                    ).fetchone()
                    status_str = str(existing_outbox["status"])
                    return {
                        "http_status": 200,
                        "status": status_str,
                        "deduplicated": True,
                        "queued_in_outbox": status_str != "POSTED",
                        "outbox_id": int(existing_outbox["id"]),
                        "tx_id": str(folio_row["tx_id"]) if folio_row is not None else None,
                        "idempotency_key": idem_key,
                        "room": str(existing_outbox["room"]),
                        "item": str(existing_outbox["item_name"]),
                        "qty": int(existing_outbox["qty"]),
                        "amount_rub": float(existing_outbox["amount_rub"]),
                        "protocol": str(existing_outbox["protocol"]),
                        "pms_response": None,
                        "error": existing_outbox["last_error"],
                    }

                existing_folio = conn.execute(
                    "SELECT * FROM folio_charges WHERE idempotency_key = ?",
                    (idem_key,),
                ).fetchone()
                if existing_folio is not None:
                    stored_desc = str(existing_folio["description"])
                    stored_item = stored_desc
                    stored_qty = int(qty)
                    if " x" in stored_desc:
                        head, tail = stored_desc.rsplit(" x", 1)
                        if tail.isdigit():
                            stored_item = head
                            stored_qty = int(tail)
                    if (
                        str(existing_folio["room"]) != clean_room
                        or stored_item.casefold() != requested_canonical_item.casefold()
                        or stored_qty != int(qty)
                    ):
                        raise IdempotencyConflictError(
                            idem_key,
                            f"Конфликт идемпотентности: ключ {idem_key!r} уже проведен в фолио "
                            f"(room={existing_folio['room']}, description={stored_desc}).",
                        )
                    return {
                        "http_status": 200,
                        "status": "POSTED",
                        "deduplicated": True,
                        "queued_in_outbox": False,
                        "outbox_id": None,
                        "tx_id": str(existing_folio["tx_id"]),
                        "idempotency_key": idem_key,
                        "room": str(existing_folio["room"]),
                        "item": stored_item,
                        "qty": stored_qty,
                        "amount_rub": float(existing_folio["amount_rub"]),
                        "protocol": str(existing_folio["protocol"]),
                        "pms_response": None,
                        "error": None,
                    }

                # 2. Hard Inventory Check + накопленные аллергии комнаты из RedactionGateway
                catalog, display_map = self._build_guardrails_catalog_tx(conn)
                diet_rows = conn.execute(
                    "SELECT allergen FROM room_diet_tags WHERE room = ?",
                    (clean_room,),
                ).fetchall()
                combined_allergies = list(allergies or []) + [str(r["allergen"]) for r in diet_rows]

            candidate_payload = json.dumps(
                {
                    "intent": "room_service_order",
                    "items": [{"name": item, "qty": qty}],
                    "allergies": combined_allergies,
                    "notes": f"room={clean_room}",
                },
                ensure_ascii=False,
            )
            validation = validate_structured_payload(candidate_payload, catalog)
            if not (validation.schema_valid and validation.inventory_valid):
                with self._tx(immediate=True) as conn:
                    session = self._ensure_session_tx(conn, clean_room, guest_id=clean_guest)
                    self._write_audit_tx(
                        conn,
                        event_type="ORDER_REJECTED",
                        room=clean_room,
                        session_id=session["session_id"],
                        details={
                            "item": item,
                            "qty": qty,
                            "rejected_reasons": validation.rejected_reasons,
                            "sanitized_allergies": validation.sanitized_allergies,
                        },
                    )
                raise OrderValidationError(
                    validation.rejected_reasons,
                    validation.sanitized_allergies,
                )

            canonical_key = item.strip().lower()
            canonical_display = display_map.get(canonical_key, item.strip())
            amount_rub = float(validation.verified_total_rub)

            # 3. Атомарная запись в Transactional Outbox (PENDING)
            with self._tx(immediate=True) as conn:
                self._ensure_session_tx(conn, clean_room, guest_id=clean_guest)
                cursor = conn.execute(
                    """
                    INSERT INTO outbox_charges
                    (idempotency_key, room, guest_id, protocol, item_name, qty, amount_rub, status, attempts, last_error, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', 0, NULL, ?)
                    """,
                    (
                        idem_key,
                        clean_room,
                        clean_guest,
                        protocol,
                        canonical_display,
                        int(qty),
                        amount_rub,
                        _now_iso(),
                    ),
                )
                outbox_id = int(cursor.lastrowid)

            # 4. Попытка немедленного проведения в PMS
            posted, pms_resp, err_msg = self._dispatch_outbox_entry(
                outbox_id,
                read_before_retry=False,
            )
            if posted:
                tx_id = None
                if pms_resp is not None:
                    tx_id = pms_resp.get("Ref_Key") or pms_resp.get("tx_id")
                return {
                    "http_status": 201,
                    "status": "POSTED",
                    "deduplicated": False,
                    "queued_in_outbox": False,
                    "outbox_id": outbox_id,
                    "tx_id": tx_id,
                    "idempotency_key": idem_key,
                    "room": clean_room,
                    "item": canonical_display,
                    "qty": int(qty),
                    "amount_rub": amount_rub,
                    "protocol": protocol,
                    "pms_response": pms_resp,
                    "error": None,
                }

            return {
                "http_status": 202,
                "status": "PENDING",
                "deduplicated": False,
                "queued_in_outbox": True,
                "outbox_id": outbox_id,
                "tx_id": None,
                "idempotency_key": idem_key,
                "room": clean_room,
                "item": canonical_display,
                "qty": int(qty),
                "amount_rub": amount_rub,
                "protocol": protocol,
                "pms_response": None,
                "error": err_msg,
            }

    def process_outbox(self) -> dict[str, Any]:
        """Повторно проводит все незавершенные записи Outbox (с Read-before-Retry для Opera FIAS)."""
        with self._lock:
            with self._tx() as conn:
                pending_rows = conn.execute(
                    "SELECT id, protocol FROM outbox_charges WHERE status = 'PENDING' ORDER BY id ASC"
                ).fetchall()

            results: list[dict[str, Any]] = []
            posted_count = 0
            dedup_pi_count = 0

            for row in pending_rows:
                outbox_id = int(row["id"])
                protocol = str(row["protocol"])
                posted, pms_resp, err_msg = self._dispatch_outbox_entry(
                    outbox_id,
                    read_before_retry=(protocol == "OPERA_FIAS"),
                )
                if posted:
                    posted_count += 1
                    via_pi = bool(pms_resp and pms_resp.get("deduplicated_via_pi", False))
                    if via_pi:
                        dedup_pi_count += 1
                    results.append(
                        {
                            "outbox_id": outbox_id,
                            "protocol": protocol,
                            "status": "POSTED",
                            "deduplicated_via_pi": via_pi,
                            "tx_id": (pms_resp or {}).get("Ref_Key") or (pms_resp or {}).get("tx_id"),
                        }
                    )
                else:
                    results.append(
                        {
                            "outbox_id": outbox_id,
                            "protocol": protocol,
                            "status": "PENDING",
                            "deduplicated_via_pi": False,
                            "error": err_msg,
                        }
                    )

            with self._tx() as conn:
                counts_row = conn.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS pending_cnt,
                        SUM(CASE WHEN status = 'POSTED' THEN 1 ELSE 0 END) AS posted_cnt,
                        SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS failed_cnt
                    FROM outbox_charges
                    """
                ).fetchone()

            return {
                "processed_count": len(pending_rows),
                "posted_count": posted_count,
                "deduplicated_via_pi_count": dedup_pi_count,
                "pending_count": int(counts_row["pending_cnt"] or 0),
                "total_posted_count": int(counts_row["posted_cnt"] or 0),
                "failed_count": int(counts_row["failed_cnt"] or 0),
                "results": results,
            }

    def get_folio(self, room: str) -> dict[str, Any]:
        """Возвращает текущее состояние фолио номера и счетчики незавершенных транзакций Outbox."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        with self._lock, self._tx() as conn:
            session_row = conn.execute(
                "SELECT * FROM guest_sessions WHERE room = ?",
                (clean_room,),
            ).fetchone()
            charges_rows = conn.execute(
                "SELECT * FROM folio_charges WHERE room = ? ORDER BY created_at ASC, tx_id ASC",
                (clean_room,),
            ).fetchall()
            outbox_counts = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS pending_cnt,
                    SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS failed_cnt
                FROM outbox_charges
                WHERE room = ?
                """,
                (clean_room,),
            ).fetchone()

        charges = [
            {
                "tx_id": str(row["tx_id"]),
                "idempotency_key": str(row["idempotency_key"]),
                "room": str(row["room"]),
                "guest_id": str(row["guest_id"]),
                "protocol": str(row["protocol"]),
                "description": str(row["description"]),
                "amount_rub": float(row["amount_rub"]),
                "created_at": str(row["created_at"]),
            }
            for row in charges_rows
        ]
        total_amount = round(sum(item["amount_rub"] for item in charges), 2)
        return {
            "room": clean_room,
            "session_id": str(session_row["session_id"]) if session_row is not None else f"sess-{clean_room}",
            "checked_out": bool(session_row["checked_out"]) if session_row is not None else False,
            "charges": charges,
            "total_amount": total_amount,
            "pending_outbox_count": int(outbox_counts["pending_cnt"] or 0),
            "failed_outbox_count": int(outbox_counts["failed_cnt"] or 0),
        }

    def checkout_room(self, room: str) -> dict[str, Any]:
        """Выполняет Pre-Checkout Reconciliation Barrier и закрытие сессии по RoomSessionFlush."""
        clean_room = room.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")

        barrier_error: PreCheckoutBarrierError | None = None
        with self._lock:
            with self._tx(immediate=True) as conn:
                counts_row = conn.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS pending_cnt,
                        SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS failed_cnt
                    FROM outbox_charges
                    WHERE room = ?
                    """,
                    (clean_room,),
                ).fetchone()
                pending_cnt = int(counts_row["pending_cnt"] or 0)
                failed_cnt = int(counts_row["failed_cnt"] or 0)

                session = self._ensure_session_tx(conn, clean_room, reactivate=False)
                session_id = session["session_id"]

                if pending_cnt > 0 or failed_cnt > 0:
                    self._write_audit_tx(
                        conn,
                        event_type="CHECKOUT_BLOCKED",
                        room=clean_room,
                        session_id=session_id,
                        details={
                            "pending_outbox_count": pending_cnt,
                            "failed_outbox_count": failed_cnt,
                        },
                    )
                    barrier_error = PreCheckoutBarrierError(clean_room, pending_cnt, failed_cnt)
                else:
                    conn.execute(
                        """
                        UPDATE guest_sessions
                        SET checked_out = 1, guest_name = '', vip_prior = 0.0
                        WHERE room = ?
                        """,
                        (clean_room,),
                    )
                    conn.execute("DELETE FROM room_diet_tags WHERE room = ?", (clean_room,))

                    charges_rows = conn.execute(
                        "SELECT * FROM folio_charges WHERE room = ? ORDER BY created_at ASC, tx_id ASC",
                        (clean_room,),
                    ).fetchall()
                    charges = [
                        {
                            "tx_id": str(row["tx_id"]),
                            "idempotency_key": str(row["idempotency_key"]),
                            "room": str(row["room"]),
                            "guest_id": str(row["guest_id"]),
                            "protocol": str(row["protocol"]),
                            "description": str(row["description"]),
                            "amount_rub": float(row["amount_rub"]),
                            "created_at": str(row["created_at"]),
                        }
                        for row in charges_rows
                    ]
                    total_amount = round(sum(item["amount_rub"] for item in charges), 2)

                    flush_report = build_session_flush_plan(clean_room, session_id)
                    flush_dict = asdict(flush_report)
                    self._write_audit_tx(
                        conn,
                        event_type="SESSION_FLUSH_EXECUTED",
                        room=clean_room,
                        session_id=session_id,
                        details={
                            "total_amount": total_amount,
                            "charges_count": len(charges),
                            "flush_report": flush_dict,
                        },
                    )

            if barrier_error is not None:
                raise barrier_error

        return {
            "status": "checked_out",
            "room": clean_room,
            "session_id": session_id,
            "total_amount": total_amount,
            "charges": charges,
            "flush_report": flush_dict,
        }

    def get_outbox(self) -> dict[str, Any]:
        """Возвращает все записи очереди Transactional Outbox и сводные счетчики."""
        with self._lock, self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM outbox_charges ORDER BY id DESC"
            ).fetchall()

        entries = [
            {
                "id": int(row["id"]),
                "idempotency_key": str(row["idempotency_key"]),
                "room": str(row["room"]),
                "guest_id": str(row["guest_id"]),
                "protocol": str(row["protocol"]),
                "item_name": str(row["item_name"]),
                "qty": int(row["qty"]),
                "amount_rub": float(row["amount_rub"]),
                "status": str(row["status"]),
                "attempts": int(row["attempts"]),
                "last_error": row["last_error"],
                "created_at": str(row["created_at"]),
            }
            for row in rows
        ]
        return {
            "entries": entries,
            "pending_count": sum(1 for e in entries if e["status"] == "PENDING"),
            "posted_count": sum(1 for e in entries if e["status"] == "POSTED"),
            "failed_count": sum(1 for e in entries if e["status"] == "FAILED"),
            "mock_fault_state": self.get_mock_fault_state(),
        }

    def get_alerts(self) -> dict[str, Any]:
        """Возвращает список алертов Duty Manager / супервайзера."""
        with self._lock, self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM hitl_alerts ORDER BY id DESC"
            ).fetchall()

        alerts = []
        for row in rows:
            service_tags = json.loads(row["service_tags_json"])
            alerts.append(
                {
                    "id": int(row["id"]),
                    "room": str(row["room"]),
                    "session_id": str(row["session_id"]),
                    "zone": int(row["zone"]),
                    "cri_v2": float(row["cri_v2"]),
                    "aspect": str(row["aspect"]),
                    "reason": str(row["reason"]),
                    "sanitized_text": str(row["sanitized_text"]),
                    "service_tags": service_tags,
                    "medsi_redirect_required": "medsi_telemedicine_handoff" in service_tags,
                    "status": str(row["status"]),
                    "created_at": str(row["created_at"]),
                }
            )
        return {"alerts": alerts, "count": len(alerts)}

    def get_audit_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        """Возвращает последние записи обезличенного журнала аудита."""
        with self._lock, self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "event_type": str(row["event_type"]),
                "room": str(row["room"]),
                "session_id": str(row["session_id"]),
                "details": json.loads(row["details_json"]),
                "created_at": str(row["created_at"]),
            }
            for row in rows
        ]

    @staticmethod
    def _validation_to_dict(result: ValidationResult) -> dict[str, Any]:
        return {
            "schema_valid": result.schema_valid,
            "inventory_valid": result.inventory_valid,
            "repaired_from_noise": result.repaired_from_noise,
            "price_overridden": result.price_overridden,
            "parsed_payload": result.parsed_payload,
            "verified_total_rub": result.verified_total_rub,
            "rejected_reasons": result.rejected_reasons,
            "sanitized_allergies": result.sanitized_allergies,
        }

    @staticmethod
    def _build_reply_text(
        *,
        text: str,
        zone_v2: int,
        aspect: str,
        medsi_redirect_required: bool,
        service_tags: list[str],
        alert_id: int | None,
        validation_dict: dict[str, Any] | None,
    ) -> str:
        """Формирует безопасный ответ консьержа без утечки ПДн и медицинских сведений."""
        parts: list[str] = []

        if medsi_redirect_required:
            parts.append(
                "Запрос передан в защищенный контур телемедицины ГК «МЕДСИ» "
                "(медицинские сведения не сохраняются в БД отеля по 152-ФЗ и 323-ФЗ)."
            )

        if zone_v2 == 3:
            parts.append(
                f"Зафиксирован инцидент Зоны 3 (Golden 15 Minutes, тикет #{alert_id}): "
                "дежурный менеджер уже уведомлен и выдвигается для оперативного решения."
            )
        elif zone_v2 == 2:
            parts.append(
                f"Подготовлен черновик ответа на валидацию супервайзера (Зона 2, тикет #{alert_id})."
            )
        elif not medsi_redirect_required:
            lowered = text.lower()
            if "wi-fi" in lowered or "wifi" in lowered or "вайфай" in lowered or "вай-фай" in lowered:
                parts.append(
                    "Подключитесь к сети Cosmos_Guest и введите номер комнаты и фамилию при регистрации."
                )
            elif "завтрак" in lowered:
                parts.append("Завтрак «шведский стол» сервируется в основном ресторане с 07:00 до 11:00.")
            elif any(tag.startswith("diet_") for tag in service_tags):
                parts.append(
                    "Пищевые ограничения сохранены как обезличенные сервисные теги для проверки всех заказов на кухне iiko."
                )
            elif aspect == "checkin_access":
                parts.append("Обращение по доступу/размещению принято в работу службой приема и размещения.")
            else:
                parts.append("Принято консьерж-сервисом Cosmos. Чем еще могу помочь по вашему пребыванию?")

        if validation_dict is not None:
            if validation_dict["schema_valid"] and validation_dict["inventory_valid"]:
                parts.append(
                    f"Структурированный заказ верифицирован по каталогу iiko на сумму "
                    f"{validation_dict['verified_total_rub']:.0f} руб."
                )
            else:
                reasons = "; ".join(validation_dict["rejected_reasons"])
                parts.append(f"Заказ отклонен проверкой Hard Inventory Check: {reasons}.")

        return " ".join(parts)

    def handle_concierge_message(
        self,
        *,
        room: str,
        text: str,
        guest_id: str = "g-1",
        guest_name: str | None = None,
        phase: int = 3,
        repeat_count: int = 0,
        wait_minutes: float = 0.0,
        sla_minutes: float = 15.0,
        vip_prior: float | None = None,
        structured_json: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Выполняет полный цикл обработки сообщения гостя: Redaction -> CRI v2 -> Guardrails/HitL."""
        clean_room = room.strip()
        clean_guest_id = guest_id.strip()
        if not clean_room:
            raise ValueError("room не может быть пустым")
        if not clean_guest_id:
            raise ValueError("guest_id не может быть пустым")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text не может быть пустым")

        # 1. Инициализация/обновление сессии и загрузка имени/VIP-приора (без затирания при None из UI)
        with self._lock, self._tx(immediate=True) as conn:
            session = self._ensure_session_tx(
                conn,
                clean_room,
                guest_id=clean_guest_id,
                guest_name=guest_name,
                vip_prior=vip_prior,
            )
            effective_guest_name = session["guest_name"] or None
            effective_vip_prior = float(session["vip_prior"])

        # 2. Шлюз приватности RedactionGateway (до логирования и до внешнего ИИ)
        redaction = self._redactor.redact(
            text,
            guest_context={"room": clean_room, "guest_name": effective_guest_name},
        )
        current_diet_allergens = _extract_diet_allergens(redaction.service_tags)

        # 3. Оценка риска CJM по CRI v1 и CRI v2
        turn = DialogueTurn(
            text=text,
            phase=phase,
            repeat_count=repeat_count,
            wait_minutes=wait_minutes,
            sla_minutes=sla_minutes,
            vip_prior=effective_vip_prior,
        )
        assessment = evaluate_turn(turn)
        mdp_action = select_mdp_action(assessment)

        # 4. Валидация структурированного заказа с подмешиванием room_diet_tags и аллергий текущей реплики
        validation_dict: dict[str, Any] | None = None
        if structured_json is not None:
            with self._lock, self._tx() as conn:
                catalog, _ = self._build_guardrails_catalog_tx(conn)
                diet_rows = conn.execute(
                    "SELECT allergen FROM room_diet_tags WHERE room = ?",
                    (clean_room,),
                ).fetchall()
            extra_allergens: list[str] = []
            for allergen in [str(r["allergen"]) for r in diet_rows] + current_diet_allergens:
                if allergen not in extra_allergens:
                    extra_allergens.append(allergen)

            raw_json = (
                json.dumps(structured_json, ensure_ascii=False)
                if isinstance(structured_json, dict)
                else str(structured_json)
            )
            if extra_allergens:
                if isinstance(structured_json, dict):
                    candidate: dict[str, Any] | None = dict(structured_json)
                    repaired_from_noise = False
                else:
                    candidate, repaired_from_noise = extract_json_block(raw_json)

                if (
                    candidate is not None
                    and candidate.get("intent") == "room_service_order"
                    and isinstance(candidate.get("allergies", []), list)
                ):
                    merged_allergies = list(candidate.get("allergies", []))
                    for allergen in extra_allergens:
                        if allergen not in merged_allergies:
                            merged_allergies.append(allergen)
                    enriched_candidate = dict(candidate)
                    enriched_candidate["allergies"] = merged_allergies
                    validation = validate_structured_payload(
                        json.dumps(enriched_candidate, ensure_ascii=False),
                        catalog,
                    )
                    if repaired_from_noise:
                        validation.repaired_from_noise = True
                else:
                    validation = validate_structured_payload(raw_json, catalog)
            else:
                validation = validate_structured_payload(raw_json, catalog)

            validation_dict = self._validation_to_dict(validation)

        # 5. Фиксация обезличенных диет-тегов, алертов Зоны 2/3 и аудита строго без сырых ПДн
        alert_id: int | None = None
        with self._lock, self._tx(immediate=True) as conn:
            for allergen in current_diet_allergens:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO room_diet_tags (room, allergen, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (clean_room, allergen, _now_iso()),
                )

            if assessment.zone_v2 in (2, 3):
                raw_reason = assessment.emergency_reason or ""
                is_clinical_reason = redaction.medsi_redirect_required or any(
                    marker in raw_reason.lower()
                    for marker in ("аллерг", "анафилакс", "медицин", "скор")
                )
                if is_clinical_reason:
                    alert_reason = (
                        "Экстренный медицинский триаж: контекст изолирован и передан в ГК «МЕДСИ» "
                        "(ст. 10 152-ФЗ / ст. 13 323-ФЗ)"
                    )
                else:
                    alert_reason = raw_reason or (
                        "Эскалация на Duty Manager (Зона 3)"
                        if mdp_action == ACTION_DUTY_MANAGER_ESCALATION
                        else "Требуется проверка супервайзера (Зона 2)"
                    )
                alert_status = "ESCALATED" if assessment.zone_v2 == 3 else "PENDING_REVIEW"
                cursor = conn.execute(
                    """
                    INSERT INTO hitl_alerts
                    (room, session_id, zone, cri_v2, aspect, reason, sanitized_text, service_tags_json, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_room,
                        session["session_id"],
                        assessment.zone_v2,
                        assessment.cri_v2,
                        assessment.aspect,
                        alert_reason,
                        redaction.redacted_text,
                        json.dumps(redaction.service_tags, ensure_ascii=False),
                        alert_status,
                        _now_iso(),
                    ),
                )
                alert_id = int(cursor.lastrowid)

            self._write_audit_tx(
                conn,
                event_type="CONCIERGE_MESSAGE_PROCESSED",
                room=clean_room,
                session_id=session["session_id"],
                details={
                    "redacted_text": redaction.redacted_text,
                    "vault_hashes": redaction.vault_hashes,
                    "pii_types_detected": redaction.pii_types_detected,
                    "service_tags": redaction.service_tags,
                    "medsi_redirect_required": redaction.medsi_redirect_required,
                    "cri_v1": assessment.cri_v1,
                    "cri_v2": assessment.cri_v2,
                    "zone_v2": assessment.zone_v2,
                    "aspect": assessment.aspect,
                    "mdp_action": mdp_action,
                    "alert_id": alert_id,
                },
            )

        reply_text = self._build_reply_text(
            text=text,
            zone_v2=assessment.zone_v2,
            aspect=assessment.aspect,
            medsi_redirect_required=redaction.medsi_redirect_required,
            service_tags=redaction.service_tags,
            alert_id=alert_id,
            validation_dict=validation_dict,
        )

        medsi_deeplink = (
            f"https://medsi.ru/telemed/?partner=cosmos&session={session['session_id']}"
            if redaction.medsi_redirect_required
            else None
        )

        return {
            "room": clean_room,
            "session_id": session["session_id"],
            "redacted_text": redaction.redacted_text,
            "pii_types_detected": redaction.pii_types_detected,
            "vault_hashes": redaction.vault_hashes,
            "cri_v1": assessment.cri_v1,
            "cri_v2": assessment.cri_v2,
            "zone_v1": assessment.zone_v1,
            "zone_v2": assessment.zone_v2,
            "sentiment_score": assessment.sentiment_score,
            "severity_floor": assessment.severity_floor,
            "aspect": assessment.aspect,
            "emergency_reason": assessment.emergency_reason,
            "mdp_action": mdp_action,
            "service_tags": redaction.service_tags,
            "medsi_redirect_required": redaction.medsi_redirect_required,
            "medsi_deeplink": medsi_deeplink,
            "compliance_basis": redaction.compliance_basis,
            "alert_id": alert_id,
            "validation_result": validation_dict,
            "reply_text": reply_text,
        }


__all__ = [
    "HospitalityHub",
    "IdempotencyConflictError",
    "OrderValidationError",
    "PmsTransientError",
    "PreCheckoutBarrierError",
    "ProtocolType",
]
