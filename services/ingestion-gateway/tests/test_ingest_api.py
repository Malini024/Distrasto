import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from shared.auth import create_access_token


@pytest.fixture
def auth_token():
    return create_access_token("testuser", "ops_admin")


@pytest.fixture
def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture(autouse=True)
def mock_kafka():
    mock_producer = AsyncMock()
    mock_producer.send.return_value = None
    mock_producer.stop = AsyncMock()

    with patch("app.routes.ingest.create_producer", AsyncMock(return_value=mock_producer)):
        yield


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ingest_batch_success(auth_headers):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "records": [
                {
                    "trade_id": "TRADE001",
                    "symbol": "AAPL",
                    "quantity": "100",
                    "price": "150.50",
                    "settlement_date": "2025-06-15",
                }
            ],
        }
        resp = await client.post("/v1/ingest/internal", json=payload, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["accepted_count"] == 1
    assert data["rejected_count"] == 0


@pytest.mark.asyncio
async def test_ingest_batch_invalid_source(auth_headers):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "records": [
                {
                    "trade_id": "T1",
                    "symbol": "AAPL",
                    "quantity": "100",
                    "price": "150.50",
                    "settlement_date": "2025-06-15",
                }
            ],
        }
        resp = await client.post("/v1/ingest/invalid_source", json=payload, headers=auth_headers)
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_ingest_batch_requires_auth():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "records": [
                {
                    "trade_id": "T1",
                    "symbol": "AAPL",
                    "quantity": "100",
                    "price": "150.50",
                    "settlement_date": "2025-06-15",
                }
            ],
        }
        resp = await client.post("/v1/ingest/internal", json=payload)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_ingest_batch_validation_error(auth_headers):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "records": [
                {
                    "trade_id": "",
                    "symbol": "AAPL",
                    "quantity": "-1",
                    "price": "0",
                    "settlement_date": "invalid-date",
                }
            ],
        }
        resp = await client.post("/v1/ingest/internal", json=payload, headers=auth_headers)
    assert resp.status_code == 422
