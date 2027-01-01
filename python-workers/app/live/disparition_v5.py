"""Disparition v5 : plus d'arbres anciens examinés et décision apprise sur des lectures d'images, avec la prise de vue
suivante quand elle existe (la disparition doit tenir).

Appelé par compare.compare_parcel quand models/disparition_v5.json est présent (sinon : compare.decide, v4).
  1. Candidats de la date ancienne (date 1) : ceux de compare.decide (détections retenues + grille de plantation),
     plus, selon la carte : les détections retenues de la prise de vue précédente (date 0) ramenées à la date 1, les
     détections faibles de la date 1 et les taches sombres de la date 1 (contraste de couronne). Les candidats
     ajoutés loin (> tolérance) de ceux de compare.decide seulement.
  2. Mesures par candidat non retrouvé à la date 2 : celles de la v4 (Siamese Esri, pic de corrélation, réseau v4,
     combinaison), présence de couronne aux deux dates, distance à la détection la plus proche, contraste et vert de
     la date 1, score YOLO à la date 1 et à la date 0 ; les mêmes mesures entre la date 1 et la date 3 (prise de vue
     suivant la date 2) quand elle existe.
  3. Probabilité : régression logistique de la carte (jeu « avec date 3 » ou « sans date 3 »), seuils de la carte.
Les sorties restent une priorité d'inspection (« disparu / à vérifier »), jamais un diagnostic.
Réglage : projet DL, scripts/disparition_v5_*.py (lectures d'images de blocs neufs, val seulement).
"""
from __future__ import annotations

import json

import cv2
import numpy as np

from .. import config
from ..change_detection import siamese as siamese_v2
from . import compare

V5_CARD = "disparition_v5.json"
_cache: dict = {}


def card() -> dict | None:
    if "card" not in _cache:
        path = config.MODELS_DIR / V5_CARD
        _cache["card"] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return _cache["card"]


def neighbours(available: list[dict], before: dict, after: dict) -> tuple[dict | None, dict | None]:
    """Prises de vue distinctes qui encadrent la paire : celle qui précède `before` et celle qui suit `after`."""
    when = lambda v: v["captureDate"] or v["releaseDate"]          # noqa: E731
    root = lambda v: v["sameImageAs"] or v["releaseNum"]           # noqa: E731
    distinct = sorted((v for v in available if not v["sameImageAs"]), key=when)
    rb, ra = root(before), root(after)
    idx = {root(v): i for i, v in enumerate(distinct)}
    d0 = distinct[idx[rb] - 1] if rb in idx and idx[rb] > 0 else None
    d3 = distinct[idx[ra] + 1] if ra in idx and idx[ra] + 1 < len(distinct) else None
    return d0, d3


# --------------------------------------------------------------------------- mesures d'image
def dark_spots(img: np.ndarray, gsd: float) -> np.ndarray:
    """Taches sombres (couronnes) : minima locaux du gris lissé, 15 gris sous le maximum de leur voisinage (px)."""
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32), (0, 0), 0.9 / gsd)
    k = int(round(2.0 / gsd)) | 1
    mn = cv2.erode(g, np.ones((k, k), np.uint8))
    bg = cv2.dilate(g, np.ones((3 * k, 3 * k), np.uint8))
    ys, xs = np.nonzero((g <= mn + 1e-3) & (g < bg - 15) & (img.max(2) > 0))
    return np.c_[xs, ys].astype(float)


