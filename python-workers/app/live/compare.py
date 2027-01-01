"""Comparaison de deux dates sur une parcelle dessinée : arbres disparus entre deux images satellite.

Les deux images viennent des archives World Imagery Wayback (module wayback). Étapes :
  1. détection des couronnes sur chaque image (YOLO satellite s'il est chargé, sinon OpenCV, comme parcel.py) ;
  2. recalage : Esri annonce une précision de ±5 m par image, deux dates peuvent donc être décalées de plusieurs
     mètres. Le décalage est estimé par corrélation de phase sur l'image entière (routes, bâtiments, limites de
     champ), puis précisé par appariement des arbres. Comme un verger est une grille répétitive, l'appariement seul
     peut se tromper d'une rangée : on retient le pic de votes le plus proche de la corrélation d'image ;
  3. un arbre de l'image ancienne est « disparu » s'il n'a, dans l'image récente et après recalage, ni détection
     (même faible) à moins de MATCH_M, ni tache sombre de couronne à sa place (contraste local comparé à celui des
     arbres de la même image). S'il reste un doute (détection faible seule, ou tache pâle), il est « à vérifier ».
     Les arbres proches d'un bord non couvert et les tuiles identiques aux deux dates sont ignorés.
     Avec le Siamese Esri chargé (et YOLO), c'est lui qui juge les arbres anciens non retrouvés (voir ESRI_DECISION).

Flux d'événements (une ligne JSON par événement) :
  start     : emprise, versions comparées, résolution ;
  imagery   : une image récupérée (role = before | after), date de prise de vue, couverture ;
  trees     : nombre de couronnes détectées sur une image ;
  alignment : décalage estimé entre les deux images (m vers l'est et le nord) et sa fiabilité ;
  done      : arbres disparus, arbres à vérifier, résumé et durées ;
  error     : code et message, si l'analyse s'arrête.
"""
from __future__ import annotations

import json
import logging
import math
import time
from typing import AsyncIterator

import cv2
import numpy as np
import shapely
from starlette.concurrency import run_in_threadpool

from .. import config
from ..common.api_response import WorkerError
from ..change_detection import siamese as siamese_v2
from ..change_detection.siamese import SiameseModel
from . import geo, parcel, sat_yolo, tree_state, wayback

MARGIN_M = 30            # marge de contexte autour de la parcelle (recalage et arbres proches du bord)
EDGE_M = 5.0             # arbres à moins de 5 m d'un bord d'image non couvert : ignorés
MAX_SHIFT_M = 15.0       # deux images à ±5 m chacune, plus la marge d'une orthorectification différente
MATCH_M = 2.5            # un arbre est retrouvé si une détection récente est à moins de 2,5 m (après recalage)
CROWN_R_M = 1.0          # disque mesuré au centre de la couronne
SOIL_WINDOW_M = 20.0     # voisinage où l'on mesure le niveau du sol autour d'un arbre
ABSENT_CONTRAST = 0.35   # point plus proche du sol que d'un arbre typique de l'image (< 35 %) : couronne absente
PRESENT_CONTRAST = 0.7   # >= 70 % : couronne bien visible, l'arbre est là même sans détection
PRESENT_BEFORE = 0.5     # à la date ancienne, l'arbre (déjà détecté par YOLO) doit être au moins à mi-chemin du sol
WEAK_VETO_CONF = 0.10    # détection YOLO faible qui suffit à douter d'une absence (sous 0,10 : bruit sur sol nu)
ASSERT_WITH_OPENCV = False   # sans le modèle YOLO, aucune absence n'est affirmée (voir plus bas)
MIN_PRESENT_NEIGHBOURS = 2   # un disparu doit avoir au moins 2 voisins encore présents (arbre manquant dans un verger)
AMBIGUOUS_VOTES = 0.85   # second pic de recalage à plus de 85 % du premier : recalage ambigu
# Décision par le Siamese CNN v2 : désactivée. Mesurée (scripts validation_comparaison_*oqds.py du projet DL) :
#   - sur les images WorldView-2 d'OQDS (domaine d'entraînement), Test : disparus vrais 16 -> 82, sur des arbres
#     toujours là 218 -> 77 ; le modèle n'a d'intérêt que là ;
#   - sur les tuiles Esri Wayback (le cas réel de cette route), aux Pouilles avec la vérité OQDS comme à Meknès sur 20
#     arbres effacés : probabilité médiane < 0,01 pour les arbres disparus, aucun retrouvé (les règles en trouvent à
#     Meknès). Autre rendu radiométrique (images plus sombres et moins contrastées) : le modèle ne transfère pas.
# Le code reste pour une imagerie du domaine d'OQDS ; SIAMESE_DECISION = True l'active (Siamese chargé + YOLO).
SIAMESE_DECISION = False
CANDIDATE_CONF = 0.05    # candidats : arbres anciens retenus et détections faibles jusqu'à ce score (Validation OQDS)
SIAMESE_VERIFY = 0.5063  # probabilité entre ce seuil (bas de la bande G3 du modèle) et le seuil du modèle : à vérifier
# Siamese Esri (models/siamese_esri.json) : même architecture, entraîné sur OQDS train seulement avec une augmentation
# qui simule le rendu des tuiles Esri (assombrissement, contraste, couleur par date, flou, JPEG) et une normalisation
# par patch (scripts train_siamese_robuste.py et siamese_robuste_wayback.py du projet DL). C'est lui que la route
# passe : il décide par défaut. Mesuré sur les tuiles Wayback 26/10/2018 -> 07/08/2021 aux Pouilles, vérité OQDS
# recalée (réglage sur les blocs val, blocs test lus une fois) :
#   - modèle seul aux arbres OQDS, Test : 49 arrachés reconnus sur 141, 46 alertes sur 2 870 arbres présents
#     (Siamese v2 : 0 et 0, probabilités écrasées) ; sur les images d'OQDS il reste en dessous du v2 (PR-AUC Test
#     0,33 contre 0,49), qui garde l'analyse de changement ;
#   - chaîne complète, Test : 3 disparus vrais et 2 faux, 3 alertes en tout sur des arbres présents (règles : 1 et 2,
#     18 alertes, 142 « à vérifier » sans vérité contre 30). Le goulot reste la détection : 15 des 141 arrachés
#     seulement sont vus par YOLO à la date ancienne.
# Candidats : les arbres retenus par YOLO seulement (détections faibles : plus de disparus vrais en Validation, mais
# trois fois plus de disparus invérifiables). Seuils : ceux de la carte (seuil, bas de la bande G3).
ESRI_DECISION = True
ESRI_CANDIDATE_CONF = 1.0
# Combinaison (models/disparition_esri.json) : la probabilité du Siamese Esri est combinée, par une régression
# logistique à deux variables, au pic de corrélation locale entre les deux dates autour de l'arbre (gris passe-haut,
# fenêtre de 20 m, recherche à ±2,5 m : un recalage fin par arbre ; pic bas = le voisinage a changé). Projet DL,
# scripts/disparition_v2.py, réglage sur les blocs Wayback val, test lu une fois : à 35 alertes sur 2 870 arbres
# présents, 60 arrachés reconnus sur 141 contre 43 pour le Siamese seul (PR-AUC 0,50 contre 0,40) ; au seuil figé
# sur val, 83 sur 141 pour 74 alertes (Siamese seul à son seuil : 42 pour 35). Sans le fichier : Siamese seul.
# Chaîne complète, test : 4 arrachés disparus et 3 + 1 présents signalés (avant : 3 et 2 + 1) ; le gain reste petit
# tant que YOLO ne retient à la date ancienne que 15 des 141 arrachés (candidats).
COMBINE_CARD = "disparition_esri.json"
# Réseau de changement v4 (models/disparition_v4.json + disparition_v4.onnx) : ResNet-18 tronqué (ImageNet) appliqué
# aux deux dates (patch de 40 m à 0,5 m), entraîné sur des paires Wayback des blocs OQDS train (arrachés réels et
# suppressions de couronne simulées). Sa probabilité s'ajoute à la combinaison : régression logistique sur
# logit(réseau v4), logit(Siamese Esri) et log(1 - pic). Projet DL, scripts/disparition_v4_*.py, réglage sur les blocs
# Wayback val ; test neuf (49 blocs hors de l'emprise OQDS, lectures d'images par IA, pas une vérité terrain) lu une
# fois : 69 disparus visibles reconnus sur 116 pour 23 alertes sur 1 649 arbres présents (combinaison v2 : 62 pour
# 39) ; à alertes égales, 79 contre 62 (écart bootstrap par bloc +7 à +24 points). Chaîne complète sur val : 18
# arrachés signalés contre 17, mais 15 arbres présents signalés contre 7 (petits nombres). Objectif de 90 % des
# disparus visibles non atteint : il faudrait 16 % d'alertes. Sans les fichiers : combinaison v2.
# ESRI_CANDIDATE_CONF abaissé à 0,03 (chaîne val, v4) : 25 arrachés signalés au lieu de 18 mais 470 signalés sans
# vérité au lieu de 183 : laissé à 1,0.
V4_CARD = "disparition_v4.json"
_v4_cache: dict = {}
# Candidats de la grille de plantation (avec le Siamese Esri seulement) : nœuds vides de la grille portée par les arbres
# des deux dates (date ancienne + date récente ramenée par le recalage) où l'image ancienne montre une couronne
# (crown_presence >= GRID_PRESENCE_MIN, point recentré sur le plus sombre à moins de GRID_SNAP_M). Un arbre manqué
# par YOLO à la date ancienne puis disparu tombe dans ces trous. La décision reste celle du Siamese + corrélation.
# Projet DL, scripts/disparition_v3_candidats.py, blocs Wayback val seulement (les blocs test ont déjà servi) :
# arrachés signalés 11 -> 17 sur 123, arbres présents signalés 7 -> 7, signalés sans arbre OQDS à 2,5 m 143 -> 156 ;
# le gain vient surtout d'un verger. Meknès MEK-1 : 4 disparus avant et après, 31 arbres examinés de plus.
GRID_CANDIDATES = True
GRID_PRESENCE_MIN = 0.5
GRID_REGULARITY = 0.30   # grille moins exigeante que celle des emplacements vides (0,45 / 0,375) : réglée sur val
GRID_RING_MIN = 0.25
GRID_SNAP_M = 1.0
_combine_cache: dict = {}

