"""Rejeu d'un vol de drone réel, photo par photo, comme s'il arrivait en direct.

Les photos (JPEG avec GPS, hauteur et cap dans les métadonnées) sont lues dans OLIVESMART_DRONE_DEMO_DIR, dans l'ordre
des noms de fichier, qui est l'ordre de prise de vue d'un drone DJI. Chaque photo passe par le même traitement que
POST /live/drone/frames ; le flux envoie aussi un aperçu réduit de la photo pour l'afficher à l'écran.

Événements : start, frame (aperçu, couronnes, emprise, arbres du vol), done (résumé), error.
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path
from typing import AsyncIterator

import numpy as np
from PIL import Image
from starlette.concurrency import run_in_threadpool

from .. import config
from ..common.api_response import WorkerError
from . import drone

PREVIEW_WIDTH = 960


def demo_photos() -> list[Path]:
    root = Path(config.DRONE_DEMO_DIR) if config.DRONE_DEMO_DIR else None
    if root is None or not root.is_dir():
        raise WorkerError(503, "DEMO_FLIGHT_UNAVAILABLE",
                          "Aucun vol de démonstration configuré (variable OLIVESMART_DRONE_DEMO_DIR).")
    photos = sorted(p for p in root.iterdir() if p.suffix.lower() in (".jpg", ".jpeg"))
    if not photos:
        raise WorkerError(503, "DEMO_FLIGHT_UNAVAILABLE", "Le dossier du vol de démonstration ne contient aucune photo.")
    return photos


def _preview(rgb: np.ndarray) -> str:
    h, w = rgb.shape[:2]
    img = Image.fromarray(rgb).resize((PREVIEW_WIDTH, round(h * PREVIEW_WIDTH / w)), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


async def replay(model, max_frames: int | None) -> AsyncIterator[dict]:
    try:
        photos = demo_photos()[:max_frames] if max_frames else demo_photos()
        session = drone.new_session()
        yield {"type": "start", "frames": len(photos), "flightId": session.id}
        t_start, total_detect = time.perf_counter(), 0
        for k, path in enumerate(photos, 1):
            frame = await run_in_threadpool(drone.read_frame, path.read_bytes())
            result = await run_in_threadpool(drone.process_frame, model, frame, session)
            total_detect += result["detectionMs"]
            preview = await run_in_threadpool(_preview, frame.rgb)
            yield {"type": "frame", "index": k, "total": len(photos), "name": path.name, "preview": preview, **result}
        multi = [t for t in session.trees if t["views"] > 1]
        spreads = [t.get("spreadM", 0.0) for t in multi]
        counts = {s: sum(t.get("state") == s for t in session.trees) for s in ("VIGOROUS", "WATCH", "WEAK", "UNKNOWN")}
        yield {"type": "done", "frames": len(photos), "trees": len(session.trees), "counts": counts,
               "seenSeveralTimes": len(multi),
               "positionSpreadM": {"median": round(float(np.median(spreads)), 2) if spreads else None,
                                   "p90": round(float(np.percentile(spreads, 90)), 2) if spreads else None},
               "meanDetectionMs": round(total_detect / len(photos)),
               "totalMs": round((time.perf_counter() - t_start) * 1000)}
    except WorkerError as exc:
        yield {"type": "error", "code": exc.code, "message": exc.message}
