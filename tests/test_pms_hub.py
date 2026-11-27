"""Тесты для Task 3: HospitalityHub (SQLite, Outbox, 1C OData v3, Opera FIAS, Barrier) и FastAPI."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest

from mvp.app import create_app
from mvp.pms_hub import HospitalityHub, PmsTransientError


class _AsgiClient:
    """Легкий синхронный ASGI-клиент поверх httpx.ASGITransport без предупреждений Starlette."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self._runner: asyncio.Runner | None = None
        self._client: httpx.AsyncClient | None = None

    def __enter__(self) -> _AsgiClient:
        self._runner = asyncio.Runner()
        self._runner.__enter__()
        transport = httpx.ASGITransport(app=self._app)
        self._client = httpx.AsyncClient(transport=transport, base_url="http://testserver")
        self._runner.run(self._client.__aenter__())
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._runner is not None and self._client is not None:
            self._runner.run(self._client.__aexit__(exc_type, exc, tb))
            self._runner.__exit__(exc_type, exc, tb)

    def get(self, url: str) -> httpx.Response:
        assert self._runner is not None and self._client is not None
        return self._runner.run(self._client.get(url))

    def post(self, url: str, json: dict[str, Any] | None = None) -> httpx.Response:
        assert self._runner is not None and self._client is not None
        return self._runner.run(self._client.post(url, json=json))


def test_transactional_outbox_idempotency_on_1c_odata_outage(tmp_path: Path) -> None:
    """Сбой 1С OData v3 ставит заказ в Outbox (202), повторный клик дедуплицирует (200), воркер дожимает без дублей."""
    db_path = str(tmp_path / "hub_1c.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        outage_resp = client.post("/api/pms/mock-outage", json={"fail_next_posts": 1})
        assert outage_resp.status_code == 200
        assert outage_resp.json()["fail_next_posts"] == 1

        order_payload = {
            "room": "512",
            "guest_id": "g-1",
            "item": "Борщ",
            "qty": 1,
            "idempotency_key": "idem-1c-001",
            "protocol": "1C_ODATA_V3",
            "allergies": [],
        }

        first_resp = client.post("/api/concierge/order", json=order_payload)
        assert first_resp.status_code == 202
        first_body = first_resp.json()
        assert first_body["status"] == "PENDING"
        assert first_body["queued_in_outbox"] is True
        assert first_body["deduplicated"] is False
        assert first_body["amount_rub"] == 650.0

        folio_before = client.get("/api/pms/folio/512")
        assert folio_before.status_code == 200
        assert folio_before.json()["total_amount"] == 0.0
        assert folio_before.json()["charges"] == []
        assert folio_before.json()["pending_outbox_count"] == 1

        dup_resp = client.post("/api/concierge/order", json=order_payload)
        assert dup_resp.status_code == 200
        dup_body = dup_resp.json()
        assert dup_body["deduplicated"] is True
        assert dup_body["status"] == "PENDING"
        assert dup_body["queued_in_outbox"] is True

        outbox_before = client.get("/api/outbox")
        assert outbox_before.status_code == 200
        assert len(outbox_before.json()["entries"]) == 1

        proc_resp = client.post("/api/outbox/process")
        assert proc_resp.status_code == 200
        proc_body = proc_resp.json()
        assert proc_body["posted_count"] == 1
        assert proc_body["pending_count"] == 0

        outbox_after = client.get("/api/outbox")
        assert outbox_after.status_code == 200
        assert outbox_after.json()["entries"][0]["status"] == "POSTED"

        folio_after = client.get("/api/pms/folio/512")
        assert folio_after.status_code == 200
        folio_data = folio_after.json()
        assert len(folio_data["charges"]) == 1
        assert folio_data["total_amount"] == 650.0
        assert folio_data["pending_outbox_count"] == 0
        assert folio_data["charges"][0]["idempotency_key"] == "idem-1c-001"
        assert folio_data["charges"][0]["protocol"] == "1C_ODATA_V3"

        # Повторный прямой вызов OData v3 с тем же external_tx_id возвращает тот же Ref_Key без дубля
        hub: HospitalityHub = app.state.hub
        odata_dup = hub.post_1c_odata_v3(
            room="512",
            guest_id="g-1",
            description="Борщ x1",
            amount_rub=650.0,
            idempotency_key="idem-1c-001",
        )
        assert "odata.metadata" in odata_dup
        assert odata_dup["external_tx_id"] == "idem-1c-001"
        assert odata_dup["deduplicated"] is True
        assert odata_dup["Ref_Key"] == folio_data["charges"][0]["tx_id"]


def test_opera_fias_read_before_retry_prevents_duplicate_on_ack_drop(tmp_path: Path) -> None:
    """При разрыве TCP ACK после записи PS в Opera FIAS воркер выполняет PR и не дублирует начисление."""
    db_path = str(tmp_path / "hub_fias.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        fault_resp = client.post(
            "/api/pms/mock-outage",
            json={"fail_next_posts": 0, "ack_drop_next": 1},
        )
        assert fault_resp.status_code == 200

        order_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-fias",
                "item": "Борщ",
                "qty": 2,
                "idempotency_key": "idem-fias-001",
                "protocol": "OPERA_FIAS",
                "allergies": [],
            },
        )
        assert order_resp.status_code == 202
        order_body = order_resp.json()
        assert order_body["status"] == "PENDING"
        assert order_body["queued_in_outbox"] is True

        # Пакет PS уже дошел до стороны PMS, хотя ACK оборвался
        folio_mid = client.get("/api/pms/folio/512").json()
        assert len(folio_mid["charges"]) == 1
        assert folio_mid["total_amount"] == 1300.0
        assert folio_mid["pending_outbox_count"] == 1

        hub: HospitalityHub = app.state.hub
        assert hub.fias_ps_sent_count == 1
        pi_before = hub.fias_pi_check_count

        proc_resp = client.post("/api/outbox/process")
        assert proc_resp.status_code == 200
        proc_body = proc_resp.json()
        assert proc_body["posted_count"] == 1
        assert proc_body["deduplicated_via_pi_count"] == 1
        assert proc_body["pending_count"] == 0

        # Запрос PI (Posting Inquiry) выполнен, а дублирующий PS (Posting Simple) не отправлялся
        assert hub.fias_pi_check_count > pi_before
        assert hub.fias_ps_sent_count == 1

        folio_after = client.get("/api/pms/folio/512").json()
        assert len(folio_after["charges"]) == 1
        assert folio_after["total_amount"] == 1300.0
        assert folio_after["pending_outbox_count"] == 0


