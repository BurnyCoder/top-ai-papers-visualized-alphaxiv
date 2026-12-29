# Zooming into a cluster with the surrounding papers visible

## What changed

The [earlier viewer](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/c737d5d885215a293b1915d02837de18f925cf4c/src/atlas/full_web/hierarchy-data.js)
excluded outside papers before rendering a branch. Making those papers visible
also risks including them in the camera bounds, paper list and subcluster totals.
The [filter](../../src/atlas/full_web/hierarchy-data.js) now distinguishes
hidden, surrounding and foreground papers in the existing visibility buffer.
Paper filters apply to every point. Only members of the selected branch
contribute to its list and totals.

The [camera](../../src/atlas/full_web/plot.js) frames the selected papers.
The [labels](../../src/atlas/full_web/map-labels.js) give their subclusters
priority when space is limited. The [tree](../../src/atlas/full_web/cluster-tree.js)
can show a map dot beside a neighboring topic while the **Topics** tab remains
scoped to the current branch. Clearing the branch still uses the
[previous overview highlight](2026-12-29-cluster-tree-return.md).

## Checks

- The [browser tests](../../tests/test_hierarchy_browser.py) put the selected
  and surrounding papers on a circle. They pan to a paper in another component,
  measure its pixels, hover it and open its details. They compare WebGL, the
  Canvas fallback and 3D picking. A separate fixture places a more popular
  outside paper directly behind a member of the selected group.
- The [deployment check](../../scripts/check_full_pages.py) compares map
  labels with the saved node IDs and paper assignments. Turning off **Show
  other clusters** must leave the expected children and keep the zoom.
- The [desktop](../../docs/images/hierarchy-surroundings.png) and
  [phone](../../docs/images/hierarchy-surroundings-mobile.png) examples use
  the first *mechanistic interpretability* result by total likes. For this
  branch and a same-named child in rotated 3D, the foreground paper IDs
  matched the descendants reconstructed from the [released merges and
  assignments](../../results/2026-11-30-all/posthoc-hierarchy-release.json).
  Every other row was drawable. Turning off the checkbox left exactly those
  descendants in the renderer and preserved the camera. Panning, opening
  another map label and using **Back** restored the prior view on desktop
  and in the touch viewport.

## Limits

The phone check used an Edge touch viewport. Labels compete for space and a
visible point can be behind another marker. The paper count covers the map
beyond the current screen. These checks cover navigation on the existing
projection and hierarchy. Nearby coordinates do not establish that papers
belong to the same topic.
