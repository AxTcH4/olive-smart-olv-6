"""Détecteur de couronnes d'olivier v4 pour images et vidéos de drone (module autonome, à intégrer dans app/live).

Même API que drone_v2 / drone_v3 (load_model, detect_frame, process_video_frame, VideoTracker, to_crowns). Ajouts v4 :
  - modèle à deux classes (0 = couronne d'olivier, 1 = autre arbre) : détection des arbres sans distinction de
    classe (NMS commune), puis on ne garde que les arbres dont la classe la plus probable est « olivier » ; un pin ou
    un chêne détecté comme « autre arbre » efface ainsi la fausse alerte olivier au même endroit ;
  - passes à plusieurs échelles facultatives (`echelles_passes`, par ex. (1,0, 1,6) pour les petits arbres), boîtes
    regroupées ;
  - candidats de l'échelle automatique réglables dans la fiche (`echelle_candidats`) pour tenir le budget CPU.
  Avec une fiche v2 ou v3 (modèle à une classe, sans ces clés), le comportement est celui de la v2 / v3.

Ajouts v3 (toujours valables) :
  - échelle automatique affinée (une seconde mesure de la taille des couronnes à l'échelle retenue) ;
  - augmentation au test facultative (miroir horizontal, boîtes fusionnées) ;
  - fusion des couronnes coupées en deux boîtes (deux boîtes voisines dont l'union a la taille d'une couronne) ;
  - identités des pistes exposées à chaque image (mesures de suivi IDF1 / MOTA).

Description de la v2 (toujours valable) :

Trois ajouts par rapport à drone.detect_crowns (v1) :
  1. échelle automatique quand la résolution au sol est inconnue (vidéo sans télémétrie, appareil inconnu) :
     l'image est essayée à quelques échelles sur une vignette réduite, et l'on garde l'échelle où la taille médiane
     des couronnes détectées tombe dans la plage vue à l'entraînement ;
  2. même tuilage 912 x 608 / letterbox 640 / NMS / fusion entre tuiles que la v1 (sorties comparables) ;
  3. suivi vidéo (VideoTracker) : chaque image est recalée sur la précédente (points SIFT, homographie RANSAC, sol
     supposé plan en vue verticale) ; les couronnes sont projetées dans le repère de la première image et associées
     aux arbres déjà vus (affectation hongroise sur la distance au sol rapportée au rayon de couronne), de sorte
     qu'un arbre vu sur plusieurs images n'est compté qu'une fois.

Dépendances : numpy, opencv-python (SIFT inclus depuis 4.4), scipy, onnxruntime.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

TILE_W, TILE_H = 912, 608
INPUT = 640
PAD = 114
NMS_IOU = 0.6
MAX_DET_PER_TILE = 100
CONF_MIN = 0.001
OVERLAP = 320
EDGE = 2.0


# --------------------------------------------------------------------------- cœur d'inférence (identique à la v1)
def tile_grid(w: int, h: int, overlap: int = OVERLAP, tw: int = TILE_W, th: int = TILE_H):
    def axis(n, t):
        if n <= t:
            return [(0, n)]
        step = t - overlap
        k = math.ceil((n - t) / step) + 1
        starts = sorted({min(round(i * (n - t) / (k - 1)), n - t) for i in range(k)})
        return [(s, t) for s in starts]
    return [(x, y, tw_, th_) for (y, th_) in axis(h, th) for (x, tw_) in axis(w, tw)]


def letterbox(rgb: np.ndarray):
    h, w = rgb.shape[:2]
    r = min(INPUT / h, INPUT / w)
    nw, nh = max(round(w * r), 1), max(round(h * r), 1)
    dw, dh = (INPUT - nw) / 2, (INPUT - nh) / 2
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    im = rgb if (w, h) == (nw, nh) else cv2.resize(np.ascontiguousarray(rgb), (nw, nh), interpolation=cv2.INTER_LINEAR)
    im = cv2.copyMakeBorder(np.ascontiguousarray(im), top, bottom, left, right, cv2.BORDER_CONSTANT,
                            value=(PAD, PAD, PAD))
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


def postprocess(output: np.ndarray, tile_shape, nms_iou: float = NMS_IOU):
    p = output[0].T
    if p.shape[1] > 5:                                  # v4 : plusieurs classes -> arbres sans distinction, puis olivier
        best = p[:, 4:].max(1)
        p = p[best > CONF_MIN]
        if not len(p):
            return np.zeros((0, 4)), np.zeros(0)
        b = np.c_[p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2]
        k = nms(b, p[:, 4:].max(1), nms_iou)[:MAX_DET_PER_TILE]
        p, b = p[k], b[k]
        olive = p[:, 4:].argmax(1) == 0
        b, s = b[olive], p[olive, 4]
        k = s > CONF_MIN
        b, s = b[k], s[k]
        if not len(b):
            return np.zeros((0, 4)), np.zeros(0)
    else:
        p = p[p[:, 4] > CONF_MIN]
        if not len(p):
            return np.zeros((0, 4)), np.zeros(0)
        b = np.c_[p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2]
        s = p[:, 4]
        k = nms(b, s, nms_iou)[:MAX_DET_PER_TILE]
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


def detect_tiled(session, rgb: np.ndarray, threshold: float, nms_iou: float = NMS_IOU):
    """Boîtes (N, 4) et scores (N,) dans les pixels de rgb : tuiles 912 x 608, recouvrement 320 px."""
    H, W = rgb.shape[:2]
    name = session.get_inputs()[0].name
    B, S, T, C = [], [], [], []
    for k, (x0, y0, w, h) in enumerate(tile_grid(W, H)):
        x, shape_ = letterbox(rgb[y0:y0 + h, x0:x0 + w])
        b, s = postprocess(session.run(None, {name: x})[0], shape_, nms_iou)
        keep = s >= threshold
        b, s = b[keep], s[keep]
        if not len(b):
            continue
        cut = np.zeros(len(b), bool)
        if x0 > 0: cut |= b[:, 0] <= EDGE
        if y0 > 0: cut |= b[:, 1] <= EDGE
        if x0 + w < W: cut |= b[:, 2] >= w - EDGE
        if y0 + h < H: cut |= b[:, 3] >= h - EDGE
        B.append(b + [x0, y0, x0, y0]); S.append(s); T.append(np.full(len(b), k)); C.append(cut)
    if not B:
        return np.zeros((0, 4)), np.zeros(0)
    boxes, scores, tids, cut = np.concatenate(B), np.concatenate(S), np.concatenate(T), np.concatenate(C)
    g = merge_tiles(boxes, scores, tids, cut)
    return boxes[g], scores[g]


# --------------------------------------------------------------------------- échelle automatique
@dataclass
class ScaleConfig:
    target_px: float = 200.0          # taille médiane (racine de l'aire) visée pour une couronne, en px d'image analysée
    candidates: tuple = (0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)
    probe_side: int = 1824            # côté max. de la zone sondée (2 x 3 tuiles à l'échelle 1)
    min_dets: int = 3
    s_min: float = 0.2
    s_max: float = 2.5
    refine: int = 0                   # v3 : nombre de remesures de la taille des couronnes à l'échelle retenue


def estimate_scale(session, rgb: np.ndarray, threshold: float, cfg: ScaleConfig = ScaleConfig()) -> tuple[float, dict]:
    """Facteur de remise à l'échelle quand la résolution au sol est inconnue.

    Pour chaque échelle candidate, on détecte sur une zone centrale réduite et on note la taille médiane des
    couronnes (racine de l'aire de la boîte, ramenée aux pixels de l'image d'origine) et la somme des scores.
    L'échelle retenue est target_px / taille médiane, mesurée à l'échelle candidate de plus forte somme de scores.
    """
    H, W = rgb.shape[:2]
    best = None
    info = []
    for s in cfg.candidates:
        side = cfg.probe_side / s                     # côté de la zone d'origine qui donne probe_side px à l'échelle s
        cw, ch = min(W, int(side)), min(H, int(side * 2 / 3) if W >= H else int(side))
        x0, y0 = (W - cw) // 2, (H - ch) // 2
        crop = rgb[y0:y0 + ch, x0:x0 + cw]
        img = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        if min(img.shape[:2]) < 64:
            continue
        b, sc = detect_tiled(session, img, threshold)
        if len(b) < cfg.min_dets:
            info.append({"scale": s, "n": int(len(b))})
            continue
        size = float(np.median(np.sqrt((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])))) / s
        density = float(sc.sum()) / (crop.shape[0] * crop.shape[1] / 1e6)
        info.append({"scale": s, "n": int(len(b)), "sizePx": round(size, 1), "scoreDensity": round(density, 2)})
        if best is None or density > best[0]:
            best = (density, size, s)
    if best is None:
        return 1.0, {"probes": info, "chosen": 1.0}
    s_star = float(np.clip(cfg.target_px / best[1], cfg.s_min, cfg.s_max))
    for _ in range(cfg.refine):                       # v3 : remesure à l'échelle retenue (taille proche de la cible,
        side = cfg.probe_side / s_star                # là où le modèle mesure le mieux les couronnes)
        cw, ch = min(W, int(side)), min(H, int(side * 2 / 3) if W >= H else int(side))
        x0, y0 = (W - cw) // 2, (H - ch) // 2
        img = cv2.resize(rgb[y0:y0 + ch, x0:x0 + cw], None, fx=s_star, fy=s_star,
                         interpolation=cv2.INTER_AREA if s_star < 1 else cv2.INTER_LINEAR)
        b, sc = detect_tiled(session, img, threshold)
        if len(b) < cfg.min_dets:
            break
        size = float(np.median(np.sqrt((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])))) / s_star
        info.append({"scale": round(s_star, 3), "n": int(len(b)), "sizePx": round(size, 1), "refine": True})
        s_star = float(np.clip(cfg.target_px / size, cfg.s_min, cfg.s_max))
    return s_star, {"probes": info, "chosen": round(s_star, 3)}


def merge_split(boxes: np.ndarray, scores: np.ndarray, max_union: float = 1.25, max_gap: float = 0.15,
                min_ref: int = 5):
    """v3 : fusionne deux boîtes voisines qui forment ensemble une seule couronne (gros arbre coupé en deux).

    Critères (ref = taille médiane des couronnes de l'image, racine de l'aire) : les deux boîtes se touchent ou se
    recouvrent (écart <= max_gap x ref), chacune est plus petite que ref, et la boîte union a une taille (racine de
    l'aire) <= max_union x ref et un rapport largeur / hauteur entre 0,6 et 1,6. La paire la plus petite fusionne
    d'abord ; une boîte ne fusionne qu'une fois. Désactivé s'il y a moins de min_ref boîtes (ref peu fiable).
    """
    n = len(boxes)
    if n < max(min_ref, 2) or max_union <= 0:
        return boxes, scores
    size = np.sqrt((boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]))
    ref = float(np.median(size))
    cand = []
    for i in range(n):
        for j in range(i + 1, n):
            if size[i] >= ref or size[j] >= ref:
                continue
            gx = max(boxes[i, 0], boxes[j, 0]) - min(boxes[i, 2], boxes[j, 2])
            gy = max(boxes[i, 1], boxes[j, 1]) - min(boxes[i, 3], boxes[j, 3])
            if max(gx, gy) > max_gap * ref:
                continue
            u = np.r_[np.minimum(boxes[i, :2], boxes[j, :2]), np.maximum(boxes[i, 2:], boxes[j, 2:])]
            uw, uh = u[2] - u[0], u[3] - u[1]
            su = float(np.sqrt(uw * uh))
            if su <= max_union * ref and 0.6 <= uw / max(uh, 1e-9) <= 1.6:
                cand.append((su, i, j, u))
    if not cand:
        return boxes, scores
    used, new_b, new_s = set(), [], []
    for su, i, j, u in sorted(cand, key=lambda c: c[0]):
        if i in used or j in used:
            continue
        used |= {i, j}
        new_b.append(u); new_s.append(max(scores[i], scores[j]))
    keep = [k for k in range(n) if k not in used]
    return np.r_[boxes[keep], np.array(new_b)].reshape(-1, 4), np.r_[scores[keep], np.array(new_s)]


def _fuse(bl, sl, passes, iou_min=0.55):
    """Regroupe les boîtes de plusieurs passes (IoU >= iou_min) ; score = somme / nombre de passes."""
    B, S = np.concatenate(bl), np.concatenate(sl)
    if not len(B):
        return np.zeros((0, 4)), np.zeros(0)
    order = np.argsort(-S)
    used = np.zeros(len(B), bool)
    ob, os_ = [], []
    for i in order:
        if used[i]:
            continue
        m = iou_matrix(B[i:i + 1], B)[0][0]
        g = np.nonzero((m >= iou_min) & ~used)[0]
        used[g] = True
        ob.append((B[g] * S[g, None]).sum(0) / S[g].sum()); os_.append(min(S[g].sum() / passes, 1.0))
    return np.array(ob), np.array(os_)


def _union(bl, sl, iou_max=0.5, ios_max=0.7):
    """v4 : réunion de passes à plusieurs échelles ; une boîte est gardée si elle ne recouvre pas (IoU > iou_max ou
    intersection / plus petite aire > ios_max) une boîte de meilleur score déjà gardée."""
    B, S = np.concatenate(bl), np.concatenate(sl)
    if not len(B):
        return np.zeros((0, 4)), np.zeros(0)
    keep = []
    for i in np.argsort(-S, kind="stable"):
        if keep:
            g = np.array(keep)
            m, inter, ai, ag = iou_matrix(B[i:i + 1], B[g])
            ios = inter[0] / np.maximum(np.minimum(ai[0], ag), 1e-9)
            if (m[0] > iou_max).any() or (ios > ios_max).any():
                continue
        keep.append(i)
    return B[keep], S[keep]


def detect_frame(session, rgb: np.ndarray, threshold: float, scale: float | None = None,
                 cfg: ScaleConfig = ScaleConfig(), nms_iou: float = NMS_IOU, tta: bool = False,
                 merge: tuple | None = None, passes: tuple = (1.0,)) -> dict:
    """Détection sur une image entière : échelle donnée (gsd connu) ou estimée ; boîtes en pixels d'origine.

    tta : ajoute une passe sur l'image en miroir horizontal (boîtes regroupées, score moyen des deux passes,
    seuil appliqué après regroupement). merge : (max_union, max_gap) de merge_split, None = pas de fusion.
    passes (v4) : multiplicateurs de l'échelle retenue ; plusieurs passes sont réunies par _union.
    """
    info = {}
    if scale is None:
        scale, info = estimate_scale(session, rgb, threshold, cfg)
    if len(passes) > 1:
        bl, sl = [], []
        for m in passes:
            d = detect_frame(session, rgb, threshold, scale * m, cfg, nms_iou, tta, None, (1.0,))
            bl.append(d["boxes"]); sl.append(d["scores"])
        b, s = _union(bl, sl)
        if merge is not None and len(b):
            b, s = merge_split(b, s, *merge)
        return {"boxes": b, "scores": s, "scale": scale, "scaleInfo": info}
    img = rgb if abs(scale - 1) < 0.02 else cv2.resize(
        rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    if tta:
        w = img.shape[1]
        low = max(threshold / 2, CONF_MIN)
        b1, s1 = detect_tiled(session, img, low, nms_iou)
        b2, s2 = detect_tiled(session, np.ascontiguousarray(img[:, ::-1]), low, nms_iou)
        if len(b2):
            b2 = b2.copy(); b2[:, [0, 2]] = w - b2[:, [2, 0]]
        b, s = _fuse([b1, b2], [s1, s2], 2)
        k = s >= threshold
        b, s = b[k], s[k]
    else:
        b, s = detect_tiled(session, img, threshold, nms_iou)
    if merge is not None and len(b):
        b, s = merge_split(b, s, *merge)
    return {"boxes": b / scale, "scores": s, "scale": scale, "scaleInfo": info}


# --------------------------------------------------------------------------- suivi vidéo : un arbre compté une fois
@dataclass
class TrackerConfig:
    feat_side: int = 1280          # côté max. de l'image réduite pour les points SIFT
    min_inliers: int = 25          # en dessous : recalage refusé
    gate_fraction: float = 0.45    # rayon d'association = gate_fraction x espacement médian des arbres
    merge_fraction: float = 0.5    # fusion de deux pistes proches rarement vues ensemble
    cover_margin: float = 0.04     # marge intérieure (fraction du côté) pour compter qu'un arbre était dans l'image
    min_view_ratio: float = 1 / 3  # piste confirmée : vue sur au moins 1/3 des images qui la couvraient
    refine: bool = True            # recalage fin par les couronnes déjà connues (dérive de l'homographie)
    min_visible: float = 0.6       # couronne coupée : crée une piste si son petit côté >= 0,6 x couronne entière


@dataclass
class VideoTracker:
    """Suivi des couronnes dans une vidéo ou une suite de photos verticales, sans GPS.

    Repère « carte » = pixels de la première image. Chaque image est recalée sur la précédente (SIFT + homographie
    RANSAC), puis finement sur les arbres déjà connus (translation médiane des paires proches). Les centres des boîtes
    sont projetés dans la carte et associés aux pistes (méthode hongroise, rayon proportionnel à l'espacement des
    arbres). Une piste est confirmée si elle est détectée sur au moins un tiers des images qui la couvraient ; deux
    pistes très proches rarement détectées ensemble sont fusionnées (même arbre vu en deux boîtes ou recalage imparfait).
    """
    cfg: TrackerConfig = field(default_factory=TrackerConfig)
    tracks: list = field(default_factory=list)          # dict: p (complex), obs [(frame, complex)], cover, score
    frames: int = 0
    H_map: np.ndarray | None = None
    prev_feat: tuple | None = None
    spacing: list = field(default_factory=list)
    segments: int = 1
    last: dict = field(default_factory=dict)
    next_id: int = 0                                     # v3 : identité stable de chaque piste
    alias: dict = field(default_factory=dict)            # v3 : piste fusionnée -> piste gardée

    def _features(self, rgb):
        h, w = rgb.shape[:2]
        f = min(1.0, self.cfg.feat_side / max(h, w))
        g = cv2.cvtColor(cv2.resize(rgb, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else rgb,
                         cv2.COLOR_RGB2GRAY)
        k, d = cv2.SIFT_create(4000).detectAndCompute(g, None)
        pts = np.float32([p.pt for p in k]) / f if k else np.zeros((0, 2), np.float32)
        return pts, d

    def _homography(self, fa, fb):
        """Homographie b -> a, ou None."""
        (pa, da), (pb, db) = fa, fb
        if da is None or db is None or len(pa) < 8 or len(pb) < 8:
            return None, 0
        m = cv2.BFMatcher().knnMatch(db, da, k=2)
        g = [x[0] for x in m if len(x) == 2 and x[0].distance < 0.75 * x[1].distance]
        if len(g) < self.cfg.min_inliers:
            return None, len(g)
        H, inl = cv2.findHomography(pb[[x.queryIdx for x in g]], pa[[x.trainIdx for x in g]], cv2.RANSAC, 4.0)
        n = int(inl.sum()) if inl is not None else 0
        return (H if n >= self.cfg.min_inliers else None), n

    def gate(self):
        return self.cfg.gate_fraction * (float(np.median(self.spacing[-30:])) if self.spacing else 200.0)

    def update(self, rgb: np.ndarray, boxes: np.ndarray, scores: np.ndarray) -> dict:
        h, w = rgb.shape[:2]
        feat = self._features(rgb)
        status = "reference"
        if self.H_map is None:
            self.H_map = np.eye(3)
        else:
            H, n = self._homography(self.prev_feat, feat)
            if H is None:                                   # perte du recalage : nouveau segment (décalé loin)
                self.segments += 1
                off = 1e6 * self.segments
                self.H_map = np.array([[1, 0, off], [0, 1, 0], [0, 0, 1]], float)
                status = f"perdu ({n} paires)"
            else:
                self.H_map = self.H_map @ H
                status = f"recalé ({n} paires)"
        self.prev_feat = feat
        k = self.frames
        self.frames += 1
        c = np.c_[(boxes[:, 0] + boxes[:, 2]) / 2, (boxes[:, 1] + boxes[:, 3]) / 2] if len(boxes) else np.zeros((0, 2))
        # couronnes coupées par le bord : leur centre est décalé. Elles prolongent une piste existante mais n'en
        # créent une que si au moins min_visible de la taille d'une couronne entière est dans l'image.
        e = 0.004 * max(h, w)
        partial = np.zeros(len(boxes), bool); weak = np.zeros(len(boxes), bool)
        if len(boxes):
            partial = (boxes[:, 0] <= e) | (boxes[:, 1] <= e) | (boxes[:, 2] >= w - e) | (boxes[:, 3] >= h - e)
            bw, bh = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
            ref = float(np.median(np.sqrt(bw * bh)[~partial])) if (~partial).sum() >= 3 else float(np.median(np.sqrt(bw * bh)))
            weak = partial & (np.minimum(bw, bh) < self.cfg.min_visible * ref)
        if len(c) >= 6:                                     # espacement des arbres mesuré dans l'image
            d = np.linalg.norm(c[:, None] - c[None], axis=2); np.fill_diagonal(d, np.inf)
            sc = np.sqrt(abs(np.linalg.det(self.H_map[:2, :2])))
            self.spacing.append(float(np.median(d.min(1))) * sc)
        P = cv2.perspectiveTransform(c.reshape(-1, 1, 2).astype(np.float64), self.H_map).reshape(-1, 2) if len(c) else c
        z = P[:, 0] + 1j * P[:, 1] if len(P) else np.zeros(0, complex)
        gate = self.gate()
        known = np.array([t["p"] for t in self.tracks], complex)
        if self.cfg.refine and len(known) >= 4 and len(z) >= 4:   # translation fine sur les arbres connus
            d = np.abs(z[:, None] - known[None])
            j = d.argmin(1); ok = d[np.arange(len(z)), j] < gate
            if ok.sum() >= 4:
                shift = complex(np.median((known[j[ok]] - z[ok]).real), np.median((known[j[ok]] - z[ok]).imag))
                if abs(shift) < gate:
                    z = z + shift
                    T = np.array([[1, 0, shift.real], [0, 1, shift.imag], [0, 0, 1]])
                    self.H_map = T @ self.H_map
        # couverture : pistes dont la position tombe à l'intérieur de cette image
        if len(known):
            Hinv = np.linalg.inv(self.H_map)
            q = cv2.perspectiveTransform(np.c_[known.real, known.imag].reshape(-1, 1, 2), Hinv).reshape(-1, 2)
            mx, my = self.cfg.cover_margin * w, self.cfg.cover_margin * h
            inside = (q[:, 0] > mx) & (q[:, 0] < w - mx) & (q[:, 1] > my) & (q[:, 1] < h - my)
            for i in np.nonzero(inside)[0]:
                self.tracks[i]["cover"] += 1
        new = 0
        matched = {}
        ids = [-1] * len(z)
        if len(known) and len(z):
            from scipy.optimize import linear_sum_assignment
            d = np.abs(z[:, None] - known[None])
            cost = np.where(d < gate, d, 1e9)
            r, cidx = linear_sum_assignment(cost)
            matched = {int(i): int(j) for i, j in zip(r, cidx) if cost[i, j] < 1e9}
        for i in range(len(z)):
            if i in matched:
                t = self.tracks[matched[i]]
                t["obs"].append((k, complex(z[i])))
                if not partial[i]:
                    t["full"].append(complex(z[i]))
                t["p"] = complex(np.mean(t["full"] if t["full"] else [o[1] for o in t["obs"]]))
                t["score"] = max(t["score"], float(scores[i]))
                ids[i] = t["id"]
            elif weak[i]:
                continue
            else:
                cover_new = 1
                self.tracks.append({"p": complex(z[i]), "obs": [(k, complex(z[i]))], "cover": cover_new,
                                    "score": float(scores[i]), "full": [] if partial[i] else [complex(z[i])],
                                    "id": self.next_id})
                ids[i] = self.next_id
                self.next_id += 1
                new += 1
        self._consolidate()
        ids = [self.resolve(i) if i >= 0 else -1 for i in ids]
        self.last = {"frame": k, "status": status, "detections": int(len(z)), "newTracks": new,
                     "uniqueTrees": self.count(), "gatePx": round(gate, 1), "ids": ids}
        return self.last

    def _consolidate(self):
        if len(self.tracks) < 2:
            return
        p = np.array([t["p"] for t in self.tracks], complex)
        d = np.abs(p[:, None] - p[None]); np.fill_diagonal(d, np.inf)
        lim = self.cfg.merge_fraction * (float(np.median(self.spacing[-30:])) if self.spacing else 200.0)
        ii, jj = np.nonzero(np.triu(d < lim))
        gone = set()
        for i, j in sorted(zip(ii, jj), key=lambda x: d[x]):
            if i in gone or j in gone:
                continue
            fa = {o[0] for o in self.tracks[i]["obs"]}; fb = {o[0] for o in self.tracks[j]["obs"]}
            if len(fa & fb) * 2 >= len(fa | fb):          # souvent détectés ensemble : deux arbres distincts
                continue
            keep, drop = (i, j) if len(fa) >= len(fb) else (j, i)
            a, b = self.tracks[keep], self.tracks[drop]
            a["obs"] += [o for o in b["obs"] if o[0] not in {x[0] for x in a["obs"]}]
            a["full"] += b["full"]
            a["p"] = complex(np.mean(a["full"] if a["full"] else [o[1] for o in a["obs"]]))
            a["cover"] = max(a["cover"], b["cover"]); a["score"] = max(a["score"], b["score"])
            self.alias[b["id"]] = a["id"]
            gone.add(drop)
        if gone:
            self.tracks = [t for k, t in enumerate(self.tracks) if k not in gone]

    def resolve(self, i: int) -> int:
        while i in self.alias:
            i = self.alias[i]
        return i

    def confirmed(self, t) -> bool:
        views = len({o[0] for o in t["obs"]})
        return t["cover"] < 3 or views >= self.cfg.min_view_ratio * t["cover"]

    def count(self) -> int:
        return sum(self.confirmed(t) for t in self.tracks)

    def trees(self) -> list[dict]:
        return [{"x": round(t["p"].real, 1), "y": round(t["p"].imag, 1), "views": len({o[0] for o in t["obs"]}),
                 "cover": t["cover"], "score": round(t["score"], 3)} for t in self.tracks if self.confirmed(t)]


# --------------------------------------------------------------------------- branchement dans app/live
@dataclass
class ModelV3:
    session: object
    threshold: float
    scale_cfg: ScaleConfig
    tta: bool = False
    merge: tuple | None = None
    tracker_cfg: TrackerConfig = field(default_factory=TrackerConfig)
    passes: tuple = (1.0,)                # v4 : multiplicateurs d'échelle des passes de détection


ModelV4 = ModelV3
ModelV2 = ModelV3                         # compatibilité avec le code écrit pour la v2


def load_model(models_dir, threads: int, name: str = "couronnes_drone_v4") -> ModelV3:
    """Charge l'ONNX et sa fiche ; refuse un fichier dont l'empreinte ne correspond pas au modèle évalué.
    Les réglages v3 (augmentation au test, fusion des couronnes coupées, suivi) sont lus dans la fiche ; une fiche v2
    (sans ces clés) donne exactement le comportement v2. v4 : candidats d'échelle (`echelle_candidats`) et passes
    (`echelles_passes`) lus dans la fiche s'ils existent."""
    import hashlib
    import json
    from pathlib import Path
    import onnxruntime as ort
    models_dir = Path(models_dir)
    card = json.loads((models_dir / f"{name}.json").read_text(encoding="utf-8"))
    onnx = models_dir / f"{name}.onnx"
    if hashlib.sha256(onnx.read_bytes()).hexdigest() != card["sha256"]:
        raise RuntimeError(f"Le fichier ONNX {name} ne correspond pas au modèle évalué.")
    so = ort.SessionOptions(); so.intra_op_num_threads = threads
    sess = ort.InferenceSession(str(onnx), sess_options=so, providers=["CPUExecutionProvider"])
    sc = ScaleConfig(target_px=float(card["cible_echelle_px"]), refine=int(card.get("echelle_remesures", 0)))
    if card.get("echelle_candidats"):
        sc.candidates = tuple(float(c) for c in card["echelle_candidats"])
    merge = card.get("fusion_couronnes_coupees")
    tcfg = TrackerConfig(**card.get("suivi", {}))
    return ModelV3(sess, float(card["seuil_score"]), sc, bool(card.get("tta_miroir", False)),
                   (float(merge["max_union"]), float(merge["max_gap"])) if merge else None, tcfg,
                   tuple(float(m) for m in card.get("echelles_passes", [1.0])))


def to_crowns(det: dict) -> list[dict]:
    """Détections au format de drone.detect_crowns (cx, cy, box, contour, area_px, score)."""
    out = []
    for (x1, y1, x2, y2), s in zip(det["boxes"], det["scores"]):
        out.append({"cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2, "box": [x1, y1, x2, y2],
                    "contour": np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float),
                    "area_px": math.pi / 4 * (x2 - x1) * (y2 - y1), "score": float(s)})
    return out