def test_hard_inventory_check_rejects_stoplist_missing_and_allergen_conflict(tmp_path: Path) -> None:
    """Hard Inventory Check блокирует стоп-лист (Ризотто), отсутствующие позиции и конфликт аллергенов."""
    db_path = str(tmp_path / "hub_inventory.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        menu_resp = client.get("/api/menu")
        assert menu_resp.status_code == 200
        menu_items = {item["item_key"]: item for item in menu_resp.json()["items"]}
        assert menu_items["ризотто"]["available"] is False
        assert "dairy" in menu_items["сырный суп"]["allergens"]

        # 1. Блюдо из стоп-листа
        stoplist_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-inv",
                "item": "Ризотто",
                "qty": 1,
                "idempotency_key": "inv-stop-1",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert stoplist_resp.status_code == 422
        assert "стоп-лист" in json.dumps(stoplist_resp.json(), ensure_ascii=False).lower()

        # 2. Несуществующее блюдо
        missing_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-inv",
                "item": "Лобстер термидор",
                "qty": 1,
                "idempotency_key": "inv-missing-1",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert missing_resp.status_code == 422

        # 3. Конфликт аллергенов (русский синоним в payload)
        allergy_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-inv",
                "item": "Сырный суп",
                "qty": 1,
                "idempotency_key": "inv-allergy-1",
                "protocol": "1C_ODATA_V3",
                "allergies": ["молоко"],
            },
        )
        assert allergy_resp.status_code == 422
        assert "аллерген" in json.dumps(allergy_resp.json(), ensure_ascii=False).lower()

        # 4. Конфликт с аллергией, запомненной из диалогового сообщения (diet_nuts_free)
        msg_resp = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-inv",
                "text": "У меня сильная аллергия на орехи, учтите пожалуйста.",
                "phase": 3,
            },
        )
        assert msg_resp.status_code == 200
        assert "diet_nuts_free" in msg_resp.json()["service_tags"]

        nuts_order_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-inv",
                "item": "Десерт с орехами",
                "qty": 1,
                "idempotency_key": "inv-allergy-2",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert nuts_order_resp.status_code == 422
        assert "nuts" in json.dumps(nuts_order_resp.json(), ensure_ascii=False).lower()

        folio = client.get("/api/pms/folio/512").json()
        assert folio["total_amount"] == 0.0
        assert folio["charges"] == []


