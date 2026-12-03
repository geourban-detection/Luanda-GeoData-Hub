from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger("geodata.jobs")

_JOB_TABLES = {"acquisitions", "composites", "analyses"}
_ACTIVE_RQ_STATUSES = {"queued", "started", "scheduled", "deferred"}


class QueueUnavailable(RuntimeError):
    """The persisted job could not be dispatched to the configured queue."""


@lru_cache(maxsize=1)
def get_rq_queue():
    settings = get_settings()
    try:
        from redis import Redis
        from rq import Queue
    except ImportError as exc:
        raise QueueUnavailable(
            "RQ queue backend is selected but the Redis/RQ packages are unavailable"
        ) from exc

    connection = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=5,
        socket_timeout=10,
    )
    return Queue(settings.rq_queue_name, connection=connection)


def enqueue_job(job_type: str, job_id: str) -> str | None:
    if job_type not in _JOB_TABLES:
        raise ValueError(f"Unsupported job type: {job_type}")
    settings = get_settings()
    if settings.job_queue_backend == "database":
        return None

    try:
        from redis.exceptions import RedisError
        from rq import Retry
        from rq.exceptions import DuplicateJobError
    except ImportError as exc:
        raise QueueUnavailable(
            "RQ queue backend is selected but the Redis/RQ packages are unavailable"
        ) from exc

    try:
        queue = get_rq_queue()
        queue_job_id = f"geodata-{job_type}-{job_id}"
        existing = queue.fetch_job(queue_job_id)
        if existing is not None:
            status = existing.get_status(refresh=True)
            status = getattr(status, "value", status)
            if status in _ACTIVE_RQ_STATUSES:
                return queue_job_id
            existing.delete()

        try:
            queue.enqueue(
                "app.worker.process_job",
                job_type,
                job_id,
                job_id=queue_job_id,
                retry=Retry(max=2, interval=[10, 30]),
                job_timeout=settings.rq_job_timeout_seconds,
            )
        except DuplicateJobError:
            return queue_job_id
    except RedisError as exc:
        logger.error(
            "Redis dispatch failed for %s job %s (%s)",
            job_type,
            job_id,
            type(exc).__name__,
        )
        raise QueueUnavailable("Redis is unavailable; the job remains persisted") from exc
    return queue_job_id


def dispatch_pending_jobs(repository: Any) -> int:
    dispatched = 0
    for job_type, job_id in repository.list_pending_jobs():
        try:
            enqueue_job(job_type, job_id)
        except QueueUnavailable:
            continue
        dispatched += 1
    return dispatched


def check_queue_connection() -> None:
    try:
        from redis.exceptions import RedisError
    except ImportError as exc:
        raise QueueUnavailable(
            "RQ queue backend is selected but the Redis/RQ packages are unavailable"
        ) from exc
    try:
        get_rq_queue().connection.ping()
    except RedisError as exc:
        raise QueueUnavailable("Redis health check failed") from exc
