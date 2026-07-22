import asyncio
import json
import logging
import signal

from shared.kafka_utils import create_consumer, create_producer, publish_message
from shared.models import CanonicalTrade, TradeSource

from app.config import settings
from app.matcher import TradeMatcher
from app.rules_engine import RulesEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

running = True


def handle_shutdown(sig, frame):
    global running
    running = False
    logger.info("Shutdown signal received, stopping reconciliation engine...")


def _deserialize_trade(value: dict) -> CanonicalTrade:
    from datetime import date, datetime
    from decimal import Decimal

    return CanonicalTrade(
        trade_id=value["trade_id"],
        source=TradeSource(value["source"]),
        symbol=value["symbol"],
        quantity=Decimal(value["quantity"]),
        price=Decimal(value["price"]),
        settlement_date=date.fromisoformat(value["settlement_date"]),
        trade_date=date.fromisoformat(value["trade_date"]) if value.get("trade_date") else None,
        counterparty=value.get("counterparty"),
        currency=value.get("currency", "USD"),
        fee=Decimal(value["fee"]) if value.get("fee") else None,
    )


async def reconciliation_loop(matcher: TradeMatcher, producer):
    while running:
        try:
            results = await matcher.match_pending(cutoff_seconds=settings.match_window_seconds)
            for result in results:
                await publish_message(
                    producer,
                    settings.kafka_topic_matches,
                    key=result.internal_trade_id or result.external_trade_id,
                    value={
                        "internal_trade_id": result.internal_trade_id,
                        "external_trade_id": result.external_trade_id,
                        "status": result.status.value,
                        "match_type": result.match_type,
                        "match_score": result.match_score,
                        "matched_at": result.matched_at.isoformat(),
                    },
                )

                if result.status.value in ("broken", "unmatched"):
                    await publish_message(
                        producer,
                        settings.kafka_topic_exceptions,
                        key=result.internal_trade_id or result.external_trade_id,
                        value={
                            "internal_trade_id": result.internal_trade_id,
                            "external_trade_id": result.external_trade_id,
                            "severity": "medium",
                            "reason": f"Trade {result.match_type}: score={result.match_score}",
                            "match_type": result.match_type,
                        },
                    )

            if results:
                logger.info(f"Processed {len(results)} match results")
        except Exception as e:
            logger.error(f"Reconciliation loop error: {e}")

        await asyncio.sleep(5)


async def consume_normalized_trades(matcher: TradeMatcher):
    consumer = await create_consumer(
        settings.kafka_topic_normalized,
        settings.consumer_group,
        settings.kafka_bootstrap_servers,
    )
    logger.info(f"Consuming from {settings.kafka_topic_normalized}")

    try:
        async for msg in consumer:
            if not running:
                break
            try:
                trade = _deserialize_trade(msg.value)
                await matcher.add_trade(trade)
                await consumer.commit()
            except Exception as e:
                logger.error(f"Error processing normalized trade: {e}")
                await consumer.commit()
    finally:
        await consumer.stop()


async def main():
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    rules_engine = RulesEngine()
    matcher = TradeMatcher(rules_engine)
    producer = await create_producer(settings.kafka_bootstrap_servers)

    logger.info("Reconciliation Engine starting...")

    await asyncio.gather(
        consume_normalized_trades(matcher),
        reconciliation_loop(matcher, producer),
    )


if __name__ == "__main__":
    asyncio.run(main())
