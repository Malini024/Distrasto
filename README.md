# Trade Settlement & Reconciliation Platform

**Fault-tolerant, event-driven microservice platform that ingests trade records from multiple sources, detects settlement mismatches in near-real-time, and automates exception resolution.**

When trades settle, records from internal books, custodians, and counterparties must agree on quantity, price, and settlement date. Manual reconciliation is slow and error-prone; undetected mismatches ("breaks") create financial and regulatory risk. This system ingests records from disparate feeds, compares them under configurable matching rules, and surfaces exceptions for human review only when necessary.

---

## Key Architectural Features

| Feature | Implementation |
|---|---|
| **Event-Driven Decoupling** | Apache Kafka decouples ingestion workers from the reconciliation engine. Trade records flow through independent topics (`trades.internal`, `trades.external`, `trades.normalized`, `trades.matches`, `trades.exceptions`), allowing each component to scale and fail independently. |
| **Pluggable Rules Engine** | Strategy-pattern matcher with configurable matching keys, price/quantity tolerance thresholds, and date-window fallbacks. Rules are stored in PostgreSQL and served via REST API to ops admins without redeployment. |
| **Dead-Letter Queue Pattern** | Malformed or late-arriving records are routed to `trades.dlq` for manual inspection rather than blocking the ingestion pipeline. |
| **Idempotent Ingestion** | Batch-level idempotency keys prevent duplicate processing on retry. Workers retry transient failures with exponential backoff before routing to DLQ. |
| **Partitioned Persistence** | PostgreSQL `trades` and `matches` tables are range-partitioned by `settlement_date` (quarterly partitions). Composite indexes on `(settlement_date, symbol, counterparty)` accelerate reconciliation queries. |
| **Redis Caching** | Daily reconciliation summaries are cached in Redis (configurable TTL) to absorb dashboard read traffic without hitting PostgreSQL. |
| **JWT + RBAC** | Role-based access control distinguishes `ops_analyst` (read exceptions, resolve) from `ops_admin` (manage matching rules). All endpoints require Bearer JWT authentication. |
| **Circuit Breaker Pattern** | Configurable failure threshold and recovery timeout for downstream custodian API calls (defined in shared config, ready for integration). |
| **Async Notifications** | High-severity breaks automatically trigger Slack webhooks and email alerts via the notification service consumer. |

---

## Technology Stack

| Category | Technology |
|---|---|
| **Language** | Python 3.11+ |
| **API Framework** | FastAPI, Uvicorn |
| **Database** | PostgreSQL 15 (partitioned tables) |
| **Cache** | Redis 7 |
| **Event Streaming** | Apache Kafka 3.5+ (via aiokafka) |
| **Auth** | JWT (PyJWT), HS256 |
| **Containers** | Docker, Docker Compose |
| **Orchestration** | Kubernetes (manifests provided) |
| **Testing** | pytest, pytest-asyncio, httpx, Locust |
| **Monitoring** | Prometheus, Grafana |
| **CI/CD** | GitHub Actions (Makefile targets) |

---

## Project Structure

```
trade-settlement-platform/
├── docker-compose.yml             # Full-stack orchestration (8 services)
├── Makefile                       # setup / test / build / up / down / seed / clean
├── pyproject.toml                 # pytest & coverage config
├── conftest.py                    # Root test path setup
├── .gitignore
│
├── shared/                        # Shared library (pip-installable)
│   ├── auth.py                    # JWT create/verify, RBAC decorators
│   ├── kafka_utils.py             # Async producer/consumer helpers
│   ├── models.py                  # CanonicalTrade, MatchResult, BreakRecord, MatchingRule
│   └── config.py                  # Root Settings dataclass
│
├── schema/
│   └── init.sql                   # Full DDL: enums, partitioned tables, indexes
│
├── services/
│   ├── ingestion-gateway/         # REST API — port 8001
│   │   └── app/routes/
│   │       ├── ingest.py          # POST /v1/ingest/{source}
│   │       └── rules.py           # POST/GET /v1/rules (admin)
│   │
│   ├── ingestion-worker/          # Kafka consumer — parser + DB writer + DLQ
│   │   └── app/
│   │       ├── parser.py          # CSV/FIX/ISO20022 → CanonicalTrade
│   │       ├── db.py              # Retryable asyncpg inserts
│   │       └── main.py            # Dual consumer loop (internal + external)
│   │
│   ├── reconciliation-engine/     # Kafka consumer — matcher + rules engine
│   │   └── app/
│   │       ├── rules_engine.py    # Pluggable matching strategies
│   │       ├── matcher.py         # Hash O(1) lookup + tolerance fallback
│   │       └── main.py            # Consumer + periodic batch match loop
│   │
│   ├── exception-management/      # REST API — port 8002
│   │   └── app/main.py            # GET/PATCH /v1/exceptions
│   │
│   ├── reporting-service/         # REST API + Redis — port 8003
│   │   └── app/main.py            # GET /v1/reconciliation/summary, /trend
│   │
│   └── notification-service/      # Kafka consumer — alerts
│       └── app/main.py            # Slack/email on high-severity breaks
│
├── tests/
│   └── locustfile.py              # Load-test user classes (3 profiles)
│
├── scripts/
│   ├── seed_data.py               # Synthetic trade feed generator
│   ├── run_e2e.py                 # Full pipeline integration test
│   └── breaks_cli.py              # Ops CLI: list/assign/resolve breaks
│
└── infrastructure/
    ├── k8s/                       # Kubernetes manifests + kustomization
    └── monitoring/                # Prometheus config + Grafana dashboard
```

