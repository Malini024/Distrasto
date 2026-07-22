import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from shared.auth import AuthError, verify_token
from shared.kafka_utils import create_producer, publish_message

from app.config import settings
from app.schemas import ErrorResponse, IngestBatchRequest, IngestFileResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Ingestion"])


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    token = auth_header.replace("Bearer ", "")
    try:
        return verify_token(token)
    except AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@router.post(
    "/ingest/{source}",
    response_model=IngestFileResponse,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}},
    summary="Submit a batch of trade records from a given source",
)
async def ingest_batch(
    source: str,
    batch: IngestBatchRequest,
    user: dict = Depends(get_current_user),
):
    if source not in ("internal", "custodian", "counterparty"):
        raise HTTPException(status_code=400, detail=f"Invalid source: {source}")

    batch_id = str(uuid.uuid4())
    accepted = []
    rejected = []

    topic_map = {
        "internal": settings.kafka_topic_internal,
        "custodian": settings.kafka_topic_external,
        "counterparty": settings.kafka_topic_external,
    }
    target_topic = topic_map[source]

    producer = await create_producer(settings.kafka_bootstrap_servers)

    try:
        for i, record in enumerate(batch.records):
            try:
                message = {
                    "batch_id": batch_id,
                    "source": source,
                    "record_index": i,
                    "trade": record.model_dump(mode="json"),
                }
                success = await publish_message(
                    producer, target_topic, record.trade_id, message
                )
                if success:
                    accepted.append(record.trade_id)
                else:
                    rejected.append({"trade_id": record.trade_id, "error": "publish_failed"})
            except Exception as e:
                logger.error(f"Failed to publish record {record.trade_id}: {e}")
                rejected.append({"trade_id": record.trade_id, "error": str(e)})
    finally:
        await producer.stop()

    return IngestFileResponse(
        batch_id=batch_id,
        source=source,
        accepted_count=len(accepted),
        rejected_count=len(rejected),
        errors=rejected,
    )


@router.get("/ingest/batch/{batch_id}", summary="Check ingestion batch status")
async def get_batch_status(
    batch_id: str,
    user: dict = Depends(get_current_user),
):
    return {"batch_id": batch_id, "status": "processing", "message": "Batch status endpoint placeholder"}
