from fastapi import HTTPException

from app.jobs.queue import QueueUnavailable, enqueue_job


def dispatch_persisted_job(job_type: str, job_id: str) -> None:
    try:
        enqueue_job(job_type, job_id)
    except QueueUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "message": (
                    "Job is persisted but Redis dispatch failed; "
                    "check Redis and retry dispatch from the worker."
                ),
                "job_id": job_id,
            },
        ) from exc
