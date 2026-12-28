"""État visible de chaque olivier détecté, et emplacements vides de la plantation.

Ce sont des indices visuels, pas un diagnostic : aucun jeu de données public n'associe une image d'olivier à un état
sanitaire vérifié. Chaque arbre est comparé aux autres arbres de la même parcelle (même image, même date, même
lumière), ce qui évite des seuils absolus qui dépendraient du capteur.

  - VIGOROUS : couronne de taille et de verdure habituelles pour la parcelle ;
  - WATCH    : couronne nettement plus petite ou moins verte que la médiane ;
  - WEAK     : couronne très réduite ou très peu verte : arbre clairsemé, à inspecter en priorité ;
  - MISSING  : emplacement vide dans une rangée régulière : arbre absent, mort ou arraché (porté par un « gap »).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

MIN_TREES_FOR_STATE = 10
WATCH_AREA, WEAK_AREA = 0.75, 0.5        # fraction de la surface médiane de la parcelle
WATCH_Z, WEAK_Z = -1.5, -2.5             # écart robuste de verdure (en MAD normalisés)


def exg(rgb: np.ndarray) -> np.ndarray:
    """Excès de vert sur les coordonnées chromatiques : 2g - r - b, avec r + g + b = 1. Positif pour la végétation."""
    f = rgb.astype(np.float32)
    s = f.sum(axis=2) + 1e-6
    return (2 * f[..., 1] - f[..., 0] - f[..., 2]) / s


def vegetation_threshold(rgb: np.ndarray, mask: np.ndarray | None = None) -> float:
    """Seuil d'excès de vert séparant végétation et sol (Otsu sur les pixels de la parcelle), borné à [0,05 ; 0,15]."""
    values = exg(rgb)[mask] if mask is not None else exg(rgb).ravel()
    if values.size < 100:
        return 0.1
    lo, hi = np.percentile(values, [0.5, 99.5])
    scaled = np.clip((values - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)
    t, _ = cv2.threshold(scaled.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return float(np.clip(lo + t / 255 * (hi - lo), 0.05, 0.15))


def crown_metrics(rgb: np.ndarray, crowns: list[dict], gsd_m: float, veg_threshold: float | None = None,
                  max_radius_m: float = 3.5) -> list[dict]:
    """Ajoute à chaque couronne sa surface (m²) et sa verdure moyenne (ExG).

    Avec un seuil de végétation (imagerie satellite), la couronne est la zone de pixels verts reliée au centre de
    l'arbre, dans un rayon de `max_radius_m` ; la couronne est marquée `vegetation=False` si son centre n'est pas vert.
    Sans seuil (boîtes YOLO du drone), la couronne est l'ellipse inscrite dans la boîte ou le contour fourni.
    """
    index = exg(rgb)
    h, w = index.shape
    if veg_threshold is not None:
        r = max(int(round(max_radius_m / gsd_m)), 2)
        core_r = max(int(round(1.0 / gsd_m)), 1)
        disk = np.zeros((2 * r + 1, 2 * r + 1), np.uint8)
        cv2.circle(disk, (r, r), r, 1, -1)
        for c in crowns:
            cx, cy = min(max(int(c["cx"]), 0), w - 1), min(max(int(c["cy"]), 0), h - 1)   # boîte YOLO collée au bord
            x0, y0, x1, y1 = max(cx - r, 0), max(cy - r, 0), min(cx + r + 1, w), min(cy + r + 1, h)
            local = index[y0:y1, x0:x1]
            d = disk[y0 - cy + r: y1 - cy + r, x0 - cx + r: x1 - cx + r]
            veg = ((local > veg_threshold) & (d > 0)).astype(np.uint8)
            core = index[max(cy - core_r, 0): cy + core_r + 1, max(cx - core_r, 0): cx + core_r + 1]
            c["vegetation"] = bool(core.size and core.mean() > veg_threshold)
            _, labels = cv2.connectedComponents(veg)
            ly, lx = cy - y0, cx - x0
            lab = labels[ly, lx]
            if lab == 0:                                    # centre juste hors du vert : plus proche zone verte
                ys, xs = np.nonzero(labels)
                if len(xs):
                    j = np.argmin((xs - lx) ** 2 + (ys - ly) ** 2)
                    lab = labels[ys[j], xs[j]] if (xs[j] - lx) ** 2 + (ys[j] - ly) ** 2 <= core_r ** 2 else 0
            region = labels == lab if lab else np.zeros_like(veg, bool)
            c["area_m2"] = float(region.sum() * gsd_m ** 2)
            c["greenness"] = float(local[region].mean()) if region.any() else float(core.mean() if core.size else 0)
        return crowns
    for c in crowns:
        contour = np.asarray(c["contour"], np.float64)
        x0, y0 = np.floor(contour.min(0)).astype(int).clip(0)
        x1, y1 = np.ceil(contour.max(0)).astype(int) + 1
        x1, y1 = min(x1, w), min(y1, h)
        mask = np.zeros((max(y1 - y0, 1), max(x1 - x0, 1)), np.uint8)
        if len(contour) == 4:  # boîte YOLO : couronne assimilée à l'ellipse inscrite
            cx, cy = c["cx"] - x0, c["cy"] - y0
            ax = (contour[:, 0].max() - contour[:, 0].min()) / 2
            ay = (contour[:, 1].max() - contour[:, 1].min()) / 2
            cv2.ellipse(mask, (int(round(cx)), int(round(cy))), (max(int(ax), 1), max(int(ay), 1)), 0, 0, 360, 1, -1)
        else:
            cv2.fillPoly(mask, [np.round(contour - [x0, y0]).astype(np.int32)], 1)
        values = index[y0:y1, x0:x1][mask[: y1 - y0, : x1 - x0] > 0]
        c["area_m2"] = float(c["area_px"] * gsd_m ** 2)
        c["greenness"] = float(values.mean()) if values.size else 0.0
    return crowns


def assign_states(trees: list[dict]) -> dict:
    """Donne un état à chaque arbre (clés areaM2 et greenness) en le comparant aux autres arbres de la parcelle.

    Renvoie les références utilisées."""
    if len(trees) < MIN_TREES_FOR_STATE:
        for t in trees:
            t["state"], t["reasons"] = "UNKNOWN", ["Trop peu d'arbres dans la parcelle pour comparer."]
        return {"medianAreaM2": None, "medianGreenness": None}
    areas = np.array([t["areaM2"] for t in trees])
    green = np.array([t["greenness"] for t in trees])
    med_a, med_g = float(np.median(areas)), float(np.median(green))
    mad = float(np.median(np.abs(green - med_g))) * 1.4826 or 1e-6
    for t in trees:
        ratio = t["areaM2"] / med_a if med_a > 0 else 1.0
        z = (t["greenness"] - med_g) / mad
        reasons = []
        if ratio < WATCH_AREA:
            reasons.append(f"Couronne {round((1 - ratio) * 100)} % plus petite que la médiane de la parcelle.")
        if z < WATCH_Z:
            reasons.append("Couronne moins verte que la plupart des arbres de la parcelle.")
        weak = ratio < WEAK_AREA or z < WEAK_Z
        t["state"] = "WEAK" if weak else ("WATCH" if reasons else "VIGOROUS")
        t["reasons"] = reasons
        t["areaRatio"], t["greennessZ"] = round(ratio, 3), round(z, 2)
    return {"medianAreaM2": round(med_a, 2), "medianGreenness": round(med_g, 4)}


# --------------------------------------------------------------------------- emplacements vides
def _neighbours(xy: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Indices et distances des k plus proches voisins (force brute par blocs, suffisant pour quelques milliers d'arbres)."""
    idx = np.empty((len(xy), k), int)
    dist = np.empty((len(xy), k))
    for s in range(0, len(xy), 512):
        d = np.linalg.norm(xy[s:s + 512, None, :] - xy[None, :, :], axis=2)
        d[np.arange(d.shape[0]), np.arange(s, s + d.shape[0])] = np.inf
        part = np.argpartition(d, k, axis=1)[:, :k]
        dd = np.take_along_axis(d, part, 1)
        order = np.argsort(dd, axis=1)
        idx[s:s + 512] = np.take_along_axis(part, order, 1)
        dist[s:s + 512] = np.take_along_axis(dd, order, 1)
    return idx, dist


def lattice(xy: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Les deux vecteurs de la grille de plantation (m), estimés à partir des déplacements entre voisins proches."""
    if len(xy) < 20:
        return None
    idx, _ = _neighbours(xy, 4)
    vec = (xy[idx] - xy[:, None, :]).reshape(-1, 2)
    vec[vec[:, 1] < 0] *= -1                       # même demi-plan : v et -v comptent ensemble
    vec[(vec[:, 1] == 0) & (vec[:, 0] < 0)] *= -1
    angle = np.degrees(np.arctan2(vec[:, 1], vec[:, 0])) % 180
    hist, edges = np.histogram(angle, bins=36, range=(0, 180))
    smooth = hist + np.roll(hist, 1) + np.roll(hist, -1)
    first = int(np.argmax(smooth))
    away = np.abs(((np.arange(36) - first + 18) % 36) - 18) >= 5    # au moins 25° plus loin
    second = int(np.argmax(np.where(away, smooth, -1)))
    out = []
    for b in (first, second):
        centre = (edges[b] + edges[b + 1]) / 2
        diff = np.abs(((angle - centre + 90) % 180) - 90)
        sel = vec[diff <= 7.5]
        if len(sel) < 10:
            return None
        lengths = np.linalg.norm(sel, axis=1)
        short = sel[lengths <= np.percentile(lengths, 50) * 1.3]
        out.append(np.median(short, axis=0))
    return out[0], out[1]


def find_gaps(xy: np.ndarray, inside) -> tuple[list[np.ndarray], dict]:
    """Emplacements où la grille attend un arbre qui n'a pas été vu, entre deux arbres de la même rangée.

    `inside(point)` dit si un point (m) est dans la parcelle et couvert par l'image. Si la plantation n'est pas
    assez régulière, aucune lacune n'est signalée : la règle n'a de sens que pour un verger planté en lignes.
    """
    grid = lattice(xy)
    if grid is None:
        return [], {"regular": False}
    v1, v2 = grid

    def has_tree(points: np.ndarray, tol: float) -> np.ndarray:
        out = np.empty(len(points), bool)
        for s in range(0, len(points), 512):
            d = np.linalg.norm(points[s:s + 512, None, :] - xy[None, :, :], axis=2)
            out[s:s + 512] = d.min(axis=1) <= tol
        return out

    # régularité : part des arbres qui ont bien un voisin à +v1 et à +v2
    reg = np.mean([has_tree(xy + v, 0.3 * np.linalg.norm(v)).mean() for v in (v1, v2)])
    info = {"regular": bool(reg >= 0.6), "regularity": round(float(reg), 2),
            "rowSpacingM": round(float(max(np.linalg.norm(v1), np.linalg.norm(v2))), 2),
            "treeSpacingM": round(float(min(np.linalg.norm(v1), np.linalg.norm(v2))), 2)}
    if reg < 0.6:
        return [], info
    gaps: list[np.ndarray] = []
    for v in (v1, -v1, v2, -v2):
        tol = 0.35 * np.linalg.norm(v)
        expected = xy + v
        empty = ~has_tree(expected, tol)
        beyond = has_tree(xy + 2 * v, tol)       # lacune entourée : ce n'est pas le bout de la rangée
        for p in expected[empty & beyond]:
            if inside(p) and all(np.linalg.norm(p - g) > tol for g in gaps):
                gaps.append(p)
    return gaps, info


def to_local_m(lon: np.ndarray, lat: np.ndarray, lon0: float, lat0: float) -> np.ndarray:
    k = math.pi / 180 * 6378137.0
    return np.c_[(np.asarray(lon) - lon0) * k * math.cos(math.radians(lat0)), (np.asarray(lat) - lat0) * k]


def from_local_m(xy: np.ndarray, lon0: float, lat0: float) -> tuple[np.ndarray, np.ndarray]:
    k = math.pi / 180 * 6378137.0
    return lon0 + xy[:, 0] / (k * math.cos(math.radians(lat0))), lat0 + xy[:, 1] / k
