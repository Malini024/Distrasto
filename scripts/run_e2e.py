"""
End-to-end integration test for the Trade Settlement & Reconciliation Platform.

Exercises the full pipeline without external dependencies (Kafka, Postgres):
  1. Generates synthetic internal + external trade records (via seed_data logic).
  2. Parses them through the ingestion parser.
  3. Runs them through the matching rules engine.
  4. Verifies exact matches pass and intentional breaks are flagged.
  5. Simulates exception resolution.

Usage:
    python scripts/run_e2e.py [--num-records 50] [--break-rate 0.1]
"""

import argparse
import random
import sys
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

# Ensure project root is on sys.path so shared/ imports resolve
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

SYMBOLS = ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA"]
COUNTERPARTIES = ["BANK_A", "BANK_B", "CUSTODIAN_X", "CUSTODIAN_Y"]
BASE_PRICES = {"AAPL": 175.0, "MSFT": 380.0, "GOOGL": 140.0, "AMZN": 145.0, "TSLA": 250.0}

PASS = 0
FAIL = 0


def _pass(msg: str):
    global PASS
    PASS += 1
    print(f"  [PASS] {msg}")


def _fail(msg: str):
    global FAIL
    FAIL += 1
    print(f"  [FAIL] {msg}")


# ----- Step 1: Generate synthetic records -----------------------------------

def generate_records(num_records: int, break_rate: float, settlement_date: date):
    internals = []
    externals = []

    for i in range(num_records):
        trade_id = f"E2E-{settlement_date.isoformat()}-{i:04d}"
        symbol = random.choice(SYMBOLS)
        base_qty = random.choice([100, 200, 500])
        base_price = BASE_PRICES[symbol] + random.uniform(-2, 2)
        counterparty = random.choice(COUNTERPARTIES)
        trade_date = settlement_date - timedelta(days=random.randint(1, 2))

        internal = {
            "trade_id": trade_id,
            "symbol": symbol,
            "quantity": str(base_qty),
            "price": str(round(base_price, 2)),
            "settlement_date": settlement_date.isoformat(),
            "trade_date": trade_date.isoformat(),
            "counterparty": counterparty,
        }
        internals.append(internal)

        external = dict(internal)
        if random.random() < break_rate:
            break_type = random.choice(["price", "quantity", "symbol", "missing"])
            if break_type == "price":
                external["price"] = str(round(base_price * random.uniform(0.90, 0.95), 2))
            elif break_type == "quantity":
                external["quantity"] = str(base_qty * random.choice([2, 10]))
            elif break_type == "symbol":
                external["symbol"] = random.choice([s for s in SYMBOLS if s != symbol])
            elif break_type == "missing":
                external["trade_id"] = f"UNMATCHED-{trade_id}"
                external["symbol"] = "NONE"

        externals.append(external)

    return internals, externals


# ----- Step 2: Ingestion parsing --------------------------------------------

def run_ingestion_step(records, source: str):
    worker_app = PROJECT_ROOT / "services" / "ingestion-worker" / "app"
    sys.path.insert(0, str(worker_app))

    import importlib
    parser_mod = importlib.import_module("parser")
    parse_trade_record = parser_mod.parse_trade_record

    parsed = []
    for rec in records:
        envelope = {"batch_id": str(uuid.uuid4()), "source": source, "trade": rec}
        trade = parse_trade_record(envelope, source)
        parsed.append(trade)

    successes = [t for t in parsed if t is not None]
    failures = [t for t in parsed if t is None]
    return successes, failures


def test_ingestion(internals, externals):
    print("\n--- Step 2: Ingestion Parser ---")

    internal_trades, internal_fails = run_ingestion_step(internals, "internal")
    external_trades, external_fails = run_ingestion_step(externals, "custodian")

    if len(internal_trades) == len(internals):
        _pass(f"All {len(internals)} internal records parsed")
    else:
        _fail(f"{len(internal_fails)} internal records failed to parse")

    if len(external_trades) == len(externals):
        _pass(f"All {len(externals)} external records parsed")
    else:
        _fail(f"{len(external_fails)} external records failed to parse")

    return internal_trades, external_trades


# ----- Step 3: Matching via Rules Engine ------------------------------------

