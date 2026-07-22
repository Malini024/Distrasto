import json
import logging
from typing import Optional

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from shared.auth import AuthError, verify_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/rules", tags=["Rules"])

_pool: Optional[asyncpg.Pool] = None


def init_pool(pool: asyncpg.Pool):
    global _pool
    _pool = pool


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    token = auth_header.replace("Bearer ", "")
    try:
        return verify_token(token)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


class MatchingRuleRequest(BaseModel):
    counterparty: Optional[str] = None
    source: Optional[str] = Field(None, pattern="^(internal|custodian|counterparty)?$")
    match_key: str = "trade_id"
    fallback_keys: list[str] = ["symbol", "quantity", "price", "settlement_date"]
    price_tolerance_pct: float = 0.01
    quantity_tolerance: int = 0
    date_tolerance_days: int = 0
    enabled: bool = True


class MatchingRuleResponse(MatchingRuleRequest):
    rule_id: str
    created_at: str
    updated_at: str


@router.post("", response_model=MatchingRuleResponse)
async def create_rule(rule: MatchingRuleRequest, user: dict = Depends(get_current_user)):
    role = user.get("role", "")
    if role != "ops_admin":
        raise HTTPException(status_code=403, detail="Only admins can modify matching rules")

    if _pool is None:
        raise HTTPException(status_code=503, detail="Database not available")

    async with _pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO matching_rules (counterparty, source, match_key, fallback_keys,
                                        price_tolerance_pct, quantity_tolerance,
                                        date_tolerance_days, enabled)
            VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, $8)
            RETURNING rule_id, created_at, updated_at
            """,
            rule.counterparty,
            rule.source,
            rule.match_key,
            json.dumps(rule.fallback_keys),
            rule.price_tolerance_pct,
            rule.quantity_tolerance,
            rule.date_tolerance_days,
            rule.enabled,
        )

    return MatchingRuleResponse(
        rule_id=str(row["rule_id"]),
        counterparty=rule.counterparty,
        source=rule.source,
        match_key=rule.match_key,
        fallback_keys=rule.fallback_keys,
        price_tolerance_pct=rule.price_tolerance_pct,
        quantity_tolerance=rule.quantity_tolerance,
        date_tolerance_days=rule.date_tolerance_days,
        enabled=rule.enabled,
        created_at=row["created_at"].isoformat(),
        updated_at=row["updated_at"].isoformat(),
    )


@router.get("", response_model=list[MatchingRuleResponse])
async def list_rules(user: dict = Depends(get_current_user)):
    if _pool is None:
        raise HTTPException(status_code=503, detail="Database not available")

    async with _pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM matching_rules ORDER BY created_at DESC")
    return [
        MatchingRuleResponse(
            rule_id=str(r["rule_id"]),
            counterparty=r["counterparty"],
            source=r["source"],
            match_key=r["match_key"],
            fallback_keys=r["fallback_keys"],
            price_tolerance_pct=float(r["price_tolerance_pct"]),
            quantity_tolerance=r["quantity_tolerance"],
            date_tolerance_days=r["date_tolerance_days"],
            enabled=r["enabled"],
            created_at=r["created_at"].isoformat(),
            updated_at=r["updated_at"].isoformat(),
        )
        for r in rows
    ]
