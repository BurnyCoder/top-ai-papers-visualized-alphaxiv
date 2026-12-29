# Standardized methods review

This review compares each measurement and algorithm in the atlas with its standard definition, and names the source used for the check. It was written during the independent audit of 18 December 2026. The sources were reread on 19 December 2026. Where a full text could not be read, the row says so.

## Neighborhood preservation

**Plain terms.** Pick a paper and find the ten papers whose embeddings are closest to it. Then look at the flat map and count how many of those ten are also among its ten nearest dots. Averaged over all papers, that fraction is the score the atlas calls recall@10.

**Standard name.** The atlas's recall@10 is the quality measure Q_NX(K) of Lee and Verleysen at K = 10. Q_NX(K) is the average overlap between each point's K nearest neighbors in the original space and in the embedding, divided by K. It is the normalized sum of the upper-left K×K block of the co-ranking matrix ([Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017); the formula appears as Eq. 4 in [Lee & Verleysen 2010](https://doi.org/10.1016/j.patrec.2010.04.013) and as Eqs. 41–42 in [Lee et al. 2013](https://doi.org/10.1016/j.neucom.2012.12.036)). [Venna et al. 2010](https://www.jmlr.org/papers/v11/venna10a.html) treat visualization as information retrieval. When the retrieved and relevant sets both have ten points, their precision and recall per point are equal, and the mean over points is exactly Q_NX(10). The same statistic is the "kNN preservation" of [Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x), at k = 10. [Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x) use the same statistic at k = 5.

**Chance level.** A random layout keeps K/(N−1) of the neighbors on average ([Lee & Verleysen 2010](https://doi.org/10.1016/j.patrec.2010.04.013)). Editions of different size have different chance levels, so raw Q_NX values are not on one scale. The rescaled R_NX(K) = ((N−1)·Q_NX(K) − K)/(N−1−K) is 0 for a random layout and 1 for a perfect one ([Lee et al. 2013, Eq. 44](https://doi.org/10.1016/j.neucom.2012.12.036); also [Lee, Peluffo-Ordóñez & Verleysen 2014](https://www.esann.org/sites/default/files/proceedings/legacy/es2014-64.pdf)). [Lee, Peluffo-Ordóñez & Verleysen 2015](https://doi.org/10.1016/j.neucom.2014.12.095) is also commonly cited for R_NX; its full text was not read for this review.

**Code check.** `geometry.recall_at_ten` and `full_recall` compute Q_NX(10). They break distance ties by the stable group-ID order. The shuffled-coordinate control reproduces the analytic chance level in every threshold edition. The post-hoc `stats` analysis recomputes seed-42 Q_NX(10) with scikit-learn's brute-force `NearestNeighbors`. That is a second, independent implementation. [Post-hoc plan](posthoc/2026-12-18-audit-analyses.md) · [Code](../src/atlas/posthoc.py)

**Reference set.** The reference neighbors are the exact cosine neighbors of the `text-embedding-3-large` vectors. They define relatedness inside one embedding model and are not an external ground truth. OpenAI returns unit-length embeddings and recommends cosine similarity ([embeddings guide](https://developers.openai.com/api/docs/guides/embeddings)).

## Projection and baselines

| Method | Standard source | How the atlas uses it | Check |
|---|---|---|---|
| UMAP | [McInnes, Healy & Melville 2018](https://arxiv.org/abs/1802.03426); [umap-learn source](https://github.com/lmcinnes/umap/blob/master/umap/umap_.py) | Cosine metric. The precomputed 30-entry kNN graph is passed through `precomputed_knn` with each point first. min_dist is 0.1 in 2D and 0 in 10D. | The UMAP class docstring requires each item to be its own first neighbor. That docstring, not the [precomputed k-NN tutorial](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html), states the rule. Epochs default to 500 at 10,000 rows or fewer and 200 above that (`simplicial_set_embedding`), so the over-100 edition ran 500 epochs and the larger editions 200. |
| PCA (baseline) | scikit-learn PCA; for the full catalog, the covariance-eigendecomposition route | First two principal components of the same vectors | Deterministic, so the per-seed differences vary only through UMAP. |
| Shuffled coordinates (control) | A permutation control | UMAP's coordinates reassigned to other papers | Matches K/(N−1). |
| t-SNE (post hoc) | [openTSNE](https://doi.org/10.18637/jss.v109.i03) ([API](https://opentsne.readthedocs.io/en/stable/api/index.html)); recommended settings in [Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x) | Perplexity 30, PCA initialization, cosine metric, the library's other defaults | openTSNE's `learning_rate='auto'` equals n divided by the exaggeration factor. Kobak & Berens recommend max(200, n/12). The two are not the same rule. Both scale with n, which is why the default is kept. |

[Kobak & Linderman 2021](https://doi.org/10.1038/s41587-020-00809-z) show that UMAP's apparent advantage over t-SNE in global structure comes from its initialization. With the same informative initialization, the two methods perform alike. The atlas uses local Q_NX(10), not global structure. Local neighborhood preservation is where t-SNE is usually at least as good as UMAP ([Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x)). For that reason, the post-hoc t-SNE baseline predicts no direction.

**Graph reuse is not leakage.** UMAP receives the 30-entry kNN graph, and the ten reference neighbors are part of it. This is how UMAP works: it builds the graph from the input space it is meant to preserve. PCA sees the same full vectors but builds no neighbor graph. That difference is part of what the comparison measures. The post-hoc t-SNE baseline builds its own neighbor graph from the same vectors, so it is a like-for-like neighbor-graph baseline.

## Clustering and agreement

| Method | Standard source | Atlas setting | Check |
|---|---|---|---|
| HDBSCAN | [McInnes, Healy & Astels 2017](https://doi.org/10.21105/joss.00205); [scikit-learn HDBSCAN](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html) | min_cluster_size 20, min_samples 5 (scikit-learn), EOM selection, on the 10D UMAP space | scikit-learn counts the point itself in `min_samples`; the `hdbscan` library does not. The full-catalog code uses the `hdbscan` library with min_samples 4, which is the same setting. |
| Clustering on a UMAP space | [umap-learn clustering guide](https://umap-learn.readthedocs.io/en/latest/clustering.html) | A separate fit with min_dist 0 | The guide uses min_dist 0. Its other values (30 neighbors, min_samples 10, min_cluster_size 500) are tuned to MNIST and are not general defaults. |
| Adjusted Rand index | [scikit-learn `adjusted_rand_score`](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html) | `ari_all` compares every seed's topics with seed 42's | The unassigned label −1 is treated as one cluster. The reported ARI therefore rewards agreement about which papers are unassigned. |
| Shared-subject agreement | Pairwise agreement of arXiv subject tags within clusters | Over all pairs of tagged papers in the same topic, pooled across topics, the share that have at least one arXiv subject in common. A shuffled-tag control gives the baseline. | Pooling weights a topic by its number of pairs, roughly the square of its size. Finer partitions are purer by construction, so comparing 725 HDBSCAN topics with 49 ablation clusters mixes method and granularity. The post-hoc k-means analysis compares the two spaces at equal k. |
| Matched-granularity k-means (post hoc) | [scikit-learn KMeans](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) | k equal to the HDBSCAN topic count, n_init 10, three restarts | k-means assigns every paper, which removes the noise-coverage difference as well. |

## Topic terms and names

**Topic terms.** The atlas counts 1–2-word phrases per topic, then weights each topic's summed counts with scikit-learn's `TfidfTransformer` (smoothed IDF, ln((1+n)/(1+df))+1, then L2 normalization) ([docs](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfTransformer.html)). This is a cluster-level TF–IDF. It resembles BERTopic's class-based TF–IDF, W = tf·log(1 + A/tf_t), which uses a different IDF ([Grootendorst 2022, §3.3](https://arxiv.org/abs/2203.05794)). The atlas does not use BERTopic's formula.

**Names.** GPT-6 Luna receives the distinctive phrases and seven papers near each topic's centroid. It is asked for a name of two to seven words and must cite two to four of the shown papers. The code validates the cited paper IDs and a 100-character length limit. It does not check the word count or whether names repeat. A comparable published pipeline is [Murray et al. 2025](https://arxiv.org/abs/2511.02601): SPECTER embeddings, UMAP, HDBSCAN, then GPT labels. They also count duplicate and vague labels. The [GPT-6 Luna model page](https://developers.openai.com/api/docs/models/gpt-6-luna) lists the model ID and its Batch support.

## Embeddings

`text-embedding-3-large` returns 3,072-dimensional unit vectors. It accepts at most 8,192 input tokens per input ([embeddings guide](https://developers.openai.com/api/docs/guides/embeddings)). The atlas splits longer texts into pieces of at most 8,000 `cl100k_base` tokens, takes a token-weighted mean of the piece vectors and renormalizes. This follows OpenAI's long-input cookbook recipe ([cookbook](https://developers.openai.com/cookbook/examples/embedding_long_inputs/)). The Batch API completes within 24 hours at a 50% discount and supports `/v1/embeddings` ([Batch guide](https://developers.openai.com/api/docs/guides/batch)).

## Statistics

| Quantity | Standard definition | Atlas | Check |
|---|---|---|---|
| Registered interval | Two-sided one-sample Student t interval of paired per-seed differences | `geometry.evaluate` | Recomputed with `scipy.stats.ttest_1samp().confidence_interval()` in the post-hoc `stats` analysis. Because PCA is deterministic, the interval reflects only UMAP seed variance. It is not a sampling interval over papers. |
| Sign test (post hoc) | Exact binomial test with p = 0.5 | UMAP beats PCA at every seed | `scipy.stats.binomtest` |
| Shuffled control against chance (post hoc) | Exact binomial test of matched neighbor slots | Hits out of N·K·seeds | `scipy.stats.binomtest` |
| Method differences (post hoc) | Welch two-sample t interval | t-SNE − UMAP, corpus-size steps | `scipy.stats.ttest_ind(equal_var=False)` ([docs](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html)) |

[Lones 2024](https://arxiv.org/abs/2108.02497) lists pitfalls that apply here: comparing a method only with weak baselines, treating seed variation as if it were data variation, and confounded comparisons. The post-hoc t-SNE baseline, the matched-granularity analysis and the corpus-size analysis address these three.

## Data source

The alphaXiv OpenAPI specification is served from the development host ([api.json](https://api-dev.alphaxiv.org/api.json)) and names `https://api.alphaxiv.org` as production. The feed's `sort` accepts `Likes`. Each paper record carries `metrics.public_total_votes`. The specification gives this field no description, so treating it as the like count is an inference. The initial check compared it with the number displayed on one paper page ([literature review](literature-review.md#data-provenance)).

## Interactive paper maps

DataMapPlot's [gallery](https://datamapplot.readthedocs.io/en/latest/auto_examples/index.html) includes ArXiv ML and Interactive ArXiv ML maps. Its [selection and filtering page](https://datamapplot.readthedocs.io/en/latest/selection_and_filtering.html) uses CORD-19 COVID-19 papers.

## Interpreting a multiscale paper map · 29 December 2026

The [hierarchy protocol](posthoc/2026-12-27-hierarchy.md) specifies how to distinguish three quantities. Coverage counts papers. Shared-subject agreement pools pairs of tagged papers within groups, so larger groups receive more weight. The [lexical check](../src/atlas/hierarchy_eval.py) uses [word TF–IDF](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html) and resamples complete pairs of groups. It holds text out of naming after membership has been fixed. The [comparison code](../src/atlas/hierarchy_subjects.py) matches represented group counts on the assigned intersection. It leaves the distributions of group sizes free to differ. The new paper keeps these denominators separate from map recall and from the [original projection hypothesis](all/preregistration.md).

## Poster and share formats · 29 December 2026

Use the [NeurIPS 2026 main conference landscape dimensions](https://neurips.cc/Conferences/2026/PosterInstructions) for the print file. This is a size reference, with no claim of acceptance. Preserve [clear space around the QR symbol](https://www.qrcode.com/en/howto/code.html). For the share image, follow the [X single-photo guidance](https://help.x.com/en/using-x/posting-gifs-and-pictures) and specify the image type, dimensions and descriptive alternative text following [Open Graph](https://ogp.me/).

Use the [W3C guidance on complex images](https://www.w3.org/WAI/tutorials/images/complex/) to pair a short description with the names in reading order. Verify that every label matches its node in the saved opening view and that the [rendered text bounds](https://matplotlib.org/stable/api/_as_gen/matplotlib.artist.Artist.get_window_extent.html) clear adjacent names and branches at both output sizes.

## Camera checks when clearing a branch · 29 December 2026

Use the [existing cluster framing rule](../src/atlas/full_web/plot.js) on the matching papers before widening the filter. Test the screen position independently by picking papers with known coordinates. Check that the [translation](https://d3js.org/d3-zoom#zoom_translateTo) leaves the scale unchanged. Include a rotated 3D view, a touch screen, duplicate names, an empty result and a separate check that Back restores the saved camera.

Pair the highlight with the branch name and a text control to clear it, following the [W3C guidance on use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html). Check the rendered points against known members and outsiders after changing resolution. Confirm that a temporary paper preview leaves the highlighted branch intact and that clearing the highlight restores the ordinary colors without moving the map.

For the tree, compare the [row and panel rectangles](https://developer.mozilla.org/en-US/docs/Web/API/Element/getBoundingClientRect) before any test action that could scroll the row into view. Adjust only the list's [scrollTop](https://developer.mozilla.org/en-US/docs/Web/API/Element/scrollTop). Test a collapsed parent, a duplicate name, a restored search page and a map selection outside the search. An incorrect node ID, a clipped row, lost map focus or an unsolicited second scroll fails the check.

## Zoom with surrounding papers · 29 December 2026

Compare the same cluster with **Show other clusters** enabled and disabled using a [native checkbox](https://www.w3.org/WAI/ARIA/apg/patterns/checkbox/). The camera and in-branch totals must agree. Each matching outsider should be drawable and selectable only with the option enabled. A row excluded by a paper filter must remain hidden in both cases. Check panning, an empty branch, an overlapping marker, a second cluster click, Back and clearing the branch. A change in the selected membership or camera caused by the checkbox would fail the comparison.

## Previewing a tree row · 29 December 2026

Compare highlighted paper IDs with the descendants of the hovered node, intersected with the current visibility filter. A sibling with the same label, a parent spanning several colors and a finer branch within a single color distinguish membership from text or color matching. Check actual marker pixels in WebGL and Canvas. A changed zoom, filter, selection, branch history or retained highlight after dismissal fails the navigation check. Include keyboard focus, pointer exit and Escape, following [W3C guidance on hover and focus](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html).

## Tree viewport check · 29 December 2026

Compare the highlighted row and list [bounding rectangles](https://developer.mozilla.org/en-US/docs/Web/API/Element/getBoundingClientRect) before changing only the list's [scroll position](https://developer.mozilla.org/en-US/docs/Web/API/Element/scrollTop). Fail the check if the row is clipped, keyboard focus moves to the row, the page jumps or the camera changes.
