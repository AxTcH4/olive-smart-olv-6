"""Détection en direct sur les images d'un drone : photo par photo, ou images extraites d'une vidéo.

Pour chaque image, YOLO11n détecte les couronnes. Si l'image porte sa position (GPS, hauteur, cap, caméra), chaque
couronne est projetée au sol et fusionnée avec celles des images précédentes du même vol : un arbre vu sur trois photos
qui se chevauchent reste un seul arbre. L'image est d'abord remise à l'échelle d'entraînement du modèle (environ
1,7 cm/px) quand sa résolution au sol est connue, ce qui permet de voler à d'autres hauteurs que le vol d'origine.

Fusion d'un vol (FlightSession) :
  1. recalage de l'image sur les arbres déjà vus (similitude, appariement un-pour-un) ;
  2. échelle et rotation communes au vol, estimées sur la dérive du recalage d'une image à l'autre : sur le vol de
     démonstration, les distances mesurées sur les photos sont environ 8 % trop courtes par rapport au GPS
     (hauteur relative du drone différente de la hauteur au-dessus des couronnes), ce qui suffisait à placer en
     double les arbres vus depuis deux passages ;
  3. fusion un-pour-un des détections avec les arbres connus, puis fusion des arbres proches que les photos ne
     voient presque jamais séparés ;
  4. publication des seuls arbres confirmés (détectés sur au moins un tiers des photos qui les couvraient).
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
from . import drone_v4, geo, tree_state

TARGET_GSD_M = 0.017
CROWN_HEIGHT_M = 2.0            # hauteur supposée du centre des couronnes : un objet en hauteur est déplacé sur la photo,
                                # loin du point sous le drone (h / H, environ 3 % à 61 m). Valeur de départ seulement :
                                # l'échelle du vol (FlightSession.scale) corrige ensuite l'écart réel.
MERGE_DISTANCE_M = 2.5          # plafond du rayon de fusion d'une détection avec un arbre connu
MERGE_FRACTION = 0.4            # rayon de fusion = 0,4 x espacement des arbres (limité au plafond)
DUPLICATE_FRACTION = 0.5        # second passage : arbre non revu à moins de 0,5 x espacement -> même arbre
DEFAULT_SPACING_M = 6.0         # espacement supposé tant qu'il n'est pas mesuré (plantation 6 x 6 m)
ALIGN_RADII_M = (3.0, 2.0, 1.5) # recalage : rayons d'appariement successifs avec les arbres connus
ALIGN_MIN_MATCHES = 8
ALIGN_MAX_SCALE = 0.05          # écart d'échelle accepté (hauteur relative du drone fausse de quelques mètres)
ALIGN_MAX_ROTATION_DEG = 1.0    # écart de cap accepté par image (le biais commun au vol est estimé à part)
SCALE_MAX_CORRECTION = 0.2      # échelle du vol bornée à +/- 20 %
SCALE_MAX_ROTATION_DEG = 10.0   # biais de cap (boussole) du vol borné à +/- 10 degrés
EDGE_PX = 2.0                   # boîte à moins de 2 px du bord de la photo : couronne coupée
COVER_MARGIN_M = 2.0           # marge intérieure d'une photo pour compter qu'un arbre y était visible
CONSOLIDATE_FRACTION = 0.6      # rayon de la fusion des arbres proches rarement vus séparés (x espacement)
PARTIAL_WEIGHT = 0.25           # poids d'une couronne coupée dans la position moyenne (son centre est décalé)
SESSION_TTL_S = 3600
SESSION_ACTIVE_S = 600          # un vol mis à jour depuis moins de 10 min n'est jamais évincé
MAX_SESSIONS = 200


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


def _gps_position(gps) -> tuple[float | None, float | None]:
    """Latitude et longitude de l'IFD GPS ; None si absentes ou illisibles (dénominateur nul, valeurs hors bornes)."""
    if 2 not in gps or 4 not in gps:
        return None, None
    try:
        dms = lambda t: float(t[0]) + float(t[1]) / 60 + float(t[2]) / 3600  # noqa: E731
        lat = dms(gps[2]) * (-1 if gps.get(1) == "S" else 1)
        lon = dms(gps[4]) * (-1 if gps.get(3) == "W" else 1)
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return None, None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return None, None
    return lat, lon


