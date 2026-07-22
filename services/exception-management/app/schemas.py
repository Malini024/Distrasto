from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ExceptionResponse(BaseModel):
    exception_id: str
    match_id: Optional[str] = None
    internal_trade_id: Optional[str] = None
    external_trade_id: Optional[str] = None
    severity: str
    reason: str
    status: str
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None


class ExceptionUpdateRequest(BaseModel):
    status: Optional[str] = Field(None, pattern="^(open|assigned|resolved|escalated)$")
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None


class ExceptionListResponse(BaseModel):
    items: list[ExceptionResponse]
    total: int
    page: int
    page_size: int
