import sys
from pathlib import Path

import pytest

from app.catalog.repository import CatalogRepository
from app.worker import _worker_lock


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
