"""Tests de la détection en direct (app/live) sur des données synthétiques : aucun accès réseau.

Les tuiles satellite et le service de métadonnées d'Esri sont remplacés par une fausse oliveraie dessinée :
une grille de couronnes vertes tous les 12 px (environ 6 m à 0,5 m/px), avec quelques arbres retirés.
"""
import io
import json
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.common.api_response import WorkerError
from app.live import drone, geo, parcel, tiles, tree_state
from app.main import app

LAT, LON = 33.8884, -5.4228                       # Meknès
SOIL, CROWN = (196, 168, 130), (62, 92, 48)


# --------------------------------------------------------------------------- géographie
def test_web_mercator_round_trip():
    x, y = geo.lonlat_to_global_px(LON, LAT, 18)
    lon, lat = geo.global_px_to_lonlat(np.array([x]), np.array([y]), 18)
    assert abs(lon[0] - LON) < 1e-9 and abs(lat[0] - LAT) < 1e-9


def test_ground_resolution_zoom18_meknes_is_about_half_a_metre():
    assert 0.48 < geo.ground_resolution_m(LAT, 18) < 0.51


def test_metres_between_one_hundredth_degree_latitude():
    assert abs(geo.metres_between(LON, LAT, LON, LAT + 0.01) - 1113) < 5


def test_drone_gsd_phantom4_at_61m():
    cam = geo.CAMERAS["FC6310R"]
    gsd = geo.drone_gsd_m(geo.DronePose(LAT, LON, 61.0, 0.0), cam, 5472)
    assert abs(gsd - 61.0 * 13.2 / (8.8 * 5472)) < 1e-9          # environ 1,67 cm


@pytest.mark.parametrize("yaw, east, north", [(0, 0, 1), (90, 1, 0), (180, 0, -1), (-90, -1, 0)])
def test_drone_image_top_points_to_yaw(yaw, east, north):
    pose = geo.DronePose(LAT, LON, 50.0, yaw)
    w, h = 1000, 800
    lon, lat = geo.drone_px_to_lonlat(np.array([w / 2]), np.array([h / 2 - 100]), pose, 0.01, w, h)  # 1 m vers le haut
    de = (lon[0] - LON) * math.pi / 180 * geo.EARTH_RADIUS_M * math.cos(math.radians(LAT))
    dn = (lat[0] - LAT) * math.pi / 180 * geo.EARTH_RADIUS_M
    assert abs(de - east) < 0.02 and abs(dn - north) < 0.02


# --------------------------------------------------------------------------- états des arbres
def _trees(n=30, area=12.0, green=0.10):
    return [{"areaM2": area, "greenness": green} for _ in range(n)]


def test_states_need_ten_trees():
    trees = _trees(5)
    tree_state.assign_states(trees)
    assert {t["state"] for t in trees} == {"UNKNOWN"}


def test_states_relative_to_parcel_median():
    trees = _trees(30)
    for i, t in enumerate(trees):
        t["greenness"] = 0.10 + 0.002 * (i % 5)                  # dispersion normale
    trees[0]["areaM2"] = 8.0                                     # 33 % plus petite : à surveiller
    trees[1]["areaM2"] = 4.0                                     # 67 % plus petite : clairsemée
    trees[2]["greenness"] = 0.0                                  # beaucoup moins verte : clairsemée
    tree_state.assign_states(trees)
    assert trees[0]["state"] == "WATCH" and "plus petite" in trees[0]["reasons"][0]
    assert trees[1]["state"] == "WEAK"
    assert trees[2]["state"] == "WEAK" and any("moins verte" in r for r in trees[2]["reasons"])
    assert sum(t["state"] == "VIGOROUS" for t in trees) == 27


def test_vegetation_threshold_is_clipped():
    soil = np.full((50, 50, 3), SOIL, np.uint8)
    assert 0.05 <= tree_state.vegetation_threshold(soil) <= 0.15


def _grid(nx=12, ny=10, dx=6.0, dy=5.0, angle_deg=20.0, removed=()):
    a = math.radians(angle_deg)
    u, v = np.array([math.cos(a), math.sin(a)]) * dx, np.array([-math.sin(a), math.cos(a)]) * dy
    pts = [i * u + j * v for i in range(nx) for j in range(ny) if (i, j) not in removed]
    return np.array(pts), u, v


def test_lattice_recovers_planting_grid():
    xy, u, v = _grid()
    v1, v2 = tree_state.lattice(xy)
    lengths = sorted([np.linalg.norm(v1), np.linalg.norm(v2)])
    assert abs(lengths[0] - 5.0) < 0.2 and abs(lengths[1] - 6.0) < 0.2


def test_gaps_inside_rows_only():
    xy, u, v = _grid(removed={(5, 4), (7, 6)})
    gaps, info = tree_state.find_gaps(xy, lambda p: True)
    assert info["regular"]
    expected = [5 * u + 4 * v, 7 * u + 6 * v]
    assert len(gaps) == 2
    for e in expected:
        assert min(np.linalg.norm(g - e) for g in gaps) < 0.5


