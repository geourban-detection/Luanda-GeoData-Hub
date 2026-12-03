from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Worker runs in the Linux container; keep the API importable on Windows.
    fcntl = None

from app.api.routes.acquisitions import repository as acquisition_repository
from app.api.routes.acquisitions import run_acquisition
from app.api.routes.analysis import repository as analysis_repository
from app.api.routes.analysis import run_analysis_job
from app.api.routes.imagery import repository as imagery_repository
from app.api.routes.imagery import run_composite

logger = logging.getLogger("geodata.worker")


@contextmanager
def _worker_lock(lock_path: Path) -> Iterator[None]:
    if fcntl is None:
        raise RuntimeError("The persistent worker must run in the Linux container")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a", encoding="utf-8") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another worker already owns this catalog") from exc
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def run_forever(poll_seconds: float = 1.0) -> None:
    if not (
        acquisition_repository is imagery_repository is analysis_repository
    ):
        raise RuntimeError("Worker routes must share the same catalog repository")
    repository = acquisition_repository
    lock_path = repository.database_path.with_suffix(".worker.lock")
    with _worker_lock(lock_path):
        recovered = repository.requeue_running_jobs()
        if recovered:
            logger.warning("Requeued %s interrupted jobs", recovered)
        logger.info("Persistent job worker started")

        while True:
            job = repository.claim_next_job("acquisitions")
            if job:
                logger.info("Running acquisition %s", job["id"])
                run_acquisition(job["id"], job["scene_id"])
                continue

            job = repository.claim_next_job("composites")
            if job:
                logger.info("Running composite %s", job["id"])
                run_composite(job["id"], job["scene_ids"])
                continue

            job = repository.claim_next_job("analyses")
            if job:
                logger.info("Running change analysis %s", job["id"])
                try:
                    run_analysis_job(job["id"])
                except Exception:
                    logger.exception("Change analysis %s failed", job["id"])
                continue

            time.sleep(poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_forever()
