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


# Réglages des emplacements vides. Les règles de géométrie (grille locale, voisins sur la rangée et les rangées
# voisines, bord, GAP_CLEAR = demi-maille) sont fixées a priori ; les deux seuils d'image (GAP_WEAK_VETO,
# GAP_SOIL_MIN) sont choisis sur les blocs « val » d'OQDS (Pouilles, image WorldView-2 2021, sol nu vérifié par le
# NDVI) et mesurés sur les blocs « test » : scripts/validation_lacunes_oqds.py du projet Deep Learning.
GAP_CELL_M = 40.0          # grille locale : une estimation de la maille par case de 40 m...
GAP_RADIUS_M = 45.0        # ... à partir des arbres à moins de 45 m du centre de la case
GAP_MIN_TREES = 20
GAP_REGULARITY = 0.45      # part des arbres avec un voisin à +v1 et à +v2 (case jugée plantée en lignes)
GAP_SPACING_M = (2.5, 15.0)
GAP_EMPTY_TOL = 0.35       # aucun arbre à moins de 0,35 |v| du nœud attendu
GAP_SIDE_MIN = 1           # au moins un arbre sur les rangées voisines (p + w ou p - w)
GAP_RING_MIN = 0.375       # au moins 3 des 8 nœuds voisins occupés
GAP_EDGE_M = 0.0           # distance minimale au bord de la parcelle ou de l'image (en plus d'une demi-maille)
GAP_WEAK_VETO = 0.3        # une détection faible à moins de 0,3 fois la distance entre arbres : arbre peut-être là
GAP_SOIL_MIN = 0.7         # aspect du sol au nœud (0 = sombre comme une couronne, 1 = clair comme le sol)
GAP_CLEAR = 0.5            # aucun arbre détecté à moins d'une demi-distance entre arbres du nœud final : un arbre
                           # aussi proche appartient forcément à ce nœud (centre de couronne décalé), il n'est pas absent
# Variantes essayées sur « val » pour gagner du rappel et non retenues (désactivées) :
GAP_AXIAL_MIN = 0          # nœuds voisins directs (p +/- v1, p +/- v2) occupés, sur 4
GAP_SUPPORT_WEAK = False   # les détections faibles comptent comme arbres voisins (pas au nœud lui-même)


def _has_tree(xy: np.ndarray, points: np.ndarray, tol) -> np.ndarray:
    out = np.zeros(len(points), bool)
    if not len(xy) or not len(points):
        return out
    tol = np.broadcast_to(np.asarray(tol, float), (len(points),))
    for s in range(0, len(points), 512):
        d = np.linalg.norm(points[s:s + 512, None, :] - xy[None, :, :], axis=2)
        out[s:s + 512] = d.min(axis=1) <= tol[s:s + 512]
    return out


def _regularity(xy: np.ndarray, sub: np.ndarray, v1: np.ndarray, v2: np.ndarray) -> float:
    """Part des arbres de `sub` qui ont un voisin à +v1 et à +v2 (sur l'ensemble `xy`)."""
    return float(np.mean([_has_tree(xy, sub + v, 0.3 * np.linalg.norm(v)).mean() for v in (v1, v2)]))


def local_lattices(xy: np.ndarray, regularity_min: float | None = None) -> list[dict]:
    """Maille de plantation estimée case par case (cases de GAP_CELL_M) : un verger peut réunir plusieurs blocs
    d'orientations ou d'écartements différents. Chaque case porte ses deux vecteurs et sa régularité
    (case « régulière » au-dessus de `regularity_min`, GAP_REGULARITY par défaut)."""
    regularity_min = GAP_REGULARITY if regularity_min is None else regularity_min
    if len(xy) < GAP_MIN_TREES:
        return []
    lo = xy.min(axis=0)
    cell = np.floor((xy - lo) / GAP_CELL_M).astype(int)
    out = []
    for key in sorted(set(map(tuple, cell))):
        centre = lo + (np.array(key) + 0.5) * GAP_CELL_M
        near = np.linalg.norm(xy - centre, axis=1) <= GAP_RADIUS_M
        members = np.nonzero((cell == key).all(axis=1))[0]
        info = {"cell": key, "members": members, "regular": False, "regularity": 0.0}
        out.append(info)
        if near.sum() < GAP_MIN_TREES:
            continue
        grid = lattice(xy[near])
        if grid is None:
            continue
        v1, v2 = grid
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if not (GAP_SPACING_M[0] <= min(n1, n2) and max(n1, n2) <= GAP_SPACING_M[1]):
            continue
        reg = _regularity(xy, xy[near], v1, v2)
        info.update(v1=v1, v2=v2, regularity=reg, regular=reg >= regularity_min)
    return out


