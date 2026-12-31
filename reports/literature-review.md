# Mapping scientific papers by topic

The [independent review](reviews/2026-12-31-independent.md) relates the published results
to [neighborhood preservation](https://doi.org/10.1016/j.patrec.2010.04.013),
[average linkage on graphs](https://arxiv.org/abs/2206.11654) and
[retrieval with fused ranks](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf).
The studies ask different questions. Recovering a model's rankings and matching labels
by words each need an external relevance check before making claims about readers.

The scientific question is whether a two-dimensional view of highly liked papers preserves their semantic neighborhoods. alphaXiv supplies the selection signal. An embedding supplies a separate definition of relatedness. A direct precedent is Murray et al., who embedded scientific titles and abstracts, clustered documents, and compared descriptive language-model labels with labels made from characteristic terms. Their results motivate showing representative papers with each generated name. They do not establish how any particular grouping will perform on this collection. [Murray et al., full paper](https://arxiv.org/html/2511.02601v1)

McInnes, Healy and Melville construct a weighted neighborhood graph and optimize its low-dimensional representation. Local structure can change during projection. The reference implementation's clustering guide specifically describes artificial separations and density distortion. We will therefore calculate paper recommendations from the original vectors, fit clusters in a separate ten-dimensional space, and measure how many neighbors survive in the screen coordinates. [UMAP paper](https://arxiv.org/pdf/1802.03426) · [Clustering guide](https://umap-learn.readthedocs.io/en/latest/clustering.html)

HDBSCAN selects stable branches of a density hierarchy and can leave points unassigned. Its minimum cluster size and minimum samples control different aspects of the result. Reporting agreement only on confidently assigned items can exaggerate apparent performance, so the atlas will also report the assigned fraction. [Algorithm](https://joss.theoj.org/papers/10.21105/joss.00205) · [Parameter guide](https://hdbscan.readthedocs.io/en/latest/parameter_selection.html)

Huang, Wang, Rudin and Browne benchmarked neighborhood preservation to quantify projection distortion on single-cell data. Their application differs from scientific text. The overlap statistic transfers directly because it only requires two neighbor rankings for the same items. Our comparison is conditional on a frozen set of papers and one hosted representation. [Paper](https://www.nature.com/articles/s42003-022-03628-x) · [ML research pitfalls](https://arxiv.org/pdf/2108.02497) · [NeurIPS reporting guidance](https://neurips.cc/public/guides/PaperChecklist)

## Measurement standard (added by the 18 December 2026 audit)

The fidelity statistic has a standard name. The share of each paper's ten closest papers in embedding space that stay among its ten nearest map neighbors is Lee and Verleysen's Q_NX(10). A random layout scores K/(N−1). The chance-rescaled R_NX(K) puts editions of different size on one scale. The same quantity is the mean precision and recall of the information-retrieval view of visualization when both sets have ten items. Kobak and Berens report it at k = 10, Huang et al. at k = 5. [Lee & Verleysen 2009](https://doi.org/10.1016/j.neucom.2008.12.017) · [Lee & Verleysen 2010](https://doi.org/10.1016/j.patrec.2010.04.013) · [Lee et al. 2013, Eq. 44](https://doi.org/10.1016/j.neucom.2012.12.036) · [Venna et al. 2010](https://www.jmlr.org/papers/v11/venna10a.html) · [Kobak & Berens 2019](https://doi.org/10.1038/s41467-019-13056-x)

UMAP is not the only neighbor-graph projection. t-SNE usually preserves local neighbors at least as well, and UMAP's advantage in global structure comes mainly from its initialization. A PCA baseline is therefore weak for a claim about UMAP's local fidelity, so the audit adds a post-hoc t-SNE baseline. [Kobak & Linderman 2021](https://doi.org/10.1038/s41587-020-00809-z) · [openTSNE](https://doi.org/10.18637/jss.v109.i03) · [Post-hoc plan](posthoc/2026-12-18-audit-analyses.md) · [Standardized methods review](standardized-methods-review.md)

## Data provenance

For the full-catalog edition, the unit is a research-paper group on the production alphaXiv feed. alphaXiv hosts arXiv manuscripts, other preprints and original submissions. The official arXiv bulk catalog can corroborate arXiv metadata, but it cannot establish the alphaXiv group ID, current public likes, or membership of the other sources. The full edition uses alphaXiv's chronological feed and records the first publication timestamp alongside the group ID to audit pagination. [alphaXiv coverage](https://www.alphaxiv.org/about) · [arXiv bulk metadata](https://info.arxiv.org/help/bulk_data.html) · [alphaXiv API](https://api-dev.alphaxiv.org/api.json)

For larger editions, the feed specification exposes a JSON-encoded topic filter as well as an unfiltered rank. Topic-restricted queries offer a second path to recover groups omitted by unstable ordering within tied vote totals. Our over-20 amendment checks both reconstructed sets against the number of unfiltered ranks at each score. [alphaXiv specification](https://api-dev.alphaxiv.org/api.json) · [Observed repeated page and reconstruction rule](over-20/collection-amendment.md)

The production REST feed supports a global likes order, pagination, a time interval and blog filters. Its returned public vote field matches the number displayed on the paper page in the initial check. A FreshRSS integration reads the same field but caps requests in its own code. We use the service directly and verify the boundary with two complete passes. This is a census of eligible records exposed by the public feed during a documented window. [API specification](https://api-dev.alphaxiv.org/api.json) · [FreshRSS implementation](https://github.com/shcheglovnd/FreshRSS-xExtension-AlphaXivPapers/blob/main/lib/AlphaXivPapers.php) · [Checked paper](https://www.alphaxiv.org/abs/2504.13181)

## Publication-level clustering and labeling · 29 December 2026

[Waltman and van Eck](https://arxiv.org/pdf/1203.0532) construct nested research areas from citations between publications. Their examples show why a short label can fit a narrow group better than a broad parent. The [Paper Atlas extension](posthoc/2026-12-27-hierarchy.md) builds the graph from title and abstract similarity. Its named nodes can be inspected at intermediate cuts.

[Murray et al.](https://arxiv.org/pdf/2511.02601) compare descriptive names with characteristic terms for clusters of scientific documents. They discuss how recognizable words can help people match labels to example titles. [Bhatia, Lau and Baldwin](https://aclanthology.org/D18-1098/) evaluate topic assignments through intrusion. Our two-name lexical check uses related ideas, with a different task, a fixed tree and no human ratings.

## Showing nested topics in print · 29 December 2026

The [D3 cluster layout](https://d3js.org/d3-hierarchy/cluster) places leaves at a common depth. The [radial cluster example](https://observablehq.com/@d3/radial-cluster/2) shows how a tree can use a circular boundary for many tips. For the [multiscale study](paper.pdf), a tip represents a topic at the displayed resolution. The browser continues to finer groups. The poster must distinguish branch ancestry from similarity and from screen position.

The [ggtree guide to annotating clades](https://yulab-smu.top/treedata-book/chapter5.html) shows how to associate a branch with a bar and an offset label. Here the bars follow the outer arcs of the Fields groups. A label identifies the whole group even when only one tip represents it at the Topics preset.

## Leaving a branch on the map · 29 December 2026

[D3 zoom](https://d3js.org/d3-zoom#zoom_translateTo) distinguishes moving a point to the viewport center from changing magnification. This distinction matters when showing the rest of the catalog around a cluster. A reader can inspect neighboring points at the scale they were just using.

[deck.gl](https://deck.gl/docs/api-reference/core/layer#highlightedobjectindex) distinguishes an explicit highlight from automatic highlighting under the pointer. In the atlas, the previous branch and the hovered topic can correspond to different resolutions. Keeping the branch's original membership lets the reader identify those papers even after the topic boundaries change.

The [W3C tree view guidance](https://www.w3.org/WAI/ARIA/apg/patterns/treeview/) treats keyboard focus and selection as separate states. A reader returning to the map should be able to keep using its keyboard controls while identifying the same cluster in the tree. Repeated names make the cluster ID the reliable link between the two views.

## Exploring adjacent clusters · 29 December 2026

[MapLibre's cluster example](https://maplibre.org/maplibre-gl-js/docs/examples/create-and-style-clusters/) moves the camera to a cluster's expansion zoom while the rest of the map remains available. [D3 zoom](https://d3js.org/d3-zoom#zoom_translateTo) likewise specifies a camera transform independently of the data. In Paper Atlas, a branch can determine the camera position while paper filters still apply across the catalog.

## Tree to map highlighting · 29 December 2026

[Vega's linked scatter plots](https://vega.github.io/vega/examples/brushing-scatter-plots/) illustrate how a selection in one view can highlight corresponding marks in another. [Vega-Lite's hover and click example](https://vega.github.io/vega-lite/examples/interactive_bar_select_highlight.html) distinguishes a temporary highlight from a click. In the atlas, the link is the set of papers below a specific tree node. Repeated topic names and the current map resolution can both be misleading identifiers.

## Following a paper in the tree · 29 December 2026

[Vega-Lite selections](https://vega.github.io/vega-lite/docs/selection.html) distinguish pointer-driven selection and clearing. Use the paper's node ID at the current cut to coordinate the map and the tree. Duplicate display names make a text lookup ambiguous.