def read_frame(data: bytes, lat: float | None = None, lon: float | None = None, height_m: float | None = None,
               yaw_deg: float | None = None, gsd_cm: float | None = None) -> Frame:
    """Décode une image et sa pose : métadonnées EXIF/XMP du drone, ou valeurs passées par le client (vidéo)."""
    try:
        img = Image.open(io.BytesIO(data))
        exif = img.getexif()
        gps = exif.get_ifd(0x8825)
        exif_ifd = exif.get_ifd(0x8769)
        xmp = img.info.get("xmp", b"")
        xmp = xmp if isinstance(xmp, bytes) else str(xmp).encode()
        rgb = np.asarray(ImageOps.exif_transpose(img).convert("RGB"))
    except Exception as exc:  # noqa: BLE001
        raise WorkerError(415, "UNSUPPORTED_IMAGE", "Image illisible : JPEG ou PNG attendu.") from exc
    h, w = rgb.shape[:2]
    model = str(exif.get(0x0110, "")).strip("\x00 ").strip()
    camera = geo.CAMERAS.get(model)
    if lat is None or lon is None:
        lat, lon = _gps_position(gps)
    if height_m is None:
        height_m = _xmp_value(xmp, "RelativeAltitude")
    if yaw_deg is None:
        yaw_deg = _xmp_value(xmp, "GimbalYawDegree")
        if yaw_deg is None:
            yaw_deg = _xmp_value(xmp, "FlightYawDegree")
    pitch = _xmp_value(xmp, "GimbalPitchDegree")
    pose = None
    if lat is not None and lon is not None and height_m and height_m > 0 and yaw_deg is not None \
            and (pitch is None or pitch <= -80):
        pose = geo.DronePose(lat, lon, height_m, yaw_deg)
    gsd = gsd_cm / 100 if gsd_cm else None
    if gsd is None and pose:
        if camera:
            gsd = geo.drone_gsd_m(pose, camera, w)
        else:                                   # caméra inconnue : focale équivalente 35 mm de l'EXIF, si présente
            try:
                f35 = float(exif_ifd.get(0xA405) or 0)
            except (TypeError, ValueError):
                f35 = 0.0
            if math.isfinite(f35) and f35 > 0:
                gsd = geo.drone_gsd_m_35mm(pose.height_m, f35, w)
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
def _pairs_one_to_one(d: np.ndarray, radius: float, rows_free=None, cols_free=None) -> list[tuple[int, int, float]]:
    """Appariement un-pour-un par distance croissante (chaque détection et chaque arbre servent au plus une fois).

    Les points étant espacés de plusieurs mètres pour des rayons de 1,5 à 3 m, cet ordre glouton donne en pratique le
    même résultat que l'affectation optimale (méthode hongroise)."""
    if d.size == 0:
        return []
    mask = d < radius
    if rows_free is not None:
        mask &= rows_free[:, None]
    if cols_free is not None:
        mask &= cols_free[None, :]
    r, c = np.nonzero(mask)
    order = np.argsort(d[r, c], kind="stable")
    used_r, used_c, out = set(), set(), []
    for i, j in zip(r[order], c[order]):
        if i in used_r or j in used_c:
            continue
        used_r.add(i); used_c.add(j)
        out.append((int(i), int(j), float(d[i, j])))
    return out


def _public(t: dict) -> dict:
    return {k: v for k, v in t.items() if not k.startswith("_")}


