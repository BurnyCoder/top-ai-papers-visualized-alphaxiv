# Finding the last cluster in the tree

The [map highlight](2026-12-29-cluster-highlight.md) already identified the
branch a reader had just left. On the earlier viewer, returning after closing
its parent left no highlighted row in the tree. The same failure occurred
when a map label was opened during an unrelated tree search.

## What identifies the cluster

The [viewer](../../src/atlas/full_web/explore.js) passes the saved node ID to
the [tree](../../src/atlas/full_web/cluster-tree.js). The highlighted row
can be above or below the current map resolution. Using the map color, label
text or a paper's current topic to find that row would be ambiguous. A branch
still limiting the papers keeps its own current state. When the filter is gone,
the button's accessible name identifies the highlighted cluster separately
from [keyboard focus](https://www.w3.org/WAI/ARIA/apg/patterns/treeview/).

## What the checks distinguish

- The [browser tests](../../tests/test_hierarchy_browser.py) use a forest with
  repeated names. They close the parent, leave the tree tab and clear the
  branch. The expected row must already be in the list viewport before the
  test can focus or click it. The document must keep its position and the
  map must have keyboard focus.
- An earlier test required the old scroll offset even when it clipped the
  returned row. Separate cases now require exact restoration for a visible
  row and a scroll for a clipped one. A later manual scroll must survive a
  resolution change. The [deployment check](../../scripts/check_full_pages.py)
  also compares the visible row and map label by ID before clearing both.
- [Search restoration](../../src/atlas/full_web/cluster-search.js) waits for
  the keyword results. A matching page keeps its query and scroll position
  if the row fits. When the saved page lacks the node, the hierarchy reveals
  its path. New navigation cancels a pending restoration.

## Full catalog

In the [desktop](../../docs/images/cluster-tree-return.png) and
[phone](../../docs/images/cluster-tree-return-mobile.png) examples, the
highlighted *mechanistic interpretability* cluster has a child with the
same name. The 2D check opened the parent and the rotated 3D check opened
the child. In each case the tree matched the label ID and the highlighted
point indices matched the descendant papers reconstructed from the
[released merges and assignments](../../results/2026-11-30-all/posthoc-hierarchy-release.json).

For a separate scroll check, open *Graphs of bounded degree*, choose
**Overview** in the tree, switch to **Topics** and clear **Within … ×**.
The row initially lay below the list viewport on both desktop and phone.
It returned fully in view, with the map still focused. The phone check
used a touch viewport in Edge. These are navigation checks on the frozen
catalog. They do not evaluate the accuracy of generated cluster names.