log = logging.getLogger("olivesmart.live")


# --------------------------------------------------------------------------- détection sur une mosaïque
def detect_all(rgb: np.ndarray, mask: np.ndarray, gsd: float, model: sat_yolo.SatYolo | None,
               weak_min: float = 0.10) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Couronnes de la zone `mask` : (positions px des arbres retenus, leurs scores, positions px des détections
    faibles, leurs scores).

    Même découpage en blocs que parcel.py. Faible : score YOLO entre `weak_min` et le seuil du modèle, ou tache
    sombre non verte pour OpenCV."""
    detector, _ = parcel.detector_for(model)
    veg_thr = tree_state.vegetation_threshold(rgb, mask)
    H, W = mask.shape
    step = parcel.BLOCK_TILES * geo.TILE_SIZE
    strong, scores, weak, weak_scores = [], [], [], []
    for r in range(0, H, step):
        for c in range(0, W, step):
            if not mask[r:r + step, c:c + step].any():
                continue
            r0, c0 = max(r - parcel.PAD_PX, 0), max(c - parcel.PAD_PX, 0)
            r1, c1 = min(r + step + parcel.PAD_PX, H), min(c + step + parcel.PAD_PX, W)
            window = rgb[r0:r1, c0:c1]
            crowns = tree_state.crown_metrics(window, detector(window, gsd), gsd,
                                              veg_threshold=veg_thr if model is None else None)
            for cr in crowns:
                gx, gy = cr["cx"] + c0, cr["cy"] + r0
                if not (r <= gy < r + step and c <= gx < c + step):
                    continue
                iy, ix = min(int(gy), H - 1), min(int(gx), W - 1)
                if not mask[iy, ix]:
                    continue
                ok = cr["score"] >= model.threshold if model is not None else cr["vegetation"]
                if ok:
                    strong.append((gx, gy))
                    scores.append(float(cr["score"]))
                elif model is None or cr["score"] >= weak_min:
                    weak.append((gx, gy))
                    weak_scores.append(float(cr["score"]))
    as_xy = lambda p: np.array(p, float).reshape(-1, 2)  # noqa: E731
    return as_xy(strong), np.array(scores, float), as_xy(weak), np.array(weak_scores, float)


# --------------------------------------------------------------------------- recalage
def _highpass(rgb: np.ndarray, valid: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hp = gray - cv2.GaussianBlur(gray, (0, 0), 8)
    hp /= hp[valid].std() + 1e-6 if valid.any() else 1.0
    return np.where(valid, hp, 0).astype(np.float32)


def _nearest(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pour chaque point de a : distance au plus proche point de b et son indice (force brute par paquets)."""
    if not len(b):
        return np.full(len(a), np.inf), np.zeros(len(a), int)
    dist, idx = np.empty(len(a)), np.empty(len(a), int)
    for s in range(0, len(a), 512):
        d = np.linalg.norm(a[s:s + 512, None, :] - b[None, :, :], axis=2)
        idx[s:s + 512] = d.argmin(1)
        dist[s:s + 512] = d[np.arange(d.shape[0]), idx[s:s + 512]]
    return dist, idx


