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


def test_gaps_local_grid_two_blocks_of_different_orientation():
    """Deux blocs côte à côte (0° et 35°) : une grille unique ne les décrit pas, la grille locale si."""
    a, ua, va = _grid(nx=14, ny=16, angle_deg=0.0, removed={(7, 8)})
    b, ub, vb = _grid(nx=14, ny=16, angle_deg=35.0, removed={(6, 7)})
    shift = np.array([140.0, 0.0])
    gaps, info = tree_state.find_gaps(np.vstack([a, b + shift]), lambda p: True)
    expected = [7 * ua + 8 * va, 6 * ub + 7 * vb + shift]
    assert info["regular"] and info["regularCells"] >= 2
    for e in expected:
        assert min(np.linalg.norm(g - e) for g in gaps) < 1.0
    assert len(gaps) == 2


def test_missing_row_is_not_a_series_of_gaps():
    """Une rangée entière manquante (chemin) : pas d'arbre de part et d'autre sur les rangées voisines."""
    xy, u, v = _grid(nx=14, ny=12, removed={(i, 6) for i in range(14)})
    gaps, _ = tree_state.find_gaps(xy, lambda p: True)
    assert gaps == []


def test_gap_near_parcel_edge_is_dropped():
    xy, u, v = _grid(removed={(5, 4)})
    hole = 5 * u + 4 * v
    gaps, _ = tree_state.find_gaps(xy, lambda p: True, edge_distance=lambda p: 50.0)
    assert len(gaps) == 1
    # bord de la parcelle à 2 m du nœud : moins d'une demi-maille, l'emplacement n'est pas signalé
    gaps, _ = tree_state.find_gaps(xy, lambda p: True, edge_distance=lambda p: 2.0 if np.linalg.norm(p - hole) < 1 else 50.0)
    assert gaps == []


def test_weak_detection_vetoes_gap_and_lowers_confidence():
    xy, u, v = _grid(removed={(5, 4)})
    hole = 5 * u + 4 * v
    near = tree_state.find_gaps_scored(xy, lambda p: True, weak_xy=hole[None] + [0.5, 0.0])[0]
    assert near == []                                             # petit arbre peut-être là
    mid = tree_state.find_gaps_scored(xy, lambda p: True, weak_xy=hole[None] + [2.5, 0.0])[0]
    far = tree_state.find_gaps_scored(xy, lambda p: True, weak_xy=hole[None] + [30.0, 0.0])[0]
    assert len(mid) == len(far) == 1
    assert 0 <= mid[0]["confidence"] < far[0]["confidence"] <= 1


def test_displaced_crown_is_not_a_gap():
    """Arbre détecté à 2,2 m de son nœud (maille de 5 x 6 m) : centre de couronne décalé, pas un emplacement vide."""
    xy, u, v = _grid(removed={(5, 4)})
    hole = 5 * u + 4 * v
    assert len(tree_state.find_gaps(xy, lambda p: True)[0]) == 1
    shifted = np.vstack([xy, hole + 2.2 * u / np.linalg.norm(u)])
    assert tree_state.find_gaps(shifted, lambda p: True)[0] == []


def _orchard_image(holes=(), dark_holes=(), n=12, step=12, gsd=0.5):
    """Image d'une grille de couronnes sombres sur sol clair ; renvoie l'image et les arbres (m, y vers le nord)."""
    h = w = n * step
    img = np.full((h, w, 3), SOIL, np.uint8)
    yy, xx = np.mgrid[:h, :w]
    trees = []
    for i in range(n):
        for j in range(n):
            cx, cy = step // 2 + step * i, step // 2 + step * j
            if (i, j) in holes:
                continue
            disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= 16
            img[disc] = CROWN
            if (i, j) not in dark_holes:                           # couronne visible mais manquée par le détecteur
                trees.append((cx * gsd, -cy * gsd))
    return img, np.array(trees, float)


def test_soil_likeness_sampler_tells_crown_from_soil():
    img, _ = _orchard_image()
    to_px = lambda p: (p[0] / 0.5, -p[1] / 0.5)                   # noqa: E731
    look = tree_state.soil_likeness_sampler(img, np.ones(img.shape[:2], bool), to_px, 0.5)
    crown, soil = np.array([3.0, -3.0]), np.array([6.0, -6.0])     # centre d'une couronne ; entre quatre couronnes
    assert look(crown) < 0.2 and look(soil) > 0.8


