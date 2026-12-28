"""Tuiles de la carte satellite : téléchargement à la demande, cache disque et assemblage en mosaïque.

Source par défaut : Esri World Imagery, le fond satellite affiché par la carte, sous licence Esri (Master Agreement).
Le résumé des conditions Esri (tou_summary.pdf, avril 2025) exige l'attribution et interdit de collecter
systématiquement ou de redistribuer les tuiles ; l'usage hors logiciel Esri suppose un abonnement ArcGIS Online.
Esri (blog ArcGIS « World Imagery
available for automated information extraction ») autorise l'extraction automatique d'informations sous conditions :
usage non commercial des données dérivées, compte d'organisation ArcGIS, zone exportée en paquet de tuiles, au plus
150 000 tuiles. Ce prototype académique lit directement les tuiles publiques de la parcelle demandée (quelques dizaines
au plus, limite SAT_MAX_TILES), avec cache local et attribution affichée ; un déploiement réel devra passer par un
compte ArcGIS ou une autre source sous licence (variable OLIVESMART_SAT_TILE_URL).
"""
from __future__ import annotations

import asyncio
import io
import logging
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

from .. import config
from ..common.api_response import WorkerError
from .geo import TILE_SIZE

log = logging.getLogger("olivesmart.live")
USER_AGENT = "OliveSmart-workers"
CONCURRENCY = 8


def _cache_path(z: int, x: int, y: int) -> Path:
    return config.STORAGE_DIR / "tiles" / str(z) / str(x) / f"{y}.jpg"


def _is_placeholder(rgb: np.ndarray) -> bool:
    """Esri renvoie une tuile grise « Map data not yet available » là où il n'a pas d'image à ce zoom."""
    grey = (np.abs(rgb.astype(np.int16) - 204) <= 3).all(axis=2)
    return grey.mean() > 0.9


async def _fetch(client: httpx.AsyncClient, sem: asyncio.Semaphore, z: int, x: int, y: int) -> np.ndarray | None:
    path = _cache_path(z, x, y)
    if path.exists():
        try:
            return _decode(path.read_bytes())
        except OSError:
            path.unlink(missing_ok=True)            # fichier de cache abîmé : on retélécharge
    url = config.SAT_TILE_URL.format(z=z, x=x, y=y)
    async with sem:
        try:
            r = await client.get(url)
        except httpx.HTTPError as exc:
            log.warning("Tuile %s/%s/%s : %s", z, x, y, exc)
            raise WorkerError(502, "SATELLITE_UNAVAILABLE",
                              "Le fond satellite ne répond pas. Vérifiez la connexion Internet puis relancez.") from exc
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise WorkerError(502, "SATELLITE_UNAVAILABLE", f"Le fond satellite a répondu {r.status_code}.")
    try:
        rgb = _decode(r.content)                    # décodée avant d'être mise en cache : pas de page HTML en cache
    except OSError as exc:
        raise WorkerError(502, "SATELLITE_UNAVAILABLE",
                          "Le fond satellite a renvoyé autre chose qu'une image (réseau filtré ou portail Wi-Fi ?).") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(r.content)
    tmp.replace(path)
    return rgb


def _decode(data: bytes) -> np.ndarray | None:
    """Tuile RVB, ou None pour la tuile grise « pas d'image à ce zoom ». OSError si ce n'est pas une image."""
    rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    return None if _is_placeholder(rgb) else rgb


