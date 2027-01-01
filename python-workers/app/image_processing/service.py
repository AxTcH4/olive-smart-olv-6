"""Image Processing Worker : récupère les images d'un job, détecte les couronnes et produit les observations."""
from __future__ import annotations

import uuid
from uuid import UUID

import cv2
import numpy as np
import rasterio
from pydantic import conlist, field_validator
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

from ..common import job_store, raster
from ..common.api_response import WorkerError
from ..common.schemas import AcquisitionRef, CamelModel, Geometry, ObservationBatch
from . import imagery, opencv_crowns, yolo_crowns

DRONE_MAX_GSD_M = 0.05
# Deux couronnes qui se recouvrent plus que ça sont le même arbre vu deux fois (bord de tuile, double détection).
# Tree Tracking refuse un lot au-delà de 0,8 ; on retire les doublons avant, en gardant la plus grande couronne.
DUPLICATE_IOU = 0.5


class ProcessingJobRequest(CamelModel):
    parcel_id: UUID
    parcel_geometry: Geometry
    acquisitions: conlist(AcquisitionRef, min_length=1)

    @field_validator("parcel_geometry")
    @classmethod
    def _polygon(cls, g: Geometry):
        if g.type not in ("Polygon", "MultiPolygon"):
            raise ValueError("la géométrie de la parcelle doit être un Polygon ou un MultiPolygon GeoJSON")
        return g


class ProcessingJobResult(CamelModel):
    job_id: UUID
    batches: list[ObservationBatch]
    warnings: list[str]


def process(job_id: UUID, request: ProcessingJobRequest, yolo: yolo_crowns.YoloModel | None) -> ProcessingJobResult:
    geometry = request.parcel_geometry.model_dump()
    directory = job_store.job_dir(job_id)
    batches, stored, warnings = [], [], []

    invalid_outlines = 0
    for acq in sorted(request.acquisitions, key=lambda a: a.acquisition_date):
        path, bands = imagery.resolve_image(acq, geometry, directory)
        info = raster.describe(path, bands)
        parcel = raster.parcel_in_raster_crs(geometry, info.crs)
        crowns, detector, window, transform = _detect(info, parcel, yolo)

        observations, internal = [], []
        with rasterio.open(path) as ds:
            rgb = ds.read(list(info.rgb_bands), window=window)
        exg = raster.normalized_exg(rgb)
        xs, ys = raster.apply(transform, [c["cx"] for c in crowns], [c["cy"] for c in crowns])
        for crown, x, y in zip(crowns, xs, ys):
            if not parcel.contains(Point(x, y)):
                continue
            ring_x, ring_y = raster.apply(transform, crown["contour"][:, 0], crown["contour"][:, 1])
            lon, lat = raster.to_wgs84(info.crs, [x], [y])
            ring_lon, ring_lat = raster.to_wgs84(info.crs, ring_x, ring_y)
            ring = [[round(a, 8), round(b, 8)] for a, b in zip(ring_lon, ring_lat)]
            ring.append(ring[0])
            ring = _valid_ring(ring)
            if ring is None:
                invalid_outlines += 1
                continue
            mask = np.zeros(exg.shape, np.uint8)
            local = (crown["contour"] - [window.col_off, window.row_off]).round().astype(np.int32)
            cv2.fillPoly(mask, [local], 1)
            exg_mean = float(exg[mask > 0].mean()) if mask.any() else float("nan")
            obs_id = uuid.uuid4()
            area_m2 = round(crown["area_px"] * info.gsd_m ** 2, 3)
            observations.append({
                "observationId": obs_id,
                "centroid": {"x": round(lon[0], 8), "y": round(lat[0], 8), "crs": "EPSG:4326"},
                "crownGeometry": {"type": "Polygon", "coordinates": [ring]},
                "crownArea": area_m2,
                "vegetationIndices": {"exgMean": round(exg_mean, 5)},
            })
            internal.append({"observationId": str(obs_id), "x": float(x), "y": float(y),
                             "crownArea": area_m2, "exgMean": exg_mean})

        observations, internal = _drop_duplicates(observations, internal)
        if not observations:
            warnings.append(f"Acquisition {acq.acquisition_id} ({acq.acquisition_date}) : aucune couronne détectée.")
        batches.append(ObservationBatch(
            acquisition_id=acq.acquisition_id, acquisition_date=acq.acquisition_date, source=acq.source,
            source_reference=acq.source_reference, image_reference=acq.image_reference or str(path),
            detector=detector, observations=observations))
        stored.append({"acquisitionId": str(acq.acquisition_id), "acquisitionDate": acq.acquisition_date.isoformat(),
                       "path": str(path), "bands": list(info.rgb_bands), "crs": info.crs, "gsdM": info.gsd_m,
                       "detector": detector, "observations": internal})

    if invalid_outlines:
        warnings.append(f"{invalid_outlines} contour(s) de couronne non valides (auto-intersection) ignorés.")
    if any(b.detector == "opencv_dog" for b in batches):
        warnings.append("Couronnes détectées par la méthode OpenCV de référence (F1 0,48 sur le Test OQDS) : "
                        "une partie des arbres n'est pas détectée.")
    job_store.save_processing(job_id, {"parcelId": str(request.parcel_id), "parcelGeometry": geometry,
                                       "acquisitions": stored})
    return ProcessingJobResult(job_id=job_id, batches=batches, warnings=warnings)