def estimate_shift(rgb_a: np.ndarray, rgb_b: np.ndarray, valid: np.ndarray, pts_a: np.ndarray, pts_b: np.ndarray,
                   gsd: float) -> dict:
    """Décalage (px) à ajouter à une position de l'image a pour la retrouver dans l'image b."""
    max_px, tol = MAX_SHIFT_M / gsd, MATCH_M / gsd
    out = {"dx": 0.0, "dy": 0.0, "method": "none", "imageCorrelation": None, "matchedTrees": 0,
           "matchRate": 0.0, "ambiguous": True}

    # 1. corrélation de phase sur l'image filtrée (détails fins, insensible à l'éclairage d'ensemble)
    phase = None
    if valid.sum() > 64 * 64:
        win = cv2.createHanningWindow(valid.shape[::-1], cv2.CV_32F)
        (pdx, pdy), resp = cv2.phaseCorrelate(_highpass(rgb_a, valid), _highpass(rgb_b, valid), win)
        out["imageCorrelation"] = round(float(resp), 3)
        if math.hypot(pdx, pdy) <= max_px and resp > 0.02:
            phase = np.array([pdx, pdy])

    # 2. votes des paires d'arbres : histogramme des déplacements, lissé à la tolérance d'appariement
    if len(pts_a) >= 10 and len(pts_b) >= 10:
        R = int(math.ceil(max_px + tol))
        hist = np.zeros((2 * R + 1, 2 * R + 1), np.float32)
        for s in range(0, len(pts_a), 512):
            d = pts_b[None, :, :] - pts_a[s:s + 512, None, :]
            d = d[(np.abs(d) <= R).all(axis=2)]
            np.add.at(hist, (np.round(d[:, 1]).astype(int) + R, np.round(d[:, 0]).astype(int) + R), 1)
        k = max(int(round(tol / 2)), 1)
        disk = np.zeros((2 * k + 1, 2 * k + 1), np.float32)
        cv2.circle(disk, (k, k), k, 1, -1)
        votes = cv2.filter2D(hist, -1, disk, borderType=cv2.BORDER_CONSTANT)
        yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
        votes[np.hypot(xx, yy) > max_px] = 0
        # pics locaux : la grille du verger en crée un par décalage d'une rangée
        peaks = (votes == cv2.dilate(votes, np.ones((3, 3), np.uint8))) & (votes >= 0.5 * votes.max()) & (votes > 0)
        py, px = np.nonzero(peaks)
        cand = np.c_[px - R, py - R].astype(float)
        strength = votes[py, px]
        good = strength >= AMBIGUOUS_VOTES * strength.max()
        prior = phase if phase is not None else np.zeros(2)       # sans corrélation : le plus petit décalage
        pool = np.flatnonzero(good)
        best = pool[np.argmin(np.linalg.norm(cand[pool] - prior, axis=1))]
        shift = cand[best]
        far = np.linalg.norm(cand[good] - shift, axis=1) > tol
        out["ambiguous"] = bool(far.any() and (phase is None or np.linalg.norm(shift - phase) > tol))
        # affinage : médiane des déplacements des paires appariées autour du pic
        for _ in range(3):
            dist, idx = _nearest(pts_a + shift, pts_b)
            ok = dist <= tol
            if ok.sum() < 5:
                break
            shift = shift + np.median(pts_b[idx[ok]] - (pts_a[ok] + shift), axis=0)
        dist, _ = _nearest(pts_a + shift, pts_b)
        out.update(dx=float(shift[0]), dy=float(shift[1]), method="corrélation d'image + appariement des arbres"
                   if phase is not None else "appariement des arbres", matchedTrees=int((dist <= tol).sum()),
                   matchRate=round(float((dist <= tol).mean()), 3))
    elif phase is not None:
        out.update(dx=float(phase[0]), dy=float(phase[1]), method="corrélation d'image", ambiguous=False)
    return out


# --------------------------------------------------------------------------- présence d'une couronne
def core_gray(gray: np.ndarray, pts: np.ndarray, gsd: float) -> np.ndarray:
    """Niveau de gris moyen d'un disque de CROWN_R_M autour de chaque point (NaN hors de l'image)."""
    H, W = gray.shape
    R = max(int(round(CROWN_R_M / gsd)), 1)
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    disk = np.hypot(xx, yy) <= CROWN_R_M / gsd
    out = np.full(len(pts), np.nan)
    for i, (x, y) in enumerate(pts):
        cx, cy = int(round(x)), int(round(y))
        if R <= cx < W - R and R <= cy < H - R:
            out[i] = float(gray[cy - R:cy + R + 1, cx - R:cx + R + 1][disk].mean())
    return out


