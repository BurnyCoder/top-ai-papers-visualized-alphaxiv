# What the nested paper topics can establish

27 December 2026 · Post hoc methods review for the [hierarchy protocol](2026-12-27-hierarchy.md)

## What makes the levels nested?

Each paper starts alone. Each merge replaces two active groups with their union. Replaying a longer prefix can only join groups, so every finer group has exactly one parent at any coarser cut. Independently fitting a clustering at each resolution would give no such guarantee.

The [graph builder](../../src/atlas/hierarchy_tree.py) keeps a positive cosine similarity when either paper lists the other among its 29 neighbors, taking the larger weight if both do. [Dhulipala et al.](https://arxiv.org/pdf/2206.11654#page=3) define graph average linkage as the sum of weights joining two groups divided by the product of their sizes. For example, if a paper has one edge of weight 0.25 to a two-paper group, their similarity is 0.125. The missing edge contributes zero. This avoids the quadratic memory of [SciPy’s dense linkage implementation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html), at the cost of discarding similarities that could change the merge order.

## What does the approximation cover?

[Google’s pinned ParHAC implementation](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/hac/parhac.h#L54-L71) groups edges of similar weight and merges in randomized parallel rounds. It documents a factor of (1 + ε)² relative to the best current graph edge. At the [adapter’s](../../scripts/parhac/atlas_parhac.cc) ε of 0.1 this is 1.21. The bound concerns merge choices. It gives no bound on agreement with dense clustering, reproducibility of a partition or topic quality.

Raw similarities can increase. Preserve the [returned merge sequence](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/dendrogram.cc#L340-L460) so children precede parents. For N papers in C connected components, require N − C merges and verify the roots against the graph. Every cut from C through N groups then covers every paper, including isolates.

## Do the names distinguish neighboring groups in text?

The [local naming routine](../../src/atlas/hierarchy_naming.py) uses [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) with [quantized weights](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523). Checking two to four distinct example references establishes that cited papers were supplied. Whether they support the name still requires inspection.

Inspired by [topic intrusion](https://aclanthology.org/D18-1098/), the [diagnostic](../../src/atlas/hierarchy_eval.py) asks whether a withheld paper shares more distinctive words with its own name than with a neighboring group’s name. Exclude withheld texts and exact duplicates from [naming evidence](../../src/atlas/hierarchy_evidence.py). Fit the [TF–IDF](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html) vocabulary on withheld texts. Score cosine wins as one, ties as half and missing names as zero. Compare shuffled names and extracted terms on identical papers. Resample whole group pairs because the two decisions share both names.

Keyword copying can score well and accurate synonyms can tie at zero overlap. All papers influenced membership. Testing the chosen cut on fresh pairs limits selection bias while keeping the fitted tree fixed. [Synthetic graph checks](../../scripts/parhac/test_cli.py) and [scoring tests](../../tests/test_hierarchy_eval.py) cover implementation behavior. Catalog stability, naming throughput, subject agreement and reader judgments require separate evidence.
