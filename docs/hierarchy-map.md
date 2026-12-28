# Explore the paper hierarchy

The [all-papers viewer](../src/atlas/full_web/index.html) reads the exploratory
[hierarchy release](../reports/posthoc/2026-12-27-hierarchy.md) when its edition
advertises one. Older editions open with the original topics. A cluster count is a
**cut** through a saved hierarchy. Every paper has one group at that cut. Filters
change which papers you see. They leave the group memberships intact.

## Find a topic

[Open the live map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/) · [Cluster name checks](../results/2026-11-30-all/public-hierarchy-labels-verification.json) · [Earlier navigation checks](../results/2026-11-30-all/public-hierarchy-browser-verification.json)

<a href="images/hierarchy-desktop.png"><img src="images/hierarchy-desktop.png" width="72%" alt="Desktop map with cluster names over the colored points and the resolution slider above"></a>
<a href="images/hierarchy-mobile.png"><img src="images/hierarchy-mobile.png" width="17%" alt="Phone layout with fewer names over the points and the paper list below"></a>

The public map opens with **Follow zoom** enabled. On a phone the paper list moves under the map. Selecting a paper opens its topic path. Names can repeat or describe a narrower topic than the whole group. Use the paper examples to judge whether a label fits.

**Cluster names** is on by default. Names sit over groups of matching papers and
move as you pan, zoom or rotate the map. Click or tap through a name to select a
paper, or clear the checkbox for an unobstructed view. When names compete for
space, the map shows a subset. Open **Topics** to browse the other groups.

With **Follow zoom** on, press **+** once from the opening view. More specific
names appear as the groups split, including *dark matter* and *Deep
visual learning* in this desktop view.

[![Zoomed map with readable topic names on pale backgrounds above the colored paper clusters](images/hierarchy-zoom.png)](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/)

1. **Follow zoom** starts with the broadest preset. Zoom in to reveal finer topics,
   using the wheel, pinch, map buttons or keyboard. Zoom out or fit the full map to
   return to larger groups. The finest automatic level comes from the release.
2. Select a preset, move the **Broad → Papers** slider or type an exact cluster
   count to lock the resolution. The slider's arrow keys change the count by one.
   **Follow zoom** switches back to automatic mode. The
   [first planned partition](../reports/posthoc/2026-12-27-hierarchy.md) at
   100,000 clusters remains a preset even if it exceeds the automatic range.
   The last slider position gives each paper its own group. Use **Search papers**
   to search titles, authors or IDs at that level.
3. Open **Topics** to see groups ranked by total likes among matching papers.
   Select a group to focus on its members and inspect example papers. **Explore
   children** sets the cut just before its two children merged. The map stays
   focused on the same members as the resolution changes. Clear the **Within**
   button to return to the full set of groups.
4. Open a paper to see its group at each named level and at the current cut.
   Select a group in that path to browse it. A branch with a Qwen3.5 name includes
   the cited papers used for that name. These examples come from the full
   cluster and may fall outside active filters. At finer levels, previously
   unnamed groups use extracted keywords. Singletons use the paper title.
5. To compare with the historical grouping, select **Original HDBSCAN**.
   Gray points there represent papers without an assigned topic. The positions,
   like sizes, hollow zero-like markers and stored neighbor lists stay the same
   across grouping methods.

The overlay works in both UMAP views and in PCA. Shuffled coordinates have no
meaningful topic neighborhoods, so the shuffled control hides names. Individual
papers and unassigned gray points have no cluster label on the map. A filter
that leaves just one member of a group in view also hides its label.

The resolution count applies to the whole catalog. The map count is the number
of papers passing the filters, including points outside the current viewport.
The paper panel reports how many of the ten nearest papers in the original
embedding share the selected paper's group. **Weak match** means another group
has strictly more of these neighbors than the selected paper's group. Ties
and singletons do not trigger this warning. The neighbors also informed the
hierarchy, so this is a descriptive check. It cannot estimate confidence or
independently measure topic quality.

## How the viewer reconstructs a cut

