# Opening a cluster from its map label

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/101) · [Map guide](../../docs/hierarchy-map.md#open-a-branch)

The question was whether activating a map name opens exactly the children of
that node while retaining the user's paper filters. The [frozen hierarchy](../posthoc/2026-12-27-hierarchy.md)
already defines the membership and the names. This is a viewer check. It
changes no assignments, embeddings, model outputs or evaluation results.

## What could give a misleading result

- **A different node has the same name.** The [buttons](../../src/atlas/full_web/map-labels.js)
  pass numeric IDs and an anchor paper. The viewer checks the anchor against
  the current group. The [browser fixture](../../tests/test_hierarchy_browser.py)
  follows siblings with identical text into distinct groups, then compares
  the rendered images after stepping back.
- **Zoom jumps over the split.** The [resolution control](../../src/atlas/full_web/hierarchy.js)
  pauses automatic cuts. Under the [merge numbering convention](https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html),
  the merge making parent `p` has zero-based index `p − n`. Replaying that
  many earlier merges leaves `n − (p − n)` groups. Pinning the parent at that
  count exposes only its immediate children. Filtering can hide either one.
- **The tree download arrives late.** Tests delay or reject the lower tree.
  Until validation succeeds the old view stays available. A new filter
  prevents the delayed split from replacing it. The same validated data
  can serve a subsequent click.
- **A gesture opens a topic accidentally.** The [map](../../src/atlas/full_web/plot.js)
  distinguishes a drag from a stationary tap using [pointer capture](https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events#capturing_the_pointer).
  In a rotated phone view two close labels initially competed for space.
  The focused layout now tries stacking the pair. A tight zoom on a small
  fixture also exposed an overcorrection toward the clicked point. The
  camera now shifts only when the anchor would approach the frame edge.

## Scope of verification

The [public check](../../scripts/check_full_pages.py) verifies the hierarchy
manifest and data checksums. It builds group sizes from the automatic
partition and the upper merge sequence independently of the browser. The
[desktop and phone observations](../../results/2026-11-30-all/public-hierarchy-navigation-verification.json)
record the activated parent, both children, their anchor rows, membership
counts, zoom and restored scale under `browser[].hierarchy.drill`.

The desktop click and emulated phone tap both opened *Large Language Models*.
Both returned to the starting scale. To cross-check the browser code, I
verified the [download checksums](../../results/2026-11-30-all/posthoc-hierarchy-release.json)
and compared the parent and child sizes directly with `merges.parquet`.
Starting at `cut-100000.parquet`, I followed each recorded anchor's parent
IDs to the displayed cut and compared its text with `names.json.gz` or the
corresponding line of `keywords.txt.gz`. The captured names, IDs and counts
matched, including the manual and rotated views.

To reproduce the branch comparison, run this from the checkout with the
[downloaded tree](../../docs/hierarchy-export.md) in `release/`.

```python
import json
from pathlib import Path
import pyarrow.parquet as pq

result = Path("results/2026-11-30-all/public-hierarchy-navigation-verification.json")
for view in json.loads(result.read_bytes())["browser"]:
    split = view["hierarchy"]["drill"]
    parent = split["parent"]["node"]
    children = {row["node"]: row["papers"] for row in split["children"]}
    table = pq.read_table("release/merges.parquet",
                          filters=[("node", "in", [parent, *children])])
    by_id = {row["node"]: row for row in table.to_pylist()}
    merge = by_id[parent]
    assert set(children) == {merge["left"], merge["right"]}
    assert all(by_id[node]["size"] == size for node, size in children.items())
    assert sum(children.values()) == merge["size"] == split["papers"]
    print(view["viewport"], split["zoom"], split["restored_zoom"], children)
```

The labels are short summaries of samples. A parent name can sound narrower
than its children. The camera frames the concentration of matching papers,
so distant outliers can be outside the viewport. The Topics list and counts
cover all matching members. These checks cover selected browser views and
interactions. They do not measure semantic accuracy or test every device.
