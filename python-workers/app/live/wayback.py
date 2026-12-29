"""Versions passées de la carte satellite : archives World Imagery Wayback d'Esri.

Esri publie une nouvelle version de World Imagery environ une fois par mois et garde chaque version consultable
(une « release », numérotée). La liste des versions est un fichier de configuration JSON public ; une tuile d'une
version s'obtient par l'URL WMTS de l'archive, qui redirige vers la version où la tuile a été modifiée pour la
dernière fois. Le service « tilemap » donne cette version sans télécharger l'image : en le parcourant de la plus
récente à la plus ancienne, on obtient les seules versions où l'image a réellement changé à un endroit donné.

La date de publication d'une version n'est pas la date de prise de vue : celle-ci est lue dans le service de
métadonnées propre à la version (SRC_DATE, capteur, précision annoncée). Deux versions peuvent porter la même image
(même prise de vue republiée) : on les repère par la date et le capteur, ou par des octets de tuile identiques.

Conditions : même licence que World Imagery (Esri Master Agreement). On ne télécharge que les tuiles de la parcelle
demandée, avec un cache local, sans export hors ligne ; l'attribution Esri et fournisseurs accompagne chaque résultat.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

from .. import config
from ..common.api_response import WorkerError
from . import geo, tiles

CONCURRENCY = 4                 # requêtes simultanées vers l'archive : on reste discret
CONFIG_TTL_S = 6 * 3600         # la liste des versions change une fois par mois environ
INCOMPLETE_TTL_S = 600
METADATA_TIMEOUT_S = 40.0       # le service de métadonnées répond parfois en plus de 20 s
_TILE_RE = re.compile(r"/tile/(\d+)/", re.IGNORECASE)


@dataclass(frozen=True)
class Release:
    num: int
    date: str                   # date de publication de la version (AAAA-MM-JJ)
    title: str
    metadata_url: str


_releases: tuple[float, list[Release]] | None = None
_versions_cache: dict[tuple[int, int, int], tuple[float, list[dict]]] = {}
_metadata_layers: dict[str, list[str]] = {}


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30, headers={"User-Agent": tiles.USER_AGENT}, follow_redirects=True)


def _parse_config(data: dict) -> list[Release]:
    out = []
    for key, item in data.items():
        m = re.search(r"(\d{4}-\d{2}-\d{2})", item.get("itemTitle", ""))
        if not m:
            continue
        out.append(Release(int(key), m.group(1), item["itemTitle"], item.get("metadataLayerUrl", "")))
    return sorted(out, key=lambda r: (r.date, r.num), reverse=True)


async def releases(client: httpx.AsyncClient | None = None) -> list[Release]:
    """Toutes les versions publiées, de la plus récente à la plus ancienne (copie disque si le réseau manque)."""
    global _releases
    if _releases and time.time() - _releases[0] < CONFIG_TTL_S:
        return _releases[1]
    disk = config.STORAGE_DIR / "tiles" / "wayback" / "config.json"
    try:
        if client is None:
            async with _client() as c:
                r = await c.get(config.WAYBACK_CONFIG_URL)
        else:
            r = await client.get(config.WAYBACK_CONFIG_URL)
        r.raise_for_status()
        data = r.json()
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.write_text(json.dumps(data), encoding="utf-8")
    except (httpx.HTTPError, ValueError) as exc:
        if not disk.exists():
            raise WorkerError(502, "WAYBACK_UNAVAILABLE", f"La liste des versions d'Esri ne répond pas : {exc}") from exc
        data = json.loads(disk.read_text(encoding="utf-8"))
    rel = _parse_config(data)
    _releases = (time.time(), rel)
    return rel


async def _tilemap(client: httpx.AsyncClient, release: int, z: int, x: int, y: int) -> dict:
    r = await client.get(config.WAYBACK_TILEMAP_URL.format(release=release, z=z, x=x, y=y))
    r.raise_for_status()
    return r.json()


# --------------------------------------------------------------------------- métadonnées d'une version
async def _metadata_layers_for(client: httpx.AsyncClient, service: str, z: int) -> list[str]:
    """Couches du service de métadonnées (une par résolution) à interroger pour ce zoom : d'abord celle dont la plage
    d'échelles contient le zoom, puis les plus grossières. Là où la version n'a pas d'image fine, la tuile du zoom
    18 est un agrandissement d'une source moins résolue, décrite par une couche plus grossière."""
    key = f"{service}|{z}"
    if key not in _metadata_layers:
        scale = 591657527.591555 / 2 ** z
        r = await client.get(f"{service}/layers", params={"f": "json"})
        layers = [lyr for lyr in r.json().get("layers", []) if (lyr.get("minScale") or float("inf")) >= scale]
        layers.sort(key=lambda lyr: lyr.get("maxScale") or 0)
        _metadata_layers[key] = [f"{service}/{lyr['id']}" for lyr in layers][:4]
    return _metadata_layers[key]


