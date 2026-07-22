from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class TradeRecordIn(BaseModel):
    trade_id: str
    symbol: str = Field(..., min_length=1, max_length=32)
    quantity: Decimal = Field(..., gt=0)
    price: Decimal = Field(..., gt=0)
    settlement_date: date
    trade_date: Optional[date] = None
    counterparty: Optional[str] = None
    currency: str = "USD"
    fee: Optional[Decimal] = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        if len(v) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")
        return v.upper()


class IngestBatchRequest(BaseModel):
    records: list[TradeRecordIn] = Field(..., max_length=5000)


class IngestFileResponse(BaseModel):
    batch_id: str
    source: str
    accepted_count: int
    rejected_count: int
    errors: list[dict] = []


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    request_id: str
