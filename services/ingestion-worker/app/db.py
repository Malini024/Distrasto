import asyncpg
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
async def get_pool():
    dsn = settings.postgres_dsn.replace("+asyncpg", "")
    return await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=10)


async def insert_trade(pool, trade, batch_id: str, record_index: int) -> bool:
    async with pool.acquire() as conn:
        try:
            await conn.execute(
                """
                INSERT INTO trades (source, external_trade_id, symbol, quantity, price,
                                    settlement_date, trade_date, counterparty, currency, fee)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                """,
                trade.source.value,
                trade.trade_id,
                trade.symbol,
                float(trade.quantity),
                float(trade.price),
                trade.settlement_date,
                trade.trade_date,
                trade.counterparty,
                trade.currency,
                float(trade.fee) if trade.fee else None,
            )
            return True
        except Exception as e:
            return False


async def insert_raw_record(pool, batch_id: str, source: str, payload: dict, status: str):
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO raw_records (batch_id, source, raw_payload, status)
            VALUES ($1, $2, $3::jsonb, $4)
            """,
            batch_id,
            source,
            payload,
            status,
        )
