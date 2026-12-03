import sys
from pathlib import Path

import pytest

from app.catalog.repository import CatalogRepository
from app.worker import _worker_lock, process_job, run_rq_worker


def test_worker_claim_is_atomic_and_interrupted_job_is_requeued(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    acquisition = repository.create_acquisition("scene-1", "earth-search")

    claimed = repository.claim_next_job("acquisitions")

    assert claimed["id"] == acquisition["id"]
    assert claimed["status"] == "running"
    assert repository.claim_next_job("acquisitions") is None
    assert repository.requeue_running_jobs() == 1
    assert repository.get_acquisition(acquisition["id"])["status"] == "pending"
    reclaimed = repository.claim_next_job("acquisitions")
    assert reclaimed["id"] == acquisition["id"]
    assert reclaimed["status"] == "running"


def test_claim_by_id_and_pending_job_listing_are_idempotent(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    first = repository.create_acquisition("scene-1", "earth-search")
    second = repository.create_composite(["scene-1"], None, None)

    assert repository.list_pending_jobs() == [
        ("acquisitions", first["id"]),
        ("composites", second["id"]),
    ]
    claimed = repository.claim_job("composites", second["id"])

    assert claimed["id"] == second["id"]
    assert claimed["status"] == "running"
    assert repository.claim_job("composites", second["id"]) is None
    assert repository.claim_job("acquisitions", second["id"]) is None
    assert repository.list_pending_jobs() == [("acquisitions", first["id"])]


def test_retry_does_not_increment_attempt_count_twice(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    acquisition = repository.create_acquisition("scene-1", "earth-search")

    claimed = repository.claim_job("acquisitions", acquisition["id"])
    retried = repository.record_job_retry(
        "acquisitions",
        acquisition["id"],
        "temporary provider error",
    )

    assert claimed["attempt_count"] == 1
    assert retried["attempt_count"] == 1
    assert retried["status"] == "pending"


def test_running_job_lease_can_be_extended(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    acquisition = repository.create_acquisition("scene-1", "earth-search")
    claimed = repository.claim_job("acquisitions", acquisition["id"])
    original_lease = claimed["lease_expires_at"]

    assert repository.touch_job_lease("acquisitions", acquisition["id"])
    assert (
        repository.get_acquisition(acquisition["id"])["lease_expires_at"]
        >= original_lease
    )
    assert not repository.touch_job_lease("composites", acquisition["id"])


def test_rq_job_failure_is_persisted_once_and_raised(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.worker as worker

    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    acquisition = repository.create_acquisition("scene-1", "earth-search")

    def fail_acquisition(*_args) -> None:
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(worker, "_get_repository", lambda: repository)
    monkeypatch.setattr(worker, "run_acquisition", fail_acquisition)

    with pytest.raises(RuntimeError, match="provider unavailable"):
        process_job("acquisitions", acquisition["id"])

    persisted = repository.get_acquisition(acquisition["id"])
    assert persisted["status"] == "pending"
    assert persisted["attempt_count"] == 1
    assert persisted["last_error"] == "provider unavailable"


def test_rq_worker_reconciles_pending_jobs_without_a_dispatch_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import rq

    import app.worker as worker

    class FakeRepository:
        def requeue_expired_running_jobs(self):
            return 0

    repository = FakeRepository()
    queue = type("FakeQueue", (), {"name": "geodata", "connection": object()})()
    calls = []

    class FakeWorker:
        def __init__(self, _queues, connection):
            assert connection is queue.connection

        def dequeue_job_and_maintain_ttl(self, _timeout, _max_idle_time=None):
            return None

        def work(self, with_scheduler=False):
            assert with_scheduler
            self.dequeue_job_and_maintain_ttl(1)

    ticks = iter((100.0, 111.0, 112.0))
    monkeypatch.setattr(rq, "Worker", FakeWorker)
    monkeypatch.setattr(worker, "_get_repository", lambda: repository)
    monkeypatch.setattr(worker, "get_rq_queue", lambda: queue)
    monkeypatch.setattr(worker, "dispatch_pending_jobs", lambda repo: calls.append(repo))
    monkeypatch.setattr(worker.time, "monotonic", lambda: next(ticks))

    run_rq_worker()

    assert calls == [repository, repository]


def test_worker_claims_composite_jobs(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    composite = repository.create_composite(["scene-1"], None, None)

    claimed = repository.claim_next_job("composites")

    assert claimed["id"] == composite["id"]
    assert claimed["status"] == "running"


def test_worker_claims_and_recovers_analysis_jobs(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    analysis = repository.create_analysis("scene-2020", "scene-2021", "ndvi")

    claimed = repository.claim_next_job("analyses")

    assert claimed["id"] == analysis["id"]
    assert claimed["status"] == "running"
    assert repository.requeue_running_jobs() == 1
    assert repository.get_analysis(analysis["id"])["status"] == "pending"


def test_idempotency_records_are_retrievable(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")

    acquisition = repository.create_acquisition(
        "scene-1",
        "earth-search",
        idempotency_key="acq-123",
    )
    composite = repository.create_composite(
        ["scene-1"],
        None,
        None,
        idempotency_key="comp-123",
    )
    analysis = repository.create_analysis(
        "scene-1",
        "scene-2",
        "ndvi",
        idempotency_key="analysis-123",
    )

    assert repository.find_acquisition_by_idempotency_key("acq-123")["id"] == acquisition["id"]
    assert repository.find_composite_by_idempotency_key("comp-123")["id"] == composite["id"]
    assert repository.find_analysis_by_idempotency_key("analysis-123")["id"] == analysis["id"]


def test_expired_running_job_is_requeued_and_cancelled_job_is_stable(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    acquisition = repository.create_acquisition("scene-1", "earth-search")
    claimed = repository.claim_next_job("acquisitions")
    assert claimed["id"] == acquisition["id"]

    recovered = repository.requeue_expired_running_jobs(
        now="2099-01-01T00:00:00+00:00"
    )
    assert recovered == 1
    assert repository.get_acquisition(acquisition["id"])["status"] == "pending"

    cancelled = repository.cancel_job("acquisitions", acquisition["id"])
    assert cancelled["status"] == "cancelled"
    assert repository.cancel_job("acquisitions", acquisition["id"])["status"] == "cancelled"


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Worker file lock is exercised in Linux containers",
)
def test_only_one_worker_can_own_a_catalog_lock(tmp_path: Path) -> None:
    lock_path = tmp_path / "worker.lock"
    with _worker_lock(lock_path):
        with pytest.raises(RuntimeError, match="Another worker already owns"):
            with _worker_lock(lock_path):
                pass
