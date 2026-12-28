"""Détection en direct sur les images d'un drone : photo par photo, ou images extraites d'une vidéo.

Pour chaque image, YOLO11n détecte les couronnes. Si l'image porte sa position (GPS, hauteur, cap, caméra), chaque
couronne est projetée au sol et fusionnée avec celles des images précédentes du même vol : un arbre vu sur trois photos
qui se chevauchent reste un seul arbre. L'image est d'abord remise à l'échelle d'entraînement du modèle (environ
1,7 cm/px) quand sa résolution au sol est connue, ce qui permet de voler à d'autres hauteurs que le vol d'origine.
"""
from __future__ import annotations

import io
import math
import re
import threading
import time
import uuid
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

from ..common.api_response import WorkerError
from ..image_processing import yolo_crowns
from . import geo, tree_state

TARGET_GSD_M = 0.017
MERGE_DISTANCE_M = 2.5          # deux détections plus proches appartiennent au même arbre (moins de la moitié d'un
                                # espacement de plantation de 6 m)
ALIGN_RADIUS_M = 3.0            # recalage : appariement avec l'arbre connu le plus proche
ALIGN_MIN_MATCHES = 8
SESSION_TTL_S = 3600
MAX_SESSIONS = 50


# --------------------------------------------------------------------------- lecture d'une image
@dataclass
class Frame:
    rgb: np.ndarray                      # (H, W, 3) uint8
    pose: geo.DronePose | None
    camera: geo.Camera | None
    gsd_m: float | None


def _xmp_value(xmp: bytes, name: str) -> float | None:
    m = re.search(rb'(?:drone-dji:)?' + name.encode() + rb'="([-+0-9.]+)"', xmp)
    return float(m.group(1)) if m else None


def read_frame(data: bytes, lat: float | None = None, lon: float | None = None, height_m: float | None = None,
               yaw_deg: float | None = None, gsd_cm: float | None = None) -> Frame:
    """Décode une image et sa pose : métadonnées EXIF/XMP du drone, ou valeurs passées par le client (vidéo)."""
    try:
        img = Image.open(io.BytesIO(data))
        exif = img.getexif()
        xmp = img.info.get("xmp", b"")
        xmp = xmp if isinstance(xmp, bytes) else str(xmp).encode()
        rgb = np.asarray(ImageOps.exif_transpose(img).convert("RGB"))
    except Exception as exc:  # noqa: BLE001
        raise WorkerError(415, "UNSUPPORTED_IMAGE", "Image illisible : JPEG ou PNG attendu.") from exc
    h, w = rgb.shape[:2]
    model = str(exif.get(0x0110, "")).strip("\x00 ").strip()
    camera = geo.CAMERAS.get(model)
    gps = exif.get_ifd(0x8825)
    if lat is None and 2 in gps and 4 in gps:
        dms = lambda t: float(t[0]) + float(t[1]) / 60 + float(t[2]) / 3600  # noqa: E731
        lat = dms(gps[2]) * (-1 if gps.get(1) == "S" else 1)
        lon = dms(gps[4]) * (-1 if gps.get(3) == "W" else 1)
    if height_m is None:
        height_m = _xmp_value(xmp, "RelativeAltitude")
    if yaw_deg is None:
        yaw_deg = _xmp_value(xmp, "GimbalYawDegree")
        if yaw_deg is None:
            yaw_deg = _xmp_value(xmp, "FlightYawDegree")
    pitch = _xmp_value(xmp, "GimbalPitchDegree")
    pose = None
    if lat is not None and lon is not None and height_m and yaw_deg is not None and (pitch is None or pitch <= -80):
        pose = geo.DronePose(lat, lon, height_m, yaw_deg)
    gsd = gsd_cm / 100 if gsd_cm else None
    if gsd is None and pose and camera:
        gsd = geo.drone_gsd_m(pose, camera, w)
    return Frame(rgb, pose, camera, gsd)