async def _metadata(client: httpx.AsyncClient, release: Release, lon: float, lat: float, z: int) -> dict | None:
    if not release.metadata_url:
        return None
    features = []
    for layer in await _metadata_layers_for(client, release.metadata_url, z):
        r = await client.get(f"{layer}/query", params={
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "outFields": "SRC_DATE,SRC_DESC,NICE_DESC,SRC_RES,SRC_ACC",
            "returnGeometry": "false", "f": "json"}, timeout=METADATA_TIMEOUT_S)
        body = r.json()
        if "error" in body:
            raise ValueError(body["error"])                 # erreur du service : on réessaiera
        features = body.get("features", [])
        if features:
            break
    if not features:
        return None
    a = features[0].get("attributes", {})
    d = str(a.get("SRC_DATE") or "")
    return {"captureDate": f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else None,
            "sensor": a.get("SRC_DESC") or None, "provider": a.get("NICE_DESC") or None,
            "resolutionM": tiles._num(a.get("SRC_RES")), "accuracyM": tiles._num(a.get("SRC_ACC"))}


def _metadata_path(release: int, z: int, tx: int, ty: int) -> Path:
    return config.STORAGE_DIR / "tiles" / "wayback" / "metadata" / f"{release}_{z}_{tx}_{ty}.json"