The [data reader](../src/atlas/full_web/hierarchy-data.js) checks the catalog
snapshot, count and ordered group digest. It verifies the SHA-256 of each
uncompressed resource using [Web Crypto](https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/digest).
An invalid initial load leaves the original grouping available. A failed
manual refinement preserves the last valid cut and offers a retry. The
[resolution controls](../src/atlas/full_web/hierarchy.js) ignore stale responses.

Node numbers follow the child indexing convention of the
[SciPy linkage format](https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html).
For *n* leaves numbered from zero, merge *i* creates node *n + i*.
At *k* groups, exactly the first *n − k* merges are active. An assignment
follows parent IDs below *2n − k*. The browser processes parents before
children, with one typed-array slot per active node. A forest with *C*
components stops at *C* roots. No synthetic merge joins separate components.

The first request reads the upper merges, automatic boundary assignments
and names. A manually selected intermediate cut beyond that boundary
additionally loads lower merges and the keyword index. Going straight to
individual papers can use the existing paper order without those files.
The map uses the same RGB bytes for both Canvas and WebGL, with
[buffer updates](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/bufferSubData)
separate from the position buffers. Colors are stable per node and can repeat.

The automatic count is the nearest integer to the broadest count multiplied
by the squared zoom factor, clamped to the automatic range. This is a display
heuristic motivated by projected area. It makes no claim about semantic scale.
The [native range control](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/range)
uses logarithmic spacing and exposes its count as
[accessible value text](https://www.w3.org/WAI/ARIA/apg/patterns/slider/).
For an exact count, use the number field.

## How names are placed

The [overlay](../src/atlas/full_web/map-labels.js) reads the same group IDs,
names and filter mask as the [viewer](../src/atlas/full_web/explore.js).
It counts matching papers in small screen cells. For each group it anchors the
name near a member in the most populated sampled cell. This keeps the name close
to a real point even when the group spans several islands. In 3D it uses the
projected positions, including points behind others. A label describes its own
group and does not imply that every nearby point belongs to it.

The viewer limits the sample used for placement. Small groups can be missed.
At high zoom in 2D the [point index](../src/atlas/full_web/plot.js) can supply
all the rows in the current view. During a gesture, existing names follow their
anchors. When motion ends, the viewer checks the new area for other groups.
Sampling affects only the overlay. The underlying map, filters, counts and
downloads still use the full catalog.

Like the [likes-threshold maps](../src/atlas/web/atlas.js), the overlay
[measures text](https://developer.mozilla.org/en-US/docs/Web/API/CanvasRenderingContext2D/measureText)
before placement. It tries [alternative anchor positions](https://maplibre.org/maplibre-style-spec/layers/#text-variable-anchor)
above and below the paper to avoid other names and zoom buttons.
[Pointer events pass through](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/pointer-events)
to the map. The overlay uses existing names without additional model calls.

## Verify the controls

Run `uv run pytest tests/test_hierarchy_browser.py tests/test_full_browser.py`
with Playwright's Chromium installed. On Windows set
`$env:ATLAS_BROWSER_CHANNEL='chromium'` for Playwright's bundled browser, or
leave it unset to use Microsoft Edge. The [hierarchy tests](../tests/test_hierarchy_browser.py)
build a synthetic release. They exercise the installed application, both renderers,
automatic and manual zoom, dated filtering, supporting examples, singletons,
failed requests and a late download. This checks software behavior separately
from the scientific evaluation of the catalog.

After publication, use the public manifest URL from `edition.json` in the
[release check](../scripts/check_full_pages.py). For the all-papers snapshot,
the PowerShell command is

```powershell
$manifestUrl = (Get-Content docs/all/edition.json -Raw | ConvertFrom-Json).hierarchy
uv run python scripts/check_full_pages.py 2026-11-30-all --umap-3d --hierarchy $manifestUrl --cluster-names
```

The checker waits for that exact URL, compares the public manifest and
automatic assignments with the local fit, pilot and release receipts, and
checks the selected paper's node and neighbor count independently. With
`--cluster-names` it replays the upper merges for each label's anchor paper
at the opening, zoomed and finest automatic cuts. It checks placement and
pointer targeting there, at the manual preset and after a 3D rotation. It
writes `public-hierarchy-labels-verification.json` in the snapshot folder,
keeping the earlier browser receipt intact. Screenshots go under
`tmp/full-public-browser/`.