def crown_contrast(img: np.ndarray, pts: np.ndarray, gsd: float) -> np.ndarray:
    """Gris moyen d'un anneau de 2,5 à 4,5 m moins gris moyen d'un disque de 1,25 m (couronne sombre : positif)."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    r1, r2a, r2b = 1.25 / gsd, 2.5 / gsd, 4.5 / gsd
    R = int(np.ceil(r2b)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    d = np.hypot(xx, yy)
    disk, ring = d <= r1, (d >= r2a) & (d <= r2b)
    gp = np.pad(g, R)
    out = np.full(len(pts), np.nan)
    for i, (c, r) in enumerate(np.asarray(pts, float).reshape(-1, 2)):
        ic, ir = int(round(c)), int(round(r))
        w = gp[ir:ir + 2 * R + 1, ic:ic + 2 * R + 1]
        if w.shape == disk.shape:
            out[i] = w[ring].mean() - w[disk].mean()
    return out


def contrast_max_map(img: np.ndarray, gsd: float, radius_m: float = 1.5) -> np.ndarray:
    """Contraste de couronne (anneau 2,5-4,5 m moins disque 1,25 m, comme crown_contrast) en chaque pixel, puis
    maximum sur un disque de radius_m : une couronne encore là mais un peu décalée garde un contraste élevé."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    r1, r2a, r2b = 1.25 / gsd, 2.5 / gsd, 4.5 / gsd
    R = int(np.ceil(r2b)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    d = np.hypot(xx, yy)
    disk, ring = (d <= r1).astype(np.float32), ((d >= r2a) & (d <= r2b)).astype(np.float32)
    c = cv2.filter2D(g, -1, ring / ring.sum(), borderType=cv2.BORDER_REFLECT) - \
        cv2.filter2D(g, -1, disk / disk.sum(), borderType=cv2.BORDER_REFLECT)
    c[img.max(2) == 0] = 0
    k = max(int(round(radius_m / gsd)), 1)
    return cv2.dilate(c, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))


def sample(m: np.ndarray, pts: np.ndarray) -> np.ndarray:
    H, W = m.shape
    p = np.asarray(pts, float).reshape(-1, 2)
    x = np.clip(np.round(p[:, 0]).astype(int), 0, W - 1)
    y = np.clip(np.round(p[:, 1]).astype(int), 0, H - 1)
    return m[y, x].astype(float)


def contrast_features(img_a, img_b, P, Q, gsd, tag: str) -> dict:
    """c{tag}max : contraste maximal à moins de 1,5 m de la place récente ; r{tag} : rapport au contraste ancien."""
    c1 = sample(contrast_max_map(img_a, gsd, 0.5), P)
    cb = sample(contrast_max_map(img_b, gsd, 1.5), Q)
    return {f"c{tag}max": cb, f"r{tag}": cb / np.maximum(c1, 5.0)}


def greenness(img: np.ndarray, pts: np.ndarray, gsd: float) -> np.ndarray:
    """G - (R + B) / 2 moyen sur un disque de 1 m."""
    R = max(int(round(1.0 / gsd)), 1)
    out = np.full(len(pts), np.nan)
    H, W = img.shape[:2]
    for i, (x, y) in enumerate(np.asarray(pts, float).reshape(-1, 2)):
        cx, cy = int(round(x)), int(round(y))
        if R <= cx < W - R and R <= cy < H - R:
            w = img[cy - R:cy + R + 1, cx - R:cx + R + 1].reshape(-1, 3).astype(np.float32)
            out[i] = float(w[:, 1].mean() - 0.5 * (w[:, 0].mean() + w[:, 2].mean()))
    return out


def yolo_score_at(det: tuple, pts: np.ndarray, gsd: float, r_m: float = 1.5) -> np.ndarray:
    """Meilleur score YOLO (retenu ou faible) à moins de r_m de chaque point, 0 sinon."""
    p = np.vstack([det[0], det[2]]) if len(det[2]) else det[0]
    s = np.concatenate([det[1], det[3]]) if len(det[2]) else det[1]
    out = np.zeros(len(pts))
    if not len(p):
        return out
    for i, q in enumerate(np.asarray(pts, float).reshape(-1, 2)):
        d = np.hypot(*(p - q).T) * gsd
        m = d <= r_m
        if m.any():
            out[i] = float(s[m].max())
    return out


