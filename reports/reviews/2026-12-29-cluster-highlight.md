# Keeping a branch visible in the full point cloud

## What could go wrong

The [previous centering change](2026-12-29-cluster-centering.md) put the
camera over the former branch. Returning to the overview can also change the
resolution. Matching the displayed name could select a sibling with identical
text. Matching the current topic of a representative paper could highlight
an entire ancestor or only one child.

The [viewer](../../src/atlas/full_web/explore.js) keeps the node and its full
membership when leaving a branch. The [filter](../../src/atlas/full_web/hierarchy-data.js)
intersects that membership with the current paper filters. It distinguishes
hidden, ordinary and highlighted points in the existing visibility buffer.
The [renderer](../../src/atlas/full_web/plot.js) draws highlighted papers in
front and applies the same priority when picking a paper. A hover still
describes the topic at the current resolution.

## Checks and fixes

- The [browser tests](../../tests/test_hierarchy_browser.py) compare marker
  pixels for members and outsiders with WebGL and Canvas. They also check
  duplicate names, rotation, keyboard and touch, empty filters and manual
  cuts. Clearing the highlight must preserve the camera and filters.
- A cluster can occupy separate parts of the map. In the first layout the
  label followed an isolated member near the center. The [overlay](../../src/atlas/full_web/map-labels.js)
  now chooses a member in a densely populated sampled cell and protects that
  area from competing labels. The test probes the
  [actual pointer target](https://developer.mozilla.org/en-US/docs/Web/API/Document/elementFromPoint)
  and picks overlapping papers before and after removing the highlight.
- A [paper preview](../../src/atlas/web/paper-hover.js) initially covered
  the name when the current topic differed from the saved one. Placement
  now checks both names, including after the full title arrives. In a
  confined viewport the saved name takes priority when feasible.

For the [guide screenshots](../../docs/hierarchy-map.md#open-a-branch), I used
the full catalog and searched for *mechanistic interpretability*. I opened
distinct results with the same name in 2D and rotated 3D. For each, I
reconstructed the paper rows from the [released paths and merges](../../results/2026-11-30-all/posthoc-hierarchy-release.json)
and compared them with every highlighted row read back from the
[WebGL buffer](https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/getBufferSubData).
The sets matched exactly. All other papers remained visible, the label
anchor belonged to the selected set, and dismissing the highlight preserved
the camera. These are interaction checks. They say nothing about whether a
generated name is scientifically accurate.

## Reproduce the checks

Run `uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py`.
The [public verification](../../scripts/check_full_pages.py) also checks
anchor membership independently after Back. The following PowerShell command
captures the guide example on the [published map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/).
It writes to a preview directory so a later catalog cannot silently replace
the historical screenshots.

```powershell
@'
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from atlas.io import PAGES

out = Path("tmp/highlight-preview")
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    for phone, width in [(False, 1360), (True, 390)]:
        page = browser.new_page(viewport={"width": width, "height": 920}, has_touch=phone)
        page.goto(PAGES + ("all/" if phone else ""), wait_until="domcontentloaded")
        page.wait_for_function("document.documentElement.dataset.ready === 'true'", timeout=220000)
        page.locator("#treeSearch").fill("mechanistic interpretability")
        def activate(button):
            button.tap() if phone else button.click()
        activate(page.locator('#treeList li[data-node="6992954"] .tree-result .tree-link'))
        expect(page.locator("#clearBranch")).to_be_visible()
        for key in ("Shift+ArrowLeft", "Shift+ArrowDown"):
            page.locator("#canvas").press(key)
        activate(page.locator("#clearBranch"))
        expect(page.locator("#mapLabels button.retained")).to_have_attribute("data-node", "6992954")
        plot = page.locator("#plot")
        plot.evaluate("el=>el.scrollIntoView({block:'center'})")
        if phone:
            page.screenshot(path=out/"hierarchy-highlight-mobile.png")
        else:
            plot.screenshot(path=out/"hierarchy-highlight.png")
        page.close()
    browser.close()
'@ | uv run --frozen python -
```