def test_gap_on_a_visible_crown_is_rejected():
    """Nœud sans détection mais couronne sombre sur l'image : arbre manqué par le détecteur, pas un emplacement vide."""
    img, xy = _orchard_image(holes={(5, 5)}, dark_holes={(7, 4)})
    to_px = lambda p: (p[0] / 0.5, -p[1] / 0.5)                   # noqa: E731
    zone = tree_state.ZoneMask(np.ones(img.shape[:2], bool), 0.5, to_px)
    look = tree_state.soil_likeness_sampler(img, zone.mask, to_px, 0.5)
    found, _ = tree_state.find_gaps_scored(xy, zone.contains, edge_distance=zone.edge_distance, look=look)
    assert len(found) == 1
    assert np.linalg.norm(found[0]["xy"] - np.array([33.0, -33.0])) < 1.0     # le vrai trou (5, 5)
    assert found[0]["soil"] > 0.8


def test_zone_mask_edge_distance():
    mask = np.zeros((100, 100), bool)
    mask[10:90, 10:90] = True
    zone = tree_state.ZoneMask(mask, 0.5, lambda p: (p[0] / 0.5, -p[1] / 0.5))
    assert zone.contains(np.array([25.0, -25.0])) and not zone.contains(np.array([2.0, -2.0]))
    assert 19 < zone.edge_distance(np.array([25.0, -25.0])) < 21                 # 40 px du bord = 20 m
    assert zone.edge_distance(np.array([2.0, -2.0])) == 0.0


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


def test_parcel_gaps_are_the_missing_trees(monkeypatch):
    """Les emplacements signalés tombent sur les arbres retirés de la fausse oliveraie et portent une confiance."""
    import asyncio
    origin = {}

    async def fetch(z, tx0, ty0, tx1, ty1):
        origin.update(z=z, tx0=tx0, ty0=ty0)
        return _fake_mosaic(z, tx0, ty0, tx1, ty1)

    async def metadata(lon, lat):
        return None

    monkeypatch.setattr(tiles, "fetch_mosaic", fetch)
    monkeypatch.setattr(tiles, "imagery_metadata", metadata)
    events = asyncio.run(_events(_square()))
    done = next(e for e in events if e["type"] == "done")
    assert done["gaps"]
    holes = [geo.global_px_to_lonlat(np.array([origin["tx0"] * 256 + 6 + 12 * i]),
                                     np.array([origin["ty0"] * 256 + 6 + 12 * j]), origin["z"]) for i, j in MISSING]
    for g in done["gaps"]:
        assert g["state"] == "MISSING" and 0 <= g["confidence"] <= 1
        d = min(geo.metres_between(g["lon"], g["lat"], float(lon[0]), float(lat[0])) for lon, lat in holes)
        assert d < 2.0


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


def _flight_frames(q=0.92, n_frames=8, step=8.0):
    """Vol simulé le long d'un verger 6 x 6 m : chaque photo voit les arbres à moins de 25 x 18 m de son centre, avec
    des distances fausses du facteur q (hauteur relative du drone fausse, comme sur le vol réel)."""
    trees = [(6.0 * i, 6.0 * j) for i in range(-6, 6 + n_frames * 2) for j in range(-5, 6)]
    frames = []
    for k in range(n_frames):
        ge, gn = k * step, 0.0
        seen = [(e, n) for e, n in trees if abs(e - ge) < 25 and abs(n - gn) < 18]
        found = []
        for e, n in seen:
            de, dn = ge + q * (e - ge), gn + q * (n - gn)
            dlat, dlon = _metres_to_deg(de, dn)
            found.append(_tree(LAT + dlat, LON + dlon))
        clat, clon = _metres_to_deg(ge, gn)
        frames.append((found, (LAT + clat, LON + clon), seen))
    return frames


def test_flight_scale_is_estimated_and_trees_are_not_duplicated():
    s = drone.FlightSession("t")
    distinct = set()
    for found, centre, seen in _flight_frames():
        s.align(found, centre, (25.0, 18.0, 0.0))
        s.merge(found)
        distinct |= set(seen)
    assert abs(abs(s.scale) - 1 / 0.92) < 0.02
    assert len(s.trees) == len(distinct)


def test_flight_one_to_one_keeps_two_detections_of_one_frame_apart():
    s = drone.FlightSession("t")
    s.merge([_tree(LAT, LON)])
    d1, d2 = _metres_to_deg(0.3, 0.0), _metres_to_deg(-1.6, 0.0)
    assert s.merge([_tree(LAT + d1[0], LON + d1[1]), _tree(LAT + d2[0], LON + d2[1])]) == 1
    assert len(s.trees) == 2 and sorted(t["views"] for t in s.trees) == [1, 2]


def test_flight_rarely_seen_tree_is_not_published():
    s = drone.FlightSession("t")
    s.merge([_tree(LAT, LON)])
    s.trees[0]["_cover"] = 6                     # couvert par six photos, détecté une seule fois
    assert s.public_trees() == []
    s.trees[0]["_cover"] = 3
    assert len(s.public_trees()) == 1 and "_obs" not in s.public_trees()[0]