def crown_presence(rgb: np.ndarray, pts: np.ndarray, trees: np.ndarray, area: np.ndarray, gsd: float) -> np.ndarray:
    """Présence d'une couronne aux points, mesurée sur l'image elle-même : 1 = aussi sombre qu'un arbre typique
    de l'image (médiane des arbres détectés), 0 = aussi clair que le sol autour du point (75e centile des pixels
    de la zone dans un carré de SOIL_WINDOW_M, le sol d'un verger pouvant être plus sombre qu'un champ voisin).

    Indépendant de la taille des couronnes et de l'éclairage propre à chaque date."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    if not len(trees) or not area.any():
        return np.full(len(pts), np.nan)
    tree = float(np.nanmedian(core_gray(gray, trees, gsd)))
    H, W = gray.shape
    h = int(round(SOIL_WINDOW_M / 2 / gsd))
    soil = np.full(len(pts), np.nan)
    for i, (x, y) in enumerate(pts):
        cx, cy = int(round(x)), int(round(y))
        y0, y1, x0, x1 = max(cy - h, 0), min(cy + h + 1, H), max(cx - h, 0), min(cx + h + 1, W)
        win = gray[y0:y1, x0:x1][area[y0:y1, x0:x1]]
        if win.size > 50:
            soil[i] = np.percentile(win, 75)
    span = soil - tree
    out = (soil - core_gray(gray, pts, gsd)) / np.where(span > 5, span, np.nan)   # pas de contraste : inconnu
    return out


# --------------------------------------------------------------------------- candidats de la grille
def grid_candidates(img_a: np.ndarray, cov_a: np.ndarray, in_parcel: np.ndarray, pa: np.ndarray, pb_back: np.ndarray,
                    gsd: float, tol: float) -> np.ndarray:
    """Nœuds vides de la grille de plantation portée par les arbres des deux dates (pa, et pb_back : arbres récents
    ramenés dans l'image ancienne), avec une couronne à la date ancienne (px). Loin (> tol) des arbres anciens."""
    support = pa
    if len(pb_back):
        support = np.vstack([pa, pb_back[_nearest(pb_back, pa)[0] > MATCH_M / gsd]]) if len(pa) else pb_back
    if len(support) < tree_state.GAP_MIN_TREES or not len(pa):
        return np.zeros((0, 2))
    area = in_parcel & cov_a
    H, W = area.shape

    def inside(p):
        x, y = int(p[0] / gsd), int(p[1] / gsd)
        return 0 <= x < W and 0 <= y < H and bool(area[y, x])
    gaps, _ = tree_state.find_gaps_scored(support * gsd, inside, regularity_min=GRID_REGULARITY,
                                          ring_min=GRID_RING_MIN)
    if not gaps:
        return np.zeros((0, 2))
    pts = np.array([g["xy"] for g in gaps], float) / gsd
    gray = cv2.GaussianBlur(cv2.cvtColor(img_a, cv2.COLOR_RGB2GRAY).astype(np.float32), (0, 0), CROWN_R_M / gsd)
    r = int(round(GRID_SNAP_M / gsd))
    for i, (x, y) in enumerate(pts):
        cx, cy = int(round(x)), int(round(y))
        y0, y1, x0, x1 = max(cy - r, 0), min(cy + r + 1, H), max(cx - r, 0), min(cx + r + 1, W)
        win = gray[y0:y1, x0:x1]
        if win.size:
            j, k = np.unravel_index(int(win.argmin()), win.shape)
            pts[i] = (x0 + k, y0 + j)
    ra = crown_presence(img_a, pts, pa[_in(in_parcel, pa)], area, gsd)
    pts = pts[np.nan_to_num(ra, nan=-1.0) >= GRID_PRESENCE_MIN]
    if len(pts) and len(support) >= 2:               # loin d'un arbre de la grille après recentrage
        pts = pts[_nearest(pts, support)[0] > 0.5 * float(np.median(_nearest_other(support)[0]))]
    if len(pts):
        pts = pts[_nearest(pts, pa)[0] > tol]
    chosen: list[int] = []
    for i in range(len(pts)):
        if all(np.linalg.norm(pts[i] - pts[j]) > tol for j in chosen):
            chosen.append(i)
    return pts[chosen].reshape(-1, 2)


# --------------------------------------------------------------------------- décision par arbre
def siamese_probability(siamese: SiameseModel, img_a: np.ndarray, img_b: np.ndarray, pts_a: np.ndarray,
                        pts_b: np.ndarray, gsd: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Siamese CNN (v2 ou Esri) sur les patches (16 m pour v2, 24 m pour Esri v2 : taille lue dans la fiche du modèle) centrés sur l'arbre (date ancienne en pts_a, date récente en pts_b,
    c'est-à-dire après recalage) : probabilité de disparition (moyenne des 5 graines), part de pixels sans image
    (garde-fou G1) et écart de luminosité (garde-fou G2). Prétraitement et score : ceux de change_detection."""
    p0 = siamese_v2.patches_at(siamese, img_a, pts_a, gsd)
    p1 = siamese_v2.patches_at(siamese, img_b, pts_b, gsd)
    return (siamese_v2.score(siamese, p0, p1), siamese_v2.black_fraction(p0, p1),
            siamese_v2.luminance_change(p0, p1))


def correlation_peak(img_a: np.ndarray, img_b: np.ndarray, pts_a: np.ndarray, pts_b: np.ndarray, gsd: float,
                     half_m: float = 10.0, search_m: float = 2.5) -> np.ndarray:
    """Pic de corrélation normalisée du gris passe-haut entre une fenêtre de 2*half_m autour de chaque arbre ancien
    (pts_a dans img_a) et sa place récente (pts_b dans img_b), cherché à ±search_m : recalage fin propre à l'arbre.
    1 = voisinage inchangé ; bas = changement autour de l'arbre. NaN si une fenêtre est uniforme (hors image)."""
    def hp(img):
        g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32), (0, 0), 0.8)
        return g - cv2.GaussianBlur(g, (0, 0), 6)
    h, s = int(round(half_m / gsd)), int(round(search_m / gsd))
    pa, pb = np.pad(hp(img_a), h + s), np.pad(hp(img_b), h + s)
    out = np.full(len(pts_a), np.nan)
    for i, ((px, py), (qx, qy)) in enumerate(zip(pts_a, pts_b)):
        ax, ay, bx, by = int(round(px)) + h + s, int(round(py)) + h + s, int(round(qx)) + h + s, int(round(qy)) + h + s
        t = pa[ay - h:ay + h, ax - h:ax + h]
        w = pb[by - h - s:by + h + s, bx - h - s:bx + h + s]
        if t.shape != (2 * h, 2 * h) or w.shape != (2 * (h + s), 2 * (h + s)) or t.std() < 1e-3 or w.std() < 1e-3:
            continue
        out[i] = float(cv2.matchTemplate(w, t, cv2.TM_CCOEFF_NORMED).max())
    return out


def combine_card() -> dict | None:
    """Carte de la combinaison Siamese Esri + corrélation locale (None si le fichier manque)."""
    if "card" not in _combine_cache:
        path = config.MODELS_DIR / COMBINE_CARD
        _combine_cache["card"] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return _combine_cache["card"]


def combined_probability(card: dict, prob: np.ndarray, peak: np.ndarray) -> np.ndarray:
    """sigmoïde(w0 * logit(p Siamese) + w1 * log(1 - pic) + b), pic manquant remplacé par la médiane de réglage."""
    p = np.clip(np.asarray(prob, float), 1e-4, 1 - 1e-4)
    k = np.clip(np.where(np.isfinite(peak), peak, card["pic_manquant"]), -0.99, 0.99)
    z = card["coefficients"][0] * np.log(p / (1 - p)) + card["coefficients"][1] * np.log(1 - k) + card["constante"]
    return 1 / (1 + np.exp(-z))


def v4_model():
    """(carte, session ONNX) du réseau de changement v4, None si un fichier manque."""
    if "v4" not in _v4_cache:
        card_path = config.MODELS_DIR / V4_CARD
        out = None
        if card_path.exists():
            card = json.loads(card_path.read_text(encoding="utf-8"))
            onnx_path = config.MODELS_DIR / card["fichier_onnx"]
            if onnx_path.exists():
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.intra_op_num_threads = 4
                out = (card, ort.InferenceSession(str(onnx_path), so, providers=["CPUExecutionProvider"]))
        _v4_cache["v4"] = out
    return _v4_cache["v4"]


def _v4_patches(img: np.ndarray, pts: np.ndarray, gsd: float, size: int, res: float) -> np.ndarray:
    """Patches (n, size, size, 3) uint8 à res m/px centrés sur pts (comme disparition_v4_paires.crops)."""
    s = gsd / res
    im = cv2.resize(np.ascontiguousarray(img), None, fx=s, fy=s, interpolation=cv2.INTER_AREA) \
        if abs(s - 1) >= 1e-3 else img
    h = size // 2
    pad = np.pad(im, ((h + 2, h + 2), (h + 2, h + 2), (0, 0)))
    out = np.zeros((len(pts), size, size, 3), np.uint8)
    for i, (c, r) in enumerate(np.asarray(pts, float).reshape(-1, 2) * s):
        ic, ir = int(np.floor(c)) + h + 2, int(np.floor(r)) + h + 2
        w = pad[ir - h:ir + h, ic - h:ic + h]
        if w.shape[:2] == (size, size):
            out[i] = w
    return out