# --------------------------------------------------------------------------- détection sur une image en mémoire
def detect_crowns(model: yolo_crowns.YoloModel, rgb: np.ndarray) -> list[dict]:
    """Mêmes tuiles, NMS, seuil et fusion entre tuiles que yolo_crowns.detect, sur un tableau en mémoire."""
    H, W = rgb.shape[:2]
    B, S, T, C = [], [], [], []
    name = model.session.get_inputs()[0].name
    for k, (x0, y0, w, h) in enumerate(yolo_crowns.tile_grid(W, H)):
        x, shape_ = yolo_crowns.letterbox(rgb[y0:y0 + h, x0:x0 + w])
        b, s = yolo_crowns.postprocess(model.session.run(None, {name: x})[0], shape_)
        if not len(b):
            continue
        edge = 2.0
        cut = np.zeros(len(b), bool)
        if x0 > 0: cut |= b[:, 0] <= edge
        if y0 > 0: cut |= b[:, 1] <= edge
        if x0 + w < W: cut |= b[:, 2] >= w - edge
        if y0 + h < H: cut |= b[:, 3] >= h - edge
        B.append(b + [x0, y0, x0, y0]); S.append(s); T.append(np.full(len(b), k)); C.append(cut)
    if not B:
        return []
    boxes, scores, tids, cut = np.concatenate(B), np.concatenate(S), np.concatenate(T), np.concatenate(C)
    keep = scores >= model.threshold
    boxes, scores, tids, cut = boxes[keep], scores[keep], tids[keep], cut[keep]
    g = yolo_crowns.merge_tiles(boxes, scores, tids, cut)
    out = []
    for (x1, y1, x2, y2), s in zip(boxes[g], scores[g]):
        out.append({"cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2, "box": [x1, y1, x2, y2],
                    "contour": np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float),
                    "area_px": math.pi / 4 * (x2 - x1) * (y2 - y1), "score": float(s)})
    return out


# --------------------------------------------------------------------------- vol : fusion des arbres vus
@dataclass
class FlightSession:
    id: str
    trees: list[dict] = field(default_factory=list)
    frames: int = 0
    updated: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def align(self, found: list[dict]) -> tuple[float, float] | None:
        """Recale les arbres d'une image sur ceux déjà vus : corrige la dérive du GPS du drone (environ 1 m).

        Décalage = médiane des écarts entre chaque couronne et l'arbre connu le plus proche (à moins de ALIGN_RADIUS_M),
        recalculée deux fois. Il faut au moins ALIGN_MIN_MATCHES paires, sinon l'image garde sa position GPS.
        """
        if len(self.trees) < ALIGN_MIN_MATCHES or len(found) < ALIGN_MIN_MATCHES:
            return None
        lat0 = self.trees[0]["lat"]
        k = math.pi / 180 * geo.EARTH_RADIUS_M
        kx = k * math.cos(math.radians(lat0))
        known = np.c_[[t["lon"] * kx for t in self.trees], [t["lat"] * k for t in self.trees]]
        pts = np.c_[[t["lon"] * kx for t in found], [t["lat"] * k for t in found]]
        shift = np.zeros(2)
        for _ in range(2):
            moved = pts + shift
            d = np.linalg.norm(moved[:, None, :] - known[None, :, :], axis=2)
            j = d.argmin(axis=1)
            ok = d[np.arange(len(pts)), j] < ALIGN_RADIUS_M
            if ok.sum() < ALIGN_MIN_MATCHES:
                return None
            shift = shift + np.median(known[j[ok]] - moved[ok], axis=0)
        for t, (x, y) in zip(found, pts + shift):
            t["lon"], t["lat"] = round(float(x / kx), 7), round(float(y / k), 7)
        return float(shift[0]), float(shift[1])

    def merge(self, found: list[dict]) -> int:
        """Ajoute les arbres d'une image (déjà recalés) ; renvoie le nombre de nouveaux arbres."""
        new = 0
        lons = np.array([s["lon"] for s in self.trees], float)
        lats = np.array([s["lat"] for s in self.trees], float)
        n_before = len(self.trees)
        for t in found:
            best, best_d = None, MERGE_DISTANCE_M
            if n_before:
                d = geo.metres_between(t["lon"], t["lat"], lons, lats)
                j = int(np.argmin(d))
                if d[j] < best_d:
                    best, best_d = self.trees[j], float(d[j])
            if best is None:
                t["id"] = f"D{len(self.trees) + 1:05d}"
                t["views"] = 1
                self.trees.append(t)
                new += 1
            else:                                   # moyenne des positions, mesures de la vue la plus sûre
                n = best["views"]
                best["lat"] = round((best["lat"] * n + t["lat"]) / (n + 1), 7)
                best["lon"] = round((best["lon"] * n + t["lon"]) / (n + 1), 7)
                best["views"] = n + 1
                best["spreadM"] = round(max(best.get("spreadM", 0.0), best_d), 2)
                if t["score"] > best["score"]:
                    for key in ("areaM2", "radiusM", "greenness", "score"):
                        best[key] = t[key]
        return new


