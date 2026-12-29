# Clearing a cluster in the point cloud

The [map guide](../../docs/hierarchy-map.md#open-a-branch) gives **Within … ×**
and **Back** different jobs. Clearing should show the surrounding papers at
the current scale. Back should undo a navigation step. Restoring the first
saved camera for both controls lost the last cluster after a nested visit.
Direct selection from Topics can also leave no saved camera to restore.

## What determines the center

The [viewer](../../src/atlas/full_web/explore.js) measures the outgoing
branch before it widens the paper filter. This preserves subject, date,
search and like constraints and distinguishes clusters with identical names.
The [plot](../../src/atlas/full_web/plot.js) reuses the trimmed screen bounds
used to open a cluster. Panning at fixed scale follows the geometry of
[D3 translateTo](https://d3js.org/d3-zoom#zoom_translateTo). In a rotated view
the pan follows the screen axes, as in [OrbitControls](https://threejs.org/docs/pages/OrbitControls.html).

Sampling and trimming reduce the influence of distant papers. The center can
fall between groups of points. It need not coincide with a paper, a text
label or the mean of the embedding vectors. When no papers match, there is
no center to measure. Clearing then uses the saved view if available.

## Checks

The [browser tests](../../tests/test_hierarchy_browser.py) pick known papers
after a pan and a clear. They cover nested visits, repeated names, mouse and
touch, manual resolution, automatic zoom, PCA, rotated 3D, empty results,
Reset and Back. A check that only counted visible papers would miss the
original problem.

```sh
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py -k "clear_branch or click_cluster_name_opens_exact"
```

For a separate check on the full catalog, I opened distinct search results
named *mechanistic interpretability* in 2D and rotated 3D. I reconstructed
their members from the released paths and merges and projected the saved
paper coordinates with the [WebGL uniforms](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/getUniform).
After panning and clearing, each midpoint returned to the center of the
canvas within a pixel. The scale and orientation stayed fixed. Automatic
resolution can change the labels as the surrounding points return.

This checks navigation on the existing release. It changes no coordinates,
memberships, labels or scientific results.
