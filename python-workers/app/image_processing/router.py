from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from ..common import telemetry
from ..common.api_response import success
from .service import ProcessingJobRequest, process

router = APIRouter(prefix="/processing", tags=["Image Processing Worker"])


@router.post("/jobs/{job_id}")
async def process_job(job_id: UUID, body: ProcessingJobRequest, request: Request):
    """Récupère les images des acquisitions, détecte les couronnes dans la parcelle et renvoie les observations."""
    with telemetry.measure_job("image-processing"):
        result = await run_in_threadpool(process, job_id, body, request.app.state.yolo)
    count = sum(len(b.observations) for b in result.batches)
    return success(f"{count} observation(s) produite(s) pour {len(result.batches)} acquisition(s).", result)
