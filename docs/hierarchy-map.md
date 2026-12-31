# Explore alphaXiv with multiscale clustering

The [semantic search guide](semantic-search.md) explains how to find papers and
clusters by meaning, compare ranking methods and explore matches on the map in
editions with a search index.

The [research paper](../reports/paper.pdf) follows a real branch through two
splits and explains how the automatic zoom limit was selected. The
[summary](../reports/summary.md) gives the main results and limitations.
The [conference poster](poster.pdf) and [X/Twitter image](images/multiscale-social.png)
label every **Fields** cluster around the circle. Follow a short line from a name
to its arc. Each tip represents one cluster at the **Disciplines** preset.
The [renderer](../src/atlas/multiscale_tree.py) stops at that
[resolution](../src/atlas/hierarchy_export.py) before the finer **Topics** preset.
The [clockwise list of names, total likes and paper counts](../README.md#broad-clusters-on-the-circular-tree)
starts at **Large Language Models** on the right. Paste a name into
[tree search](#search-cluster-names) to explore its branch. Names can repeat, so
check the parent and paper count when several results match.

The [Paper Atlas homepage](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)
opens the full catalog in **Hierarchy** mode. Zoom in to split broad fields
into finer topics, or choose a name to open its two subclusters. The **Atlas
edition** menu also offers the independently fitted maps for papers with more
than [10](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/),
[20](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-20/),
[50](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-50/) or
[100 likes](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-100/).
Choose **All papers** or select **Paper Atlas** to return home.

The [all-papers viewer](../src/atlas/full_web/index.html) reads the exploratory
[hierarchy release](../reports/posthoc/2026-12-27-hierarchy.md) when its edition
advertises one. Older editions open with the original topics. A cluster count is a
**cut** through a saved hierarchy. Every paper has one group at that cut. Filters
change which papers you see. They leave the group memberships intact.

## Find a topic

Try **Large Language Models** on the opening map, or type **mechanist**
in the tree to search across branches. Use the **+** button once to
see the [zoomed view featured in the README](images/multiscale.png).

[Open the live map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [Homepage checks](../results/2026-11-30-all/public-multiscale-home-verification.json) · [Tree checks](../results/2026-11-30-all/public-hierarchy-tree-verification.json) · [Click and tap checks](../results/2026-11-30-all/public-hierarchy-navigation-verification.json) · [Original label checks](../results/2026-11-30-all/public-hierarchy-labels-verification.json) · [Earlier navigation checks](../results/2026-11-30-all/public-hierarchy-browser-verification.json)

<a href="images/multiscale-home.png"><img src="images/multiscale-home.png" width="72%" alt="Desktop map with the tree showing the most liked subcluster first under each parent."></a>
<a href="images/multiscale-home-mobile.png"><img src="images/multiscale-home-mobile.png" width="17%" alt="Phone layout with the same ordering and total likes above paper counts."></a>

## Search cluster names

In **Tree**, type part of a name in **Search cluster names**. This searches the
Qwen labels across all branches, including collapsed ones. Capitalization does
not matter. Exact names come first, followed by names that start with your text
and then other matches. Within each set, **total likes** on matching papers
determine the order, highest first. The paper count breaks ties and appears
below the likes. Paper filters update both numbers and the ranking.
Typing in the tree leaves the map and filters alone.

* **Select a name** to zoom to its children. **Back** restores your results.
  When you return to all clusters, the result you opened is highlighted.
* **Select the line below a name** to reveal its branch without zooming. The
  parent name and node number distinguish clusters that share a label.
* **Enter** opens the first available result. **↓** moves into the results.
  **Escape** or **×** restores the original outline.
* **Include finer keyword labels** searches below the named levels too. The
  first use downloads the finer branches and their keyword labels. These
  results follow the Qwen names and rank by total likes too.

Use **Search papers** above the map for individual titles, authors or paper IDs.

Try **mechanist**. A smaller interpretability cluster appears above a larger
drying cluster because its papers received more likes in total.

<a href="images/hierarchy-likes.png"><img src="images/hierarchy-likes.png" width="72%" alt="Desktop search for mechanist ranks matching clusters by total likes with the number of papers underneath."></a>
<a href="images/hierarchy-likes-mobile.png"><img src="images/hierarchy-likes-mobile.png" width="17%" alt="The same mechanist results ranked by likes in the phone layout."></a>

[How likes were checked](../reports/reviews/2026-12-28-cluster-likes.md) · [Public totals and filters](../results/2026-11-30-all/public-hierarchy-likes-verification.json) · [Earlier search checks](../reports/reviews/2026-12-28-cluster-search.md) · [Earlier search observations](../results/2026-11-30-all/public-hierarchy-search-verification.json)

## Highlight a cluster

### Preview a tree row

Hover over a row in **Tree** or a cluster search result. Its papers turn
teal in the point cloud. Try moving between two results with the same name.
Each row highlights its own papers, even when both belong to one color
group at the current resolution.

[![Hovering over the Large Language Models row highlights its papers and matching map label in teal. The other papers stay visible in the background.](images/hierarchy-tree-preview.png)](images/hierarchy-tree-preview.png)

With **Cluster names** on, the matching label lights up. If the map has
no label for that branch, look for its name at the top of the plot.
The preview respects filters, the current zoom and **Show other clusters**.
Papers outside the current view stay off screen.

Move away to restore the previous colors and any saved highlight. You
can also use **Tab** or the arrow keys to focus a row, **Escape** to
dismiss a preview, and **Enter** on a name to zoom. On a touchscreen,
tap a name to open the branch. [How previews were checked](../reports/reviews/2026-12-29-tree-point-cloud-preview.md)

### Preview a paper

Hover over a paper dot to see its **cluster name**, **paper title** and likes.
A ring marks that paper. Other papers in the same cluster keep their color
while the rest of the map fades. With **Tree** open, the matching cluster
lights up and the list scrolls to bring the row into view. Pause on a dot
to reveal a collapsed branch. The map and page stay in place.
If you’re using **Topics** or **Papers**, visible matches light up in that tab.
If there is no room for a map label, the preview still shows the cluster name.

[![A ring marks the Perception Encoder paper. Its cluster remains green, the Large Language Models label is highlighted, and the card shows the title and likes.](images/hierarchy-hover.png)](images/hierarchy-hover.png)

Try **Specific topics** and hover over the same paper. The tree now opens
to **Video captioning**. A parent has the same name, so the highlight
follows the exact cluster at the selected resolution.

[![The Perception Encoder point and the more specific Video captioning row are highlighted together. Its parent with the same name stays unhighlighted.](images/hierarchy-paper-tree.png)](images/hierarchy-paper-tree.png)

The preview follows the current resolution and filters. During a cluster
search, a cluster outside the current results appears temporarily above
them as **From map**. Your query and match count stay intact.
Move off the dot or press **Escape** to close the preview. The normal tree
keeps the revealed branch open so you can select it.
The [last branch you left](#open-a-branch)
stays highlighted while you inspect other papers. Click or tap a dot to open the paper. Select
a cluster name on the map or in the tree to explore its children.
If several papers sit under one large dot, zoom in to separate them.

At individual resolution each paper is its own group. In the original topics
view and the smaller editions, gray **Unassigned** papers have no cluster.
Hovering one of them reveals just that paper.

[How the hover was checked](../reports/reviews/2026-12-28-cluster-hover.md) · [Public browser observations](../results/2026-11-30-all/public-hierarchy-hover-verification.json)

## Browse the cluster tree

The map opens with **Tree** selected and **Follow zoom** enabled. On a phone
the panel sits below the map. The tree starts with the broad fields and
the parents that connect them. A filled dot marks a group with matching
papers at the current resolution and shows its map color.

Under each parent, the subcluster with the most total likes appears first.
Paper filters update this order without moving any paper to a different cluster.
Ties favor more matching papers, then the higher node ID.

Try setting **Year** to **2000**. Under **All papers**, **Quantum theory**
moves above **Learning-based analysis**. Choose **All years** to restore
the original order.

- Use the **arrow** beside a name to show or hide its children without
  changing the map. Each row shows the total likes in bold. A cluster with
  zero likes can still contain papers and open on the map.
- Select a **name** to focus the map on that branch. Selecting a label on
  the map while **Tree** is open reveals the same branch and highlights
  the parent. Select a paper title at the end of a branch to read its details.
- Deep paths shift the top of the panel down the tree to leave room for
  names. **Up** shows an earlier parent. **Overview** resets just the tree.
  **Back** restores the previous map view and expanded rows. When you return
  to all clusters, the tree scrolls if needed to show the cluster you left.
- With the keyboard, use Tab to reach a control and Enter or Space to activate
  it. Right and Left open and close a branch or move between parent and child.
  Up and Down move between rows.

Likes and paper counts reflect paper search, subject, date and like filters
across all branches. Each paper contributes its likes once to its cluster
and once to each ancestor. Adding a parent and its children would double count them.
**Topics** ranks the groups in the current selection by total likes. **Papers**
lists matching records in that branch. The tree keeps other branches available
so you can jump directly to a sibling, even if its points are outside the view.

<a href="images/multiscale-branch.png"><img src="images/multiscale-branch.png" width="72%" alt="The selected Large Language Models parent and its two children ordered by likes. Their dots match the colors on the map."></a>
<a href="images/multiscale-branch-mobile.png"><img src="images/multiscale-branch-mobile.png" width="17%" alt="Children of the selected cluster ranked by total likes on a phone."></a>

[How the order was checked](../reports/reviews/2026-12-28-subcluster-order.md) · [Public tree rows and filters](../results/2026-11-30-all/public-hierarchy-sibling-order-verification.json)

The [tree review](../reports/reviews/2026-12-28-cluster-tree.md) checks the
displayed parent links and counts against the published hierarchy.

Selecting a paper opens its topic path. Return to **Tree** to see where it
belongs in the loaded hierarchy. Names can repeat or describe a narrower
topic than the whole group. Use the paper examples to judge whether a label fits.

## Open a branch

**Click or tap a name on the map** to zoom into that group. The map shows its
immediate children in blue and orange. Match the dots on their labels to the
**Topics** list to see their sizes and total likes. Select a child to go
deeper. With a keyboard, Tab to a name and press Enter or Space.

### Explore nearby clusters

**Show other clusters** is on by default. The camera zooms to the cluster you
chose. The lighter dots around it are papers in other clusters. Drag to pan,
then select a dot to read the paper or a nearby name to explore that cluster.
In 3D, hold Shift while dragging or use two fingers to pan. **Back** takes
you to the previous branch and camera position.

The map header shows how many papers match in the selected cluster and how
many are available across the whole map, including points beyond the screen.
Search, subject, date and like filters apply to both counts. The lighter
points do not contribute to the selected branch's likes or paper list.

<a href="images/hierarchy-surroundings.png"><img src="images/hierarchy-surroundings.png" width="72%" alt="Blue and orange labels identify the two children of mechanistic interpretability. Nearby groups such as Continual Learning are still visible and clickable."></a>
<a href="images/hierarchy-surroundings-mobile.png"><img src="images/hierarchy-surroundings-mobile.png" width="17%" alt="Phone view with Show other clusters checked, a lighter point cloud behind the two subclusters and the selected branch in the tree."></a>

Clear **Show other clusters** to isolate the branch. Switch it back on to
see the surroundings at exactly the same position and zoom. This setting
applies to the full catalog's **Hierarchy** view.
[How the two views were checked](../reports/reviews/2026-12-29-cluster-surroundings.md)

### Viewing a branch on its own

<a href="images/hierarchy-branch.png"><img src="images/hierarchy-branch.png" width="72%" alt="Large Language Models opened on desktop, with matching blue and orange labels and entries in Topics"></a>
<a href="images/hierarchy-branch-mobile.png"><img src="images/hierarchy-branch-mobile.png" width="17%" alt="The same branch on a phone, with Back above the plot and both subclusters listed below"></a>

The [recorded example](../reports/reviews/2026-12-28-topic-navigation.md)
opens *Large Language Models*. The child labels are *speech recognition* and
*learning in deep neural networks*. These are the saved names from sampled
papers. They can overlap in meaning even when the groups have no papers in common.

### Return to all clusters

Select **Within … ×** to leave the branch. The point cloud centers on
the branch you just left, even after several splits or a pan. The zoom level
and 3D viewing angle stay the same. **All topics** in the Topic menu also
clears the branch. Paper search, subject, date and like filters still apply.
The map uses matching papers to find the center. If none remain, there is
no branch to center on. Use **Fit the map** to see all matching points.

The branch you left stays highlighted in dark teal. Its name appears beside
its papers. Even when the surrounding map shows broader or finer topics,
the highlight follows the papers from that exact branch.

**Tree** opens the path to the same cluster and scrolls the highlighted row
into view. Only the list scrolls, so the map stays in place. You can scroll
elsewhere in the tree without being pulled back on the next zoom. Select
the highlighted name in either view to reopen the branch. **Highlighted … ×**
clears both highlights without moving the map. Opening a new branch, resetting
the filters or switching to the original topics also clears the highlight.

<a href="images/cluster-tree-return.png"><img src="images/cluster-tree-return.png" width="72%" alt="On desktop the map label and tree row for mechanistic interpretability are dark teal. A child with the same name is visible below it."></a>
<a href="images/cluster-tree-return-mobile.png"><img src="images/cluster-tree-return-mobile.png" width="17%" alt="On a phone, the matching row is highlighted in the tree below the point cloud."></a>

The [highlighted row](../reports/reviews/2026-12-29-cluster-tree-return.md)
and one of its children share a name. The map follows the highlighted parent.

<a href="images/hierarchy-highlight.png"><img src="images/hierarchy-highlight.png" width="72%" alt="The mechanistic interpretability label sits above a dense group of dark teal papers, with smaller groups at the edge and other topics faded."></a>
<a href="images/hierarchy-highlight-mobile.png"><img src="images/hierarchy-highlight-mobile.png" width="17%" alt="On a phone, the highlighted name appears on the map and in a removable control above it."></a>

In this [checked example](../reports/reviews/2026-12-29-cluster-highlight.md),
the highlighted *mechanistic interpretability* papers form several groups on
the map. The label sits beside a dense group. The more distant teal points
belong to the same branch.

**Back** retraces one step, including the previous camera and resolution.
When that step returns to all clusters, it also highlights the branch you left.
If the saved search page contains that cluster, the result stays in view.
Otherwise **Tree** shows the branch in the hierarchy. If you started from
an open paper, **Back** restores its details.
Opening a branch pauses **Follow zoom**. If it was on, clearing the branch
resumes automatic resolution at your current zoom. If you choose a different
manual resolution inside the branch, clearing it keeps that choice.

**Cluster names** starts on. Names follow the points as you pan, zoom or rotate.
Drag over a name to move the map, or clear the checkbox to reach a point underneath.
When names compete for space, the map shows a subset. Open **Topics** to browse
the other matching groups.

With **Follow zoom** on, press **+** once from the opening view. More specific
names appear as the groups split, including *dark matter* and *Deep
visual learning* in this desktop view.

[![Zoomed map with readable topic names on pale backgrounds above the colored paper clusters](images/hierarchy-zoom.png)](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)

1. **Follow zoom** starts with the broadest preset. Zoom in to reveal finer topics,
   using the wheel, pinch, map buttons or keyboard. Zoom out or fit the full map to
   return to larger groups. The finest automatic level comes from the release.
2. Select a preset, move the **Broad → Papers** slider or type an exact cluster
   count to lock the resolution. The slider's arrow keys change the count by one.
   You can go above the broadest preset to inspect earlier parents, all the
   way to the roots of the saved forest.
   **Follow zoom** switches back to automatic mode. The
   [first planned partition](../reports/posthoc/2026-12-27-hierarchy.md) at
   100,000 clusters remains a preset even if it exceeds the automatic range.
   The last slider position gives each paper its own group. Use **Search papers**
   to search titles, authors or IDs at that level.
3. Open **Topics** to see groups ranked by total likes among matching papers.
   Select a list row to inspect examples. With **Show other clusters** on, the
   map also zooms to the selected group. **Explore children** opens the same
   split as the map label. The resolution box shows the global count at the
   moment just before those children merged. If you choose a different
   resolution, clearing **Within** keeps it.
4. Open a paper to see its group at each named level and at the current cut.
   Select a group in that path to browse it. A branch with a Qwen3.5 name includes
   the cited papers used for that name. These examples come from the full
   cluster and may fall outside active filters. At finer levels, previously
   unnamed groups use extracted keywords. Singletons use the paper title.
5. To compare with the historical grouping, select **Original HDBSCAN**.
   Its names zoom to the topic and open its details. This grouping is flat, so
   **Tree** is hidden until you switch back to **Hierarchy**.
   Gray points there represent papers without an assigned topic. The positions,
   like sizes, hollow zero-like markers and stored neighbor lists stay the same
   across grouping methods.

The overlay works in both UMAP views and in PCA. Shuffled coordinates have no
meaningful topic neighborhoods, so the shuffled control hides names. Ordinary
labels require multiple papers. Individual papers and unassigned gray points
have no name of their own on the map. A highlighted branch can still show its
name at individual resolution or when only one of its members matches.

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

The [tree panel](../src/atlas/full_web/cluster-tree.js) renders expanded
branches as connected nested lists with separate [disclosure buttons](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/)
and map controls. It draws only a few generations at a time. The
[data reader](../src/atlas/full_web/hierarchy-data.js) counts matching papers
at the automatic boundary and adds child counts in merge order. After the
lower tree loads, it can start the same calculation at individual papers.
Collapsing a pending branch prevents a late download from reopening it.

The first request reads the upper merges, automatic boundary assignments
and names. A manually selected intermediate cut beyond that boundary
additionally loads lower merges and the keyword index. Going straight to
individual papers can use the existing paper order without those files.
The map uses the same RGB bytes for both Canvas and WebGL, with
[buffer updates](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/bufferSubData)
separate from the position buffers. Overview colors are stable per node and
can repeat. The focused comparison uses contrasting colors for the two siblings.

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
When other clusters are visible, the selected branch gets its own sample
and first choice of label space. After you leave a branch, its highlighted
name keeps this priority, even with a single matching paper. If filters hide all its
papers, the toolbar reports no matches and the map shows ordinary colors.
The full name stays in the toolbar if the label moves off screen or you
turn off **Cluster names**.
At high zoom in 2D the [point index](../src/atlas/full_web/plot.js) can supply
all the rows in the current view. During a gesture, existing names follow their
anchors. When motion ends, the viewer checks the new area for other groups.
Sampling affects only the overlay. The underlying map, filters, counts and
downloads still use the full catalog.

Like the [likes-threshold maps](../src/atlas/web/atlas.js), the overlay
[measures text](https://developer.mozilla.org/en-US/docs/Web/API/CanvasRenderingContext2D/measureText)
before placement. It tries [alternative anchor positions](https://maplibre.org/maplibre-style-spec/layers/#text-variable-anchor)
above and below the paper to avoid other names and zoom buttons.
In a focused split the names can also stack when the points are close together.
The overlay uses existing names without additional model calls.

## What happens when you select a name

The [buttons](https://www.w3.org/WAI/ARIA/apg/patterns/button/) identify the
group by its node ID, so two groups with the same name open different branches.
The [targets](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)
are at least 24 CSS pixels on each side. The [map](../src/atlas/full_web/plot.js)
uses [pointer capture](https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events#capturing_the_pointer)
to distinguish a tap from dragging or pinching over a name.

As in [MapLibre's cluster example](https://maplibre.org/maplibre-gl-js/docs/examples/create-and-style-clusters/),
the next view opens the selected group's first split. Paper Atlas reads that
split from the [stored merge order](../src/atlas/full_web/hierarchy-data.js).
With `n` papers and parent ID `p`, the target count is `2n − p`. A deeper
split can require a download. The current view stays in place until the files
pass validation. A changed filter cancels the pending navigation.

The camera uses a sample of matching papers to frame the bulk of the group
in the current projection. Papers from surrounding clusters do not affect
this frame. Distant members can lie outside the viewport. **Fit the map**
includes all matching papers in the layers currently shown. The **Topics** list
includes matching children even when the map cannot place both labels.

## Verify the controls

Run `uv run pytest tests/test_hierarchy_browser.py tests/test_full_browser.py`
with Playwright's Chromium installed. On Windows set
`$env:ATLAS_BROWSER_CHANNEL='chromium'` for Playwright's bundled browser, or
leave it unset to use Microsoft Edge. The [hierarchy tests](../tests/test_hierarchy_browser.py)
build a synthetic release. They exercise the installed application, both renderers,
automatic and manual zoom, dated filtering, supporting examples, singletons,
disconnected roots, repeated names, tree history, failed requests and a late
download. This checks software behavior separately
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
pointer targeting there, at the manual preset and after a 3D rotation. It also
compares the opening tree with the released parents, names and cut. It sums
likes and counts from the paper table to verify the order under every
expanded parent before and after applying a minimum likes filter. It opens
a root and a map label on desktop and phone, checks the order of the two
children in the tree, then tests **Back**. It checks that the highlighted tree
row is in view, that it matches the map label by node ID and that the label
sits beside a paper in the branch just closed. It writes
`public-multiscale-home-verification.json` in the snapshot folder,
keeping the earlier browser receipts intact. Screenshots go under
`tmp/full-public-browser/`.
