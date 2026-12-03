from __future__ import annotations

import os
from pathlib import Path

from app.core.config import get_settings
from app.jobs.queue import QueueUnavailable, check_queue_connection


def _worker_process_exists() -> bool:
    proc = Path("/proc")
    if not proc.is_dir():
        return False
    for process in proc.iterdir():
        if not process.name.isdigit() or int(process.name) == os.getpid():
            continue
        try:
            arguments = (process / "cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if len(arguments) > 2 and arguments[1:3] == [b"-m", b"app.worker"]:
            return True
    return False


def main() -> None:
    if not _worker_process_exists():
        raise SystemExit("Background worker process is not running")
    if get_settings().job_queue_backend == "rq":
        try:
            check_queue_connection()
        except QueueUnavailable as exc:
            raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
