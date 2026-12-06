"""Reproduce the upstream single-seed XYZ fit across an actual optimizer interruption."""
import numpy as np
import pytest

from umap import UMAP

from atlas.geometry import neighborhood
from atlas.umap3d_optimizer import fit_3d


def test_restart_is_bitwise_identical_to_standard_umap(tmp_path):
    vectors = np.random.default_rng(128).normal(size=(72, 9)).astype("f4")
    indices, distances = neighborhood(vectors)
    expected = UMAP(n_components=3, n_neighbors=30, metric="cosine", min_dist=.1,
                    random_state=42, n_jobs=1, force_approximation_algorithm=True, compatibility_layout=True,
                    precomputed_knn=(indices.copy(), distances.copy(), None)).fit_transform(vectors)

    def interrupt(epoch, total):
        if epoch == 25:
            raise InterruptedError("simulated workstation restart")

    with pytest.raises(InterruptedError):
        fit_3d(vectors, indices, distances, tmp_path, {"fixture": "original"}, interrupt)
    with pytest.raises(ValueError, match="different"):
        fit_3d(vectors, indices, distances, tmp_path, {"fixture": "other"}, interrupt)
    resumed = []
    actual = fit_3d(vectors, indices, distances, tmp_path, {"fixture": "original"},
                    lambda epoch, total: resumed.append(epoch))
    assert resumed[0] == 25
    np.testing.assert_array_equal(actual, expected)


def test_xyz_tiles_preserve_rows_and_reject_invalid_coordinates(tmp_path):
    import gzip
    import hashlib
    from atlas.umap3d import export_tiles

    points = np.arange(33, dtype="<f4").reshape(-1, 3)
    identity = {"count": len(points), "ordered_group_sha256": "fixture-order"}
    score = {"matched_neighbors": 22, "mean_recall": .2}
    manifest = export_tiles(tmp_path, points, identity, score, chunk=4)
    parts = [gzip.decompress((tmp_path / f"{i}.bin.gz").read_bytes()) for i in range(3)]
    assert manifest["tile_sha256"] == [hashlib.sha256(part).hexdigest() for part in parts]
    assert b"".join(parts) == points.tobytes()
    assert manifest["bounds"] == [0, 30, 1, 31, 2, 32]
    points[2, 2] = np.nan
    with pytest.raises(ValueError, match="finite"):
        export_tiles(tmp_path, points, identity, score, chunk=4)
