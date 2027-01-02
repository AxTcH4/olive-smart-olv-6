"""Tests de la comparaison de deux dates (app/live/wayback.py, app/live/compare.py), sans accès réseau.

Les archives d'Esri sont simulées : une oliveraie dessinée (couronnes tous les 12 px, environ 6 m), avec des
bâtiments et une route qui rendent le recalage non ambigu. L'image « récente » est la même scène décalée de
quelques pixels (les images d'Esri sont annoncées à ±5 m), avec quelques arbres retirés.
"""
import asyncio
import json
import math

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.common.api_response import WorkerError
from app.live import compare, geo, wayback
from app.main import app

LAT, LON = 33.8884, -5.4228
SOIL, CROWN, ROOF, ROAD = (196, 168, 130), (62, 92, 48), (120, 110, 105), (225, 220, 210)
SHIFT_PX = (5, -4)                     # contenu de l'image ancienne en p : dans l'image récente en p + SHIFT_PX
Z = 18


def _square(size_m=120.0, lat=LAT, lon=LON):
    dlat = size_m / 111_320
    dlon = dlat / math.cos(math.radians(lat))
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + dlon, lat], [lon + dlon, lat + dlat],
                                                [lon, lat + dlat], [lon, lat]]]}


def _centre_px(geometry):
    ring = np.array(geometry["coordinates"][0][:4])
    return geo.lonlat_to_global_px(float(ring[:, 0].mean()), float(ring[:, 1].mean()), Z)


CX, CY = _centre_px(_square())
I0, J0 = round((CX - 6) / 12), round((CY - 6) / 12)
REMOVED = {(I0, J0), (I0 + 3, J0 + 2), (I0 - 4, J0 + 1)}          # arbres arrachés entre les deux dates