def test_no_gaps_on_irregular_planting():
    rng = np.random.default_rng(0)
    gaps, info = tree_state.find_gaps(rng.uniform(0, 80, (120, 2)), lambda p: True)
    assert gaps == [] and not info["regular"]


# --------------------------------------------------------------------------- parcelle (tuiles simulées)
MISSING = {(8, 8), (11, 5)}                       # positions de la grille sans arbre


def _fake_mosaic(z, tx0, ty0, tx1, ty1):
    h, w = (ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256
    rng = np.random.default_rng(1)
    img = (np.array(SOIL) + rng.integers(-6, 7, (h, w, 3))).clip(0, 255).astype(np.uint8)
    yy, xx = np.mgrid[:h, :w]
    for i in range(w // 12):
        for j in range(h // 12):
            if (i, j) in MISSING:
                continue
            cx, cy = 6 + 12 * i, 6 + 12 * j
            disc = (xx[cy - 6:cy + 7, cx - 6:cx + 7] - cx) ** 2 + (yy[cy - 6:cy + 7, cx - 6:cx + 7] - cy) ** 2 <= 16
            img[cy - 6:cy + 7, cx - 6:cx + 7][disc] = CROWN
    return img, np.ones((h, w), bool)


@pytest.fixture()
def fake_satellite(monkeypatch):
    async def fetch(z, tx0, ty0, tx1, ty1):
        return _fake_mosaic(z, tx0, ty0, tx1, ty1)

    async def metadata(lon, lat):
        return {"date": "2025-06-23", "sensor": "WV03", "provider": "Vantor", "resolutionM": 0.31, "accuracyM": 5.0}

    monkeypatch.setattr(tiles, "fetch_mosaic", fetch)
    monkeypatch.setattr(tiles, "imagery_metadata", metadata)


def _square(size_m=120.0, lat=LAT, lon=LON):
    dlat = size_m / 111_320
    dlon = dlat / math.cos(math.radians(lat))
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + dlon, lat], [lon + dlon, lat + dlat],
                                                [lon, lat + dlat], [lon, lat]]]}


async def _events(geometry, model=None):
    return [e async for e in parcel.detect_parcel(geometry, model)]


def test_parcel_stream_finds_the_orchard(fake_satellite):
    import asyncio
    events = asyncio.run(_events(_square()))
    kinds = [e["type"] for e in events]
    assert kinds[0] == "start" and kinds[1] == "imagery" and "trees" in kinds and "done" in kinds
    # date de l'image : dans imagery si le service a déjà répondu, sinon dans un événement metadata après done
    meta = events[1]["metadata"] or next(e for e in events if e["type"] == "metadata")["metadata"]
    assert meta["date"] == "2025-06-23"
    done = next(e for e in events if e["type"] == "done")
    n = done["summary"]["trees"]
    area = events[0]["areaHa"]
    # environ 1 arbre pour 36 m² (grille de 12 px à environ 0,5 m) : 1,44 ha -> environ 400 arbres
    expected = area * 10_000 / (12 * geo.ground_resolution_m(LAT, 18)) ** 2
    assert 0.8 * expected < n < 1.1 * expected
    assert done["summary"]["grid"]["regular"]
    assert done["summary"]["counts"]["VIGOROUS"] > 0.8 * n


def test_parcel_detector_box_on_image_edge(fake_satellite):
    """Une couronne dont le centre tombe exactement sur le bord droit de la mosaïque ne doit pas casser le flux."""
    import asyncio
    from app.live import sat_yolo

    def edge_detector(rgb, gsd):
        h, w = rgb.shape[:2]
        return [{"cx": float(w), "cy": h / 2, "contour": np.array([[w - 8, h / 2 - 4], [w, h / 2 - 4], [w, h / 2 + 4],
                                                                     [w - 8, h / 2 + 4]], float),
                 "area_px": 50.0, "score": 0.9}]

    model = sat_yolo.SatYolo(session=None, threshold=0.5, tile=500, size=1024)
    original = parcel.detector_for
    parcel.detector_for = lambda m: (edge_detector, "test")
    try:
        events = asyncio.run(_events(_square(), model))
    finally:
        parcel.detector_for = original
    assert any(e["type"] == "done" for e in events), events[-1]


def test_parcel_rejects_bad_geometry():
    import asyncio
    events = asyncio.run(_events({"type": "Point", "coordinates": [LON, LAT]}))
    assert events[-1]["type"] == "error" and events[-1]["code"] == "INVALID_GEOMETRY"


def test_parcel_rejects_huge_area():
    import asyncio
    events = asyncio.run(_events(_square(size_m=2000)))          # 400 ha
    assert events[-1]["code"] == "PARCEL_TOO_LARGE"


