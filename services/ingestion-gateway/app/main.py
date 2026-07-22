import logging
import uuid
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes.ingest import router as ingest_router
from app.routes.rules import init_pool, router as rules_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_db_pool = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _db_pool
    logger.info("Ingestion Gateway starting up")
    dsn = settings.postgres_dsn.replace("+asyncpg", "") if hasattr(settings, 'postgres_dsn') else None
    if dsn:
        _db_pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=5)
        init_pool(_db_pool)
    yield
    if _db_pool:
        await _db_pool.close()
    logger.info("Ingestion Gateway shutting down")


app = FastAPI(
    title="Trade Settlement - Ingestion Gateway",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest_router, prefix="/v1")
app.include_router(rules_router)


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
