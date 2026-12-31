# Existing implementations and design choices

The [December comparison](experiments/2026-12-18-posthoc/experiment.md) includes
[openTSNE](https://opentsne.readthedocs.io/en/stable/api/index.html) as an exploratory
nonlinear baseline. It retained more neighbors at the tested thresholds. The
[search comparison](experiments/2026-11-30-all/semantic/summary.md#compression-fidelity)
instead evaluates compression separately for each representation. Neither comparison
identifies an overall best method for exploring scientific papers.

For the full feed, account for IDs on disk in transactions. A completed page and its observations must survive an interruption together. Large public files belong in a versioned dataset because GitHub Pages limits the size of a published site to 1 GB. A full-catalog explorer should retrieve the visible region and the selected papers on demand. [SQLite transactions](https://www.sqlite.org/lang_transaction.html) · [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) · [Hugging Face dataset uploads](https://huggingface.co/docs/huggingface_hub/guides/upload)

| Component | Existing work | Choice for this atlas |
|---|---|---|
| Scientific document embeddings | [SPECTER2](https://github.com/allenai/SPECTER2) learns representations from titles, abstracts and citation supervision. | Use the requested hosted [OpenAI text embedding](https://developers.openai.com/api/docs/guides/embeddings). We make no benchmark claim about the two encoders. |
| Topic discovery | [BERTopic](https://arxiv.org/pdf/2203.05794) uses modular embeddings, dimensionality reduction, density clustering and class-based term weighting. | Use the UMAP and HDBSCAN libraries directly. Select distinctive phrases with a transparent cluster-level TF–IDF calculation. |
| Naming | [Murray et al.](https://arxiv.org/html/2511.02601v1) investigate generative labels grounded in cluster characteristics. | Give [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) characteristic phrases and representative papers. Store the prompt and the IDs supporting the returned name. |
| Interactive maps | DataMapPlot's [ArXiv ML gallery examples](https://datamapplot.readthedocs.io/en/latest/auto_examples/index.html) map scientific papers, and its [selection and filtering example](https://datamapplot.readthedocs.io/en/latest/selection_and_filtering.html) (CORD-19 papers) combines point selection with filtering. | Build a static, searchable map with coordinated filters, a keyboard-operable paper list and exact original-space neighbors. |
| Projection fidelity | [Huang et al. 2022](https://doi.org/10.1038/s42003-022-03628-x) and [Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x) measure local kNN preservation, which is Q_NX(K) of [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017); t-SNE is usually at least as good as UMAP on it. | Compare UMAP with PCA and shuffled coordinates, using exactly the same collection and reference neighbors. A post-hoc audit adds a t-SNE baseline and the chance-rescaled R_NX ([standardized methods review](standardized-methods-review.md)). |

The contribution is a dated, auditable atlas of alphaXiv's highly liked papers with inspectable supporting examples, downloadable vectors and a quantified fidelity comparison. We use established algorithms and make no claim of algorithmic novelty.

The over-10 extension supplies the same ordered cosine graph to both UMAP fits through `precomputed_knn`. The graph puts the paper itself first. Its next ten entries give the source-space retrieval target. An independent CPU calculation ranks every other paper, including all candidates tied at the tenth position. This makes the benchmark and map graph traceable to the frozen vectors as the corpus grows. [UMAP precomputed neighbors](https://umap-learn.readthedocs.io/en/latest/precomputed_k-nn.html) · [Self-first rule in the UMAP docstring](https://github.com/lmcinnes/umap/blob/master/umap/umap_.py) · [Over-10 preregistration](over-10/preregistration.md)

The expanded census uses exact Euclidean tree queries for two-dimensional recall, with exhaustive stable ordering when distances tie at the inclusion boundary. The original-space calculation still evaluates every cosine similarity. These changes accelerate evaluation while preserving the original metric. [SciPy cKDTree query](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.query.html) · [CuPy matrix multiplication](https://docs.cupy.dev/en/stable/reference/generated/cupy.matmul.html)

The complete feed requires a larger retrieval and distribution pipeline. Exhaustive normalized inner-product search is an established cosine baseline. The full edition keeps the registered binary64 ranking and group-ID tie break by using a conservative bound on a tiled GPU screening calculation. The corpus-wide audit independently checks selected queries on the CPU. For browser search, a contentless FTS5 table with an instance vocabulary yields one posting per term and document. Distributing these postings by prefix lets visitors search titles, authors and identifiers without downloading all abstracts. [Faiss exact index definitions](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes) · [Numerical protocol](all/numerical-protocol.md) · [SQLite FTS5 vocabulary](https://www.sqlite.org/fts5.html#the_fts5vocab_virtual_table_module) · [Hub storage recommendations](https://huggingface.co/docs/hub/storage-limits)

## Parallel hierarchical clustering · 29 December 2026

[Dhulipala et al.](https://proceedings.neurips.cc/paper_files/paper/2022/file/909de96145d97514b143dfde03e6cd2b-Paper-Conference.pdf) describe ParHAC, a parallel approximation to graph average linkage. Their point-set experiments use a sparse neighbor graph. The [implementation used here](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/hac/parhac.h#L54-L71) states a merge approximation factor of (1 + ε)². This describes a merge on the supplied graph. It gives no guarantee that a cut recovers a dense-cosine partition or a human taxonomy. The [Atlas contribution](posthoc/2026-12-27-hierarchy-methods.md) is a reusable hierarchy and an evaluation of its resolution and names on a frozen catalog.

## From the map to a static tree · 29 December 2026

The interactive [map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) lets a reader change the cut through the tree. A [radial tree](https://d3js.org/d3-shape/link) can show the same parent links without relying on motion or zoom. The [NIH poster guide](https://www.training.nih.gov/creating-a-scientific-poster/) recommends simple titles, direct labeling and small tables. The poster pairs the tree with an observed split and the comparison populations. The share image leaves the detailed evidence to the linked paper.

The [ggtree manual](https://bioconductor.org/packages/release/bioc/manuals/ggtree/man/ggtree.pdf) describes placing text beside groups in circular layouts. Paper Atlas uses horizontal names with short lines to the groups. This leaves space for long labels without changing the branch angles in the [original diagram](https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/13d85b65a9efb76562d8b3954e5a991cd20fa042/reports/social.png).

## Keeping a cluster in view · 29 December 2026

[OrbitControls](https://threejs.org/docs/pages/OrbitControls.html) separates panning, rotating and zooming. The existing [orthographic viewer](../src/atlas/full_web/orbit.js) already pans along the camera's right and up axes. It can center a branch at the reader's chosen angle using the same projected paper positions as the [map](../src/atlas/full_web/plot.js).

[MapLibre's symbol sort key](https://maplibre.org/maplibre-style-spec/layers/#symbol-sort-key) gives priority to selected labels when space is limited. The [map labels](../src/atlas/full_web/map-labels.js) can reserve space for the previous branch first. Its name must remain available even if the regular sample misses a small cluster.

The [cluster list](../src/atlas/full_web/cluster-tree.js) already uses [disclosure buttons](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/) and a path to each node's ancestors. The same path can expose a hidden cluster when its filter is removed. Reserve [aria-current](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Attributes/aria-current) for the branch that currently limits the papers.

## Selecting nearby papers · 29 December 2026

[deck.gl layers](https://deck.gl/docs/api-reference/core/layer) expose appearance and picking as separate options. A lighter point can still receive input. The [atlas renderer](../src/atlas/full_web/plot.js) can retain its existing point buffers and prioritize selected papers in drawing and picking using [WebGL depth testing](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/depthFunc). The Canvas fallback must offer the same interaction.

## Highlighting across resolutions · 29 December 2026

In [depth-first order](https://usaco.guide/gold/tree-euler), every subtree spans a contiguous interval. While only the automatic hierarchy is loaded, all papers in one boundary node can share a position. The detailed tree supplies the individual leaves for finer previews. The renderer can keep these positions on the GPU and send just the two [interval endpoints](https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/uniform) when the pointer changes rows. This preserves the existing projection and selection buffers.

## Map hover and tree navigation · 29 December 2026

The [ARIA tree view guidance](https://www.w3.org/WAI/ARIA/apg/patterns/treeview/) distinguishes focus from selection. Keep the pointer preview temporary and separate from navigation. Test dismissal with Escape following the [WCAG guidance on hover content](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html), including during tree search.
