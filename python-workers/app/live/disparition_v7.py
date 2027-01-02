"""Disparition v7 : mode « recherche large » (opt-in), la v4 reste la décision par défaut.

Appelé par compare.compare_parcel quand la requête demande mode = "large" et que models/disparition_v7.json est
présent ; sinon la v4 (compare.decide) décide seule, comme avant.
  1. compare.decide (v4) : ses candidats (détections retenues + grille) et ses mesures ; si le recalage des arbres est
     ambigu parce que la parcelle a été presque entièrement arrachée (peu d'arbres à la date 2) mais que la
     corrélation d'image est nette, le décalage de la corrélation d'image est repris (verger arraché : cas Xylella) ;
  2. candidats ajoutés à la date 1 : détections faibles et taches sombres (comme la v5) ;
  3. tri bon marché (régression logistique sur des mesures d'image simples : contrastes, présence de couronne, score
     du détecteur, distance à la détection récente) : seuls les candidats qui passent ce tri vont au réseau ;
  4. réseau de vignettes (ONNX, 12 canaux : date précédente, date 1, date 2, date suivante ; 64 px à 0,5 m), appris
     sur des lectures d'images des Pouilles et du Maroc : « disparu », « présent », « pas d'arbre à la date 1 » ;
  5. régression logistique finale (réseau + mesures simples), recalée ; seuils de la carte, propres à la région
     (Pouilles / Maroc ; ailleurs : les seuils les plus prudents).
Les sorties restent une priorité d'inspection (« disparu / à vérifier »), jamais un diagnostic.
Réglage : projet DL, outputs/disparition_v7 (lectures d'images par IA, pas une vérité terrain).
"""
from __future__ import annotations

import hashlib
import json

import cv2
import numpy as np

from .. import config
from . import compare
from . import disparition_v5 as d5

V7_CARD = "disparition_v7.json"
CROP_PX = 64
CROP_RES_M = 0.5
_cache: dict = {}


def card() -> dict | None:
    if "card" not in _cache:
        path = config.MODELS_DIR / V7_CARD
        _cache["card"] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return _cache["card"]


def session(c: dict):
    """Session ONNX du réseau de vignettes v7 (empreinte vérifiée)."""
    if "cnn" not in _cache:
        import onnxruntime as ort
        f = config.MODELS_DIR / c["reseau"]["fichier"]
        if hashlib.sha256(f.read_bytes()).hexdigest() != c["reseau"]["sha256"]:
            raise RuntimeError("Le réseau de vignettes v7 ne correspond pas au modèle évalué.")
        so = ort.SessionOptions()
        so.enable_cpu_mem_arena = False
        so.intra_op_num_threads = 4
        _cache["cnn"] = ort.InferenceSession(str(f), so, providers=["CPUExecutionProvider"])
    return _cache["cnn"]


def region_of(lon: float, lat: float) -> str:
    """Région de réglage : « pouilles », « maroc » ou « autre » (seuils les plus prudents)."""
    if 14.9 <= lon <= 18.6 and 39.7 <= lat <= 42.0:
        return "pouilles"
    if -13.5 <= lon <= -1.0 and 27.5 <= lat <= 36.0:
        return "maroc"
    return "autre"