def test_pre_checkout_reconciliation_barrier_blocks_pending_and_flushes_clean(tmp_path: Path) -> None:
    """Pre-Checkout Barrier блокирует выезд (409) при PENDING в Outbox и разрешает (200) с SessionFlushReport."""
    db_path = str(tmp_path / "hub_checkout.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        client.post("/api/pms/mock-outage", json={"fail_next_posts": 1})
        order_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-chk",
                "item": "Вода без газа",
                "qty": 1,
                "idempotency_key": "chk-water-001",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert order_resp.status_code == 202

        blocked_resp = client.post("/api/pms/checkout/512")
        assert blocked_resp.status_code == 409
        blocked_detail = blocked_resp.json()["detail"]
        assert "Pre-Checkout Barrier" in blocked_detail
        assert "PENDING" in blocked_detail

        proc_resp = client.post("/api/outbox/process")
        assert proc_resp.status_code == 200
        assert proc_resp.json()["posted_count"] == 1

        ok_resp = client.post("/api/pms/checkout/512")
        assert ok_resp.status_code == 200
        ok_body = ok_resp.json()
        assert ok_body["status"] == "checked_out"
        assert ok_body["total_amount"] == 180.0
        assert len(ok_body["charges"]) == 1

        flush = ok_body["flush_report"]
        assert flush["room_id"] == "512"
        assert any(key.startswith("qr_jwt:") for key in flush["wiped_ephemeral_keys"])
        assert any(key.startswith("scud_ble_key:") for key in flush["wiped_ephemeral_keys"])
        assert any(rec.startswith("folio_primary_docs:") for rec in flush["retained_audit_records"])
        assert any("402-ФЗ" in basis for basis in flush["legal_basis"])
        assert any("152-ФЗ" in basis for basis in flush["legal_basis"])


def test_concierge_message_e2e_emergency_alert_and_privacy_medsi_redaction(tmp_path: Path) -> None:
    """Сквозной поток: (а) авария -> алерт Зоны 3; (б) ПДн/симптомы -> маска и МЕДСИ; (в) structured_json."""
    db_path = str(tmp_path / "hub_e2e.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        # (а) Экстренная авария в номере
        emerg_resp = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-emerg",
                "guest_name": "Алексей Викторович Соколов",
                "text": "Срочно! В номере 512 прорвало трубу под раковиной, вода хлещет на пол!",
                "phase": 3,
                "repeat_count": 0,
                "wait_minutes": 0.0,
                "vip_prior": 0.0,
                "structured_json": None,
            },
        )
        assert emerg_resp.status_code == 200
        emerg_data = emerg_resp.json()
        assert emerg_data["zone_v2"] == 3
        assert emerg_data["cri_v2"] >= 0.70
        assert emerg_data["mdp_action"] == "duty_manager_escalation"
        assert emerg_data["alert_id"] is not None

        alerts_resp = client.get("/api/alerts")
        assert alerts_resp.status_code == 200
        alerts = alerts_resp.json()["alerts"]
        assert any(a["id"] == emerg_data["alert_id"] and a["zone"] == 3 for a in alerts)

        # (б) ФИО + паспорт + симптомы + аллергия + МЕДСИ
        med_resp = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-med",
                "guest_name": "Иван Петрович Сидоров",
                "text": (
                    "Иван Петрович Сидоров, паспорт 4510 123456: "
                    "у меня пищевое отравление, высокая температура 38.6 и аллергия на орехи, "
                    "вызовите врача МЕДСИ"
                ),
                "phase": 3,
                "repeat_count": 0,
                "wait_minutes": 0.0,
                "vip_prior": 0.5,
                "structured_json": None,
            },
        )
        assert med_resp.status_code == 200
        med_data = med_resp.json()
        assert med_data["medsi_redirect_required"] is True
        assert "Иван" not in med_data["redacted_text"]
        assert "Сидоров" not in med_data["redacted_text"]
        assert "4510" not in med_data["redacted_text"]
        assert "123456" not in med_data["redacted_text"]
        assert "[MEDICAL_CONTEXT_REDACTED]" in med_data["redacted_text"]
        assert "allergy_flagged" in med_data["service_tags"]
        assert "diet_nuts_free" in med_data["service_tags"]
        assert "medsi_telemedicine_handoff" in med_data["service_tags"]

        # Проверяем в SQLite, что сырые ФИО, паспорт и симптомы не попали ни в hitl_alerts, ни в audit_logs
        conn = sqlite3.connect(db_path)
        try:
            alert_texts = " ".join(
                row[0] for row in conn.execute("SELECT sanitized_text FROM hitl_alerts").fetchall()
            )
            audit_texts = " ".join(
                row[0] for row in conn.execute("SELECT details_json FROM audit_logs").fetchall()
            )
        finally:
            conn.close()

        for raw_secret in ("Сидоров", "4510", "123456", "38.6", "пищевое отравление"):
            assert raw_secret not in alert_texts
            assert raw_secret not in audit_texts

        # (в) Проверка structured_json с галлюцинированной ценой (override из iiko_catalog)
        struct_resp = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-med",
                "text": "Хочу заказать борщ в номер",
                "phase": 3,
                "structured_json": json.dumps(
                    {
                        "intent": "room_service_order",
                        "items": [{"name": "Борщ", "qty": 1, "unit_price": 1.0}],
                        "allergies": [],
                    },
                    ensure_ascii=False,
                ),
            },
        )
        assert struct_resp.status_code == 200
        struct_data = struct_resp.json()
        assert struct_data["validation_result"]["schema_valid"] is True
        assert struct_data["validation_result"]["inventory_valid"] is True
        assert struct_data["validation_result"]["price_overridden"] is True
        assert struct_data["validation_result"]["verified_total_rub"] == 650.0


