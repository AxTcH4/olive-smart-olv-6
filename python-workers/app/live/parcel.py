"""Détection en direct sur une parcelle dessinée sur la carte satellite.

Le client envoie le polygone ; la réponse est un flux d'événements JSON (une ligne par événement) :
  start    : emprise, nombre de tuiles, résolution ;
  imagery  : tuiles récupérées ;
  trees    : arbres trouvés dans un bloc de la mosaïque (les arbres apparaissent bloc par bloc sur la carte) ;
  done     : état de chaque arbre, emplacements vides, résumé et durées ;
  metadata : date et capteur de l'image, si le service d'Esri n'avait pas encore répondu à l'événement imagery ;
  error    : code et message, si l'analyse s'arrête.
"""
from __future__ import annotations

import logging

import asyncio
import math
import time
from typing import AsyncIterator, Callable

import numpy as np
import shapely
from shapely.geometry import shape
from starlette.concurrency import run_in_threadpool

from .. import config
from ..common.api_response import WorkerError
from ..image_processing import opencv_crowns
from . import geo, sat_yolo, tiles, tree_state

BLOCK_TILES = 2          # un bloc = 2 x 2 tuiles (512 px, environ 250 m à 0,5 m/px)
PAD_PX = 24              # marge autour d'un bloc pour ne pas couper les couronnes du bord
MARGIN_M = 10            # marge autour de la parcelle
WEAK_VETO_M = 2.0        # une détection faible à moins de 2 m d'un emplacement attendu : pas d'emplacement vide

log = logging.getLogger("olivesmart.live")

Detector = Callable[[np.ndarray, float], list[dict]]
OPENCV_NAME = "OpenCV (différence de gaussiennes)"


def opencv_detector(rgb: np.ndarray, gsd_m: float) -> list[dict]:
    return opencv_crowns.detect(np.ascontiguousarray(rgb.transpose(2, 0, 1)), gsd_m)


def detector_for(model: sat_yolo.SatYolo | None) -> tuple[Detector, str]:
    """Détecteur YOLO satellite s'il est chargé, méthode OpenCV sinon."""
    if model is None:
        return opencv_detector, OPENCV_NAME
    return (lambda rgb, gsd: sat_yolo.detect(model, rgb, gsd, conf=min(sat_yolo.WEAK_CONF, model.threshold))), model.name


def _polygon(geometry: dict):
    try:
        poly = shape(geometry)
    except Exception as exc:  # noqa: BLE001
        raise WorkerError(400, "INVALID_GEOMETRY", "Le contour de la parcelle n'est pas un polygone GeoJSON valide.") from exc
    if poly.geom_type not in ("Polygon", "MultiPolygon") or poly.is_empty or not poly.is_valid:
        raise WorkerError(400, "INVALID_GEOMETRY", "Le contour de la parcelle n'est pas un polygone valide.")
    return poly


def _area_ha(poly) -> float:
    lon0, lat0 = poly.centroid.x, poly.centroid.y
    k = math.pi / 180 * geo.EARTH_RADIUS_M
    local = shapely.transform(poly, lambda c: np.c_[(c[:, 0] - lon0) * k * math.cos(math.radians(lat0)),
                                                     (c[:, 1] - lat0) * k])
    return local.area / 10_000


