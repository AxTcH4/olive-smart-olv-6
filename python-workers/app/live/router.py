"""Détection en direct : routes exposées par la passerelle sous /api/live/** (le JWT y est vérifié).

Les résultats sont envoyés en flux NDJSON (un objet JSON par ligne) : le navigateur affiche chaque arbre dès qu'il
est trouvé, sans attendre la fin du calcul, et la requête garde l'en-tête Authorization habituel.
"""
from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from ..common.api_response import WorkerError, success
from ..common.schemas import CamelModel
from . import drone, parcel, replay

router = APIRouter(prefix="/live", tags=["Détection en direct"])

NDJSON = "application/x-ndjson"
MAX_FRAME_BYTES = 40 * 1024 * 1024


class ParcelDetectionRequest(CamelModel):
    geometry: dict = Field(description="Polygone GeoJSON (WGS 84) dessiné sur la carte.")


async def _ndjson(events: AsyncIterator[dict]) -> AsyncIterator[bytes]:
    async for event in events:
        yield (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")


@router.post("/parcel-detection")
async def parcel_detection(body: ParcelDetectionRequest, request: Request):
    """Détecte les oliviers de la parcelle sur la carte satellite et envoie les arbres au fil de l'eau."""
    model = getattr(request.app.state, "sat_yolo", None)
    return StreamingResponse(_ndjson(parcel.detect_parcel(body.geometry, model)), media_type=NDJSON,
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --------------------------------------------------------------------------- drone ou vidéo
@router.post("/drone/flights")
def start_flight():
    """Démarre un vol : les arbres des images envoyées ensuite sont fusionnés dans ce vol."""
    return success("Vol démarré.", {"flightId": drone.new_session().id})


@router.post("/drone/frames")
async def drone_frame(request: Request, flight_id: str | None = Query(None, alias="flightId"),
                      lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
                      height_m: float | None = Query(None, alias="heightM", gt=0, le=500),
                      yaw_deg: float | None = Query(None, alias="yawDeg", ge=-360, le=360),
                      gsd_cm: float | None = Query(None, alias="gsdCm", gt=0, le=20)):
    """Détecte les couronnes d'une image (corps : octets JPEG ou PNG).

    La pose est lue dans les métadonnées du drone, ou passée en paramètres pour une image extraite d'une vidéo.
    """
    data = await request.body()
    if not data:
        raise WorkerError(400, "EMPTY_IMAGE", "Aucune image reçue.")
    if len(data) > MAX_FRAME_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (40 Mo maximum).")
    session = drone.get_session(flight_id) if flight_id else None
    frame = await run_in_threadpool(drone.read_frame, data, lat, lon, height_m, yaw_deg, gsd_cm)
    result = await run_in_threadpool(drone.process_frame, request.app.state.yolo, frame, session)
    return success(f"{result['count']} couronne(s) détectée(s).", result)


class DemoFlightRequest(CamelModel):
    max_frames: int | None = Field(None, ge=1, le=500, description="Nombre de photos à rejouer (toutes par défaut).")


@router.post("/drone/demo")
async def demo_flight(body: DemoFlightRequest, request: Request):
    """Rejoue un vol de drone réel enregistré (photos JPEG avec GPS) comme s'il arrivait en direct."""
    return StreamingResponse(_ndjson(replay.replay(request.app.state.yolo, body.max_frames)), media_type=NDJSON,
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