async def _safe_metadata(client, sem, release: Release, lon: float, lat: float, z: int) -> dict | None:
    """Métadonnées de la version au point, gardées sur disque par tuile (elles ne changent plus une fois publiées).

    Le service répond parfois par une erreur 500 ou au-delà de 40 s : un second essai, puis None."""
    gx, gy = geo.lonlat_to_global_px(lon, lat, z)
    path = _metadata_path(release.num, z, int(gx // geo.TILE_SIZE), int(gy // geo.TILE_SIZE))
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    async with sem:
        for _ in range(2):
            try:
                meta = await asyncio.wait_for(_metadata(client, release, lon, lat, z), METADATA_TIMEOUT_S * 1.5)
            except (httpx.HTTPError, ValueError, KeyError, asyncio.TimeoutError):
                continue
            if meta is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(meta), encoding="utf-8")
            return meta
    return None


# --------------------------------------------------------------------------- versions disponibles en un point
async def versions_at(lon: float, lat: float, z: int | None = None, max_versions: int | None = None) -> list[dict]:
    """Versions où l'image a changé au point donné, de la plus récente à la plus ancienne.

    Chaque version : numéro, date de publication, date de prise de vue et capteur (None si le service de
    métadonnées ne répond pas ou ne couvre pas le point), et `sameImageAs` quand l'image est celle d'une version
    plus récente de la liste (même prise de vue republiée)."""
    z = config.SAT_ZOOM if z is None else z
    max_versions = config.WAYBACK_MAX_VERSIONS if max_versions is None else max_versions
    gx, gy = geo.lonlat_to_global_px(lon, lat, z)
    tx, ty = int(gx // geo.TILE_SIZE), int(gy // geo.TILE_SIZE)
    key = (z, tx, ty)
    cached = _versions_cache.get(key)
    if cached and time.time() - cached[0] < CONFIG_TTL_S:
        return cached[1][:max_versions]
    try:
        async with _client() as client:
            rel = await releases(client)
            pos = {r.num: i for i, r in enumerate(rel)}
            found: list[Release] = []
            i = 0
            while i < len(rel) and len(found) < max_versions:
                tm = await _tilemap(client, rel[i].num, z, tx, ty)
                if not (tm.get("data") or [0])[0]:
                    break                                   # plus d'image à ce zoom dans les versions plus anciennes
                sel = (tm.get("select") or [rel[i].num])[0]
                if sel not in pos:
                    break
                found.append(rel[pos[sel]])
                i = pos[sel] + 1
            sem = asyncio.Semaphore(CONCURRENCY)
            metas = await asyncio.gather(*(_safe_metadata(client, sem, r, lon, lat, z) for r in found))
            digests = await asyncio.gather(*(_tile_digest(client, sem, r.num, z, tx, ty) for r in found))
    except httpx.HTTPError as exc:
        raise WorkerError(502, "WAYBACK_UNAVAILABLE", f"Les archives d'Esri ne répondent pas : {exc}") from exc
    out: list[dict] = []
    for r, meta, digest in zip(found, metas, digests):
        meta = meta or {}
        v = {"releaseNum": r.num, "releaseDate": r.date, "title": r.title,
             "captureDate": meta.get("captureDate"), "sensor": meta.get("sensor"), "provider": meta.get("provider"),
             "resolutionM": meta.get("resolutionM"), "accuracyM": meta.get("accuracyM"), "sameImageAs": None}
        for prev, prev_digest in zip(out, digests):
            same_capture = v["captureDate"] and (v["captureDate"], v["sensor"]) == (prev["captureDate"], prev["sensor"])
            if same_capture or (digest and digest == prev_digest):
                v["sameImageAs"] = prev["sameImageAs"] or prev["releaseNum"]
                break
        out.append(v)
    # liste incomplète (dates manquantes) : gardée 10 min seulement, puis on réessaie les métadonnées manquantes
    ttl = CONFIG_TTL_S if all(v["captureDate"] for v in out) else INCOMPLETE_TTL_S
    _versions_cache[key] = (time.time() - CONFIG_TTL_S + ttl, out)
    return out


def pick_versions(versions: list[dict], wanted: list[int] | None = None, dates: list[str] | None = None
                  ) -> tuple[dict, dict]:
    """Choisit (ancienne, récente) : numéros demandés, dates demandées (prise de vue la plus proche),
    ou par défaut la plus ancienne et la plus récente des images distinctes."""
    by_num = {v["releaseNum"]: v for v in versions}
    distinct = [v for v in versions if not v["sameImageAs"]]

    def when(v: dict) -> str:
        return v["captureDate"] or v["releaseDate"]

    if wanted:
        missing = [n for n in wanted if n not in by_num]
        if missing:
            raise WorkerError(422, "UNKNOWN_VERSION",
                              f"Version(s) {missing} sans image propre sur cette parcelle ; voir /live/imagery-versions.")
        chosen = [by_num[n] for n in wanted[:2]]
    elif dates:
        def nearest(d: str) -> dict:
            target = _days(d)
            return min(distinct, key=lambda v: abs(_days(when(v)) - target))
        chosen = [nearest(d) for d in dates[:2]]
    else:
        chosen = [distinct[-1], distinct[0]] if distinct else []
    if len(chosen) < 2:
        raise WorkerError(422, "NOT_ENOUGH_VERSIONS", "Une seule image est disponible sur cette parcelle.")
    a, b = sorted(chosen, key=when)
    root = lambda v: v["sameImageAs"] or v["releaseNum"]  # noqa: E731
    if root(a) == root(b):
        raise WorkerError(422, "SAME_IMAGERY", "Les deux versions choisies portent la même image : rien à comparer.")
    return a, b


def _days(d: str) -> int:
    y, m, dd = (int(p) for p in d[:10].split("-"))
    return y * 372 + m * 31 + dd


# --------------------------------------------------------------------------- tuiles d'une version
def _tile_path(effective: int, z: int, x: int, y: int) -> Path:
    return config.STORAGE_DIR / "tiles" / "wayback" / str(effective) / str(z) / str(x) / f"{y}.jpg"


def _index_path(release: int) -> Path:
    return config.STORAGE_DIR / "tiles" / "wayback" / "index" / f"{release}.json"


def _load_index(release: int) -> dict[str, int]:
    p = _index_path(release)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        return {}


def _save_index(release: int, index: dict[str, int]) -> None:
    p = _index_path(release)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(index), encoding="utf-8")


async def _tile_bytes(client: httpx.AsyncClient, sem: asyncio.Semaphore, release: int, z: int, x: int, y: int,
                      index: dict[str, int]) -> tuple[bytes | None, int]:
    """Octets JPEG de la tuile telle qu'elle apparaît dans la version, et version qui la porte réellement (0 : aucune).

    Cache disque rangé par version effective : une image republiée dans dix versions n'est stockée qu'une fois."""
    key = f"{z}/{x}/{y}"
    eff = index.get(key)
    if eff == 0:
        return None, 0
    if eff and _tile_path(eff, z, x, y).exists():
        return _tile_path(eff, z, x, y).read_bytes(), eff
    async with sem:
        try:
            r = await client.get(config.WAYBACK_TILE_URL.format(release=release, z=z, x=x, y=y))
        except httpx.HTTPError as exc:
            raise WorkerError(502, "WAYBACK_UNAVAILABLE", f"Les archives d'Esri ne répondent pas : {exc}") from exc
    if r.status_code == 404:
        index[key] = 0
        return None, 0
    if r.status_code != 200:
        raise WorkerError(502, "WAYBACK_UNAVAILABLE", f"Les archives d'Esri ont répondu {r.status_code}.")
    m = _TILE_RE.search(str(r.url))
    eff = int(m.group(1)) if m else release
    path = _tile_path(eff, z, x, y)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    index[key] = eff
    return r.content, eff


async def _tile_digest(client, sem, release: int, z: int, x: int, y: int) -> str | None:
    index = _load_index(release)
    try:
        data, _ = await _tile_bytes(client, sem, release, z, x, y, index)
    except WorkerError:
        return None
    _save_index(release, index)
    return hashlib.sha1(data).hexdigest() if data else None


async def fetch_mosaic(release: int, z: int, tx0: int, ty0: int, tx1: int, ty1: int
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mosaïque RGB (H, W, 3) de la version, masque (H, W) des pixels couverts, et grille (ny, nx) de la version
    qui porte réellement chaque tuile (0 : pas d'image)."""
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    mosaic = np.zeros((ny * geo.TILE_SIZE, nx * geo.TILE_SIZE, 3), np.uint8)
    covered = np.zeros((ny * geo.TILE_SIZE, nx * geo.TILE_SIZE), bool)
    effective = np.zeros((ny, nx), np.int64)
    index = _load_index(release)
    sem = asyncio.Semaphore(CONCURRENCY)
    coords = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
    async with _client() as client:
        results = await asyncio.gather(*(_tile_bytes(client, sem, release, z, x, y, index) for x, y in coords))
    _save_index(release, index)
    for (x, y), (data, eff) in zip(coords, results):
        if data is None:
            continue
        rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
        if tiles._is_placeholder(rgb) or rgb.shape[:2] != (geo.TILE_SIZE, geo.TILE_SIZE):
            continue
        r0, c0 = (y - ty0) * geo.TILE_SIZE, (x - tx0) * geo.TILE_SIZE
        mosaic[r0:r0 + geo.TILE_SIZE, c0:c0 + geo.TILE_SIZE] = rgb
        covered[r0:r0 + geo.TILE_SIZE, c0:c0 + geo.TILE_SIZE] = True
        effective[y - ty0, x - tx0] = eff
    return mosaic, covered, effective
