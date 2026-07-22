import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

import asyncpg
import redis.asyncio as redis
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from shared.auth import AuthError, verify_token

from app.config import settings
from app.schemas import BreakTrendItem, BreakTrendResponse, CounterpartySummary, DailySummaryResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

pool = None
redis_client = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool, redis_client
    dsn = settings.postgres_dsn.replace("+asyncpg", "")
    pool = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=5)
    redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    logger.info("Reporting Service starting")
    yield
    await pool.close()
    await redis_client.close()
    logger.info("Reporting Service shutting down")


app = FastAPI(title="Trade Settlement - Reporting Service", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    token = auth_header.replace("Bearer ", "")
    try:
        return verify_token(token)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": f"HTTP_{exc.status_code}",
            "message": exc.detail,
            "request_id": str(uuid.uuid4()),
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/v1/reconciliation/summary", response_model=DailySummaryResponse)
async def get_daily_summary(
    date_str: str = Query(None, alias="date"),
    user: dict = Depends(get_current_user),
):
    sd = date.fromisoformat(date_str) if date_str else date.today()
    cache_key = f"summary:{sd.isoformat()}"

    cached = await redis_client.get(cache_key)
    if cached:
        return DailySummaryResponse(**json.loads(cached))

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE m.status = 'matched') AS matched,
                COUNT(*) FILTER (WHERE m.status = 'unmatched') AS unmatched
            FROM trades t
            LEFT JOIN matches m ON m.internal_trade_id = t.trade_id
            WHERE t.settlement_date = $1
            """,
            sd,
        )

        total = row["total"] or 0
        matched = row["matched"] or 0
        unmatched = row["unmatched"] or 0
        broken = total - matched - unmatched
        match_rate = round((matched / total * 100) if total > 0 else 0.0, 2)

    result = DailySummaryResponse(
        settlement_date=sd.isoformat(),
        total_trades=total,
        matched=matched,
        broken=broken,
        unmatched=unmatched,
        match_rate_pct=match_rate,
        generated_at=datetime.utcnow(),
    )

    await redis_client.setex(cache_key, settings.cache_ttl_seconds, result.model_dump_json())
    return result


@app.get("/v1/reconciliation/trend", response_model=BreakTrendResponse)
async def get_break_trend(
    days: int = Query(30, ge=1, le=365),
    counterparty: str = Query(None),
    user: dict = Depends(get_current_user),
):
    async with pool.acquire() as conn:
        if counterparty:
            rows = await conn.fetch(
                """
                SELECT t.settlement_date AS d,
                       COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE m.status IS NULL OR m.status != 'matched') AS breaks
                FROM trades t
                LEFT JOIN matches m ON m.internal_trade_id = t.trade_id
                WHERE t.settlement_date >= CURRENT_DATE - $1::interval
                  AND t.counterparty = $2
                GROUP BY t.settlement_date
                ORDER BY t.settlement_date
                """,
                timedelta(days=days),
                counterparty,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT t.settlement_date AS d,
                       COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE m.status IS NULL OR m.status != 'matched') AS breaks
                FROM trades t
                LEFT JOIN matches m ON m.internal_trade_id = t.trade_id
                WHERE t.settlement_date >= CURRENT_DATE - $1::interval
                GROUP BY t.settlement_date
                ORDER BY t.settlement_date
                """,
                timedelta(days=days),
            )

    items = [BreakTrendItem(date=str(r["d"]), break_count=r["breaks"], total_count=r["total"]) for r in rows]
    return BreakTrendResponse(items=items, counterparty=counterparty, days=days)
