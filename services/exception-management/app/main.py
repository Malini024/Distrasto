import logging
import uuid
from contextlib import asynccontextmanager

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from shared.auth import AuthError, verify_token

from app.config import settings
from app.schemas import ExceptionListResponse, ExceptionResponse, ExceptionUpdateRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

pool = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    dsn = settings.postgres_dsn.replace("+asyncpg", "")
    pool = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=10)
    logger.info("Exception Management Service starting")
    yield
    await pool.close()
    logger.info("Exception Management Service shutting down")


app = FastAPI(title="Trade Settlement - Exception Management", version="0.1.0", lifespan=lifespan)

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


@app.get("/v1/exceptions", response_model=ExceptionListResponse)
async def list_exceptions(
    status: str = Query("open", pattern="^(open|assigned|resolved|escalated|all)$"),
    severity: str = Query(None, pattern="^(low|medium|high|critical)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    async with pool.acquire() as conn:
        where_clauses = []
        params = []
        param_idx = 1

        if status != "all":
            where_clauses.append(f"status = ${param_idx}")
            params.append(status)
            param_idx += 1

        if severity:
            where_clauses.append(f"severity = ${param_idx}")
            params.append(severity)
            param_idx += 1

        where = " AND ".join(where_clauses) if where_clauses else "TRUE"
        offset = (page - 1) * page_size

        count_row = await conn.fetchrow(f"SELECT COUNT(*) FROM exceptions WHERE {where}", *params)
        total = count_row["count"]

        rows = await conn.fetch(
            f"""
            SELECT exception_id, match_id, internal_trade_id, external_trade_id,
                   severity, reason, status, assigned_to, resolution_notes,
                   created_at, resolved_at
            FROM exceptions
            WHERE {where}
            ORDER BY created_at DESC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
            """,
            *params, page_size, offset,
        )

        items = [
            ExceptionResponse(
                exception_id=str(r["exception_id"]),
                match_id=str(r["match_id"]) if r["match_id"] else None,
                internal_trade_id=str(r["internal_trade_id"]) if r["internal_trade_id"] else None,
                external_trade_id=str(r["external_trade_id"]) if r["external_trade_id"] else None,
                severity=r["severity"],
                reason=r["reason"],
                status=r["status"],
                assigned_to=r["assigned_to"],
                resolution_notes=r["resolution_notes"],
                created_at=r["created_at"],
                resolved_at=r["resolved_at"],
            )
            for r in rows
        ]

    return ExceptionListResponse(items=items, total=total, page=page, page_size=page_size)


@app.patch("/v1/exceptions/{exception_id}", response_model=ExceptionResponse)
async def update_exception(
    exception_id: str,
    update: ExceptionUpdateRequest,
    user: dict = Depends(get_current_user),
):
    async with pool.acquire() as conn:
        existing = await conn.fetchrow(
            "SELECT * FROM exceptions WHERE exception_id = $1", exception_id
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Exception not found")

        set_clauses = []
        params = []
        param_idx = 2

        if update.status:
            set_clauses.append(f"status = ${param_idx}")
            params.append(update.status)
            param_idx += 1

        if update.assigned_to:
            set_clauses.append(f"assigned_to = ${param_idx}")
            params.append(update.assigned_to)
            param_idx += 1

        if update.resolution_notes:
            set_clauses.append(f"resolution_notes = ${param_idx}")
            params.append(update.resolution_notes)
            param_idx += 1

        if update.status == "resolved":
            set_clauses.append("resolved_at = NOW()")

        if not set_clauses:
            raise HTTPException(status_code=400, detail="No fields to update")

        set_str = ", ".join(set_clauses)
        params.append(exception_id)

        await conn.execute(
            f"UPDATE exceptions SET {set_str} WHERE exception_id = ${param_idx}",
            *params,
        )

        row = await conn.fetchrow("SELECT * FROM exceptions WHERE exception_id = $1", exception_id)

    return ExceptionResponse(
        exception_id=str(row["exception_id"]),
        match_id=str(row["match_id"]) if row["match_id"] else None,
        internal_trade_id=str(row["internal_trade_id"]) if row["internal_trade_id"] else None,
        external_trade_id=str(row["external_trade_id"]) if row["external_trade_id"] else None,
        severity=row["severity"],
        reason=row["reason"],
        status=row["status"],
        assigned_to=row["assigned_to"],
        resolution_notes=row["resolution_notes"],
        created_at=row["created_at"],
        resolved_at=row["resolved_at"],
    )
