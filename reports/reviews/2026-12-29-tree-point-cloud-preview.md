# Cluster tree previews in the point cloud · 29 December 2026

## What identifies the papers

The [tree](../../src/atlas/full_web/tree-preview.js) reads a node ID from
the hovered row. A search result and an expanded row for the same node
must produce the same preview. A text match would confuse identically named
clusters. Matching the map's current color would miss a parent spanning
several groups or include other papers from a coarser group.

The [hierarchy reader](../../src/atlas/full_web/hierarchy-data.js) visits
each loaded tree in [depth-first order](https://usaco.guide/gold/tree-euler).
Every node covers a contiguous range of leaf positions because the traversal
finishes each child before visiting its sibling. Before the lower tree loads,
all papers assigned to a boundary node share that node's position. Loading
the lower tree indexes individual leaves while checking each assignment
against the published boundary. If the check fails, the previous index stays
available. A test swaps papers between two same-sized groups to check this.

The [WebGL shader and Canvas fallback](../../src/atlas/full_web/plot.js)
intersect that range with the existing visibility mask. Only the displayed
colors and drawing priority change. The map keeps its resolution, camera,
selection and saved highlight. See the [map guide](../../docs/hierarchy-map.md#preview-a-tree-row)
for the controls and a screenshot.

## Checks and limits

- The [browser tests](../../tests/test_hierarchy_browser.py) independently
  assemble the member lists from synthetic merge pairs. They compare every
  loaded node before and after the detailed tree arrives. The fixture has
  disconnected roots and siblings sharing the same name.
- Marker pixels distinguish a correctly highlighted node from a highlighted
  parent, a sibling or a row with only a highlighted label. Other cases cover
  filter exclusions, isolation, scrolling, keyboard focus, opening a branch,
  dismissal and restoration of the saved node.
- For the [frozen catalog](../../results/2026-11-30-all/posthoc-hierarchy-release.json),
  the broad cluster, the filtered subset and two same-named results matched
  paper sets reconstructed from the paths and merges. The check compared the
  visible paper IDs in the shader interval with those sets. The [deployment
  check](../../scripts/check_full_pages.py) also exercises the collection root.
- The full-catalog check used Edge with a software WebGL implementation and a
  touch viewport for the phone layout. A touchscreen tap opens a branch.
  Hover requires a pointing device. Points can overlap or lie beyond the
  current view. These checks address navigation and rendering only.