def _valid_ring(ring):
    """Contour GeoJSON valide après arrondi (auto-intersections réparées, plus grand polygone conservé) ou None."""
    from shapely.geometry import Polygon
    from shapely.validation import make_valid

    def rounded(poly):
        return Polygon([(round(x, 8), round(y, 8)) for x, y in poly.exterior.coords])

    poly = Polygon(ring)
    for _ in range(3):
        if poly.is_valid and poly.area > 0:
            return [[x, y] for x, y in poly.exterior.coords]
        fixed = make_valid(poly)
        parts = [g for g in getattr(fixed, "geoms", [fixed]) if g.geom_type == "Polygon" and g.area > 0]
        if not parts:
            return None
        poly = rounded(max(parts, key=lambda g: g.area))
    return None


def _detect(info: raster.RasterInfo, parcel, yolo):
    """Choisit le détecteur selon la résolution de l'image ; refuse les résolutions qu'aucun modèle ne couvre."""
    with rasterio.open(info.path) as ds:
        if info.gsd_m <= DRONE_MAX_GSD_M:
            if yolo is None:
                raise WorkerError(503, "MODEL_UNAVAILABLE", "Le modèle YOLO de détection des couronnes n'est pas chargé.")
            window = raster.parcel_window(ds, parcel)
            crowns = yolo_crowns.detect(yolo, info.path, info.rgb_bands, window, info.gsd_m)
            return crowns, "yolo11n", window, ds.transform
        lo, hi = opencv_crowns.GSD_RANGE_M
        if lo <= info.gsd_m <= hi:
            window = raster.parcel_window(ds, parcel, margin_m=opencv_crowns.MAX_RADIUS_M * 2)
            rgb = ds.read(list(info.rgb_bands), window=window)
            crowns = opencv_crowns.detect(rgb, info.gsd_m)
            for c in crowns:      # coordonnées de la fenêtre -> coordonnées de l'image entière
                c["cx"] += window.col_off; c["cy"] += window.row_off
                c["contour"] = c["contour"] + [window.col_off, window.row_off]
            return crowns, "opencv_dog", window, ds.transform
    raise WorkerError(422, "INCOMPATIBLE_RESOLUTION",
                      f"Résolution de {info.gsd_m:.2f} m/px : aucune méthode ne détecte des couronnes de 3 à 6 m à cette "
                      f"échelle (méthode OpenCV : {lo}-{hi} m/px ; YOLO : images drone d'environ 1,7 cm/px). "
                      "Une image Sentinel-2 (10 m/px) ne permet pas de distinguer les oliviers un par un.")


def _drop_duplicates(observations: list[dict], internal: list[dict]) -> tuple[list[dict], list[dict]]:
    """Retire les couronnes en double (IoU > DUPLICATE_IOU avec une couronne plus grande déjà gardée)."""
    if len(observations) < 2:
        return observations, internal
    polygons = [Polygon(o["crownGeometry"]["coordinates"][0]) for o in observations]
    order = sorted(range(len(polygons)), key=lambda i: -polygons[i].area)
    tree = STRtree(polygons)
    dropped: set[int] = set()
    for i in order:
        if i in dropped:
            continue
        for j in tree.query(polygons[i]):
            j = int(j)
            if j == i or j in dropped or polygons[j].area > polygons[i].area:
                continue
            union = polygons[i].union(polygons[j]).area
            if union > 0 and polygons[i].intersection(polygons[j]).area / union > DUPLICATE_IOU:
                dropped.add(j)
    if not dropped:
        return observations, internal
    keep = [k for k in range(len(observations)) if k not in dropped]
    return [observations[k] for k in keep], [internal[k] for k in keep]
