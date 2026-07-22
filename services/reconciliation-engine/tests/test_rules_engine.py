import sys
from pathlib import Path

_service_app = Path(__file__).resolve().parent.parent / "app"
if str(_service_app) not in sys.path:
    sys.path.insert(0, str(_service_app))

from datetime import date
from decimal import Decimal

from app.rules_engine import RulesEngine
from shared.models import CanonicalTrade, MatchingRule, TradeSource


def test_exact_trade_id_match():
    engine = RulesEngine()
    internal = CanonicalTrade(
        trade_id="TRADE001",
        source=TradeSource.INTERNAL,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    external = CanonicalTrade(
        trade_id="TRADE001",
        source=TradeSource.CUSTODIAN,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    ok, match_type, score = engine.match(internal, external)
    assert ok is True
    assert match_type == "exact_trade_id"
    assert score == 1.0


def test_tolerance_match():
    engine = RulesEngine()
    internal = CanonicalTrade(
        trade_id="T1",
        source=TradeSource.INTERNAL,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    external = CanonicalTrade(
        trade_id="T2",
        source=TradeSource.CUSTODIAN,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.51"),
        settlement_date=date(2025, 6, 15),
    )
    ok, match_type, score = engine.match(internal, external)
    assert ok is True
    assert match_type == "tolerance_fallback"
    assert score > 0.9


def test_symbol_mismatch():
    engine = RulesEngine()
    internal = CanonicalTrade(
        trade_id="T1",
        source=TradeSource.INTERNAL,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    external = CanonicalTrade(
        trade_id="T2",
        source=TradeSource.CUSTODIAN,
        symbol="GOOGL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    ok, match_type, score = engine.match(internal, external)
    assert ok is False
    assert match_type == "symbol_mismatch"


def test_price_tolerance_configurable():
    rule = MatchingRule(
        rule_id="custom",
        counterparty="BANK_A",
        price_tolerance_pct=0.5,
    )
    engine = RulesEngine(rules=[rule])
    internal = CanonicalTrade(
        trade_id="T1",
        source=TradeSource.INTERNAL,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("100.00"),
        settlement_date=date(2025, 6, 15),
        counterparty="BANK_A",
    )
    external = CanonicalTrade(
        trade_id="T2",
        source=TradeSource.CUSTODIAN,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("100.40"),
        settlement_date=date(2025, 6, 15),
        counterparty="BANK_A",
    )
    ok, match_type, _ = engine.match(internal, external)
    assert ok is True


def test_quantity_out_of_tolerance():
    engine = RulesEngine()
    internal = CanonicalTrade(
        trade_id="T1",
        source=TradeSource.INTERNAL,
        symbol="AAPL",
        quantity=Decimal("100"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    external = CanonicalTrade(
        trade_id="T2",
        source=TradeSource.CUSTODIAN,
        symbol="AAPL",
        quantity=Decimal("200"),
        price=Decimal("150.50"),
        settlement_date=date(2025, 6, 15),
    )
    ok, match_type, _ = engine.match(internal, external)
    assert ok is False
    assert match_type == "quantity_mismatch"
