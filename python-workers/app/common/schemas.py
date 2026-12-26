"""DTO échangés avec change-analysis-service (JSON en camelCase, comme côté Spring)."""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ImagerySource(str, Enum):
    SENTINEL2 = "SENTINEL2"          # Copernicus Data Space, téléchargé par le worker
    LOCAL_ARCHIVE = "LOCAL_ARCHIVE"  # GeoTIFF déjà présent dans un dossier autorisé


class Geometry(CamelModel):
    """Géométrie GeoJSON en WGS 84 (EPSG:4326), positions [longitude, latitude]."""
    type: str
    coordinates: Any


class AcquisitionRef(CamelModel):
    acquisition_id: UUID
    acquisition_date: date
    source: ImagerySource
    source_reference: str | None = None
    image_reference: str | None = Field(None, description="Chemin du GeoTIFF pour LOCAL_ARCHIVE")


class Centroid(CamelModel):
    x: float
    y: float
    crs: str = "EPSG:4326"


class Observation(CamelModel):
    observation_id: UUID
    centroid: Centroid
    crown_geometry: Geometry
    crown_area: float
    vegetation_indices: dict[str, float]


class ObservationBatch(CamelModel):
    """Même forme que ObservationBatchRequest du rapport, transmise telle quelle à tree-tracking-service."""
    acquisition_id: UUID
    acquisition_date: date
    source: ImagerySource
    source_reference: str | None = None
    image_reference: str | None = None
    detector: str
    observations: list[Observation]