---

## Prerequisites

- Python 3.11+
- Docker Desktop 4.x
- (Optional) Kubernetes cluster (Minikube, kind, or EKS) for K8s deployment
- (Optional) Locust 2.x for load testing

---

## Local Environment Setup

```bash
# 1. Create virtual environment & install dependencies
python -m venv .venv
.venv\Scripts\activate     # Windows
# source .venv/bin/activate  # macOS/Linux

pip install -r shared\requirements.txt
pip install pytest pytest-asyncio httpx

# 2. Verify tests pass
pytest services/ingestion-gateway/tests/ -v
pytest services/ingestion-worker/tests/test_parser.py -v
pytest services/reconciliation-engine/tests/test_rules_engine.py -v
```

---

## Running Tests & Integration Scripts

```bash
# Unit tests (run each suite separately — Python 3.14 namespace handling)
pytest services/ingestion-gateway/tests/ -v
pytest services/ingestion-worker/tests/test_parser.py -v
pytest services/reconciliation-engine/tests/test_rules_engine.py -v

# E2E integration test (no external deps required)
python scripts/run_e2e.py --num-records 50 --break-rate 0.25

# Break management CLI (standalone simulated mode)
python scripts/breaks_cli.py list --severity HIGH
python scripts/breaks_cli.py assign <exception-id> <engineer>
python scripts/breaks_cli.py resolve <exception-id> "Reviewed and corrected."

# Synthetic data generator
python scripts/seed_data.py --num-records 1000 --break-rate 0.05 --output test_data.json

# Load testing (requires Locust)
pip install locust
locust -f tests/locustfile.py --host=http://localhost:8001
```

---

## Docker Deployment

```bash
# Build and start all services
docker-compose up --build -d

# Verify health
curl http://localhost:8001/health      # ingestion-gateway
curl http://localhost:8002/health      # exception-management
curl http://localhost:8003/health      # reporting-service

# View logs
docker-compose logs -f ingestion-worker
docker-compose logs -f reconciliation-engine

# Stop everything
docker-compose down -v
```

### What docker-compose starts

| Service | Port | Base Image | Depends On |
|---|---|---|---|
| `postgres` | 5432 | postgres:15-alpine | — |
| `redis` | 6379 | redis:7-alpine | — |
| `zookeeper` | 2181 | cp-zookeeper:7.5.0 | — |
| `kafka` | 9092 | cp-kafka:7.5.0 | zookeeper |
| `ingestion-gateway` | 8001 | python:3.11-slim | kafka |
| `ingestion-worker` | — | python:3.11-slim | kafka, postgres |
| `reconciliation-engine` | — | python:3.11-slim | kafka, postgres |
| `exception-management` | 8002 | python:3.11-slim | kafka, postgres |
| `reporting-service` | 8003 | python:3.11-slim | postgres, redis |
| `notification-service` | — | python:3.11-slim | kafka |

---

## API Reference

### Ingestion Gateway — `http://localhost:8001`

All endpoints require `Authorization: Bearer <jwt>` header.

```bash
# Generate a test token (role: ops_admin)
python -c "from shared.auth import create_access_token; print(create_access_token('admin', 'ops_admin'))"
```

#### `POST /v1/ingest/{source}` — Submit a batch of trade records

**Path parameter:** `source` ∈ `{internal, custodian, counterparty}`

