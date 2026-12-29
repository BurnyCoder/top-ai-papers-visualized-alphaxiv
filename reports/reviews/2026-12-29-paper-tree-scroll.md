# Following a paper in the cluster tree

29 December 2026 · Interaction review

## What could go wrong

Two clusters can have the same title. A highlighted row can also exist below the bottom of the list. A check for matching text or for a CSS class alone would miss either problem. The [browser checks](../../tests/test_hierarchy_browser.py) start from known marker coordinates and verify the node ID, uniqueness of the highlight and both vertical edges of the row. They also compare page position, focus and camera zoom before and after the hover. The [release check](../../scripts/check_full_pages.py) uses the exported point coordinates and merge history.

## Findings

The initial tests failed when the previous implementation could only mark an existing row. With the new behavior, an existing row scrolls into view when clipped. A collapsed path opens once the pointer settles. The [tree](../../src/atlas/full_web/cluster-tree.js) walks the ancestor links and leaves the target's children alone. Repeated movement within a cluster reuses that row. The [map](../../src/atlas/full_web/explore.js) still owns the paper title and camera.

On the [released catalog](../../results/2026-11-30-all/posthoc-hierarchy-release.json), I compared the actual hovered paper with its row in the exported paths table. The broad cut placed *Perception Encoder* in Large Language Models. The automatic fine cut located the [specific Video captioning row](../../docs/images/hierarchy-paper-tree.png), even though its parent has the same name. At the manual hundred-thousand-cluster cut, a separate walk from that paper through the exported merges gave the same node the interface highlighted, labeled *video · captioning · commonsense* in the keyword file. The 3D check identified *SpecVLM* from the paper title under the pointer and matched the Vision-Language-Action Models row. Camera uniforms and page position were unchanged.

## Guardrails and limits

- A [search](../../src/atlas/full_web/cluster-search.js) keeps its query and ranked results. A temporary **From map** row handles a paper outside the current page. The first Escape dismisses the preview. The next clears the search if the input has focus.
- A temporary row also avoids displacing keyboard focus or loading a missing fine tree for a direct jump to individual papers. Existing paper and topic panels stay open.
- Checks used Edge with a software WebGL renderer, the Canvas fallback and a narrow touch-enabled viewport with a mouse pointer. Touch-only screens still open papers by tapping. These checks cover interaction behavior on the sampled views and do not assess topic quality or hardware-specific rendering performance.

The [reader guide](../../docs/hierarchy-map.md#highlight-a-cluster) describes the two directions of hover. The [viewport checks](../standardized-methods-review.md#tree-viewport-check--29-december-2026) and [focus guidance](../state-of-the-art-review.md#map-hover-and-tree-navigation--29-december-2026) explain why scrolling is limited to the list.
