
import logging
import sqlite3

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.catalog import repository
from app.core.config import get_settings
from app.jobs.queue import QueueUnavailable, check_queue_connection

router = APIRouter(tags=["health"])
settings = get_settings()
logger = logging.getLogger("geodata.health")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready")
def readiness() -> JSONResponse:
    catalog = settings.catalog_data_dir / "hub_catalog.sqlite3"
    checks = {
        "catalog_directory": settings.catalog_data_dir.is_dir(),
        "data_directory": settings.data_dir.is_dir(),
    }
    try:
        if settings.catalog_backend == "sqlite" and not catalog.is_file():
            checks["catalog_database"] = False
        else:
            repository.count_scenes()
            checks["catalog_database"] = True
    except (sqlite3.Error, SQLAlchemyError):
        logger.exception("Catalog readiness check failed")
        checks["catalog_database"] = False
    if settings.job_queue_backend == "rq":
        try:
            check_queue_connection()
            checks["redis"] = True
        except QueueUnavailable:
            logger.exception("Redis readiness check failed")
            checks["redis"] = False
    ready = all(checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not-ready", "checks": checks},
    )

