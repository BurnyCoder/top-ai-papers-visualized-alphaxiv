# All papers semantic search release review

30 December 2026

## What the evidence supports

The [retrieval protocol](../posthoc/2026-12-29-semantic-search.md) set a development rule and
two held-out thresholds. The [generated results](../experiments/2026-11-30-all/semantic/summary.md)
show that each selected compression width met both thresholds by its observed mean.
The original model’s interval for paper overlap extends below the target. An assertion
that its population mean exceeds the threshold would go beyond this test.

Query papers were excluded from fitting, candidates and aggregate scores. The reference
and compressed paths still share an encoder, tree and aggregation algorithm. Agreement can
therefore coexist with poor relevance or a shared error. The [numerical checks](semantic-numerics.md)
compare small trees with direct calculations and describe the near-cancellation limit.
Fixed example questions have no independent graded judgments. The Czech weather example
returned a paper specifically about tornadoes. No relevance improvement over keyword
search has been established.

## Delivery and controls

The [file audit](../../results/2026-11-30-all/posthoc-semantic-delivery.json)
compares the deployed manifest to the repository copy. It checks lengths and published
SHA-256 metadata against the local releases and the pinned original archive index.
It does not download the entire dataset again. The viewer separately checks bounded
blocks before accepting them. Public storage remains subject to [Hub limits](https://huggingface.co/docs/hub/storage-limits).

The [temporary Edge session](../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full.json)
stopped during the full English transfer. The browser reported a storage limit.
The [new disk-backed profile](../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full-profile.json)
finished the same check. This comparison does not isolate a cause. Large local scans
also shared the external disk with other work. Timings are observations from this machine.
Touch emulation provides layout evidence only. Tests of offline repeats use the same open tab
after titles and query vectors were cached.

[Connection tests](../../tests/test_semantic_providers.py) simulate authorization,
denial, cache reuse, revocation and failures. The [viewer check](../../scripts/check_semantic_archive.py)
intercepts the embedding request and supplies an archived vector. Recovering the same paper
is a wiring check that includes the query among candidates. This differs from the held-out
compression benchmark. No live paid provider, customer credit balance or billing behavior
was tested.

## Recovery

If a dataset becomes unavailable, the ordinary lookup and map remain usable.
Revert the affected model’s manifest and edition pointer together to return to a
previous release. Keep the public commits and measured receipts intact. For a full
rollback, remove the semantic pointer from the All papers edition. The historical maps
and the existing hierarchy need no data migration.