**Request body:**
```json
{
  "records": [
    {
      "trade_id": "TRADE-001",
      "symbol": "AAPL",
      "quantity": "100",
      "price": "150.50",
      "settlement_date": "2025-06-15",
      "trade_date": "2025-06-13",
      "counterparty": "BANK_A",
      "currency": "USD",
      "fee": "0.50"
    }
  ]
}
```

**Response `200`:** Partial-success envelope
```json
{
  "batch_id": "uuid",
  "source": "internal",
  "accepted_count": 1,
  "rejected_count": 0,
  "errors": []
}
```

#### `GET /v1/ingest/batch/{batch_id}` — Check batch status (placeholder)

#### `POST /v1/rules` — Create a matching rule (ops_admin only)

```json
{
  "counterparty": "BANK_A",
  "match_key": "trade_id",
  "price_tolerance_pct": 0.5,
  "quantity_tolerance": 0,
  "date_tolerance_days": 1,
  "enabled": true
}
```

#### `GET /v1/rules` — List all matching rules

---

### Exception Management — `http://localhost:8002`

#### `GET /v1/exceptions` — List exceptions

| Query Parameter | Type | Default | Values |
|---|---|---|---|
| `status` | string | `open` | `open`, `assigned`, `resolved`, `escalated`, `all` |
| `severity` | string | — | `low`, `medium`, `high`, `critical` |
| `page` | int | 1 | ≥1 |
| `page_size` | int | 20 | 1–100 |

**Response:**
```json
{
  "items": [
    {
      "exception_id": "uuid",
      "match_id": "uuid",
      "internal_trade_id": "uuid",
      "external_trade_id": "uuid",
      "severity": "high",
      "reason": "Price mismatch outside tolerance",
      "status": "open",
      "assigned_to": null,
      "resolution_notes": null,
      "created_at": "2025-06-15T10:30:00Z",
      "resolved_at": null
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

#### `PATCH /v1/exceptions/{exception_id}` — Update exception

```json
{
  "status": "assigned",
  "assigned_to": "ops- engineer-1",
  "resolution_notes": "Investigating price discrepancy with counterparty"
}
```

---

### Reporting Service — `http://localhost:8003`

#### `GET /v1/reconciliation/summary?date=2025-06-15`

```json
{
  "settlement_date": "2025-06-15",
  "total_trades": 1500,
  "matched": 1420,
  "broken": 60,
  "unmatched": 20,
  "match_rate_pct": 94.67,
  "generated_at": "2025-06-15T23:59:00Z"
}
```

Results are cached in Redis for 300 seconds (configurable via `CACHE_TTL_SECONDS`).

#### `GET /v1/reconciliation/trend?days=30&counterparty=BANK_A`

```json
{
  "items": [
    { "date": "2025-05-16", "break_count": 3, "total_count": 50 },
    { "date": "2025-05-17", "break_count": 1, "total_count": 48 }
  ],
  "counterparty": "BANK_A",
  "days": 30
}
```

---

## Data Flow

```
                    ┌──────────────────────┐
                    │   POST /v1/ingest     │
                    │   (REST + JWT Auth)   │
                    └──────────┬───────────┘
                               │
                    ┌──────────▼───────────┐
                    │  Ingestion Gateway   │
                    │  (FastAPI, port 8001)│
                    └──────────┬───────────┘
                               │ Kafka publish
              ┌────────────────┼────────────────┐
              │                │                │
     trades.internal    trades.external    trades.dlq
              │                │                │
     ┌────────▼────────┐ ┌────▼────────┐        │
     │ Ingestion Worker│ │ Ingestion   │        │
     │ (internal feed) │ │ Worker (ext)│        │
     └────────┬────────┘ └────┬────────┘        │
              │ parse & DB    │ parse & DB      │
              └────────┬──────┘                 │
                       │                        │
              trades.normalized (Kafka topic)    │
                       │                        │
              ┌────────▼────────┐               │
              │ Reconciliation │               │
              │ Engine         │               │
              │ (RulesEngine + │               │
              │  TradeMatcher) │               │
              └───┬────────┬───┘               │
                  │        │                   │
          trades.matches  trades.exceptions    │
                  │        │                   │
          ┌───────▼──┐ ┌──▼──────────┐         │
          │ Reporting│ │ Exception   │         │
          │ Service  │ │ Management  │         │
          │ (Redis   │ │ (REST API)  │         │
          │  cache)  │ │             │         │
          └──────────┘ └──┬──────────┘         │
                          │ severity=high      │
                          │ or critical        │
                    ┌─────▼──────┐             │
                    │ Notification│            │
                    │ Service    │             │
                    │ (Slack/    │             │
                    │  Email)    │             │
                    └────────────┘             │
                                               │
                    ┌──────────────────────────┘
                    │
              trades.dlq (manual inspection)
```

