# Cluster tree review

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/103) · [Navigation guide](../../docs/hierarchy-map.md#browse-the-cluster-tree)

The tree displays the [existing exploratory hierarchy](../posthoc/2026-12-27-hierarchy.md).
This review checks whether the viewer presents the saved edges, labels, counts
and selections faithfully. The change involves no clustering or naming run.

## Failure cases

- **Missing ancestors or disconnected roots.** The broadest automatic preset
  need not contain the roots. The [data reader](../../src/atlas/full_web/hierarchy-data.js)
  includes every automatic-boundary or upper node without a parent. It keeps
  the stored child order and uses the [merge numbering convention](https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html).
  The [resolution control](../../src/atlas/full_web/hierarchy.js) permits the
  actual roots in manual mode and retains the original minimum for automatic zoom.
- **Two branches share a name.** Controls carry node IDs. The
  [browser fixture](../../tests/test_hierarchy_browser.py) follows repeated labels
  and switches between components. The single root of the public tree is
  identified as the full collection alongside its potentially narrow sample label.
- **A filter or late response changes the wrong view.** The tree counts all
  groups under the paper filters. The branch and topic controls narrow the
  map. The tests cover disabled names when no papers match, failed lower-tree
  downloads and a late response after a parent was closed. Both the disclosure
  arrow and the name use the same validated lower tree.
- **Deep branches lose their context.** The [panel](../../src/atlas/full_web/cluster-tree.js)
  uses [nested lists and disclosure controls](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/).
  It limits the displayed depth and allows moving up. A regression test caught
  lost expansion state when going back. It now compares the expanded rows and
  scroll position after multiple visits to the original view.

## Public checks

The [release check](../../scripts/check_full_pages.py) independently accumulates
group sizes from the automatic assignments and verified upper merges. The
[public observations](../../results/2026-11-30-all/public-hierarchy-tree-verification.json)
store the opening rows under `browser[].hierarchy.tree.rows`, including parent
IDs, names, paper counts, expansion state and whether each node represents a
current map group. The browser also opens the root, checks its first split,
returns to the starting cut, and follows a map label to its matching tree row.

The desktop click and emulated phone tap reached the same branch. The
opening rows matched the [downloadable linkage](../../docs/hierarchy-export.md)
and Qwen names. The current groups in each opening tree summed to the whole
catalog. To reproduce the edge and count comparison, place the downloaded
`merges.parquet` under `release/` and run the following from the checkout.

```python
from pathlib import Path
import json
import pyarrow.parquet as pq

file = Path("results/2026-11-30-all/public-hierarchy-tree-verification.json")
for view in json.loads(file.read_bytes())["browser"]:
    tree = view["hierarchy"]["tree"]
    rows = {r["node"]: r for r in tree["rows"]}
    assert len(rows) == len(tree["rows"])
    internal = [i for i in rows if i >= view["all_points"]]
    merges = pq.read_table("release/merges.parquet", filters=[("node", "in", internal)])
    assert len(merges) == len(internal)
    for merge in merges.to_pylist():
        row = rows[merge["node"]]
        assert row["papers"] == merge["size"]
        if row["expanded"]:
            pair = {r["node"] for r in rows.values() if r["parent"] == row["node"]}
            assert pair == {merge["left"], merge["right"]}
    total = sum(r["papers"] for r in rows.values() if r["on_map"])
    assert total == view["all_points"]
    print(view["viewport"], len(rows), total, tree["split_k"])
```

These checks cover the captured paths and screen sizes. They do not establish
the quality of the names, that every node was opened, or compatibility with
every physical phone. The [earlier label review](2026-12-28-topic-navigation.md)
describes the separate map checks and the limits of interpreting sampled names.
