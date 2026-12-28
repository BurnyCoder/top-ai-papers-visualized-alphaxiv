# Multiscale map and edition navigation

28 December 2026 · [Open the map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [Homepage change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/113) · [Public browser observations](../../results/2026-11-30-all/public-multiscale-home-verification.json)

The homepage opens the full catalog in **Hierarchy** mode with **Follow zoom**
and **Tree** selected. The [existing all-papers URL](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/)
loads the same release. The [original map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-100/)
keeps its paper, CSV, catalog and progress files at their previous addresses.
The [exploratory hierarchy](../experiments/2026-11-30-all/hierarchy/summary.md)
and the [original projection study](../experiments/2026-11-30-all/seed-42/paper.pdf)
still have separate methods and results.

## What could break?

- **A rebuild replaces the homepage.** The [asset installer](../../src/atlas/web_assets.py)
  writes a [Pages entry file](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site)
  for each route. A [relative base](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/base)
  lets both full-catalog pages share one versioned viewer and its date and topic data.
  The [browser regression](../../tests/test_hierarchy_browser.py) installs the
  original map, refreshes it, then rebuilds the full viewer and checks both files.
- **A paper link ends up in the wrong edition.** The original viewer keeps its
  own path when writing the paper ID to the URL. Desktop and touch checks opened
  the historical editions, reloaded a paper on the original map and returned
  to the full catalog via the menu or brand.
- **A test mistakes a pending frame for a change caused by search.** The
  [browser check](../../scripts/check_full_pages.py) waits for the restored
  camera after **Back**. It centers the plot before checking that every tested
  label lies inside the map, avoids other labels and receives pointer input.
- **The introduction drifts from the release.** The [report renderer](../../src/atlas/hierarchy_report.py)
  reads the count, resolution limits and name matching scores from the fit,
  pilot, naming and audit records. The README uses
  [relative image paths](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes).
  Both public map URLs specify the same [Open Graph](https://ogp.me/) address
  and map preview.

## Reproduce the checks

```powershell
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py tests/test_hierarchy_report.py tests/test_hierarchy_card.py
```

The [release check](../../docs/hierarchy-map.md#verify-the-controls) reads
the public map and compares it with the pinned tree and local paper table.
The [desktop preview](../../docs/images/multiscale.png) and
[phone map](../../docs/images/multiscale-mobile.png) show the first zoom
step. The guide shows the [opening tree](../../docs/images/multiscale-home.png)
and [a selected branch](../../docs/images/multiscale-branch.png).
The phone check uses a touch-enabled browser viewport. These observations
cover the tested interactions and preserve the original scientific results.
