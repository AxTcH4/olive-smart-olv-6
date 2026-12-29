"""Cas limites de la détection en direct relevés en revue : coordonnées hors limites, emprise démesurée, cache de
tuiles, taille d'image. Aucun accès réseau."""
import asyncio
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.common.api_response import WorkerError
from app.live import parcel, tiles
from app.main import app


def _events(geometry):
    async def run():
        return [e async for e in parcel.detect_parcel(geometry, None)]
    return asyncio.run(run())


@pytest.mark.parametrize("ring", [
    [[-5.42, 95.0], [-5.41, 95.0], [-5.41, 95.01], [-5.42, 95.01], [-5.42, 95.0]],      # latitude impossible
    [[33.88, -5.42], [33.89, -5.42], [33.89, -5.41], [33.88, -5.41], [33.88, -5.42]],    # lat/lon inversés : valide
])
def test_coordinates_outside_web_mercator(ring):
    events = _events({"type": "Polygon", "coordinates": [ring]})
    if ring[0][1] > 85:
        assert events[-1]["code"] == "INVALID_GEOMETRY"
    else:                                   # (33.88 E, -5.42 S) existe : ce n'est pas une erreur de géométrie
        assert events[0]["type"] in ("start", "error")


def test_thin_polygon_is_refused_before_downloading(monkeypatch):
    called = []

    async def fetch(*args):
        called.append(args)
        raise AssertionError("aucune tuile ne doit être demandée")

    monkeypatch.setattr(tiles, "fetch_mosaic", fetch)
    lat = 33.9
    sliver = [[-5.5, lat], [-5.3, lat + 0.2], [-5.29999, lat + 0.2], [-5.5, lat]]
    events = _events({"type": "Polygon", "coordinates": [sliver]})
    assert events[-1]["code"] == "PARCEL_TOO_LARGE" and not called


def test_non_image_tile_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)

    class Response:
        status_code = 200
        content = b"<html>portail wifi</html>"

    class Client:
        async def get(self, url):
            return Response()

    with pytest.raises(WorkerError) as exc:
        asyncio.run(tiles._fetch(Client(), asyncio.Semaphore(1), 18, 1, 2))
    assert exc.value.code == "SATELLITE_UNAVAILABLE"
    assert not tiles._cache_path(18, 1, 2).exists()


def test_frame_too_large_refused_from_header():
    with TestClient(app) as c:
        r = c.post("/live/drone/frames", content=b"x", headers={"Content-Length": str(50 * 1024 * 1024)})
    assert r.status_code in (400, 413)


def test_tile_limit_matches_area_limit():
    # 100 ha en carré au zoom 18 à 34° de latitude tient largement sous la limite de tuiles
    side_px = math.sqrt(config.SAT_MAX_AREA_HA * 10_000) / 0.5 + 2 * 10 / 0.5
    assert (side_px / 256 + 1) ** 2 < config.SAT_MAX_TILES
