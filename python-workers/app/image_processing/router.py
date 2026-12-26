from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

from ..common import telemetry
from ..common.api_response import WorkerError, success
from . import imagery
from .service import ProcessingJobRequest, process

router = APIRouter(prefix="/processing", tags=["Image Processing Worker"])


@router.post("/jobs/{job_id}")
async def process_job(job_id: UUID, body: ProcessingJobRequest, request: Request):
    """Récupère les images des acquisitions, détecte les couronnes dans la parcelle et renvoie les observations."""
    with telemetry.measure_job("image-processing"):
        result = await run_in_threadpool(process, job_id, body, request.app.state.yolo)
    count = sum(len(b.observations) for b in result.batches)
    return success(f"{count} observation(s) produite(s) pour {len(result.batches)} acquisition(s).", result)


@router.post("/images")
async def upload_image(request: Request, filename: str = Query("image", max_length=255),
                       gsd_cm: float = Query(imagery.DEFAULT_UPLOAD_GSD_CM, alias="gsdCm", gt=0, le=100)):
    """Reçoit les octets d'une image drone (GeoTIFF, ou JPEG/PNG avec GPS EXIF) et la stocke en GeoTIFF géoréférencé.

    La réponse donne l'emprise WGS 84 (pour créer la parcelle) et la référence à passer à POST /processing/jobs.
    """
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > imagery.MAX_UPLOAD_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (100 Mo maximum).")
    data = await request.body()
    if len(data) > imagery.MAX_UPLOAD_BYTES:
        raise WorkerError(413, "IMAGE_TOO_LARGE", "Image trop volumineuse (100 Mo maximum).")
    stored = await run_in_threadpool(imagery.store_upload, data, gsd_cm)
    return success(f"Image '{filename}' enregistrée ({stored['georeferencing']}).", stored)
