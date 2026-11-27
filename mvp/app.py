"""FastAPI-приложение Hospitality Hub (Web PWA, CJM Engine, Guardrails, Outbox, PMS/POS)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from mvp.pms_hub import (
    HospitalityHub,
    IdempotencyConflictError,
    OrderValidationError,
    PreCheckoutBarrierError,
    ProtocolType,
)

_STATIC_INDEX_PATH = Path(__file__).resolve().parent / "static" / "index.html"


def _require_non_blank(value: str, field_name: str) -> str:
    """Проверяет, что строковое поле не пустое после обрезки пробелов."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} не может быть пустым")
    return cleaned


class ConciergeMessageRequest(BaseModel):
    """Запрос от гостя в контур консьержа."""

    model_config = ConfigDict(extra="forbid")

    room: str = Field(min_length=1)
    guest_id: str = Field(default="g-1", min_length=1)
    guest_name: str | None = None
    text: str = Field(min_length=1)
    phase: int = Field(default=3, ge=1, le=5)
    repeat_count: int = Field(default=0, ge=0)
    wait_minutes: float = Field(default=0.0, ge=0.0)
    sla_minutes: float = Field(default=15.0, gt=0.0)
    vip_prior: float | None = Field(default=None, ge=0.0, le=1.0)
    structured_json: str | dict[str, Any] | None = None

    @field_validator("room", "guest_id", "text")
    @classmethod
    def _validate_non_blank_fields(cls, value: str, info: Any) -> str:
        return _require_non_blank(value, info.field_name)


class OrderRequest(BaseModel):
    """Запрос на оформление заказа room service в номер."""

    model_config = ConfigDict(extra="forbid")

    room: str = Field(min_length=1)
    guest_id: str = Field(default="g-1", min_length=1)
    item: str = Field(min_length=1)
    qty: int = Field(default=1, ge=1, le=20)
    idempotency_key: str | None = None
    protocol: ProtocolType = "1C_ODATA_V3"
    allergies: list[str] = Field(default_factory=list)

    @field_validator("room", "guest_id", "item")
    @classmethod
    def _validate_required_non_blank(cls, value: str, info: Any) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator("idempotency_key")
    @classmethod
    def _validate_optional_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank(value, "idempotency_key")


class MockOutageRequest(BaseModel):
    """Параметры имитации сетевого сбоя PMS или потери TCP ACK в Opera FIAS."""

    model_config = ConfigDict(extra="forbid")

    fail_next_posts: int = Field(default=1, ge=0)
    ack_drop_next: int = Field(default=0, ge=0)


def create_app(db_path: str = "mvp/artifacts/cosmos_hub.db") -> FastAPI:
    """Создает изолированный экземпляр FastAPI со своим SQLite-хранилищем HospitalityHub."""
    hub = HospitalityHub(db_path=db_path)

    @asynccontextmanager
    async def lifespan(_fastapi_app: FastAPI):
        try:
            yield
        finally:
            hub.close()

    app = FastAPI(
        title="Cosmos Hotel Group Hospitality Hub",
        description="MVP-контур: RedactionGateway (152-ФЗ), CRI v2, Hard Inventory Check, Transactional Outbox & Barrier",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.hub = hub

    @app.get("/", response_class=HTMLResponse)
    def serve_index() -> HTMLResponse:
        if not _STATIC_INDEX_PATH.exists():
            raise HTTPException(status_code=404, detail="UI index.html не найден")
        html_content = _STATIC_INDEX_PATH.read_text(encoding="utf-8")
        return HTMLResponse(content=html_content, status_code=200)

    @app.get("/api/menu")
    def get_menu() -> dict[str, Any]:
        items = hub.get_menu()
        return {
            "items": items,
            "stop_list_count": sum(1 for item in items if not item["available"]),
        }

    @app.post("/api/concierge/message")
    def post_concierge_message(payload: ConciergeMessageRequest) -> dict[str, Any]:
        try:
            return hub.handle_concierge_message(
                room=payload.room,
                guest_id=payload.guest_id,
                guest_name=payload.guest_name,
                text=payload.text,
                phase=payload.phase,
                repeat_count=payload.repeat_count,
                wait_minutes=payload.wait_minutes,
                sla_minutes=payload.sla_minutes,
                vip_prior=payload.vip_prior,
                structured_json=payload.structured_json,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/concierge/order")
    def post_concierge_order(payload: OrderRequest) -> JSONResponse:
        try:
            result = hub.submit_order(
                room=payload.room,
                guest_id=payload.guest_id,
                item=payload.item,
                qty=payload.qty,
                idempotency_key=payload.idempotency_key,
                protocol=payload.protocol,
                allergies=payload.allergies,
            )
        except OrderValidationError as exc:
            return JSONResponse(
                status_code=422,
                content={
                    "detail": "; ".join(exc.rejected_reasons),
                    "rejected_reasons": exc.rejected_reasons,
                    "sanitized_allergies": exc.sanitized_allergies,
                },
            )
        except IdempotencyConflictError as exc:
            return JSONResponse(status_code=409, content={"detail": exc.detail})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return JSONResponse(status_code=int(result["http_status"]), content=result)

    @app.post("/api/outbox/process")
    def post_process_outbox() -> dict[str, Any]:
        return hub.process_outbox()

    @app.get("/api/pms/folio/{room}")
    def get_pms_folio(room: str) -> dict[str, Any]:
        try:
            return hub.get_folio(room)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/pms/checkout/{room}")
    def post_pms_checkout(room: str) -> JSONResponse:
        try:
            receipt = hub.checkout_room(room)
            return JSONResponse(status_code=200, content=receipt)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PreCheckoutBarrierError as exc:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": exc.detail,
                    "room": exc.room,
                    "pending_outbox_count": exc.pending_count,
                    "failed_outbox_count": exc.failed_count,
                },
            )

    @app.post("/api/pms/mock-outage")
    def post_mock_outage(payload: MockOutageRequest) -> dict[str, Any]:
        state = hub.set_mock_outage(
            fail_next_posts=payload.fail_next_posts,
            ack_drop_next=payload.ack_drop_next,
        )
        return {
            "status": "updated",
            **state,
        }

    @app.get("/api/alerts")
    def get_alerts() -> dict[str, Any]:
        return hub.get_alerts()

    @app.get("/api/outbox")
    def get_outbox() -> dict[str, Any]:
        return hub.get_outbox()

    @app.get("/api/audit")
    def get_audit() -> dict[str, Any]:
        return {"logs": hub.get_audit_logs()}

    return app


app = create_app()

__all__ = [
    "ConciergeMessageRequest",
    "MockOutageRequest",
    "OrderRequest",
    "app",
    "create_app",
]