async def fetch_mosaic(z: int, tx0: int, ty0: int, tx1: int, ty1: int) -> tuple[np.ndarray, np.ndarray]:
    """Mosaïque RGB (H, W, 3) des tuiles [tx0..tx1] x [ty0..ty1] et masque (H, W) des pixels réellement couverts."""
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    mosaic = np.zeros((ny * TILE_SIZE, nx * TILE_SIZE, 3), np.uint8)
    covered = np.zeros((ny * TILE_SIZE, nx * TILE_SIZE), bool)
    sem = asyncio.Semaphore(CONCURRENCY)
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": USER_AGENT}) as client:
        coords = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
        tiles = await asyncio.gather(*(_fetch(client, sem, z, x, y) for x, y in coords))
    for (x, y), rgb in zip(coords, tiles):
        if rgb is None:
            continue
        r0, c0 = (y - ty0) * TILE_SIZE, (x - tx0) * TILE_SIZE
        mosaic[r0:r0 + TILE_SIZE, c0:c0 + TILE_SIZE] = rgb
        covered[r0:r0 + TILE_SIZE, c0:c0 + TILE_SIZE] = True
    return mosaic, covered


# --------------------------------------------------------------------------- date et source de l'image affichée
_metadata_layer: str | None = None
METADATA_TIMEOUT_S = 25.0       # le service de métadonnées d'Esri met souvent plus de 10 s à répondre
_metadata_cache: dict[tuple[float, float], dict | None] = {}


async def _metadata_layer_url(client: httpx.AsyncClient) -> str | None:
    """Couche de métadonnées de World Imagery qui décrit l'image servie au zoom de la détection.

    Esri publie un service par version de la carte (ex. World_Imagery_Metadata_2026_r12) et une couche par échelle :
    on prend le dernier service, puis la couche dont la plage d'échelles contient celle du zoom utilisé.
    """
    global _metadata_layer
    if _metadata_layer is not None:
        return _metadata_layer or None
    service = config.SAT_METADATA_URL
    if not service:
        r = await client.get(config.SAT_METADATA_ROOT, params={"f": "json"})
        names = sorted(x["name"] for x in r.json().get("services", []) if x["name"].startswith("World_Imagery_Metadata_20"))
        service = f"{config.SAT_METADATA_ROOT}/{names[-1]}/MapServer" if names else ""
    layer = ""
    if service:
        scale = 591657527.591555 / 2 ** config.SAT_ZOOM
        r = await client.get(f"{service}/layers", params={"f": "json"})
        for lyr in r.json().get("layers", []):
            lo, hi = lyr.get("maxScale") or 0, lyr.get("minScale") or float("inf")
            if lo <= scale <= hi:
                layer = f"{service}/{lyr['id']}"
                break
    _metadata_layer = layer
    return layer or None


async def _imagery_metadata(lon: float, lat: float) -> dict | None:
    async with httpx.AsyncClient(timeout=METADATA_TIMEOUT_S, headers={"User-Agent": USER_AGENT}) as client:
        layer = await _metadata_layer_url(client)
        if not layer:
            return None
        r = await client.get(f"{layer}/query", params={
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "outFields": "SRC_DATE,SRC_DESC,NICE_DESC,SRC_RES,SRC_ACC",
            "returnGeometry": "false", "f": "json"})
        features = r.json().get("features", [])
    if not features:
        return None
    a = features[0].get("attributes", {})
    date = str(a.get("SRC_DATE") or "")
    return {"date": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if len(date) == 8 else None,
            "sensor": a.get("SRC_DESC") or None, "provider": a.get("NICE_DESC") or None,
            "resolutionM": _num(a.get("SRC_RES")), "accuracyM": _num(a.get("SRC_ACC"))}


async def imagery_metadata(lon: float, lat: float) -> dict | None:
    """Date, capteur et précision de l'image au point donné ; None si le service ne répond pas à temps.

    Mise en cache par carré d'environ 1 km : une même zone ne réinterroge pas le service."""
    key = (round(lon, 2), round(lat, 2))
    if key in _metadata_cache:
        return _metadata_cache[key]
    try:
        meta = await asyncio.wait_for(_imagery_metadata(lon, lat), METADATA_TIMEOUT_S * 2)
    except (httpx.HTTPError, ValueError, KeyError, asyncio.TimeoutError):
        return None
    _metadata_cache[key] = meta
    return meta


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
