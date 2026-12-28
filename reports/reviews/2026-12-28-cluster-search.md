# Can readers find a cluster hidden inside a collapsed branch?

28 December 2026 · [Viewer change](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/pull/107) · [Reader guide](../../docs/hierarchy-map.md#search-cluster-names)

A cluster can share its label with another group, lie outside the current
branch, or have no visible map annotation. A search should still find it.
The check concerns navigation in the [saved hierarchy](../posthoc/2026-12-27-hierarchy.md).
It does not measure the scientific quality of a name. The viewer uses the
released names and assignments without calling a model.

## Design and failure cases

- **Hidden branches.** The [search module](../../src/atlas/full_web/cluster-search.js)
  checks the label table before drawing a page. Searching the rendered rows
  would miss closed branches. Like [tree find in VS Code](https://code.visualstudio.com/updates/v1_70#_tree-find-control),
  it highlights the matching text. A separate reveal action opens the path
  in the [nested list](../../src/atlas/full_web/cluster-tree.js). This keeps
  the existing [disclosure buttons](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/)
  separate from commands that move the map.
- **Ambiguous labels.** Two siblings in the [browser fixture](../../tests/test_hierarchy_browser.py)
  have the same name and paper count. Opening either must use the node number.
  Paper filters still change the counts, and a zero-count result can be located
  even though zooming to it is disabled.
- **Literal input.** The [search field](../../src/atlas/full_web/index.html)
  receives the standard [input event](https://developer.mozilla.org/en-US/docs/Web/API/Element/input_event).
  The viewer escapes the query before a case-insensitive comparison and places
  the match in a [mark element](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/mark).
  Punctuation is literal. Spelling variants, synonyms and paper titles are
  outside this search.
- **Finer labels.** The lower files are optional and larger. Search decodes
  successive blocks, [yields to the browser](https://developer.mozilla.org/en-US/docs/Web/API/Scheduler/yield)
  and ignores superseded work. It skips records that already have Qwen names
  and excludes individual papers. Returning from a split must restore the
  query, keyword option, page and scroll position. This extra scan can take
  longer than searching the names already in memory.

## Reproduce the checks

```powershell
uv run --frozen python -m pytest -q tests/test_hierarchy_browser.py -k "tree_search or tree_back or deployment_checks"
```

The [public verification](../../results/2026-11-30-all/public-hierarchy-search-verification.json)
records each layout under `browser[].hierarchy.search`. The
[deployment check](../../scripts/check_full_pages.py) obtains the name table
and merge order independently of the page, checks the release hashes, and
reconstructs paper counts. It compares all entries on the first results page,
then reveals the first node, opens its split and returns with **Back**.
The [desktop](../../docs/images/hierarchy-search.png) and
[phone](../../docs/images/hierarchy-search-mobile.png) examples show the same
query. Both use Edge with different viewport sizes and input modes.
This exercise covers one public query and selected paths. It cannot establish
that every label is meaningful or that every physical device behaves identically.

To check the observed names against the [downloadable hierarchy](../../docs/hierarchy-export.md),
put the release files under `release/` and run the following from the checkout.

```python
from pathlib import Path
import gzip
import json
import pyarrow.parquet as pq

data = Path("release")
file = Path("results/2026-11-30-all/public-hierarchy-search-verification.json")
names = json.loads(gzip.decompress((data / "names.json.gz").read_bytes()))
sizes = pq.read_table(data / "merges.parquet", columns=["size"])["size"]
for view in json.loads(file.read_bytes())["browser"]:
    result, n = view["hierarchy"]["search"], view["all_points"]
    query = result["query"].lower()
    labels = {int(i): item["name"] for i, item in names.items()
              if query in item["name"].lower()}
    assert len(labels) == result["matches"]
    for row in result["rows"]:
        i = row["node"]
        assert labels[i] == row["name"] and query == row["marked"].lower()
        assert sizes[i - n].as_py() == row["papers"]
    assert result["opened"] == result["rows"][0]["node"]
    assert result["split_k"] == 2 * n - result["opened"]
    print(view["viewport"], query, len(labels), result["opened"])

# The lower archive includes a line even for a cluster that has a Qwen name.
# Count only lines that the viewer would actually use for a keyword label.
with gzip.open(data / "keywords.txt.gz", "rt", encoding="utf-8") as lines:
    extra = sum(1 for i, line in enumerate(lines, n)
                if query in line.lower() and str(i) not in names)
print(query, "including finer labels", len(labels) + extra)
```

In a separate local check with the same release, I compared every named
result for “diffusion” with the label file. I then enabled finer labels,
changed the query twice in quick succession and returned to “diffusion”.
The combined count agreed with the calculation above. The first page of
keyword results followed the reverse order of the matching lines. Opening
one of those nodes and using **Back** restored the result IDs and scroll
position. The public record above covers the default name search.