@dataclass
class FlightSession:
    """Arbres d'un vol, dans un repère local en mètres (est, nord) centré sur la première image géoréférencée.

    Chaque image k garde son centre GPS G, sa correction t (translation) et a (rotation et échelle autour du centre) ;
    chaque détection garde son vecteur z depuis le centre, tel que projeté avec la hauteur du drone. Sa position est
    G + t + a.m.z, où m est un facteur d'échelle commun au vol, estimé en cours de vol (voir _update_scale). Un arbre
    est la moyenne pondérée de ses détections.
    """
    id: str
    trees: list[dict] = field(default_factory=list)
    frames: int = 0
    updated: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)
    origin: tuple[float, float] | None = None              # (lat, lon) du repère local
    scale: complex = 1 + 0j                                 # m : échelle et rotation communes au vol
    scale_samples: list[complex] = field(default_factory=list)
    spacings: list[float] = field(default_factory=list)     # espacement médian mesuré sur chaque image
    poses: list[dict] = field(default_factory=list)         # par image : G, t, a (complexes), recalée ou non
    last_fit: dict | None = None
    next_id: int = 0
    alias: dict = field(default_factory=dict)              # identifiant fusionné -> identifiant conservé
    _pending: dict | None = None

    # ---- repère local
    def _scales(self) -> tuple[float, float]:
        k = math.pi / 180 * geo.EARTH_RADIUS_M
        return k * math.cos(math.radians(self.origin[0])), k

    def _to_z(self, items: list[dict]) -> np.ndarray:
        if self.origin is None:
            self.origin = (items[0]["lat"], items[0]["lon"]) if items else (0.0, 0.0)
        kx, ky = self._scales()
        return np.array([(t["lon"] - self.origin[1]) * kx + 1j * (t["lat"] - self.origin[0]) * ky for t in items],
                        complex)

    def _set_lonlat(self, t: dict, p: complex) -> None:
        kx, ky = self._scales()
        t["lon"], t["lat"] = round(self.origin[1] + p.real / kx, 7), round(self.origin[0] + p.imag / ky, 7)

    def _known(self) -> np.ndarray:
        return np.array([t["_p"] for t in self.trees], complex)

    def spacing_m(self) -> float:
        return float(np.median(self.spacings)) if self.spacings else DEFAULT_SPACING_M

    @property
    def shift(self) -> complex:
        """Correction de la dernière image : point de départ du recalage de la suivante (dérive lente du GPS)."""
        return self.poses[-1]["t"] if self.poses else 0j

    # ---- recalage
    def align(self, found: list[dict], centre: tuple[float, float] | None = None,
              extent: tuple[float, float, float] | None = None) -> tuple[float, float] | None:
        """Recale les arbres d'une image sur ceux déjà vus : dérive du GPS, erreur de cap et de hauteur du drone.

        Similitude (translation, petite rotation, échelle) autour du centre de l'image, par moindres carrés sur des
        paires couronne / arbre connu appariées un-pour-un (rayons 3 puis 2 puis 1,5 m, paires aberrantes écartées).
        Deux départs sont essayés, la correction de l'image précédente (la dérive du GPS est lente) et la position GPS
        brute (utile après un virage) ; on garde celui qui apparie le plus de couronnes. Les couronnes coupées par le
        bord ne servent pas au recalage. Moins de ALIGN_MIN_MATCHES paires : l'image garde la correction précédente et
        la fonction renvoie None. Sinon renvoie la translation (est, nord) au centre, en mètres.
        extent : (demi-largeur, demi-hauteur au sol en m, cap en degrés) de l'image, pour compter les arbres couverts.
        """
        self.last_fit = None
        self._pending = None
        if not found:
            return None
        pts = self._to_z(found)
        g = self._to_z([{"lat": centre[0], "lon": centre[1]}])[0] if centre else pts.mean()
        z = pts - g                                              # vecteur brut, avant le facteur d'échelle du vol
        full = np.array([not f.get("partial") for f in found])
        known = self._known()
        best = None
        if len(known) >= ALIGN_MIN_MATCHES and full.sum() >= ALIGN_MIN_MATCHES:
            zm = self.scale * z
            reach = float(np.abs(zm).max()) + ALIGN_RADII_M[0] + abs(self.shift)
            kz = known[np.abs(known - g) < reach] - g
            if len(kz) >= ALIGN_MIN_MATCHES:
                starts = [self.shift] + ([0j] if abs(self.shift) > 0.5 else [])
                fits = [f for f in (self._fit(zm, kz, full, t0) for t0 in starts) if f is not None]
                if fits:
                    best = max(fits, key=lambda f: (f[2], -f[3]))
        reference = not self.poses                               # première image : elle fixe le repère
        if best is None:
            a, t = 1 + 0j, self.shift
        else:
            a, t, n_pairs, _ = best
            self.last_fit = {"scale": round(float(abs(a)), 4), "rotationDeg": round(float(math.degrees(np.angle(a))), 2),
                             "matches": n_pairs, "flightScale": round(abs(self.scale), 4),
                             "flightRotationDeg": round(math.degrees(np.angle(self.scale)), 2)}
        self._pending = {"G": complex(g), "t": complex(t), "a": complex(a), "ok": best is not None or reference,
                         "z": z, "extent": extent}
        for f, p in zip(found, g + t + a * self.scale * z):
            self._set_lonlat(f, p)
        return None if best is None else (float(t.real), float(t.imag))

    @staticmethod
    def _fit(zm: np.ndarray, kz: np.ndarray, full: np.ndarray, t: complex):
        """Ajuste x -> t + a.x (a : échelle et rotation bornées) ; renvoie (a, t, paires, résidu médian) ou None."""
        a = 1 + 0j
        for radius in ALIGN_RADII_M:
            d = np.abs((t + a * zm)[:, None] - kz[None, :])
            pairs = _pairs_one_to_one(d, radius, rows_free=full)
            if len(pairs) < ALIGN_MIN_MATCHES:
                return None
            i = np.array([p[0] for p in pairs]); j = np.array([p[1] for p in pairs])
            res = np.array([p[2] for p in pairs])
            keep = res <= max(2.5 * float(np.median(res)), 0.3)            # paires aberrantes écartées
            src, dst = zm[i[keep]], kz[j[keep]]
            ms, md = src.mean(), dst.mean()
            a = np.vdot(src - ms, dst - md) / max(np.vdot(src - ms, src - ms).real, 1e-9)
            s = min(max(abs(a), 1 - ALIGN_MAX_SCALE), 1 + ALIGN_MAX_SCALE)
            rot = min(max(math.degrees(np.angle(a)), -ALIGN_MAX_ROTATION_DEG), ALIGN_MAX_ROTATION_DEG)
            a = s * complex(math.cos(math.radians(rot)), math.sin(math.radians(rot)))
            t = md - a * ms
        return a, t, int(keep.sum()), float(np.median(np.abs(t + a * src - dst)))

    def _update_scale(self) -> None:
        """Échelle et rotation communes au vol (nombre complexe m), estimées sur les images consécutives recalées.

        Si les vecteurs mesurés sur la photo sont faux d'un même facteur q (complexe) - hauteur relative du drone
        différente de la hauteur au-dessus des couronnes (terrain plus haut que le décollage, hauteur des arbres,
        focale nominale), biais de la boussole sur le cap -, chaque image reste cohérente avec la précédente mais la
        correction t dérive avec le déplacement GPS : t_k - t_(k-1) = -(1 - m.q) (G_k - G_(k-1)). On en tire q, puis
        m = 1 / q (médiane sur les images), et on recalcule tout le vol si m change de plus de 0,5 %.
        """
        if len(self.poses) < 2:
            return
        p0, p1 = self.poses[-2], self.poses[-1]
        dg = p1["G"] - p0["G"]
        if not (p0["ok"] and p1["ok"]) or abs(dg) < 3.0:
            return
        r = 1 + (p1["t"] - p0["t"]) / dg
        if abs(r) < 0.5:
            return
        self.scale_samples.append(self.scale / r)
        recent = np.array(self.scale_samples[-30:])
        m_new = complex(np.median(recent.real), np.median(recent.imag))
        size = min(max(abs(m_new), 1 - SCALE_MAX_CORRECTION), 1 + SCALE_MAX_CORRECTION)
        angle = min(max(math.degrees(np.angle(m_new)), -SCALE_MAX_ROTATION_DEG), SCALE_MAX_ROTATION_DEG)
        m_new = size * complex(math.cos(math.radians(angle)), math.sin(math.radians(angle)))
        if abs(m_new / self.scale - 1) < 0.005:
            return
        g0 = self.poses[0]["G"]
        for p in self.poses:                                    # garde la cohérence entre images (voir ci-dessus)
            p["t"] += (m_new - self.scale) / m_new * (p["G"] - g0)
        self.scale = m_new
        for tree in self.trees:
            self._refresh(tree)

    def _refresh(self, tree: dict) -> None:
        obs = tree["_obs"]
        pos = np.array([self.poses[k]["G"] + self.poses[k]["t"] + self.poses[k]["a"] * self.scale * z
                        for k, z, _ in obs])
        w = np.array([o[2] for o in obs])
        tree["_p"] = complex((pos * w).sum() / w.sum())
        tree["spreadM"] = round(float(np.abs(pos - tree["_p"]).max()), 2)
        self._set_lonlat(tree, tree["_p"])

    # ---- fusion
    def merge(self, found: list[dict]) -> int:
        """Ajoute les arbres d'une image (après align) ; renvoie le nombre de nouveaux arbres.

        1. appariement un-pour-un avec les arbres connus à moins de MERGE_FRACTION x espacement (2,5 m au plus) ;
        2. une détection restée seule rejoint un arbre connu non revu sur cette image à moins de
           DUPLICATE_FRACTION x espacement : deux arbres aussi proches auraient été détectés tous deux sur la photo.
        Chaque détection reçoit l'identifiant de son arbre (clé "id").
        """
        if not found:
            return 0
        pts = self._to_z(found)
        pend = self._pending
        if pend is None or len(pend["z"]) != len(found):        # merge appelé sans align : image prise telle quelle
            g = pts.mean()
            pend = {"G": g, "t": 0j, "a": 1 + 0j, "ok": True, "z": (pts - g) / self.scale, "extent": None}
        self._pending = None
        frame_no = len(self.poses)
        self.poses.append({k: pend[k] for k in ("G", "t", "a", "ok", "extent")})
        full = np.array([not f.get("partial") for f in found])
        if full.sum() >= 10:                                   # espacement mesuré sur une seule image : sans doublon
            d_in = np.abs(pts[full][:, None] - pts[full][None, :])
            np.fill_diagonal(d_in, np.inf)
            self.spacings.append(float(np.median(d_in.min(axis=1))))
            self.spacings = self.spacings[-50:]
        spacing = self.spacing_m()
        known = self._known()
        d = np.abs(pts[:, None] - known[None, :]) if len(known) else np.zeros((len(pts), 0))
        pairs = _pairs_one_to_one(d, min(MERGE_DISTANCE_M, MERGE_FRACTION * spacing))
        rows_free = np.ones(len(found), bool)
        cols_free = np.ones(len(known), bool)
        for i, j, _ in pairs:
            rows_free[i] = False; cols_free[j] = False
        pairs += _pairs_one_to_one(d, DUPLICATE_FRACTION * spacing, rows_free, cols_free)
        matched = {i: j for i, j, _ in pairs}
        new = 0
        for i, f in enumerate(found):
            obs = (frame_no, complex(pend["z"][i]), 1.0 if full[i] else PARTIAL_WEIGHT)
            if i not in matched:
                tree = {k: v for k, v in f.items() if k not in ("id", "partial")}
                self.next_id += 1
                tree.update(id=f"D{self.next_id:05d}", views=1, partial=not full[i], spreadM=0.0,
                            _obs=[obs], _p=complex(pts[i]))
                self.trees.append(tree)
                f["id"] = tree["id"]
                new += 1
                continue
            best = self.trees[matched[i]]
            best["_obs"].append(obs)
            best["views"] = len({o[0] for o in best["_obs"]})
            self._refresh(best)
            if (best["partial"] and full[i]) or (best["partial"] == (not full[i]) and f["score"] > best["score"]):
                for key in ("areaM2", "radiusM", "greenness", "score"):    # mesures de la vue la plus sûre
                    if key in f:
                        best[key] = f[key]
                best["partial"] = best["partial"] and not full[i]
            f["id"] = best["id"]
        self._count_coverage(self.poses[-1])
        self._consolidate(float(np.abs(pend["z"]).max()) * abs(self.scale) + 10.0 if len(found) else None)
        self._update_scale()
        return new

    def _count_coverage(self, pose: dict) -> None:
        """Compte, pour chaque arbre, les images dont l'intérieur (à COVER_MARGIN_M du bord) contenait sa position."""
        if pose["extent"] is None or not self.trees:
            return
        half_w, half_h, yaw = pose["extent"]
        p = self._known()
        near = np.abs(p - pose["G"]) < 1.5 * abs(self.scale) * math.hypot(half_w, half_h) + abs(pose["t"])
        cam = np.full(len(p), np.inf, complex)
        cam[near] = (p[near] - pose["G"] - pose["t"]) / (pose["a"] * self.scale) * complex(math.cos(math.radians(yaw)),
                                                                                          math.sin(math.radians(yaw)))
        inside = (np.abs(cam.real) < half_w - COVER_MARGIN_M) & (np.abs(cam.imag) < half_h - COVER_MARGIN_M)
        for k in np.nonzero(inside)[0]:
            self.trees[k]["_cover"] = self.trees[k].get("_cover", 0) + 1

    def _consolidate(self, reach: float | None = None) -> None:
        """Fusionne les paires d'arbres proches (moins de CONSOLIDATE_FRACTION x espacement) que les photos voient
        rarement séparés : détectés ensemble sur moins de la moitié des images qui ont vu l'un ou l'autre. C'est le
        même arbre, vu tantôt d'un bloc, tantôt en deux boîtes, ou placé deux fois après un recalage imparfait."""
        if len(self.trees) < 2:
            return
        p = self._known()
        near = np.nonzero(np.abs(p - self.poses[-1]["G"]) < reach)[0] if reach else np.arange(len(p))
        q = p[near]
        d = np.abs(q[:, None] - q[None, :])
        np.fill_diagonal(d, np.inf)
        i_s, j_s = np.nonzero(np.triu(d < CONSOLIDATE_FRACTION * self.spacing_m()))
        d = {(int(near[i]), int(near[j])): d[i, j] for i, j in zip(i_s, j_s)}
        gone: set[int] = set()
        for i, j in sorted(d, key=d.get):
            if i in gone or j in gone:
                continue
            fa = {o[0] for o in self.trees[i]["_obs"]}
            fb = {o[0] for o in self.trees[j]["_obs"]}
            if len(fa & fb) * 2 >= len(fa | fb):
                continue
            keep, drop = (i, j) if len(fa) >= len(fb) else (j, i)
            a, b = self.trees[keep], self.trees[drop]
            a["_obs"] += [o for o in b["_obs"] if o[0] not in {x[0] for x in a["_obs"]}]
            a["views"] = len({o[0] for o in a["_obs"]})
            a["_cover"] = max(a.get("_cover", 0), b.get("_cover", 0))
            if a["partial"] and not b["partial"]:
                for key in ("areaM2", "radiusM", "greenness", "score"):
                    a[key] = b[key]
                a["partial"] = False
            self._refresh(a)
            self.alias[b["id"]] = a["id"]
            gone.add(drop)
        if gone:
            self.trees = [t for k, t in enumerate(self.trees) if k not in gone]

    def resolve(self, tree_id: str) -> str:
        while tree_id in self.alias:
            tree_id = self.alias[tree_id]
        return tree_id

    @staticmethod
    def confirmed(t: dict) -> bool:
        """Arbre confirmé : détecté sur au moins un tiers des photos qui le couvraient (sinon fausse détection
        probable, par exemple une seconde boîte sur un arbre déjà compté)."""
        return t.get("_cover", 0) < 3 or t["views"] * 3 >= t["_cover"]

    def place(self, ring: list[list[float]]) -> list[list[float]]:
        """Applique la correction de la dernière image (recalage et échelle du vol) à un contour [[lon, lat], ...]."""
        pose = self.poses[-1]
        z = self._to_z([{"lon": lo, "lat": la} for lo, la in ring]) - pose["G"]
        out = []
        for p in pose["G"] + pose["t"] + pose["a"] * self.scale * z:
            t: dict = {}
            self._set_lonlat(t, p)
            out.append([t["lon"], t["lat"]])
        return out

    def public_trees(self) -> list[dict]:
        """Arbres confirmés, sans les champs internes."""
        return [_public(t) for t in self.trees if self.confirmed(t)]