def test_web_ui_served_at_root(tmp_path: Path) -> None:
    """GET / отдает самодостаточный HTML 200 OK с ключевыми компонентами интерфейса и без CDN/em-dash."""
    db_path = str(tmp_path / "hub_ui.db")
    app = create_app(db_path=db_path)

    with _AsgiClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        html = resp.text

        for marker in (
            "Cosmos",
            "512",
            "CRI",
            "RedactionGateway",
            "Outbox",
            "Check-Out",
            "1C_ODATA_V3",
            "OPERA_FIAS",
            "/api/concierge/message",
            "/api/concierge/order",
        ):
            assert marker in html

        assert "—" not in html
        assert "–" not in html
        assert "https://cdn." not in html
        assert "fonts.googleapis.com" not in html


def test_app_instances_are_isolated_and_direct_order_returns_201(tmp_path: Path) -> None:
    """Экземпляры create_app не разделяют глобальное состояние, а штатный заказ возвращает 201."""
    app_a = create_app(db_path=str(tmp_path / "a.db"))
    app_b = create_app(db_path=str(tmp_path / "b.db"))

    with _AsgiClient(app_a) as client_a, _AsgiClient(app_b) as client_b:
        resp_a = client_a.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-a",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "isolated-001",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert resp_a.status_code == 201
        body_a = resp_a.json()
        assert body_a["status"] == "POSTED"
        assert body_a["queued_in_outbox"] is False
        assert "odata.metadata" in body_a["pms_response"]

        folio_b = client_b.get("/api/pms/folio/512").json()
        assert folio_b["total_amount"] == 0.0
        assert folio_b["charges"] == []
        assert client_b.get("/api/outbox").json()["entries"] == []