def find_gaps_scored(xy: np.ndarray, inside, weak_xy: np.ndarray | None = None, edge_distance=None,
                     look=None, regularity_min: float | None = None,
                     ring_min: float | None = None) -> tuple[list[dict], dict]:
    """Emplacements où la grille locale attend un arbre qui n'a pas été vu, avec un indice de confiance.

    Règles (toutes nécessaires) :
      - la case est plantée en lignes (régularité locale >= GAP_REGULARITY) ;
      - nœud attendu p = t + v sans arbre à GAP_EMPTY_TOL |v|, avec un arbre en t et en t + 2v (arbres des deux côtés
        sur la rangée) ;
      - au moins GAP_SIDE_MIN arbre sur les rangées voisines (p + w ou p - w, w l'autre vecteur) ;
      - au moins GAP_RING_MIN des 8 nœuds voisins occupés (exclut routes, cours et bords de bloc) ;
      - `inside(p)` (dans la parcelle et couvert par l'image), à plus d'une demi-maille + GAP_EDGE_M du bord
        (`edge_distance(p)`, en m) ;
      - aucun arbre détecté à moins de GAP_CLEAR fois la distance entre arbres du nœud final (après fusion des
        propositions : le nœud prédit hérite du décalage des centres de couronnes ; un arbre plus proche du nœud que la
        moitié de la maille ne peut être que l'arbre de ce nœud, décalé) ;
      - aucune détection faible à moins de GAP_WEAK_VETO fois la distance entre arbres ;
      - `look(p)` (aspect du sol, 0 à 1) >= GAP_SOIL_MIN.
    `regularity_min`, `ring_min` : remplacent GAP_REGULARITY et GAP_RING_MIN (candidats de la comparaison de dates).
    Confiance (0 à 1) : moyenne de l'aspect du sol et de l'éloignement de la détection faible la plus proche
    (1 au-delà de 0,8 fois la distance entre arbres). Sur les blocs « val » d'OQDS, ce sont les deux indices liés au
    sol nu (NDVI) ; la part de voisins occupés et la régularité ne l'étaient pas et restent de simples règles.
    """
    weak_xy = np.zeros((0, 2)) if weak_xy is None else np.asarray(weak_xy, float).reshape(-1, 2)
    support = np.vstack([xy, weak_xy]) if GAP_SUPPORT_WEAK and len(weak_xy) else xy
    ring_min = GAP_RING_MIN if ring_min is None else ring_min
    cells = local_lattices(xy, regularity_min)
    regular = [c for c in cells if c["regular"]]
    n_reg = sum(len(c["members"]) for c in regular)
    info = {"regular": bool(regular), "regularity": round(n_reg / len(xy), 2) if len(xy) else 0.0,
            "regularCells": len(regular), "cells": len(cells)}
    if regular:
        best = max(regular, key=lambda c: len(c["members"]))
        n1, n2 = np.linalg.norm(best["v1"]), np.linalg.norm(best["v2"])
        info.update(rowSpacingM=round(float(max(n1, n2)), 2), treeSpacingM=round(float(min(n1, n2)), 2))
    cands: list[tuple[np.ndarray, dict]] = []
    for c in regular:
        t = xy[c["members"]]
        v1, v2 = c["v1"], c["v2"]
        for v, w in ((v1, v2), (-v1, v2), (v2, v1), (-v2, v1)):
            tol = GAP_EMPTY_TOL * np.linalg.norm(v)
            p = t + v
            ok = ~_has_tree(xy, p, tol) & _has_tree(support, t + 2 * v, tol)
            if not ok.any():
                continue
            p = p[ok]
            wt = 0.3 * np.linalg.norm(w)
            side = _has_tree(support, p + w, wt).astype(int) + _has_tree(support, p - w, wt)
            p = p[side >= GAP_SIDE_MIN]
            cands.extend((q, c) for q in p)
    gaps: list[dict] = []
    for q, c in cands:                         # un même nœud est proposé par l'arbre de chaque côté : fusion
        r = 0.5 * min(np.linalg.norm(c["v1"]), np.linalg.norm(c["v2"]))
        for g in gaps:
            if np.linalg.norm(g["_sum"] / g["_n"] - q) <= r:
                g["_sum"] += q
                g["_n"] += 1
                break
        else:
            gaps.append({"_sum": q.astype(float).copy(), "_n": 1, "_cell": c})
    out = []
    for g in gaps:
        p, c = g["_sum"] / g["_n"], g["_cell"]
        v1, v2 = c["v1"], c["v2"]
        if not inside(p):
            continue
        half = 0.5 * max(np.linalg.norm(v1), np.linalg.norm(v2))
        edge = float(edge_distance(p)) if edge_distance is not None else None
        if edge is not None and edge < half + GAP_EDGE_M:
            continue
        spacing = min(np.linalg.norm(v1), np.linalg.norm(v2))
        tree_d = float(np.linalg.norm(xy - p, axis=1).min()) if len(xy) else None
        if tree_d is not None and tree_d < GAP_CLEAR * spacing:
            continue
        weak_d = float(np.linalg.norm(weak_xy - p, axis=1).min()) if len(weak_xy) else None
        if weak_d is not None and weak_d < GAP_WEAK_VETO * spacing:
            continue
        ring = np.array([p + a * v1 + b * v2 for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b])
        tol = 0.35 * min(np.linalg.norm(v1), np.linalg.norm(v2))
        occupied = _has_tree(support, ring, tol)
        ring_frac = float(occupied.mean())
        if ring_frac < ring_min:
            continue
        axial = int(occupied[[1, 3, 4, 6]].sum())            # (a, b) = (-1, 0), (0, -1), (0, 1), (1, 0)
        if axial < GAP_AXIAL_MIN:
            continue
        soil = float(look(p)) if look is not None else None
        if soil is not None and soil < GAP_SOIL_MIN:
            continue
        far = 1.0 if weak_d is None else min(weak_d / (0.8 * spacing), 1.0)
        parts = [far] + ([soil] if soil is not None else [])
        out.append({"xy": p, "confidence": round(float(np.mean(parts)), 2), "ring": round(ring_frac, 2),
                    "regularity": round(c["regularity"], 2), "soil": None if soil is None else round(soil, 2),
                    "support": g["_n"], "axial": axial, "edgeM": None if edge is None else round(edge - half, 1),
                    "weakM": None if weak_d is None else round(weak_d, 1),
                    "treeM": None if tree_d is None else round(tree_d, 1), "spacingM": round(float(spacing), 2)})
    return out, info


