# Independent review of Paper Atlas retrieval

31 December 2026 · [Exploratory protocol](../posthoc/2026-12-29-semantic-search.md) · [CPU verification record](../../results/2026-11-30-all/2026-12-31-retrieval-verification.json)

**Decision.** The compressed indexes met the stated overlap target on the recorded paper queries. This supports a claim about compression fidelity within each model. There is no independent relevance assessment for a reader's question and no scientific basis here for ranking the encoders by usefulness.

## Can an incorrect score pass?

The [report generator](../../scripts/semantic_report.py) previously checked vector identity and accepted the saved pass flag. A wrong overlap, interval or choice of code size could therefore reach the report unchanged. It now [checks the archived lists](../../src/atlas/semantic_evidence.py) before rendering. [Regression tests](../../tests/test_retrieval_evidence.py) change the split, rankings, summaries and decisions and require rejection.

The [replay](../../scripts/verify_retrieval.py) used the hashed paper table and frozen merge tree to reconstruct the query draw from year and branch size. It reproduced the training row digest after excluding both query sets. It checked the development sequence up to the first passing width, the frozen width on the final queries, self-exclusion from paper lists, distinct IDs, intersections, empty lists, worst misses, whole-query bootstrap intervals and decisions. Original-model reference paper ranks matched the frozen neighbor graph. This checks archived predictions without regenerating the vectors or re-ranking every cluster.

The [English](../../results/2026-11-30-all/posthoc-semantic-pq-english.json), [multilingual](../../results/2026-11-30-all/posthoc-semantic-pq-multilingual.json) and [original](../../results/2026-11-30-all/posthoc-semantic-pq-openai.json) results agree with the [reported table](../experiments/2026-11-30-all/semantic/summary.md#compression-fidelity). The rule requires each observed mean to reach the target. The original model's paper interval extends below that target. Its pass cannot establish a lower confidence bound above the threshold.

## What the comparison measures

The [quantizer](../../src/atlas/semantic_pq.py) uses [Faiss product quantization](https://faiss.ai/cpp_api/struct/structfaiss_1_1ProductQuantizer.html). It normalizes decoded rows for [cosine similarity](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances). When excluding the query row, the code removes the **indexed** unit vector from its ancestors. This matters because compression changes its direction. The [hierarchy](../posthoc/2026-12-27-hierarchy.md) already used the full graph, including query rows. The comparison conditions on that tree. It cannot measure generalization to newly inserted papers.

The [paper encoder](../../src/atlas/semantic_encode.py) and [query worker](../../src/atlas/full_web/semantic-providers.js) distinguish [BGE's query instruction and first-token pooling](https://huggingface.co/BAAI/bge-small-en-v1.5) from [E5's query and passage prefixes and masked mean](https://huggingface.co/intfloat/multilingual-e5-small). The compression benchmark uses uncompressed paper vectors as queries. Its intervals reflect variation across those sampled queries with one fitted index. The stratified sample gives no estimate of the mix of live requests, and a single split cannot establish robustness to changes in training rows or codebooks.

The [browser ranker](../../src/atlas/full_web/semantic-rank.js) combines centroid and closest-paper ranks using [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) with [competition ranks for ties](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.rankdata.html). The replay recomputed the displayed paper cosines from saved browser vectors and full or decoded release rows, and cluster scores from the displayed component ranks. Values and ordering agreed within each captured page, including filtered views. This does not independently establish each component's rank across the catalog. The [incomplete transfer](../../results/2026-11-30-all/posthoc-semantic-viewer-all-english-full.json) remains outside that comparison.

## Reproduction

With the [hierarchy workspace](../../docs/hierarchy.md) and [free search releases](../../docs/semantic-indexes.md) available, run these commands from the repository root in the existing environment. Omit `--viewer` to skip reading the index shards. No provider, model inference, browser or GPU is required.

```powershell
uv run --offline --no-sync python -m pytest -q tests/test_retrieval_evidence.py
uv run --offline --no-sync python scripts/verify_retrieval.py --viewer
```
