"""
Locust load testing suite for the Trade Settlement & Reconciliation Platform.

Simulates high-throughput post-trade ingestion bursts and reconciliation
summary queries.  Designed to be run against a deployed instance.

Usage:
    locust -f tests/locustfile.py --host=http://localhost:8001
"""

import random
import uuid
from datetime import date, timedelta

from locust import FastHttpUser, between, task

SYMBOLS = ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA", "JPM", "V", "WMT", "JNJ", "PG"]
SOURCES = ["internal", "custodian", "counterparty"]
TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiJsb2N1c3QiLCJyb2xlIjoib3BzX2FkbWluIiwiZXhwIjo0ODc1NDUzOTI0fQ."
    "3AqE62kIq0aGjnm3nHhCw5WHs7gAAf1MkL-B8-qMJK4"
)
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}


def _random_trade(trade_id: str, settlement_date: date) -> dict:
    return {
        "trade_id": trade_id,
        "symbol": random.choice(SYMBOLS),
        "quantity": str(random.choice([100, 200, 500, 1000, 5000])),
        "price": str(round(random.uniform(50.0, 500.0), 2)),
        "settlement_date": settlement_date.isoformat(),
        "counterparty": random.choice(["BANK_A", "BANK_B", "CUSTODIAN_X"]),
    }


class IngestionUser(FastHttpUser):
    """
    Simulates an ops engineer or custodian submitting trade batches.
    """

    wait_time = between(0.5, 2.0)
    network_timeout = 30.0

    def on_start(self):
        self.client.headers.update(HEADERS)

    @task(8)
    def ingest_batch(self):
        source = random.choice(SOURCES)
        sd = date.today() - timedelta(days=random.randint(0, 2))
        records = [_random_trade(f"LOAD-{uuid.uuid4().hex[:8]}", sd) for _ in range(random.randint(5, 50))]
        payload = {"records": records}
        with self.client.post(
            f"/v1/ingest/{source}",
            json=payload,
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            elif resp.status_code == 429:
                resp.success()
            else:
                resp.failure(f"status={resp.status_code}")

    @task(3)
    def reconciliation_summary(self):
        sd = date.today() - timedelta(days=random.randint(0, 7))
        with self.client.get(
            f"/v1/reconciliation/summary?date={sd.isoformat()}",
            name="/v1/reconciliation/summary",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"status={resp.status_code}")


class ExceptionMgmtUser(FastHttpUser):
    """
    Simulates an ops analyst reviewing and resolving exceptions.
    """

    wait_time = between(1.0, 5.0)
    network_timeout = 30.0

    def on_start(self):
        self.client.headers.update(HEADERS)

    @task(4)
    def list_open_exceptions(self):
        with self.client.get(
            "/v1/exceptions?status=open&page_size=50",
            name="/v1/exceptions",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"status={resp.status_code}")

    @task(1)
    def resolve_exception(self):
        with self.client.get(
            "/v1/exceptions?status=open&page_size=5",
            catch_response=True,
            name="/v1/exceptions (resolve-lookup)",
        ) as resp:
            if resp.status_code != 200:
                resp.failure("lookup failed")
                return
            data = resp.json()
            items = data.get("items", [])
            if not items:
                resp.success()
                return
            exc_id = items[0]["exception_id"]
            with self.client.patch(
                f"/v1/exceptions/{exc_id}",
                json={"status": "resolved", "resolution_notes": "auto-resolved via locust"},
                catch_response=True,
                name="/v1/exceptions/{id}",
            ) as patch_resp:
                if patch_resp.status_code == 200:
                    patch_resp.success()
                else:
                    patch_resp.failure(f"status={patch_resp.status_code}")


class AdminUser(FastHttpUser):
    """
    Simulates an admin configuring matching rules.
    """

    wait_time = between(3.0, 10.0)
    network_timeout = 30.0

    def on_start(self):
        self.client.headers.update(HEADERS)

    @task(2)
    def list_rules(self):
        with self.client.get("/v1/rules", catch_response=True) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"status={resp.status_code}")

    @task(2)
    def break_trend(self):
        with self.client.get(
            "/v1/reconciliation/trend?days=7",
            name="/v1/reconciliation/trend",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"status={resp.status_code}")