_sessions: dict[str, FlightSession] = {}
_sessions_lock = threading.Lock()


def new_session() -> FlightSession:
    with _sessions_lock:
        now = time.time()
        for k in [k for k, s in _sessions.items() if now - s.updated > SESSION_TTL_S]:
            del _sessions[k]
        if len(_sessions) >= MAX_SESSIONS:
            oldest = min(_sessions.values(), key=lambda s: s.updated)
            if now - oldest.updated < SESSION_ACTIVE_S:
                raise WorkerError(429, "TOO_MANY_FLIGHTS",
                                  "Trop de vols en cours : réessayez dans quelques minutes.")
            del _sessions[oldest.id]
        s = FlightSession(uuid.uuid4().hex)
        _sessions[s.id] = s
        return s


def get_session(session_id: str) -> FlightSession:
    s = _sessions.get(session_id)
    if s is None:
        raise WorkerError(404, "FLIGHT_NOT_FOUND", "Vol inconnu ou expiré : démarrez un nouveau vol.")
    return s


def assign_flight_states(trees: list[dict]) -> dict:
    """États des arbres d'un vol. Une couronne vue seulement coupée par le bord d'une photo a une surface fausse :
    état inconnu, et elle n'entre pas dans les médianes de comparaison."""
    whole = [t for t in trees if not t.get("partial")]
    ref = tree_state.assign_states(whole)
    for t in trees:
        if t.get("partial"):
            t["state"], t["reasons"] = "UNKNOWN", ["Couronne coupée par le bord de la photo."]
            t["areaRatio"], t["greennessZ"] = None, None
    return ref


