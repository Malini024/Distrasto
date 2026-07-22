import os
from dataclasses import dataclass


@dataclass
class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    kafka_topic_normalized: str = os.getenv("KAFKA_TOPIC_NORMALIZED", "trades.normalized")
    kafka_topic_matches: str = os.getenv("KAFKA_TOPIC_MATCHES", "trades.matches")
    kafka_topic_exceptions: str = os.getenv("KAFKA_TOPIC_EXCEPTIONS", "trades.exceptions")
    consumer_group: str = os.getenv("CONSUMER_GROUP", "reconciliation-engine")
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db",
    )
    match_window_seconds: int = int(os.getenv("MATCH_WINDOW_SECONDS", "300"))
    batch_size: int = int(os.getenv("BATCH_SIZE", "1000"))


settings = Settings()
