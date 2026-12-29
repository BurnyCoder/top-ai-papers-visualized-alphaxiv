# Numerical review of semantic retrieval · 29 December 2026

I checked the Python builder and benchmark against the [exploratory protocol](../posthoc/2026-12-29-semantic-search.md). This review used synthetic arrays and inspected local schema and manifest metadata. It did not run an encoder, fit a codebook, scan the catalog or grade relevance.

## Initial findings

The following counterexamples identify the behavior of the reviewed source. The SHA-256 prefix of [semantic_pq.py](../../src/atlas/semantic_pq.py) at review was `df4174411b6d`.

| Check | Reproduction and observation | Consequence |
|---|---|---|
| Zero centroid after excluding a query | Use float32 rows `[(1,0),(-1,0),(1,1)]`, merges `[(0,1),(3,2)]`, query row 2 and an all-true mask. The CPU `_scores` self dot was 0.9999999999999998. `without_query` returned a root length of 1.49 × 10⁻⁸. Directly excluding row 2 in `aggregate_norms` returned zero. | The residual sum has no direction. The spurious positive length assigned the root a combined score of 2/61. Guard cancellation when subtracting the indexed self and test this case. |
| Exact threshold | Give `_report` 100 queries with reference IDs 0–9 and retrieved IDs 2–11 for both primary endpoints. Every overlap is 8/10. The computed mean was 0.7999999999999998 and the decision was false. | The protocol accepts equality. Use accurate summation and test the boundary and one fewer hit. |
| Stored lengths | For rows `[(1,7),(1,-7),(1,0),(1,0)]`, merges `[(0,1),(2,3),(4,5)]` and query `(1,0)`, all centers point along the first axis. Casting the length array to float32 as in [describe](../../src/atlas/semantic_package.py) changed the first cosine from 1 to about 0.99999995. | Exhaustive search over the original rows can still change cluster tie order relative to the binary64 benchmark. Document this difference or store binary64 lengths. |

The sampled dates and subjects come from `_queries`, which checked the Parquet count only. [Encoding](../../src/atlas/semantic_encode.py) streams ordered ID and input fingerprints, but the archived vector path bypasses encoding. Check the ID fingerprint again when loading benchmark metadata to catch a reordered table. I found no evidence that the actual table was reordered.

## Verification after correction

I repeated the examples on CPU after the updates to [the benchmark](../../src/atlas/semantic_pq.py) and [the exporter](../../src/atlas/semantic_package.py), with local SHA-256 prefixes `8d72e9b06303` and `1d7d1ce7e511`.

- The root now has undefined overall and combined scores after exact cancellation. The decision accepts a mean of 0.800 and rejects 0.799 when one paper hit is lost. Both cases have [regression tests](../../tests/test_semantic_pq.py).
- Reading the exported binary64 lengths back from disk reproduced all three values exactly and retained node order 4, 5, 6 in the tie example. The exporter now calls [the ID-order check](../../src/atlas/hierarchy_export.py) before benchmarking. It accepted `a,b,c` against its own fingerprint and rejected `a,c,b`.
- **Numerical limit.** Replacing the second row in the cancellation example with `(-1, ε)` triggered direct norm recomputation. At ε = 10⁻⁸, the benchmark cosine agreed with explicit vector summation within 4 × 10⁻⁹. At ε = 10⁻²⁰, summing scalar dot products lost the tiny numerator and produced 0 where the direct vector calculation gave about 0.7071. This constructed example shows the sensitivity of almost exactly opposing vectors. Its frequency in the catalog is unknown.

## Independent checks

- With NumPy seed 42, I tested ten random binary trees at each of 3, 7, 23 and 41 leaves. I repeatedly shuffled the remaining nodes and merged the last pair. With nine-dimensional Gaussian float32 vectors, a normalized Gaussian query and a random 60% inclusion mask, both fixed and filtered centers agreed with direct member enumeration in all 80 cases. I compared the [rollup](../../src/atlas/semantic_index.py) with explicit cosine to the summed unit vectors and the mean of the largest four available eligible scores, using NumPy `assert_allclose` with `atol=1e-12` and its default relative tolerance.
- The [encoder](../../src/atlas/semantic_encode.py) uses the [frozen title and abstract rule](../../src/atlas/inference.py), [BGE first-token pooling](https://huggingface.co/BAAI/bge-small-en-v1.5) and [E5 passage prefixes and masked averaging](https://huggingface.co/intfloat/multilingual-e5-small). This checks the recipes, without establishing numerical parity with browser inference.
- [Benchmark selection](../../src/atlas/semantic_pq.py) excludes both query splits from [Faiss codebook fitting](https://faiss.ai/cpp_api/struct/structfaiss_1_1ProductQuantizer.html), normalizes decoded rows, and freezes the width before held-out evaluation. It uses [competition ranks](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.rankdata.html) in [reciprocal rank fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf). The bootstrap resamples whole queries and counts empty references separately. This measures compression fidelity on the stratified paper sample. Human relevance and free-text query quality remain open.
