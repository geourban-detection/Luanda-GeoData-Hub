from fastapi import FastAPI

from app.api.routes.health import router as health_router

app = FastAPI(
    title="Luanda GeoData Hub",
    description=(
        "Aquisição, organização, processamento e disponibilização "
        "de dados geoespaciais de Luanda."
    ),
    version="0.1.0",
)

app.include_router(health_router)
