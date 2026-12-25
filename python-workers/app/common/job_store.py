"""Stockage des observations d'un job : le Change Detection Worker relit ce que l'Image Processing Worker a produit."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from .. import config
from .api_response import WorkerError


def job_dir(job_id: UUID) -> Path:
    d = config.STORAGE_DIR / "jobs" / str(job_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_processing(job_id: UUID, content: dict) -> None:
    (job_dir(job_id) / "processing.json").write_text(json.dumps(content), encoding="utf-8")


def load_processing(job_id: UUID) -> dict:
    path = config.STORAGE_DIR / "jobs" / str(job_id) / "processing.json"
    if not path.exists():
        raise WorkerError(409, "PROCESSING_NOT_DONE",
                          f"Aucune image traitée pour le job {job_id} : appeler d'abord /processing/jobs/{job_id}.")
    return json.loads(path.read_text(encoding="utf-8"))