def pair_measures(siamese, img_a, img_b, cov_a, cov_b, in_parcel, pa, pb, wb, P, Q, gsd, reuse=None) -> dict:
    """Mesures de changement entre la date 1 (P) et une date récente (Q) : celles de la v4 et la présence de couronne.
    `reuse` : Siamese, pic et réseau déjà calculés par compare.decide (mêmes points), pour ne pas les refaire."""
    v4 = compare.v4_model()
    out = {}
    if reuse is not None:
        out["s"], out["pic"], out["net"] = reuse
    else:
        p0 = siamese_v2.patches_at(siamese, img_a, P, gsd)
        p1 = siamese_v2.patches_at(siamese, img_b, Q, gsd)
        out["s"] = siamese_v2.score(siamese, p0, p1)
        out["pic"] = compare.correlation_peak(img_a, img_b, P, Q, gsd, v4[0]["fenetre_demi_m"], v4[0]["recherche_m"])
        out["net"] = compare.v4_probability(v4, img_a, img_b, P, Q, gsd)
    out["p"] = compare.combined_probability_v4(v4[0], out["net"], out["s"], out["pic"])
    out["presA"] = compare.crown_presence(img_a, P, pa[compare._in(in_parcel, pa)], in_parcel & cov_a, gsd)
    out["presB"] = compare.crown_presence(img_b, Q, pb[compare._in(in_parcel, pb)], in_parcel & cov_b, gsd)
    out["dB"] = np.minimum(compare._nearest(Q, pb)[0] * gsd, 99.0) if len(pb) else np.full(len(P), 99.0)
    out["dBw"] = np.minimum(compare._nearest(Q, wb)[0] * gsd, 99.0) if len(wb) else np.full(len(P), 99.0)
    return out


def _logit(p):
    q = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(q / (1 - q))


def feature_table(m12: dict, m13: dict | None, extra: dict) -> dict:
    """Variables nommées (mêmes noms que la carte)."""
    f = {"l_p12": _logit(m12["p"]), "l_net12": _logit(m12["net"]), "l_s12": _logit(m12["s"]),
         "lpic12": np.log(1 - np.clip(np.nan_to_num(m12["pic"], nan=0.83), -0.99, 0.99)),
         "presA": np.clip(np.nan_to_num(m12["presA"], nan=0.5), -1, 2),
         "presB12": np.clip(np.nan_to_num(m12["presB"], nan=0.5), -1, 2),
         "dB12": np.minimum(m12["dB"], 10.0), "dBw12": np.minimum(m12["dBw"], 10.0)}
    if m13 is not None:
        f.update({"l_p13": _logit(m13["p"]), "l_net13": _logit(m13["net"]), "l_s13": _logit(m13["s"]),
                  "lpic13": np.log(1 - np.clip(np.nan_to_num(m13["pic"], nan=0.83), -0.99, 0.99)),
                  "presB13": np.clip(np.nan_to_num(m13["presB"], nan=0.5), -1, 2),
                  "dB13": np.minimum(m13["dB"], 10.0)})
        f["l_pmin"] = np.minimum(f["l_p12"], f["l_p13"])
    f.update(extra)
    return f


def probability(c: dict, feats: dict, with_d3: bool) -> np.ndarray:
    m = c["avec_date3" if with_d3 else "sans_date3"]
    z = np.full(len(next(iter(feats.values()))), float(m["constante"]))
    for name, mu, sd, w in zip(m["variables"], m["moyennes"], m["ecarts"], m["coefficients"]):
        x = np.nan_to_num(np.asarray(feats[name], float), nan=mu)
        z = z + w * (x - mu) / sd
    return 1 / (1 + np.exp(-z))


# --------------------------------------------------------------------------- décision
def extra_candidates(c: dict, img_a, det_a, base_pts, tol, gsd, pts_0=None) -> tuple[np.ndarray, np.ndarray]:
    """Candidats ajoutés (px date 1) et leur source : 3 date 0, 4 détection faible, 5 tache sombre."""
    src = c["candidats"]
    parts = []
    if pts_0 is not None and src.get("date0") and len(pts_0):
        parts.append((pts_0, 3))
    if src.get("faibles_min") is not None and len(det_a[2]):
        parts.append((det_a[2][det_a[3] >= src["faibles_min"]], 4))
    if src.get("taches_contraste_min") is not None:
        t = dark_spots(img_a, gsd)
        if len(t):
            t = t[np.nan_to_num(crown_contrast(img_a, t, gsd), nan=-1) >= src["taches_contraste_min"]]
            parts.append((t, 5))
    if not parts:
        return np.zeros((0, 2)), np.zeros(0, int)
    P = np.vstack([p for p, _ in parts])
    S = np.concatenate([np.full(len(p), s) for p, s in parts])
    if len(base_pts):
        far = compare._nearest(P, base_pts)[0] > tol
        P, S = P[far], S[far]
    chosen: list[int] = []
    for i in range(len(P)):
        if not chosen or np.hypot(*(P[chosen] - P[i]).T).min() > tol:
            chosen.append(i)
    return P[chosen].reshape(-1, 2), S[chosen]