def v4_probability(v4, img_a: np.ndarray, img_b: np.ndarray, pts_a: np.ndarray, pts_b: np.ndarray,
                   gsd: float) -> np.ndarray:
    """Probabilité de disparition du réseau v4 : chaque date normalisée par canal sur son patch, moyenne des
    sigmoïdes des 4 quarts de tour."""
    card, sess = v4
    size, res = int(card["entree"]["patch_px"]), float(card["entree"]["resolution_m"])
    pa, pb = _v4_patches(img_a, pts_a, gsd, size, res), _v4_patches(img_b, pts_b, gsd, size, res)

    def norm(p):
        x = p.astype(np.float32)
        v = x.max(3) > 0
        out = np.empty_like(x)
        for i in range(len(x)):
            if v[i].sum() > 10:
                mu, sd = x[i][v[i]].mean(0), x[i][v[i]].std(0) + 8.0
            else:
                mu, sd = np.zeros(3, np.float32), np.full(3, 50.0, np.float32)
            out[i] = (x[i] - mu) / sd
        return out.transpose(0, 3, 1, 2)
    x = np.concatenate([norm(pa), norm(pb)], 1).astype(np.float32)
    probs = []
    for k in range(4):
        xr = np.ascontiguousarray(np.rot90(x, k, axes=(2, 3)))
        logit = np.concatenate([sess.run(None, {"paire": xr[lo:lo + 256]})[0] for lo in range(0, len(xr), 256)])
        probs.append(1 / (1 + np.exp(-logit.ravel())))
    return np.mean(probs, 0)


def combined_probability_v4(card: dict, p_net: np.ndarray, prob: np.ndarray, peak: np.ndarray) -> np.ndarray:
    """sigmoïde(w0 logit(p v4) + w1 logit(p Siamese) + w2 log(1 - pic) + b), pic manquant : médiane de réglage."""
    lg = lambda p: (lambda q: np.log(q / (1 - q)))(np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4))   # noqa: E731
    k = np.clip(np.where(np.isfinite(peak), peak, card["pic_manquant"]), -0.99, 0.99)
    w = card["coefficients"]
    z = w[0] * lg(p_net) + w[1] * lg(prob) + w[2] * np.log(1 - k) + card["constante"]
    return 1 / (1 + np.exp(-z))


def active_card() -> dict | None:
    """Carte qui fixe le seuil pour le modèle Esri : v4 si ses fichiers sont là, sinon la combinaison v2."""
    v4 = v4_model()
    return v4[0] if v4 is not None else combine_card()


def is_esri(siamese: SiameseModel | None) -> bool:
    return siamese is not None and siamese.card.get("nom") == "siamese_esri"


def siamese_decides(siamese: SiameseModel | None, model: sat_yolo.SatYolo | None) -> bool:
    """Le Siamese décide (avec YOLO) : le modèle Esri si ESRI_DECISION, le v2 seulement si SIAMESE_DECISION."""
    if siamese is None or model is None:
        return False
    return ESRI_DECISION if is_esri(siamese) else SIAMESE_DECISION


def _siamese_settings(siamese: SiameseModel) -> tuple[float, float]:
    """(score minimal des candidats, bas de la bande « à vérifier ») propres au modèle."""
    if is_esri(siamese):
        return ESRI_CANDIDATE_CONF, float(siamese.card["bande_G3"][0])
    return CANDIDATE_CONF, SIAMESE_VERIFY


