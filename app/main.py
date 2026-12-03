import secrets

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.acquisitions import router as acquisitions_router
from app.api.routes.analysis import router as analysis_router
from app.api.routes.catalog import router as catalog_router
from app.api.routes.distribution import router as distribution_router
from app.api.routes.distribution import satellite_router
from app.api.routes.health import router as health_router
from app.api.routes.imagery import router as imagery_router
from app.api.routes.tiles import router as tiles_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description=(
        "Aquisição, organização, processamento e disponibilização "
        "de dados geoespaciais de Luanda."
    ),
    version="0.1.0",
)


app.include_router(health_router)
app.include_router(catalog_router)
app.include_router(acquisitions_router)
app.include_router(analysis_router)
app.include_router(imagery_router)
app.include_router(tiles_router)
app.include_router(distribution_router)
app.include_router(satellite_router)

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
async def require_api_token(request, call_next):
    token = settings.api_auth_token
    if token is None or request.method == "OPTIONS":
        return await call_next(request)
    if request.url.path in {"/health", "/openapi.json", "/docs", "/redoc"}:
        return await call_next(request)
    supplied = request.headers.get("Authorization", "")
    expected = f"Bearer {token.get_secret_value()}"
    if not secrets.compare_digest(supplied, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Authentication required"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return await call_next(request)
