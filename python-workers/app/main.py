"""Workers Python d'OliveSmart : une application FastAPI, deux responsabilités de calcul (rapport, section 2.1.2 G).

  - Image Processing Worker  : POST /processing/jobs/{jobId}
  - Change Detection Worker  : POST /change-detection/jobs
  - Détection en direct      : POST /live/parcel-detection (carte satellite), /live/drone/** (drone ou vidéo)

Ce ne sont pas des microservices métier : ils sont appelés par change-analysis-service, qui orchestre l'analyse.
Observabilité : GET /metrics (Prometheus) et traces OpenTelemetry (voir common/telemetry.py).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from . import config
from .change_detection import siamese
from .change_detection.router import router as change_detection_router
from .common import telemetry
from .common.api_response import register_error_handlers, success
from .image_processing import yolo_crowns
from .image_processing.router import router as processing_router
from .live import drone_v4, sat_yolo
from .live.router import router as live_router

log = logging.getLogger("olivesmart.workers")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Un modèle qui ne se charge pas ne bloque pas le démarrage : ses routes répondent 503 MODEL_UNAVAILABLE.
    app.state.yolo = _load("YOLO11n", lambda: yolo_crowns.load_model(config.THREADS))
    # détecteur drone v4 (olivier / autre arbre, échelle automatique, suivi vidéo) ; v2 puis v1 en repli
    app.state.yolo_v2 = (_load("YOLO11n drone v4", lambda: drone_v4.load_model(config.MODELS_DIR, config.THREADS))
                         or _load("YOLO11n drone v2", lambda: drone_v4.load_model(config.MODELS_DIR, config.THREADS,
                                                                                   name="couronnes_drone_v2")))
    app.state.siamese = _load("Siamese v2", lambda: siamese.load_model(config.THREADS))
    # détecteur satellite de la détection en direct (facultatif : OpenCV sinon)
    app.state.sat_yolo = _load("YOLO11n satellite", lambda: sat_yolo.load_model(config.THREADS))
    # Siamese entraîné pour le rendu des tuiles Esri (comparaison de dates en direct ; facultatif : règles sinon)
    app.state.siamese_esri = _load("Siamese Esri", lambda: siamese.load_model(config.THREADS, card=siamese.ESRI_CARD))
    yield


def _load(name, loader):
    try:
        return loader()
    except Exception as exc:  # noqa: BLE001
        log.error("Modèle %s non chargé : %s", name, exc)
        return None


app = FastAPI(title="OliveSmart Python Workers", version="1.0.0", lifespan=lifespan)
register_error_handlers(app)
telemetry.setup(app)
app.include_router(processing_router)
app.include_router(change_detection_router)
app.include_router(live_router)


@app.get("/health")
def health(request: Request):
    models = {"yolo11n": request.app.state.yolo is not None, "siamese_v2": request.app.state.siamese is not None,
              "yolo11n_satellite": getattr(request.app.state, "sat_yolo", None) is not None,
              "yolo11n_drone": getattr(request.app.state, "yolo_v2", None) is not None,
              "siamese_esri": getattr(request.app.state, "siamese_esri", None) is not None}
    return success("Workers démarrés.", {"status": "UP", "models": models})
