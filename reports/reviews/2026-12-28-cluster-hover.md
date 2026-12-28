# Does a paper highlight its actual cluster?

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/105) · [Map guide](../../docs/hierarchy-map.md#highlight-a-cluster)

The [saved hierarchy](../posthoc/2026-12-27-hierarchy.md) determines the group
at the current resolution. The point under the pointer should identify a
paper, highlight the other visible members and show the same name as the map.
Hovering must preserve the camera, active filters, open branch and selected
paper. This review concerns the viewer. No model ran and no assignments changed.

## What could go wrong

- **A label or color matches two clusters.** The [active cut](../../src/atlas/full_web/hierarchy-data.js)
  supplies numeric node IDs alongside the colors. The [preview](../../src/atlas/web/paper-hover.js)
  matches the node and paper row separately. A [browser fixture](../../tests/test_hierarchy_browser.py)
  includes two groups with the same name and checks which map button and
  topic row receive the highlight.
- **Only the hovered point changes.** The fixture compares pixels at a
  second member and at an outsider, then repeats the comparison after
  dismissal. It exercises both WebGL and the Canvas fallback. In the
  [WebGL display](../../src/atlas/full_web/plot.js), an
  [integer attribute](https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/vertexAttribIPointer)
  identifies each point. The [depth test](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/depthFunc)
  gives members priority over the faded background. The independent
  [picking pass](../../src/atlas/full_web/orbit.js) uses the original depth
  order, so an earlier highlight cannot change which paper the next click opens.
- **A stale title or highlight survives.** The browser test holds the
  metadata request for a hollow marker until the pointer reaches another
  cluster. It checks the second title and the previously selected paper.
  [Escape](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html)
  and leaving a point dismiss the preview. The card passes pointer events
  through to keep dots, map labels and drag gestures reachable.
- **Overlap hides other papers.** The [smaller maps](../../src/atlas/web/atlas.js)
  redraw matching dots over a faded copy of the map. A check based on the
  total number of colored pixels was inconclusive for a tightly packed
  group. Its members overlapped the largest marker and selection ring.
  Zooming in separated the centers so they could be checked individually.
  A colored area cannot be read as a count. Dot size still represents likes.

## Reproduce the checks

Run the [browser tests](../../tests/test_hierarchy_browser.py) in the project
environment. The second command exercises the [threshold viewer](../../tests/browser_smoke.py)
on GitHub Pages with Edge.

```powershell
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py -k "hover or deployment_checks"
uv run --frozen python tests/browser_smoke.py https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/ --channel msedge
```

The on-screen labels are a subset of the clusters. The preview also works
when collision avoidance suppresses a name. Tree rows receive emphasis
only when already rendered. A hover leaves scrolling and expansion alone.
Touch users can tap a paper to open its details. A name from sampled papers
can describe just part of its group, even when the lookup is correct.

## Public check

The [desktop observation](../../results/2026-11-30-all/public-hierarchy-hover-verification.json)
in `browser[0].hierarchy.hover` records the projected paper, highlighted node
and cluster size. The [release verifier](../../scripts/check_full_pages.py)
locates the highest-ranked paper from its frozen point tile. It compares
the visible title and like count with the catalog and checks the highlighted
tree row and [map label](../../docs/images/hierarchy-hover.png). Escape
clears both without opening a branch.

The [downloaded release](../../docs/hierarchy-export.md) provides another
route to the same group. Starting from the first partition and following
the merge table gave the same node, size and Qwen name. To reproduce that
comparison, put the release files in `release/` and run

```python
from pathlib import Path
import gzip
import json
import pyarrow.parquet as pq

data = Path("release")
file = Path("results/2026-11-30-all/public-hierarchy-hover-verification.json")
view = json.loads(file.read_bytes())["browser"][0]
item = view["hierarchy"]["hover"]
k = sum(row["on_map"] for row in view["hierarchy"]["tree"]["rows"])
start = pq.read_table(data / "cut-100000.parquet", columns=["node"])["node"]
n = len(start)
assert n == view["all_points"]
node = start[item["row"]].as_py()
merges = pq.read_table(data / "merges.parquet", filters=[
    ("node", ">=", 2*n - len(start.unique())), ("node", "<", 2*n - k)])
for merge in merges.sort_by("node").to_pylist():
    if node in (merge["left"], merge["right"]):
        node = merge["node"]
assert node == item["node"]
size = pq.read_table(data / "merges.parquet", filters=[("node", "=", node)])["size"]
assert size.to_pylist() == [item["papers"]]
names = json.loads(gzip.decompress((data / "names.json.gz").read_bytes()))
assert names[str(node)]["name"] == item["name"]
print(item["title"], item["name"], item["papers"])
```

The desktop check samples one real hover. The mobile browser emulates
touch input and checks taps, tree navigation and 3D selection. Neither
check establishes the quality of the underlying cluster names.
