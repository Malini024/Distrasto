import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    kafka_topic_internal: str = os.getenv("KAFKA_TOPIC_INTERNAL", "trades.internal")
    kafka_topic_external: str = os.getenv("KAFKA_TOPIC_EXTERNAL", "trades.external")
    kafka_topic_dlq: str = os.getenv("KAFKA_TOPIC_DLQ", "trades.dlq")
    max_batch_size: int = int(os.getenv("MAX_BATCH_SIZE", "5000"))
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production")
    postgres_dsn: Optional[str] = os.getenv("POSTGRES_DSN")


settings = Settings()
