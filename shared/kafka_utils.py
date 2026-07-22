import json
import logging
from typing import Callable, Optional

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

logger = logging.getLogger(__name__)

# aiokafka v0.14 removed retries / enable_idempotence / acks parameters from constructor.
# They are set via the config dict or via producer-specific config.
PRODUCER_CONFIG = {
    "bootstrap_servers": "localhost:9092",
    "value_serializer": lambda v: json.dumps(v, default=str).encode(),
    "enable_idempotence": False,
    "acks": "all",
    "max_request_size": 10485760,
}


async def create_producer(bootstrap_servers: str = "localhost:9092") -> AIOKafkaProducer:
    cfg = dict(PRODUCER_CONFIG)
    cfg["bootstrap_servers"] = bootstrap_servers
    producer = AIOKafkaProducer(**cfg)
    await producer.start()
    return producer


async def create_consumer(
    topic: str,
    group_id: str,
    bootstrap_servers: str = "localhost:9092",
    value_deserializer: Optional[Callable] = None,
) -> AIOKafkaConsumer:
    if value_deserializer is None:
        value_deserializer = lambda v: json.loads(v.decode())

    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        value_deserializer=value_deserializer,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        max_poll_records=500,
    )
    await consumer.start()
    return consumer


async def publish_message(
    producer: AIOKafkaProducer,
    topic: str,
    key: str,
    value: dict,
) -> bool:
    try:
        await producer.send(topic=topic, key=key.encode(), value=value)
        return True
    except Exception as e:
        logger.error(f"Failed to publish message to {topic}: {e}")
        return False