---

## Error Envelope

All API errors follow a consistent format:

```json
{
  "error_code": "HTTP_400",
  "message": "Invalid source: invalid_source",
  "request_id": "a1b2c3d4-...",
  "details": null
}
```

| Status | Typical Cause |
|---|---|
| `400` | Invalid path parameter or batch validation |
| `401` | Missing or expired JWT |
| `403` | Insufficient role permissions |
| `404` | Resource not found |
| `422` | Request body schema validation failure (Pydantic) |
| `503` | Downstream dependency unavailable |

---

## Database Schema

### Partitioned Tables

```sql
CREATE TABLE trades (
    trade_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source trade_source NOT NULL,
    external_trade_id VARCHAR(128) NOT NULL,
    symbol VARCHAR(32) NOT NULL,
    quantity NUMERIC(20,6) NOT NULL,
    price NUMERIC(20,6) NOT NULL,
    settlement_date DATE NOT NULL,
    ...
) PARTITION BY RANGE (settlement_date);

-- Quarterly partitions: trades_2025_q1, trades_2025_q2, ...
```

### Key Indexes

| Index | Columns | Purpose |
|---|---|---|
| `idx_trades_settlement_symbol_counterparty` | `(settlement_date, symbol, counterparty)` | Reconciliation queries |
| `idx_matches_status` | `(status)` | Open match filtering |
| `idx_exceptions_severity` | `(severity)` | Severity-based triage |
| `idx_exceptions_assigned_to` | `(assigned_to)` | Queue assignment |

---

## Monitoring

Prometheus scrape targets are configured in `infrastructure/monitoring/prometheus.yml`:

| Target | Port |
|---|---|
| Ingestion Gateway | 8001 |
| Exception Management | 8002 |
| Reporting Service | 8003 |
| Kafka | 9092 |
| PostgreSQL Exporter | 9187 |

The Grafana dashboard (`reconciliation-overview.json`) includes panels for:
- **Match Rate (%)** — `sum(rate(match_count_total{status="matched"}[5m])) / sum(rate(match_count_total[5m])) * 100`
- **Break Volume by Severity** — `sum by (severity) (break_count_total)`
- **Ingestion Lag (seconds)** — `ingestion_lag_seconds`

---

## Kubernetes Deployment

```bash
kubectl apply -k infrastructure/k8s/
```

This deploys all 8 services with:
- **Horizontal autoscaling** for ingestion workers (3 replicas) and reconciliation engine (2 replicas)
- **Resource limits** — reconciliation engine gets 2 CPU / 2 GiB for high-volume settlement dates
- **Secrets** managed via `kustomization.yaml` secretGenerator
- **Readiness probes** on all HTTP services, exec probes on workers
- **50Gi persistent volume** for PostgreSQL via StatefulSet

---

## Load Testing

```bash
locust -f tests/locustfile.py --host=http://localhost:8001
```

The Locust suite simulates three user profiles:

| User Class | Tasks | Think Time |
|---|---|---|
| `IngestionUser` | Batch ingest (weight 8), summary query (weight 3) | 0.5–2s |
| `ExceptionMgmtUser` | List exceptions (weight 4), resolve exception (weight 1) | 1–5s |
| `AdminUser` | List rules (weight 2), break trend (weight 2) | 3–10s |

---

## Environment Variables

Key configuration variables (see `shared/config.py` and individual service configs for full list):

| Variable | Default | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka broker address |
| `POSTGRES_DSN` | `postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db` | PostgreSQL connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `JWT_SECRET` | `change-me-in-production` | HMAC key for JWT signing |
| `SLACK_WEBHOOK_URL` | — | Slack incoming webhook for alerts |
| `SMTP_HOST` | — | SMTP server for email alerts |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | `5` | Failures before circuit opens |
| `CIRCUIT_BREAKER_RECOVERY_TIMEOUT` | `30` | Seconds before half-open retry |
| `MATCH_WINDOW_SECONDS` | `300` | Seconds before pending trades are matched |
| `CACHE_TTL_SECONDS` | `300` | Redis cache TTL for summaries |