def test_flight_prefers_measurements_of_an_uncut_crown():
    s = drone.FlightSession("t")
    cut = dict(_tree(LAT, LON, score=0.95), areaM2=2.0, partial=True)
    s.merge([cut])
    assert s.trees[0]["partial"]
    s.merge([dict(_tree(LAT, LON, score=0.6), areaM2=11.0)])
    assert not s.trees[0]["partial"] and s.trees[0]["areaM2"] == 11.0


def test_flight_states_skip_cut_crowns():
    trees = [dict(_tree(LAT, LON), areaM2=10.0 + 0.1 * k, greenness=0.1 + 0.001 * k) for k in range(12)]
    trees.append(dict(_tree(LAT, LON), areaM2=0.5, partial=True))
    ref = drone.assign_flight_states(trees)
    assert trees[-1]["state"] == "UNKNOWN" and trees[-1]["reasons"] == ["Couronne coupée par le bord de la photo."]
    assert 10.0 <= ref["medianAreaM2"] <= 11.2                         # la couronne coupée n'entre pas dans la médiane
    assert all(t["state"] != "UNKNOWN" for t in trees[:-1])


def test_process_frame_flags_crowns_cut_by_the_edge(monkeypatch):
    boxes = [{"cx": 30.0, "cy": 100.0, "box": [0.0, 60.0, 60.0, 140.0], "score": 0.9},
             {"cx": 400.0, "cy": 300.0, "box": [350.0, 250.0, 450.0, 350.0], "score": 0.9}]
    for b in boxes:
        x1, y1, x2, y2 = b["box"]
        b["contour"] = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float)
        b["area_px"] = math.pi / 4 * (x2 - x1) * (y2 - y1)
    monkeypatch.setattr(drone, "detect_crowns", lambda model, rgb: [dict(b) for b in boxes])
    frame = drone.Frame(np.full((600, 800, 3), 120, np.uint8), geo.DronePose(LAT, LON, 61.0, 0.0), None, 0.017)
    r = drone.process_frame(object(), frame, drone.FlightSession("t"))
    assert [b["partial"] for b in r["boxes"]] == [True, False]
    cut = [t for t in r["trees"] if t["partial"]]
    assert len(cut) == 1 and cut[0]["state"] == "UNKNOWN"


@pytest.mark.parametrize("gsd", [0.0166, 0.0174])
def test_process_frame_near_model_scale_keeps_pixel_coordinates(monkeypatch, gsd):
    """Image à moins de 5 % de 1,7 cm/px : non redimensionnée, donc boîtes et positions non mises à l'échelle."""
    box = {"cx": 700.0, "cy": 500.0, "box": [650.0, 450.0, 750.0, 550.0], "score": 0.9,
           "contour": np.array([[650, 450], [750, 450], [750, 550], [650, 550]], float), "area_px": 7854.0}
    monkeypatch.setattr(drone, "detect_crowns", lambda model, rgb: [dict(box)])
    frame = drone.Frame(np.full((600, 800, 3), 120, np.uint8), geo.DronePose(LAT, LON, 61.0, 0.0), None, gsd)
    r = drone.process_frame(object(), frame, None)
    assert r["boxes"][0]["box"] == [650.0, 450.0, 750.0, 550.0]
    expected = drone.locate_crowns([dict(box, area_m2=1.0, greenness=0.0)], 1.0, frame.pose, gsd, 800, 600)[0]
    assert r["trees"][0]["lat"] == expected["lat"] and r["trees"][0]["lon"] == expected["lon"]


def test_too_many_active_flights_is_429(monkeypatch):
    monkeypatch.setattr(drone, "_sessions", {})
    monkeypatch.setattr(drone, "MAX_SESSIONS", 2)
    first = drone.new_session()
    drone.new_session()
    with pytest.raises(WorkerError) as exc:
        drone.new_session()
    assert exc.value.status == 429 and exc.value.code == "TOO_MANY_FLIGHTS"
    first.updated -= drone.SESSION_ACTIVE_S + 1                          # vol inactif : il peut être évincé
    drone.new_session()
    assert first.id not in drone._sessions


def test_gps_position_rejects_corrupted_values():
    assert drone._gps_position({1: "N", 2: (float("nan"), 0.0, 0.0), 3: "E", 4: (5.0, 0.0, 0.0)}) == (None, None)
    assert drone._gps_position({1: "N", 2: (33.0, 0.0, 0.0), 3: "E", 4: (5.0,)}) == (None, None)
    frame = drone.read_frame(_jpeg_with_exif(lat=95.0), height_m=61.0, yaw_deg=0.0)
    assert frame.pose is None


