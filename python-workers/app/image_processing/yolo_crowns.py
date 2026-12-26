"""Détection de couronnes par YOLO11n (ONNX) pour les images drone d'environ 1,7 cm/px.

Reprise du cœur d'inférence du projet Deep Learning : mêmes tuiles 912 x 608 px, même letterbox 640 x 640,
même NMS (IoU 0,6, 100 détections par tuile), même seuil 0,39451 et même fusion entre tuiles.
Performances mesurées sur le Test d'OliveTreeCrownsDb (un seul vol drone marocain) : F1 0,82, mAP50 0,84.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

import cv2
import numpy as np
import rasterio
from rasterio.windows import Window

from .. import config
from ..common.api_response import WorkerError

TILE_W, TILE_H = 912, 608
INPUT = 640
PAD = 114
NMS_IOU = 0.6
MAX_DET_PER_TILE = 100
CONF_MIN = 0.001
OVERLAP = 320

MODEL_FILE = config.MODELS_DIR / "couronnes_yolo11n.onnx"
MODEL_CARD = config.MODELS_DIR / "couronnes_yolo11n.json"


@dataclass
class YoloModel:
    session: object
    threshold: float
    gsd_usable_cm: tuple[float, float]


def load_model(threads: int) -> YoloModel:
    import onnxruntime as ort
    card = json.loads(MODEL_CARD.read_text(encoding="utf-8"))
    digest = hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest()
    if digest != card["sha256"]:
        raise RuntimeError("Le fichier ONNX YOLO ne correspond pas au modèle évalué.")
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    session = ort.InferenceSession(str(MODEL_FILE), sess_options=so, providers=["CPUExecutionProvider"])
    return YoloModel(session, float(card["seuil_score"]), tuple(card["gsd_utilisable_cm"]))


def tile_grid(w: int, h: int, overlap: int = OVERLAP) -> list[tuple[int, int, int, int]]:
    def axis(n, t):
        if n <= t:
            return [(0, n)]
        step = t - overlap
        k = math.ceil((n - t) / step) + 1
        starts = sorted({min(round(i * (n - t) / (k - 1)), n - t) for i in range(k)})
        return [(s, t) for s in starts]
    return [(x, y, tw, th) for (y, th) in axis(h, TILE_H) for (x, tw) in axis(w, TILE_W)]


def letterbox(rgb: np.ndarray):
    h, w = rgb.shape[:2]
    r = min(INPUT / h, INPUT / w)
    nw, nh = max(round(w * r), 1), max(round(h * r), 1)
    dw, dh = (INPUT - nw) / 2, (INPUT - nh) / 2
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    im = rgb if (w, h) == (nw, nh) else cv2.resize(np.ascontiguousarray(rgb), (nw, nh), interpolation=cv2.INTER_LINEAR)
    im = cv2.copyMakeBorder(np.ascontiguousarray(im), top, bottom, left, right, cv2.BORDER_CONSTANT, value=(PAD, PAD, PAD))
    return np.ascontiguousarray(im.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0, (h, w)


def iou_matrix(a, b):
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b))), np.zeros((len(a), len(b))), np.zeros(len(a)), np.zeros(len(b))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + ab[None, :] - inter, 1e-9), inter, aa, ab


def nms(boxes, scores, iou_max):
    order = np.argsort(-scores, kind="stable")
    keep = []
    while len(order):
        i = order[0]
        keep.append(i)
        if len(order) == 1:
            break
        m = iou_matrix(boxes[i:i + 1], boxes[order[1:]])[0]
        order = order[1:][m[0] <= iou_max]
    return np.array(keep, dtype=int)


def postprocess(output: np.ndarray, tile_shape):
    p = output[0].T
    p = p[p[:, 4] > CONF_MIN]
    if not len(p):
        return np.zeros((0, 4)), np.zeros(0)
    b = np.c_[p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2]
    s = p[:, 4]
    k = nms(b, s, NMS_IOU)[:MAX_DET_PER_TILE]
    b, s = b[k], s[k]
    h, w = tile_shape
    gain = min(INPUT / h, INPUT / w)
    nh, nw = max(round(h * gain), 1), max(round(w * gain), 1)
    gx, gy = nw / w, nh / h
    padx, pady = round((INPUT - nw) / 2 - 0.1), round((INPUT - nh) / 2 - 0.1)
    b = (b - [padx, pady, padx, pady]) / [gx, gy, gx, gy]
    b[:, [0, 2]] = b[:, [0, 2]].clip(0, w); b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
    return b.astype(np.float64), s.astype(np.float64)


def merge_tiles(boxes, scores, tile_ids, cut, iou_min=0.5, ios_min=0.6):
    """Fusion entre tuiles : on garde d'abord les détections non coupées par un bord, puis par score décroissant."""
    if not len(boxes):
        return np.zeros(0, dtype=int)
    order = np.lexsort((-scores, cut.astype(int)))
    keep = []
    for i in order:
        if keep:
            g = np.array(keep)
            m, inter, ai, ag = iou_matrix(boxes[i:i + 1], boxes[g])
            ios = inter[0] / np.maximum(np.minimum(ai[0], ag), 1e-9)
            other_tile = tile_ids[g] != tile_ids[i]
            fragments = (tile_ids[g] == tile_ids[i]) & cut[g] & cut[i]
            if (other_tile & ((m[0] >= iou_min) | (ios >= ios_min))).any() or (fragments & (ios >= ios_min)).any():
                continue
        keep.append(i)
    return np.array(sorted(keep), dtype=int)


def detect(model: YoloModel, path, bands, window: Window, gsd_m: float) -> list[dict]:
    """Détecte les couronnes dans la fenêtre ; centres et contours en pixels de l'image entière."""
    gsd_cm = gsd_m * 100
    if not (model.gsd_usable_cm[0] <= gsd_cm <= model.gsd_usable_cm[1]):
        raise WorkerError(422, "INCOMPATIBLE_RESOLUTION",
                          f"Résolution {gsd_cm:.2f} cm/px hors de la plage du modèle YOLO "
                          f"({model.gsd_usable_cm[0]}-{model.gsd_usable_cm[1]} cm/px).")
    W, H = int(window.width), int(window.height)
    B, S, T, C = [], [], [], []
    with rasterio.open(path) as ds:
        for k, (x0, y0, w, h) in enumerate(tile_grid(W, H)):
            win = Window(window.col_off + x0, window.row_off + y0, w, h)
            rgb = np.ascontiguousarray(np.moveaxis(ds.read(list(bands), window=win), 0, -1))
            x, shape_ = letterbox(rgb)
            b, s = postprocess(model.session.run(None, {model.session.get_inputs()[0].name: x})[0], shape_)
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
    k = scores >= model.threshold
    boxes, scores, tids, cut = boxes[k], scores[k], tids[k], cut[k]
    g = merge_tiles(boxes, scores, tids, cut)
    crowns = []
    for (x1, y1, x2, y2), s in zip(boxes[g] + [window.col_off, window.row_off] * 2, scores[g]):
        contour = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float64)
        # couronne assimilée à l'ellipse inscrite dans la boîte
        crowns.append({"cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2, "contour": contour,
                       "area_px": math.pi / 4 * (x2 - x1) * (y2 - y1), "score": float(s)})
    return crowns