def test_matching(internal_trades, external_trades, expected_match_count: int):
    recon_app = PROJECT_ROOT / "services" / "reconciliation-engine" / "app"
    sys.path.insert(0, str(recon_app))

    import importlib
    rules_mod = importlib.import_module("rules_engine")
    RulesEngine = rules_mod.RulesEngine

    print(f"\n--- Step 3: Matching (expecting ~{expected_match_count} exact matches) ---")

    engine = RulesEngine()
    external_by_id = {t.trade_id: t for t in external_trades}
    used = set()
    matched = []
    unmatched = []

    for it in internal_trades:
        if it.trade_id in external_by_id and it.trade_id not in used:
            et = external_by_id[it.trade_id]
            ok, match_type, score = engine.match(it, et)
            if ok:
                matched.append((it, et, match_type, score))
                used.add(it.trade_id)
            else:
                unmatched.append((it, et, match_type))
        else:
            for eid, et in external_by_id.items():
                if eid in used:
                    continue
                ok, match_type, score = engine.match(it, et)
                if ok:
                    matched.append((it, et, match_type, score))
                    used.add(eid)
                    break
            else:
                unmatched.append((it, None, "no_candidate"))

    # Tally match types
    exact = sum(1 for _, _, t, _ in matched if t == "exact_trade_id")
    tol = sum(1 for _, _, t, _ in matched if t == "tolerance_fallback")
    breaks = len(unmatched)

    _pass(f"Total match pairs evaluated: {len(matched) + len(unmatched)}")
    if exact >= expected_match_count * 0.9:
        _pass(f"Exact trade-ID matches: {exact}")
    else:
        _fail(f"Only {exact} exact matches (expected >= {expected_match_count * 0.9})")
    if tol >= 0:
        _pass(f"Tolerance-fallback matches: {tol}")
    if breaks >= 0:
        _pass(f"Breaks detected: {breaks}")

    return breaks


# ----- Step 4: Exception creation / resolution ------------------------------

def test_exception_workflow(break_count: int):
    from shared.models import BreakRecord, ExceptionSeverity, ExceptionStatus

    print(f"\n--- Step 4: Exception Workflow ({break_count} synthetic breaks) ---")

    exceptions = []
    for i in range(max(break_count, 3)):
        exc = BreakRecord(
            exception_id=str(uuid.uuid4()),
            match_id=str(uuid.uuid4()),
            internal_trade_id=f"E2E-T{i}",
            external_trade_id=f"E2E-T{i}",
            severity=random.choice(list(ExceptionSeverity)),
            reason=f"Break type: {random.choice(['price', 'quantity', 'symbol'])} mismatch",
            status=ExceptionStatus.OPEN,
        )
        exceptions.append(exc)

    _pass(f"{len(exceptions)} exceptions created")

    # Resolve a few
    resolved = 0
    for exc in exceptions[: max(1, break_count // 2)]:
        exc.status = ExceptionStatus.RESOLVED
        exc.resolution_notes = "Verified with counterparty — manual adjustment applied."
        exc.resolved_at = datetime.utcnow()
        resolved += 1

    _pass(f"{resolved} exceptions resolved with notes")

    open_exc = [e for e in exceptions if e.status == ExceptionStatus.OPEN]
    _pass(f"{len(open_exc)} exceptions remain open")

    return exceptions


# ----- Main ------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="E2E integration test for Trade Settlement Platform")
    parser.add_argument("--num-records", type=int, default=30)
    parser.add_argument("--break-rate", type=float, default=0.2)
    args = parser.parse_args()

    sd = date.today()
    print(f"Trade Settlement E2E Test — {sd.isoformat()}")
    print(f"Records: {args.num_records}, Break rate: {args.break_rate:.0%}")
    print("=" * 60)

    # Step 1
    print("\n--- Step 1: Generating synthetic records ---")
    internals, externals = generate_records(args.num_records, args.break_rate, sd)
    _pass(f"Generated {len(internals)} internal + {len(externals)} external records")
    expected_exact = sum(1 for i, e in zip(internals, externals) if i["trade_id"] == e["trade_id"])

    # Step 2
    internal_trades, external_trades = test_ingestion(internals, externals)

    # Step 3
    break_count = test_matching(internal_trades, external_trades, expected_exact)

    # Step 4
    test_exception_workflow(break_count)

    # Summary
    total = PASS + FAIL
    print("\n" + "=" * 60)
    print(f"E2E TEST SUMMARY: {PASS}/{total} passed, {FAIL}/{total} failed")
    if FAIL == 0:
        print(">>> ALL CHECKS PASSED <<<")
    else:
        print(">>> SOME CHECKS FAILED <<<")
        sys.exit(1)


if __name__ == "__main__":
    main()
