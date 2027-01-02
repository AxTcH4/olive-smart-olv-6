"""Détecteur de couronnes YOLO11n pour l'imagerie satellite d'environ 0,5 m (ONNX), utilisé par la détection en direct.

Entraîné par scripts/couronnes_satellite_externes.py du projet Deep Learning (OAM-TCD, Bengaluru WorldView-3, arbres
hyperarides d'Arabie saoudite, OQDS 2019 ; toutes les images ramenées à 0,5 m/px) : tuiles de 500 px
(un bloc de 250 m), entrée 1024 px, une classe. La fiche du modèle (JSON) donne le seuil choisi sur la Validation, les
scores sur le Test et l'empreinte SHA-256 du fichier ONNX, vérifiée au chargement, et l'échelle d'entrée
(`echelle_entree_m`, 0,5 m par défaut) à laquelle l'image est ramenée avant le réseau.
Si le modèle est absent, la détection en direct retombe sur la méthode OpenCV.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

import cv2
import numpy as np

from .. import config
from ..image_processing import yolo_crowns

MODEL_FILE = config.MODELS_DIR / "couronnes_sat_yolo11n.onnx"
MODEL_CARD = config.MODELS_DIR / "couronnes_sat_yolo11n.json"
NMS_IOU = 0.5           # valeur par défaut si la fiche du modèle ne donne pas nms_iou
MAX_DET = 1000          # une tuile de 250 m peut contenir plusieurs centaines d'oliviers
PAD = 114
WEAK_CONF = 0.03        # détections faibles : ne font pas un arbre, mais empêchent de signaler un emplacement vide


@dataclass
class SatYolo:
    session: object
    threshold: float
    tile: int
    size: int
    gsd_m: float = 0.5
    nms_iou: float = NMS_IOU
    arch: str = "YOLO11n"

    @property
    def name(self) -> str:
        return f"{self.arch} satellite (0,5 m)"


def load_model(threads: int) -> SatYolo | None:
    if not MODEL_FILE.exists() or not MODEL_CARD.exists():
        return None
    import onnxruntime as ort
    card = json.loads(MODEL_CARD.read_text(encoding="utf-8"))
    if hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest() != card["sha256"]:
        raise RuntimeError("Le fichier ONNX du détecteur satellite ne correspond pas au modèle évalué.")
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    session = ort.InferenceSession(str(MODEL_FILE), sess_options=so, providers=["CPUExecutionProvider"])
    # échelle d'entrée : l'image est agrandie comme si son pixel faisait `echelle_entree_m` (0,30 m : choisie sur les
    # blocs Wayback val des Pouilles, où les couronnes Esri à 0,5 m sont trop petites et floues pour le réseau)
    return SatYolo(session, float(card["seuil_score"]), int(card["tuile_px"]), int(card["entree_px"]),
                   gsd_m=float(card.get("echelle_entree_m", card.get("gsd_m", 0.5))),
                   nms_iou=float(card.get("nms_iou", NMS_IOU)), arch=card.get("architecture", "YOLO11n"))


def _letterbox(rgb: np.ndarray, size: int):
    h, w = rgb.shape[:2]
    r = min(size / h, size / w)
    nw, nh = max(round(w * r), 1), max(round(h * r), 1)
    im = cv2.resize(np.ascontiguousarray(rgb), (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w, h) else rgb
    top, left = round((size - nh) / 2 - 0.1), round((size - nw) / 2 - 0.1)
    im = cv2.copyMakeBorder(np.ascontiguousarray(im), top, size - nh - top, left, size - nw - left,
                            cv2.BORDER_CONSTANT, value=(PAD, PAD, PAD))
    return np.ascontiguousarray(im.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0, r, left, top


def _postprocess(output: np.ndarray, r: float, left: int, top: int, shape, conf: float, iou: float = NMS_IOU):
    p = output[0].T
    p = p[p[:, 4] >= conf]
    if not len(p):
        return np.zeros((0, 4)), np.zeros(0)
    b = np.c_[p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2]
    k = yolo_crowns.nms(b, p[:, 4], iou)[:MAX_DET]
    b = (b[k] - [left, top, left, top]) / r
    h, w = shape
    b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
    b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
    return b, p[k, 4]


def detect(model: SatYolo, rgb: np.ndarray, gsd_m: float, conf: float | None = None) -> list[dict]:
    """rgb (H, W, 3) ; couronnes en pixels de l'image d'entrée (centre, boîte, surface de l'ellipse inscrite, score).

    `conf` : seuil de score (par défaut celui de la fiche du modèle, choisi sur la Validation)."""
    conf = model.threshold if conf is None else conf
    scale = gsd_m / model.gsd_m                     # remise à l'échelle d'entraînement (0,5 m/px)
    img = rgb if abs(scale - 1) < 0.03 else cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    H, W = img.shape[:2]
    overlap = model.tile // 5
    step = model.tile - overlap
    xs = list(range(0, max(W - model.tile, 0) + 1, step)) or [0]
    ys = list(range(0, max(H - model.tile, 0) + 1, step)) or [0]
    if xs[-1] + model.tile < W:
        xs.append(W - model.tile)
    if ys[-1] + model.tile < H:
        ys.append(H - model.tile)
    name = model.session.get_inputs()[0].name
    B, S = [], []
    for y0 in ys:
        for x0 in xs:
            tile = img[max(y0, 0):y0 + model.tile, max(x0, 0):x0 + model.tile]
            x, r, left, top = _letterbox(tile, model.size)
            b, s = _postprocess(model.session.run(None, {name: x})[0], r, left, top, tile.shape[:2], conf, model.nms_iou)
            if len(b):
                B.append(b + [max(x0, 0), max(y0, 0)] * 2)
                S.append(s)
    if not B:
        return []
    boxes, scores = np.concatenate(B), np.concatenate(S)
    keep = yolo_crowns.nms(boxes, scores, model.nms_iou)      # doublons dans les recouvrements de tuiles
    crowns = []
    for (x1, y1, x2, y2), s in zip(boxes[keep] / scale, scores[keep]):
        crowns.append({"cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2,
                       "contour": np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float),
                       "area_px": math.pi / 4 * (x2 - x1) * (y2 - y1), "score": float(s)})
    return crowns