def test_parcel_without_imagery(monkeypatch):
    import asyncio

    async def empty(z, tx0, ty0, tx1, ty1):
        img, cov = _fake_mosaic(z, tx0, ty0, tx1, ty1)
        return img, np.zeros_like(cov)

    async def no_meta(lon, lat):
        return None

    monkeypatch.setattr(tiles, "fetch_mosaic", empty)
    monkeypatch.setattr(tiles, "imagery_metadata", no_meta)
    events = asyncio.run(_events(_square()))
    assert events[-1]["code"] == "SATELLITE_NO_DATA"


# --------------------------------------------------------------------------- drone
def _jpeg_with_exif(model=b"FC6310R\x00", lat=LAT, lon=LON, size=(800, 600)):
    img = Image.new("RGB", size, SOIL)
    exif = Image.Exif()
    exif[0x0110] = model.decode("latin-1")

    def dms(x):
        x = abs(x)
        d = int(x); m = int((x - d) * 60); s = (x - d - m / 60) * 3600
        return (float(d), float(m), round(s, 4))

    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = ("N" if lat >= 0 else "S"), dms(lat)
    gps[3], gps[4] = ("E" if lon >= 0 else "W"), dms(lon)
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_read_frame_parses_padded_camera_model_and_gps():
    frame = drone.read_frame(_jpeg_with_exif(), height_m=61.0, yaw_deg=30.0)
    assert frame.camera is geo.CAMERAS["FC6310R"]
    assert frame.pose is not None and abs(frame.pose.lat - LAT) < 1e-5 and abs(frame.pose.lon - LON) < 1e-5
    assert abs(frame.gsd_m - 61.0 * 13.2 / (8.8 * 800)) < 1e-9


def test_read_frame_rejects_non_image():
    with pytest.raises(WorkerError) as exc:
        drone.read_frame(b"not an image")
    assert exc.value.code == "UNSUPPORTED_IMAGE"


def _tree(lat, lon, score=0.8):
    return {"lat": lat, "lon": lon, "areaM2": 10.0, "radiusM": 1.8, "greenness": 0.1, "score": score}


def _metres_to_deg(de, dn):
    k = math.pi / 180 * geo.EARTH_RADIUS_M
    return dn / k, de / (k * math.cos(math.radians(LAT)))


def test_flight_merges_same_tree_seen_twice():
    s = drone.FlightSession("t")
    assert s.merge([_tree(LAT, LON)]) == 1
    dlat, dlon = _metres_to_deg(1.0, 0.0)
    assert s.merge([_tree(LAT + dlat, LON + dlon)]) == 0                 # 1 m plus loin : le même arbre
    dlat, dlon = _metres_to_deg(6.0, 0.0)
    assert s.merge([_tree(LAT + dlat, LON + dlon)]) == 1                 # 6 m : un autre arbre
    assert s.trees[0]["views"] == 2 and len(s.trees) == 2


def test_flight_alignment_removes_gps_shift():
    s = drone.FlightSession("t")
    grid = [(6.0 * i, 6.0 * j) for i in range(5) for j in range(4)]
    s.merge([_tree(LAT + _metres_to_deg(e, n)[0], LON + _metres_to_deg(e, n)[1]) for e, n in grid])
    shifted = [_tree(LAT + _metres_to_deg(e + 1.5, n - 1.0)[0], LON + _metres_to_deg(e + 1.5, n - 1.0)[1])
               for e, n in grid]
    shift = s.align(shifted)
    assert shift is not None and abs(shift[0] + 1.5) < 0.05 and abs(shift[1] - 1.0) < 0.05
    assert s.merge(shifted) == 0


def test_unknown_flight_is_404():
    with pytest.raises(WorkerError) as exc:
        drone.get_session("inconnu")
    assert exc.value.status == 404


# --------------------------------------------------------------------------- API
@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", (tmp_path / "storage").resolve())
    with TestClient(app) as c:
        yield c


def test_api_parcel_detection_streams_ndjson(client, fake_satellite):
    r = client.post("/live/parcel-detection", json={"geometry": _square()})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in r.text.splitlines() if line]
    assert events[0]["type"] == "start" and any(e["type"] == "done" for e in events)


def test_api_drone_flight_and_frame(client):
    flight = client.post("/live/drone/flights").json()["data"]["flightId"]
    # image de 800 px : GSD forcée à 1,7 cm (celle d'entraînement), sinon 61 m donneraient 11 cm/px
    r = client.post(f"/live/drone/frames?flightId={flight}&heightM=61&yawDeg=0&gsdCm=1.7", content=_jpeg_with_exif(),
                    headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["georeferenced"] and data["flight"]["frames"] == 1 and len(data["footprint"]["coordinates"][0]) == 5


def test_api_drone_frame_incompatible_resolution(client):
    r = client.post("/live/drone/frames?heightM=61&yawDeg=0", content=_jpeg_with_exif(),
                    headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INCOMPATIBLE_RESOLUTION"


def test_api_drone_frame_empty_body(client):
    r = client.post("/live/drone/frames", content=b"")
    assert r.status_code == 400
