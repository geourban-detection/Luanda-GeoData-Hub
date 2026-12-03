from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class License(BaseModel):
    name: str
    url: HttpUrl | None = None


class SceneProducts(BaseModel):
    original: dict[str, str] = Field(default_factory=dict)
    clipped: dict[str, str] = Field(default_factory=dict)
    masked: dict[str, str] = Field(default_factory=dict)
    cogs: dict[str, str] = Field(default_factory=dict)
    previews: dict[str, str] = Field(default_factory=dict)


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


class SceneMetadata(BaseModel):
    id: str
    source: str
    source_name: str
    collection: str | None = None
    provider_item_id: str
    acquired_at: str
    acquired_date: str
    cloud_cover: float | None = None
    resolution_m: float | None = None
    crs: str | None = None
    bbox: list[float] | None = None
    assets: dict[str, str] = Field(default_factory=dict)
    products: SceneProducts = Field(default_factory=SceneProducts)
    license: str | None = None
    renderable: bool = True


class AcquisitionRecord(BaseModel):
    id: str
    scene_id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    source: str
    operation: Literal["rgb", "ndvi", "ndbi", "composite", "standard"] = "standard"
    requested_assets: list[str] = Field(default_factory=list)
    raw_directory: str
    prepared_path: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str
    sha256: str | None = None


class BandRecord(BaseModel):
    band: str
    remote_available: bool
    local_available: bool
    local_path: str | None = None
    remote_href: str | None = None
    resolution_m: float | None = None
    crs: str | None = None
    sha256: str | None = None
    validated: bool = False


class CompositeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_ids: list[str] = Field(min_length=1, max_length=12)
    start: date | None = None
    end: date | None = None
    name: str | None = None

    @model_validator(mode="after")
    def validate_request(self) -> "CompositeRequest":
        if len(set(self.scene_ids)) != len(self.scene_ids):
            raise ValueError("scene_ids must not contain duplicates")
        if self.start and self.end and self.start > self.end:
            raise ValueError("start must not be after end")
        return self


class CompositeRecord(BaseModel):
    id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled"]
    scene_ids: list[str]
    start: str | None = None
    end: str | None = None
    path: str | None = None
    provenance: dict[str, str] = Field(default_factory=dict)
    error: str | None = None
    created_at: str
    updated_at: str
