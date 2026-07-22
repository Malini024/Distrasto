import os
from dataclasses import dataclass


@dataclass
class Settings:
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    cache_ttl_seconds: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production")


settings = Settings()
