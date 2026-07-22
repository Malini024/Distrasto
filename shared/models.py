from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class TradeSource(str, Enum):
    INTERNAL = "internal"
    CUSTODIAN = "custodian"
    COUNTERPARTY = "counterparty"


class MatchStatus(str, Enum):
    MATCHED = "matched"
    BROKEN = "broken"
    UNMATCHED = "unmatched"


class ExceptionSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExceptionStatus(str, Enum):
    OPEN = "open"
    ASSIGNED = "assigned"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


class IngestionStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DLQ = "dlq"


@dataclass
class CanonicalTrade:
    trade_id: str
    source: TradeSource
    symbol: str
    quantity: Decimal
    price: Decimal
    settlement_date: date
    trade_date: Optional[date] = None
    counterparty: Optional[str] = None
    currency: str = "USD"
    fee: Optional[Decimal] = None
    raw_payload: Optional[str] = None
    ingested_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class MatchResult:
    internal_trade_id: str
    external_trade_id: str
    status: MatchStatus
    match_type: str
    match_score: float = 1.0
    matched_at: datetime = field(default_factory=datetime.utcnow)
    match_id: Optional[str] = None


@dataclass
class BreakRecord:
    exception_id: Optional[str] = None
    match_id: Optional[str] = None
    internal_trade_id: Optional[str] = None
    external_trade_id: Optional[str] = None
    severity: ExceptionSeverity = ExceptionSeverity.MEDIUM
    reason: str = ""
    status: ExceptionStatus = ExceptionStatus.OPEN
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    resolved_at: Optional[datetime] = None


@dataclass
class MatchingRule:
    rule_id: Optional[str] = None
    counterparty: Optional[str] = None
    source: Optional[str] = None
    match_key: str = "trade_id"
    fallback_keys: list = field(default_factory=lambda: ["symbol", "quantity", "price", "settlement_date"])
    price_tolerance_pct: float = 0.01
    quantity_tolerance: int = 0
    date_tolerance_days: int = 0
    enabled: bool = True


@dataclass
class BatchResult:
    batch_id: str
    source: TradeSource
    accepted_count: int = 0
    rejected_count: int = 0
    status: IngestionStatus = IngestionStatus.PENDING
    errors: list = field(default_factory=list)
