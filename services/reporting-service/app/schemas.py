from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class DailySummaryResponse(BaseModel):
    settlement_date: str
    total_trades: int
    matched: int
    broken: int
    unmatched: int
    match_rate_pct: float
    generated_at: datetime


class BreakTrendItem(BaseModel):
    date: str
    break_count: int
    total_count: int


class BreakTrendResponse(BaseModel):
    items: list[BreakTrendItem]
    counterparty: Optional[str] = None
    days: int


class CounterpartySummary(BaseModel):
    counterparty: str
    total: int
    matched: int
    broken: int
    match_rate_pct: float
