# Exploratory 3D display for All papers

Registered on 6 December 2026 before fitting. The target is the complete frozen all-paper census in the published display order. We will fit one independent three-dimensional UMAP using the archived embeddings and the audited 30-neighbor cosine graph. All display parameters match the published 2D fit, including seed 42, minimum distance 0.1, the compatibility optimizer and the library's epoch schedule. The published 10D topic assignments supply point colors in both views. [Full-catalog numerical protocol](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/8fb1c850a7ac4598edf94c199562990ea7e7f8eb/reports/all/numerical-protocol.md) · [Frozen display release](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/8fb1c850a7ac4598edf94c199562990ea7e7f8eb/results/2026-11-30-all/public-display-map-verification.json) · [UMAP parameters](https://umap-learn.readthedocs.io/en/latest/parameters.html) · [Reusing a graph](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html)

The descriptive outcome is mean recall at ten in the native XYZ coordinates. For every paper, rank the other papers by Euclidean distance in XYZ, break ties by frozen group order, count the overlap with its first ten original cosine neighbors and divide the pooled count by ten times the census size. Check the original audit rows against an exhaustive XYZ search. Report the observed score regardless of direction. The registered comparison and its seed interval concern the 2D display. [Scoring implementation](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/8fb1c850a7ac4598edf94c199562990ea7e7f8eb/src/atlas/full_recall.py) · [Registration](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/8fb1c850a7ac4598edf94c199562990ea7e7f8eb/reports/all/preregistration.md)

The release requires finite coordinates for every ordered paper, exact agreement between exported float32 tiles and fitted coordinates, and a live search and selection check in both views. The browser will load XYZ on demand. A small fixture will check that interrupting and resuming the optimizer produces the same coordinates as the uninterrupted library implementation. [UMAP compatibility optimizer](https://github.com/lmcinnes/umap/blob/release-0.6.0/umap/layouts.py)

<!-- umap3d-results:start -->

## Measured neighbor retention

Both fits use the same 3,502,876 papers and original cosine neighbors. The 3D score uses Euclidean distances in XYZ, so rotating or zooming the camera has no effect on the score. [2D counts](../../results/2026-11-30-all/layout-recall.json) · [3D counts and rank audit](../../results/2026-11-30-all/umap-3d.json)

| Layout | Original neighbors retained | Possible matches | Mean recall at ten |
|---|---:|---:|---:|
| 2D UMAP | 811,543 | 35,028,760 | 2.317% |
| 3D UMAP | 3,211,820 | 35,028,760 | 9.169% |

The exhaustive XYZ audit found 0 disagreements across 128 sampled papers. The measurement describes one display seed on this census. [Coordinate manifest](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/bc50349a42e007fe05f4c5b7852d71b67b3398da/snapshots/2026-11-30-all/web/umap3d/manifest.json) · [Public file verification](../../results/2026-11-30-all/public-umap-3d-verification.json)

<!-- umap3d-results:end -->