# --------------------------------------------------------------------------- vignettes
def crops(img: np.ndarray | None, pts: np.ndarray, gsd: float, size: int = CROP_PX, res: float = CROP_RES_M) -> np.ndarray:
    """Vignettes (n, size, size, 3) centrées sur les points, rééchantillonnées à `res` m par pixel."""
    k = res / gsd
    c = (size - 1) / 2
    out = np.zeros((len(pts), size, size, 3), np.uint8)
    for i, (x, y) in enumerate(np.asarray(pts, float).reshape(-1, 2)):
        M = np.array([[k, 0, x - c * k], [0, k, y - c * k]], np.float32)
        out[i] = cv2.warpAffine(img, M, (size, size), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return out


def stack_crops(img_0, img_a, img_b, img_3, P, Q, R0, R3, gsd, size: int = CROP_PX) -> np.ndarray:
    """(n, 12, size, size) uint8 : date 0, date 1, date 2, date suivante (date 0 absente : date 1 ; date suivante
    absente : date 2)."""
    a = crops(img_a, P, gsd, size)
    b = crops(img_b, Q, gsd, size)
    z = crops(img_0, R0, gsd, size) if img_0 is not None else a
    c = crops(img_3, R3, gsd, size) if img_3 is not None else b
    return np.concatenate([z, a, b, c], axis=3).transpose(0, 3, 1, 2)


def cnn_probs(c: dict, x: np.ndarray) -> np.ndarray:
    """Probabilités (n, 3) : disparu, présent, pas d'arbre (un seul appel par paquet de 128)."""
    if not len(x):
        return np.zeros((0, 3))
    s = session(c)
    mean = np.array(c["reseau"]["moyenne"], np.float32)[None, :, None, None]
    std = np.array(c["reseau"]["ecart"], np.float32)[None, :, None, None]
    outs = []
    for i in range(0, len(x), 128):
        xs = (x[i:i + 128].astype(np.float32) / 255.0 - mean) / std
        z = s.run(None, {s.get_inputs()[0].name: xs})[0]
        z = z - z.max(1, keepdims=True)
        e = np.exp(z)
        outs.append(e / e.sum(1, keepdims=True))
    return np.vstack(outs)


# --------------------------------------------------------------------------- mesures simples
def black_fraction(img_a, img_b, P, Q, gsd, half_m: float = 12.0) -> np.ndarray:
    """Part de pixels sans image (noirs) dans les carrés de 24 m aux deux dates (garde-fou G1)."""
    a, b = crops(img_a, P, gsd, 24, 1.0), crops(img_b, Q, gsd, 24, 1.0)
    return np.maximum((a.max(3) == 0).mean((1, 2)), (b.max(3) == 0).mean((1, 2)))


def cheap_features(img_a, img_b, cov_a, cov_b, in_parcel, det_a, det_b, shift, gsd, P, ctx: dict) -> dict:
    """Mesures d'image simples aux points P (date 1), sans réseau. ctx : « d3 » (image, couverture, det, décalage
    date 1 -> suivante), « d0 » (det, décalage date 1 -> précédente)."""
    n = len(P)
    sxy = np.array([shift["dx"], shift["dy"]])
    Q = P + sxy
    pa, pb = det_a[0], det_b[0]
    wb = det_b[2][det_b[3] >= compare.WEAK_VETO_CONF]
    f = {"yolo_1": d5.yolo_score_at(det_a, P, gsd),
         "yolo_1r": d5.yolo_score_at((pa, det_a[1], np.zeros((0, 2)), np.zeros(0)), P, gsd),
         "contraste_1": np.nan_to_num(d5.crown_contrast(img_a, P, gsd), nan=0.0),
         "vert_1": np.nan_to_num(d5.greenness(img_a, P, gsd), nan=0.0),
         "presA": compare.crown_presence(img_a, P, pa[compare._in(in_parcel, pa)], in_parcel & cov_a, gsd),
         "presB12": compare.crown_presence(img_b, Q, pb[compare._in(in_parcel, pb)], in_parcel & cov_b, gsd),
         "dB12": np.minimum(compare._nearest(Q, pb)[0] * gsd, 10.0) if len(pb) else np.full(n, 10.0),
         "dBw12": np.minimum(compare._nearest(Q, wb)[0] * gsd, 10.0) if len(wb) else np.full(n, 10.0),
         "noir": black_fraction(img_a, img_b, P, Q, gsd)}
    f.update(d5.contrast_features(img_a, img_b, P, Q, gsd, "2"))
    if "d3" in ctx:
        img3, cov3, det3, sh3 = ctx["d3"]
        R = P + [sh3["dx"], sh3["dy"]]
        if det3 is not None:                       # détections de la date suivante (hors service : mesures seulement)
            p3 = det3[0]
            f["presB13"] = compare.crown_presence(img3, R, p3[compare._in(in_parcel, p3)], in_parcel & cov3, gsd)
            f["dB13"] = np.minimum(compare._nearest(R, p3)[0] * gsd, 10.0) if len(p3) else np.full(n, 10.0)
        else:
            f["presB13"], f["dB13"] = np.full(n, np.nan), np.full(n, np.nan)
        f.update(d5.contrast_features(img_a, img3, P, R, gsd, "3"))
    else:
        for k in ("presB13", "dB13", "c3max", "r3"):
            f[k] = np.full(n, np.nan)
    if "d0" in ctx and ctx["d0"][0] is not None:
        det0, sh0 = ctx["d0"]
        f["yolo_0"] = d5.yolo_score_at(det0, P + [sh0["dx"], sh0["dy"]], gsd)
    else:
        f["yolo_0"] = np.full(n, np.nan)
    for k in ("presA", "presB12", "presB13"):
        f[k] = np.clip(f[k], -1, 2)
    return f


# --------------------------------------------------------------------------- recalage d'un verger arraché
def phase_shift(img_a, img_b, valid) -> tuple[np.ndarray | None, float]:
    """Décalage de la corrélation de phase sur l'image entière (comme compare.estimate_shift, étape 1)."""
    if valid.sum() <= 64 * 64:
        return None, 0.0
    win = cv2.createHanningWindow(valid.shape[::-1], cv2.CV_32F)
    (dx, dy), resp = cv2.phaseCorrelate(compare._highpass(img_a, valid), compare._highpass(img_b, valid), win)
    return np.array([dx, dy]), float(resp)


def rescue_shift(c: dict, img_a, img_b, cov_a, cov_b, same, in_parcel, det_a, det_b, shift, gsd) -> dict | None:
    """Recalage ambigu parce que la plupart des arbres ont disparu à la date 2 (verger arraché) : on reprend le décalage
    de la corrélation d'image s'il est net et plausible. None si les conditions ne sont pas réunies."""
    rule = c.get("sauvetage_recalage")
    if not rule or not shift.get("ambiguous"):
        return None
    n_a = int(compare._in(in_parcel, det_a[0]).sum())
    n_b = int(compare._in(in_parcel, det_b[0]).sum())
    if n_a < 20 or n_b > rule["part_arbres_max"] * n_a:
        return None
    p, resp = phase_shift(img_a, img_b, cov_a & cov_b & ~same)
    if p is None or resp < rule["correlation_min"] or np.hypot(*p) > compare.MAX_SHIFT_M / gsd:
        return None
    out = dict(shift)
    out.update(dx=float(p[0]), dy=float(p[1]), ambiguous=False, method="corrélation d'image (verger arraché)",
               rescued=True)
    return out


def neighbour_shift(img_a, img_x, valid, gsd) -> dict | None:
    """Décalage date 1 -> prise de vue voisine par la seule corrélation d'image (pas de détection sur l'image voisine :
    elle ne sert qu'aux vignettes et aux contrastes). None si la corrélation est trop faible ou le décalage trop grand."""
    p, resp = phase_shift(img_a, img_x, valid)
    if p is None or resp <= 0.02 or np.hypot(*p) > compare.MAX_SHIFT_M / gsd:
        return None
    return {"dx": float(p[0]), "dy": float(p[1]), "ambiguous": False, "imageCorrelation": round(resp, 3)}


def neighbour_context(img_a, cov_a, eff_a, in_parcel, gsd, prev=None, nxt=None) -> dict:
    """ctx de decide_v7 à partir des images voisines (image, couverture, grille des versions effectives) : la
    précédente (vignettes) et la suivante (vignettes, contrastes) ; une image qui couvre mal la parcelle, identique à
    la date 1 ou mal recalée est laissée de côté."""
    ctx: dict = {}
    for key, v in (("d0", prev), ("d3", nxt)):
        if v is None:
            continue
        img_x, cov_x, eff_x = v
        if not in_parcel.any() or float(cov_x[in_parcel].mean()) < 0.5:
            continue
        same_x = np.kron((eff_a == eff_x) & (eff_a > 0), np.ones((256, 256), np.int64)).astype(bool)
        sh = neighbour_shift(img_a, img_x, cov_a & cov_x & ~same_x, gsd)
        if sh is None:
            continue
        if key == "d0":
            ctx["d0"], ctx["img_d0"] = (None, sh), img_x
        else:
            ctx["d3"] = (img_x, cov_x, None, sh)
    return ctx


# --------------------------------------------------------------------------- décision
def _linear(m: dict, feats: dict, n: int) -> np.ndarray:
    z = np.full(n, float(m["constante"]))
    for name, mu, sd, w in zip(m["variables"], m["moyennes"], m["ecarts"], m["coefficients"]):
        x = np.nan_to_num(np.asarray(feats[name], float), nan=mu)
        z = z + w * (x - mu) / sd
    return z


def model_features(cf: dict, pr: np.ndarray | None, region: str) -> dict:
    f = dict(cf)
    f["maroc"] = np.full(len(next(iter(cf.values()))), float(region == "maroc"))
    f["a_date3"] = np.isfinite(np.asarray(cf["c3max"], float)).astype(float)
    if pr is not None:
        eps = 1e-4
        for k, j in (("lg", 0), ("lp", 1), ("ln", 2)):
            f[f"cnn_{k}"] = np.log((pr[:, j] + eps) / (1 - pr[:, j] + eps))
    return f


def decide_v7(img_a, img_b, cov_a, cov_b, same, in_parcel, det_a, det_b, shift, gsd, model, siamese,
              ctx: dict | None = None, region: str = "autre", card_override: dict | None = None) -> dict:
    """Recherche large (voir l'en-tête). ctx (facultatif) : « d3 » (image, couverture, det, décalage date 1 ->
    suivante), « d0 » (det, décalage date 1 -> précédente), « img_d0 » (image précédente)."""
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
    if "d0" in ctx and ctx["d0"][0] is not None and c["candidats"].get("date0"):
        det0, sh0 = ctx["d0"]
        pts_0 = det0[0] - [sh0["dx"], sh0["dy"]] if len(det0[0]) else None
    ex, es = d5.extra_candidates(c, img_a, det_a, r["points"], tol, gsd, pts_0)
    cand = np.vstack([r["points"], ex]) if len(ex) else r["points"]
    moved = cand + sxy
    examined = np.r_[r["examined"], compare._in(in_parcel, ex) & compare._in(r["okBefore"], ex)
                     & compare._in(r["okAfter"], ex + sxy)] if len(ex) else r["examined"]
    pb = det_b[0]
    veto_b = det_b[2][det_b[3] >= compare.WEAK_VETO_CONF]
    d_strong = compare._nearest(moved, pb)[0]
    d_weak = compare._nearest(moved, veto_b)[0]
    matched = examined & (d_strong <= tol)
    todo = examined & ~matched
    n = len(cand)
    prob = np.full(n, np.nan)
    p_tri = np.full(n, np.nan)
    kept = np.zeros(n, bool)
    black = np.zeros(n)
    if todo.any():
        idx = np.flatnonzero(todo)
        P = cand[idx]
        cf = cheap_features(img_a, img_b, cov_a, cov_b, in_parcel, det_a, det_b, shift, gsd, P, ctx)
        black[idx] = cf["noir"]
        f = model_features(cf, None, region)
        p_tri[idx] = 1 / (1 + np.exp(-_linear(c["tri"], f, len(idx))))
        k = p_tri[idx] >= c["tri"]["seuil"]
        kept[idx[k]] = True
        if k.any():
            ik = idx[k]
            Pk = cand[ik]
            R0 = Pk + [ctx["d0"][1]["dx"], ctx["d0"][1]["dy"]] if "d0" in ctx else Pk
            R3 = Pk + [ctx["d3"][3]["dx"], ctx["d3"][3]["dy"]] if "d3" in ctx else Pk + sxy
            x = stack_crops(ctx.get("img_d0"), img_a, img_b, ctx["d3"][0] if "d3" in ctx else None, Pk, Pk + sxy,
                            R0, R3, gsd)
            pr = cnn_probs(c, x)
            fk = model_features({kk: np.asarray(v)[k] for kk, v in cf.items()}, pr, region)
            m = c["final"]
            zf = _linear(m, fk, len(ik))
            prob[ik] = 1 / (1 + np.exp(-(m.get("calibration_a", 1.0) * zf + m.get("calibration_b", 0.0))))
    th = c["seuils"].get(region, c["seuils"]["autre"])
    score = np.nan_to_num(prob, nan=0.0)
    g1 = todo & (black > c.get("noir_max", 0.25))
    gone = todo & ~g1 & (score >= th["disparu"])
    for i in np.flatnonzero(gone)[np.argsort(-score[gone], kind="stable")]:     # une couronne, un seul signalé
        if not gone[i]:
            continue
        tw = np.flatnonzero(gone & (np.linalg.norm(cand - cand[i], axis=1) <= tol))
        gone[tw[tw != i]] = False
    doubt = todo & ~gone & (g1 | (score >= th["a_verifier"]))
    for i in np.flatnonzero(doubt):                   # pas de « à vérifier » sur la couronne d'un « disparu »
        if gone.any() and np.linalg.norm(cand[gone] - cand[i], axis=1).min() <= tol:
            doubt[i] = False
    present = todo & ~gone & ~doubt
    ext = lambda a, fill: np.r_[a, np.full(len(ex), fill)] if len(ex) else a     # noqa: E731
    out = dict(r)
    out.update({"points": cand, "scores": np.r_[r["scores"], np.zeros(len(ex))] if len(ex) else r["scores"],
                "moved": moved, "inside": np.r_[r["inside"], compare._in(in_parcel, ex)] if len(ex) else r["inside"],
                "examined": examined, "matched": matched, "gone": gone, "doubt": doubt, "present": present,
                "probability": prob, "dStrong": d_strong, "dWeak": d_weak,
                "presenceAfter": ext(r["presenceAfter"], np.nan), "presenceBefore": ext(r["presenceBefore"], np.nan),
                "siameseProbability": ext(r["siameseProbability"], np.nan),
                "correlationPeak": ext(r["correlationPeak"], np.nan),
                "changeNetProbability": ext(r["changeNetProbability"], np.nan),
                "fromGrid": ext(r["fromGrid"], False), "source": np.r_[source, es] if len(ex) else source,
                "decision": "v7", "changeThreshold": round(float(th["disparu"]), 4), "region": region,
                "withNextImage": "d3" in ctx, "todo": todo, "screened": kept, "screenProbability": p_tri,
                "black": black, "v4Gone": np.r_[r["gone"], np.zeros(len(ex), bool)] if len(ex) else r["gone"]})
    return out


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
