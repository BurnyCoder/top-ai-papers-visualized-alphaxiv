# Cluster name overlay review

28 December 2026 · All-papers viewer

This review covers the initial overlay. The later
[navigation review](2026-12-28-topic-navigation.md) covers the change from
selecting papers through labels to opening subclusters with label buttons.

The change concerns placement of existing names. The [frozen hierarchy](../posthoc/2026-12-27-hierarchy.md),
its name evaluation, download and paper assignments stay unchanged.

## What could go wrong

* **A name appears on the wrong group.** The [placement code](../../src/atlas/full_web/map-labels.js)
  uses a visible member of the active group as its anchor. Group means could
  land between islands. A deterministic sample instead favors populated cells
  and omits groups seen only once. The sample can miss small groups. In a
  rotated view, several papers can project to the same location.
* **Old labels survive a cut or filter change.** The viewer drops cached
  candidates and cancels scheduled work on each update. The
  [browser tests](../../tests/test_hierarchy_browser.py) cover pinned branches,
  repeated names, changes in resolution, a single matching date, empty filters,
  the shuffled control and restoration of the original grouping.
* **Camera motion is expensive.** The [point index](../../src/atlas/full_web/plot.js)
  supplies candidates for close views in the plane. Dense views fall back to
  sampling across the catalog. A grid test covers exact boundaries, an outer
  corner, overflow and exclusion of the independent 3D coordinates. During
  motion, labels can change once the viewport settles.
* **Names obscure controls or intercept taps.** Placement excludes the zoom
  buttons, other name boxes and edges. The layer uses text nodes and
  [passes pointer events through](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/pointer-events).
  The selected paper ring and hover tooltip stay above the names. The
  toggle hides names without changing the map filters or assignments.

## Verification boundary

The [release check](../../scripts/check_full_pages.py) verifies the recorded
manifest digest and the uncompressed data digests. It reconstructs the
displayed groups from the automatic boundary and upper merges independently
of the viewer. A test deliberately substitutes an incorrect name in the
reference to check that a mismatch fails. For manual keywords and the rotated
view, the public check tests layout and pointer targeting. The synthetic
fixture also checks specific keyword text and camera motion. These tests
cannot establish that a name summarizes the entire topic or that neighboring
papers all belong to it. See the [map guide](../../docs/hierarchy-map.md)
for reproduction steps and screenshots.

## Public deployment checks

The [browser observations](../../results/2026-11-30-all/public-hierarchy-labels-verification.json)
record the group ID, anchor paper row and exact text of each displayed label.
For an additional check against the [download](../../docs/hierarchy.md), I
started with each anchor's node in `cut-100000.parquet`, followed the parents
in `merges.parquet` up to the displayed cut, and looked up the resulting ID in
`names.json.gz` or the corresponding line of `keywords.txt.gz`. This also
covers manual keywords and the rotated view. It checks the sampled labels
captured by the browsers. It does not evaluate every possible viewport.

The first successful browser pass saved the Unicode labels, then a redirected
Windows console failed to print a Greek letter. The checker now prints
[ASCII-escaped JSON](https://docs.python.org/3/library/json.html#json.dumps)
and preserves the original strings in the evidence file. A subsequent mobile
check reported a geometry or pointer failure at the manual cut. The initial
error did not identify a specific box. Repeated isolated checks on the live
and local pages did not reproduce it. The checker now waits for
[stable plot bounds](https://playwright.dev/python/docs/actionability#stable)
and records the offending geometry on failure. A negative test puts a
pointer-blocking element over the points and requires rejection.