def find_gaps(xy: np.ndarray, inside, **kwargs) -> tuple[list[np.ndarray], dict]:
    """Positions (m) des emplacements vides, sans les indices (voir find_gaps_scored)."""
    found, info = find_gaps_scored(xy, inside, **kwargs)
    return [f["xy"] for f in found], info


class ZoneMask:
    """Masque de la zone analysée (parcelle et image disponible) vu en mètres locaux, via `to_px(p) -> (col, ligne)`."""

    def __init__(self, mask: np.ndarray, gsd_m: float, to_px):
        self.mask = np.asarray(mask, bool)
        self.gsd = gsd_m
        self.to_px = to_px
        self._dist = None

    def _px(self, p) -> tuple[int, int] | None:
        c, r = self.to_px(p)
        ic, ir = int(math.floor(c)), int(math.floor(r))
        h, w = self.mask.shape
        return (ic, ir) if 0 <= ir < h and 0 <= ic < w else None

    def contains(self, p) -> bool:
        q = self._px(p)
        return q is not None and bool(self.mask[q[1], q[0]])

    def edge_distance(self, p) -> float:
        """Distance (m) au bord de la zone ; 0 hors de la zone."""
        if self._dist is None:
            padded = np.pad(self.mask.astype(np.uint8), 1)              # le bord de l'image est aussi un bord
            self._dist = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[1:-1, 1:-1]
        q = self._px(p)
        return 0.0 if q is None else float(self._dist[q[1], q[0]]) * self.gsd


def soil_likeness_sampler(rgb: np.ndarray, mask: np.ndarray, to_px, gsd_m: float = 0.5, radius_m: float = 1.25,
                          window_m: float = 20.0):
    """Aspect du sol au point p (0 à 1) : luminosité moyenne d'un disque de `radius_m` placée entre le 10e centile
    (couronnes, sombres) et le 75e centile (sol, clair) des pixels de la zone dans une fenêtre de `window_m`.
    Proche de 0 : le point est aussi sombre qu'une couronne (arbre probablement manqué par le détecteur)."""
    gray = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2GRAY).astype(np.float32)
    mask = np.asarray(mask, bool)
    h, w = gray.shape
    r = max(int(round(radius_m / gsd_m)), 1)
    half = max(int(round(window_m / 2 / gsd_m)), r + 1)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disk = (xx ** 2 + yy ** 2) <= r * r

    def look(p) -> float:
        c, rr = to_px(p)
        ic, ir = int(round(c)), int(round(rr))
        if not (r <= ir < h - r and r <= ic < w - r):
            return 0.5
        y0, y1, x0, x1 = max(ir - half, 0), min(ir + half + 1, h), max(ic - half, 0), min(ic + half + 1, w)
        ref = gray[y0:y1, x0:x1][mask[y0:y1, x0:x1]]
        if ref.size < 50:
            return 0.5
        lo, hi = np.percentile(ref, [10, 75])
        val = float(gray[ir - r:ir + r + 1, ic - r:ic + r + 1][disk].mean())
        return float(np.clip((val - lo) / max(hi - lo, 1.0), 0.0, 1.0))

    return look


def to_local_m(lon: np.ndarray, lat: np.ndarray, lon0: float, lat0: float) -> np.ndarray:
    k = math.pi / 180 * 6378137.0
    return np.c_[(np.asarray(lon) - lon0) * k * math.cos(math.radians(lat0)), (np.asarray(lat) - lat0) * k]


def from_local_m(xy: np.ndarray, lon0: float, lat0: float) -> tuple[np.ndarray, np.ndarray]:
    k = math.pi / 180 * 6378137.0
    return lon0 + xy[:, 0] / (k * math.cos(math.radians(lat0))), lat0 + xy[:, 1] / k
