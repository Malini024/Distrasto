import asyncio
import json
import logging
import signal
import sys

from shared.kafka_utils import create_consumer, create_producer, publish_message

from app.config import settings
from app.db import get_pool, insert_raw_record, insert_trade
from app.parser import parse_trade_record

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

running = True


def handle_shutdown(sig, frame):
    global running
    running = False
    logger.info("Shutdown signal received, stopping worker...")


async def process_topic(source_label: str, input_topic: str, group_id: str, pool):
    consumer = await create_consumer(input_topic, group_id, settings.kafka_bootstrap_servers)
    producer = await create_producer(settings.kafka_bootstrap_servers)
    logger.info(f"Started consuming from {input_topic} (group={group_id})")

    try:
        async for msg in consumer:
            if not running:
                break
            try:
                record = msg.value
                batch_id = record.get("batch_id", "unknown")
                source = record.get("source", source_label)

                trade = parse_trade_record(record, source)
                if trade is None:
                    logger.warning(f"DLQ: malformed record from {input_topic}: {record}")
                    await publish_message(
                        producer,
                        settings.kafka_topic_dlq,
                        key=str(record.get("trade", {}).get("trade_id", "unknown")),
                        value={"reason": "parse_failure", "original": record, "source": input_topic},
                    )
                    await insert_raw_record(pool, batch_id, source, record, "dlq")
                else:
                    inserted = await insert_trade(pool, trade, batch_id, record.get("record_index", 0))
                    if inserted:
                        normalized = {
                            "trade_id": trade.trade_id,
                            "source": trade.source.value,
                            "symbol": trade.symbol,
                            "quantity": str(trade.quantity),
                            "price": str(trade.price),
                            "settlement_date": str(trade.settlement_date),
                            "trade_date": str(trade.trade_date) if trade.trade_date else None,
                            "counterparty": trade.counterparty,
                            "currency": trade.currency,
                            "fee": str(trade.fee) if trade.fee else None,
                        }
                        await publish_message(
                            producer,
                            settings.kafka_topic_normalized,
                            key=trade.trade_id,
                            value=normalized,
                        )
                        await insert_raw_record(pool, batch_id, source, record, "completed")
                    else:
                        logger.error(f"DB insert failed for trade {trade.trade_id}")
                        await publish_message(
                            producer,
                            settings.kafka_topic_dlq,
                            key=trade.trade_id,
                            value={"reason": "db_insert_failure", "trade": normalized},
                        )

                await consumer.commit()
            except Exception as e:
                logger.error(f"Error processing message from {input_topic}: {e}")
                await consumer.commit()
    finally:
        await consumer.stop()
        await producer.stop()


async def main():
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    pool = await get_pool()
    logger.info("Connected to PostgreSQL")

    workers = [
        process_topic("internal", settings.kafka_topic_internal, settings.consumer_group_internal, pool),
        process_topic("external", settings.kafka_topic_external, settings.consumer_group_external, pool),
    ]

    await asyncio.gather(*workers)


if __name__ == "__main__":
    asyncio.run(main())