def test_pms_transient_error_type_exported(tmp_path: Path) -> None:
    """HospitalityHub поднимает PmsTransientError при имитации сбоя прямого PMS-поста."""
    hub = HospitalityHub(db_path=str(tmp_path / "hub_err.db"))
    hub.set_mock_outage(1)
    try:
        with pytest.raises(PmsTransientError):
            hub.post_1c_odata_v3(
                room="512",
                guest_id="g-1",
                description="Борщ x1",
                amount_rub=650.0,
                idempotency_key="direct-err-1",
            )
    finally:
        hub.close()


def test_outbox_max_attempts_failed_still_blocks_checkout_and_recheckin_rotates_session(
    tmp_path: Path,
) -> None:
    """Превышение попыток переводит Outbox в FAILED (и все равно блокирует Check-Out), а повторное заселение меняет session_id."""
    app = create_app(db_path=str(tmp_path / "hub_fail.db"))

    with _AsgiClient(app) as client:
        client.post("/api/pms/mock-outage", json={"fail_next_posts": 10})
        order_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-fail",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "fail-forever-1",
                "protocol": "1C_ODATA_V3",
                "allergies": [],
            },
        )
        assert order_resp.status_code == 202

        for _ in range(4):
            client.post("/api/outbox/process")

        outbox_state = client.get("/api/outbox").json()
        assert outbox_state["failed_count"] == 1
        assert outbox_state["entries"][0]["status"] == "FAILED"

        blocked = client.post("/api/pms/checkout/512")
        assert blocked.status_code == 409
        assert "Pre-Checkout Barrier" in blocked.json()["detail"]
        assert "FAILED" in blocked.json()["detail"]

        # Очищаем в тесте через смену статуса на POSTED невозможно без восстановления, проверим новый номер 604 для ротации сессии
        msg_1 = client.post(
            "/api/concierge/message",
            json={"room": "604", "guest_id": "g-1", "text": "Подскажите пароль от Wi-Fi?", "phase": 3},
        ).json()
        first_sid = msg_1["session_id"]

        chk = client.post("/api/pms/checkout/604")
        assert chk.status_code == 200

        msg_2 = client.post(
            "/api/concierge/message",
            json={"room": "604", "guest_id": "g-2", "text": "Во сколько завтрак?", "phase": 3},
        ).json()
        assert msg_2["session_id"] != first_sid

        audit = client.get("/api/audit")
        assert audit.status_code == 200
        assert len(audit.json()["logs"]) > 0


def test_whitespace_inputs_rejected_with_422(tmp_path: Path) -> None:
    """Пробельные room, text или idempotency_key отклоняются со статусом 422."""
    app = create_app(db_path=str(tmp_path / "hub_ws.db"))

    with _AsgiClient(app) as client:
        bad_msg = client.post(
            "/api/concierge/message",
            json={"room": "   ", "text": "Привет", "phase": 3},
        )
        assert bad_msg.status_code == 422

        bad_text = client.post(
            "/api/concierge/message",
            json={"room": "512", "text": "   ", "phase": 3},
        )
        assert bad_text.status_code == 422

        bad_idem = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-1",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "   ",
                "protocol": "1C_ODATA_V3",
            },
        )
        assert bad_idem.status_code == 422


