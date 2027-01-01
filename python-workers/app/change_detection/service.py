"""Change Detection Worker : indicateurs de changement par arbre suivi (treeId fourni par tree-tracking-service)."""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

import numpy as np
from pydantic import conlist

from ..common import job_store
from ..common.schemas import CamelModel
from . import siamese

SIAMESE_GSD_RANGE_M = (0.3, 0.7)


class SnapshotRef(CamelModel):
    acquisition_id: UUID
    observation_id: UUID


class TreeSnapshots(CamelModel):
    tree_id: UUID
    snapshots: conlist(SnapshotRef, min_length=1)


class ChangeDetectionJobRequest(CamelModel):
    job_id: UUID
    trees: conlist(TreeSnapshots, min_length=1)


class TreeIndicators(CamelModel):
    tree_id: UUID
    from_acquisition_id: UUID
    to_acquisition_id: UUID
    change_score: float
    crown_area_variation: float
    vegetation_variation: float
    quality_status: str
    reliable: bool


class SkippedTree(CamelModel):
    tree_id: UUID
    reason: str


class ComparisonSummary(CamelModel):
    from_acquisition_id: UUID
    to_acquisition_id: UUID
    trees: int
    alert_rate: float
    suspended: bool


class ChangeDetectionResult(CamelModel):
    job_id: UUID
    model_version: str
    threshold: float
    indicators: list[TreeIndicators]
    skipped: list[SkippedTree]
    comparisons: list[ComparisonSummary]
    warnings: list[str]


def detect_changes(request: ChangeDetectionJobRequest, model: siamese.SiameseModel) -> ChangeDetectionResult:
    stored = job_store.load_processing(request.job_id)
    acquisitions = _with_registered_observations(request, stored["acquisitions"])
    acquisitions = sorted(acquisitions, key=lambda a: a["acquisitionDate"])
    by_id = {a["acquisitionId"]: a for a in acquisitions}
    observations = {o["observationId"]: (a["acquisitionId"], o) for a in acquisitions for o in a["observations"]}
    order = {a["acquisitionId"]: i for i, a in enumerate(acquisitions)}
    last = acquisitions[-1]

    skipped, warnings = [], []
    groups: dict[str, list] = defaultdict(list)       # acquisition de référence -> [(treeId, obs réf, obs finale)]
    for tree in request.trees:
        snaps = sorted((s for s in tree.snapshots if str(s.observation_id) in observations),
                       key=lambda s: order[str(s.acquisition_id)])
        if not snaps:
            skipped.append(SkippedTree(tree_id=tree.tree_id, reason="UNKNOWN_OBSERVATIONS"))
            continue
        first = snaps[0]
        if str(first.acquisition_id) == last["acquisitionId"]:
            skipped.append(SkippedTree(tree_id=tree.tree_id, reason="NO_LATER_ACQUISITION"))
            continue
        final = next((s for s in snaps if str(s.acquisition_id) == last["acquisitionId"]), None)
        groups[str(first.acquisition_id)].append((
            tree.tree_id, observations[str(first.observation_id)][1],
            observations[str(final.observation_id)][1] if final else None))

    if len(acquisitions) < 2:
        warnings.append("Une seule acquisition dans la période : aucune comparaison temporelle possible.")

    indicators, comparisons = [], []
    for ref_id, items in groups.items():
        before, after = by_id[ref_id], last
        if not all(SIAMESE_GSD_RANGE_M[0] <= a["gsdM"] <= SIAMESE_GSD_RANGE_M[1] for a in (before, after)):
            skipped += [SkippedTree(tree_id=t, reason="OUT_OF_MODEL_DOMAIN") for t, _, _ in items]
            warnings.append(f"Comparaison {before['acquisitionDate']} -> {after['acquisitionDate']} ignorée : le Siamese v2 "
                            "est entraîné sur des images d'environ 0,5 m.")
            continue
        xs = np.array([o["x"] for _, o, _ in items])
        ys = np.array([o["y"] for _, o, _ in items])
        table, summary = siamese.compare(model, {"path": before["path"], "bands": before["bands"]},
                                         {"path": after["path"], "bands": after["bands"]}, xs, ys)
        comparisons.append(ComparisonSummary(from_acquisition_id=ref_id, to_acquisition_id=after["acquisitionId"],
                                             trees=summary["trees"], alert_rate=round(summary["alertRate"], 5),
                                             suspended=summary["suspended"]))
        if summary["suspended"]:
            warnings.append(f"Lot {before['acquisitionDate']} -> {after['acquisitionDate']} suspendu (G4) : taux d'alerte "
                            f"{summary['alertRate']:.1%} hors de la plage calibrée ; aucune décision n'est validée.")
        for (tree_id, obs_ref, obs_last), row in zip(items, table.itertuples()):
            if not row.inside:
                skipped.append(SkippedTree(tree_id=tree_id, reason="OUTSIDE_IMAGE"))
                continue
            area_var = (obs_last["crownArea"] - obs_ref["crownArea"]) / obs_ref["crownArea"] if obs_last else -1.0
            status = siamese.DECISIONS[row.decision]
            indicators.append(TreeIndicators(
                tree_id=tree_id, from_acquisition_id=ref_id, to_acquisition_id=after["acquisitionId"],
                change_score=round(float(row.score), 6), crown_area_variation=round(float(area_var), 4),
                vegetation_variation=round(float(row.exg_after - row.exg_before), 5),
                quality_status=status, reliable=status in siamese.RELIABLE))

    return ChangeDetectionResult(job_id=request.job_id, model_version="siamese_v2", threshold=model.threshold,
                                 indicators=indicators, skipped=skipped, comparisons=comparisons, warnings=warnings)


def _with_registered_observations(request: ChangeDetectionJobRequest, acquisitions: list[dict]) -> list[dict]:
    """Remplace une acquisition dont Tree Tracking garde les observations d'un job précédent (analyse relancée)."""
    wanted = {str(s.observation_id) for t in request.trees for s in t.snapshots}
    stale = {a["acquisitionId"] for a in acquisitions
             if not any(o["observationId"] in wanted for o in a["observations"])}
    if not stale:
        return acquisitions
    earlier = job_store.acquisitions_from_other_jobs(stale, request.job_id)
    result = []
    for acq in acquisitions:
        replacement = next((e for e in earlier.get(acq["acquisitionId"], [])
                            if any(o["observationId"] in wanted for o in e["observations"])), None)
        result.append(replacement or acq)
    return result
