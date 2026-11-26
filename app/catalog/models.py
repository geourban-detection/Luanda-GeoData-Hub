from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class License(BaseModel):
    name: str
    url: HttpUrl | None = None


class DatasetMetadata(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str
    category: Literal[
        "satellite",
        "buildings",
        "population",
        "hydrology",
        "terrain",
        "administrative",
    ]
    source: str
    license: License
    acquisition_date: date | None = None
    spatial_resolution_m: float | None = Field(default=None, gt=0)
    crs: str = "EPSG:4326"
    aoi: str = "Luanda Province, Angola"

