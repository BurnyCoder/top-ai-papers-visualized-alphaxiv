"""Exercise the native ParHAC adapter on tiny synthetic CSR graphs, without project data."""

import math
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def invoke(binary, offsets, ids, weights, *, valid=True):
    """Write all three little-endian arrays and consume exactly one file of binary triples."""
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for name, fmt, values in (
            ("indptr.i64", "q", offsets),
            ("indices.i32", "i", ids),
            ("weights.f32", "f", weights),
        ):
            (root / name).write_bytes(struct.pack(f"<{len(values)}{fmt}", *values))
        out = root / "tree.f64"
        result = subprocess.run([binary, root, out], capture_output=True, timeout=30)
        if valid:
            assert result.returncode == 0, result.stderr.decode()
            return list(struct.iter_unpack("<ddd", out.read_bytes()))
        assert result.returncode == 1 and not out.exists(), result.stderr.decode()
        return []


def replay(n, merges):
    """Each child must be live, so no paper can be lost, duplicated, or used before creation."""
    live = {i: (i,) for i in range(n)}
    for parent, (left, right, score) in enumerate(merges, n):
        assert left.is_integer() and right.is_integer() and 0 < score <= 1
        live[parent] = tuple(sorted(live.pop(int(left)) + live.pop(int(right))))
    return sorted(live.values())


def main(binary):
    """Avoid relying on random merge choices for ties. Verify raw similarities on a unique path."""
    # Two linked pairs and an isolated last paper. No invented root connects the components.
    pairs = invoke(binary, [0, 1, 2, 3, 4, 4], [1, 0, 3, 2], [0.8, 0.8, 0.6, 0.6])
    assert replay(5, pairs) == [(0, 1), (2, 3), (4,)]
    assert all(math.isclose(row[2], score, rel_tol=1e-6) for row, score in zip(pairs, (0.8, 0.6)))
    # Average linkage divides the one remaining edge by both possible cross-group pairs.
    chain = invoke(binary, [0, 1, 3, 4], [1, 0, 2, 1], [1, 1, 0.25, 0.25])
    assert replay(3, chain) == [(0, 1, 2)]
    assert [row[2] for row in chain] == [1, 0.125]
    assert set(chain[0][:2]) == {0, 1}
    # Larger tied star exercises parallel merges. Edgeless graphs have zero records.
    star = invoke(binary, [0, 32, *range(33, 65)], [*range(1, 33), *([0] * 32)], [1] * 64)
    assert replay(33, star) == [tuple(range(33))]
    assert invoke(binary, [0, 0, 0], [], []) == []
    assert invoke(binary, [0, 0], [], []) == []
    # Bad CSR must fail before entering native parallel graph operations.
    invoke(binary, [0, 1, 1], [1], [1], valid=False)
    invoke(binary, [0, 1, 2], [1, 0], [1, 0.5], valid=False)
    invoke(binary, [0, 1, 2], [1, 0], [math.nan, math.nan], valid=False)
    invoke(binary, [0, 1], [0], [1], valid=False)
    invoke(binary, [0, 2, 1], [1], [1], valid=False)
    invoke(binary, [0, 2, 4], [1, 1, 0, 0], [1] * 4, valid=False)
    print("ParHAC synthetic CLI checks passed")


if __name__ == "__main__":
    main(sys.argv[1])
