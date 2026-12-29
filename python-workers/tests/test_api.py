"""Tests de l'API des workers sur des images synthétiques (aucune donnée externe nécessaire)."""
import uuid

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.enums import ColorInterp
from rasterio.transform import from_origin

from app import config
from app.main import app

# Zone UTM 33N fictive ; 40 arbres sur une grille de 8 m.
ORIGIN_X, ORIGIN_Y = 708000.0, 4513000.0
TREES = [(ORIGIN_X + 20 + 8 * i, ORIGIN_Y - 20 - 8 * j) for i in range(8) for j in range(5)]


def write_image(path, res, removed=(), size_m=100):
    n = int(size_m / res)
    rng = np.random.default_rng(0)
    img = np.full((3, n, n), 200, np.uint8) + rng.integers(0, 6, (3, n, n), dtype=np.uint8)
    yy, xx = np.mgrid[:n, :n]
    for k, (x, y) in enumerate(TREES):
        if k in removed:
            continue
        c, r = (x - ORIGIN_X) / res, (ORIGIN_Y - y) / res
        disc = (xx - c) ** 2 + (yy - r) ** 2 <= (2.0 / res) ** 2
        img[0][disc], img[1][disc], img[2][disc] = 60, 90, 50
    with rasterio.open(path, "w", driver="GTiff", width=n, height=n, count=3, dtype="uint8", crs="EPSG:32633",
                       transform=from_origin(ORIGIN_X, ORIGIN_Y, res, res)) as ds:
        ds.write(img)
        ds.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue]
    return path


def parcel_geometry():
    from rasterio.warp import transform
    xs = [ORIGIN_X + 5, ORIGIN_X + 95, ORIGIN_X + 95, ORIGIN_X + 5, ORIGIN_X + 5]
    ys = [ORIGIN_Y - 5, ORIGIN_Y - 5, ORIGIN_Y - 95, ORIGIN_Y - 95, ORIGIN_Y - 5]
    lon, lat = transform("EPSG:32633", "EPSG:4326", xs, ys)
    return {"type": "Polygon", "coordinates": [[[a, b] for a, b in zip(lon, lat)]]}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "IMAGE_ROOTS", [tmp_path.resolve()])
    monkeypatch.setattr(config, "STORAGE_DIR", (tmp_path / "storage").resolve())
    with TestClient(app) as c:
        yield c


def acquisition(path, day):
    return {"acquisitionId": str(uuid.uuid4()), "acquisitionDate": day, "source": "LOCAL_ARCHIVE",
            "sourceReference": path.name, "imageReference": str(path)}


def test_health(client):
    body = client.get("/health").json()
    models = body["data"]["models"]
    assert body["success"] and models["yolo11n"] and models["siamese_v2"]
    assert "yolo11n_satellite" in models          # facultatif : la détection en direct retombe sur OpenCV sans lui
    assert models["siamese_esri"]                # comparaison de dates en direct (facultatif : règles sans lui)


def test_pipeline_complet(client, tmp_path):
    before = write_image(tmp_path / "t0.tif", 0.5)
    after = write_image(tmp_path / "t1.tif", 0.5, removed={3, 17})
    job = str(uuid.uuid4())
    req = {"parcelId": str(uuid.uuid4()), "parcelGeometry": parcel_geometry(),
           "acquisitions": [acquisition(after, "2021-06-01"), acquisition(before, "2019-06-01")]}
    resp = client.post(f"/processing/jobs/{job}", json=req)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"] and body["error"] is None
    batches = body["data"]["batches"]
    assert [b["acquisitionDate"] for b in batches] == ["2019-06-01", "2021-06-01"]   # ordre chronologique
    obs0 = batches[0]["observations"]
    assert batches[0]["detector"] == "opencv_dog" and len(obs0) >= 30
    first = obs0[0]
    assert first["centroid"]["crs"] == "EPSG:4326" and first["crownArea"] > 0
    assert first["crownGeometry"]["type"] == "Polygon" and "exgMean" in first["vegetationIndices"]

    # rôle de tree-tracking-service, simulé : un treeId par observation de la première date
    later = batches[1]["observations"]
    trees = []
    for o in obs0:
        snaps = [{"acquisitionId": batches[0]["acquisitionId"], "observationId": o["observationId"]}]
        near = [p for p in later if abs(p["centroid"]["x"] - o["centroid"]["x"]) < 2e-5
                and abs(p["centroid"]["y"] - o["centroid"]["y"]) < 2e-5]
        if near:
            snaps.append({"acquisitionId": batches[1]["acquisitionId"], "observationId": near[0]["observationId"]})
        trees.append({"treeId": str(uuid.uuid4()), "snapshots": snaps})

    resp = client.post("/change-detection/jobs", json={"jobId": job, "trees": trees})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["modelVersion"] == "siamese_v2" and len(data["indicators"]) == len(trees)
    ind = data["indicators"][0]
    for key in ("treeId", "changeScore", "crownAreaVariation", "vegetationVariation", "qualityStatus", "reliable"):
        assert key in ind
    lost = [i for i in data["indicators"] if i["crownAreaVariation"] == -1.0]
    assert len(lost) >= 2          # couronnes retirées sur la deuxième image


