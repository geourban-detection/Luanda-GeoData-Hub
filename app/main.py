from fastapi import FastAPI

from app.api.routes.acquisitions import router as acquisitions_router
from app.api.routes.catalog import router as catalog_router
from app.api.routes.distribution import router as distribution_router
from app.api.routes.health import router as health_router
from app.api.routes.imagery import router as imagery_router
from app.api.routes.tiles import router as tiles_router

app = FastAPI(
    title="Angola GeoData Hub",
    description=(
        "Aquisição, organização, processamento e disponibilização "
        "de dados geoespaciais de Angola."
    ),
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(catalog_router)
app.include_router(acquisitions_router)
app.include_router(imagery_router)
app.include_router(tiles_router)
app.include_router(distribution_router)
