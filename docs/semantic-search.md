# Find nearby papers and clusters

On the [All papers map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/),
select **Hierarchy**. The **Semantic search** field appears directly below the
filters when the tree loads in an edition with an installed index.
Ask a question such as *How can photographs be used to reconstruct a 3D surface?*
and press **Search**. Keep the ordinary lookup for a specific title, author or ID.

## First use

The initial choice is free English search with a compressed paper index. Free
multilingual search uses a separate model and index. Try *Jak předpovídat počasí?*
for a Czech question about weather prediction. Only the selected assets are
needed. The browser runs both free encoders on your device. It downloads static
files from public hosts unless they are installed locally. Opening a paper can
take you to an external site.

Check the download size before submitting. Large files can take several minutes
and require substantial browser storage. **Download index** prepares files
without sending a query. Pause and resume to keep verified blocks. Browser storage
can be evicted. **Remove** clears that index for this browser origin. It leaves
your own files untouched. A local site and the public site have separate storage.

If a download stops at the browser storage limit, try a regular window, remove
an unused index, or open existing full-precision files. Private windows can have
[different limits](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria).
In a [temporary Edge test session](../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full.json)
the full English transfer stopped with a storage error. Some verified blocks may
remain in that session. Closing a private window can discard them. The same test
[completed with a fresh disk-backed profile](../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full-profile.json).

**Full precision** scans the original float32 paper vectors for the selected model.
Both modes use the same [quantized browser encoder](semantic-indexes.md) for free typed queries.
You can choose an existing ordered matrix or every matching shard under **Open
local files**. The client also needs the matching cluster lengths. Full precision
uses more storage and can be slow, especially when recomputing filtered clusters.
**Compressed** scans every paper using shorter product codes. Compression can
change the order and membership of the results. Neither option searches distances
on the displayed 2D or 3D map.

The optional OpenAI space needs a [reader-funded connection](semantic-connections.md).
Only a new, explicitly submitted query can request a paid embedding. Changing
settings or filters reuses the query vector. There is no project-funded fallback.

## Read the results

The **Papers** and **Clusters** lists have separate page controls. A paper's score
is cosine similarity to your question. Higher is closer. A large rank or score alone
does not establish relevance. Review the titles and supporting papers. Open a
paper for its details or a cluster for its branch. **Back to results** or the
branch Back button returns to the search.

![A query about reconstructing surfaces from photographs, with paper and cluster results beside the highlighted map](images/semantic-search.png)

This example uses the English model and a full-precision local file. The top
paper discusses surface reconstruction from noisy camera observations. The
first cluster groups work on surface reconstruction. Different precision
settings can return different papers and clusters for the same question.

| Cluster ranking | What it rewards |
|---|---|
| Combined, the default | Good ranks on both measures below. The displayed value is a fusion score. |
| Overall meaning | A question close to the direction of the cluster's mean paper vector. |
| Closest papers | A high average similarity among up to four of the best eligible papers. |

Combined adds the reciprocals of each component rank plus a fixed offset of 60,
using [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf).
Equal scores share a component rank. If a node has no eligible papers it is
omitted. A zero mean has no direction. Such a node can still rank by closest papers.

**All levels, grouped** initially folds closely overlapping ancestors and
descendants under a higher-ranked result. Expand related clusters to see them.
The overlap must cover at least 80% of the larger eligible membership. Siblings
remain separate even with identical labels. **All levels, separate** shows
individual nodes. **Current map level** restricts clusters to the active partition.
The finest resolution can consist entirely of papers.

## Choose where to search

| Scope | Eligible papers |
|---|---|
| Branch + filters, the default | Papers in the selected branch that pass subject, year or date range and likes filters. With no branch, the full hierarchy is in scope. |
| All branches + filters | Papers anywhere in the hierarchy that pass those filters. |
| Entire catalog | Every paper, including those outside the current branch and filters. |

Semantic queries are independent of literal lookup. Under **Cluster meaning**,
the default **Full cluster** averages all members of each eligible cluster.
**Only eligible papers** recalculates its mean using the selected subset.
The closest-papers measure always uses eligible members. Results outside the
current map view are identified so a broader search need not discard your place.

## See matches on the map

**Highlight** initially marks both the highest-ranked papers and eligible members
of the highest-ranked clusters. Switch to papers alone or clusters alone, and set
the two limits independently of list length. A paper can belong to several matching
nodes but is counted once. **Preview** leaves the map unchanged until you inspect
a result. **Matches only** limits the displayed points to matches. Hover, use
keyboard focus or tap the preview control to inspect a result.

For the methods, see the [retrieval protocol](../reports/posthoc/2026-12-29-semantic-search.md),
[measured checks](../reports/experiments/2026-11-30-all/semantic/summary.md) and
[index build and local serving instructions](semantic-indexes.md).
The [release review](../reports/reviews/semantic-delivery.md) explains the limits
of these measurements.