# --------------------------------------------------------------------------- traitement d'une image
def process_frame(model: yolo_crowns.YoloModel | None, frame: Frame, session: FlightSession | None,
                  v2=None) -> dict:
    """Détecte les couronnes d'une image ; le détecteur drone v4 (ou v2, même module) est utilisé quand il est chargé."""
    if model is None and v2 is None:
        raise WorkerError(503, "MODEL_UNAVAILABLE", "Le modèle YOLO n'est pas chargé.")
    t0 = time.perf_counter()
    rgb, scale = frame.rgb, 1.0
    warning = None
    gsd_model = None                                    # taille d'un pixel de l'image analysée
    if frame.gsd_m:
        ratio = frame.gsd_m / TARGET_GSD_M
        if not 0.25 <= ratio <= 4:
            raise WorkerError(422, "INCOMPATIBLE_RESOLUTION",
                              f"Résolution {frame.gsd_m * 100:.1f} cm/px : trop loin des 1,7 cm/px du modèle.")
        if abs(ratio - 1) > 0.05:
            scale = ratio
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
            gsd_model = TARGET_GSD_M
        else:                                           # image gardée telle quelle : ses pixels, son échelle
            gsd_model = frame.gsd_m
    else:
        warning = ("Résolution au sol inconnue : l'échelle de l'image est estimée automatiquement." if v2 is not None
                   else "Résolution au sol inconnue : l'image est analysée telle quelle. Le modèle attend environ "
                        "1,7 cm par pixel (drone à environ 60 m avec une caméra 20 Mpx).")
    if v2 is not None:
        det = drone_v4.detect_frame(v2.session, rgb, v2.threshold, scale=1.0 if frame.gsd_m else None,
                                    cfg=v2.scale_cfg, tta=v2.tta, merge=v2.merge, passes=v2.passes)
        crowns = drone_v4.to_crowns(det)
    else:
        crowns = detect_crowns(model, rgb)
    hs, ws = rgb.shape[:2]
    for c in crowns:
        x1, y1, x2, y2 = c["box"]
        c["partial"] = bool(x1 <= EDGE_PX or y1 <= EDGE_PX or x2 >= ws - EDGE_PX or y2 >= hs - EDGE_PX)
    tree_state.crown_metrics(rgb, crowns, gsd_model or 1.0)
    detect_ms = round((time.perf_counter() - t0) * 1000)

    h, w = frame.rgb.shape[:2]
    boxes = [{"box": [round(v / scale, 1) for v in c["box"]], "score": round(c["score"], 3), "partial": c["partial"]}
             for c in crowns]
    result = {"width": w, "height": h, "boxes": boxes, "count": len(boxes), "detectionMs": detect_ms,
              "gsdCm": round(frame.gsd_m * 100, 2) if frame.gsd_m else None, "warning": warning,
              "georeferenced": frame.pose is not None and frame.gsd_m is not None}

    if result["georeferenced"]:
        pose = frame.pose
        found = locate_crowns(crowns, scale, pose, frame.gsd_m, w, h)
        result["footprint"] = {"type": "Polygon", "coordinates": [geo.drone_footprint(pose, frame.gsd_m, w, h)]}
        result["pose"] = {"lat": pose.lat, "lon": pose.lon, "heightM": pose.height_m, "yawDeg": pose.yaw_deg}
        if session is not None:
            with session.lock:
                result.update(session_step(session, found, pose, frame.gsd_m, (w, h)))
        else:
            result["trees"] = found
    return result


