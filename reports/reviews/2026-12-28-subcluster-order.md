# Does each parent show its most liked child first?

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/111) · [Reader guide](../../docs/hierarchy-map.md#browse-the-cluster-tree)

The [previous viewer](../../results/2026-11-30-all/public-hierarchy-likes-verification.json)
ranked search matches by total likes but displayed children in merge order.
The [current tree](../../src/atlas/full_web/cluster-tree.js) orders each
parent's children separately, following the [hierarchy sorting pattern](https://d3js.org/d3-hierarchy/hierarchy#node_sort).
More total likes on matching papers come first. More matching papers break
ties, then the higher node ID. The same comparison applies within each
[search match category](../../src/atlas/full_web/cluster-search.js).

## What could go wrong?

- **Reordering the data.** The [hierarchy reader](../../src/atlas/full_web/hierarchy-data.js)
  returns a [typed array view](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/TypedArray/subarray)
  into the stored merge pairs. Sorting that view in place would edit the data.
  The tree copies the IDs for each visible group of siblings before sorting.
  Descendants travel with their parent. The map and download keep the original pairs.
- **Showing stale totals.** In the full catalog, select **2000** in **Year**.
  Quantum theory moves above Learning-based analysis under All papers.
  Clearing the year restores the opposite order. Both desktop and touch
  reproduced this reversal in the installed viewer. The displayed totals
  matched the sums over papers dated in that year in the release table.
- **Breaking navigation.** The [browser regression](../../tests/test_hierarchy_browser.py)
  first failed with the original merge order. It checks nested groups,
  repeated names, individual papers, tied totals, empty matches, loading
  finer branches and moving to the first child with the right arrow.

## Reproduce the checks

```powershell
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py -k "tree_orders_children or tree_back or deployment_checks"
```

The [public check](../../scripts/check_full_pages.py) sums likes from the
paper table independently of the plotted points. It checks each visible
parent's children in order, applies a minimum likes filter, checks again,
then clears the filter and compares the entire outline. It also checks the
two children revealed by opening a label on the map.

The [desktop and phone observations](../../results/2026-11-30-all/public-hierarchy-sibling-order-verification.json)
record these rows under `hierarchy.tree.rows` and `hierarchy.tree.filtered_rows`.
The focused branch records the order under `hierarchy.drill.tree_order`.
As a second check, the [downloaded merge table and first partition](2026-12-28-cluster-likes.md#reproduce-the-comparison)
identified the papers under each displayed node. Summing their likes
directly reproduced the recorded order in both layouts.
The minimum likes filter changed the totals but left the opening pairs in
the same order. The year and subject checks exercise actual reversals.
These checks cover the sampled views and actions. They do not assess the
quality of the topic labels.