def decide(img_a: np.ndarray, img_b: np.ndarray, cov_a: np.ndarray, cov_b: np.ndarray, same: np.ndarray,
           in_parcel: np.ndarray, det_a: tuple, det_b: tuple, shift: dict, gsd: float,
           model: sat_yolo.SatYolo | None, siamese: SiameseModel | None = None) -> dict:
    """Statut de chaque arbre de l'image ancienne : disparu, à vérifier ou présent.

    det_a, det_b : sorties de detect_all. Si le Siamese décide (siamese_decides : modèle Esri, ou v2 avec
    SIAMESE_DECISION) et avec YOLO, un arbre ancien sans détection retenue à sa place dans l'image récente est jugé
    par le Siamese : probabilité >= seuil du modèle -> disparu, entre le bas de bande (_siamese_settings) et le seuil
    -> à vérifier, en dessous -> présent. Sinon (Siamese absent, méthode OpenCV ou recalage ambigu) : règles de
    contraste d'origine."""
    pa, sa, wa, wsa = det_a
    pb, _, wb, wsb = det_b
    veto_b = wb if model is None else wb[wsb >= WEAK_VETO_CONF]
    sxy = np.array([shift["dx"], shift["dy"]])
    warnings: list[str] = []
    # arbres anciens examinés : dans la parcelle, loin des bords non couverts, sur des tuiles qui ont changé
    edge = int(math.ceil(EDGE_M / gsd))
    kernel = np.ones((2 * edge + 1, 2 * edge + 1), np.uint8)
    ok_a = cv2.erode((cov_a & ~same).astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    ok_b = cv2.erode(cov_b.astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    tol = MATCH_M / gsd
    spacing = 6.0 / gsd                                 # écartement habituel d'un verger, faute de mieux
    if len(pa) >= 20:                                   # rangées serrées : tolérance sous la demi-distance
        nn, _ = _nearest_other(pa)
        spacing = float(np.median(nn))
        tol = min(tol, 0.45 * spacing)

    use_siamese = siamese_decides(siamese, model) and not shift["ambiguous"]
    cand, cs = pa, sa
    cand_conf, verify = _siamese_settings(siamese) if use_siamese else (None, None)
    if use_siamese and cand_conf < model.threshold and len(wa):
        # candidats supplémentaires : détections faibles de la date ancienne (le Siamese trie ensuite), sauf celles
        # posées sur une couronne déjà retenue ; entre deux détections faibles voisines, la meilleure
        keep = (wsa >= cand_conf) & (_nearest(wa, pa)[0] > tol)
        ex, es = wa[keep], wsa[keep]
        chosen: list[int] = []
        for i in np.argsort(-es):
            if all(np.linalg.norm(ex[i] - ex[j]) > tol for j in chosen):
                chosen.append(int(i))
        cand, cs = np.vstack([pa, ex[chosen]]), np.concatenate([sa, es[chosen]])
    from_grid = np.zeros(len(cand), bool)
    if use_siamese and GRID_CANDIDATES and is_esri(siamese):
        gp = grid_candidates(img_a, cov_a, in_parcel, pa, pb - sxy if len(pb) else pb, gsd, tol)
        if len(gp) and len(cand) > len(pa):           # une détection faible déjà candidate au même endroit
            gp = gp[_nearest(gp, cand[len(pa):])[0] > tol]
        if len(gp):
            cand, cs = np.vstack([cand, gp]), np.concatenate([cs, np.zeros(len(gp))])
            from_grid = np.r_[from_grid, np.ones(len(gp), bool)]

    inside = _in(in_parcel, cand)
    moved = cand + sxy
    examined = inside & _in(ok_a, cand) & _in(ok_b, moved)
    d_strong, _ = _nearest(moved, pb)
    d_weak, _ = _nearest(moved, veto_b)
    area_a, area_b = in_parcel & cov_a, in_parcel & cov_b
    ratio = crown_presence(img_b, moved, pb[_in(in_parcel, pb)], area_b, gsd)
    # même mesure sur l'image ancienne : l'arbre doit y être une vraie couronne sombre (pas une fausse détection)
    ratio_a = crown_presence(img_a, cand, pa[_in(in_parcel, pa)], area_a, gsd)
    matched = examined & (d_strong <= tol)            # arbre bien détecté au même endroit à la date récente
    prob = np.full(len(cand), np.nan)
    siamese_prob = np.full(len(cand), np.nan)       # Siamese seul, quand la combinaison décide
    peak = np.full(len(cand), np.nan)
    net_prob = np.full(len(cand), np.nan)           # réseau de changement v4, quand il décide avec la combinaison
    threshold = None
    twin = np.zeros(len(cand), bool)

    def drop_twins(gone: np.ndarray) -> np.ndarray:
        """Deux détections anciennes pour une même couronne : un seul disparu (le meilleur score)."""
        out = np.zeros(len(cand), bool)
        for i in np.flatnonzero(gone):
            twins = np.flatnonzero(gone & (np.linalg.norm(cand - cand[i], axis=1) <= tol))
            out[i] = len(twins) > 1 and cs[i] < cs[twins].max()
        return out

    if use_siamese:
        card = siamese.card
        todo = examined & ~matched
        black = np.zeros(len(cand))
        threshold = siamese.threshold
        combo = combine_card() if is_esri(siamese) else None
        v4 = v4_model() if is_esri(siamese) else None
        if todo.any():
            prob[todo], black[todo], dlum = siamese_probability(siamese, img_a, img_b, cand[todo], moved[todo], gsd)
            if v4 is not None:
                siamese_prob[todo] = prob[todo]
                peak[todo] = correlation_peak(img_a, img_b, cand[todo], moved[todo], gsd,
                                              v4[0]["fenetre_demi_m"], v4[0]["recherche_m"])
                net_prob[todo] = v4_probability(v4, img_a, img_b, cand[todo], moved[todo], gsd)
                prob[todo] = combined_probability_v4(v4[0], net_prob[todo], prob[todo], peak[todo])
            elif combo is not None:
                siamese_prob[todo] = prob[todo]
                peak[todo] = correlation_peak(img_a, img_b, cand[todo], moved[todo], gsd,
                                              combo["fenetre_demi_m"], combo["recherche_m"])
                prob[todo] = combined_probability(combo, prob[todo], peak[todo])
        if v4 is not None:
            threshold, verify = float(v4[0]["seuil"]), float(v4[0]["bas_bande_verifier"])
        elif combo is not None:
            threshold, verify = float(combo["seuil"]), float(combo["bas_bande_verifier"])
        g1 = todo & (black > card["G1_noir_max"])     # patch en partie hors image : pas de décision du modèle
        gone = todo & ~g1 & (prob >= threshold)
        twin = drop_twins(gone)
        gone &= ~twin
        doubt = todo & ~gone & ~twin & (g1 | (prob >= verify))
        lo, hi = card["G2_dlum_bloc"]
        if todo.any() and not lo <= float(np.median(dlum)) <= hi:
            # écart de luminosité entre les dates hors de la plage vue sur OQDS : modèle hors de son domaine
            doubt |= gone
            gone[:] = False
            warnings.append("Écart de luminosité entre les deux images hors de la plage de validation du Siamese "
                            "(garde-fou G2) : les disparitions sont toutes à vérifier.")
        present = todo & ~gone & ~doubt & ~twin
        decision = "siamese"
    else:
        no_detection = examined & (d_strong > tol) & (d_weak > tol)
        gone = no_detection & (ratio < ABSENT_CONTRAST) & (ratio_a >= PRESENT_BEFORE)
        # arbre manquant dans un verger encore là : au moins deux voisins anciens retrouvés dans l'image récente
        # (sinon parcelle arrachée, champ ou fausse détection ancienne : à vérifier, pas affirmé)
        for i in np.flatnonzero(gone):
            d = np.linalg.norm(cand - cand[i], axis=1)
            if ((d > 0) & (d <= 2.2 * spacing) & matched).sum() < MIN_PRESENT_NEIGHBOURS:
                gone[i] = False
        twin = drop_twins(gone)
        gone &= ~twin
        if shift["ambiguous"]:                          # recalage incertain : aucun disparu affirmé
            gone[:] = False
            warnings.append("Recalage ambigu entre les deux images : les absences sont toutes à vérifier.")
        if model is None and not ASSERT_WITH_OPENCV:
            # méthode OpenCV (précision 0,45 sur OQDS) : des taches de champ passent pour des arbres ; sur les
            # images de Meknès, tous ses « disparus » vérifiés à l'œil étaient des champs. Absences à vérifier.
            gone[:] = False
            warnings.append("Détecteur YOLO absent (méthode OpenCV) : les absences sont signalées à vérifier, "
                            "aucun arbre n'est déclaré disparu.")
        # pas de détection retenue mais couronne nettement visible à sa place : arbre présent manqué par le détecteur
        present = examined & (d_strong > tol) & (ratio >= PRESENT_CONTRAST)
        doubt = examined & (d_strong > tol) & ~gone & ~present & ~twin   # détection faible seule, tache pâle
        decision = "rules"
    return {"points": cand, "scores": cs, "moved": moved, "inside": inside, "examined": examined,
            "matched": matched, "gone": gone, "doubt": doubt, "present": present, "probability": prob,
            "dStrong": d_strong, "dWeak": d_weak, "presenceAfter": ratio, "presenceBefore": ratio_a,
            "okBefore": ok_a, "okAfter": ok_b, "tol": tol, "warnings": warnings, "decision": decision,
            "siameseProbability": siamese_prob, "correlationPeak": peak, "fromGrid": from_grid,
            "changeNetProbability": net_prob,
            "changeThreshold": round(threshold, 4) if use_siamese else None}


# --------------------------------------------------------------------------- flux de comparaison
def _version_info(v: dict) -> dict:
    return {k: v.get(k) for k in ("releaseNum", "releaseDate", "captureDate", "sensor", "provider",
                                  "resolutionM", "accuracyM")}


async def compare_parcel(geometry: dict, model: sat_yolo.SatYolo | None = None, versions: list[int] | None = None,
                         dates: list[str] | None = None, siamese: SiameseModel | None = None,
                         mode: str = "defaut") -> AsyncIterator[dict]:
    """mode « defaut » : décision v4 (compare.decide). mode « large » (opt-in, models/disparition_v7.json présent) :
    recherche large v7 (disparition_v7.decide_v7), plus de candidats et un réseau de vignettes ; la v4 reste le défaut."""
    t_start = time.perf_counter()
    _, detector_name = parcel.detector_for(model)
    try:
        poly = parcel._polygon(geometry)
        area = parcel._area_ha(poly)
        if area > config.COMPARE_MAX_AREA_HA:
            raise WorkerError(422, "PARCEL_TOO_LARGE", f"Parcelle de {area:.0f} ha : la comparaison de dates est "
                                                       f"limitée à {config.COMPARE_MAX_AREA_HA:.0f} ha.")
        z = config.SAT_ZOOM
        clon, clat = poly.centroid.x, poly.centroid.y
        available = await wayback.versions_at(clon, clat, z)
        before, after = wayback.pick_versions(available, versions, dates)

        lon0, lat0, lon1, lat1 = poly.bounds
        dlat = MARGIN_M / 111_320
        dlon = dlat / math.cos(math.radians(clat))
        tx0, ty0, tx1, ty1 = geo.tiles_covering((lon0 - dlon, lat0 - dlat, lon1 + dlon, lat1 + dlat), z)
        gsd = geo.ground_resolution_m(clat, z)
        n_tiles = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
        yield {"type": "start", "areaHa": round(area, 2), "zoom": z, "gsdM": round(gsd, 3), "tiles": n_tiles,
               "before": _version_info(before), "after": _version_info(after),
               "source": "Esri World Imagery Wayback ; " + config.SAT_ATTRIBUTION}

        ox, oy = tx0 * geo.TILE_SIZE, ty0 * geo.TILE_SIZE
        images = {}
        for role, v in (("before", before), ("after", after)):
            t0 = time.perf_counter()
            mosaic, covered, effective = await wayback.fetch_mosaic(v["releaseNum"], z, tx0, ty0, tx1, ty1)
            images[role] = (mosaic, covered, effective)
            if role == "before":
                H, W = covered.shape
                cols, rows = np.meshgrid(np.arange(W) + 0.5 + ox, np.arange(H) + 0.5 + oy)
                lon_px, lat_px = geo.global_px_to_lonlat(cols, rows, z)
                in_parcel = shapely.contains_xy(poly, lon_px, lat_px)
            coverage = float(covered[in_parcel].mean()) if in_parcel.any() else 0.0
            yield {"type": "imagery", "role": role, "version": _version_info(v), "coverage": round(coverage, 3),
                   "ms": round((time.perf_counter() - t0) * 1000)}
            if coverage < 0.5:
                raise WorkerError(422, "SATELLITE_NO_DATA",
                                  f"L'image du {v['captureDate'] or v['releaseDate']} ne couvre pas assez la parcelle.")

        (img_a, cov_a, eff_a), (img_b, cov_b, eff_b) = images["before"], images["after"]
        # tuiles identiques dans les deux versions (même image) : aucune comparaison possible à cet endroit
        same = np.kron((eff_a == eff_b) & (eff_a > 0), np.ones((geo.TILE_SIZE, geo.TILE_SIZE), np.int64)).astype(bool)
        m = int(MARGIN_M / gsd)
        context = cv2.dilate(in_parcel.astype(np.uint8),
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * m + 1, 2 * m + 1))).astype(bool)
        t0 = time.perf_counter()
        found = {}
        weak_min = min(WEAK_VETO_CONF, _siamese_settings(siamese)[0]) if siamese_decides(siamese, model) \
            else WEAK_VETO_CONF
        # mode « large » : détections faibles jusqu'à sat_yolo.WEAK_CONF (candidats v7) ; sans effet sur la part v4
        from . import disparition_v7
        large = mode == "large" and disparition_v7.card() is not None and siamese_decides(siamese, model) \
            and is_esri(siamese)
        if large:
            weak_min = min(weak_min, sat_yolo.WEAK_CONF)
        for role, (img, cov, _) in images.items():
            found[role] = await run_in_threadpool(detect_all, img, context & cov, gsd, model, weak_min)
            yield {"type": "trees", "role": role, "count": int((_in(in_parcel, found[role][0])).sum())}
        detect_ms = round((time.perf_counter() - t0) * 1000)

        pa, pb = found["before"][0], found["after"][0]
        valid = cov_a & cov_b & ~same
        shift = await run_in_threadpool(estimate_shift, img_a, img_b, valid, pa, pb, gsd)
        yield {"type": "alignment", "shiftM": {"east": round(shift["dx"] * gsd, 2), "north": round(-shift["dy"] * gsd, 2)},
               "method": shift["method"], "imageCorrelation": shift["imageCorrelation"],
               "matchedTrees": shift["matchedTrees"], "matchRate": shift["matchRate"], "ambiguous": shift["ambiguous"]}
        ctx: dict = {}
        if large:
            t0 = time.perf_counter()
            if shift["ambiguous"]:
                # verger presque entièrement arraché : peu d'arbres à la date 2, votes d'appariement ambigus ; le
                # décalage de la corrélation d'image est repris s'il est net (règle de la carte v7)
                rescued = disparition_v7.rescue_shift(disparition_v7.card(), img_a, img_b, cov_a, cov_b, same,
                                                      in_parcel, found["before"], found["after"], shift, gsd)
                if rescued is not None:
                    shift = rescued
                    yield {"type": "alignment", "shiftM": {"east": round(shift["dx"] * gsd, 2),
                                                           "north": round(-shift["dy"] * gsd, 2)},
                           "method": shift["method"], "imageCorrelation": shift["imageCorrelation"],
                           "matchedTrees": shift["matchedTrees"], "matchRate": shift["matchRate"],
                           "ambiguous": False, "rescued": True}
            if not shift["ambiguous"]:
                # prises de vue voisines (vignettes du réseau v7, sans détection) : précédente et suivante
                prev_v, next_v = disparition_v7.neighbours(available, before, after)
                near = {}
                for role, v in (("previous", prev_v), ("next", next_v)):
                    if v is None:
                        continue
                    try:
                        near[role] = await wayback.fetch_mosaic(v["releaseNum"], z, tx0, ty0, tx1, ty1)
                    except WorkerError:
                        continue
                    cov_in = float(near[role][1][in_parcel].mean()) if in_parcel.any() else 0.0
                    yield {"type": "imagery", "role": role, "version": _version_info(v), "coverage": round(cov_in, 3),
                           "ms": round((time.perf_counter() - t0) * 1000)}
                ctx = await run_in_threadpool(disparition_v7.neighbour_context, img_a, cov_a, eff_a, in_parcel, gsd,
                                              near.get("previous"), near.get("next"))
            detect_ms += round((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        if large:
            r = await run_in_threadpool(disparition_v7.decide_v7, img_a, img_b, cov_a, cov_b, same, in_parcel,
                                        found["before"], found["after"], shift, gsd, model, siamese, ctx,
                                        disparition_v7.region_of(clon, clat))
        else:
            r = await run_in_threadpool(decide, img_a, img_b, cov_a, cov_b, same, in_parcel, found["before"],
                                        found["after"], shift, gsd, model, siamese)
        decision_ms = round((time.perf_counter() - t0) * 1000)
        cand, cs, moved, prob = r["points"], r["scores"], r["moved"], r["probability"]
        d_strong, d_weak, ratio, ratio_a = r["dStrong"], r["dWeak"], r["presenceAfter"], r["presenceBefore"]

        def item(i: int, status: str, n: int) -> dict:
            la, oa = geo.global_px_to_lonlat(cand[i, 0] + ox, cand[i, 1] + oy, z)
            lb, ob = geo.global_px_to_lonlat(moved[i, 0] + ox, moved[i, 1] + oy, z)
            near = min(d_strong[i], d_weak[i])
            return {"id": f"{'D' if status == 'DISAPPEARED' else 'V'}{n:04d}", "status": status,
                    "lat": round(float(ob), 7), "lon": round(float(lb), 7),
                    "latBefore": round(float(oa), 7), "lonBefore": round(float(la), 7),
                    "scoreBefore": round(float(cs[i]), 3), "fromGrid": bool(r["fromGrid"][i]),
                    "nearestDetectionAfterM": round(float(near * gsd), 2) if np.isfinite(near) else None,
                    "presenceBefore": round(float(ratio_a[i]), 2) if np.isfinite(ratio_a[i]) else None,
                    "presenceAfter": round(float(ratio[i]), 2) if np.isfinite(ratio[i]) else None,
                    "changeProbability": round(float(prob[i]), 3) if np.isfinite(prob[i]) else None,
                    "siameseProbability": round(float(r["siameseProbability"][i]), 3)
                    if np.isfinite(r["siameseProbability"][i]) else None,
                    "correlationPeak": round(float(r["correlationPeak"][i]), 3)
                    if np.isfinite(r["correlationPeak"][i]) else None,
                    "changeNetProbability": round(float(r["changeNetProbability"][i]), 3)
                    if np.isfinite(r["changeNetProbability"][i]) else None,
                    **({"largeProbability": round(float(prob[i]), 3) if np.isfinite(prob[i]) else None,
                        "alsoDefaultDecision": bool(r["v4Gone"][i])} if r["decision"] == "v7" else {})}

        disappeared = [item(i, "DISAPPEARED", k) for k, i in enumerate(np.flatnonzero(r["gone"]), 1)]
        to_verify = [item(i, "TO_VERIFY", k) for k, i in enumerate(np.flatnonzero(r["doubt"]), 1)]
        sxy = np.array([shift["dx"], shift["dy"]])
        ok_a, ok_b = r["okBefore"], r["okAfter"]
        # arbres récents sans équivalent ancien (plantations), pour information
        wa = found["before"][2][found["before"][3] >= WEAK_VETO_CONF] if model is not None else found["before"][2]
        inside_b = _in(in_parcel, pb - sxy) & _in(ok_b, pb) & _in(ok_a, pb - sxy)
        d_back, _ = _nearest(pb - sxy, np.vstack([pa, wa]) if len(wa) else pa)
        appeared = int((inside_b & (d_back > r["tol"])).sum())
        examined, inside = r["examined"], r["inside"]
        n_exam = int(examined.sum())
        years = (wayback._days(after["captureDate"] or after["releaseDate"])
                 - wayback._days(before["captureDate"] or before["releaseDate"])) / 372
        warnings = list(r["warnings"])
        n_a, n_b = int(_in(in_parcel, pa).sum()), int(_in(in_parcel, pb).sum())
        if min(n_a, n_b) < 0.5 * max(n_a, n_b, 1):
            warnings.append(f"Nombre d'arbres détectés très différent entre les deux dates ({n_a} contre {n_b}) : "
                            "arbres jeunes, image moins nette ou détecteur moins efficace sur l'une d'elles. "
                            "Seuls les arbres vus à la date ancienne peuvent être déclarés disparus.")
        yield {"type": "done", "disappeared": disappeared, "toVerify": to_verify, "warnings": warnings,
               "summary": {"before": _version_info(before), "after": _version_info(after),
                           "yearsBetween": round(years, 2),
                           "treesBefore": n_a, "treesAfter": n_b,
                           "examined": n_exam, "ignoredEdges": int((inside & ~examined).sum()),
                           "matched": int(r["matched"].sum()), "presentByImage": int(r["present"].sum()),
                           "disappeared": len(disappeared), "toVerify": len(to_verify), "appeared": appeared,
                           "disappearedRate": round(len(disappeared) / n_exam, 4) if n_exam else None,
                           "unchangedTilesShare": round(float(same[in_parcel].mean()), 3) if in_parcel.any() else 0.0,
                           "matchToleranceM": round(r["tol"] * gsd, 2),
                           "shiftM": {"east": round(shift["dx"] * gsd, 2), "north": round(-shift["dy"] * gsd, 2)},
                           "alignmentAmbiguous": shift["ambiguous"],
                           "decision": r["decision"], "changeThreshold": r["changeThreshold"],
                           "mode": "large" if large else "defaut",
                           **({"region": r["region"], "screened": int(r["screened"].sum()),
                               "alignmentRescued": bool(shift.get("rescued", False)),
                               "previousImageUsed": "d0" in ctx, "nextImageChecked": "d3" in ctx}
                              if r["decision"] == "v7" else {})},
               "timings": {"detectionMs": detect_ms, "decisionMs": decision_ms,
                           "totalMs": round((time.perf_counter() - t_start) * 1000)},
               "detector": detector_name}
    except WorkerError as exc:
        yield {"type": "error", "code": exc.code, "message": exc.message}
    except Exception:  # noqa: BLE001 - le flux doit se terminer par un événement, jamais en silence
        log.exception("Comparaison de dates interrompue")
        yield {"type": "error", "code": "LIVE_COMPARISON_FAILED",
               "message": "La comparaison s'est arrêtée sur une erreur interne."}


def _in(mask: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Points (px) qui tombent sur un pixel vrai du masque ; faux hors de l'image."""
    if not len(pts):
        return np.zeros(0, bool)
    H, W = mask.shape
    x, y = np.floor(pts[:, 0]).astype(int), np.floor(pts[:, 1]).astype(int)
    ok = (x >= 0) & (y >= 0) & (x < W) & (y < H)
    out = np.zeros(len(pts), bool)
    out[ok] = mask[y[ok], x[ok]]
    return out


def _nearest_other(pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Distance de chaque point à son plus proche voisin dans le même ensemble."""
    dist, idx = np.empty(len(pts)), np.empty(len(pts), int)
    for s in range(0, len(pts), 512):
        d = np.linalg.norm(pts[s:s + 512, None, :] - pts[None, :, :], axis=2)
        d[np.arange(d.shape[0]), np.arange(s, s + d.shape[0])] = np.inf
        idx[s:s + 512] = d.argmin(1)
        dist[s:s + 512] = d[np.arange(d.shape[0]), idx[s:s + 512]]
    return dist, idx