def test_reopening_existing_wal_sqlite_database_succeeds(tmp_path: Path) -> None:
    """Повторная инициализация HospitalityHub на существующей БД SQLite (WAL) не падает."""
    db_file = str(tmp_path / "reopen.db")
    hub1 = HospitalityHub(db_path=db_file)
    try:
        res = hub1.submit_order(
            room="512",
            guest_id="g-reopen",
            item="Борщ",
            qty=1,
            idempotency_key="reopen-001",
        )
        assert res["status"] == "POSTED"
    finally:
        hub1.close()

    hub2 = HospitalityHub(db_path=db_file)
    try:
        folio = hub2.get_folio("512")
        assert folio["total_amount"] == 650.0
        assert len(folio["charges"]) == 1
    finally:
        hub2.close()


def test_checkout_blocked_audit_log_persisted_on_barrier(tmp_path: Path) -> None:
    """Событие CHECKOUT_BLOCKED сохраняется в audit_logs даже при выбросе PreCheckoutBarrierError (409)."""
    app = create_app(db_path=str(tmp_path / "hub_blocked_audit.db"))

    with _AsgiClient(app) as client:
        client.post("/api/pms/mock-outage", json={"fail_next_posts": 1})
        order_resp = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-blk",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "blk-audit-1",
                "protocol": "1C_ODATA_V3",
            },
        )
        assert order_resp.status_code == 202

        checkout_resp = client.post("/api/pms/checkout/512")
        assert checkout_resp.status_code == 409

        logs = client.get("/api/audit").json()["logs"]
        blocked_logs = [entry for entry in logs if entry["event_type"] == "CHECKOUT_BLOCKED"]
        assert len(blocked_logs) == 1
        assert blocked_logs[0]["room"] == "512"
        assert blocked_logs[0]["details"]["pending_outbox_count"] == 1


def test_structured_json_in_message_respects_room_diet_tags_and_current_allergy(tmp_path: Path) -> None:
    """structured_json в handle_concierge_message учитывает как сохраненные room_diet_tags, так и диет-теги текущей реплики."""
    app = create_app(db_path=str(tmp_path / "hub_struct_diet.db"))

    with _AsgiClient(app) as client:
        # 1. Сохраняем аллергию на орехи в первой реплике
        first_msg = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-allergy",
                "text": "У меня аллергия на орехи, пожалуйста отметьте в профиле номера.",
                "phase": 3,
            },
        )
        assert first_msg.status_code == 200
        assert "diet_nuts_free" in first_msg.json()["service_tags"]

        # 2. В следующей реплике structured_json заказывает Десерт с орехами с пустым allergies=[]
        second_msg = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-allergy",
                "text": "Принесите этот десерт",
                "phase": 3,
                "structured_json": {
                    "intent": "room_service_order",
                    "items": [{"name": "Десерт с орехами", "qty": 1}],
                    "allergies": [],
                },
            },
        )
        assert second_msg.status_code == 200
        val_cross = second_msg.json()["validation_result"]
        assert val_cross["schema_valid"] is True
        assert val_cross["inventory_valid"] is False
        assert any("nuts" in reason.lower() for reason in val_cross["rejected_reasons"])

        # 3. В новой комнате 610 аллергия на молоко указана прямо в текущей реплике с noisy structured_json
        same_turn_msg = client.post(
            "/api/concierge/message",
            json={
                "room": "610",
                "guest_id": "g-dairy",
                "text": "У меня непереносимость молока, принесите суп",
                "phase": 3,
                "structured_json": '```json\n{"intent": "room_service_order", "items": [{"name": "Сырный суп", "qty": 1,}], "allergies": []}\n```',
            },
        )
        assert same_turn_msg.status_code == 200
        val_same = same_turn_msg.json()["validation_result"]
        assert val_same["schema_valid"] is True
        assert val_same["repaired_from_noise"] is True
        assert val_same["inventory_valid"] is False
        assert any("dairy" in reason.lower() for reason in val_same["rejected_reasons"])


