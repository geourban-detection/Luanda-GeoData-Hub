from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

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
from app.core.config import get_settings
from app.jobs.queue import dispatch_pending_jobs, get_rq_queue

logger = logging.getLogger("geodata.worker")

_JOB_TABLES = ("acquisitions", "composites", "analyses")
_JOB_GETTERS = {
    "acquisitions": "get_acquisition",
    "composites": "get_composite",
    "analyses": "get_analysis",
}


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


def _get_repository():
    if not (acquisition_repository is imagery_repository is analysis_repository):
        raise RuntimeError("Worker routes must share the same catalog repository")
    return acquisition_repository


@contextmanager
def _lease_heartbeat(repository, table: str, job_id: str) -> Iterator[None]:
    stopped = threading.Event()

    def heartbeat() -> None:
        while not stopped.wait(60):
            try:
                if not repository.touch_job_lease(table, job_id):
                    return
            except (OSError, sqlite3.Error, SQLAlchemyError):
                logger.exception("Could not renew lease for %s job %s", table, job_id)

    thread = threading.Thread(
        target=heartbeat,
        name=f"lease-{table}-{job_id}",
        daemon=True,
    )
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join(timeout=5)


def _execute_claimed_job(repository, table: str, job: dict) -> None:
    job_id = job["id"]
    try:
        with _lease_heartbeat(repository, table, job_id):
            if table == "acquisitions":
                run_acquisition(job_id, job["scene_id"])
            elif table == "composites":
                run_composite(job_id, job["scene_ids"])
            elif table == "analyses":
                run_analysis_job(job_id)
            else:
                raise ValueError(f"Unsupported job table: {table}")

        current = getattr(repository, _JOB_GETTERS[table])(job_id)
        if current is not None and current["status"] == "failed":
            raise RuntimeError(current.get("error") or current.get("last_error") or "Job failed")
    except Exception as exc:
        current = getattr(repository, _JOB_GETTERS[table])(job_id)
        if current is None or current["status"] not in {"completed", "cancelled"}:
            repository.record_job_retry(table, job_id, str(exc))
        logger.exception("%s job %s failed", table.rstrip("s"), job_id)
        raise


def process_job(table: str, job_id: str) -> None:
    """RQ entry point; the SQL catalog remains authoritative for job state."""
    repository = _get_repository()
    job = repository.claim_job(table, job_id)
    if job is None:
        return
    _execute_claimed_job(repository, table, job)


def run_forever(poll_seconds: float = 1.0) -> None:
    repository = _get_repository()
    repository_lock = getattr(repository, "worker_lock", None)
    lock_context = (
        repository_lock()
        if repository_lock is not None
        else _worker_lock(repository.database_path.with_suffix(".worker.lock"))
    )
    with lock_context:
        recovered = repository.requeue_expired_running_jobs()
        if recovered:
            logger.warning("Requeued %s interrupted jobs", recovered)
        logger.info("Persistent database-polling worker started")

        while True:
            for table in _JOB_TABLES:
                job = repository.claim_next_job(table)
                if job is None:
                    continue
                logger.info("Running %s job %s", table.rstrip("s"), job["id"])
                try:
                    _execute_claimed_job(repository, table, job)
                except Exception:
                    attempt = int(job.get("attempt_count") or 1)
                    time.sleep(min(2 ** max(attempt - 1, 0), 30))
                break
            else:
                time.sleep(poll_seconds)


def run_rq_worker() -> None:
    from rq import Worker

    repository = _get_repository()
    recovered = repository.requeue_expired_running_jobs()
    if recovered:
        logger.warning("Requeued %s interrupted jobs", recovered)
    queue = get_rq_queue()
    dispatch_pending_jobs(repository)
    last_dispatch = time.monotonic()

    class ReconciledWorker(Worker):
        def dequeue_job_and_maintain_ttl(self, timeout, max_idle_time=None):
            nonlocal last_dispatch
            result = super().dequeue_job_and_maintain_ttl(timeout, max_idle_time)
            if time.monotonic() - last_dispatch >= 10:
                try:
                    dispatch_pending_jobs(repository)
                except (OSError, sqlite3.Error, SQLAlchemyError):
                    logger.exception("Could not reconcile pending jobs")
                last_dispatch = time.monotonic()
            return result

    logger.info("RQ worker started on queue %s", queue.name)
    ReconciledWorker([queue], connection=queue.connection).work(with_scheduler=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if get_settings().job_queue_backend == "rq":
        run_rq_worker()
    else:
        run_forever()
