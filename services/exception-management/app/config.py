import os
from dataclasses import dataclass


@dataclass
class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    kafka_topic_exceptions: str = os.getenv("KAFKA_TOPIC_EXCEPTIONS", "trades.exceptions")
    consumer_group: str = os.getenv("CONSUMER_GROUP", "exception-management")
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db",
    )
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production")


settings = Settings()
