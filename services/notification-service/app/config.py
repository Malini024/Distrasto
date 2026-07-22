import os
from dataclasses import dataclass


@dataclass
class Settings:
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    kafka_topic_exceptions: str = os.getenv("KAFKA_TOPIC_EXCEPTIONS", "trades.exceptions")
    kafka_topic_matches: str = os.getenv("KAFKA_TOPIC_MATCHES", "trades.matches")
    consumer_group: str = os.getenv("CONSUMER_GROUP", "notification-service")
    slack_webhook_url: Optional[str] = os.getenv("SLACK_WEBHOOK_URL")
    smtp_host: Optional[str] = os.getenv("SMTP_HOST")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: Optional[str] = os.getenv("SMTP_USER")
    smtp_password: Optional[str] = os.getenv("SMTP_PASSWORD")
    alert_email: Optional[str] = os.getenv("ALERT_EMAIL")


settings = Settings()
