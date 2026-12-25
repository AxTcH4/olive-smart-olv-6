"""Lecture des GeoTIFF RGB 8 bits et conversions de coordonnées."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import ColorInterp
from rasterio.warp import transform as reproject_points
from rasterio.warp import transform_geom
from rasterio.windows import Window, from_bounds
from shapely.geometry import shape

from .api_response import WorkerError


@dataclass
class RasterInfo:
    path: Path
    crs: str
    gsd_m: float
    rgb_bands: tuple[int, int, int]
    width: int
    height: int


def describe(path: Path, declared_bands: tuple[int, int, int] | None = None) -> RasterInfo:
    """Contrôle d'entrée : RGB 8 bits géoréférencé, rôles des bandes lus dans le fichier (jamais devinés)."""
    try:
        ds = rasterio.open(path)
    except Exception:
        raise WorkerError(422, "IMAGE_UNREADABLE", f"Image illisible : {path.name}.")
    with ds:
        if ds.crs is None or ds.transform.is_identity:
            raise WorkerError(422, "IMAGE_NOT_GEOREFERENCED", f"{path.name} n'est pas géoréférencée.")
        if ds.dtypes[0] != "uint8":
            raise WorkerError(422, "INCOMPATIBLE_RADIOMETRY",
                              f"{path.name} : valeurs {ds.dtypes[0]}, les modèles attendent du RGB 8 bits.")
        if declared_bands is not None:
            bands = declared_bands
        else:
            ci = list(ds.colorinterp)
            if not {ColorInterp.red, ColorInterp.green, ColorInterp.blue} <= set(ci):
                raise WorkerError(422, "INCOMPATIBLE_BANDS",
                                  f"{path.name} : les bandes rouge, vert et bleu ne sont pas déclarées dans le fichier.")
            bands = (ci.index(ColorInterp.red) + 1, ci.index(ColorInterp.green) + 1, ci.index(ColorInterp.blue) + 1)
        return RasterInfo(path, ds.crs.to_string(), _gsd_m(ds), bands, ds.width, ds.height)


def _gsd_m(ds) -> float:
    rx, ry = abs(ds.transform.a), abs(ds.transform.e)
    if ds.crs.is_projected:
        unit = ds.crs.linear_units_factor[1] if ds.crs.linear_units_factor else 1.0
        return float(math.sqrt(rx * ry)) * unit
    lat = (ds.bounds.top + ds.bounds.bottom) / 2          # degrés -> mètres au centre de l'image
    return float(math.sqrt(rx * 111_320 * math.cos(math.radians(lat)) * ry * 110_540))


def parcel_in_raster_crs(geometry: dict, crs: str):
    return shape(transform_geom("EPSG:4326", crs, geometry))


def parcel_window(ds, parcel, margin_m: float = 0.0) -> Window:
    """Fenêtre du raster qui couvre l'emprise de la parcelle (+ marge), bornée à l'image."""
    minx, miny, maxx, maxy = parcel.bounds
    w = from_bounds(minx - margin_m, miny - margin_m, maxx + margin_m, maxy + margin_m, ds.transform)
    col0, row0 = max(0, int(math.floor(w.col_off))), max(0, int(math.floor(w.row_off)))
    col1 = min(ds.width, int(math.ceil(w.col_off + w.width)))
    row1 = min(ds.height, int(math.ceil(w.row_off + w.height)))
    if col1 <= col0 or row1 <= row0:
        raise WorkerError(422, "PARCEL_OUTSIDE_IMAGE", "La parcelle n'est pas couverte par l'image.")
    return Window(col0, row0, col1 - col0, row1 - row0)


def apply(affine, xs, ys) -> tuple[np.ndarray, np.ndarray]:
    """Applique une transformation affine à des tableaux de coordonnées."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    return affine.a * xs + affine.b * ys + affine.c, affine.d * xs + affine.e * ys + affine.f


def to_wgs84(crs: str, xs, ys) -> tuple[list[float], list[float]]:
    if not len(xs):
        return [], []
    lon, lat = reproject_points(crs, "EPSG:4326", list(map(float, xs)), list(map(float, ys)))
    return list(lon), list(lat)


def from_wgs84(crs: str, lons, lats) -> tuple[np.ndarray, np.ndarray]:
    x, y = reproject_points("EPSG:4326", crs, list(map(float, lons)), list(map(float, lats)))
    return np.asarray(x, float), np.asarray(y, float)


def normalized_exg(rgb: np.ndarray) -> np.ndarray:
    """Indice de verdure RGB (excès de vert sur coordonnées chromatiques). Ce n'est pas un NDVI : pas de proche infrarouge."""
    r, g, b = (rgb[i].astype(np.float32) for i in range(3))
    s = r + g + b + 1e-6
    return 2 * g / s - r / s - b / s
