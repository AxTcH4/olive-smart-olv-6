"""Récupération des images d'une acquisition : archive locale ou Copernicus Data Space (Sentinel-2 L2A)."""
from __future__ import annotations

import math
from pathlib import Path

import httpx
from shapely.geometry import shape

from .. import config
from ..common.api_response import WorkerError
from ..common.schemas import AcquisitionRef, ImagerySource

# Bandes des GeoTIFF Sentinel-2 produits par l'evalscript ci-dessous : B04 (rouge), B03 (vert), B02 (bleu).
SENTINEL2_BANDS = (1, 2, 3)
SENTINEL2_RES_M = 10.0

EVALSCRIPT_RGB = """//VERSION=3
function setup() {
  return { input: ["B04", "B03", "B02"], output: { bands: 3, sampleType: "UINT8" } };
}
function evaluatePixel(s) {
  return [2.5 * s.B04 * 255, 2.5 * s.B03 * 255, 2.5 * s.B02 * 255];
}"""


def resolve_image(acq: AcquisitionRef, parcel_geometry: dict, job_dir: Path) -> tuple[Path, tuple[int, int, int] | None]:
    """Renvoie le chemin du GeoTIFF à traiter et, si on les connaît, les indices des bandes R, G, B."""
    if acq.source == ImagerySource.LOCAL_ARCHIVE:
        return _local_image(acq.image_reference), None
    return _download_sentinel2(acq, parcel_geometry, job_dir), SENTINEL2_BANDS


def _local_image(reference: str | None) -> Path:
    if not reference:
        raise WorkerError(400, "IMAGE_REFERENCE_MISSING", "imageReference est obligatoire pour une source LOCAL_ARCHIVE.")
    path = Path(reference).resolve()
    if not any(path.is_relative_to(root) for root in config.IMAGE_ROOTS):
        raise WorkerError(403, "IMAGE_PATH_FORBIDDEN", "Le chemin de l'image est hors des dossiers autorisés.")
    if not path.is_file():
        raise WorkerError(404, "IMAGE_NOT_FOUND", f"Image introuvable : {path.name}.")
    return path


def _download_sentinel2(acq: AcquisitionRef, parcel_geometry: dict, job_dir: Path) -> Path:
    target = job_dir / "images" / f"{acq.acquisition_id}.tif"
    if target.exists():
        return target
    if not (config.COPERNICUS_CLIENT_ID and config.COPERNICUS_CLIENT_SECRET):
        raise WorkerError(503, "COPERNICUS_CREDENTIALS_MISSING",
                          "Identifiants Copernicus absents (COPERNICUS_CLIENT_ID / COPERNICUS_CLIENT_SECRET).")
    minx, miny, maxx, maxy = shape(parcel_geometry).bounds
    lat = (miny + maxy) / 2
    width = max(1, round((maxx - minx) * 111_320 * math.cos(math.radians(lat)) / SENTINEL2_RES_M))
    height = max(1, round((maxy - miny) * 110_540 / SENTINEL2_RES_M))
    day = acq.acquisition_date.isoformat()
    body = {
        "input": {
            "bounds": {"geometry": parcel_geometry,
                       "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
            "data": [{"type": "sentinel-2-l2a",
                      "dataFilter": {"timeRange": {"from": f"{day}T00:00:00Z", "to": f"{day}T23:59:59Z"}}}],
        },
        "output": {"width": width, "height": height,
                   "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
        "evalscript": EVALSCRIPT_RGB,
    }
    try:
        with httpx.Client(timeout=120) as client:
            token = client.post(config.COPERNICUS_TOKEN_URL, data={
                "grant_type": "client_credentials", "client_id": config.COPERNICUS_CLIENT_ID,
                "client_secret": config.COPERNICUS_CLIENT_SECRET}).raise_for_status().json()["access_token"]
            resp = client.post(config.COPERNICUS_PROCESS_URL, json=body,
                               headers={"Authorization": f"Bearer {token}", "Accept": "image/tiff"})
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise WorkerError(502, "COPERNICUS_UNAVAILABLE", f"Téléchargement Sentinel-2 impossible : {type(exc).__name__}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(resp.content)
    return target