def test_read_frame_unknown_camera_uses_35mm_focal():
    img = Image.new("RGB", (800, 600), SOIL)
    exif = Image.Exif()
    exif[0x0110] = "INCONNU"
    exif.get_ifd(0x8769)[0xA405] = 24
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (33.0, 53.0, 0.0), "W", (5.0, 25.0, 0.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    frame = drone.read_frame(buf.getvalue(), height_m=60.0, yaw_deg=0.0)
    assert frame.camera is None and abs(frame.gsd_m - 60.0 * 36 / (24 * 800)) < 1e-9


def _replay_events(monkeypatch, tmp_path, process):
    import asyncio

    from app.live import replay
    good, bad = tmp_path / "a.jpg", tmp_path / "b.jpg"
    good.write_bytes(_jpeg_with_exif())
    bad.write_bytes(b"pas une image")
    monkeypatch.setattr(replay, "demo_photos", lambda: [bad, good])
    monkeypatch.setattr(drone, "process_frame", process)

    async def collect():
        return [e async for e in replay.replay(object(), None)]
    return asyncio.run(collect())


def test_replay_skips_unreadable_photo(monkeypatch, tmp_path):
    fake = {"detectionMs": 5, "count": 0, "boxes": [], "georeferenced": False}
    events = _replay_events(monkeypatch, tmp_path, lambda model, frame, session, v2=None: dict(fake))
    assert [e["type"] for e in events] == ["start", "skipped", "frame", "done"]
    assert events[-1]["frames"] == 1 and events[-1]["skipped"] == 1


def test_replay_always_ends_with_an_event(monkeypatch, tmp_path):
    def boom(model, frame, session, v2=None):
        raise RuntimeError("panne")
    events = _replay_events(monkeypatch, tmp_path, boom)
    assert events[-1]["type"] == "error" and events[-1]["code"] == "REPLAY_FAILED"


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


def test_parcel_tree_on_block_seam_is_kept_once(fake_satellite):
    """Un arbre sur la frontière de deux blocs, vu avec un centre décalé de quelques pixels par chaque fenêtre
    (vers le bas depuis le bloc du haut, vers le haut depuis celui du bas), est compté une fois, pas zéro ni deux."""
    import asyncio
    from app.live import sat_yolo

    def count(shift):
        def biased(rgb, gsd):
            h, w = rgb.shape[:2]
            crowns = parcel.opencv_detector(rgb, gsd)
            for cr in crowns:
                cr["cy"] += shift if cr["cy"] > h / 2 else -shift
                cr["cx"] += shift if cr["cx"] > w / 2 else -shift
                cr["score"] = 0.9
            return crowns

        model = sat_yolo.SatYolo(session=None, threshold=0.5, tile=500, size=1024)
        original = parcel.detector_for
        parcel.detector_for = lambda m: (biased, "test")
        try:
            events = asyncio.run(_events(_square(400.0), model))
        finally:
            parcel.detector_for = original
        return next(e for e in events if e["type"] == "done")["summary"]["trees"]

    # sans la tolérance de frontière : 4 356 arbres au lieu de 4 489 (une rangée perdue le long de chaque frontière) ;
    # avec : au plus quelques doublons aux coins où quatre blocs se touchent (décalage exagéré dans les deux axes)
    reference, shifted = count(0.0), count(2.5)
    assert abs(shifted - reference) <= 3, (shifted, reference)


def test_process_frame_uses_drone_detector_when_loaded(monkeypatch):
    from app.live import drone_v4
    calls = {}

    def fake_detect(session, rgb, threshold, scale=None, cfg=None, **kw):
        calls["scale"] = scale
        return {"boxes": np.array([[10.0, 10.0, 50.0, 50.0]]), "scores": np.array([0.9]), "scale": 1.0}
    monkeypatch.setattr(drone_v4, "detect_frame", fake_detect)
    monkeypatch.setattr(drone, "detect_crowns", lambda *a: pytest.fail("la v1 ne doit pas servir"))
    v2 = drone_v4.ModelV3(object(), 0.5, drone_v4.ScaleConfig())
    frame = drone.Frame(np.zeros((200, 300, 3), np.uint8), None, None, None)
    r = drone.process_frame(None, frame, None, v2)
    assert r["count"] == 1 and calls["scale"] is None          # résolution inconnue : échelle estimée
    assert "estimée" in r["warning"]


def test_video_frame_unknown_video_is_404():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        r = client.post("/live/drone/videos/inconnue/frames", content=b"x")
        assert r.status_code in (404, 503)
        if client.app.state.yolo_v2 is not None:
            assert r.status_code == 404
            vid = client.post("/live/drone/videos").json()["data"]["videoId"]
            assert vid
