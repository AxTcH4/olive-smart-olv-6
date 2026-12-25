"""Détection de couronnes par OpenCV pour les images satellite d'environ 0,5 m (WorldView-2, Pléiades...).

Méthode : les couronnes d'olivier sont des taches sombres sur un sol clair. On filtre l'image en niveaux de gris inversés
par une différence de gaussiennes (DoG) à l'échelle d'une couronne, puis on garde les maxima locaux assez contrastés.
L'étendue de chaque couronne est la zone connexe autour du maximum où la réponse dépasse la moitié du pic.

Réglages choisis sur la partition Validation d'OQDS (6 blocs, 2 931 arbres) : précision 0,47, rappel 0,52, F1 0,50.
Mesure unique sur le Test OQDS (52 blocs, 10 205 arbres, image 2019) : précision 0,45, rappel 0,53, F1 0,48,
un arbre étant retrouvé si une détection est à moins de 2,5 m. C'est une méthode de référence simple, pas un modèle
entraîné : environ un arbre sur deux est manqué.
"""
from __future__ import annotations

import cv2
import numpy as np

SIGMA_M = 1.5          # échelle du filtre, proche du rayon d'une couronne
MIN_DISTANCE_M = 3.5   # deux maxima plus proches sont considérés comme la même couronne
CONTRAST_K = 0.5       # seuil = K x écart-type de la réponse DoG
EXTENT_RATIO = 0.5     # étendue de la couronne : réponse >= 50 % du pic
MAX_RADIUS_M = 4.0

GSD_RANGE_M = (0.3, 0.7)


def detect(rgb: np.ndarray, gsd_m: float) -> list[dict]:
    """rgb : tableau (3, H, W) uint8. Renvoie pour chaque couronne le centre (px), le contour (px) et la surface (px)."""
    gray = 0.299 * rgb[0].astype(np.float32) + 0.587 * rgb[1] + 0.114 * rgb[2]
    dark = 255.0 - gray
    s = SIGMA_M / gsd_m
    dog = cv2.GaussianBlur(dark, (0, 0), s) - cv2.GaussianBlur(dark, (0, 0), 3 * s)

    k = max(3, int(round(MIN_DISTANCE_M / gsd_m))) | 1
    local_max = cv2.dilate(dog, np.ones((k, k), np.uint8))
    ys, xs = np.nonzero((dog == local_max) & (dog > CONTRAST_K * dog.std()))

    r = int(round(MAX_RADIUS_M / gsd_m))
    h, w = dog.shape
    crowns = []
    for x, y in zip(xs, ys):
        x0, y0, x1, y1 = max(0, x - r), max(0, y - r), min(w, x + r + 1), min(h, y + r + 1)
        mask = (dog[y0:y1, x0:x1] >= EXTENT_RATIO * dog[y, x]).astype(np.uint8)
        _, labels = cv2.connectedComponents(mask)
        region = (labels == labels[y - y0, x - x0]).astype(np.uint8)
        contours, _ = cv2.findContours(region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contour = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(np.float64) + [x0, y0]
        if len(contour) < 3:
            continue
        crowns.append({"cx": float(x) + 0.5, "cy": float(y) + 0.5, "contour": contour + 0.5,
                       "area_px": float(region.sum()), "score": float(dog[y, x])})
    return crowns
