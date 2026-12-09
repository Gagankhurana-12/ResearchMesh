from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Structured error payload details."""

    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope returned by all API error handlers."""

    error: ErrorDetail


class DatabaseHealth(BaseModel):
    """Real PostgreSQL connectivity status."""

    status: Literal["connected", "not_configured", "unavailable"]
    connected: bool
    latency_ms: float | None = Field(default=None, ge=0.0)
    message: str


class HealthResponse(BaseModel):
    """Service health check response."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseHealth
