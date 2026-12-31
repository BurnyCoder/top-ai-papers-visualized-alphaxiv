# Paper Atlas · Multiscale clustering of alphaXiv papers

**[Find papers and clusters by meaning](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)**.
Enter a question in **Semantic search** below the filters on the All papers hierarchy.
Try *recovering 3D surfaces from photographs*. Search starts in your current
branch with your filters. The map highlights matching papers and clusters.

English and multilingual search run free in your browser. The optional
[OpenAI connection](docs/semantic-connections.md) uses your own account.
Check the download size before your first search. The compressed index saves
space and can change which papers appear first.
[Read the illustrated guide](docs/semantic-search.md) ·
[See the checks](reports/experiments/2026-11-30-all/semantic/summary.md) ·
[Run locally](docs/semantic-indexes.md) · [Evaluation plan](reports/posthoc/2026-12-29-semantic-search.md)

**[CPU reproduction and corrections](reports/reviews/2026-12-31-cpu-reproduction.md).**
The two feed passes agree after [reconciling one group ID](results/2026-11-30-all/census-replay.json).
The naming test kept branches separate, but some test papers contributed to
[earlier vocabulary samples](docs/hierarchy-naming.md#what-the-naming-check-holds-out).
The [browser check](results/2026-11-30-all/query-replay.json) reproduced the English
and Czech query rankings on a small sample. Reader relevance remains untested.

**[Independent review · 31 December 2026](reports/reviews/2026-12-31-independent.md).**
Across the four likes-based editions, UMAP put more of the model's nearest neighbors
close together than PCA did. Most neighbors still fell outside the ten closest dots.
The full catalog has one display seed. Its planned comparison across seeds remains open.
We withdrew the shuffled-map binomial tests and rechecked the size comparisons
[within each draw](reports/posthoc/2026-12-31-seed-pairs.md).
[Reproduce the CPU checks](docs/reproduce.md#independent-cpu-verification).

<!-- nested-topics:start -->

**[Open the multiscale map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)** · **[Read the paper](reports/paper.pdf)** · [Conference poster](reports/poster.pdf) · [X/Twitter image](reports/social.png) · [Download the full tree and paper paths](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/443c372331d9081830fb26b7b065c6a1387178db/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/release) · [Map guide](docs/hierarchy-map.md)

Explore **3,502,876 papers** from the alphaXiv snapshot in one searchable tree. Zoom in to split broad fields into finer topics. Every paper belongs to one cluster at each level.

With **Follow zoom** on, the map splits into up to **25,000 clusters**. Choose **100,000 clusters** manually or move the slider all the way to individual papers.

<a href="https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/images/multiscale-mobile.png">
    <img src="docs/images/multiscale.png" alt="The multiscale alphaXiv map after one zoom step. Labels identify topics such as quantum Hall edge states and large language models.">
  </picture>
</a>

## Explore the cluster tree

1. [Search cluster names](docs/hierarchy-map.md#search-cluster-names) for `mechanist` to find mechanistic interpretability across branches. Equally close matches rank by **total likes**.
2. [Hover over a tree row](docs/hierarchy-map.md#preview-a-tree-row) to highlight its papers on the map. Select a name to [zoom to its two subclusters](docs/hierarchy-map.md#open-a-branch). Each parent shows the most liked child first. Paper filters update the order.
3. **Show other clusters** starts on. Pan to the lighter points and select a nearby paper or [another cluster](docs/hierarchy-map.md#explore-nearby-clusters). Turn it off to see just the selected branch at the same zoom.
4. [Hover over a paper](docs/hierarchy-map.md#highlight-a-cluster) to see its title and highlight the whole cluster. **Tree** opens the path and scrolls to the highlighted row. Select the paper to find its closest neighbors in the original embedding space.
5. Select **Within … ×** to return to all clusters at the same zoom. The map centers on the branch you just left and [keeps its papers and name highlighted](docs/hierarchy-map.md#open-a-branch). **Tree** opens and scrolls to the same highlighted cluster. Select its name to reopen it or **Highlighted … ×** to clear both highlights. **Back** retraces one step.

### How reliable are the names?

Local [Qwen3.5](docs/hierarchy-naming.md) named **49,999 clusters** across the automatic levels. Finer manual levels use extracted terms. Names can repeat or describe just part of a cluster.

The [exploratory naming check](reports/experiments/2026-11-30-all/hierarchy/summary.md#local-naming-and-held-out-comparisons) asked whether a held-out paper shared more vocabulary with its own cluster label than with a neighboring label. Ties earned half credit. Missing own labels scored zero. Intervals resample pairs with a fixed vocabulary. Extracted terms scored slightly higher on fresh pairs. The groups were separate from selection, but [background texts used for term weights overlapped across trials](docs/hierarchy-naming.md#what-the-naming-check-holds-out). This measures word overlap and leaves reader preference open.

| Label source | Matching score (95% interval) |
|---|---|
| Local Qwen3.5 | 77.00% (73.50%–80.62%) |
| Extracted terms | 78.38% (74.62%–81.88%) |
| Shuffled names | 49.38% (47.38%–51.50%) |

[First partition](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/56224fb87febefc6f6d5ae16186628a0243a45f1/snapshots/2026-11-30-all/hierarchy/2f4336b78c9ea30776dd626024470a193ea6341521cc9e17e87aef238f5d7ae8/first) · [Technical supplement](reports/experiments/2026-11-30-all/hierarchy/paper.pdf) · [Results and limitations](reports/experiments/2026-11-30-all/hierarchy/summary.md) · [Protocol](reports/posthoc/2026-12-27-hierarchy.md) · [Offline pipeline](docs/hierarchy.md)

<!-- nested-topics:end -->

## Maps, papers and data

The [homepage](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) opens the full catalog with the hierarchy turned on. Choose **Original HDBSCAN** to see the earlier flat topics. The other four maps were fitted independently to papers above each like threshold.

Every dot represents a paper in a dated [alphaXiv](https://www.alphaxiv.org/about) snapshot. The map uses titles and abstracts to place related work nearby. The [projection study](#at-a-glance) measures how often those visual neighbors agree with the closest papers in the original high-dimensional data.

**Maps:** [All papers · multiscale](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [More than 10 likes](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/) · [More than 20](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-20/) · [More than 50](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-50/) · [More than 100](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-100/)

**Papers:** [Multiscale clustering](reports/paper.pdf) · [Short summary](reports/summary.md) · [All papers · projection study](reports/experiments/2026-11-30-all/seed-42/paper.pdf) · [More than 10](reports/over-10/paper.pdf) · [More than 20](reports/over-20/paper.pdf) · [More than 50](reports/over-50/paper.pdf) · [More than 100](reports/over-100/paper.pdf)

**Data:** [Reconstruct any level](docs/hierarchy-export.md) · [Hugging Face dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas) · [Hugging Face collection](https://huggingface.co/collections/BurnyCoder/alphaxiv-paper-atlas-6b0813ca579f3a0893eb123a) · [Embedding downloads](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

**Contents:** [Cluster tree](#explore-the-cluster-tree) · [Naming checks](#how-reliable-are-the-names) · [At a glance](#at-a-glance) · [Visual summary](#visual-summary) · [Explained two ways](#explained-two-ways) · [Concrete examples](#concrete-examples-inputs-outputs-and-reference-neighbors) · [Results by edition](#results-by-edition) · [Post-hoc audit](#post-hoc-audit-analyses-exploratory) · [Methodology](#methodology) · [Run matrix](#run-matrix) · [What happens when you run it](#what-happens-when-you-run-it) · [Install and use](#install-set-up-and-use) · [Features and technologies](#features) · [Repository layout](#repository-layout) · [Study records](#study-records-and-documentation) · [Sources](#related-work-and-sources) · [To-do](#to-do)

## At a glance

- **Multiscale clustering.** [ParHAC](https://arxiv.org/abs/2206.11654) builds a hierarchy from similarities between papers. Each split divides one cluster into two. Likes order the branches in the tree. They do not determine the clusters. The [exploratory hierarchy](reports/experiments/2026-11-30-all/hierarchy/summary.md) uses the frozen full catalog and covers papers that the original clustering left unassigned.
- **Original study.** There are five dated editions: the full alphaXiv catalog and the papers above 10, 20, 50 and 100 public likes. Each edition has a searchable map, a research paper and a frozen dataset.
- **How the original maps work.** OpenAI [`text-embedding-3-large`](https://developers.openai.com/api/docs/models/text-embedding-3-large) turns each title and abstract into a vector. Exact cosine nearest neighbors in that vector space define each paper's ten reference neighbors. They describe relatedness as this one embedding model sees it, not an external ground truth. [UMAP](https://arxiv.org/pdf/1802.03426) lays the vectors out in two dimensions for the map. A separate ten-dimensional UMAP fit feeds [HDBSCAN](https://joss.theoj.org/papers/10.21105/joss.00205), which groups papers into topics, and [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) names each original topic from representative papers. This follows the [UMAP clustering guide](https://umap-learn.readthedocs.io/en/latest/clustering.html).
- **Motivation.** A two-dimensional map can put papers next to different neighbors than their text embeddings do. The atlas measures this loss and lists the closest papers in the original embedding space. [Literature review](reports/literature-review.md)
- **Preregistered question.** Does two-dimensional UMAP keep more of each paper's ten original neighbors than two-dimensional PCA? The primary endpoint is the paired difference in recall@10, which is the standard quality measure Q_NX(10) of [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017), averaged over seeds 42–51, with a two-sided 95% Student t interval across seeds. A positive lower bound supports the hypothesis, and an upper bound at or below zero falsifies it. [Preregistration](reports/preregistration.md) · [Run matrix](reports/planned-runs.md)
- **What this repository adds.** Four [likes-based snapshots](reports/preregistration.md) compare UMAP, PCA and shuffled positions across ten seeds each. The [full catalog](reports/all/preregistration.md) uses the chronological feed across all like counts. Only its display seed is complete. These populations overlap, so the comparisons are not independent replications on unrelated data. [Murray et al.](https://arxiv.org/html/2511.02601v1) also embedded scientific titles and abstracts, clustered them and evaluated language-model labels.
- **Positive results.** UMAP kept more original neighbors than PCA, and PCA more than shuffled positions, at every measured seed of every edition. The registered test was supported in every edition with ten seeds. Papers in the same primary topic shared an arXiv subject more often than under shuffled tags.
- **Negative results.** Mean recall was below half in every edition and lower in larger editions. The editions differ in corpus and fit. In the full catalog, HDBSCAN left most papers unassigned. The PCA clustering ablation produced few groups and its subject agreement was slightly above one shuffle. The [full-catalog cross-seed test](reports/all/planned-runs.md) is pending.
- **Exploratory results.** [t-SNE](https://jmlr.org/papers/v9/vandermaaten08a.html) kept more original neighbors than UMAP in the three editions tested. With equal numbers of k-means clusters and every paper assigned, 10D UMAP had higher shared-subject agreement than PCA in all four threshold editions. Recall fell as nested samples grew at a fixed epoch budget. [Post-hoc results](#post-hoc-audit-analyses-exploratory)

The next two tables report the original projection and flat clustering study. The unassigned percentages refer to HDBSCAN. The multiscale tree assigns every paper. Run `uv run atlas readme` to regenerate the tables and comparisons from the result files.

<!-- overview:start -->

**Projection: how many of each paper's ten closest papers stay among its ten closest dots?** Recall@10 is averaged over all measured seeds; PCA is deterministic.

| Edition | Papers | Seeds | UMAP (method) | PCA (baseline) | Shuffled positions (control) | UMAP − PCA, 95% seed interval | Registered test |
|---|---:|---:|---:|---:|---:|---|---|
| All papers | 3,502,876 | 1 | 2.32% | 0.0161% | 0.000228% | 2.30 pp (one seed; interval deferred) | pending |
| More than 10 likes | 100,942 | 10 | 8.99% | 0.207% | 0.00983% | 8.78 pp (8.70 to 8.86) | supported |
| More than 20 likes | 36,276 | 10 | 12.81% | 0.492% | 0.0288% | 12.32 pp (12.27 to 12.37) | supported |
| More than 50 likes | 10,140 | 10 | 18.69% | 1.42% | 0.0971% | 17.28 pp (17.23 to 17.33) | supported |
| More than 100 likes | 3,703 | 10 | 26.34% | 2.86% | 0.27% | 23.49 pp (23.36 to 23.61) | supported |

**Clustering at display seed 42: primary topics versus the PCA ablation.** Shared subject is the share of tagged same-topic paper pairs with at least one common arXiv category. Each clustering has its own shuffled-tag control over the same pairs.

| Edition | Topics (10D UMAP + HDBSCAN) | Unassigned | Shared subject | Shuffled tags | Topics (10-PC ablation) | Unassigned | Shared subject | Shuffled tags |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All papers | 16,711 | 60.06% | 78.01% | 4.83% | 2 | 5.20% | 4.89% | 4.84% |
| More than 10 likes | 725 | 42.04% | 76.13% | 27.48% | 49 | 89.16% | 17.99% | 26.60% |
| More than 20 likes | 313 | 38.01% | 79.95% | 36.83% | 21 | 86.65% | 37.19% | 36.83% |
| More than 50 likes | 115 | 32.17% | 80.13% | 43.83% | 17 | 82.79% | 43.02% | 44.61% |
| More than 100 likes | 56 | 33.54% | 70.36% | 48.22% | 10 | 75.21% | 68.66% | 49.08% |

- UMAP kept more original neighbors than PCA at every measured seed in all 5 editions (41 seed fits).
- PCA kept more original neighbors than shuffled positions at every measured seed in all 5 editions (41 seed fits).
- Even with UMAP, 73.66% to 97.68% of a paper's ten original neighbors were not among its ten nearest screen points, depending on the edition.
- UMAP recall fell at every step from the smallest edition, More than 100 likes (3,703 papers, 26.34%), to the largest, All papers (3,502,876 papers, 2.32%). The editions differ in corpus, UMAP epoch budget and coordinate system, so this is an observational trend, not a controlled scaling experiment.
- The primary topics left fewer papers unassigned and shared subjects more often than the PCA ablation in More than 10 likes, More than 20 likes, More than 50 likes, More than 100 likes. The two clusterings assign different papers, so the agreement comparison is conditional.
- In All papers, the ablation formed 2 topics and left 5.20% unassigned, against 60.06% for the primary topics.
- Within primary topics, tagged pairs shared an arXiv subject 1.46 to 16.14 times as often as their shuffled-tag control. For the ablation the ratio was 0.68 to 1.40. Below 1 means less often than in that shuffle of the tags.

**Projection and clustering results** [All papers](results/2026-11-30-all/display-seed.json) · [More than 10 likes](results/2026-11-26-over-10/evaluation.json) · [More than 20 likes](results/2026-11-26-over-20/evaluation.json) · [More than 50 likes](results/2026-11-26-over-50/evaluation.json) · [More than 100 likes](results/2026-11-26/evaluation.json)

<!-- overview:end -->

## Visual summary

### Multiscale clustering

[![Circular tree of alphaXiv papers. Each colored branch leads to a map showing that field's papers at their actual UMAP positions.](reports/social.png)](reports/social.png)

[Download the X/Twitter image](reports/social.png) · [Explore the same tree on the map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [How to read the tree](docs/reproduce.md#rebuild-the-multiscale-graphics)

[![Conference poster with the broad cluster names around the tree. The Large Language Models branch leads to a worked split, followed by the timing, naming and subject comparisons.](reports/poster.png)](reports/poster.pdf)

[Open the print poster (PDF)](reports/poster.pdf) or [download the preview (PNG)](reports/poster.png). The blue branch shows how a broad name can miss some of the subjects inside it. The [post hoc study](reports/summary.md) also explains why the hierarchy can cover every paper while scoring lower than HDBSCAN on shared subjects.

### Broad clusters on the circular tree

Start at **Large Language Models** on the right and read clockwise. Each colored line connects a branch to its map and name. The arc shows how many clusters belong to that branch at the **Disciplines** preset.

The maps below use the same positions and scale. Color shows the papers in one field against the rest of the catalog in gray. The small blue dot above the main cloud marks **Jacob's ladders**. [How the maps were made](docs/reproduce.md#rebuild-the-multiscale-graphics) · [Source names and totals](results/2026-11-30-all/public-multiscale-home-verification.json)

[![Ten broad fields in clockwise tree order, each highlighting its own papers in the shared UMAP projection. The table below lists their names and counts.](docs/images/field-maps.png)](docs/images/field-maps.png)

<!-- broad-clusters:start -->

| Cluster name | Total likes | Papers |
|---|---|---|
| Large Language Models | 3,064,987 | 575,717 |
| optimal control | 948,839 | 365,986 |
| Wireless communication networks | 58,995 | 59,572 |
| cell differentiation | 375,236 | 605,443 |
| quantum field theory | 284,202 | 432,213 |
| galaxy clusters | 219,072 | 286,910 |
| spin dynamics in graphene | 359,000 | 426,969 |
| discontinuous Galerkin methods | 213,663 | 229,828 |
| Graphs of bounded degree | 312,681 | 520,159 |
| Jacob's ladders | 43 | 79 |

<!-- broad-clusters:end -->

Local Qwen3.5 used a sample of each cluster's papers to name it. A name can describe only part of a broad cluster. [Search for a name on the map](docs/hierarchy-map.md#search-cluster-names) to explore its papers.

### Follow the split on the map

[![The multiscale explorer with the Large Language Models branch open and two subclusters highlighted on the map](docs/images/multiscale-branch.png)](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)

Select **Large Language Models** on the opening map to explore its two child clusters. Their dots in the tree match the map colors. [See the same branch on a phone](docs/images/multiscale-branch-mobile.png) · [How to open a branch](docs/hierarchy-map.md#open-a-branch)

### How the map is built

![Data flow from the likes feed to the displayed map, topics and related papers](reports/figures/architecture.png)

```mermaid
flowchart LR
  A["alphaXiv public feed"] -->|"two independent passes"| B["Verified census: paper groups and likes"]
  B -->|"title + abstract"| C["text-embedding-3-large vectors"]
  C --> D["Exact cosine kNN graph"]
  D --> P["Full catalog similarity graph"]
  P --> Q["ParHAC nested clusters"]
  Q --> R["Local Qwen3.5 labels and finer keywords"]
  R --> S["Multiscale map and downloadable tree"]
  D --> E["Ten original neighbors (embedding-space reference)"]
  D --> F["UMAP 2D: map positions (method)"]
  D --> G["UMAP 10D"]
  G --> H["HDBSCAN topics"]
  H --> I["GPT-6 Luna names with cited papers"]
  C --> J["PCA 2D (baseline)"]
  F --> K["Shuffled positions (control)"]
  C --> L["PCA 10D to HDBSCAN (ablation)"]
  E --> M["Recall@10 per seed"]
  F --> M
  J --> M
  K --> M
  H --> N["Shared arXiv subject vs shuffled tags"]
  L --> N
  M --> O["Explorer, paper PDF, README tables, Hugging Face data"]
  N --> O
  I --> O
```

[Watch the map walkthrough](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/walkthrough.mp4) (more than 10 likes) · [Watch the map walkthrough](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-20/walkthrough.mp4) (more than 20 likes)

## Explained two ways

**In plain words.** Imagine sorting millions of papers onto a table so similar ones lie side by side. We measured how many of the ten papers closest in the original embedding space also appear among the ten nearest dots. UMAP keeps more of those neighbors on average than PCA or random placement. Even so, average retention is below half. Use the map to browse regions. Click a paper to see its closest papers, computed from the full embedding. "Closest" here means closest as one embedding model measures text similarity, which is a useful reference but not proof that two papers are related.

**For specialists.** For each paper *i*, let $N_{10}^{\text{emb}}(i)$ be its ten nearest neighbors by cosine distance in the original embedding space, and let $N_{10}^{\text{2D}}(i)$ be its ten nearest by Euclidean distance in a layout. Both exclude *i*, and ties break by group ID. We report

$$\text{Recall@10}=\frac{1}{N}\sum_{i=1}^{N}\frac{\lvert N_{10}^{\text{emb}}(i)\cap N_{10}^{\text{2D}}(i)\rvert}{10}$$

for UMAP (method), centered PCA (baseline) and a per-seed random permutation of UMAP positions (control). This is the rank-based quality measure $Q_{NX}(10)$ of [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017). With exchangeable random ranks, the expected score is $10/(N-1)$, which differs between editions, so the post-hoc audit also reports the chance-rescaled $R_{NX}(10)=\big((N-1)Q_{NX}(10)-10\big)/(N-11)$, which has expectation 0 at chance and 1 for perfect retention ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036), Eq. 44). Topics come from HDBSCAN on an independent 10D UMAP fit. They are evaluated by shared-arXiv-subject agreement over tagged within-cluster pairs, against a tag-shuffling control and a 10-principal-component clustering ablation. Seed variation is summarized with a paired t interval over seeds. It describes algorithmic variability on a frozen corpus, not sampling of papers, and because PCA is deterministic it reflects only UMAP's seed variance. The same kNN-preservation statistic is reported by [Kobak & Berens](https://doi.org/10.1038/s41467-019-13056-x) at k = 10 and benchmarked by [Huang et al.](https://doi.org/10.1038/s42003-022-03628-x) at k = 5. [Standardized methods review](reports/standardized-methods-review.md)

### Glossary

| Term | Plain meaning | Technical meaning |
|---|---|---|
| Embedding | A list of numbers that summarizes what a text is about | `text-embedding-3-large` vector of the title, a blank line and the abstract, at the model's default 3,072 dimensions |
| Original neighbors (embedding-defined reference) | The ten papers whose text is most similar, as the embedding model measures it | Ten nearest by cosine distance in the full vector space, excluding the paper itself; ties by group ID |
| Recall@10, Q_NX(10) and R_NX(10) | Of a paper's ten most similar papers, the share that are also among its ten closest dots; R_NX rescales it so that 0 is random placement | The formula above, averaged over all papers. It equals [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017)'s Q_NX(10). Chance is 10/(N−1); R_NX(10) = ((N−1)·Q_NX − 10)/(N−11) ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)) |
| UMAP | A method that flattens high-dimensional points while trying to keep neighbors together | Uniform Manifold Approximation and Projection: a weighted kNN graph with a low-dimensional layout optimized against it; cosine metric, 30 neighbors, minimum distance 0.1 in 2D and 0 in 10D; umap-learn's default optimization length, 500 epochs up to 10,000 papers and 200 above, so 500 for the more-than-100-likes edition and 200 for the others ([paper](https://arxiv.org/pdf/1802.03426), [precomputed neighbors](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html), [defaults in `umap_.py`](https://github.com/lmcinnes/umap/blob/master/umap/umap_.py)) |
| PCA (baseline) | The simplest flat view: the two directions in which papers vary most | Centered principal component analysis: full SVD in the threshold editions ([`geometry.py`](src/atlas/geometry.py)), an eigendecomposition of the exact centered covariance in the full catalog ([`full_geometry.py`](src/atlas/full_geometry.py)); deterministic up to component signs, which leave distances unchanged; first 2 components for the map baseline, first 10 for the clustering ablation |
| Shuffled positions (control) | The same dots dealt out to papers at random, which shows what chance gives | A seeded random permutation of the paper-to-UMAP-position mapping, one per seed |
| Multiscale clustering | One tree links broad fields, topics and individual papers | [ParHAC](reports/posthoc/2026-12-27-hierarchy-methods.md) uses approximate average linkage on the sparse similarity graph. A cut selects one level of that tree. |
| Cluster name | A short description of a group of papers | [Local Qwen3.5](docs/hierarchy-naming.md) labels nodes through the automatic zoom limit. Finer internal nodes use extracted terms. |
| HDBSCAN and "unassigned" | Groups papers that sit in dense regions; papers in sparse regions get no topic | Hierarchical density clustering with minimum cluster size 20, minimum samples 5 and excess-of-mass selection; label −1 is noise. Minimum samples follows the scikit-learn convention, which counts the point itself; the full catalog's `hdbscan`-library call passes 4 for the same neighborhood, because that library excludes the point ([parameters](https://hdbscan.readthedocs.io/en/latest/parameter_selection.html)) |
| Ablation | Swap out one component to see whether it matters | HDBSCAN on the first ten PCA components in place of 10D UMAP, all other settings equal |
| Shared subject and shuffled-tag control | Do grouped papers carry the same arXiv category more often than chance? | Share of tagged within-cluster pairs with at least one common arXiv category, pooled over all pairs, so large clusters weigh more; the control shuffles whole tag sets among tagged papers and keeps cluster sizes. Finer partitions tend to score higher, so comparisons between clusterings of different granularity are confounded |
| Seed and 95% seed interval | How precisely do the reruns estimate the average advantage on this fixed set of papers? | The four threshold editions use a two-sided [Student t interval for the mean paired difference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html) in UMAP and PCA recall over seeds 42–51. The [full catalog](results/2026-11-30-all/display-seed.json) has one seed and no such interval. |
| Adjusted Rand index | How similar two groupings are: 0 is chance, 1 is identical | Each seed's clustering against seed 42, over all papers and over jointly assigned papers. In the all-row calculation for any edition, label −1 groups all unassigned papers together. Shared nonassignment can affect the score. Seed 42 compared with itself is a reference, not a repeat ([scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html)) |
| Two-pass census | Read the feed twice with different page sizes and compare the groups found | Exclude external entries, reconcile ties or chronological overlaps, then compare group membership. The full catalog needed a [documented change of group ID](reports/all/group-identity-amendment.md). |
| Preregistration | Write down the hypothesis and test before seeing any results | Dated protocols in `reports/**/preregistration.md`, published before inference |
| Topic naming | A language model reads typical papers of a topic and proposes a short name | GPT-6 Luna with structured output reads distinctive terms and the papers nearest the topic centroid (title and abstract excerpt). The terms come from a cluster-level TF–IDF: 1–2-word counts summed per topic and weighted with scikit-learn's smoothed IDF, which resembles but is not BERTopic's c-TF-IDF ([scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfTransformer.html), [BERTopic](https://arxiv.org/abs/2203.05794)). The model is asked for a two-to-seven-word name and two to four cited paper IDs. The code checks that the cited IDs were among those shown and that the name has at most 100 characters; it does not check the word count or whether names repeat |
| Batch API | Send many model requests as one job that finishes later at a lower price | OpenAI's asynchronous batch endpoint: requests are uploaded as a JSONL file with a 24-hour completion window and billed at a discount; the full catalog used it for embeddings and topic names ([guide](https://developers.openai.com/api/docs/guides/batch), [`batch_jobs.py`](src/atlas/batch_jobs.py)) |
| pp | Percentage points | The difference between two percentages |
| t-SNE (post-hoc baseline) | Another method that flattens points while keeping neighbors together, the main alternative to UMAP | t-distributed stochastic neighbor embedding ([van der Maaten & Hinton 2008](https://jmlr.org/papers/v9/vandermaaten08a.html)), run with [openTSNE](https://github.com/pavlin-policar/openTSNE): perplexity 30, cosine affinities, PCA initialization, seeds 42–51 |
| k-means at matched k (post hoc) | Both methods assign every paper to a group and use the same number of groups. Group sizes and the pairs being scored can still differ. | [Lloyd k-means](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) on 10D UMAP and ten principal components, with k set to the primary topic count and ten initializations for each [restart](src/atlas/posthoc.py) |
| Welch interval and sign test (post hoc) | The interval compares averages. The sign test counts wins within paired runs. | The [Welch interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) assumes independent groups and allows unequal variances. The [sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm) drops tied seeds and tests whether positive and negative UMAP − PCA differences are equally likely, assuming independent signs. [Implementation](src/atlas/posthoc.py) |

## Concrete examples: inputs, outputs and reference neighbors

The block below is generated from the coordinates the browser downloads, so it shows exactly what a visitor sees. The input is a paper's title and abstract. The output is its map position and its topic name. The reference is its ten original-space neighbors, the papers closest to it in the embedding space.

<!-- examples:start -->

These examples use the 2026-11-26-over-10 map of papers with more than 10 likes (100,942 papers, display seed 42). Recomputing recall@10 from the coordinates shipped to the browser reproduces the recorded values: UMAP 8.96%, PCA 0.207%, shuffled 0.0101%. The papers are chosen by a fixed rule: the most-liked paper and the paper at the median like count. The reference is each paper's ten closest papers in the original embedding space: relatedness as the embedding model measures it, not an external ground truth. ✓ means that neighbor is also among the paper's ten nearest dots in that 2D layout.

![Selected papers and their embedding-space neighbors in the UMAP, PCA and shuffled layouts](reports/over-10/figures/neighbor-example.png)

**How many of its ten embedding-space neighbors each paper keeps on screen, across all papers in this map:**

| Layout | 0 of 10 | 1 of 10 | 2 of 10 | 3 of 10 | 4 of 10 | 5 of 10 | 6 of 10 | 7 of 10 | 8 of 10 | 9 of 10 | 10 of 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| UMAP | 50.96% | 26.09% | 12.50% | 5.90% | 2.79% | 1.15% | 0.422% | 0.134% | 0.0386% | 0.0168% | 0.00198% |
| PCA | 98.00% | 1.93% | 0.0594% | 0.00892% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Shuffled | 99.90% | 0.101% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |

Under UMAP, 50.96% of papers kept none of their ten embedding-space neighbors among their ten nearest dots and 1.76% kept at least half.

**Most-liked paper:** [Perception Encoder: The best visual embeddings are not at the output of the network](https://www.alphaxiv.org/abs/2504.13181) · 3,395 likes

| Rank | Ten closest papers in the original embedding space (reference) | Likes | UMAP | PCA | Shuffled |
|---:|---|---:|:---:|:---:|:---:|
| 1 | [Pushing the Frontier of Audiovisual Perception with Large-Scale Multimodal Correspondence Learning](https://www.alphaxiv.org/abs/2512.19687) | 33 | ✗ | ✗ | ✗ |
| 2 | [Elevating Visual Perception in Multimodal LLMs with Visual Embedding Distillation](https://www.alphaxiv.org/abs/2412.09585) | 14 | ✗ | ✗ | ✗ |
| 3 | [Perceptio: Perception Enhanced Vision Language Models via Spatial Token Generation](https://www.alphaxiv.org/abs/2603.18795) | 22 | ✗ | ✗ | ✗ |
| 4 | [Advancing General Multimodal Capability of Vision-language Models with Pyramid-descent Visual Position Encoding](https://www.alphaxiv.org/abs/2501.10967) | 20 | ✗ | ✗ | ✗ |
| 5 | [PerceptionGPT: Effectively Fusing Visual Perception into LLM](https://www.alphaxiv.org/abs/2311.06612) | 21 | ✗ | ✗ | ✗ |
| 6 | [Efficient Universal Perception Encoder](https://www.alphaxiv.org/abs/2603.22387) | 84 | ✗ | ✗ | ✗ |
| 7 | [PercepCap: Video Captioner with Structured Spatio-Temporal Perception](https://www.alphaxiv.org/abs/2607.20389) | 12 | ✗ | ✗ | ✗ |
| 8 | [VideoPerceiver: Enhancing Fine-Grained Temporal Perception in Video Multimodal Large Language Models](https://www.alphaxiv.org/abs/2511.18823) | 11 | ✗ | ✗ | ✗ |
| 9 | [Video Generation Models are General-Purpose Vision Learners](https://www.alphaxiv.org/abs/2607.09024) | 271 | ✗ | ✗ | ✗ |
| 10 | [OneVision-Encoder: Codec-Aligned Sparsity as a Foundational Principle for Multimodal Intelligence](https://www.alphaxiv.org/abs/2602.08683) | 137 | ✗ | ✗ | ✗ |
| | **Also among the ten nearest screen points** | | **0/10** | **0/10** | **0/10** |

Nearest UMAP dots instead: [Rigel: Self-Distilled Score Adaptation for Image and Video Captioning Evaluation](https://www.alphaxiv.org/abs/2606.29997), [Polos: Multimodal Metric Learning from Human Feedback for Image Captioning](https://www.alphaxiv.org/abs/2402.18091), [Unifying Specialized Visual Encoders for Video Language Models](https://www.alphaxiv.org/abs/2501.01426).

**Median-liked paper:** [Reflected Proximal Dynamics for Accelerated High-Accuracy Log-Concave Sampling](https://www.alphaxiv.org/abs/2610.16248) · 16 likes

| Rank | Ten closest papers in the original embedding space (reference) | Likes | UMAP | PCA | Shuffled |
|---:|---|---:|:---:|:---:|:---:|
| 1 | [Subpolynomial-Query Proximal Sampling Beyond Log-Concavity](https://www.alphaxiv.org/abs/2611.03442) | 26 | ✗ | ✗ | ✗ |
| 2 | [Improved sampling algorithms and functional inequalities for non-log-concave distributions](https://www.alphaxiv.org/abs/2507.11236) | 46 | ✗ | ✗ | ✗ |
| 3 | [Gaussian Cooling and Dikin Walks: The Interior-Point Method for Logconcave Sampling](https://www.alphaxiv.org/abs/2307.12943) | 14 | ✗ | ✗ | ✗ |
| 4 | [Sampling from a log-concave distribution with Projected Langevin Monte Carlo](https://www.alphaxiv.org/abs/1507.02564) | 12 | ✗ | ✗ | ✗ |
| 5 | [Preconditioned Regularized Wasserstein Proximal Sampling](https://www.alphaxiv.org/abs/2509.01685) | 12 | ✗ | ✗ | ✗ |
| 6 | [On the query complexity of sampling from non-log-concave distributions](https://www.alphaxiv.org/abs/2502.06200) | 52 | ✗ | ✗ | ✗ |
| 7 | [Beyond Scores: Proximal Diffusion Models](https://www.alphaxiv.org/abs/2507.08956) | 12 | ✗ | ✗ | ✗ |
| 8 | [Diffusion at Absolute Zero: Langevin Sampling using Successive Moreau Envelopes [journal paper]](https://www.alphaxiv.org/abs/2503.22258) | 26 | ✗ | ✗ | ✗ |
| 9 | [High-accuracy sampling for diffusion models and log-concave distributions](https://www.alphaxiv.org/abs/2602.01338) | 16 | ✗ | ✗ | ✗ |
| 10 | [Fast Score-Based Sampling via Log-Concave Reductions](https://www.alphaxiv.org/abs/2512.24152) | 22 | ✗ | ✗ | ✗ |
| | **Also among the ten nearest screen points** | | **0/10** | **0/10** | **0/10** |

Nearest UMAP dots instead: [Lipschitz continuity of probability kernels in the optimal transport framework](https://www.alphaxiv.org/abs/2010.08380), [Community Detection and Stochastic Block Models](https://www.alphaxiv.org/abs/1703.10146), [Detection of evolutionary shifts in variance under an Ornsten-Uhlenbeck model](https://www.alphaxiv.org/abs/2312.17480).

**Topic naming: input and output for the three largest topics.**

- **Large language models for recommendation** (1,349 papers). Input: 12 distinctive terms (`recommendation`, `item`, `recommender`, `user`, `recommender systems`, `items`, …) and 7 papers nearest the topic centroid. Output: this name, citing [Rethinking LLM-Based Recommendations: A Personalized Query-Driven Parallel Integration](https://www.alphaxiv.org/abs/2504.11889), [Harmonizing Semantic and Collaborative in LLMs: Reasoning-based Embedding Generator for Sequential Recommendation](https://www.alphaxiv.org/abs/2606.16703), [Adapting Large Language Models by Integrating Collaborative Semantics for Recommendation](https://www.alphaxiv.org/abs/2311.09049), [HLLM: Enhancing Sequential Recommendations via Hierarchical Large Language Models for Item and User Modeling](https://www.alphaxiv.org/abs/2409.12740). Reference check: `cs.IR` is tagged on 89.92% of the topic's tagged papers.
- **LLM Agents for Software Engineering** (1,010 papers). Input: 12 distinctive terms (`code`, `swe`, `software`, `llms`, `code generation`, `agents`, …) and 7 papers nearest the topic centroid. Output: this name, citing [CodeAgent: Enhancing Code Generation with Tool-Integrated Agent Systems for Real-World Repo-level Coding Challenges](https://www.alphaxiv.org/abs/2401.07339), [Enhancing LLM Code Generation: A Systematic Evaluation of Multi-Agent Collaboration and Runtime Debugging for Improved Accuracy, Reliability, and Latency](https://www.alphaxiv.org/abs/2505.02133), [SWE-Dev: Building Software Engineering Agents with Training and Inference Scaling](https://www.alphaxiv.org/abs/2506.07636). Reference check: `cs.SE` is tagged on 84.46% of the topic's tagged papers.
- **Vision-language models for autonomous driving** (935 papers). Input: 12 distinctive terms (`driving`, `autonomous driving`, `autonomous`, `planning`, `end autonomous`, `traffic`, …) and 7 papers nearest the topic centroid. Output: this name, citing [VDRive: Leveraging Reinforced VLA and Diffusion Policy for End-to-end Autonomous Driving](https://www.alphaxiv.org/abs/2510.15446), [DriveMind: A Dual Visual Language Model-based Reinforcement Learning Framework for Autonomous Driving](https://www.alphaxiv.org/abs/2506.00819), [DriveVLM-RL: Neuroscience-Inspired Reinforcement Learning with Vision-Language Models for Safe and Deployable Autonomous Driving](https://www.alphaxiv.org/abs/2603.18315). Reference check: `cs.CV` is tagged on 57.22% of the topic's tagged papers.

<!-- examples:end -->

The four panels below show the same papers in each layout and topic assignment for the more-than-10-likes edition. They are the method (UMAP with primary topics), the baseline (PCA), the control (shuffled positions) and the ablation (PCA-based topics). Gray points are unassigned. The second figure shows how each metric varies across the ten seeds.

![UMAP, PCA, shuffled positions and the PCA-clustering ablation for papers with more than 10 likes](reports/over-10/figures/comparisons.png)

Panel D uses a separate clustering. Colors repeat across groups. A shared color alone cannot identify a cluster or match it across panels.

![Recall by seed, adjusted Rand agreement including unassigned papers, and fraction jointly assigned with seed 42 for papers with more than 10 likes](reports/over-10/figures/metrics.png)

## Results by edition

Each block below is written by the build for that edition (`uv run atlas build --snapshot <id>`) from its frozen results.

### All papers (full catalog)

Start with the [multiscale map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) or [download the hierarchy](docs/hierarchy-export.md). The [hierarchy results](reports/experiments/2026-11-30-all/hierarchy/summary.md) cover group sizes, naming checks and limitations. The seed results below describe the original flat clustering and the quality of the plotted positions.

Select **UMAP → 3D** to explore the independently fitted three-dimensional map. Drag to rotate, Shift-drag to pan and scroll to zoom. On touchscreens, use two fingers to pan and pinch. Selecting a dot opens the paper. Switching back to **2D** restores the previous view. The score beneath each map measures how many of the original ten nearest papers it retains. [Open All papers](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/) · [3D method and measurement](reports/all/umap-3d.md)

<a href="https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/images/paper-atlas-all-3d-mobile.png">
    <img src="docs/images/paper-atlas-all-3d.png" alt="Rotated All papers UMAP with topic-colored papers, the 3D toggle selected and the measured neighbor retention beneath the map">
  </picture>
</a>

*The full catalog on GitHub Pages. Gray points are papers without a topic assignment.* [Desktop and touch verification](results/2026-11-30-all/public-umap-3d-browser-verification.json)

<!-- results-all:start -->

Explore all 3,502,876 papers in the dated full-catalog atlas. Point area shows positive like counts and hollow markers show zero likes. Seed 42 supplies the layout and original HDBSCAN assignments. The sensitivity runs are deferred. [Open the map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [Corrected seed-42 results](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/066b481fb9073443547f730e3e8337039c61d90d/reports/experiments/2026-11-30-all/seed-42/paper.pdf) · [Original display report](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/resolve/c43535fc61499da090ef65c9308b5ed3a9eba37d/snapshots/2026-11-30-all/seed-42-report/paper.pdf) · [Download the data](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/c43535fc61499da090ef65c9308b5ed3a9eba37d/snapshots/2026-11-30-all)

<!-- results-all:end -->

#### Earlier projection study

[Projection paper](reports/experiments/2026-11-30-all/seed-42/paper.pdf) · [Results and controls](reports/experiments/2026-11-30-all/seed-42/summary.md) · [Projection poster](reports/experiments/2026-11-30-all/seed-42/poster.pdf) · [Projection image](reports/experiments/2026-11-30-all/seed-42/social.png) · [Live browser checks](results/2026-11-30-all/public-display-browser-verification.json)

[![Earlier conference poster about the full-catalog projection study](reports/experiments/2026-11-30-all/seed-42/poster.png)](reports/experiments/2026-11-30-all/seed-42/poster.pdf)

[![Full-catalog paper map and display-seed comparison of UMAP, PCA and shuffled positions](reports/experiments/2026-11-30-all/seed-42/social.png)](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/)

Download the verified embedding matrices and the paper IDs for their rows from one index. [Hugging Face embedding downloads](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/blob/main/EMBEDDINGS.md)

### More than 10 likes

[![Paper Atlas map of papers with more than 10 likes. Dot area shows likes and color shows topic. Search filters appear above the map and the topic index is on the right.](docs/images/paper-atlas-over-10.png)](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/)

Explore all alphaXiv papers with **more than 10 likes**. Each dot’s area is proportional to the paper’s likes at collection time. Its color shows the topic assigned by a separate ten-dimensional clustering. Search by title, author or ID, inspect the ten closest papers in the original embeddings, or switch between UMAP, PCA and shuffled positions. [Open the atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/) · [Paper](reports/over-10/paper.pdf) · [Dataset and embeddings](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/atlas-2026-11-26-over-10) · [Preregistration](reports/over-10/preregistration.md) · [Run matrix](reports/over-10/planned-runs.md)

<!-- results-over-10:start -->

The 2026-11-26 snapshot contains **100,942 distinct paper groups** above 10 likes and **725 named clusters**. The two final reconstructions agreed on membership. Of 101,003 entries above the threshold, 61 were marked as external posts. The public map shows all 42,441 unassigned papers in gray.

Across 10 seeds, UMAP retained **8.99%** of the original ten nearest neighbors, compared with **0.207%** under PCA. The gain was 8.78 percentage points (95% seed interval 8.70 to 8.86). Even with UMAP, 91.01% of those neighbors fell outside a paper’s ten closest screen points. Select a paper to recover its original-space recommendations. Shuffling the paper-to-position assignment retained 0.00983% across the same seeds.

Of these papers, **64,662** had 11–20 likes. The two dated editions share 36,276 paper groups. 64,666 groups appear only in the expanded edition and 0 appear only in the earlier one. [Group comparison](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-10/comparison.json) 4 of the new groups had more than 20 likes when this edition was collected. The snapshots alone cannot distinguish changes in votes from changes in feed coverage.

OpenAI usage receipts priced at standard rates total **USD 2.3227** for this edition. The ledger reserved USD 8.7512 against the USD 50.00 ceiling. Attempts without a usage receipt: 0. [Credit ledger](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-10/budget.json)

![Map and largest topics](reports/over-10/figures/atlas.png)

| Display / assignments (seed 42) | Recall at 10 | Clusters | Unassigned | Tagged within-cluster pairs sharing a subject |
|---|---:|---:|---:|---:|
| UMAP / primary | 8.96% | 725 | 42.04% | 76.13% |
| PCA / primary | 0.207% | 725 | 42.04% | 76.13% |
| Shuffled positions / primary | 0.0101% | 725 | 42.04% | 76.13% |
| PCA / PCA-clustering ablation | 0.207% | 49 | 89.16% | 17.99% |

[All seed results and cluster examples](reports/over-10/summary.md) · [Comparison figures](reports/over-10/figures/comparisons.png) · [Seed sensitivity](reports/over-10/figures/metrics.png)

<!-- results-over-10:end -->

### More than 20 likes

Explore all subjects in the **more than 20 likes** edition. Search by title, author or ID, then select a paper to see its ten closest neighbors in the original embedding space. The edition has a USD 50 API credit ceiling. [Interactive atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-20/) · [Paper](reports/over-20/paper.pdf) · [Registered protocol](reports/over-20/preregistration.md) · [Collection amendment](reports/over-20/collection-amendment.md) · [Run matrix](reports/over-20/planned-runs.md)

<!-- results-over-20:start -->

The 2026-11-26 snapshot contains **36,276 distinct paper groups** above 20 likes and **313 named clusters**. The two final reconstructions agreed on membership. Of 36,329 entries above the threshold, 53 were marked as external posts. The public map shows all 13,787 unassigned papers in gray.

Across 10 seeds, UMAP retained **12.81%** of the original ten nearest neighbors, compared with **0.492%** under PCA. The gain was 12.32 percentage points (95% seed interval 12.27 to 12.37). Even with UMAP, 87.19% of those neighbors fell outside a paper’s ten closest screen points. Select a paper to recover its original-space recommendations. Shuffling the paper-to-position assignment retained 0.0288% across the same seeds.

Of these papers, **26,136** had 21–50 likes. The two dated editions share 10,140 paper groups. 26,136 groups appear only in the expanded edition and 0 appear only in the earlier one. [Group comparison](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-20/comparison.json)

OpenAI usage receipts priced at standard rates total **USD 0.9687** for this edition. The ledger reserved USD 14.4372 against the USD 50.00 ceiling. Attempts without a usage receipt: 0. [Credit ledger](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-20/budget.json)

![Map and largest topics](reports/over-20/figures/atlas.png)

| Display / assignments (seed 42) | Recall at 10 | Clusters | Unassigned | Tagged within-cluster pairs sharing a subject |
|---|---:|---:|---:|---:|
| UMAP / primary | 12.87% | 313 | 38.01% | 79.95% |
| PCA / primary | 0.492% | 313 | 38.01% | 79.95% |
| Shuffled positions / primary | 0.0303% | 313 | 38.01% | 79.95% |
| PCA / PCA-clustering ablation | 0.492% | 21 | 86.65% | 37.19% |

[All seed results and cluster examples](reports/over-20/summary.md) · [Comparison figures](reports/over-20/figures/comparisons.png) · [Seed sensitivity](reports/over-20/figures/metrics.png)

<!-- results-over-20:end -->

### More than 50 likes

Explore the independently fitted editions for **more than 50** and **more than 100** public likes. Both use the same search, clustering and evaluation methods. [Over 50 map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-50/) · [Over 100 map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-100/)

[Expanded research paper](reports/over-50/paper.pdf) · [Expanded dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/atlas-2026-11-26-over-50) · [Preregistration](reports/over-50/preregistration.md) · [Run matrix](reports/over-50/planned-runs.md)

<!-- results-over-50:start -->

The 2026-11-26 snapshot contains **10,140 distinct paper groups** above 50 likes and **115 named clusters**. The two final reconstructions agreed on membership. Of 10,181 entries above the threshold, 41 were marked as external posts. The public map shows all 3,262 unassigned papers in gray.

Across 10 seeds, UMAP retained **18.69%** of the original ten nearest neighbors, compared with **1.42%** under PCA. The gain was 17.28 percentage points (95% seed interval 17.23 to 17.33). Even with UMAP, 81.31% of those neighbors fell outside a paper’s ten closest screen points. Select a paper to recover its original-space recommendations.

Of these papers, **6,437** had 51–100 likes. The two dated editions share 3,703 paper groups. 6,437 groups appear only in the expanded edition and 0 appear only in the earlier one. [Group comparison](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/results/2026-11-26-over-50/comparison.json)

![Map and largest topics](reports/over-50/figures/atlas.png)

| Display / assignments (seed 42) | Recall at 10 | Clusters | Unassigned | Tagged within-cluster pairs sharing a subject |
|---|---:|---:|---:|---:|
| UMAP / primary | 18.74% | 115 | 32.17% | 80.13% |
| PCA / primary | 1.42% | 115 | 32.17% | 80.13% |
| Shuffled positions / primary | 0.107% | 115 | 32.17% | 80.13% |
| PCA / PCA-clustering ablation | 1.42% | 17 | 82.79% | 43.02% |

[All seed results and cluster examples](reports/over-50/summary.md) · [Comparison figures](reports/over-50/figures/comparisons.png) · [Seed sensitivity](reports/over-50/figures/metrics.png)

<!-- results-over-50:end -->

### More than 100 likes (original edition)

Every point is a paper. Similar titles and abstracts place papers close together, and selecting a paper reveals its nearest neighbors in the full embedding space. The project includes every subject exposed by the all-time paper feed.

The collection uses the public vote count and verifies the boundary in two independent passes. OpenAI embeds the texts, UMAP constructs the display, HDBSCAN groups papers in a separate ten-dimensional representation, and GPT-6 Luna names each group from representative papers. The research question is how often a paper's ten closest semantic neighbors remain close in two dimensions. [alphaXiv API](https://api-dev.alphaxiv.org/api.json) · [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings) · [UMAP clustering](https://umap-learn.readthedocs.io/en/latest/clustering.html)

**[Open the interactive atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-100/) · [Dataset and frozen vectors](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas) · [Research paper](reports/over-100/paper.pdf)**

<!-- results:start -->

The 2026-11-26 snapshot contains **3,703 distinct paper groups** above 100 likes and **56 named clusters**. The two final reconstructions agreed on membership. Of 3,723 entries above the threshold, 20 were marked as external posts. The public map shows all 1,242 unassigned papers in gray.

Across 10 seeds, UMAP retained **26.34%** of the original ten nearest neighbors, compared with **2.86%** under PCA. The gain was 23.49 percentage points (95% seed interval 23.36 to 23.61). Even with UMAP, 73.66% of those neighbors fell outside a paper’s ten closest screen points. Select a paper to recover its original-space recommendations.

![Map and largest topics](reports/figures/atlas.png)

| Display / assignments (seed 42) | Recall at 10 | Clusters | Unassigned | Tagged within-cluster pairs sharing a subject |
|---|---:|---:|---:|---:|
| UMAP / primary | 26.29% | 56 | 33.54% | 70.36% |
| PCA / primary | 2.86% | 56 | 33.54% | 70.36% |
| Shuffled positions / primary | 0.243% | 56 | 33.54% | 70.36% |
| PCA / PCA-clustering ablation | 2.86% | 10 | 75.21% | 68.66% |

[All seed results and cluster examples](reports/over-100/summary.md) · [Comparison figures](reports/figures/comparisons.png) · [Seed sensitivity](reports/figures/metrics.png)

<!-- results:end -->

### Where UMAP did better or worse

- **Against PCA (baseline).** UMAP had higher average recall across papers at every measured seed in every edition. [Individual examples](#concrete-examples-inputs-outputs-and-reference-neighbors) include ties.
- **Against shuffled positions (control).** Both layouts retained more neighbors on average than the shuffled control at each measured seed.
- **Against the embedding-space reference.** Most neighbor links were missing from the UMAP layouts, which is why the explorer lists each paper’s original neighbors.
- **Across editions.** Retention fell as the maps grew. The registered editions differ in population, coordinate system and sometimes epoch budget. The [paired analysis](reports/posthoc/2026-12-31-seed-pairs.md) checks the pattern within nested subsets at a fixed budget. It cannot apportion the trend across editions to size, composition and training time.
- **Against t-SNE (post hoc).** Mean retention was higher for t-SNE at each tested seed in the three smaller editions. We did not test global geometry, which can depend on [initialization](https://doi.org/10.1038/s41587-020-00809-z), or reader preferences.
- **Topics at matched cluster counts (post hoc).** At every restart in all four threshold editions, k-means grouped papers with common subjects more often in 10D UMAP space than in PCA space. The gap was smaller in the three larger editions than in the HDBSCAN comparison. The algorithm, coverage and mix of within-group pairs changed together.
- **Topics against the PCA clustering ablation.** In the full catalog the ablation assigned more papers to fewer groups. Its shared-subject fraction was slightly above the [shuffled-tag control](results/2026-11-30-all/display-seed.json). A single shuffle cannot establish equivalence to chance.

### Post-hoc audit analyses (exploratory)

An independent audit on 18–19 December 2026 checked the registered results and added four CPU-only analyses that the registered design lacked: a stronger neighbor-graph baseline (t-SNE), topic agreement at equal numbers of topics, corpus size within one population, and a chance-rescaled score. The tables and figure below are generated from `posthoc-*.json` by `uv run atlas readme`. [Audit review](reports/reviews/2026-12-18-independent-audit.md) · [Standardized methods review](reports/standardized-methods-review.md)

<!-- posthoc:start -->

**Exploratory, added after the registered results were public.** An independent audit published the [post-hoc plan](reports/posthoc/2026-12-18-audit-analyses.md), its code and tests before running these CPU-only analyses. They change no registered decision. Q_NX(10) is recall@10. Its expectation under exchangeable random ranks is 10/(N−1). R_NX(10) rescales Q_NX so that its chance expectation is 0 and perfect retention scores 1 ([Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)).

| Edition | Papers | Chance Q_NX | UMAP R_NX | PCA R_NX | t-SNE R_NX | t-SNE − UMAP Q_NX, nominal Welch 95% | UMAP > PCA (sign test) | Shuffled hits vs expected | Recomputed |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| All papers | 3,502,876 | 0.000285% | 0.02317 | 0.0001578 | — | — | 1 seed | 80 vs 100.0 | — |
| More than 10 likes | 100,942 | 0.00991% | 0.0898 | 0.001976 | — | — | 10/10 (p = 0.002) | 992 vs 1,000.0 | matches |
| More than 20 likes | 36,276 | 0.0276% | 0.1279 | 0.004649 | 0.3671 | +23.92 pp (+23.85 to +23.98) | 10/10 (p = 0.002) | 1,045 vs 1,000.0 | matches |
| More than 50 likes | 10,140 | 0.0986% | 0.1861 | 0.01318 | 0.393 | +20.67 pp (+20.59 to +20.74) | 10/10 (p = 0.002) | 985 vs 1,000.1 | matches |
| More than 100 likes | 3,703 | 0.27% | 0.2615 | 0.02597 | 0.4123 | +15.04 pp (+14.88 to +15.20) | 10/10 (p = 0.002) | 1,001 vs 1,000.3 | matches |

A match in the last column means seed-42 recall from brute-force search and the registered interval from SciPy agree with the saved values.

The [binomial test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html) used for shuffled hits in the original files assumes independent trials. Each list draws neighbors without replacement and all queries share a permutation within a seed. We withdraw those p-values. The [sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm) counts wins among untied seed pairs and assumes independent fair signs under the null. These exploratory comparisons have no adjustment for multiple testing. The t-SNE and UMAP runs reuse seed numbers. Their nominal Welch intervals assume independence, which is unverified.

**Topics at matched granularity.** [k-means](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) assigns every paper to one of k groups, where k equals the primary topic count. We fit it separately on the display seed’s 10D UMAP coordinates and on ten principal components. We average across runs in each space. Equal counts and coverage still allow different cluster sizes and different pairs.

| Edition | k | Shared subject, k-means on 10D UMAP | k-means on 10 PCs | Shuffled tags (10D UMAP fits) | UMAP higher | Registered: primary HDBSCAN vs ablation (topics) |
|---|---:|---:|---:|---:|---|---|
| More than 10 likes | 725 | 76.30% | 67.57% | 27.33% | 3/3 (supported) | 76.13% (725) vs 17.99% (49) |
| More than 20 likes | 313 | 77.25% | 71.38% | 36.79% | 3/3 (supported) | 79.95% (313) vs 37.19% (21) |
| More than 50 likes | 115 | 78.26% | 74.96% | 44.09% | 3/3 (supported) | 80.13% (115) vs 43.02% (17) |
| More than 100 likes | 56 | 78.44% | 75.82% | 47.77% | 3/3 (supported) | 70.36% (56) vs 68.66% (10) |

**Corpus size within one population.** Nested random subsets of the 36,276-paper edition, each with its own exact neighbor graph and a fixed 200 UMAP epochs, seeds 42–44.

| Papers | Mean Q_NX(10) | Mean R_NX(10) | Chance |
|---:|---:|---:|---:|
| 3,703 | 23.70% | 0.2349 | 0.27% |
| 10,140 | 18.46% | 0.1838 | 0.0986% |
| 36,276 | 12.74% | 0.1271 | 0.0276% |

Differences are in Q_NX percentage points. The historical nominal 95% [Welch intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) assume independent groups. Subsets nest within seed and the comparisons reuse seeds. Treat the bounds as descriptive only. Each condition used three seeds.

- Smaller minus larger subset: 3,703 → 10,140 papers: +5.23 pp (+3.75 to +6.72); 10,140 → 36,276 papers: +5.73 pp (+5.44 to +6.01).
- Epoch budget: the More than 100 likes edition kept 24.46% at 200 epochs against 26.37% at its registered 500 epochs, a difference of -1.91 pp (-2.25 to -1.58).
- Population at equal size and epochs: the More than 100 likes edition minus a random 3,703-paper subset of this edition, +0.76 pp (-0.77 to +2.28). The earlier edition used a single-precision UMAP graph and the subset used double-precision ranking. This comparison therefore also changes the graph calculation. [Graph code](src/atlas/geometry.py) · [Subset code](src/atlas/posthoc.py)

**Paired differences (post hoc, 31 December).** Each column follows one draw through the nested subsets or the same seed through two epoch budgets. The last row compares two populations, so the common seed only indexes runs. These are observed differences in percentage points. Three draws cannot establish equivalence or isolate a cause. [Plan](reports/posthoc/2026-12-31-seed-pairs.md)

| Comparison | Seed 42 | Seed 43 | Seed 44 | Mean |
|---|---:|---:|---:|---:|
| 3,703 minus 10,140 papers | +4.70 | +5.69 | +5.32 | +5.23 |
| 10,140 minus 36,276 papers | +5.57 | +5.73 | +5.87 | +5.73 |
| 200 minus 500 epochs | -1.86 | -2.18 | -1.70 | -1.91 |
| Over 100 likes minus equal-size subset | +1.41 | +0.11 | +0.75 | +0.76 |

**Topic names.** The prompt requested two to seven words. The [threshold validator](src/atlas/inference.py) and [full-catalog validator](src/atlas/batch_label_evidence.py) check evidence IDs and limit names to 100 characters. The check below counts words by splitting on whitespace and compares trimmed names in lowercase within each edition. The counts refer to the original projection clusters, separate from the multiscale hierarchy. All papers: 267 of 16,711 outside 2–7 words, 107 sharing a name; More than 10 likes: 7 of 725 outside 2–7 words, 0 sharing a name; More than 20 likes: 8 of 313 outside 2–7 words, 0 sharing a name; More than 50 likes: 1 of 115 outside 2–7 words, 0 sharing a name; More than 100 likes: 2 of 56 outside 2–7 words, 2 sharing a name.

![Neighbor retention by edition and within one population](reports/figures/editions.png)

Bars show two-sided 95% Student intervals across seeds where repeated runs exist. The full catalog has one seed and PCA is deterministic. The right panel offsets points horizontally by 6% in each direction to show overlapping measurements. Read sample sizes from the ticks.

**Source files for the exploratory comparisons**

- **All papers** [Scores](results/2026-11-30-all/posthoc-stats.json)
- **More than 10 likes** [Scores](results/2026-11-26-over-10/posthoc-stats.json) · [k-means](results/2026-11-26-over-10/posthoc-clusters.json)
- **More than 20 likes** [Scores](results/2026-11-26-over-20/posthoc-stats.json) · [t-SNE](results/2026-11-26-over-20/posthoc-tsne.json) · [k-means](results/2026-11-26-over-20/posthoc-clusters.json) · [Subsets and epochs](results/2026-11-26-over-20/posthoc-subsample.json) · [Paired differences](results/2026-11-26-over-20/posthoc-seed-pairs.json)
- **More than 50 likes** [Scores](results/2026-11-26-over-50/posthoc-stats.json) · [t-SNE](results/2026-11-26-over-50/posthoc-tsne.json) · [k-means](results/2026-11-26-over-50/posthoc-clusters.json)
- **More than 100 likes** [Scores](results/2026-11-26/posthoc-stats.json) · [t-SNE](results/2026-11-26/posthoc-tsne.json) · [k-means](results/2026-11-26/posthoc-clusters.json)

<!-- posthoc:end -->

## Methodology

**Multiscale clustering (exploratory).** The [hierarchy pipeline](docs/hierarchy.md) uses the original cosine neighbor graph. It retains positive similarities and uses the larger value when an edge appears in both directions. [ParHAC](https://github.com/google/graph-mining/tree/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c) merges clusters using approximate average linkage. Missing edges contribute zero, so a sparse graph can miss relationships. The [method review](reports/posthoc/2026-12-27-hierarchy-methods.md) describes the approximation and [pilot](reports/posthoc/2026-12-27-hierarchy.md) for choosing the automatic zoom limit.

**Data.** The unit is one alphaXiv paper group. Each edition compares two passes through a moving feed with different page sizes. External posts are excluded. The threshold editions use all-time likes (`public_total_votes` above the cutoff). Supplementary queries and rank certificates account for tied scores in the [over-10](reports/over-10/collection-amendment.md) and [over-20](reports/over-20/collection-amendment.md) editions.

The full catalog covers all like counts. It checks [adjacent entries on chronological pages](reports/all/collection-amendment.md). The [raw group lists differed](results/2026-11-30-all/raw-group-discrepancy.json). They agreed after alphaXiv's [version records](results/2026-11-30-all/group-identity-evidence.json) linked a disputed bioRxiv entry to an arXiv group already present in both passes. This establishes agreement for the [recorded window](results/2026-11-30-all/manifest.json) under the [identity rule](reports/all/group-identity-amendment.md). Different groups can still contain the same text.

**Models.** The text encoders and naming models use pretrained weights. The project fits projections, clusters and [search codebooks](docs/semantic-indexes.md) to the corpus. Embeddings come from OpenAI `text-embedding-3-large` on title and abstract, with a title-only fallback flagged in the manifest. The original HDBSCAN topic names come from GPT-6 Luna, called after cluster membership is fixed, with structured JSON output. The cited evidence IDs must belong to the topic. Prompts, responses and usage receipts are logged with timestamps. Spending runs under fixed credit ceilings with per-request reservations: USD 50 for the more-than-10 and more-than-20 editions, and USD 65 via the Batch API for the full catalog. [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings) · [Batch-priced full run](reports/all/planned-runs.md)

**Geometry.** Evaluation ranks the ten original neighbors in double precision. The 30-entry UMAP graph includes the paper itself. The three smallest editions used single precision to build that graph. The over-10 edition and full catalog used double precision for the final ranking. [Precision and reproducibility](reports/standardized-methods-review.md) UMAP runs with 30 neighbors and cosine distance, minimum distance 0.1 in 2D and 0 in 10D, and seed 42 as the display realization. The number of optimization epochs is umap-learn's default: 500 for the more-than-100-likes edition, which has at most 10,000 papers, and 200 for every larger edition. HDBSCAN runs on the 10D coordinates with minimum cluster size 20, minimum samples 5 and excess-of-mass selection. [Numerical protocol](reports/all/numerical-protocol.md) · [`geometry.py`](src/atlas/geometry.py)

**Evaluation and statistics.** The primary metric is recall@10 for UMAP versus PCA, paired by seed over seeds 42–51 with a two-sided 95% Student t interval. The secondary checks are the shuffled-position control, cluster count, unassigned share, adjusted Rand agreement with seed 42, shared-subject agreement against tag shuffling, and the 10-PC clustering ablation. The full catalog has published seed 42 only. The nine repeats were deferred before any full-catalog UMAP score existed, so its interval is pending. [Scheduling decision](results/2026-11-30-all/seed-schedule.json)

**Preregistered and exploratory work.** Hypotheses, metrics and falsification rules were published before inference for every edition. Collection amendments, the precision correction and the scheduling change are dated and kept separate. [Preregistration](reports/preregistration.md) · [Precision review](reports/reviews/precision.md) · [Reviews](reports/reviews/)

## Run matrix

| Edition | Population | Seeds | Map layouts | Topics | Ablation | Credit limit | Status |
|---|---|---|---|---|---|---|---|
| [More than 100 likes](reports/planned-runs.md) | All-time likes feed above 100 | 42–51 | UMAP, PCA, shuffled | 10D UMAP → HDBSCAN → Luna | 10-PC → HDBSCAN | None registered | Complete |
| [More than 50 likes](reports/over-50/planned-runs.md) | Above 50 | 42–51 | UMAP, PCA, shuffled | Same | Same | None registered | Complete |
| [More than 20 likes](reports/over-20/planned-runs.md) | Above 20 | 42–51 | UMAP, PCA, shuffled | Same | Same | USD 50 | Complete |
| [More than 10 likes](reports/over-10/planned-runs.md) | Above 10 | 42–51 | UMAP, PCA, shuffled | Same | Same | USD 50 | Complete |
| [All papers](reports/all/planned-runs.md) | Chronological feed, every like count | 42 (43–51 deferred) | UMAP, PCA, shuffled | Same, GPU graph | Same | USD 65 Batch | Display seed published; repeats pending |
| [Multiscale hierarchy (exploratory)](reports/posthoc/2026-12-27-hierarchy.md) | All papers in the frozen full catalog | [Pilot and audit](reports/experiments/2026-11-30-all/hierarchy/summary.md#local-naming-and-held-out-comparisons) | Reuses the map positions | ParHAC and local Qwen3.5 | Extracted terms and shuffled names | Local inference | [Tree and checks published](reports/experiments/2026-11-30-all/hierarchy/summary.md) |
| [Post-hoc audit (exploratory)](reports/posthoc/2026-12-18-audit-analyses.md) | Statistics: all five; t-SNE: over-100, over-50, over-20; topics: the four threshold editions; corpus size: over-20 population | 42–51 (t-SNE); 42–44 (k-means, corpus size) | Adds a t-SNE baseline; subsets of one population at 200 epochs | k-means at the primary topic count on 10D UMAP and 10 PCs | — | None (CPU only, no API) | Complete 19 Dec 2026 ([results](#post-hoc-audit-analyses-exploratory)) |

The five original editions differ in population, census route, credit limit and, for the full catalog, the out-of-core numerical path. The hierarchy reuses the full-catalog data in a separate post hoc analysis. [Full-catalog run status](reports/all/run-status.md)

## What happens when you run it

The [multiscale pipeline](docs/hierarchy.md) starts from the saved graph, fits the tree, checks its first partition, selects a zoom limit, [names and audits the clusters](docs/hierarchy-naming.md), then [exports assignments and merge paths](docs/hierarchy-export.md). It can run separately from the original study below.

1. **Collect** (`collect.py`, `full_catalog.py`). The census reads the feed in two passes, checks the boundary and ties, and freezes `manifest.json` and the paper table.
2. **Embed** (`inference.py`, `batch_*.py`, `budget.py`). Uncached title-and-abstract inputs are priced, reserved against the credit ceiling and embedded. Vectors are checksummed.
3. **Neighbors and layouts** (`geometry.py`, `full_geometry.py`, `pca_baseline.py`). The exact kNN graph gives the ten original neighbors. UMAP runs in 2D and 10D, PCA in 2 and 10 components, and HDBSCAN on both 10D spaces.
4. **Name topics.** Luna reads distinctive terms and examples from each assigned cluster. The [threshold pipeline](src/atlas/inference.py) saves `label-traces.jsonl`. The [full-catalog export](src/atlas/full_archive.py) writes compressed `label-traces.jsonl.gz` and separate usage receipts.
5. **Evaluate.** The [threshold pipeline](src/atlas/geometry.py) saves recall, controls, subject agreement, clustering stability and the paired interval in each edition's [evaluation file](results/2026-11-26-over-10/evaluation.json). The [full-catalog pipeline](src/atlas/full_geometry.py) scores the display seed before naming. Its [saved results](results/2026-11-30-all/display-seed.json) support comparisons at that seed. Stability across seeds and the interval await the deferred runs.
6. **Publish** (`publish.py`, `full_build.py`, `figures.py`, `paper.py`). The build writes the static explorer under `docs/`, the figures, the PDF paper, the per-edition README block, `summary.md` and checksums. It then refreshes the README comparison tables (`readme.py`).

`uv run atlas monitor --port 0` serves a live loopback dashboard of the current stage, its progress and the counters it reports while a run is active. Every invocation writes a timestamped log under `logs/`.

## Install, set up and use

To regenerate the main paper and its figures from the frozen results, run `uv run --frozen atlas build --snapshot 2026-11-30-all --paper-only`. The [offline build guide](docs/reproduce.md#rebuild-the-multiscale-paper) lists the inputs and output paths.

To browse, [open Paper Atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/). To use the tree in your own analysis, follow the [offline download and reconstruction guide](docs/hierarchy-export.md). To serve the checked-in site locally, run `uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs` and open [the homepage](http://127.0.0.1:8000/). The full map streams its pinned public data from Hugging Face.

Run `uv sync --frozen` at the repository root. For a fresh full-feed snapshot, copy `.env.example` to `.env`, set `ALPHAXIV_API_KEY` and `OPENAI_API_KEY`, and run `uv run atlas refresh`. The full edition uses the two-pass census and the registered USD 65 Batch ceiling. The public, credential-free build reads saved results with `uv run atlas build --snapshot <id>`. To repeat a popularity-filtered study, pass `--threshold 10`, `20`, `50` or `100` to refresh. In a second terminal, `uv run atlas monitor --port 0` prints the local dashboard URL. [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [Full-edition instructions](docs/full-catalog.md)

To reproduce the over-10 atlas offline, download its three tagged numerical arrays and run `uv run atlas build --snapshot 2026-11-26-over-10`. This regenerates the website, figures, tables and PDF. Run `uv run pytest` for the regression suite. [Download and rebuild commands](docs/reproduce.md#over-10-likes) · [Hugging Face collection](https://huggingface.co/collections/BurnyCoder/alphaxiv-paper-atlas-6b0813ca579f3a0893eb123a)

| Command | What it does |
|---|---|
| `uv sync --frozen` | Create `.venv` from the lock file; add `--extra cuda` for the GPU graph used by the full catalog |
| `uv run atlas refresh [--threshold N] [--snapshot ID] [--through STAGE] [--max-api-usd X]` | Collect a new snapshot or resume one, stopping after `collect`, `embed`, `main`, `label`, `evaluate` or `build` |
| `uv run atlas refresh --all-papers [--spool-pages] [--estimate-rows N]` | Full-catalog options: select the whole chronological feed explicitly (a new snapshot without `--threshold` already defaults to it), checkpoint new pages on the project disk, or give a starting guess for the search for the last page ([full-catalog guide](docs/full-catalog.md)) |
| `uv run atlas build --snapshot ID` | Rebuild the site, figures, paper and README tables from frozen files without API calls |
| `uv run atlas readme [--results DIR]` | Regenerate only the README comparison tables and neighbor examples |
| `uv run atlas preflight --snapshot ID` | Price every uncached full-catalog input without calling a model |
| `uv run atlas sensitivity defer\|resume --snapshot ID` | Defer or re-enable the nine repeat seeds of a full-catalog snapshot |
| `uv run atlas monitor --port 0` | Serve the local run dashboard |
| `uv run atlas posthoc --snapshot ID --analysis stats\|tsne\|clusters\|subsample` | Run one exploratory, CPU-only audit analysis on a frozen snapshot and write `posthoc-<analysis>.json` ([plan](reports/posthoc/2026-12-18-audit-analyses.md)) |
| `uv run pytest` | Run the regression suite |

**Configuration (`.env`).** `ALPHAXIV_API_KEY` and `OPENAI_API_KEY` are needed only for new collection and inference. `ATLAS_RESULTS` points every `atlas` command at a results folder kept outside the checkout, for example on a data disk. Without it, `./results` is used. Published reports always link to the tracked `results/<snapshot>/` files on GitHub. Requirements: Python 3.12–3.13, [uv](https://docs.astral.sh/uv/), and optionally an NVIDIA GPU with the `cuda` extra. Chrome and FFmpeg are needed only for recording walkthrough videos (`scripts/record_demo.py`).

## Features

- The [multiscale explorer](docs/hierarchy-map.md) supports automatic zoom, named presets, a resolution slider, an exact cluster count and a searchable tree with clickable labels and total likes.
- All five explorers filter by first publication date. Choose **Year → Custom date range…** and enter **From**, **To**, or both. Both endpoints are included. [Explorer guide](docs/full-catalog.md#filter-by-first-publication-date)
- Search by title, author or paper ID, combine subject, topic and like filters, and browse the evidence behind each Luna topic name
- Original-space related papers for any selected paper, independent of map distortion
- Switchable UMAP, PCA and shuffled layouts in the more-than-10-likes edition
- Two-pass census with rank certificates, frozen snapshots and SHA-256 checksums
- Credit-capped OpenAI usage with receipts and a live monitoring dashboard
- Resumable stages and checkpoints that survive restarts, including GPU graph blocks
- Offline regeneration of the projection tables, plots and papers from archived inputs. [Reproduction requirements](docs/reproduce.md) vary by artifact.
- Dataset releases with embeddings and coordinates on Hugging Face

## Technologies

[ParHAC](https://arxiv.org/abs/2206.11654) · [Local Qwen3.5](docs/hierarchy-naming.md) · [OpenAI API](https://developers.openai.com/api/docs) (embeddings, Batch, GPT-6 Luna) · [umap-learn](https://umap-learn.readthedocs.io/) · [scikit-learn](https://scikit-learn.org/) (PCA, HDBSCAN, adjusted Rand) · [hdbscan](https://hdbscan.readthedocs.io/) · [SciPy](https://scipy.org/) (exact KD-tree queries, t interval) · [NumPy](https://numpy.org/) · [CuPy](https://cupy.dev/) (GPU kNN graph) · [PyArrow](https://arrow.apache.org/docs/python/) (Parquet) · [Matplotlib](https://matplotlib.org/) and [ReportLab](https://www.reportlab.com/) (figures, paper) · [httpx](https://www.python-httpx.org/) · [tiktoken](https://github.com/openai/tiktoken) · SQLite · static HTML, JavaScript and Canvas on [GitHub Pages](https://pages.github.com/) · [Hugging Face Hub](https://huggingface.co/docs/hub) · [uv](https://docs.astral.sh/uv/) · [pytest](https://pytest.org/) and [Playwright](https://playwright.dev/python/)

A paper can belong to several arXiv subjects. UMAP, scikit-learn, SciPy and NumPy compute the projections and comparisons. The browser uses static HTML, JavaScript and Canvas. Parquet and NumPy carry the downloadable data.

## Repository layout

| Path | Contents |
|---|---|
| `src/atlas/` | Multiscale clustering (`hierarchy*.py`), census (`collect.py`, `full_catalog.py`), inference and budgets, geometry and evaluation, publication (`publish.py`, `full_*.py`), README tables (`readme.py`), CLI (`cli.py`) |
| `src/atlas/web/`, `src/atlas/full_web/` | Explorer HTML, JavaScript and CSS |
| `scripts/` | Release, verification, profiling and recovery tools for the full catalog |
| `tests/` | Regression tests on synthetic fixtures |
| `docs/` | GitHub Pages sites per edition, plus [reproduction](docs/reproduce.md) and [full-catalog](docs/full-catalog.md) guides |
| `reports/` | Papers, summaries, figures, preregistrations, run matrices, reviews, experiment logs and learnings |
| `results/` | Frozen per-snapshot evidence: manifests, evaluations, ledgers and audits |
| `logs/` | Timestamped local run logs, including every model prompt and response |

## Study records and documentation

[Hierarchy protocol](reports/posthoc/2026-12-27-hierarchy.md) · [Hierarchy methods](reports/posthoc/2026-12-27-hierarchy-methods.md) · [Naming and evaluation](docs/hierarchy-naming.md) · [Deployment checks](reports/reviews/2026-12-28-multiscale-home.md)

[Research plan](reports/plan.md) · [Literature review](reports/literature-review.md) · [State of the art](reports/state-of-the-art-review.md) · [Preregistration](reports/preregistration.md) · [Planned runs and controls](reports/planned-runs.md) · [Progress](reports/progress.md)

[Experiment index](reports/experiments/experiments.md) · [Learnings](reports/experiments/learnings.md) · [Scientific reviews](reports/reviews/) · [Summary](reports/summary.md) · [Reproduce an edition](docs/reproduce.md) · [Full-catalog guide](docs/full-catalog.md) · [Contributor workflow](AGENTS.md)

## Related work and sources

- Murray et al. studied language-model labels for clusters of scientific documents. [Paper](https://arxiv.org/html/2511.02601v1)
- McInnes, Healy and Melville, UMAP. [Paper](https://arxiv.org/pdf/1802.03426) · [Clustering guide](https://umap-learn.readthedocs.io/en/latest/clustering.html) · [Precomputed neighbors](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html)
- McInnes, Healy and Astels, HDBSCAN. [Paper](https://joss.theoj.org/papers/10.21105/joss.00205) · [Parameter guide](https://hdbscan.readthedocs.io/en/latest/parameter_selection.html)
- Huang, Wang, Rudin and Browne, neighborhood-preservation benchmark for projections. [Paper](https://www.nature.com/articles/s42003-022-03628-x)
- Grootendorst, BERTopic, an embedding, clustering and c-TF-IDF topic pipeline. [Paper](https://arxiv.org/pdf/2203.05794)
- DataMapPlot's scientific-paper map example. [Docs](https://datamapplot.readthedocs.io/en/latest/selection_and_filtering.html)
- alphaXiv API and OpenAI models. [alphaXiv API](https://api-dev.alphaxiv.org/api.json) · [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings) · [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
- Research practice: Lones, [How to avoid machine learning pitfalls](https://arxiv.org/abs/2108.02497) · [NeurIPS paper checklist](https://neurips.cc/public/guides/PaperChecklist)

## To-do

- [ ] Run the deferred full-catalog seeds 43–51 and report the registered cross-seed interval and cluster stability ([scheduling](docs/full-catalog.md#scheduling-the-seed-sensitivity-runs)).
- [ ] Compare dated snapshots to measure movement across the eligibility boundary.
- [ ] Evaluate label usefulness with blinded human judgments.
- [ ] Test coverage at other popularity thresholds as separately registered studies.
- [ ] Ship PCA and shuffled control layouts in the browsers of the other editions, so their examples can be shown here too.
- [x] Separate the effects of corpus size and UMAP epoch budget on retention with a controlled subsampling experiment (post hoc, [results](#post-hoc-audit-analyses-exploratory)).
- [x] Compare UMAP with a second neighbor-graph projection, t-SNE, and compare topic spaces at equal numbers of topics (post hoc).
- [ ] Preregister the t-SNE comparison and the matched-granularity topic comparison for the next dated snapshot, so they become confirmatory rather than exploratory.
- [ ] Test embedding-space neighbors against a reference from outside the embedding model, such as shared citations or blinded human relatedness judgments.
- [ ] Validate topic names for the requested length and uniqueness, and rename duplicates.
