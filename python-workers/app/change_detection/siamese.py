"""Siamese CNN v2 (ensemble de 5 graines, ONNX) : disparition apparente d'une couronne entre deux dates.

Reprise du cœur d'inférence du projet Deep Learning (scripts/olv6_inference.py) sans dépendre de PyTorch :
la normalisation, le seuil et les garde-fous sont lus dans models/siamese_v2.json, exporté depuis le checkpoint.
Contrôle : sur le Test OQDS, les scores sont identiques à ceux de l'étude (voir tests/test_siamese_reference.py).

Garde-fous calibrés sur la Validation OQDS :
  G1 image non exploitable (trop de pixels noirs), G2 bloc de 250 m atypique (écart de luminosité),
  G4 lot suspendu (taux d'alerte hors de la plage observée), G5 recalage douteux (décalage > 1 px).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import cv2
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window

from .. import config
from ..common.api_response import WorkerError
from ..common.raster import apply

CARD = config.MODELS_DIR / "siamese_v2.json"
# Variante entraînée avec une augmentation qui simule le rendu Esri World Imagery (comparaison de dates en direct) :
# même architecture, mêmes entrées ; sa normalisation par patch est dans le graphe ONNX (carte : moyenne 0, écart 1).
ESRI_CARD = "siamese_esri.json"

DECISIONS = {
    "alerte_forte": "STRONG_ALERT",
    "alerte_a_verifier": "ALERT_TO_VERIFY",
    "pas_d_alerte": "NO_ALERT",
    "recalage_douteux": "DOUBTFUL_REGISTRATION",
    "bloc_atypique": "ATYPICAL_BLOCK",
    "image_non_exploitable": "IMAGE_UNUSABLE",
    "lot_suspendu": "BATCH_SUSPENDED",
}
RELIABLE = {"STRONG_ALERT", "ALERT_TO_VERIFY", "NO_ALERT"}


@dataclass
class SiameseModel:
    sessions: list
    mean: np.ndarray
    std: np.ndarray
    card: dict

    @property
    def threshold(self) -> float:
        return float(self.card["seuil"])


def load_model(threads: int, card: str | None = None) -> SiameseModel:
    """Ensemble décrit par la carte `card` du dossier des modèles (par défaut celle du Siamese v2)."""
    import onnxruntime as ort
    card = json.loads((CARD if card is None else config.MODELS_DIR / card).read_text(encoding="utf-8"))
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    sessions = []
    for name, digest in card["fichiers"].items():
        path = config.MODELS_DIR / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} ne correspond pas au modèle évalué.")
        sessions.append(ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"]))
    mean = np.array(card["normalisation"]["mean"], np.float32).reshape(1, 3, 1, 1)
    std = np.array(card["normalisation"]["std"], np.float32).reshape(1, 3, 1, 1)
    return SiameseModel(sessions, mean, std, card)


# ------------------------------------------------------------------------------------------- images
def gray(rgb):
    return (0.299 * rgb[..., 0, :, :] + 0.587 * rgb[..., 1, :, :] + 0.114 * rgb[..., 2, :, :]).astype(np.float32)


def windows(rgb, rows, cols, size, dr=None, dc=None):
    h, w = rgb.shape[1:]
    half = size // 2
    off = np.arange(-half, half)
    dr = np.zeros(len(rows), int) if dr is None else dr
    dc = np.zeros(len(rows), int) if dc is None else dc
    out = np.empty((len(rows), 3, size, size), np.uint8)
    for lo in range(0, len(rows), 4096):
        sl = slice(lo, lo + 4096)
        r = np.clip((rows[sl] + dr[sl])[:, None, None] + off[None, :, None], 0, h - 1)
        c = np.clip((cols[sl] + dc[sl])[:, None, None] + off[None, None, :], 0, w - 1)
        out[sl] = rgb[:, r, c].transpose(1, 0, 2, 3)
    return out


def phase_shift(a, b):
    """Décalage (dy, dx) qui superpose la date finale b à la date initiale a, et hauteur du pic de corrélation."""
    han = np.outer(np.hanning(a.shape[-1]), np.hanning(a.shape[-1])).astype(np.float32)
    A = np.fft.fft2((a - a.mean((1, 2), keepdims=True)) * han)
    B = np.fft.fft2((b - b.mean((1, 2), keepdims=True)) * han)
    R = A * np.conj(B); R /= np.abs(R) + 1e-9
    c = np.fft.ifft2(R).real
    n = c.shape[-1]
    flat = c.reshape(len(c), -1).argmax(1)
    py, px = np.unravel_index(flat, (n, n))

    def sub(p, axis):
        i = np.arange(len(c))
        if axis == 0:
            l, m, r = c[i, (p - 1) % n, px], c[i, p, px], c[i, (p + 1) % n, px]
        else:
            l, m, r = c[i, py, (p - 1) % n], c[i, py, p], c[i, py, (p + 1) % n]
        den = l - 2 * m + r
        return np.where(np.abs(den) > 1e-9, 0.5 * (l - r) / den, 0.0)
    dy = py + sub(py, 0); dx = px + sub(px, 1)
    dy = np.where(dy > n / 2, dy - n, dy); dx = np.where(dx > n / 2, dx - n, dx)
    return -dy, -dx, c.reshape(len(c), -1).max(1)


def reference_grid(path, res):
    with rasterio.open(path) as src:
        if src.crs is None or not src.crs.is_projected:
            raise WorkerError(422, "INCOMPATIBLE_CRS", "L'image initiale doit être dans un CRS projeté en mètres (UTM...).")
        b = src.bounds
        w, h = int(np.ceil((b.right - b.left) / res)), int(np.ceil((b.top - b.bottom) / res))
        return {"crs": src.crs, "transform": Affine(res, 0, b.left, 0, -res, b.top), "width": w, "height": h}


def read_aligned(path, bands, ref, win):
    (r0, r1), (c0, c1) = win
    with rasterio.open(path) as src:
        if src.dtypes[0] != "uint8":
            raise WorkerError(422, "INCOMPATIBLE_RADIOMETRY", "Le Siamese v2 n'accepte que des images 8 bits.")
        with WarpedVRT(src, crs=ref["crs"], transform=ref["transform"], width=ref["width"],
                       height=ref["height"], resampling=Resampling.bilinear) as vrt:
            return vrt.read(list(bands), window=Window(c0, r0, c1 - c0, r1 - r0))


def patches_at(model: SiameseModel, rgb: np.ndarray, pts: np.ndarray, gsd_m: float) -> np.ndarray:
    """Patches uint8 (n, 3, 32, 32) d'une image RGB (H, W, 3) en mémoire, centrés sur des positions (colonne, ligne)
    en pixels. L'image est d'abord ramenée à la résolution du modèle (0,5 m) si la sienne en diffère de plus de 3 %."""
    res = float(model.card["resolution_m"])
    scale = gsd_m / res
    if abs(scale - 1) >= 0.03:
        rgb = cv2.resize(np.ascontiguousarray(rgb), None, fx=scale, fy=scale,
                         interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        pts = np.asarray(pts, float) * scale
    pts = np.asarray(pts, float).reshape(-1, 2)
    if not len(pts):
        return np.zeros((0, 3, model.card["patch_px"], model.card["patch_px"]), np.uint8)
    rows, cols = np.floor(pts[:, 1] + 1e-4).astype(int), np.floor(pts[:, 0] + 1e-4).astype(int)
    return windows(np.ascontiguousarray(rgb).transpose(2, 0, 1), rows, cols, model.card["patch_px"])


def black_fraction(p0: np.ndarray, p1: np.ndarray) -> np.ndarray:
    """G1 : part de pixels noirs (sans image) du plus touché des deux patches."""
    return np.maximum((p0.sum(1) == 0).mean((1, 2)), (p1.sum(1) == 0).mean((1, 2)))


def luminance_change(p0: np.ndarray, p1: np.ndarray) -> np.ndarray:
    """G2 : écart de luminosité moyenne (niveaux de gris 0-255) entre les deux patches, date finale moins initiale."""
    w = np.array([0.299, 0.587, 0.114], np.float32).reshape(1, 3, 1, 1)
    return (p1 * w).sum(1).mean((1, 2)) - (p0 * w).sum(1).mean((1, 2))


def score(model: SiameseModel, p0: np.ndarray, p1: np.ndarray) -> np.ndarray:
    """Moyenne des sigmoïdes des 5 modèles pour des patches uint8 (n, 3, 32, 32)."""
    out = []
    for lo in range(0, len(p0), 2048):
        u = ((p0[lo:lo + 2048].astype(np.float32) / 255 - model.mean) / model.std).astype(np.float32)
        v = ((p1[lo:lo + 2048].astype(np.float32) / 255 - model.mean) / model.std).astype(np.float32)
        out.append(np.mean([1 / (1 + np.exp(-s.run(None, {"patch_2019": u, "patch_2021": v})[0]))
                            for s in model.sessions], 0))
    return np.concatenate(out).ravel() if out else np.empty(0, np.float32)


# ------------------------------------------------------------------------------------------- comparaison
def compare(model: SiameseModel, before: dict, after: dict, xs: np.ndarray, ys: np.ndarray) -> tuple[pd.DataFrame, dict]:
    """Compare deux acquisitions aux positions (xs, ys) exprimées dans le CRS de l'image initiale.

    before / after : {"path", "bands"}. Renvoie une ligne par position (même ordre) et un résumé du lot."""
    card = model.card
    res, patch, block_m = card["resolution_m"], card["patch_px"], card["bloc_m"]
    reg_win, peak_min = card["G5"]["fenetre_px"], card["G5"]["pic_min"]
    ref = reference_grid(before["path"], res)

    cols, rows = apply(~ref["transform"], xs, ys)
    t = pd.DataFrame({"x": xs, "y": ys, "row": np.floor(rows + 1e-4).astype(int), "col": np.floor(cols + 1e-4).astype(int)})
    inside = ((t.row >= patch // 2) & (t.col >= patch // 2)
              & (t.row < ref["height"] - patch // 2) & (t.col < ref["width"] - patch // 2))
    t["inside"] = inside
    if not inside.any():
        raise WorkerError(422, "TREES_OUTSIDE_IMAGE", "Aucun arbre n'est dans l'emprise de l'image initiale.")
    d = t[inside].copy()

    m = reg_win // 2 + 8
    win = ((max(0, d.row.min() - m), min(ref["height"], d.row.max() + m)),
           (max(0, d.col.min() - m), min(ref["width"], d.col.max() + m)))
    r0 = read_aligned(before["path"], before["bands"], ref, win)
    r1 = read_aligned(after["path"], after["bands"], ref, win)
    rr, cc = d.row.to_numpy() - win[0][0], d.col.to_numpy() - win[1][0]
    d["bloc"] = np.floor(d.x / block_m).astype(int).astype(str) + "_" + np.floor(d.y / block_m).astype(int).astype(str)

    # G5 : recalage contrôlé sur l'arbre le plus central de chaque bloc
    reg = []
    pos = {k: i for i, k in enumerate(d.index)}
    for bloc, g in d.groupby("bloc"):
        cx, cy = g.x.mean(), g.y.mean()
        i = pos[g.index[np.argmin((g.x - cx) ** 2 + (g.y - cy) ** 2)]]
        dy, dx, pk = phase_shift(gray(windows(r0, rr[[i]], cc[[i]], reg_win)), gray(windows(r1, rr[[i]], cc[[i]], reg_win)))
        reg.append({"bloc": bloc, "dy": float(dy[0]), "dx": float(dx[0]), "pic": float(pk[0])})
    d = d.join(pd.DataFrame(reg).set_index("bloc"), on="bloc")
    d["G5"] = (d.pic >= peak_min) & (np.hypot(d.dy, d.dx) > card["G5"]["decalage_max_px"])

    p0, p1 = windows(r0, rr, cc, patch), windows(r1, rr, cc, patch)
    del r0, r1
    d["score"] = score(model, p0, p1)

    d["dlum"] = luminance_change(p0, p1)
    d["G1"] = black_fraction(p0, p1) > card["G1_noir_max"]
    lo, hi = card["G2_dlum_bloc"]
    med = d.groupby("bloc").dlum.median()
    d["G2"] = d.bloc.map((med < lo) | (med > hi))
    thr, strong = model.threshold, card["bande_G3"][1]
    rate = float((d.score >= thr).mean())
    suspended = not (card["G4_taux_alerte_lot"][0] <= rate <= card["G4_taux_alerte_lot"][1])

    dec = np.where(d.score >= strong, "alerte_forte", np.where(d.score >= thr, "alerte_a_verifier", "pas_d_alerte"))
    dec = np.where(d.G5, "recalage_douteux", dec)
    dec = np.where(d.G2, "bloc_atypique", dec)
    dec = np.where(d.G1, "image_non_exploitable", dec)
    d["decision"] = "lot_suspendu" if suspended else dec
    d["exg_before"] = _disc_exg(p0)
    d["exg_after"] = _disc_exg(p1)

    t = t.join(d[["score", "decision", "exg_before", "exg_after"]])
    summary = {"trees": int(inside.sum()), "outside": int((~inside).sum()), "alertRate": rate, "suspended": bool(suspended)}
    return t, summary


def _disc_exg(patches: np.ndarray, radius_px: int = 4) -> np.ndarray:
    """Indice de verdure RGB moyen dans un disque de 2 m autour de l'arbre (centre du patch)."""
    n = patches.shape[-1]
    yy, xx = np.mgrid[:n, :n]
    disc = (yy - n // 2) ** 2 + (xx - n // 2) ** 2 <= radius_px ** 2
    p = patches.astype(np.float32)
    s = p.sum(1) + 1e-6
    exg = (2 * p[:, 1] - p[:, 0] - p[:, 2]) / s
    return exg[:, disc].mean(1)
