# Implementation plan

The [31 December review](reviews/2026-12-31-independent.md) covers the registered comparisons,
full-catalog display, hierarchy and search. The [paired analysis](posthoc/2026-12-31-seed-pairs.md)
uses existing outputs. The deferred projection seeds remain unscheduled.

An independent audit on 18 December 2026 added four exploratory CPU-only analyses: chance-rescaled retention with independent recomputation, a t-SNE baseline, topic agreement at matched granularity, and corpus size within one population. They were published with their code and tests before they ran. They do not alter the registered results. The audit also corrected the metric name (Q_NX(10)), the "ground truth" wording, the topic-name and TF–IDF claims, the seed figures and the paper format, and rebuilt the threshold editions. [Post-hoc plan](posthoc/2026-12-18-audit-analyses.md) · [Results](experiments/2026-12-18-posthoc/experiment.md) · [Audit review](reviews/2026-12-18-independent-audit.md) · [Run matrix](planned-runs.md#post-hoc-audit-analyses-exploratory-registered-18-december-2026)

Next: run the deferred full-catalog seeds 43–51 when scheduling resumes, and test embedding-space neighbors against a reference that does not come from the same model, such as shared citations or human relatedness judgments.

The [exploratory 3D display](all/umap-3d.md) adds an independently fitted all-paper layout, its own neighbor-fidelity measurement, on-demand browser coordinates and depth-aware paper selection.

The full-catalog display release is complete. Its public verification covers the frozen paper identities and the desktop and mobile explorer. The remaining registered task is the cross-seed analysis when scheduling resumes. [Release evidence](experiments/2026-11-30-all/display-verification.md) · [Scheduling decision](../results/2026-11-30-all/seed-schedule.json)

The all-papers extension collects the chronological feed across every like count and calculates the exact embedding cost before serving a new map. [Full-catalog protocol](all/preregistration.md) · [Full-catalog run matrix](all/planned-runs.md)

The full-catalog release now publishes the seed-42 map, its controls, topic names and a single-seed paper first. Seeds 43–51 and their aggregate results await explicit resumption. [Scheduling amendment](all/planned-runs.md) · [Snapshot schedule](../results/2026-11-30-all/seed-schedule.json)

The display positions, control scores, separate 10D fit, density clusters and subject-tag evaluation are published. The browser search files are public and verified. The final naming recovery lets Luna select the exact representative IDs from the response schema. The searchable release follows the named export, paper rendering, data verification and public browser checks. [Measured stage times and scores](all/run-status.md) · [Seed-42 data](../results/2026-11-30-all/display-seed.json) · [Dated recovery protocol](all/planned-runs.md#citation-recovery-5-december)

1. Publish the evidence review, protocol and run matrix before inference.
2. Build and push the collector, hosted embedding and naming stages, numerical analysis, tests and static explorer.
3. Collect the all-time paper feed twice, check membership and freeze a dated snapshot.
4. Calculate original-space neighbors, a two-dimensional projection and separate clusters. Record checkpoints and timestamp all API work.
5. Label the clusters with Luna, evaluate all preregistered seeds, and report favorable and unfavorable findings.
6. Regenerate reports and figures, compare exported IDs, inspect the PDF and browser experience, then publish the GitHub Pages site and Hugging Face collection.

[Protocol](preregistration.md) · [Run matrix](planned-runs.md) · [Progress](progress.md)

The over-10 edition extends this design to the 11–20-like band, uses a single double-precision graph for retrieval and both projections, and keeps independent membership certificates. The incremental credit cap covers every transmitted attempt. [Over-10 protocol](over-10/preregistration.md) · [Run matrix](over-10/planned-runs.md)

The over-20 edition repeats the full analysis. Each physical OpenAI request reserves credit before transmission against the requested USD 50 ceiling. Public alphaXiv metadata, the previous embedding cache and local compute reduce incremental costs. Every score with overlapping pagination requires an independently checked rank certificate. [Edition protocol](over-20/preregistration.md) · [Collection amendment](over-20/collection-amendment.md)