@dataclass
class VideoSession:
    id: str
    tracker: VideoTracker = field(default_factory=VideoTracker)
    scale: float | None = None
    updated: float = 0.0
    lock: object = None


_videos: dict = {}


def new_video(ttl_s: float = 3600, max_videos: int = 200) -> VideoSession:
    import threading
    import time
    import uuid
    now = time.time()
    for k in [k for k, v in _videos.items() if now - v.updated > ttl_s]:
        del _videos[k]
    if len(_videos) >= max_videos:
        del _videos[min(_videos.values(), key=lambda v: v.updated).id]
    v = VideoSession(uuid.uuid4().hex, updated=now, lock=threading.Lock())
    _videos[v.id] = v
    return v


def get_video(video_id: str) -> VideoSession:
    v = _videos.get(video_id)
    if v is None:
        raise KeyError(video_id)          # à traduire en WorkerError(404, "VIDEO_NOT_FOUND", ...) dans le routeur
    return v


def process_video_frame(model: ModelV3, video: VideoSession, rgb: np.ndarray) -> dict:
    """Une image de vidéo : détection (échelle estimée à la première image puis réutilisée) et suivi."""
    import time
    with video.lock:
        if video.tracker.frames == 0:
            video.tracker.cfg = getattr(model, "tracker_cfg", TrackerConfig())
        if video.scale is None:
            video.scale, _ = estimate_scale(model.session, rgb, model.threshold, model.scale_cfg)
        det = detect_frame(model.session, rgb, model.threshold, video.scale, model.scale_cfg,
                           tta=getattr(model, "tta", False), merge=getattr(model, "merge", None),
                           passes=getattr(model, "passes", (1.0,)))
        st = video.tracker.update(rgb, det["boxes"], det["scores"])
        video.updated = time.time()
        return {"boxes": [{"box": [round(float(v), 1) for v in b], "score": round(float(s), 3)}
                          for b, s in zip(det["boxes"], det["scores"])],
                "count": int(len(det["boxes"])), "scale": round(video.scale, 3), "status": st["status"],
                "uniqueTrees": video.tracker.count(), "trees": video.tracker.trees()}