def _scene(tx0, ty0, tx1, ty1, offset=(0, 0), removed=frozenset()):
    """Scène en pixels globaux, translatée de `offset` (px) ; renvoie la mosaïque des tuiles demandées."""
    ox, oy = tx0 * 256 - offset[0], ty0 * 256 - offset[1]           # pixel global de la scène au coin de la mosaïque
    h, w = (ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256
    rng = np.random.default_rng(1)
    img = (np.array(SOIL) + rng.integers(-6, 7, (h, w, 3))).clip(0, 255).astype(np.uint8)
    yy, xx = np.mgrid[:h, :w]
    for i in range(ox // 12, (ox + w) // 12 + 1):
        for j in range(oy // 12, (oy + h) // 12 + 1):
            if (i, j) in removed:
                continue
            cx, cy = 12 * i + 6 - ox, 12 * j + 6 - oy
            if not (6 <= cx < w - 6 and 6 <= cy < h - 6):
                continue
            disc = (xx[cy - 6:cy + 7, cx - 6:cx + 7] - cx) ** 2 + (yy[cy - 6:cy + 7, cx - 6:cx + 7] - cy) ** 2 <= 16
            img[cy - 6:cy + 7, cx - 6:cx + 7][disc] = CROWN
    # éléments non périodiques (fixés en coordonnées globales) : bâtiments et une route en biais
    brng = np.random.default_rng(7)
    for _ in range(40):
        bx, by = int(CX + brng.integers(-500, 500)) - ox, int(CY + brng.integers(-500, 500)) - oy
        bw, bh = brng.integers(10, 30, 2)
        img[max(by, 0):max(by + bh, 0), max(bx, 0):max(bx + bw, 0)] = ROOF
    road = np.abs((xx + ox - CX) * 0.3 - (yy + oy - CY) - 180) < 3
    img[road] = ROAD
    return img


def _fake_fetch(release, z, tx0, ty0, tx1, ty1):
    after = release == 2
    img = _scene(tx0, ty0, tx1, ty1, SHIFT_PX if after else (0, 0), REMOVED if after else frozenset())
    eff = np.full((ty1 - ty0 + 1, tx1 - tx0 + 1), release, np.int64)
    return img, np.ones(img.shape[:2], bool), eff


VERSIONS = [
    {"releaseNum": 2, "releaseDate": "2026-05-28", "title": "World Imagery (Wayback 2026-05-28)",
     "captureDate": "2025-06-23", "sensor": "WV03", "provider": "Vantor", "resolutionM": 0.31, "accuracyM": 5.0,
     "sameImageAs": None},
    {"releaseNum": 3, "releaseDate": "2025-01-10", "title": "World Imagery (Wayback 2025-01-10)",
     "captureDate": "2023-04-11", "sensor": "WV02", "provider": "Maxar", "resolutionM": 0.5, "accuracyM": 5.0,
     "sameImageAs": 1},
    {"releaseNum": 1, "releaseDate": "2023-08-31", "title": "World Imagery (Wayback 2023-08-31)",
     "captureDate": "2023-04-11", "sensor": "WV02", "provider": "Maxar", "resolutionM": 0.5, "accuracyM": 5.0,
     "sameImageAs": None},
]


@pytest.fixture()
def fake_wayback(monkeypatch):
    # scène dessinée analysée par OpenCV : on autorise ici l'affirmation des disparus pour tester la chaîne entière
    monkeypatch.setattr(compare, "ASSERT_WITH_OPENCV", True)
    async def versions_at(lon, lat, z=None, max_versions=None):
        return VERSIONS

    async def fetch(release, z, tx0, ty0, tx1, ty1):
        return _fake_fetch(release, z, tx0, ty0, tx1, ty1)

    monkeypatch.setattr(wayback, "versions_at", versions_at)
    monkeypatch.setattr(wayback, "fetch_mosaic", fetch)


def _events(geometry, **kw):
    async def run():
        return [e async for e in compare.compare_parcel(geometry, None, **kw)]
    return asyncio.run(run())


# --------------------------------------------------------------------------- choix des versions
def test_pick_versions_default_is_oldest_and_newest_distinct():
    a, b = wayback.pick_versions(VERSIONS)
    assert (a["releaseNum"], b["releaseNum"]) == (1, 2)


def test_pick_versions_orders_by_capture_date_and_finds_nearest_date():
    a, b = wayback.pick_versions(VERSIONS, wanted=[2, 1])
    assert (a["releaseNum"], b["releaseNum"]) == (1, 2)
    a, b = wayback.pick_versions(VERSIONS, dates=["2025-07-01", "2022-12-31"])
    assert (a["releaseNum"], b["releaseNum"]) == (1, 2)


def test_pick_versions_refuses_same_image():
    with pytest.raises(WorkerError) as exc:
        wayback.pick_versions(VERSIONS, wanted=[1, 3])
    assert exc.value.code == "SAME_IMAGERY"


def test_pick_versions_unknown_release():
    with pytest.raises(WorkerError) as exc:
        wayback.pick_versions(VERSIONS, wanted=[1, 999])
    assert exc.value.code == "UNKNOWN_VERSION"


# --------------------------------------------------------------------------- liste des versions (HTTP simulé)
def test_versions_at_follows_tilemap_and_flags_republished_image(tmp_path, monkeypatch):
    """Quatre publications ; l'image n'a changé qu'aux versions 40 et 20, et 10 republie l'image de 20."""
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(wayback, "_releases", None)
    monkeypatch.setattr(wayback, "_versions_cache", {})
    cfg = {str(n): {"itemTitle": f"World Imagery (Wayback {d})", "metadataLayerUrl": f"https://meta/{n}/MapServer"}
           for n, d in ((40, "2026-05-28"), (30, "2025-11-01"), (20, "2024-10-10"), (10, "2023-08-31"))}
    select = {40: 40, 30: 20, 20: 20, 10: 10}
    capture = {40: 20250623, 20: 20240317, 10: 20240317}
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if url.startswith(config.WAYBACK_CONFIG_URL):
            return httpx.Response(200, json=cfg)
        if "/tilemap/" in url:
            rel = int(url.split("/tilemap/")[1].split("/")[0])
            return httpx.Response(200, json={"data": [1], "select": [select[rel]], "valid": True})
        if "/tile/" in url:
            rel = int(url.split("/tile/")[1].split("/")[0])
            return httpx.Response(200, content=b"jpeg-" + str(select[rel]).encode())
        if url.startswith("https://meta/") and "/layers" in url:
            return httpx.Response(200, json={"layers": [{"id": 5, "minScale": 3400, "maxScale": 1700}]})
        if url.startswith("https://meta/"):
            rel = int(url.split("https://meta/")[1].split("/")[0])
            return httpx.Response(200, json={"features": [{"attributes": {
                "SRC_DATE": capture[rel], "SRC_DESC": "WV03", "NICE_DESC": "Maxar", "SRC_RES": 0.31, "SRC_ACC": 5}}]})
        return httpx.Response(404)

    monkeypatch.setattr(wayback, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    versions = asyncio.run(wayback.versions_at(LON, LAT))
    assert [v["releaseNum"] for v in versions] == [40, 20, 10]
    assert versions[0]["captureDate"] == "2025-06-23" and versions[0]["releaseDate"] == "2026-05-28"
    assert versions[1]["sameImageAs"] is None and versions[2]["sameImageAs"] == 20       # même prise de vue
    assert not any("/tilemap/20/" in c for c in calls)        # version 30 -> 20 : on saute directement après 20


def test_wayback_mosaic_cache_by_effective_release(tmp_path, monkeypatch):
    """La tuile demandée à la version 30 est servie par la version 20 (redirection) : rangée sous 20, réutilisée."""
    from io import BytesIO
    from PIL import Image
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    buf = BytesIO()
    Image.new("RGB", (256, 256), SOIL).save(buf, "JPEG")
    hits = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        hits.append(url)
        if "/tile/30/" in url:
            return httpx.Response(301, headers={"Location": url.replace("/tile/30/", "/tile/20/")})
        if "/tile/20/" in url:
            return httpx.Response(200, content=buf.getvalue())
        return httpx.Response(404)

    monkeypatch.setattr(wayback, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler),
                                                                      follow_redirects=True))
    img, cov, eff = asyncio.run(wayback.fetch_mosaic(30, Z, 100, 200, 101, 200))
    assert cov.all() and (eff == 20).all() and img.shape == (256, 512, 3)
    assert (tmp_path / "tiles" / "wayback" / "20" / "18" / "100" / "200.jpg").exists()
    n = len(hits)
    asyncio.run(wayback.fetch_mosaic(30, Z, 100, 200, 101, 200))
    assert len(hits) == n                                       # deuxième appel : tout vient du cache


# --------------------------------------------------------------------------- recalage
def test_estimate_shift_recovers_known_offset_despite_grid():
    a = _scene(127120, 104813, 127123, 104816)
    b = _scene(127120, 104813, 127123, 104816, offset=SHIFT_PX)
    valid = np.ones(a.shape[:2], bool)
    gsd = geo.ground_resolution_m(LAT, Z)
    pa = compare.detect_all(a, valid, gsd, None)[0]
    pb = compare.detect_all(b, valid, gsd, None)[0]
    s = compare.estimate_shift(a, b, valid, pa, pb, gsd)
    assert abs(s["dx"] - SHIFT_PX[0]) < 0.6 and abs(s["dy"] - SHIFT_PX[1]) < 0.6
    assert s["matchRate"] > 0.9


def test_crown_presence_is_one_on_crown_zero_on_soil():
    img = _scene(127120, 104813, 127121, 104814)
    ox, oy = 127120 * 256, 104813 * 256
    gsd = geo.ground_resolution_m(LAT, Z)
    i, j = (ox + 100) // 12, (oy + 100) // 12
    trees = np.array([[12 * (i + a) + 6 - ox, 12 * (j + b) + 6 - oy] for a in range(5) for b in range(5)], float)
    soil = trees[:1] + [6, 6]                                 # entre quatre arbres
    area = np.ones(img.shape[:2], bool)
    p = compare.crown_presence(img, np.vstack([trees[:1], soil]), trees, area, gsd)
    assert p[0] > 0.8 and p[1] < 0.35


# --------------------------------------------------------------------------- flux complet
def test_comparison_finds_removed_trees(fake_wayback):
    geometry = _square()
    events = _events(geometry)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "start" and kinds.count("imagery") == 2 and "alignment" in kinds and kinds[-1] == "done", events[-1]
    start = events[0]
    assert start["before"]["captureDate"] == "2023-04-11" and start["after"]["captureDate"] == "2025-06-23"
    align = next(e for e in events if e["type"] == "alignment")
    gsd = start["gsdM"]
    assert abs(align["shiftM"]["east"] - SHIFT_PX[0] * gsd) < 0.3
    assert abs(align["shiftM"]["north"] + SHIFT_PX[1] * gsd) < 0.3
    done = events[-1]
    expected = []
    for i, j in REMOVED:
        lon, lat = geo.global_px_to_lonlat(12 * i + 6, 12 * j + 6, Z)
        expected.append((float(lon), float(lat)))
    got = [(d["lonBefore"], d["latBefore"]) for d in done["disappeared"]]
    assert len(got) == len(REMOVED), done["summary"]
    for lon, lat in expected:
        assert min(geo.metres_between(lon, lat, a, b) for a, b in got) < 1.5
    s = done["summary"]
    assert s["toVerify"] <= 2 and s["treesBefore"] > 300 and s["yearsBetween"] > 2
    # position dans l'image récente = position ancienne + décalage
    d0 = done["disappeared"][0]
    assert geo.metres_between(d0["lonBefore"], d0["latBefore"], d0["lon"], d0["lat"]) == pytest.approx(
        math.hypot(*SHIFT_PX) * gsd, abs=0.4)


def test_comparison_same_tiles_are_not_compared(fake_wayback, monkeypatch):
    """Tuiles identiques dans les deux versions (même image) : aucun arbre examiné, donc aucun disparu inventé."""
    async def fetch(release, z, tx0, ty0, tx1, ty1):
        img, cov, eff = _fake_fetch(release, z, tx0, ty0, tx1, ty1)
        return img, cov, np.full_like(eff, 7)

    monkeypatch.setattr(wayback, "fetch_mosaic", fetch)
    done = _events(_square())[-1]
    assert done["type"] == "done" and done["summary"]["examined"] == 0 and done["disappeared"] == []


def test_comparison_ignores_uncovered_edge(fake_wayback, monkeypatch):
    """La moitié est de l'image récente manque : les arbres de cette zone ne sont pas déclarés disparus."""
    async def fetch(release, z, tx0, ty0, tx1, ty1):
        img, cov, eff = _fake_fetch(release, z, tx0, ty0, tx1, ty1)
        if release == 2:
            gx = (CX - tx0 * 256)
            img[:, int(gx) + 40:] = 0
            cov[:, int(gx) + 40:] = False
        return img, cov, eff

    monkeypatch.setattr(wayback, "fetch_mosaic", fetch)
    done = _events(_square())[-1]
    assert done["type"] == "done", done
    assert done["summary"]["ignoredEdges"] > 50
    assert done["summary"]["disappeared"] <= len(REMOVED)


def test_opencv_absences_are_only_to_verify(fake_wayback, monkeypatch):
    """Sans le modèle YOLO, les absences restent « à vérifier » : aucun disparu affirmé."""
    monkeypatch.setattr(compare, "ASSERT_WITH_OPENCV", False)
    done = _events(_square())[-1]
    assert done["summary"]["disappeared"] == 0 and done["summary"]["toVerify"] >= len(REMOVED)


def test_comparison_rejects_bad_geometry(fake_wayback):
    events = _events({"type": "Point", "coordinates": [LON, LAT]})
    assert events[-1]["type"] == "error" and events[-1]["code"] == "INVALID_GEOMETRY"


def test_comparison_rejects_same_image(fake_wayback):
    events = _events(_square(), versions=[1, 3])
    assert events[-1]["code"] == "SAME_IMAGERY"


# --------------------------------------------------------------------------- API
@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", (tmp_path / "storage").resolve())
    with TestClient(app) as c:
        yield c


def test_api_imagery_versions(client, fake_wayback):
    r = client.get(f"/live/imagery-versions?lat={LAT}&lon={LON}")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert [v["releaseNum"] for v in data["versions"]] == [2, 3, 1] and "Esri" in data["source"]


def test_api_parcel_comparison_streams_ndjson(client, fake_wayback, monkeypatch):
    monkeypatch.setattr(client.app.state, "sat_yolo", None, raising=False)   # scène dessinée : méthode OpenCV
    r = client.post("/live/parcel-comparison", json={"geometry": _square(), "versions": [1, 2]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in r.text.splitlines() if line]
    assert events[0]["type"] == "start" and events[-1]["type"] == "done"
    assert events[-1]["summary"]["disappeared"] == len(REMOVED)


def test_api_parcel_comparison_validates_versions(client, fake_wayback):
    r = client.post("/live/parcel-comparison", json={"geometry": _square(), "versions": [1]})
    assert r.status_code in (400, 422)


def test_metadata_falls_back_to_coarser_layer(tmp_path, monkeypatch):
    """Pas d'image fine dans la version : la date est lue dans la couche de résolution plus grossière."""
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(wayback, "_metadata_layers", {})

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/layers?f=json"):
            return httpx.Response(200, json={"layers": [
                {"id": 3, "minScale": 850, "maxScale": 425}, {"id": 5, "minScale": 3400, "maxScale": 1700},
                {"id": 7, "minScale": 7000, "maxScale": 3400}]})
        if "/5/query" in url:
            return httpx.Response(200, json={"features": []})
        if "/7/query" in url:
            return httpx.Response(200, json={"features": [{"attributes": {"SRC_DATE": 20210520, "SRC_DESC": "WV03"}}]})
        return httpx.Response(500, json={"error": {"code": 500}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            rel = wayback.Release(1, "2023-05-03", "t", "https://meta/1/MapServer")
            return await wayback._safe_metadata(c, asyncio.Semaphore(1), rel, LON, LAT, Z)

    meta = asyncio.run(run())
    assert meta["captureDate"] == "2021-05-20" and meta["sensor"] == "WV03"


def test_api_parcel_comparison_validates_dates(client, fake_wayback):
    r = client.post("/live/parcel-comparison", json={"geometry": _square(), "dates": ["2023", "hier"]})
    assert r.status_code in (400, 422)


# --------------------------------------------------------------------------- décision par le Siamese v2
class _FakeSession:
    """Remplace un modèle ONNX du Siamese : logit élevé quand le centre du patch récent est plus clair que celui du
    patch ancien (couronne remplacée par du sol), très négatif sinon."""

    def run(self, _, feeds):
        a, b = feeds["patch_2019"], feeds["patch_2021"]
        n = a.shape[-1] // 2
        c = slice(n - 3, n + 3)                   # centre du patch (13:19 en 32 px), quelle que soit sa taille
        diff = b[:, :, c, c].mean((1, 2, 3)) - a[:, :, c, c].mean((1, 2, 3))
        return [(8 * diff - 4).reshape(-1, 1).astype(np.float32)]


def _fake_siamese():
    from app.change_detection import siamese
    card = json.loads(siamese.CARD.read_text(encoding="utf-8"))
    mean = np.array(card["normalisation"]["mean"], np.float32).reshape(1, 3, 1, 1)
    std = np.array(card["normalisation"]["std"], np.float32).reshape(1, 3, 1, 1)
    return siamese.SiameseModel([_FakeSession()], mean, std, card)


def _crown_detector(rgb, gsd):
    """Faux détecteur « YOLO » : les disques couleur couronne de la scène dessinée, score 0,9."""
    m = (np.abs(rgb.astype(int) - CROWN).max(2) < 12).astype(np.uint8)
    n, _, stats, cent = cv2.connectedComponentsWithStats(m)
    out = []
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] < 20:
            continue
        x, y = cent[k]
        out.append({"cx": x, "cy": y, "contour": np.array([[x - 4, y - 4], [x + 4, y - 4], [x + 4, y + 4],
                                                           [x - 4, y + 4]], float), "area_px": 50.0, "score": 0.9})
    return out


@pytest.fixture()
def fake_yolo(monkeypatch):
    from types import SimpleNamespace
    from app.live import parcel
    model = SimpleNamespace(threshold=0.5, name="faux YOLO")
    monkeypatch.setattr(parcel, "detector_for", lambda m: (_crown_detector, "faux YOLO"))
    return model


def test_siamese_decides_removed_trees(fake_wayback, fake_yolo, monkeypatch):
    monkeypatch.setattr(compare, "SIAMESE_DECISION", True)
    events = asyncio.run(_collect(compare.compare_parcel(_square(), fake_yolo, siamese=_fake_siamese())))
    done = events[-1]
    assert done["type"] == "done", done
    assert done["summary"]["decision"] == "siamese" and done["summary"]["changeThreshold"] == pytest.approx(0.7185, abs=1e-3)
    assert len(done["disappeared"]) == len(REMOVED) and done["toVerify"] == []
    assert all(d["changeProbability"] > 0.9 for d in done["disappeared"])
    for i, j in REMOVED:
        lon, lat = geo.global_px_to_lonlat(12 * i + 6, 12 * j + 6, Z)
        assert min(geo.metres_between(lon, lat, d["lonBefore"], d["latBefore"]) for d in done["disappeared"]) < 1.5


def test_siamese_off_by_default_rules_decide(fake_wayback, fake_yolo):
    """Le Siamese ne transfère pas aux tuiles Esri (mesures dans compare.py) : chargé, il ne décide pas par défaut."""
    assert compare.SIAMESE_DECISION is False
    done = asyncio.run(_collect(compare.compare_parcel(_square(), fake_yolo, siamese=_fake_siamese())))[-1]
    assert done["summary"]["decision"] == "rules" and len(done["disappeared"]) == len(REMOVED)
    assert all(d["changeProbability"] is None for d in done["disappeared"] + done["toVerify"])


def test_without_siamese_rules_decide_and_probability_is_null(fake_wayback):
    done = _events(_square())[-1]
    assert done["summary"]["decision"] == "rules" and done["summary"]["changeThreshold"] is None
    assert all(d["changeProbability"] is None for d in done["disappeared"] + done["toVerify"])


async def _collect(gen):
    return [e async for e in gen]


def _decide_inputs():
    tx = (127121, 104813, 127124, 104816)
    a = _scene(*tx)
    b = _scene(*tx, removed=REMOVED)
    h, w = a.shape[:2]
    ones = np.ones((h, w), bool)
    cx, cy = int(CX - tx[0] * 256), int(CY - tx[1] * 256)        # les trois arbres retirés sont près du centre
    parcel_mask = np.zeros((h, w), bool)
    parcel_mask[cy - 150:cy + 150, cx - 150:cx + 150] = True
    gsd = geo.ground_resolution_m(LAT, Z)
    det_a = compare.detect_all(a, ones, gsd, None)
    det_b = compare.detect_all(b, ones, gsd, None)
    # pas de détection faible : seules les couronnes comptent
    det_a = (det_a[0], np.full(len(det_a[0]), 0.9), np.zeros((0, 2)), np.zeros(0))
    det_b = (det_b[0], np.full(len(det_b[0]), 0.9), np.zeros((0, 2)), np.zeros(0))
    shift = {"dx": 0.0, "dy": 0.0, "ambiguous": False}
    return a, b, ones, ones, np.zeros((h, w), bool), parcel_mask, det_a, det_b, shift, gsd


def test_siamese_probability_bands(monkeypatch):
    """Probabilité >= seuil : disparu ; entre SIAMESE_VERIFY et le seuil : à vérifier ; en dessous : présent."""
    from types import SimpleNamespace
    args = _decide_inputs()
    probs = iter([0.95, 0.6, 0.2])

    def fake_prob(siamese, img_a, img_b, pts_a, pts_b, gsd):
        n = len(pts_a)
        p = np.array([next(probs, 0.0) for _ in range(n)])
        return p, np.zeros(n), np.zeros(n)

    monkeypatch.setattr(compare, "siamese_probability", fake_prob)
    monkeypatch.setattr(compare, "SIAMESE_DECISION", True)
    model = SimpleNamespace(threshold=0.5)
    r = compare.decide(*args, model, _fake_siamese())
    todo = r["examined"] & ~r["matched"]
    assert r["decision"] == "siamese" and todo.sum() == 3          # les trois arbres retirés, rien d'autre
    order = np.flatnonzero(todo)
    assert r["gone"][order[0]] and r["doubt"][order[1]] and r["present"][order[2]]
    assert np.isnan(r["probability"][r["matched"]]).all()          # un arbre retrouvé n'est pas soumis au modèle


def test_siamese_guards_fall_back(monkeypatch):
    """G2 hors plage : aucun disparu affirmé ; recalage ambigu : règles d'origine (aucun disparu)."""
    from types import SimpleNamespace
    args = list(_decide_inputs())
    monkeypatch.setattr(compare, "siamese_probability",
                        lambda s, a, b, pa, pb, g: (np.full(len(pa), 0.99), np.zeros(len(pa)), np.full(len(pa), 80.0)))
    monkeypatch.setattr(compare, "SIAMESE_DECISION", True)
    model = SimpleNamespace(threshold=0.5)
    r = compare.decide(*args, model, _fake_siamese())
    assert r["decision"] == "siamese" and not r["gone"].any() and r["doubt"].sum() == 3 and r["warnings"]
    args[8] = {"dx": 0.0, "dy": 0.0, "ambiguous": True}
    r = compare.decide(*args, model, _fake_siamese())
    assert r["decision"] == "rules" and not r["gone"].any() and r["changeThreshold"] is None


def test_siamese_patches_resampled_to_half_metre():
    """Image à 0,25 m : ramenée à 0,5 m avant le découpage du patch de 32 px (16 m)."""
    from app.change_detection import siamese
    m = _fake_siamese()
    img = np.zeros((400, 400, 3), np.uint8)
    img[190:210, 190:210] = 255                                  # carré de 5 m au centre
    p = siamese.patches_at(m, img, np.array([[200.0, 200.0]]), 0.25)
    assert p.shape == (1, 3, 32, 32)
    lit = p[0, 0] > 128
    assert 80 <= lit.sum() <= 120                               # 10 x 10 px à 0,5 m
    assert lit[16, 16] and not lit[0, 0]
    same = siamese.patches_at(m, img, np.array([[200.0, 200.0]]), 0.5)
    assert (same[0, 0] > 128).sum() == 400                      # déjà à 0,5 m : pas de rééchantillonnage


# --------------------------------------------------------------------------- Siamese entraîné pour le rendu Esri
def _fake_esri():
    """Faux ensemble avec la carte du modèle Esri (seuil, bande, garde-fous) ; même faux réseau que plus haut."""
    from app.change_detection import siamese
    card = json.loads((config.MODELS_DIR / siamese.ESRI_CARD).read_text(encoding="utf-8"))
    v2 = _fake_siamese()
    return siamese.SiameseModel([_FakeSession()], v2.mean, v2.std, card)


def test_esri_card_is_separate_from_v2():
    """Nouveau modèle sous son propre nom : la carte et les fichiers du v2 restent ceux de l'analyse de changement."""
    from app.change_detection import siamese
    esri = json.loads((config.MODELS_DIR / siamese.ESRI_CARD).read_text(encoding="utf-8"))
    v2 = json.loads(siamese.CARD.read_text(encoding="utf-8"))
    assert esri["nom"] == "siamese_esri" and v2["nom"] == "siamese_v2"
    assert set(esri["fichiers"]).isdisjoint(v2["fichiers"]) and all(f.startswith("siamese_esri_") for f in esri["fichiers"])
    assert v2["seuil"] == pytest.approx(0.7185, abs=1e-4) and esri["bande_G3"][0] <= esri["seuil"]


def test_esri_siamese_decides_by_default(fake_wayback, fake_yolo):
    """Le modèle Esri décide sans réglage (SIAMESE_DECISION reste réservé au v2), avec le seuil de sa carte."""
    assert compare.SIAMESE_DECISION is False and compare.ESRI_DECISION is True
    esri = _fake_esri()
    done = asyncio.run(_collect(compare.compare_parcel(_square(), fake_yolo, siamese=esri)))[-1]
    assert done["type"] == "done", done
    assert done["summary"]["decision"] == "siamese"
    # seuil de la carte active (réseau v4 + Siamese Esri + corrélation locale, sinon combinaison v2)
    assert done["summary"]["changeThreshold"] == pytest.approx(compare.active_card()["seuil"], abs=1e-4)
    assert len(done["disappeared"]) == len(REMOVED) and done["toVerify"] == []
    assert all(d["correlationPeak"] is not None and d["siameseProbability"] > 0.9 for d in done["disappeared"])
    assert all(d["changeProbability"] >= compare.active_card()["seuil"] for d in done["disappeared"])


def test_esri_siamese_can_be_switched_off(fake_wayback, fake_yolo, monkeypatch):
    monkeypatch.setattr(compare, "ESRI_DECISION", False)
    done = asyncio.run(_collect(compare.compare_parcel(_square(), fake_yolo, siamese=_fake_esri())))[-1]
    assert done["summary"]["decision"] == "rules" and done["summary"]["changeThreshold"] is None


def test_esri_settings_come_from_its_card():
    esri, v2 = _fake_esri(), _fake_siamese()
    assert compare._siamese_settings(esri) == (compare.ESRI_CANDIDATE_CONF, pytest.approx(esri.card["bande_G3"][0]))
    assert compare._siamese_settings(v2) == (compare.CANDIDATE_CONF, compare.SIAMESE_VERIFY)
    assert not compare.siamese_decides(esri, None)                 # sans YOLO : règles


def test_esri_verify_band(monkeypatch):
    """Probabilité >= seuil de la carte : disparu ; entre le bas de bande et le seuil : à vérifier ; dessous : présent."""
    from types import SimpleNamespace
    args = _decide_inputs()
    esri = _fake_esri()
    monkeypatch.setitem(compare._combine_cache, "card", None)      # Siamese seul (sans la combinaison)
    monkeypatch.setitem(compare._v4_cache, "v4", None)
    monkeypatch.setattr(compare, "GRID_CANDIDATES", False)          # seuls les trois arbres non retrouvés
    lo, thr = esri.card["bande_G3"][0], esri.threshold
    probs = iter([thr + 0.01, (lo + thr) / 2, lo - 0.01])
    monkeypatch.setattr(compare, "siamese_probability", lambda s, a, b, pa, pb, g: (
        np.array([next(probs, 0.0) for _ in range(len(pa))]), np.zeros(len(pa)), np.zeros(len(pa))))
    r = compare.decide(*args, SimpleNamespace(threshold=0.5), esri)
    order = np.flatnonzero(r["examined"] & ~r["matched"])
    assert r["decision"] == "siamese" and len(order) == 3
    assert r["gone"][order[0]] and r["doubt"][order[1]] and r["present"][order[2]]


def test_grid_candidate_recovers_tree_missed_at_first_date(monkeypatch):
    """Arbre arraché que le détecteur n'a pas vu à la date ancienne : la grille des deux dates le rend candidat (le
    Siamese décide ensuite) ; sans GRID_CANDIDATES, il n'est pas examiné."""
    from types import SimpleNamespace
    a, b, cov_a, cov_b, same, parcel_mask, det_a, det_b, shift, gsd = _decide_inputs()
    i, j = REMOVED.__iter__().__next__()
    gx, gy = 12 * i + 6 - 127121 * 256, 12 * j + 6 - 104813 * 256          # centre de l'arbre dans la mosaïque
    pa = det_a[0]
    miss = np.linalg.norm(pa - [gx, gy], axis=1) <= 3
    assert miss.sum() == 1
    det_a = (pa[~miss], det_a[1][~miss], det_a[2], det_a[3])
    monkeypatch.setattr(compare, "siamese_probability", lambda s, x, y, p, q, g: (
        np.full(len(p), 0.99), np.zeros(len(p)), np.zeros(len(p))))
    args = (a, b, cov_a, cov_b, same, parcel_mask, det_a, det_b, shift, gsd, SimpleNamespace(threshold=0.5), _fake_esri())
    r = compare.decide(*args)
    near = np.linalg.norm(r["points"] - [gx, gy], axis=1) <= r["tol"]
    assert (near & r["fromGrid"] & r["examined"]).any()
    monkeypatch.setattr(compare, "GRID_CANDIDATES", False)
    r = compare.decide(*args)
    assert not (np.linalg.norm(r["points"] - [gx, gy], axis=1) <= r["tol"]).any() and not r["fromGrid"].any()


def test_api_parcel_comparison_uses_esri_siamese(client, fake_wayback, fake_yolo, monkeypatch):
    """La route passe le modèle Esri (pas le v2) à la comparaison."""
    monkeypatch.setattr(client.app.state, "sat_yolo", fake_yolo, raising=False)
    monkeypatch.setattr(client.app.state, "siamese_esri", _fake_esri(), raising=False)
    r = client.post("/live/parcel-comparison", json={"geometry": _square(), "versions": [1, 2]})
    done = [json.loads(line) for line in r.text.splitlines() if line][-1]
    assert done["type"] == "done", done
    assert done["summary"]["decision"] == "siamese"
    assert done["summary"]["changeThreshold"] == pytest.approx(compare.active_card()["seuil"], abs=1e-4)


# --------------------------------------------------------------------------- combinaison Siamese Esri + corrélation locale
def test_combine_card_is_consistent():
    """Carte de la combinaison : deux coefficients positifs, bas de bande sous le seuil, fenêtre de 20 m."""
    card = compare.combine_card()
    assert card is not None and card["nom"] == "disparition_esri"
    assert len(card["coefficients"]) == 2 and all(c > 0 for c in card["coefficients"])
    assert 0 < card["bas_bande_verifier"] <= card["seuil"] < 1
    assert card["fenetre_demi_m"] == 10.0 and card["recherche_m"] == 2.5


def test_correlation_peak_high_when_unchanged_and_shift_tolerant():
    """Même verger décalé de 2 px : pic proche de 1 ; arbre retiré au centre : pic plus bas ; fenêtre uniforme : NaN."""
    rng = np.random.default_rng(0)
    img = np.full((200, 200, 3), 170, np.uint8)
    for y in range(10, 200, 14):
        for x in range(10, 200, 14):
            cv2.circle(img, (x + int(rng.integers(-2, 3)), y), 4, (60, 80, 50), -1)
    shifted = np.roll(img, 2, axis=1)
    removed = img.copy()
    cv2.circle(removed, (94, 94), 7, (170, 170, 170), -1)
    cv2.circle(removed, (108, 94), 7, (170, 170, 170), -1)
    pts = np.array([[100.0, 100.0]])
    same = compare.correlation_peak(img, shifted, pts, pts, 0.5)
    gone = compare.correlation_peak(img, removed, pts, pts, 0.5)
    assert same[0] > 0.95 and gone[0] < same[0] - 0.05
    flat = np.full_like(img, 120)
    assert np.isnan(compare.correlation_peak(flat, img, pts, pts, 0.5)[0])


def test_combined_probability_monotone_and_missing_peak():
    """Plus le Siamese est sûr et plus le voisinage a changé (pic bas), plus le score est haut ; pic manquant : médiane."""
    card = compare.combine_card()
    p = compare.combined_probability(card, np.array([0.1, 0.5, 0.5, 0.5]), np.array([0.8, 0.8, 0.4, np.nan]))
    assert p[1] > p[0] and p[2] > p[1]
    assert p[3] == pytest.approx(compare.combined_probability(card, np.array([0.5]),
                                                              np.array([card["pic_manquant"]]))[0])


def test_decide_uses_combined_score_for_esri(monkeypatch):
    """Modèle Esri : la décision porte sur le score combiné et le seuil de sa carte ; sans carte, Siamese seul."""
    from types import SimpleNamespace
    args = _decide_inputs()
    model = SimpleNamespace(threshold=0.5)
    monkeypatch.setattr(compare, "siamese_probability",
                        lambda s, a, b, pa, pb, g: (np.full(len(pa), 0.3), np.zeros(len(pa)), np.zeros(len(pa))))
    card = dict(compare.combine_card())
    monkeypatch.setitem(compare._combine_cache, "card", card)
    monkeypatch.setitem(compare._v4_cache, "v4", None)              # combinaison v2 seule
    monkeypatch.setattr(compare, "correlation_peak", lambda *a, **k: np.full(len(a[2]), 0.2))
    r = compare.decide(*args, model, _fake_esri())
    todo = r["examined"] & ~r["matched"]
    expected = compare.combined_probability(card, np.array([0.3]), np.array([0.2]))[0]
    assert np.allclose(r["probability"][todo], expected) and np.allclose(r["siameseProbability"][todo], 0.3)
    assert r["changeThreshold"] == pytest.approx(card["seuil"], abs=1e-4)
    assert (r["gone"][todo] == (expected >= card["seuil"])).all()
    monkeypatch.setitem(compare._combine_cache, "card", None)
    r = compare.decide(*args, model, _fake_esri())
    assert np.allclose(r["probability"][todo], 0.3) and np.isnan(r["correlationPeak"]).all()
    assert not r["gone"].any() and r["doubt"][todo].all()        # 0,3 : dans la bande du Siamese seul


# --------------------------------------------------------------------------- réseau de changement v4
def test_v4_card_and_model_load():
    """Carte v4 : trois coefficients positifs, ONNX présent et conforme à son empreinte, bas de bande sous le seuil."""
    import hashlib
    v4 = compare.v4_model()
    assert v4 is not None
    card = v4[0]
    assert card["nom"] == "disparition_v4" and len(card["coefficients"]) == 3 and all(c > 0 for c in card["coefficients"])
    assert 0 < card["bas_bande_verifier"] <= card["seuil"] < 1
    assert hashlib.sha256((config.MODELS_DIR / card["fichier_onnx"]).read_bytes()).hexdigest() == card["sha256_onnx"]
    assert compare.active_card() is card


def test_v4_probability_sees_a_removed_crown():
    """Verger synthétique à 0,5 m : couronne centrale effacée à la date récente -> probabilité plus haute que pour
    le même arbre inchangé ; sortie dans [0, 1]."""
    img = np.full((240, 240, 3), (150, 120, 95), np.uint8)
    for y in range(12, 240, 14):
        for x in range(12, 240, 14):
            cv2.circle(img, (x, y), 4, (45, 70, 40), -1)
    removed = img.copy()
    cv2.circle(removed, (124, 124), 6, (150, 120, 95), -1)
    pts = np.array([[124.0, 124.0]])
    v4 = compare.v4_model()
    same = compare.v4_probability(v4, img, img, pts, pts, 0.5)
    gone = compare.v4_probability(v4, img, removed, pts, pts, 0.5)
    assert 0 <= same[0] <= 1 and 0 <= gone[0] <= 1 and gone[0] > same[0]


def test_decide_uses_v4_combination(monkeypatch):
    """Avec la carte v4 : score = combinaison des trois variables, seuil de la carte v4, champ du réseau rempli."""
    from types import SimpleNamespace
    args = _decide_inputs()
    monkeypatch.setattr(compare, "siamese_probability",
                        lambda s, a, b, pa, pb, g: (np.full(len(pa), 0.3), np.zeros(len(pa)), np.zeros(len(pa))))
    monkeypatch.setattr(compare, "correlation_peak", lambda *a, **k: np.full(len(a[2]), 0.2))
    monkeypatch.setattr(compare, "v4_probability", lambda v, a, b, pa, pb, g: np.full(len(pa), 0.9))
    r = compare.decide(*args, SimpleNamespace(threshold=0.5), _fake_esri())
    todo = r["examined"] & ~r["matched"]
    card = compare.v4_model()[0]
    expected = compare.combined_probability_v4(card, np.array([0.9]), np.array([0.3]), np.array([0.2]))[0]
    assert np.allclose(r["probability"][todo], expected) and np.allclose(r["changeNetProbability"][todo], 0.9)
    assert r["changeThreshold"] == pytest.approx(card["seuil"], abs=1e-4)
    assert (r["gone"][todo] == (expected >= card["seuil"])).all()