def test_checkout_clears_guest_name_vip_prior_and_audit_logs_use_rotated_session_id(
    tmp_path: Path,
) -> None:
    """Check-Out очищает guest_name и vip_prior, а логи после повторного заселения используют новый session_id."""
    db_file = str(tmp_path / "hub_session_clean.db")
    app = create_app(db_path=db_file)

    with _AsgiClient(app) as client:
        msg1 = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-old",
                "guest_name": "Петр Иванович Кузнецов",
                "text": "Подскажите пароль от Wi-Fi?",
                "phase": 3,
                "vip_prior": 0.9,
            },
        ).json()
        old_sid = msg1["session_id"]

        chk = client.post("/api/pms/checkout/512")
        assert chk.status_code == 200

        conn = sqlite3.connect(db_file)
        try:
            row = conn.execute(
                "SELECT guest_name, vip_prior, checked_out FROM guest_sessions WHERE room = '512'"
            ).fetchone()
        finally:
            conn.close()
        assert row == ("", 0.0, 1)

        # Повторное заселение нового гостя без передачи guest_name
        msg2 = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-new",
                "text": "Кузнецов спрашивал про завтрак, во сколько открытие?",
                "phase": 2,
            },
        ).json()
        new_sid = msg2["session_id"]
        assert new_sid != old_sid
        # Фамилия предыдущего гостя не должна наследоваться и маскироваться как контекст нового
        assert "Кузнецов" in msg2["redacted_text"]

        conn = sqlite3.connect(db_file)
        try:
            row_after = conn.execute(
                "SELECT guest_name, vip_prior, checked_out FROM guest_sessions WHERE room = '512'"
            ).fetchone()
        finally:
            conn.close()
        assert row_after == ("", 0.0, 0)

        # Заказ в новой сессии через 1С и Opera FIAS с ACK drop -> все audit_logs имеют new_sid
        client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-new",
                "item": "Вода без газа",
                "qty": 1,
                "idempotency_key": "rot-1c-1",
                "protocol": "1C_ODATA_V3",
            },
        )
        client.post("/api/pms/mock-outage", json={"fail_next_posts": 0, "ack_drop_next": 1})
        client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-new",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "rot-fias-1",
                "protocol": "OPERA_FIAS",
            },
        )
        client.post("/api/outbox/process")

        logs = client.get("/api/audit").json()["logs"]
        relevant = [
            entry
            for entry in logs
            if entry["event_type"]
            in {"1C_ODATA_POST", "FIAS_PS_POST", "FIAS_ACK_LOST", "FIAS_PI_CHECK", "OUTBOX_POSTED"}
        ]
        assert len(relevant) >= 5
        assert all(entry["session_id"] == new_sid for entry in relevant)


def test_whitespace_guest_id_and_checkout_empty_room_return_422(tmp_path: Path) -> None:
    """Пробельные guest_id и room в path-параметрах folio/checkout отклоняются со статусом 422."""
    app = create_app(db_path=str(tmp_path / "hub_ws_path.db"))

    with _AsgiClient(app) as client:
        bad_guest_msg = client.post(
            "/api/concierge/message",
            json={"room": "512", "guest_id": "   ", "text": "Привет", "phase": 3},
        )
        assert bad_guest_msg.status_code == 422

        bad_guest_order = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "   ",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "ws-g-1",
                "protocol": "1C_ODATA_V3",
            },
        )
        assert bad_guest_order.status_code == 422

        bad_checkout = client.post("/api/pms/checkout/%20%20")
        assert bad_checkout.status_code == 422

        bad_folio = client.get("/api/pms/folio/%20%20")
        assert bad_folio.status_code == 422


def test_outbox_fault_state_and_ui_resilience_checks(tmp_path: Path) -> None:
    """GET /api/outbox возвращает mock_fault_state, а index.html корректно обрабатывает 200 PENDING и !resp.ok."""
    app = create_app(db_path=str(tmp_path / "hub_fault_sync.db"))

    with _AsgiClient(app) as client:
        client.post("/api/pms/mock-outage", json={"fail_next_posts": 1, "ack_drop_next": 0})
        outbox_1 = client.get("/api/outbox").json()
        assert outbox_1["mock_fault_state"] == {"fail_next_posts": 1, "ack_drop_next": 0}

        client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-sync",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "sync-1",
                "protocol": "1C_ODATA_V3",
            },
        )
        outbox_2 = client.get("/api/outbox").json()
        assert outbox_2["mock_fault_state"] == {"fail_next_posts": 0, "ack_drop_next": 0}

        html = client.get("/").text
        assert "if (!resp.ok)" in html
        assert "data.status === \"PENDING\"" in html
        assert "mock_fault_state" in html
        assert "FIAS PI" in html


