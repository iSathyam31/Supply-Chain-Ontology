"""HTTP contracts for the Supply Chain Ontology API."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=128)
    execute: bool = True
    fast_mode: bool = True


class CostEstimateResponse(BaseModel):
    estimated: bool
    bytes_scanned: int | None = None
    gigabytes: float | None = None
    approved: bool
    error: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    insight: str
    generated_sql: str | None = None
    validated_sql: str | None = None
    validation: dict[str, Any]
    cost_estimate: CostEstimateResponse | None = None
    result: dict[str, Any] | None = None
    status: Literal["answered", "approval_required", "generated", "failed"]


class HealthResponse(BaseModel):
    status: str
    cortex_configured: bool
    snowflake_configured: bool


class SessionMessage(BaseModel):
    role: str
    content: str
    generated_sql: str | None = None
    validated_sql: str | None = None
    status: str | None = None
    cost_gb: float | None = None
    row_count: int | None = None
    created_at: str | None = None


class SessionHistoryResponse(BaseModel):
    session_id: str
    messages: list[SessionMessage]


class DashboardKpiResponse(BaseModel):
    total_items: int
    total_stores: int
    total_promotions: int
    active_customers: int
