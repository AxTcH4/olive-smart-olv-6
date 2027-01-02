"""Analyse relancée : les instantanés pointent vers les observations du job qui a enregistré l'acquisition."""
from types import SimpleNamespace
from uuid import uuid4

from app import config
from app.change_detection.service import _with_registered_observations
from app.common import job_store


def test_rerun_uses_observations_of_the_job_that_registered_the_acquisition(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    first_job, rerun = uuid4(), uuid4()
    old = {"acquisitionId": "A", "acquisitionDate": "2019-06-15", "observations": [{"observationId": "o-old"}]}
    new = {"acquisitionId": "A", "acquisitionDate": "2019-06-15", "observations": [{"observationId": "o-new"}]}
    job_store.save_processing(first_job, {"acquisitions": [old]})
    job_store.save_processing(rerun, {"acquisitions": [new]})
    request = SimpleNamespace(job_id=rerun, trees=[SimpleNamespace(snapshots=[SimpleNamespace(observation_id="o-old")])])

    assert _with_registered_observations(request, [new]) == [old]


def test_first_run_keeps_its_own_observations(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    acq = {"acquisitionId": "A", "acquisitionDate": "2019-06-15", "observations": [{"observationId": "o1"}]}
    request = SimpleNamespace(job_id=uuid4(), trees=[SimpleNamespace(snapshots=[SimpleNamespace(observation_id="o1")])])
    assert _with_registered_observations(request, [acq]) == [acq]