def test_fias_dedup_flag_and_idempotency_payload_mismatch(tmp_path: Path) -> None:
    """post_opera_fias без read_before_retry не ставит deduplicated_via_pi=True, а смена payload при том же ключе дает 409."""
    db_file = str(tmp_path / "hub_idem_mismatch.db")
    app = create_app(db_path=db_file)

    with _AsgiClient(app) as client:
        hub: HospitalityHub = app.state.hub
        first = hub.post_opera_fias(
            room="512",
            guest_id="g-f1",
            description="Борщ x1",
            amount_rub=650.0,
            idempotency_key="direct-fias-key",
            read_before_retry=False,
        )
        assert first["deduplicated_via_pi"] is False
        assert first["fias_pi"] is None

        dup_no_pi = hub.post_opera_fias(
            room="512",
            guest_id="g-f1",
            description="Борщ x1",
            amount_rub=650.0,
            idempotency_key="direct-fias-key",
            read_before_retry=False,
        )
        assert dup_no_pi["fias_pi"] is None
        assert dup_no_pi["deduplicated_via_pi"] is False

        ok_order = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-order",
                "item": "Борщ",
                "qty": 1,
                "idempotency_key": "shared-idem-001",
                "protocol": "1C_ODATA_V3",
            },
        )
        assert ok_order.status_code == 201

        mismatch_order = client.post(
            "/api/concierge/order",
            json={
                "room": "512",
                "guest_id": "g-order",
                "item": "Сырный суп",
                "qty": 2,
                "idempotency_key": "shared-idem-001",
                "protocol": "1C_ODATA_V3",
            },
        )
        assert mismatch_order.status_code == 409


def test_seeded_vip_prior_preserved_and_medical_alert_reason_scrubbed(tmp_path: Path) -> None:
    """Обычный UI-запрос без vip_prior сохраняет seeded 0.2, а hitl_alerts.reason не хранит клинический диагноз."""
    db_file = str(tmp_path / "hub_vip_med_reason.db")
    app = create_app(db_path=db_file)

    with _AsgiClient(app) as client:
        msg = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-512",
                "text": "Подскажите пароль от Wi-Fi в номере",
                "phase": 3,
            },
        )
        assert msg.status_code == 200
        body = msg.json()
        # 0.15 * 0.2 (seeded vip_prior) = 0.03
        assert body["cri_v2"] == pytest.approx(0.03, abs=1e-4)

        conn = sqlite3.connect(db_file)
        try:
            vip_row = conn.execute("SELECT vip_prior FROM guest_sessions WHERE room = '512'").fetchone()
        finally:
            conn.close()
        assert vip_row == (pytest.approx(0.2),)

        anaph_resp = client.post(
            "/api/concierge/message",
            json={
                "room": "512",
                "guest_id": "g-512",
                "text": "Срочно! Начался отек горла и анафилаксия после орехов, тяжело дышать!",
                "phase": 3,
            },
        )
        assert anaph_resp.status_code == 200
        assert anaph_resp.json()["zone_v2"] == 3
        assert anaph_resp.json()["medsi_redirect_required"] is True

        conn = sqlite3.connect(db_file)
        try:
            alert_rows = conn.execute("SELECT reason, sanitized_text FROM hitl_alerts").fetchall()
        finally:
            conn.close()
        assert len(alert_rows) == 1
        stored_reason, stored_text = alert_rows[0]
        for forbidden_clinical in ("анафилакс", "отек", "дышать", "аллергическ"):
            assert forbidden_clinical not in stored_reason.lower()
            assert forbidden_clinical not in stored_text.lower()
        assert "МЕДСИ" in stored_reason
