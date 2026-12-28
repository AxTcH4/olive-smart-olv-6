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

Flux d'événements (une ligne JSON par événement) :
  start     : emprise, versions comparées, résolution ;
  imagery   : une image récupérée (role = before | after), date de prise de vue, couverture ;
  trees     : nombre de couronnes détectées sur une image ;
  alignment : décalage estimé entre les deux images (m vers l'est et le nord) et sa fiabilité ;
  done      : arbres disparus, arbres à vérifier, résumé et durées ;
  error     : code et message, si l'analyse s'arrête.
"""
from __future__ import annotations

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

log = logging.getLogger("olivesmart.live")


# --------------------------------------------------------------------------- détection sur une mosaïque
def detect_all(rgb: np.ndarray, mask: np.ndarray, gsd: float, model: sat_yolo.SatYolo | None
               ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Couronnes de la zone `mask` : (positions px des arbres retenus, leurs scores, positions px des détections faibles).

    Même découpage en blocs que parcel.py. Faible : score YOLO entre WEAK_VETO_CONF et le seuil du modèle, ou tache
    sombre non verte pour OpenCV."""
    detector, _ = parcel.detector_for(model)
    veg_thr = tree_state.vegetation_threshold(rgb, mask)
    H, W = mask.shape
    step = parcel.BLOCK_TILES * geo.TILE_SIZE
    strong, scores, weak = [], [], []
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
                elif model is None or cr["score"] >= WEAK_VETO_CONF:
                    weak.append((gx, gy))
    as_xy = lambda p: np.array(p, float).reshape(-1, 2)  # noqa: E731
    return as_xy(strong), np.array(scores, float), as_xy(weak)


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


# --------------------------------------------------------------------------- flux de comparaison
def _version_info(v: dict) -> dict:
    return {k: v.get(k) for k in ("releaseNum", "releaseDate", "captureDate", "sensor", "provider",
                                  "resolutionM", "accuracyM")}


async def compare_parcel(geometry: dict, model: sat_yolo.SatYolo | None = None, versions: list[int] | None = None,
                         dates: list[str] | None = None) -> AsyncIterator[dict]:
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
        for role, (img, cov, _) in images.items():
            found[role] = await run_in_threadpool(detect_all, img, context & cov, gsd, model)
            yield {"type": "trees", "role": role, "count": int((_in(in_parcel, found[role][0])).sum())}
        detect_ms = round((time.perf_counter() - t0) * 1000)

        (pa, sa, wa), (pb, sb, wb) = found["before"], found["after"]
        valid = cov_a & cov_b & ~same
        shift = await run_in_threadpool(estimate_shift, img_a, img_b, valid, pa, pb, gsd)
        sxy = np.array([shift["dx"], shift["dy"]])
        yield {"type": "alignment", "shiftM": {"east": round(shift["dx"] * gsd, 2), "north": round(-shift["dy"] * gsd, 2)},
               "method": shift["method"], "imageCorrelation": shift["imageCorrelation"],
               "matchedTrees": shift["matchedTrees"], "matchRate": shift["matchRate"], "ambiguous": shift["ambiguous"]}

        # arbres anciens examinés : dans la parcelle, loin des bords non couverts, sur des tuiles qui ont changé
        edge = int(math.ceil(EDGE_M / gsd))
        kernel = np.ones((2 * edge + 1, 2 * edge + 1), np.uint8)
        ok_a = cv2.erode((cov_a & ~same).astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        ok_b = cv2.erode(cov_b.astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        inside = _in(in_parcel, pa)
        moved = pa + sxy
        examined = inside & _in(ok_a.astype(bool), pa) & _in(ok_b.astype(bool), moved)
        tol = MATCH_M / gsd
        spacing = 6.0 / gsd                                 # écartement habituel d'un verger, faute de mieux
        if len(pa) >= 20:                                   # rangées serrées : tolérance sous la demi-distance
            nn, _ = _nearest_other(pa)
            spacing = float(np.median(nn))
            tol = min(tol, 0.45 * spacing)
        d_strong, _ = _nearest(moved, pb)
        d_weak, _ = _nearest(moved, wb)
        area_a, area_b = in_parcel & cov_a, in_parcel & cov_b
        ratio = crown_presence(img_b, moved, pb[_in(in_parcel, pb)], area_b, gsd)
        matched = examined & (d_strong <= tol)
        # même mesure sur l'image ancienne : l'arbre doit y être une vraie couronne sombre (pas une fausse détection)
        ratio_a = crown_presence(img_a, pa, pa[inside], area_a, gsd)
        no_detection = examined & (d_strong > tol) & (d_weak > tol)
        gone = no_detection & (ratio < ABSENT_CONTRAST) & (ratio_a >= PRESENT_BEFORE)
        # arbre manquant dans un verger encore là : au moins deux voisins anciens retrouvés dans l'image récente
        # (sinon parcelle arrachée, champ ou fausse détection ancienne : à vérifier, pas affirmé)
        for i in np.flatnonzero(gone):
            d = np.linalg.norm(pa - pa[i], axis=1)
            if ((d > 0) & (d <= 2.2 * spacing) & matched).sum() < MIN_PRESENT_NEIGHBOURS:
                gone[i] = False
        # deux détections anciennes pour une même couronne : un seul disparu (le meilleur score)
        twin = np.zeros(len(pa), bool)
        for i in np.flatnonzero(gone):
            twins = np.flatnonzero(gone & (np.linalg.norm(pa - pa[i], axis=1) <= tol))
            twin[i] = len(twins) > 1 and sa[i] < sa[twins].max()
        gone &= ~twin
        if shift["ambiguous"]:                              # recalage incertain : aucun disparu affirmé
            gone[:] = False
        if model is None and not ASSERT_WITH_OPENCV:
            # méthode OpenCV (précision 0,45 sur OQDS) : des taches de champ passent pour des arbres ; sur les
            # images de Meknès, tous ses « disparus » vérifiés à l'œil étaient des champs. Absences à vérifier.
            gone[:] = False
        # pas de détection retenue mais couronne nettement visible à sa place : arbre présent manqué par le détecteur
        seen_in_image = examined & (d_strong > tol) & (ratio >= PRESENT_CONTRAST)
        doubt = examined & (d_strong > tol) & ~gone & ~seen_in_image & ~twin   # détection faible seule, tache pâle

        def item(i: int, status: str, n: int) -> dict:
            la, oa = geo.global_px_to_lonlat(pa[i, 0] + ox, pa[i, 1] + oy, z)
            lb, ob = geo.global_px_to_lonlat(moved[i, 0] + ox, moved[i, 1] + oy, z)
            return {"id": f"{'D' if status == 'DISAPPEARED' else 'V'}{n:04d}", "status": status,
                    "lat": round(float(ob), 7), "lon": round(float(lb), 7),
                    "latBefore": round(float(oa), 7), "lonBefore": round(float(la), 7),
                    "scoreBefore": round(float(sa[i]), 3),
                    "nearestDetectionAfterM": round(float(min(d_strong[i], d_weak[i]) * gsd), 2)
                    if np.isfinite(min(d_strong[i], d_weak[i])) else None,
                    "presenceBefore": round(float(ratio_a[i]), 2) if np.isfinite(ratio_a[i]) else None,
                    "presenceAfter": round(float(ratio[i]), 2) if np.isfinite(ratio[i]) else None}

        disappeared = [item(i, "DISAPPEARED", k) for k, i in enumerate(np.flatnonzero(gone), 1)]
        to_verify = [item(i, "TO_VERIFY", k) for k, i in enumerate(np.flatnonzero(doubt), 1)]
        # arbres récents sans équivalent ancien (plantations), pour information
        inside_b = _in(in_parcel, pb - sxy) & _in(ok_b.astype(bool), pb) & _in(ok_a.astype(bool), pb - sxy)
        d_back, _ = _nearest(pb - sxy, np.vstack([pa, wa]) if len(wa) else pa)
        appeared = int((inside_b & (d_back > tol)).sum())
        n_exam = int(examined.sum())
        years = (wayback._days(after["captureDate"] or after["releaseDate"])
                 - wayback._days(before["captureDate"] or before["releaseDate"])) / 372
        warnings = []
        n_a, n_b = int(inside.sum()), int(_in(in_parcel, pb).sum())
        if model is None and not ASSERT_WITH_OPENCV:
            warnings.append("Détecteur YOLO absent (méthode OpenCV) : les absences sont signalées à vérifier, "
                            "aucun arbre n'est déclaré disparu.")
        if shift["ambiguous"]:
            warnings.append("Recalage ambigu entre les deux images : les absences sont toutes à vérifier.")
        if min(n_a, n_b) < 0.5 * max(n_a, n_b, 1):
            warnings.append(f"Nombre d'arbres détectés très différent entre les deux dates ({n_a} contre {n_b}) : "
                            "arbres jeunes, image moins nette ou détecteur moins efficace sur l'une d'elles. "
                            "Seuls les arbres vus à la date ancienne peuvent être déclarés disparus.")
        yield {"type": "done", "disappeared": disappeared, "toVerify": to_verify, "warnings": warnings,
               "summary": {"before": _version_info(before), "after": _version_info(after),
                           "yearsBetween": round(years, 2),
                           "treesBefore": n_a, "treesAfter": n_b,
                           "examined": n_exam, "ignoredEdges": int((inside & ~examined).sum()),
                           "matched": int(matched.sum()), "presentByImage": int(seen_in_image.sum()),
                           "disappeared": len(disappeared), "toVerify": len(to_verify), "appeared": appeared,
                           "disappearedRate": round(len(disappeared) / n_exam, 4) if n_exam else None,
                           "unchangedTilesShare": round(float(same[in_parcel].mean()), 3) if in_parcel.any() else 0.0,
                           "matchToleranceM": round(tol * gsd, 2),
                           "shiftM": {"east": round(shift["dx"] * gsd, 2), "north": round(-shift["dy"] * gsd, 2)},
                           "alignmentAmbiguous": shift["ambiguous"]},
               "timings": {"detectionMs": detect_ms, "totalMs": round((time.perf_counter() - t_start) * 1000)},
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
