"""Géométrie de la détection en direct : tuiles Web Mercator (carte satellite) et projection au sol d'une photo de drone."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

TILE_SIZE = 256
EARTH_RADIUS_M = 6378137.0


# --------------------------------------------------------------------------- carte satellite (Web Mercator, EPSG:3857)
def lonlat_to_global_px(lon: float, lat: float, zoom: int) -> tuple[float, float]:
    """Pixel global (toutes tuiles confondues) d'un point WGS 84 au niveau de zoom donné."""
    n = TILE_SIZE * 2 ** zoom
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def global_px_to_lonlat(x, y, zoom: int):
    """Inverse de lonlat_to_global_px ; accepte des scalaires ou des tableaux numpy."""
    n = TILE_SIZE * 2 ** zoom
    lon = np.asarray(x) / n * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1.0 - 2.0 * np.asarray(y) / n))))
    return lon, lat


def ground_resolution_m(lat: float, zoom: int) -> float:
    """Taille au sol d'un pixel de tuile (m), à la latitude donnée."""
    return 2 * math.pi * EARTH_RADIUS_M * math.cos(math.radians(lat)) / (TILE_SIZE * 2 ** zoom)


def tiles_covering(bounds: tuple[float, float, float, float], zoom: int) -> tuple[int, int, int, int]:
    """(x_min, y_min, x_max, y_max) des tuiles couvrant l'emprise (lon_min, lat_min, lon_max, lat_max), bornes incluses."""
    lon0, lat0, lon1, lat1 = bounds
    x0, y0 = lonlat_to_global_px(lon0, lat1, zoom)
    x1, y1 = lonlat_to_global_px(lon1, lat0, zoom)
    return int(x0 // TILE_SIZE), int(y0 // TILE_SIZE), int(x1 // TILE_SIZE), int(y1 // TILE_SIZE)


def metres_between(lon0, lat0, lon1, lat1):
    """Distance approximative en mètres (projection locale), suffisante à l'échelle d'une parcelle."""
    k = math.pi / 180 * EARTH_RADIUS_M
    dx = (np.asarray(lon1) - lon0) * k * math.cos(math.radians(lat0))
    dy = (np.asarray(lat1) - lat0) * k
    return np.hypot(dx, dy)


# --------------------------------------------------------------------------- photo de drone prise à la verticale
@dataclass(frozen=True)
class Camera:
    sensor_width_mm: float
    focal_mm: float


# Caméras connues, identifiées par le modèle EXIF (fiches techniques DJI).
# FC6310* : Phantom 4 Pro / Pro V2.0 / RTK (capteur 1", 13,2 mm de large ; focale 8,8 mm).
# L1D-20c : Mavic 2 Pro (capteur 1", 13,2 mm ; focale 10,26 mm). L2D-20c : Mavic 3 (4/3, 17,3 mm ; focale 12,29 mm).
# Contrôle (29/12/2026) : DJI donne 28 mm en équivalent 35 mm pour le Mavic 2 Pro et 24 mm pour le Mavic 3 ;
# 10,26 mm x 2,73 (facteur d'un capteur 1" de 13,2 x 8,8 mm) = 28 mm et 12,29 mm x 2,0 (4/3, 17,3 x 13 mm) = 24,6 mm.
# 10,26 mm figure dans une table publiée (J. Imaging 2020, 6, 30) ; 12,29 mm est la focale EXIF relevée
# par DPReview sur le Mavic 3 Pro, dont la caméra principale est la même 4/3 que celle du Mavic 3 (Hasselblad).
# Une caméra absente de cette table passe par la focale équivalente 35 mm de l'EXIF (drone_gsd_m_35mm).
CAMERAS = {
    "FC6310": Camera(13.2, 8.8),
    "FC6310R": Camera(13.2, 8.8),
    "FC6310S": Camera(13.2, 8.8),
    "L1D-20c": Camera(13.2, 10.26),
    "L2D-20c": Camera(17.3, 12.29),
}


@dataclass(frozen=True)
class DronePose:
    """Position du drone au déclenchement : centre GPS, hauteur au-dessus du sol, cap de l'image (degrés, horaire depuis le nord)."""
    lat: float
    lon: float
    height_m: float
    yaw_deg: float


def drone_gsd_m(pose: DronePose, camera: Camera, image_width_px: int) -> float:
    """Taille au sol d'un pixel : hauteur x largeur du capteur / (focale x largeur de l'image)."""
    return pose.height_m * camera.sensor_width_mm / (camera.focal_mm * image_width_px)


def drone_gsd_m_35mm(height_m: float, focal_35mm: float, image_width_px: int) -> float:
    """Repli pour une caméra inconnue : focale équivalente 35 mm de l'EXIF (FocalLengthIn35mmFilm).

    On prend la largeur du film 35 mm (36 mm) comme largeur de capteur équivalente. C'est exact pour un capteur 3:2 ;
    l'équivalence étant définie sur la diagonale, un capteur 4:3 donne une résolution surestimée d'environ 4 %.
    """
    return height_m * 36.0 / (focal_35mm * image_width_px)


def drone_px_to_lonlat(px, py, pose: DronePose, gsd_m: float, width: int, height: int):
    """Projette des pixels d'une photo verticale au sol.

    Le haut de l'image pointe vers le cap du drone. Un pixel à droite du centre est donc décalé de
    (cos cap, -sin cap) en (est, nord), un pixel au-dessus du centre de (sin cap, cos cap).
    """
    right = (np.asarray(px, dtype=float) - width / 2) * gsd_m
    up = (height / 2 - np.asarray(py, dtype=float)) * gsd_m
    yaw = math.radians(pose.yaw_deg)
    east = right * math.cos(yaw) + up * math.sin(yaw)
    north = -right * math.sin(yaw) + up * math.cos(yaw)
    k = math.pi / 180 * EARTH_RADIUS_M
    lat = pose.lat + north / k
    lon = pose.lon + east / (k * math.cos(math.radians(pose.lat)))
    return lon, lat


def drone_footprint(pose: DronePose, gsd_m: float, width: int, height: int) -> list[list[float]]:
    """Contour au sol de la photo, anneau GeoJSON fermé [[lon, lat], ...]."""
    xs = [0, width, width, 0, 0]
    ys = [0, 0, height, height, 0]
    lon, lat = drone_px_to_lonlat(xs, ys, pose, gsd_m, width, height)
    return [[float(a), float(b)] for a, b in zip(lon, lat)]