def decide_v5(img_a, img_b, cov_a, cov_b, same, in_parcel, det_a, det_b, shift, gsd, model, siamese,
              ctx: dict | None = None, card_override: dict | None = None) -> dict:
    """compare.decide puis candidats ajoutés et décision v5. ctx (facultatif) : « d0 » (det, décalage date 1 ->
    date 0) et « d3 » (image, couverture, det, décalage date 1 -> date 3)."""
    c = card_override or card()
    ctx = ctx or {}
    r = compare.decide(img_a, img_b, cov_a, cov_b, same, in_parcel, det_a, det_b, shift, gsd, model, siamese)
    if c is None or r["decision"] != "siamese":
        return r
    tol = r["tol"]
    sxy = np.array([shift["dx"], shift["dy"]])
    n0 = len(r["points"])
    source = np.where(r["fromGrid"], 2, 1).astype(int)
    pts_0 = None
    if "d0" in ctx:                                   # détections retenues de la date 0, ramenées à la date 1
        det0, sh0 = ctx["d0"]
        pts_0 = det0[0] - [sh0["dx"], sh0["dy"]] if len(det0[0]) else None
    ex, es = extra_candidates(c, img_a, det_a, r["points"], tol, gsd, pts_0)
    pb = det_b[0]
    veto_b = det_b[2][det_b[3] >= compare.WEAK_VETO_CONF]
    edge = int(np.ceil(compare.EDGE_M / gsd))
    kernel = np.ones((2 * edge + 1, 2 * edge + 1), np.uint8)
    cand = np.vstack([r["points"], ex]) if len(ex) else r["points"]
    moved = cand + sxy
    examined = np.r_[r["examined"], compare._in(in_parcel, ex) & compare._in(r["okBefore"], ex)
                     & compare._in(r["okAfter"], ex + sxy)] if len(ex) else r["examined"]
    d_strong = compare._nearest(moved, pb)[0]
    d_weak = compare._nearest(moved, veto_b)[0]
    matched = examined & (d_strong <= tol)
    todo = examined & ~matched
    n = len(cand)
    prob = np.full(n, np.nan)
    feats_out = {}
    with_d3 = "d3" in ctx
    s_, pic_, net_ = (np.full(n, np.nan) for _ in range(3))
    s_[:n0], pic_[:n0], net_[:n0] = r["siameseProbability"], r["correlationPeak"], r["changeNetProbability"]
    if todo.any():
        P, Q = cand[todo], moved[todo]
        need = todo & ~np.isfinite(s_)               # candidats ajoutés : mesures v4 à calculer
        if need.any():
            v4 = compare.v4_model()
            Pn, Qn = cand[need], moved[need]
            s_[need] = siamese_v2.score(siamese, siamese_v2.patches_at(siamese, img_a, Pn, gsd),
                                        siamese_v2.patches_at(siamese, img_b, Qn, gsd))
            pic_[need] = compare.correlation_peak(img_a, img_b, Pn, Qn, gsd, v4[0]["fenetre_demi_m"],
                                                  v4[0]["recherche_m"])
            net_[need] = compare.v4_probability(v4, img_a, img_b, Pn, Qn, gsd)
        reuse = (s_[todo], pic_[todo], net_[todo])
        m12 = pair_measures(siamese, img_a, img_b, cov_a, cov_b, in_parcel, det_a[0], pb, veto_b, P, Q, gsd, reuse)
        m13 = None
        if with_d3:
            img3, cov3, det3, sh3 = ctx["d3"]
            w3 = det3[2][det3[3] >= compare.WEAK_VETO_CONF]
            m13 = pair_measures(siamese, img_a, img3, cov_a, cov3, in_parcel, det_a[0], det3[0], w3, P,
                                P + [sh3["dx"], sh3["dy"]], gsd)
        src = np.r_[source, es][todo]
        extra = {"yolo_1": yolo_score_at(det_a, P, gsd),
                 "contraste_1": np.nan_to_num(crown_contrast(img_a, P, gsd), nan=0.0),
                 "vert_1": np.nan_to_num(greenness(img_a, P, gsd), nan=0.0),
                 "src_grille": (src == 2).astype(float), "src_date0": (src == 3).astype(float),
                 "src_faible": (src == 4).astype(float), "src_tache": (src == 5).astype(float)}
        if "d0" in ctx:
            det0, sh0 = ctx["d0"]
            extra["yolo_0"] = yolo_score_at(det0, P + [sh0["dx"], sh0["dy"]], gsd)
        else:
            extra["yolo_0"] = np.full(len(P), np.nan)
        extra.update(contrast_features(img_a, img_b, P, Q, gsd, "2"))
        if with_d3:
            img3, _, _, sh3 = ctx["d3"]
            extra.update(contrast_features(img_a, img3, P, P + [sh3["dx"], sh3["dy"]], gsd, "3"))
        else:
            extra.update({"c3max": np.full(len(P), np.nan), "r3": np.full(len(P), np.nan)})
        feats = feature_table(m12, m13, extra)
        prob[todo] = probability(c, feats, with_d3)
        feats_out = {k: v for k, v in feats.items()}
        black = np.zeros(n)
        p0 = siamese_v2.patches_at(siamese, img_a, P, gsd)
        p1 = siamese_v2.patches_at(siamese, img_b, Q, gsd)
        black[todo] = siamese_v2.black_fraction(p0, p1)
        dlum = siamese_v2.luminance_change(p0, p1)
    else:
        black, dlum = np.zeros(n), np.zeros(0)
    m = c["avec_date3" if with_d3 else "sans_date3"]
    threshold, verify = float(m["seuil"]), float(m["bas_bande_verifier"])
    g1 = todo & (black > siamese.card["G1_noir_max"])
    gone = todo & ~g1 & (np.nan_to_num(prob, nan=0) >= threshold)
    twin = np.zeros(n, bool)
    for i in np.flatnonzero(gone):                    # deux candidats pour une même couronne : le plus probable
        tw = np.flatnonzero(gone & (np.linalg.norm(cand - cand[i], axis=1) <= tol))
        twin[i] = len(tw) > 1 and (prob[i] < prob[tw].max() or (prob[i] == prob[tw].max() and i != tw.min()))
    gone &= ~twin
    doubt = todo & ~gone & ~twin & (g1 | (np.nan_to_num(prob, nan=0) >= verify))
    warnings = list(r["warnings"])
    lo, hi = siamese.card["G2_dlum_bloc"]
    if len(dlum) and not lo <= float(np.median(dlum)) <= hi:
        doubt |= gone
        gone[:] = False
        warnings.append("Écart de luminosité entre les deux images hors de la plage de validation du Siamese "
                        "(garde-fou G2) : les disparitions sont toutes à vérifier.")
    present = todo & ~gone & ~doubt & ~twin
    ext = lambda a, fill: np.r_[a, np.full(len(ex), fill)] if len(ex) else a     # noqa: E731
    scores = np.r_[r["scores"], np.zeros(len(ex))] if len(ex) else r["scores"]
    ratio = compare.crown_presence(img_b, moved, pb[compare._in(in_parcel, pb)], in_parcel & cov_b, gsd) \
        if len(ex) else r["presenceAfter"]
    ratio_a = compare.crown_presence(img_a, cand, det_a[0][compare._in(in_parcel, det_a[0])], in_parcel & cov_a,
                                     gsd) if len(ex) else r["presenceBefore"]
    out = dict(r)
    out.update({"points": cand, "scores": scores, "moved": moved,
                "inside": ext(r["inside"], False) if not len(ex) else np.r_[r["inside"], compare._in(in_parcel, ex)],
                "examined": examined, "matched": matched, "gone": gone, "doubt": doubt, "present": present,
                "probability": prob, "dStrong": d_strong, "dWeak": d_weak, "presenceAfter": ratio,
                "presenceBefore": ratio_a, "warnings": warnings, "decision": "v5",
                "siameseProbability": s_, "correlationPeak": pic_, "changeNetProbability": net_,
                "fromGrid": ext(r["fromGrid"], False), "source": np.r_[source, es] if len(ex) else source,
                "changeThreshold": round(threshold, 4), "withNextImage": with_d3, "features": feats_out,
                "todo": todo, "black": black,
                "dlumMedian": float(np.median(dlum)) if len(dlum) else None})
    return out
