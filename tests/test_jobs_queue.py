from __future__ import annotations

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import job_dispatch
from app.core.config import get_settings
from app.jobs import queue as job_queue


class FakeJob:
    def __init__(self, status: str):
        self.status = status
        self.deleted = False

    def get_status(self, refresh: bool = False) -> str:
        return self.status

    def delete(self) -> None:
        self.deleted = True


class FakeQueue:
    def __init__(self, existing: FakeJob | None = None):
        self.existing = existing
        self.enqueued: list[tuple[str, tuple, dict]] = []

    def fetch_job(self, job_id: str) -> FakeJob | None:
        return self.existing

    def enqueue(self, function: str, *args, **kwargs):
        self.enqueued.append((function, args, kwargs))


def test_database_backend_does_not_contact_redis(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "job_queue_backend", "database")
    monkeypatch.setattr(
        job_queue,
        "get_rq_queue",
        lambda: (_ for _ in ()).throw(AssertionError("Redis must not be used")),
    )

    assert job_queue.enqueue_job("acquisitions", "job-1") is None


def test_rq_dispatch_is_stable_and_uses_retry_policy(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "job_queue_backend", "rq")
    monkeypatch.setattr(settings, "rq_job_timeout_seconds", 120)
    queue = FakeQueue()
    monkeypatch.setattr(job_queue, "get_rq_queue", lambda: queue)

    job_id = job_queue.enqueue_job("acquisitions", "job-1")

    assert job_id == "geodata-acquisitions-job-1"
    assert len(queue.enqueued) == 1
    function, args, kwargs = queue.enqueued[0]
    assert function == "app.worker.process_job"
    assert args == ("acquisitions", "job-1")
    assert kwargs["job_id"] == job_id
    assert kwargs["job_timeout"] == 120
    assert kwargs["retry"].max == 2
    assert kwargs["retry"].intervals == [10, 30]


def test_active_rq_job_is_not_enqueued_twice(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "job_queue_backend", "rq")
    active_job = FakeJob("queued")
    queue = FakeQueue(existing=active_job)
    monkeypatch.setattr(job_queue, "get_rq_queue", lambda: queue)

    result = job_queue.enqueue_job("composites", "job-2")

    assert result == "geodata-composites-job-2"
    assert queue.enqueued == []
    assert not active_job.deleted


def test_failed_rq_job_is_replaced_for_reconciliation(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "job_queue_backend", "rq")
    failed_job = FakeJob("failed")
    queue = FakeQueue(existing=failed_job)
    monkeypatch.setattr(job_queue, "get_rq_queue", lambda: queue)

    job_queue.enqueue_job("analyses", "job-3")

    assert failed_job.deleted
    assert len(queue.enqueued) == 1


def test_rq_settings_reject_invalid_redis_url() -> None:
    from app.core.config import Settings

    with pytest.raises(ValidationError, match="REDIS_URL"):
        Settings(
            _env_file=None,
            job_queue_backend="rq",
            redis_url="https://redis.example.invalid",
        )


def test_dispatch_failure_returns_persisted_job_id(monkeypatch) -> None:
    def unavailable(*_args) -> None:
        raise job_queue.QueueUnavailable("Redis is unavailable")

    monkeypatch.setattr(job_dispatch, "enqueue_job", unavailable)

    with pytest.raises(HTTPException) as error:
        job_dispatch.dispatch_persisted_job("analyses", "persisted-job")

    assert error.value.status_code == 503
    assert error.value.detail["job_id"] == "persisted-job"
