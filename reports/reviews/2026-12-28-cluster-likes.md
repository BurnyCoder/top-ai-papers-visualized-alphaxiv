# Do tree totals agree with the papers in each cluster?

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/109) · [Reader guide](../../docs/hierarchy-map.md#search-cluster-names)

The tree shows **total likes** for the papers that pass the current filters.
It shows **paper count** beneath the total. A cluster with fewer papers can
rank first. Total likes measure accumulated likes in this snapshot. They do
not measure average popularity, scientific quality or the number of unique
readers.

## What was checked

- **Membership.** The [viewer](../../src/atlas/full_web/hierarchy-data.js)
  first applies the paper filters. It sums the likes in the point tiles
  at the automatic boundary or, once downloaded, from the individual papers.
  The two children of each merge contribute once to their parent, following
  the [child-first summation rule](https://d3js.org/d3-hierarchy/hierarchy#node_sum).
  The [tree](../../src/atlas/full_web/cluster-tree.js) keeps these totals
  separate from the current map selection. A parent and its descendants
  overlap, so adding every visible row would double count some papers.
- **Ranking.** [Name search](../../src/atlas/full_web/cluster-search.js)
  keeps exact names, prefixes and other matches in separate groups. Within a
  group it sorts by descending likes, paper count and then node number. The
  node number makes ties deterministic. Finer keyword results come after
  named results and use the same ordering. A [bounded heap](../../src/atlas/full_web/ranking.js)
  selects the prefix needed for the requested page. At the time of this check,
  the outline still followed the stored merge order.
- **Filters.** The [browser tests](../../tests/test_hierarchy_browser.py) use
  two roots where the smaller root has more likes. A subject filter reverses
  the ranking. The tests distinguish zero likes from an empty group, verify
  the accessible units, and check pagination and the transition to finer data.
  Keeping counts on screen avoids relying on a
  [hover-only title](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Global_attributes/title).
- **Independent inputs.** The [public check](../../scripts/check_full_pages.py)
  reads the paper table with [PyArrow](https://arrow.apache.org/docs/python/generated/pyarrow.parquet.read_table.html).
  It [adds each paper's likes](https://numpy.org/doc/stable/reference/generated/numpy.ufunc.at.html)
  at its automatic assignment and replays the upper merges. The
  [desktop and touch observations](../../results/2026-11-30-all/public-hierarchy-likes-verification.json)
  record the opening rows and the “mechanist” results with and without a
  minimum-like filter. Clearing the filter must restore the original order
  and totals. The checks use Edge with two viewport and input configurations.

## Reproduce the comparison

```powershell
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py -k "tree_likes or tree_search or deployment_checks"
```

For a second route, use the [first partition and merge table](../../docs/hierarchy-export.md).
Place the hierarchy files in `release/` and the matching snapshot's
`papers.parquet` in `tables/`. This example walks **down** from each recorded
node to the first partition, selects the corresponding paper rows and
checks the sums directly. The observed queries are above that partition.

```python
import json
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq

file = Path("results/2026-11-30-all/public-hierarchy-likes-verification.json")
views = json.loads(file.read_bytes())["browser"]
likes = pq.read_table("tables/papers.parquet", columns=["likes"])["likes"].to_numpy()
start = pq.read_table("release/cut-100000.parquet", columns=["node"])["node"].to_numpy()
pairs = pq.read_table("release/merges.parquet", columns=["left", "right"])
left, right = (pairs[key].to_numpy() for key in ("left", "right"))
n = len(start)
assert n == len(likes)
boundary = 2 * n - len(np.unique(start))

def verify(row, minimum):
    todo, groups = [row["node"]], []
    while todo:
        node = todo.pop()
        if node < boundary:
            groups.append(node)
        else:
            todo.extend((int(left[node - n]), int(right[node - n])))
    keep = np.isin(start, groups) & (likes >= minimum)
    assert (int(likes[keep].sum()), int(keep.sum())) == (row["likes"], row["papers"])

for view in views:
    tree = view["hierarchy"]["tree"]
    for row in tree["rows"]:
        verify(row, 0)
    search = view["hierarchy"]["search"]
    for key, minimum in (("rows", 0), ("filtered_rows", search["minimum_likes"])):
        for row in search[key]:
            verify(row, minimum)
            print(view["viewport"], minimum, row["node"], row["likes"], row["papers"])
```

The check covers the captured paths and filters. It leaves the saved
[assignments and Qwen labels](../posthoc/2026-12-27-hierarchy.md) unchanged.
Repeated names identify distinct groups and can occur at different depths.
