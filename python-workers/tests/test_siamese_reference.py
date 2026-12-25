"""Le Siamese porté dans le worker doit redonner les scores de l'étude Deep Learning sur le Test OQDS.

Nécessite les données OQDS (non versionnées) : définir OQDS_DIR, le dossier qui contient
  raster_data/2019_WV2_RGB.tif, raster_data/2021_WV2_RGB.tif, oqds_features_splits.csv et test_predictions.csv.
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app import config
from app.change_detection import siamese

OQDS = Path(os.environ.get("OQDS_DIR", "")) if os.environ.get("OQDS_DIR") else None
pytestmark = pytest.mark.skipif(OQDS is None, reason="OQDS_DIR non défini")


def test_scores_identiques_a_l_etude():
    trees = pd.read_csv(OQDS / "oqds_features_splits.csv", usecols=["tree_id", "x", "y", "split"])
    trees = trees[trees.split == "test"].reset_index(drop=True)
    expected = pd.read_csv(OQDS / "test_predictions.csv").set_index("tree_id").score_ensemble

    model = siamese.load_model(config.THREADS)
    rgb = {"bands": (1, 2, 3)}
    table, summary = siamese.compare(model, {"path": OQDS / "raster_data/2019_WV2_RGB.tif", **rgb},
                                     {"path": OQDS / "raster_data/2021_WV2_RGB.tif", **rgb},
                                     trees.x.to_numpy(), trees.y.to_numpy())
    got = pd.Series(table.score.to_numpy(), index=trees.tree_id)
    common = expected.index.intersection(got.dropna().index)
    # 6 arbres collés au bord est de l'image sont exclus (le patch de 32 px sortirait de l'image)
    assert len(common) >= len(expected) - 6
    assert np.abs(got[common] - expected[common]).max() < 1e-6
    assert not summary["suspended"]
