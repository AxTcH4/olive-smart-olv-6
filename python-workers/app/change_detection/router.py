from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from ..common import telemetry
from ..common.api_response import WorkerError, success
from .service import ChangeDetectionJobRequest, detect_changes

router = APIRouter(prefix="/change-detection", tags=["Change Detection Worker"])


@router.post("/jobs")
async def change_detection_job(body: ChangeDetectionJobRequest, request: Request):
    """Compare, pour chaque arbre suivi, sa première acquisition à la dernière acquisition du job."""
    model = request.app.state.siamese
    if model is None:
        raise WorkerError(503, "MODEL_UNAVAILABLE", "Le modèle Siamese v2 n'est pas chargé.")
    with telemetry.measure_job("change-detection"):
        result = await run_in_threadpool(detect_changes, body, model)
    return success(f"Indicateurs calculés pour {len(result.indicators)} arbre(s).", result)
