"""Détection en direct : routes exposées par la passerelle sous /api/live/** (le JWT y est vérifié).

Les résultats sont envoyés en flux NDJSON (un objet JSON par ligne) : le navigateur affiche chaque arbre dès qu'il
est trouvé, sans attendre la fin du calcul, et la requête garde l'en-tête Authorization habituel.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, AsyncIterator

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from .. import config
from ..common.api_response import WorkerError, success
from ..common.schemas import CamelModel
from . import compare, drone, drone_v4, parcel, replay, wayback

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


# --------------------------------------------------------------------------- comparaison de deux dates (Wayback)
@router.get("/imagery-versions")
async def imagery_versions(lat: float = Query(..., ge=-85, le=85), lon: float = Query(..., ge=-180, le=180)):
    """Versions de la carte satellite où l'image a changé en ce point, avec la date réelle de prise de vue."""
    versions = await wayback.versions_at(lon, lat)
    return success(f"{len(versions)} version(s) d'image en ce point.",
                   {"versions": versions, "zoom": config.SAT_ZOOM,
                    "source": "Esri World Imagery Wayback ; " + config.SAT_ATTRIBUTION})


class ParcelComparisonRequest(CamelModel):
    geometry: dict = Field(description="Polygone GeoJSON (WGS 84) dessiné sur la carte.")
    versions: list[int] | None = Field(None, min_length=2, max_length=2,
                                       description="Deux numéros de version (releaseNum de /live/imagery-versions).")
    dates: list[Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]] | None = Field(
        None, min_length=2, max_length=2,
        description="Deux dates AAAA-MM-JJ : la prise de vue disponible la plus proche.")
    mode: Literal["defaut", "large"] = Field(
        "defaut", description="« defaut » : décision v4 ; « large » : recherche large v7 (plus d'arbres anciens "
                              "examinés, réseau de vignettes), opt-in, si models/disparition_v7.json est installé.")


@router.post("/parcel-comparison")
async def parcel_comparison(body: ParcelComparisonRequest, request: Request):
    """Compare deux dates sur la parcelle et envoie les arbres disparus (flux NDJSON).

    Sans versions ni dates : la plus ancienne et la plus récente des images disponibles. Le Siamese passé est celui
    entraîné pour le rendu Esri (le v2, du domaine WorldView-2 d'OQDS, ne transfère pas aux tuiles Wayback)."""
    model = getattr(request.app.state, "sat_yolo", None)
    events = compare.compare_parcel(body.geometry, model, body.versions, body.dates,
                                    siamese=getattr(request.app.state, "siamese_esri", None), mode=body.mode)
    return StreamingResponse(_ndjson(events), media_type=NDJSON,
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
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_FRAME_BYTES:   # refusé avant d'être lu en mémoire
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (40 Mo maximum).")
    data = await request.body()
    if not data:
        raise WorkerError(400, "EMPTY_IMAGE", "Aucune image reçue.")
    if len(data) > MAX_FRAME_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (40 Mo maximum).")
    session = drone.get_session(flight_id) if flight_id else None
    frame = await run_in_threadpool(drone.read_frame, data, lat, lon, height_m, yaw_deg, gsd_cm)
    result = await run_in_threadpool(drone.process_frame, request.app.state.yolo, frame, session,
                                    getattr(request.app.state, "yolo_v2", None))
    return success(f"{result['count']} couronne(s) détectée(s).", result)


@router.post("/drone/videos")
def start_video():
    """Démarre une vidéo sans GPS : chaque arbre vu sur plusieurs images n'est compté qu'une fois."""
    return success("Vidéo démarrée.", {"videoId": drone_v4.new_video().id})


@router.post("/drone/videos/{video_id}/frames")
async def video_frame(video_id: str, request: Request):
    """Une image de la vidéo (corps : octets JPEG ou PNG) : couronnes de l'image et arbres uniques de la vidéo."""
    model = getattr(request.app.state, "yolo_v2", None)
    if model is None:
        raise WorkerError(503, "MODEL_UNAVAILABLE", "Le détecteur drone n'est pas chargé.")
    try:
        video = drone_v4.get_video(video_id)
    except KeyError:
        raise WorkerError(404, "VIDEO_NOT_FOUND", "Vidéo inconnue ou expirée.") from None
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_FRAME_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (40 Mo maximum).")
    data = await request.body()
    if not data:
        raise WorkerError(400, "EMPTY_IMAGE", "Aucune image reçue.")
    if len(data) > MAX_FRAME_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (40 Mo maximum).")
    frame = await run_in_threadpool(drone.read_frame, data)
    out = await run_in_threadpool(drone_v4.process_video_frame, model, video, frame.rgb)
    return success(f"{out['count']} couronne(s), {out['uniqueTrees']} arbre(s) unique(s).", out)


class DemoFlightRequest(CamelModel):
    max_frames: int | None = Field(None, ge=1, le=500, description="Nombre de photos à rejouer (toutes par défaut).")


@router.post("/drone/demo")
async def demo_flight(body: DemoFlightRequest, request: Request):
    """Rejoue un vol de drone réel enregistré (photos JPEG avec GPS) comme s'il arrivait en direct."""
    return StreamingResponse(_ndjson(replay.replay(request.app.state.yolo, body.max_frames,
                                                           getattr(request.app.state, "yolo_v2", None))), media_type=NDJSON,
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