_sessions: dict[str, FlightSession] = {}
_sessions_lock = threading.Lock()


def new_session() -> FlightSession:
    with _sessions_lock:
        now = time.time()
        for k in [k for k, s in _sessions.items() if now - s.updated > SESSION_TTL_S]:
            del _sessions[k]
        if len(_sessions) >= MAX_SESSIONS:
            oldest = min(_sessions.values(), key=lambda s: s.updated)
            del _sessions[oldest.id]
        s = FlightSession(uuid.uuid4().hex)
        _sessions[s.id] = s
        return s


def get_session(session_id: str) -> FlightSession:
    s = _sessions.get(session_id)
    if s is None:
        raise WorkerError(404, "FLIGHT_NOT_FOUND", "Vol inconnu ou expiré : démarrez un nouveau vol.")
    return s


# --------------------------------------------------------------------------- traitement d'une image
def process_frame(model: yolo_crowns.YoloModel | None, frame: Frame, session: FlightSession | None) -> dict:
    if model is None:
        raise WorkerError(503, "MODEL_UNAVAILABLE", "Le modèle YOLO n'est pas chargé.")
    t0 = time.perf_counter()
    rgb, scale = frame.rgb, 1.0
    warning = None
    if frame.gsd_m:
        scale = frame.gsd_m / TARGET_GSD_M
        if not 0.25 <= scale <= 4:
            raise WorkerError(422, "INCOMPATIBLE_RESOLUTION",
                              f"Résolution {frame.gsd_m * 100:.1f} cm/px : trop loin des 1,7 cm/px du modèle.")
        if abs(scale - 1) > 0.05:
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    else:
        warning = ("Résolution au sol inconnue : l'image est analysée telle quelle. Le modèle attend environ "
                   "1,7 cm par pixel (drone à environ 60 m avec une caméra 20 Mpx).")
    crowns = detect_crowns(model, rgb)
    gsd_model = TARGET_GSD_M if frame.gsd_m else None
    tree_state.crown_metrics(rgb, crowns, gsd_model or 1.0)
    detect_ms = round((time.perf_counter() - t0) * 1000)

    h, w = frame.rgb.shape[:2]
    boxes = [{"box": [round(v / scale, 1) for v in c["box"]], "score": round(c["score"], 3)} for c in crowns]
    result = {"width": w, "height": h, "boxes": boxes, "count": len(boxes), "detectionMs": detect_ms,
              "gsdCm": round(frame.gsd_m * 100, 2) if frame.gsd_m else None, "warning": warning,
              "georeferenced": frame.pose is not None and frame.gsd_m is not None}

    if result["georeferenced"]:
        pose = frame.pose
        cx = np.array([c["cx"] / scale for c in crowns])
        cy = np.array([c["cy"] / scale for c in crowns])
        lon, lat = geo.drone_px_to_lonlat(cx, cy, pose, frame.gsd_m, w, h) if len(crowns) else ([], [])
        found = [{"lat": round(float(la), 7), "lon": round(float(lo), 7), "areaM2": round(c["area_m2"], 2),
                  "radiusM": round(math.sqrt(c["area_m2"] / math.pi), 2), "greenness": round(c["greenness"], 4),
                  "score": round(c["score"], 3)} for c, lo, la in zip(crowns, lon, lat)]
        result["footprint"] = {"type": "Polygon", "coordinates": [geo.drone_footprint(pose, frame.gsd_m, w, h)]}
        result["pose"] = {"lat": pose.lat, "lon": pose.lon, "heightM": pose.height_m, "yawDeg": pose.yaw_deg}
        if session is not None:
            with session.lock:
                shift = session.align(found)
                result["alignmentM"] = None if shift is None else {"east": round(shift[0], 2), "north": round(shift[1], 2)}
                result["newTrees"] = session.merge(found)
                session.frames += 1
                session.updated = time.time()
                ref = tree_state.assign_states(session.trees)
                result["flight"] = {"id": session.id, "frames": session.frames, "trees": len(session.trees),
                                    "reference": ref}
                result["trees"] = [dict(t) for t in session.trees]
        else:
            result["trees"] = found
    return result
