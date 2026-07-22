from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

from shared.models import CanonicalTrade, TradeSource


def parse_trade_record(record: dict, source: str) -> Optional[CanonicalTrade]:
    try:
        trade_data = record.get("trade", record)
        source_enum = TradeSource(source)

        settlement_date = _parse_date(trade_data.get("settlement_date"))
        if not settlement_date:
            return None

        quantity = _parse_decimal(trade_data.get("quantity"))
        price = _parse_decimal(trade_data.get("price"))
        if quantity is None or price is None:
            return None

        trade_date = _parse_date(trade_data.get("trade_date"))

        return CanonicalTrade(
            trade_id=str(trade_data["trade_id"]),
            source=source_enum,
            symbol=str(trade_data.get("symbol", "")).upper(),
            quantity=quantity,
            price=price,
            settlement_date=settlement_date,
            trade_date=trade_date,
            counterparty=trade_data.get("counterparty"),
            currency=str(trade_data.get("currency", "USD")).upper(),
            fee=_parse_decimal(trade_data.get("fee")),
            raw_payload=str(trade_data),
        )
    except (KeyError, ValueError, TypeError) as e:
        return None


def _parse_date(value) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        from datetime import datetime

        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
    return None


def _parse_decimal(value) -> Optional[Decimal]:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
    return None
