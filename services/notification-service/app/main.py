import asyncio
import json
import logging
import signal

import httpx
from shared.kafka_utils import create_consumer

from app.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

running = True


def handle_shutdown(sig, frame):
    global running
    running = False
    logger.info("Shutdown signal received, stopping notification service...")


async def send_slack_alert(message: str):
    if not settings.slack_webhook_url:
        logger.debug("No Slack webhook configured, skipping alert")
        return
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.slack_webhook_url,
                json={"text": message},
                timeout=10,
            )
            resp.raise_for_status()
            logger.info(f"Slack alert sent: {message[:100]}")
    except Exception as e:
        logger.error(f"Failed to send Slack alert: {e}")


async def send_email_alert(subject: str, body: str):
    if not all([settings.smtp_host, settings.smtp_user, settings.smtp_password, settings.alert_email]):
        logger.debug("SMTP not fully configured, skipping email alert")
        return
    logger.info(f"Email alert would be sent: subject={subject}, to={settings.alert_email}")


def _determine_severity(exception: dict) -> str:
    return exception.get("severity", "medium")


def _format_alert_message(exception: dict) -> str:
    trade_id = exception.get("internal_trade_id") or exception.get("external_trade_id") or "unknown"
    reason = exception.get("reason", "no reason")
    severity = _determine_severity(exception)
    match_type = exception.get("match_type", "unknown")
    return (
        f"[{severity.upper()}] Trade Break Detected\n"
        f"Trade: {trade_id}\n"
        f"Reason: {reason}\n"
        f"Match Type: {match_type}"
    )


async def consume_exceptions():
    consumer = await create_consumer(
        settings.kafka_topic_exceptions,
        settings.consumer_group,
        settings.kafka_bootstrap_servers,
    )
    logger.info(f"Notification service consuming from {settings.kafka_topic_exceptions}")

    try:
        async for msg in consumer:
            if not running:
                break
            try:
                exception = msg.value
                severity = _determine_severity(exception)

                if severity in ("high", "critical"):
                    message = _format_alert_message(exception)
                    await asyncio.gather(
                        send_slack_alert(message),
                        send_email_alert(f"Trade Break [{severity}]", message),
                    )
                await consumer.commit()
            except Exception as e:
                logger.error(f"Error processing exception notification: {e}")
                await consumer.commit()
    finally:
        await consumer.stop()


async def main():
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info("Notification Service starting...")
    await consume_exceptions()


if __name__ == "__main__":
    asyncio.run(main())
