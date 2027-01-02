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


def acquisitions_from_other_jobs(acquisition_ids: set[str], exclude: UUID) -> dict[str, list[dict]]:
    """Acquisitions déjà traitées par d'autres jobs, les plus récents d'abord.

    Une analyse relancée sur la même parcelle retrouve ses acquisitions déjà enregistrées dans Tree Tracking :
    les instantanés des arbres pointent alors vers les observations du job qui les a enregistrées.
    """
    found: dict[str, list[dict]] = {}
    root = config.STORAGE_DIR / "jobs"
    if not root.exists():
        return found
    files = sorted(root.glob("*/processing.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    for f in files:
        if f.parent.name == str(exclude):
            continue
        try:
            content = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for acq in content.get("acquisitions", []):
            if acq.get("acquisitionId") in acquisition_ids:
                found.setdefault(acq["acquisitionId"], []).append(acq)
    return found