def test_sentinel2_trop_grossiere(client, tmp_path):
    img = write_image(tmp_path / "s2.tif", 10.0, size_m=400)
    req = {"parcelId": str(uuid.uuid4()), "parcelGeometry": parcel_geometry(),
           "acquisitions": [acquisition(img, "2024-05-01")]}
    resp = client.post(f"/processing/jobs/{uuid.uuid4()}", json=req)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INCOMPATIBLE_RESOLUTION"


def test_chemin_hors_dossiers_autorises(client, tmp_path):
    req = {"parcelId": str(uuid.uuid4()), "parcelGeometry": parcel_geometry(),
           "acquisitions": [{"acquisitionId": str(uuid.uuid4()), "acquisitionDate": "2024-05-01",
                             "source": "LOCAL_ARCHIVE", "imageReference": "C:/Windows/win.ini"}]}
    resp = client.post(f"/processing/jobs/{uuid.uuid4()}", json=req)
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "IMAGE_PATH_FORBIDDEN"


def test_requete_invalide(client):
    resp = client.post(f"/processing/jobs/{uuid.uuid4()}", json={"parcelId": "x", "acquisitions": []})
    body = resp.json()
    assert resp.status_code == 400 and body["success"] is False and body["error"]["code"] == "VALIDATION_ERROR"


def test_change_detection_sans_traitement(client):
    resp = client.post("/change-detection/jobs", json={"jobId": str(uuid.uuid4()), "trees": [
        {"treeId": str(uuid.uuid4()), "snapshots": [{"acquisitionId": str(uuid.uuid4()),
                                                      "observationId": str(uuid.uuid4())}]}]})
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "PROCESSING_NOT_DONE"


# ---------------------------------------------------------------- envoi d'une image drone (POST /processing/images)

def _jpeg(path, gps=None, size=(160, 100)):
    from PIL import Image
    rng = np.random.default_rng(1)
    img = Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8))
    if gps:
        exif = Image.Exif()
        exif[0x8825] = gps
        img.save(path, format="JPEG", exif=exif)
    else:
        img.save(path, format="JPEG")
    return path.read_bytes()


def _upload(client, data, **params):
    return client.post("/processing/images", params={"filename": "photo", **params}, content=data,
                       headers={"Content-Type": "application/octet-stream"})


def test_envoi_geotiff_conserve_et_utilisable_par_un_job(client, tmp_path):
    tif = write_image(tmp_path / "g.tif", 0.5)
    r = _upload(client, tif.read_bytes())
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["georeferencing"] == "GEOTIFF" and data["crs"] == "EPSG:32633"
    assert data["gsdM"] == 0.5 and data["widthPx"] == 200 and data["heightPx"] == 200
    ring = data["footprint"]["coordinates"][0]
    assert ring[0] == ring[-1] and len(ring) == 5
    assert (config.STORAGE_DIR / "uploads") in __import__("pathlib").Path(data["imageReference"]).parents
    # la référence renvoyée est acceptée telle quelle par le worker de traitement (aucune variable d'environnement)
    job = {"parcelId": str(uuid.uuid4()), "parcelGeometry": parcel_geometry(), "acquisitions": [{
        "acquisitionId": str(uuid.uuid4()), "acquisitionDate": "2024-06-01", "source": "LOCAL_ARCHIVE",
        "sourceReference": "upload", "imageReference": data["imageReference"]}]}
    out = client.post(f"/processing/jobs/{uuid.uuid4()}", json=job)
    assert out.status_code == 200, out.text
    assert out.json()["data"]["batches"][0]["observations"]


def test_envoi_jpeg_gps_exif(client, tmp_path):
    gps = {1: "N", 2: (33.0, 53.0, 15.0), 3: "W", 4: (5.0, 25.0, 19.0)}
    r = _upload(client, _jpeg(tmp_path / "a.jpg", gps), gsdCm=2.0)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["georeferencing"] == "EXIF_GPS" and data["crs"] == "EPSG:32630"
    assert data["gsdM"] == 0.02 and (data["widthPx"], data["heightPx"]) == (160, 100)
    lons = [p[0] for p in data["footprint"]["coordinates"][0]]
    lats = [p[1] for p in data["footprint"]["coordinates"][0]]
    assert min(lons) < -(5 + 25 / 60 + 19 / 3600) < max(lons) and min(lats) < 33 + 53 / 60 + 15 / 3600 < max(lats)   # centré sur le GPS EXIF (33°53'15"N 5°25'19"W)
    with rasterio.open(data["imageReference"]) as ds:
        assert ds.crs.to_epsg() == 32630 and ds.count == 3


def test_envoi_hemisphere_sud(client, tmp_path):
    gps = {1: "S", 2: (10.0, 0.0, 0.0), 3: "E", 4: (20.0, 0.0, 0.0)}
    data = _upload(client, _jpeg(tmp_path / "s.jpg", gps)).json()["data"]
    assert data["crs"] == "EPSG:32734"


def test_envoi_sans_gps_refuse(client, tmp_path):
    r = _upload(client, _jpeg(tmp_path / "n.jpg"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "IMAGE_NOT_GEOREFERENCED"
    assert not (config.STORAGE_DIR / "uploads").exists() or not list((config.STORAGE_DIR / "uploads").iterdir())


def test_envoi_octets_illisibles_ou_vides(client):
    assert _upload(client, b"ceci n'est pas une image").json()["error"]["code"] == "INVALID_IMAGE"
    r = _upload(client, b"")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_IMAGE"


def test_envoi_gsd_invalide(client, tmp_path):
    assert _upload(client, b"x", gsdCm=0).status_code == 400
