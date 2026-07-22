import os


class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    postgres_dsn: str = os.getenv(
        "POSTGRES_DSN",
        "postgresql+asyncpg://settlement:settlement@localhost:5432/settlement_db",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    s3_bucket_raw: str = os.getenv("S3_BUCKET_RAW", "settlement-raw-files")
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production")
    environment: str = os.getenv("ENVIRONMENT", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # Circuit breaker defaults
    circuit_breaker_failure_threshold: int = int(os.getenv("CIRCUIT_BREAKER_FAILURE_THRESHOLD", "5"))
    circuit_breaker_recovery_timeout: int = int(os.getenv("CIRCUIT_BREAKER_RECOVERY_TIMEOUT", "30"))

    # Ingestion
    max_retry_attempts: int = int(os.getenv("MAX_RETRY_ATTEMPTS", "3"))
    batch_size: int = int(os.getenv("BATCH_SIZE", "1000"))

    # Notification
    slack_webhook_url: Optional[str] = os.getenv("SLACK_WEBHOOK_URL")
    smtp_host: Optional[str] = os.getenv("SMTP_HOST")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: Optional[str] = os.getenv("SMTP_USER")
    smtp_password: Optional[str] = os.getenv("SMTP_PASSWORD")


settings = Settings()