def locate_gsd(pose: geo.DronePose, gsd_m: float) -> float:
    """Taille d'un pixel à la hauteur des couronnes (et non au sol)."""
    return gsd_m * max(pose.height_m - CROWN_HEIGHT_M, 0.5 * pose.height_m) / pose.height_m


def locate_crowns(crowns: list[dict], scale: float, pose: geo.DronePose, gsd_m: float, w: int, h: int) -> list[dict]:
    """Position au sol des couronnes, projetées à la hauteur CROWN_HEIGHT_M (voir plus haut)."""
    if not crowns:
        return []
    gsd_crown = locate_gsd(pose, gsd_m)
    cx = np.array([c["cx"] / scale for c in crowns])
    cy = np.array([c["cy"] / scale for c in crowns])
    lon, lat = geo.drone_px_to_lonlat(cx, cy, pose, gsd_crown, w, h)
    return [{"lat": round(float(la), 7), "lon": round(float(lo), 7), "areaM2": round(c["area_m2"], 2),
             "radiusM": round(math.sqrt(c["area_m2"] / math.pi), 2), "greenness": round(c["greenness"], 4),
             "score": round(c["score"], 3), "partial": bool(c.get("partial", False))}
            for c, lo, la in zip(crowns, lon, lat)]


def session_step(session: FlightSession, found: list[dict], pose: geo.DronePose, gsd_m: float,
                 frame_size: tuple[int, int]) -> dict:
    """Recalage, fusion et états pour une image d'un vol (appelé sous session.lock)."""
    w, h = frame_size
    gsd_crown = locate_gsd(pose, gsd_m)
    shift = session.align(found, (pose.lat, pose.lon), (w / 2 * gsd_crown, h / 2 * gsd_crown, pose.yaw_deg))
    out = {"alignmentM": None if shift is None else {"east": round(shift[0], 2), "north": round(shift[1], 2),
                                                      **(session.last_fit or {})}}
    out["newTrees"] = session.merge(found)
    if found:                                   # emprise corrigée comme les arbres de l'image
        out["footprint"] = {"type": "Polygon", "coordinates": [session.place(geo.drone_footprint(pose, gsd_m, w, h))]}
    session.frames += 1
    session.updated = time.time()
    trees = [t for t in session.trees if session.confirmed(t)]
    ref = assign_flight_states(trees)
    out["flight"] = {"id": session.id, "frames": session.frames, "trees": len(trees), "reference": ref,
                     "unconfirmed": len(session.trees) - len(trees), "spacingM": round(session.spacing_m(), 2)}
    out["trees"] = [_public(t) for t in trees]
    return out
