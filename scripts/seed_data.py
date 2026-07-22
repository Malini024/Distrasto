"""
Synthetic feed generator for testing the trade settlement reconciliation system.
Generates realistic trade records with a configurable break rate.
"""

import argparse
import asyncio
import json
import random
import uuid
from datetime import date, datetime, timedelta

SYMBOLS = ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA", "JPM", "V", "WMT", "JNJ", "PG"]
COUNTERPARTIES = ["BANK_A", "BANK_B", "CUSTODIAN_X", "CUSTODIAN_Y", "BROKER_Z"]
CURRENCIES = ["USD", "EUR", "GBP", "JPY"]

BASE_PRICES = {
    "AAPL": 175.0,
    "MSFT": 380.0,
    "GOOGL": 140.0,
    "AMZN": 145.0,
    "TSLA": 250.0,
    "JPM": 160.0,
    "V": 280.0,
    "WMT": 170.0,
    "JNJ": 160.0,
    "PG": 165.0,
}


def generate_trade(trade_id: str, settlement_date: date, source: str, break_chance: float) -> dict:
    symbol = random.choice(SYMBOLS)
    base_qty = random.choice([100, 200, 500, 1000, 5000])
    base_price = BASE_PRICES[symbol] + random.uniform(-5, 5)
    counterparty = random.choice(COUNTERPARTIES)
    trade_date = settlement_date - timedelta(days=random.randint(1, 3))

    trade = {
        "trade_id": trade_id,
        "symbol": symbol,
        "quantity": base_qty,
        "price": round(base_price, 2),
        "settlement_date": settlement_date.isoformat(),
        "trade_date": trade_date.isoformat(),
        "counterparty": counterparty,
        "currency": random.choice(CURRENCIES),
        "fee": round(base_qty * base_price * 0.001, 2),
    }

    if source != "internal" and random.random() < break_chance:
        break_type = random.choice(["price", "quantity", "symbol"])
        if break_type == "price":
            trade["price"] = round(base_price * random.uniform(0.95, 1.05), 2)
        elif break_type == "quantity":
            trade["quantity"] = base_qty * random.choice([2, 10])
        elif break_type == "symbol":
            trade["symbol"] = random.choice([s for s in SYMBOLS if s != symbol])

    return trade


async def generate_feed(
    num_records: int = 100,
    break_rate: float = 0.05,
    settlement_date: str = None,
    output_file: str = None,
):
    sd = date.fromisoformat(settlement_date) if settlement_date else date.today()
    internal_records = []
    external_records = []

    for i in range(num_records):
        trade_id = f"TRADE-{sd.isoformat()}-{i:06d}"

        internal = generate_trade(trade_id, sd, "internal", 0)
        internal_records.append(internal)

        external = generate_trade(trade_id, sd, "custodian", break_rate)
        external_records.append(external)

    batch = {
        "batch_id": str(uuid.uuid4()),
        "generated_at": datetime.utcnow().isoformat(),
        "settlement_date": sd.isoformat(),
        "num_records": num_records,
        "break_rate": break_rate,
        "sources": {
            "internal": {
                "source": "internal",
                "records": internal_records,
            },
            "custodian": {
                "source": "custodian",
                "records": external_records,
            },
        },
    }

    if output_file:
        with open(output_file, "w") as f:
            json.dump(batch, f, indent=2, default=str)
        print(f"Generated {num_records} trades with {break_rate*100:.0f}% break rate to {output_file}")
    else:
        print(json.dumps(batch, indent=2, default=str))

    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic trade data for testing")
    parser.add_argument("--num-records", type=int, default=100, help="Number of trade records per source")
    parser.add_argument("--break-rate", type=float, default=0.05, help="Fraction of external records to introduce breaks (0.0-1.0)")
    parser.add_argument("--settlement-date", type=str, help="Settlement date (YYYY-MM-DD), defaults to today")
    parser.add_argument("--output", type=str, help="Output JSON file path")
    args = parser.parse_args()

    asyncio.run(generate_feed(
        num_records=args.num_records,
        break_rate=args.break_rate,
        settlement_date=args.settlement_date,
        output_file=args.output,
    ))
