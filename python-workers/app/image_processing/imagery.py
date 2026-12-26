"""Récupération des images d'une acquisition : archive locale ou Copernicus Data Space (Sentinel-2 L2A)."""
from __future__ import annotations

import io
import math
import uuid
from pathlib import Path

import httpx
import numpy as np
import rasterio
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform as warp_transform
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


MAX_UPLOAD_BYTES = 100 * 1024 * 1024
DEFAULT_UPLOAD_GSD_CM = 1.7


def upload_dir() -> Path:
    """Dossier des images envoyées par les utilisateurs ; toujours autorisé pour la source LOCAL_ARCHIVE."""
    return config.STORAGE_DIR / "uploads"


def _local_image(reference: str | None) -> Path:
    if not reference:
        raise WorkerError(400, "IMAGE_REFERENCE_MISSING", "imageReference est obligatoire pour une source LOCAL_ARCHIVE.")
    path = Path(reference).resolve()
    if not any(path.is_relative_to(root) for root in [*config.IMAGE_ROOTS, upload_dir().resolve()]):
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


def _footprint(crs, transform: Affine, width: int, height: int) -> dict:
    xs = [0, width, width, 0, 0]
    ys = [0, 0, height, height, 0]
    px, py = zip(*[transform * (x, y) for x, y in zip(xs, ys)])
    if str(crs).upper() in ("EPSG:4326", "OGC:CRS84"):
        lon, lat = list(px), list(py)
    else:
        lon, lat = warp_transform(crs, "EPSG:4326", list(px), list(py))
    return {"type": "Polygon", "coordinates": [[[round(a, 8), round(b, 8)] for a, b in zip(lon, lat)]]}


def _gsd_m(crs, transform: Affine, lat: float) -> float:
    if crs.is_geographic:
        return abs(transform.a) * 111_320 * math.cos(math.radians(lat))
    return abs(transform.a)


def _dms(value) -> float:
    d, m, sec = (float(v) for v in value)
    return d + m / 60 + sec / 3600


def store_upload(data: bytes, gsd_cm: float = DEFAULT_UPLOAD_GSD_CM) -> dict:
    """Enregistre une image drone envoyée par l'utilisateur sous forme de GeoTIFF géoréférencé.

    - GeoTIFF avec CRS et transformation : conservé tel quel.
    - JPEG/PNG avec position GPS EXIF : GeoTIFF UTM centré sur le GPS, nord en haut, pixel = gsd_cm
      (hypothèse : prise de vue au nadir, l'échelle n'est pas lue dans les métadonnées).
    - Sinon : refus, aucune position n'est inventée.
    """
    if not data:
        raise WorkerError(422, "INVALID_IMAGE", "Le fichier envoyé est vide.")
    dest = upload_dir() / f"{uuid.uuid4()}.tif"
    georeferencing = None
    try:
        with rasterio.MemoryFile(data) as mem, mem.open() as ds:
            if ds.crs is not None and ds.transform != Affine.identity() and ds.count >= 3:
                georeferencing, crs, transform, width, height = "GEOTIFF", ds.crs, ds.transform, ds.width, ds.height
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    except rasterio.errors.RasterioIOError:
        pass
    if georeferencing is None:
        georeferencing, crs, transform, width, height = _store_from_exif(data, gsd_cm, dest)
    cx, cy = transform * (width / 2, height / 2)
    lat = cy if crs.is_geographic else warp_transform(crs, "EPSG:4326", [cx], [cy])[1][0]
    return {"imageReference": str(dest), "footprint": _footprint(crs, transform, width, height),
            "widthPx": width, "heightPx": height, "gsdM": round(_gsd_m(crs, transform, lat), 5),
            "crs": f"EPSG:{crs.to_epsg()}" if crs.to_epsg() else crs.to_string(), "georeferencing": georeferencing}


def _store_from_exif(data: bytes, gsd_cm: float, dest: Path):
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:  # noqa: BLE001 - tout format illisible ou image piégée est refusé
        raise WorkerError(422, "INVALID_IMAGE", "Le fichier n'est pas une image lisible (GeoTIFF, JPEG ou PNG).") from exc
    gps = img.getexif().get_ifd(0x8825)
    try:
        lat, lon = _dms(gps[2]), _dms(gps[4])
    except (KeyError, TypeError, ValueError):
        raise WorkerError(422, "IMAGE_NOT_GEOREFERENCED",
                          "L'image n'est pas géoréférencée : ni GeoTIFF avec système de coordonnées, ni position GPS EXIF. "
                          "Envoyez un GeoTIFF ou une photo drone avec GPS.") from None
    lat *= -1 if gps.get(1) == "S" else 1
    lon *= -1 if gps.get(3) == "W" else 1
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise WorkerError(422, "IMAGE_NOT_GEOREFERENCED", "Position GPS EXIF hors limites.")
    gsd = gsd_cm / 100
    rgb = np.array(img.convert("RGB"))
    height, width = rgb.shape[:2]
    crs = rasterio.crs.CRS.from_epsg(32600 + int((lon + 180) // 6) + 1 + (0 if lat >= 0 else 100))
    x0, y0 = warp_transform("EPSG:4326", crs, [lon], [lat])
    transform = from_origin(x0[0] - width * gsd / 2, y0[0] + height * gsd / 2, gsd, gsd)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(dest, "w", driver="GTiff", width=width, height=height, count=3, dtype="uint8", crs=crs,
                       transform=transform) as out:
        out.write(np.moveaxis(rgb, 2, 0))
    return "EXIF_GPS", crs, transform, width, height
