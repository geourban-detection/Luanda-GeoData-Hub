import logging
import secrets
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.concurrency import run_in_threadpool

from app.api.routes.acquisitions import router as acquisitions_router
from app.api.routes.analysis import router as analysis_router
from app.api.routes.auth import router as auth_router
from app.api.routes.catalog import router as catalog_router
from app.api.routes.distribution import router as distribution_router
from app.api.routes.distribution import satellite_router
from app.api.routes.health import router as health_router
from app.api.routes.imagery import router as imagery_router
from app.api.routes.tiles import router as tiles_router
from app.auth.permissions import can_access
from app.auth.repository import create_auth_repository
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger("geodata.api")
_rate_windows: dict[str, deque[float]] = defaultdict(deque)
_rate_lock = Lock()
EXPENSIVE_PATH_PREFIXES = (
    "/api/v1/auth/login",
    "/api/acquisitions/download",
    "/api/acquisitions/preview",
    "/api/imagery/composites",
    "/api/v1/analysis/changes",
)
HTTP_REQUESTS = Counter(
    "geodata_http_requests_total",
    "Total HTTP requests handled by the API",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "geodata_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ("method", "route"),
)

app = FastAPI(
    title=settings.app_name,
    description=(
        "Aquisição, organização, processamento e disponibilização "
        "de dados geoespaciais de Luanda."
    ),
    version="0.1.0",
)
app.state.auth_repository = (
    create_auth_repository(settings) if settings.auth_mode == "individual" else None
)


def _error_payload(code: str, message: str, details: object = None) -> dict:
    payload = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = details
    return payload


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    code = "http_error"
    if exc.status_code == 401:
        code = "authentication_required"
    elif exc.status_code == 403:
        code = "forbidden"
    elif exc.status_code == 404:
        code = "not_found"
    elif exc.status_code == 409:
        code = "conflict"
    elif exc.status_code == 422:
        code = "validation_error"
    elif exc.status_code == 503:
        code = "service_unavailable"
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    details = exc.detail if not isinstance(exc.detail, str) else None
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(code, message, details),
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = []
    sensitive_field_names = {"password", "token", "access_token", "authorization"}
    for item in exc.errors():
        location = [str(part) for part in item.get("loc", ())]
        details.append(
            {
                "type": item.get("type"),
                "loc": location,
                "msg": item.get("msg"),
                "input": (
                    "[redacted]"
                    if any(
                        part.lower() in sensitive_field_names
                        for part in location
                    )
                    else item.get("input")
                ),
            }
        )
    return JSONResponse(
        status_code=422,
        content=_error_payload(
            "validation_error",
            "Request validation failed",
            details,
        ),
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(acquisitions_router)
app.include_router(analysis_router)
app.include_router(imagery_router)
app.include_router(tiles_router)
app.include_router(distribution_router)
app.include_router(satellite_router)


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


allowed_origins = [
    origin.strip()
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def add_legacy_api_headers(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/") and not path.startswith("/api/v1/"):
        response.headers["Deprecation"] = "true"
        response.headers["Link"] = '</api/v1/catalog/scenes>; rel="successor-version"'
    return response


@app.middleware("http")
async def rate_limit_expensive_operations(request, call_next):
    if not settings.rate_limit_enabled or not request.method == "POST":
        return await call_next(request)
    if not any(
        request.url.path.startswith(prefix)
        for prefix in EXPENSIVE_PATH_PREFIXES
    ):
        return await call_next(request)
    client = request.client.host if request.client else "unknown"
    bucket = (
        "auth-login"
        if request.url.path == "/api/v1/auth/login"
        else "expensive-operations"
    )
    limiter_key = f"{client}:{bucket}"
    now = time.monotonic()
    window = 60.0
    with _rate_lock:
        timestamps = _rate_windows[limiter_key]
        while timestamps and timestamps[0] <= now - window:
            timestamps.popleft()
        rate_limit = (
            settings.auth_login_limit_per_minute
            if request.url.path == "/api/v1/auth/login"
            else settings.rate_limit_per_minute
        )
        if len(timestamps) >= rate_limit:
            return JSONResponse(
                status_code=429,
                content=_error_payload(
                    "rate_limit_exceeded",
                    "Too many expensive operations; retry later",
                ),
                headers={"Retry-After": "60"},
            )
        timestamps.append(now)
    return await call_next(request)


@app.middleware("http")
async def structured_request_log(request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    duration_ms = round((time.monotonic() - started) * 1000, 3)
    logger.info(
        "http_request method=%s path=%s status=%s duration_ms=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.middleware("http")
async def collect_http_metrics(request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    duration = time.monotonic() - started
    route = request.scope.get("route")
    route_template = getattr(route, "path", "unmatched")
    HTTP_REQUESTS.labels(
        request.method,
        route_template,
        str(response.status_code),
    ).inc()
    HTTP_REQUEST_DURATION.labels(request.method, route_template).observe(duration)
    return response


@app.middleware("http")
async def require_api_token(request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)
    path = request.url.path
    if path in {
        "/health",
        "/health/live",
        "/health/ready",
        "/openapi.json",
        "/docs",
        "/redoc",
    }:
        return await call_next(request)
    if path == "/metrics" and settings.prometheus_token:
        supplied = request.headers.get("Authorization", "")
        expected = f"Bearer {settings.prometheus_token.get_secret_value()}"
        if not secrets.compare_digest(supplied, expected):
            return JSONResponse(
                status_code=401,
                content=_error_payload(
                    "authentication_required",
                    "Authentication required",
                ),
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)
    if settings.auth_mode == "static":
        token = settings.api_auth_token
        if token is None:
            return await call_next(request)
        supplied = request.headers.get("Authorization", "")
        expected = f"Bearer {token.get_secret_value()}"
        if secrets.compare_digest(supplied, expected):
            return await call_next(request)
        return JSONResponse(
            status_code=401,
            content=_error_payload("authentication_required", "Authentication required"),
            headers={"WWW-Authenticate": "Bearer"},
        )
    if path == "/api/v1/auth/login":
        return await call_next(request)
    auth_header = request.headers.get("Authorization", "")
    scheme, separator, supplied_token = auth_header.partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied_token
        or " " in supplied_token
    ):
        return JSONResponse(
            status_code=401,
            content=_error_payload("authentication_required", "Authentication required"),
            headers={"WWW-Authenticate": "Bearer"},
        )
    repository = request.app.state.auth_repository
    user = await run_in_threadpool(repository.authenticate, supplied_token)
    if user is None:
        return JSONResponse(
            status_code=401,
            content=_error_payload("authentication_required", "Authentication required"),
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not can_access(user["role"], request.method, path):
        return JSONResponse(
            status_code=403,
            content=_error_payload(
                "forbidden",
                "Your role does not allow this operation",
            ),
        )
    request.state.authenticated_user = user
    request.state.bearer_token = supplied_token
    return await call_next(request)
