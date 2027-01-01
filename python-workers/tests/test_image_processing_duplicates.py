"""Les couronnes détectées deux fois ne partent pas en double vers Tree Tracking."""
from app.image_processing.service import _drop_duplicates


def _obs(x0, y0, size):
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"crownGeometry": {"type": "Polygon", "coordinates": [ring]}}


def test_duplicate_crown_is_dropped_and_larger_kept():
    obs = [_obs(0, 0, 1.0), _obs(0.02, 0.02, 0.98), _obs(5, 5, 1.0)]
    internal = [{"i": 0}, {"i": 1}, {"i": 2}]
    kept, kept_internal = _drop_duplicates(obs, internal)
    assert [k["i"] for k in kept_internal] == [0, 2]
    assert len(kept) == 2


def test_touching_neighbours_are_kept():
    obs = [_obs(0, 0, 1.0), _obs(0.7, 0, 1.0)]
    kept, _ = _drop_duplicates(obs, [{}, {}])
    assert len(kept) == 2
