import os
from dataclasses import dataclass


@dataclass
class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    kafka_topic_internal: str = os.getenv("KAFKA_TOPIC_INTERNAL", "trades.internal")
    kafka_topic_external: str = os.getenv("KAFKA_TOPIC_EXTERNAL", "trades.external")
    kafka_topic_normalized: str = os.getenv("KAFKA_TOPIC_NORMALIZED", "trades.normalized")
    kafka_topic_dlq: str = os.getenv("KAFKA_TOPIC_DLQ", "trades.dlq")
    consumer_group_internal: str = os.getenv("CONSUMER_GROUP_INTERNAL", "ingestion-worker-internal")
    consumer_group_external: str = os.getenv("CONSUMER_GROUP_EXTERNAL", "ingestion-worker-external")
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db",
    )
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))
    batch_size: int = int(os.getenv("BATCH_SIZE", "500"))


settings = Settings()
