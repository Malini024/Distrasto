import sys
from pathlib import Path

_service_app = Path(__file__).resolve().parent.parent / "app"
if str(_service_app) not in sys.path:
    sys.path.insert(0, str(_service_app))

from app.parser import parse_trade_record


def test_parse_valid_csv_style_record():
    record = {
        "batch_id": "batch-1",
        "source": "internal",
        "trade": {
            "trade_id": "TRADE001",
            "symbol": "AAPL",
            "quantity": "100",
            "price": "150.50",
            "settlement_date": "2025-06-15",
            "currency": "USD",
        },
    }
    trade = parse_trade_record(record, "internal")
    assert trade is not None
    assert trade.trade_id == "TRADE001"
    assert trade.symbol == "AAPL"
    assert trade.quantity == 100
    assert trade.price == 150.50


def test_parse_malformed_record_returns_none():
    record = {"batch_id": "batch-2", "source": "custodian", "trade": {"trade_id": "T2"}}
    trade = parse_trade_record(record, "custodian")
    assert trade is None


def test_parse_with_optional_fields():
    record = {
        "batch_id": "batch-3",
        "source": "counterparty",
        "trade": {
            "trade_id": "TRADE003",
            "symbol": "MSFT",
            "quantity": "50",
            "price": "300.25",
            "settlement_date": "2025-07-01",
            "trade_date": "2025-06-28",
            "counterparty": "BANK_A",
            "currency": "USD",
            "fee": "2.50",
        },
    }
    trade = parse_trade_record(record, "counterparty")
    assert trade is not None
    assert trade.counterparty == "BANK_A"
    assert trade.fee == 2.50
    assert trade.trade_date is not None


def test_parse_alternate_date_format():
    record = {
        "batch_id": "batch-4",
        "source": "internal",
        "trade": {
            "trade_id": "T4",
            "symbol": "GOOGL",
            "quantity": "10",
            "price": "2000.00",
            "settlement_date": "06/15/2025",
        },
    }
    trade = parse_trade_record(record, "internal")
    assert trade is not None
    assert str(trade.settlement_date) == "2025-06-15"