async def detect_parcel(geometry: dict, model: sat_yolo.SatYolo | None = None) -> AsyncIterator[dict]:
    t_start = time.perf_counter()
    detector, detector_name = detector_for(model)
    try:
        poly = _polygon(geometry)
        area = _area_ha(poly)
        if area > config.SAT_MAX_AREA_HA:
            raise WorkerError(422, "PARCEL_TOO_LARGE",
                              f"Parcelle de {area:.0f} ha : la détection en direct est limitée à {config.SAT_MAX_AREA_HA:.0f} ha.")
        z = config.SAT_ZOOM
        lon0, lat0, lon1, lat1 = poly.bounds
        dlat = MARGIN_M / 111_320
        dlon = dlat / math.cos(math.radians((lat0 + lat1) / 2))
        tx0, ty0, tx1, ty1 = geo.tiles_covering((lon0 - dlon, lat0 - dlat, lon1 + dlon, lat1 + dlat), z)
        gsd = geo.ground_resolution_m((lat0 + lat1) / 2, z)
        n_tiles = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
        yield {"type": "start", "areaHa": round(area, 2), "zoom": z, "gsdM": round(gsd, 3), "tiles": n_tiles,
               "source": config.SAT_ATTRIBUTION}

        # date de l'image : service lent, interrogé en parallèle et envoyé dès qu'il répond (événement metadata)
        meta_task = asyncio.create_task(tiles.imagery_metadata(poly.centroid.x, poly.centroid.y))
        t0 = time.perf_counter()
        mosaic, covered = await tiles.fetch_mosaic(z, tx0, ty0, tx1, ty1)
        ox, oy = tx0 * geo.TILE_SIZE, ty0 * geo.TILE_SIZE          # pixel global du coin de la mosaïque
        H, W = covered.shape
        cols, rows = np.meshgrid(np.arange(W) + 0.5 + ox, np.arange(H) + 0.5 + oy)
        lon_px, lat_px = geo.global_px_to_lonlat(cols, rows, z)
        in_parcel = shapely.contains_xy(poly, lon_px, lat_px)
        coverage = float(covered[in_parcel].mean()) if in_parcel.any() else 0.0
        yield {"type": "imagery", "tiles": n_tiles, "coverage": round(coverage, 3),
               "ms": round((time.perf_counter() - t0) * 1000),
               "metadata": meta_task.result() if meta_task.done() else None}
        meta_sent = meta_task.done()
        if coverage < 0.5:
            raise WorkerError(422, "SATELLITE_NO_DATA",
                              "Le fond satellite n'a pas d'image assez détaillée sur cette parcelle.")

        veg_thr = tree_state.vegetation_threshold(mosaic, in_parcel & covered)
        trees: list[dict] = []
        weak: list[tuple[float, float]] = []        # détections YOLO sous le seuil : peut-être un petit arbre
        not_vegetation = 0
        t0 = time.perf_counter()
        step = BLOCK_TILES * geo.TILE_SIZE
        blocks = [(r, c) for r in range(0, H, step) for c in range(0, W, step)]
        for k, (r, c) in enumerate(blocks, 1):
            r0, c0 = max(r - PAD_PX, 0), max(c - PAD_PX, 0)
            r1, c1 = min(r + step + PAD_PX, H), min(c + step + PAD_PX, W)
            core = in_parcel[r:r + step, c:c + step] & covered[r:r + step, c:c + step]
            found = []
            if core.any():
                window = mosaic[r0:r1, c0:c1]
                crowns = await run_in_threadpool(detector, window, gsd)
                # OpenCV : couronne = pixels verts reliés au centre, et filtre de végétation (taches de sol sombres).
                # YOLO : couronne = ellipse de la boîte ; pas de filtre, le modèle a appris l'aspect d'un arbre et
                # les oliviers gris-vert de l'imagerie Esri tombent souvent sous le seuil ExG (2/3 rejetés à Meknès).
                crowns = tree_state.crown_metrics(window, crowns, gsd, veg_threshold=veg_thr if model is None else None)
                if model is not None:
                    for cr in crowns:
                        cr["vegetation"] = True
                for cr in crowns:
                    gx, gy = cr["cx"] + c0, cr["cy"] + r0               # pixel dans la mosaïque
                    if not (r <= gy < r + step and c <= gx < c + step):
                        continue                                        # appartient au bloc voisin
                    iy, ix = min(int(gy), H - 1), min(int(gx), W - 1)      # boîte collée au bord droit ou bas
                    if not (in_parcel[iy, ix] and covered[iy, ix]):
                        continue
                    if model is not None and cr["score"] < model.threshold:
                        weak.append(geo.global_px_to_lonlat(gx + ox, gy + oy, z))
                        continue
                    if not cr["vegetation"]:
                        not_vegetation += 1                             # tache sombre sans végétation : pas un arbre
                        continue
                    lon, lat = geo.global_px_to_lonlat(gx + ox, gy + oy, z)
                    tree = {"id": f"T{len(trees) + len(found) + 1:05d}", "lat": round(float(lat), 7),
                            "lon": round(float(lon), 7), "areaM2": round(cr["area_m2"], 2),
                            "radiusM": round(max(math.sqrt(cr["area_m2"] / math.pi), 0.5), 2),
                            "greenness": round(cr["greenness"], 4), "score": round(float(cr["score"]), 3)}
                    found.append(tree)
            trees.extend(found)
            yield {"type": "trees", "progress": {"done": k, "total": len(blocks)}, "trees": found}
        detect_ms = round((time.perf_counter() - t0) * 1000)

        # états relatifs à la parcelle, puis emplacements vides de la grille de plantation
        ref = tree_state.assign_states(trees)
        clon, clat = poly.centroid.x, poly.centroid.y
        xy = tree_state.to_local_m(np.array([t["lon"] for t in trees]), np.array([t["lat"] for t in trees]), clon, clat) \
            if trees else np.zeros((0, 2))

        weak_xy = tree_state.to_local_m(np.array([float(a) for a, _ in weak]), np.array([float(b) for _, b in weak]),
                                        clon, clat) if weak else np.zeros((0, 2))

        def inside(p: np.ndarray) -> bool:
            """Emplacement vide possible : dans la parcelle, couvert par l'image, sans détection même faible à 2 m."""
            lon_, lat_ = tree_state.from_local_m(p[None, :], clon, clat)
            gx, gy = geo.lonlat_to_global_px(float(lon_[0]), float(lat_[0]), z)
            iy, ix = int(gy - oy), int(gx - ox)
            if not (0 <= iy < H and 0 <= ix < W and in_parcel[iy, ix] and covered[iy, ix]):
                return False
            return not (len(weak_xy) and np.linalg.norm(weak_xy - p, axis=1).min() < WEAK_VETO_M)

        gaps_xy, grid = tree_state.find_gaps(xy, inside) if len(xy) else ([], {"regular": False})
        gaps = []
        if gaps_xy:
            glon, glat = tree_state.from_local_m(np.array(gaps_xy), clon, clat)
            gaps = [{"id": f"G{i + 1:04d}", "lat": round(float(a), 7), "lon": round(float(b), 7), "state": "MISSING"}
                    for i, (b, a) in enumerate(zip(glon, glat))]
        counts = {s: sum(t["state"] == s for t in trees) for s in ("VIGOROUS", "WATCH", "WEAK", "UNKNOWN")}
        counts["MISSING"] = len(gaps)
        yield {"type": "done", "trees": [{"id": t["id"], "state": t["state"], "reasons": t["reasons"],
                                          "areaRatio": t.get("areaRatio"), "greennessZ": t.get("greennessZ")}
                                         for t in trees],
               "gaps": gaps, "summary": {"trees": len(trees), "densityPerHa": round(len(trees) / area, 1) if area else None,
                                         "counts": counts, "reference": ref, "grid": grid,
                                         "vegetationThreshold": round(veg_thr, 3), "rejectedNotVegetation": not_vegetation},
               "timings": {"detectionMs": detect_ms, "totalMs": round((time.perf_counter() - t_start) * 1000)},
               "detector": detector_name}
        if not meta_sent:
            yield {"type": "metadata", "metadata": await meta_task}
    except WorkerError as exc:
        yield {"type": "error", "code": exc.code, "message": exc.message}
    except Exception:  # noqa: BLE001 - le flux doit se terminer par un événement, jamais en silence
        log.exception("Détection en direct interrompue")
        yield {"type": "error", "code": "LIVE_DETECTION_FAILED", "message": "La détection s'est arrêtée sur une erreur interne."}

