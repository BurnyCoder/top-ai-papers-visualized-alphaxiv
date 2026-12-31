# Progress

**31 December 2026.** The [independent review](reviews/2026-12-31-independent.md)
reproduced the registered threshold decisions, the full-catalog display metrics and the
exploratory naming and retrieval scores. The earlier binomial p-values for shuffled
neighbors are withdrawn. [Paired results](../results/2026-11-26-over-20/posthoc-seed-pairs.json)
now show individual draws. The [run status](runs.md) keeps full-catalog sensitivity deferred.
[Revised reports and evidence](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/commit/066b481fb9073443547f730e3e8337039c61d90d)

An independent audit ran on 18–19 December 2026, CPU-only with no API calls. It examined the registered projection results available at the time. It corrected the metric name to Q_NX(10), the "ground truth" wording, the topic-name and TF–IDF claims, the seed figures and the paper format. It then ran four exploratory analyses after publishing their plan. t-SNE kept more embedding-space neighbors than UMAP on the editions with a t-SNE baseline. Topics in 10D UMAP space matched arXiv subjects better than PCA space at equal numbers of topics. Within one population, retention fell as the map grew. The full catalog's seeds 43–51 remain deferred. [Audit review](reviews/2026-12-18-independent-audit.md) · [Post-hoc results](experiments/2026-12-18-posthoc/experiment.md) · [Learnings](experiments/2026-12-18-posthoc/learnings.md)

The first-publication date filter is implemented across the five viewers. The full-catalog index matched the frozen date column row by row. [Verification and browser cases](reviews/2026-12-09-publication-dates.md)

<!-- umap3d-status:start -->

The All papers 3D fit, neighbor measurement and coordinate publication are complete. [Measured results](all/umap-3d.md) · [Explorer](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/)

<!-- umap3d-status:end -->

The full-catalog atlas is live. The frozen census, map, CSV and Parquet contain the same ordered paper IDs. Desktop and mobile checks passed after a correction that removes old search results while new metadata loads. OpenAI inference and release verification are complete. The remaining seed-sensitivity analysis is deferred. [Open the atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/all/) · [Results and controls](experiments/2026-11-30-all/seed-42/summary.md) · [Measured status and timing](all/run-status.md) · [Browser checks](../results/2026-11-30-all/public-display-browser-verification.json) · [Topic citation check](../results/2026-11-30-all/accepted-citation-verification.json)

On 27 November 2026, the interactive maps gained a shared size legend. Circle area encodes the public like count recorded in each snapshot. Desktop browser tests measured small, medium and large dots against the legend and opened a paper by clicking near the edge of its dot in every edition. Mobile layout checks passed for each edition. [Explorer](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/) · [Browser checks](../tests/browser_smoke.py)

The over-10 edition is published. Two reconstructions of the public alphaXiv feed agreed on every qualifying paper group. Desktop and mobile tests passed on GitHub Pages. A fresh checkout of the tagged source rebuilt the map, downloadable tables, figures and paper from the public numerical arrays with both API keys absent. The SHA-256 checks matched the published files. [Explore the over-10 atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-10/) · [Scientific results](over-10/summary.md) · [Public verification record](../results/2026-11-26-over-10/public-verification.json)

The expanded edition covers more than 50 public likes. Collection, embedding, cluster naming, ten-seed evaluation, desktop and mobile interaction checks, and independent verification of the full neighbor table are complete. The original 100-like edition remains accessible at its original address. [Expanded map](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/over-50/) · [Measured results](over-50/summary.md) · [Numerical audit](over-50/reviews/release.md)

The dated atlas is published. Desktop and mobile tests passed on GitHub Pages. A fresh public checkout with the numerical artifacts downloaded from Hugging Face and both API keys absent reproduced the map JSON, CSV, Parquet, paper, figures, summary and published dashboard data byte for byte. [Public atlas](https://burnycoder.github.io/top-ai-papers-visualized-alphaxiv/) · [Dated dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas/tree/atlas-2026-11-26) · [Independent numerical audit](reviews/release.md)

## Run history

The literature review, state-of-the-art review, preregistration and run matrix are ready for publication. The production API, cutoff semantics and hosted model identifiers were checked before implementation. The live run dashboard will report stage, samples completed and elapsed time.

- 2026-11-26T11:14:03+00:00 · Two census passes agreed on 3,703 papers.

- 2026-11-26T11:25:47+00:00 · The hosted encoder completed the frozen census. See the [usage log](../results/2026-11-26/api-usage.jsonl).

- 2026-11-26T11:26:49+00:00 · 2026-11-26 · Original neighbors and PCA · 0/2

- 2026-11-26T11:26:56+00:00 · 2026-11-26 · Primary UMAP and HDBSCAN · 1/2 seed=42

- 2026-11-26T11:27:27+00:00 · 2026-11-26 · Luna cluster names · 0/56

- 2026-11-26T11:27:49+00:00 · 2026-11-26 · Luna cluster names · 56/56 name=Reinforcement learning for LLM reasoning

- 2026-11-26T11:28:45+00:00 · 2026-11-26 · Seed evaluation · 1/10 seed=42, recall_at_10=0.2629

- 2026-11-26T11:29:47+00:00 · 2026-11-26 · Seed evaluation · 4/10 seed=45, recall_at_10=0.2631

- 2026-11-26T11:30:51+00:00 · 2026-11-26 · Seed evaluation · 8/10 seed=49, recall_at_10=0.2655

- 2026-11-26T11:31:24+00:00 · 2026-11-26 · Seed evaluation · 10/10 seed=51, recall_at_10=0.2646

- 2026-11-26T11:31:25+00:00 · 2026-11-26 · Offline build · 0/4

- 2026-11-26T11:31:26+00:00 · 2026-11-26 · Stopped · 0/? error=Windows briefly locked the CSV during the atomic export.

- 2026-11-26T11:32:41+00:00 · 2026-11-26 · Offline build · 0/4

- 2026-11-26T11:32:45+00:00 · 2026-11-26 · Complete · 4/4 papers=3703, clusters=56, recall_at_10=0.2629219551714826, coverage=verified

- 2026-11-26T11:35:19+00:00 · 2026-11-26 · Seed evaluation · 1/10 seed=42, recall_at_10=0.2629

- 2026-11-26T11:35:42+00:00 · 2026-11-26 · Seed evaluation · 10/10 seed=51, recall_at_10=0.2646

- 2026-11-26T11:35:43+00:00 · 2026-11-26 · Offline build · 0/4

- 2026-11-26T11:35:48+00:00 · 2026-11-26 · Complete · 4/4 papers=3703, clusters=56, recall_at_10=0.2629219551714826, coverage=verified

- 2026-11-26T11:39:12+00:00 · 2026-11-26 · Offline build · 0/4

- 2026-11-26T11:39:17+00:00 · 2026-11-26 · Complete · 4/4 papers=3703, clusters=56, recall_at_10=0.2629219551714826, coverage=verified

- 2026-11-26T11:52:26+00:00 · 2026-11-26-over-50 · Crawl · pages of 100 · 1/? eligible=99, lowest=776

- 2026-11-26T11:53:27+00:00 · 2026-11-26-over-50 · Crawl · pages of 100 · 94/? eligible=9362, lowest=53

- 2026-11-26T11:53:32+00:00 · 2026-11-26-over-50 · Crawl · pages of 50 · 1/? eligible=50, lowest=1157

- 2026-11-26T11:54:32+00:00 · 2026-11-26-over-50 · Crawl · pages of 50 · 112/? eligible=5574, lowest=76

- 2026-11-26T11:55:32+00:00 · 2026-11-26-over-50 · Crawl · pages of 50 · 192/? eligible=9562, lowest=53

- 2026-11-26T11:59:35+00:00 · 2026-11-26-over-50 · OpenAI embeddings · 3703/10140 model=text-embedding-3-large, cache_hits=3703

- 2026-11-26T12:00:37+00:00 · 2026-11-26-over-50 · OpenAI embeddings · 5367/10140 request_tokens=17718, cache_hits=3703

- 2026-11-26T12:01:37+00:00 · 2026-11-26-over-50 · OpenAI embeddings · 7159/10140 request_tokens=18044, cache_hits=3703

- 2026-11-26T12:02:38+00:00 · 2026-11-26-over-50 · OpenAI embeddings · 9143/10140 request_tokens=17657, cache_hits=3703

- 2026-11-26T12:03:13+00:00 · 2026-11-26-over-50 · OpenAI embeddings · 10140/10140 request_tokens=10968, cache_hits=3703

- 2026-11-26T12:04:49+00:00 · 2026-11-26-over-50 · Original neighbors and PCA · 0/2

- 2026-11-26T12:07:41+00:00 · 2026-11-26-over-50 · Primary UMAP and HDBSCAN · 1/2 seed=42

- 2026-11-26T12:09:23+00:00 · 2026-11-26-over-50 · Luna cluster names · 0/115

- 2026-11-26T12:10:10+00:00 · 2026-11-26-over-50 · Luna cluster names · 115/115 name=Reasoning in large language models

- 2026-11-26T12:10:56+00:00 · 2026-11-26-over-50 · Seed evaluation · 1/10 seed=42, recall_at_10=0.1874

- 2026-11-26T12:12:08+00:00 · 2026-11-26-over-50 · Seed evaluation · 2/10 seed=43, recall_at_10=0.1882

- 2026-11-26T12:13:18+00:00 · 2026-11-26-over-50 · Seed evaluation · 3/10 seed=44, recall_at_10=0.1865

- 2026-11-26T12:14:33+00:00 · 2026-11-26-over-50 · Seed evaluation · 4/10 seed=45, recall_at_10=0.1866

- 2026-11-26T12:16:31+00:00 · 2026-11-26-over-50 · Seed evaluation · 6/10 seed=47, recall_at_10=0.1868

- 2026-11-26T12:17:43+00:00 · 2026-11-26-over-50 · Seed evaluation · 7/10 seed=48, recall_at_10=0.1865

- 2026-11-26T12:18:52+00:00 · 2026-11-26-over-50 · Seed evaluation · 8/10 seed=49, recall_at_10=0.1864

- 2026-11-26T12:20:47+00:00 · 2026-11-26-over-50 · Seed evaluation · 10/10 seed=51, recall_at_10=0.1874

- 2026-11-26T12:20:56+00:00 · 2026-11-26-over-50 · Offline build · 0/4

- 2026-11-26T12:21:16+00:00 · 2026-11-26-over-50 · Complete · 4/4 papers=10140, clusters=115, recall_at_10=0.18739644970414202, coverage=verified

- 2026-11-26T12:41:32+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 1/? eligible=99, lowest=776

- 2026-11-26T12:42:33+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 89/? eligible=8863, lowest=55

- 2026-11-26T12:43:34+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 174/? eligible=16019, lowest=35

- 2026-11-26T12:43:51+00:00 · 2026-11-26-over-20 · Stopped · 0/? error=API repeated an entire page at offset 20300

- 2026-11-26T12:51:03+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 1/? eligible=99, lowest=776

- 2026-11-26T12:52:03+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 121/? eligible=12055, lowest=45

- 2026-11-26T12:53:04+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 232/? eligible=20211, lowest=28

- 2026-11-26T12:54:04+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 318/? eligible=26003, lowest=23

- 2026-11-26T12:56:17+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 100 · 33737/36329 outstanding=2592, subjects_checked=4

- 2026-11-26T12:57:53+00:00 · 2026-11-26-over-20 · Stopped · 0/? error=Observed more group IDs than ranks at scores {66: 1}

- 2026-11-26T13:01:15+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 1/? eligible=99, lowest=776

- 2026-11-26T13:01:28+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 100 · 33738/36329 outstanding=2591, subjects_checked=4

- 2026-11-26T13:02:29+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 100 · 36318/36329 outstanding=11, subjects_checked=95

- 2026-11-26T13:04:49+00:00 · 2026-11-26-over-20 · Crawl · pages of 100 · 1/? eligible=99, lowest=776

- 2026-11-26T13:05:02+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 100 · 33738/36329 outstanding=2591, scores_remaining=[21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 72], sources_checked=4

- 2026-11-26T13:05:25+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 100 · 36329/36329 width=191, scores_remaining=[]

- 2026-11-26T13:05:25+00:00 · 2026-11-26-over-20 · Crawl · pages of 200 · 1/? eligible=199, lowest=575

- 2026-11-26T13:06:44+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 200 · 33746/36329 outstanding=2583, scores_remaining=[21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 43, 44, 45], sources_checked=4

- 2026-11-26T13:07:46+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 200 · 35857/36329 width=137, scores_remaining=[21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 37, 38, 40, 45]

- 2026-11-26T13:08:46+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 200 · 36262/36329 outstanding=67, scores_remaining=[21, 22, 23, 24, 25, 26, 28], sources_checked=35

- 2026-11-26T13:09:14+00:00 · 2026-11-26-over-20 · Verify tied ranks · pages of 200 · 36329/36329 width=173, scores_remaining=[]

- 2026-11-26T13:10:17+00:00 · 2026-11-26-over-20 · OpenAI embeddings · 10139/36275 model=text-embedding-3-large, cache_hits=10139

- 2026-11-26T13:11:17+00:00 · 2026-11-26-over-20 · OpenAI embeddings · 16795/36275 request_tokens=33335, cache_hits=10139, api_reserved_usd=1.732266, api_limit_usd=50.0

- 2026-11-26T13:12:18+00:00 · 2026-11-26-over-20 · OpenAI embeddings · 24731/36275 request_tokens=35719, cache_hits=10139, api_reserved_usd=3.833219, api_limit_usd=50.0

- 2026-11-26T13:13:18+00:00 · 2026-11-26-over-20 · OpenAI embeddings · 31771/36275 request_tokens=34675, cache_hits=10139, api_reserved_usd=5.718284, api_limit_usd=50.0

- 2026-11-26T13:13:55+00:00 · 2026-11-26-over-20 · OpenAI embeddings · 36275/36275 request_tokens=7391, cache_hits=10139, api_reserved_usd=7.009539, api_limit_usd=50.0

- 2026-11-26T13:17:59+00:00 · 2026-11-26-over-20 · Original neighbors and PCA · 0/2

- 2026-11-26T13:21:30+00:00 · 2026-11-26-over-20 · Primary UMAP and HDBSCAN · 1/2 seed=42

- 2026-11-26T13:24:32+00:00 · 2026-11-26-over-20 · Primary layout complete · 1/1 papers=36276, clusters=313, unassigned=13787

- 2026-11-26T13:25:43+00:00 · 2026-11-26-over-20 · Luna cluster names · 0/313

- 2026-11-26T13:26:43+00:00 · 2026-11-26-over-20 · Luna cluster names · 169/313 name=Mathematical theory of deep learning, api_reserved_usd=11.124693, api_limit_usd=50.0

- 2026-11-26T13:27:34+00:00 · 2026-11-26-over-20 · Luna cluster names · 313/313 name=Tactile-enhanced vision-language-action manipulation, api_reserved_usd=14.437209, api_limit_usd=50.0

- 2026-11-26T13:28:52+00:00 · 2026-11-26-over-20 · Seed evaluation · 1/10 seed=42, recall_at_10=0.1287

- 2026-11-26T13:32:16+00:00 · 2026-11-26-over-20 · Seed evaluation · 2/10 seed=43, recall_at_10=0.1288

- 2026-11-26T13:34:25+00:00 · 2026-11-26-over-20 · Seed evaluation · 5/10 seed=46, recall_at_10=0.127

- 2026-11-26T13:36:36+00:00 · 2026-11-26-over-20 · Seed evaluation · 8/10 seed=49, recall_at_10=0.1285

- 2026-11-26T13:36:37+00:00 · 2026-11-26-over-20 · Seed evaluation · 10/10 seed=51, recall_at_10=0.1273

- 2026-11-26T13:36:47+00:00 · 2026-11-26-over-20 · Offline build · 0/4

- 2026-11-26T13:37:18+00:00 · 2026-11-26-over-20 · Complete · 4/4 papers=36276, clusters=313, recall_at_10=0.12868011908699967, coverage=verified

- 2026-11-26T13:42:01+00:00 · over-20 release review · Desktop and mobile Chrome checks passed. The independent audit matched every ordered neighbor list for 36,276 papers, verified all 10 saved seed layouts and repriced 519 receipts to USD 0.9687. All four PDF pages were rendered for inspection.

- 2026-11-26T14:00:16+00:00 · 2026-11-26-over-10 · Collect global pages · 100 · 24/1011

- 2026-11-26T14:01:20+00:00 · 2026-11-26-over-10 · Collect global pages · 100 · 240/1011

- 2026-11-26T14:02:25+00:00 · 2026-11-26-over-10 · Collect global pages · 100 · 504/1011

- 2026-11-26T14:03:28+00:00 · 2026-11-26-over-10 · Collect global pages · 100 · 720/1011

- 2026-11-26T14:04:08+00:00 · 2026-11-26-over-10 · Collect global pages · 125 · 24/810

- 2026-11-26T14:05:13+00:00 · 2026-11-26-over-10 · Collect global pages · 125 · 288/810

- 2026-11-26T14:06:14+00:00 · 2026-11-26-over-10 · Collect global pages · 125 · 504/810

- 2026-11-26T14:07:21+00:00 · 2026-11-26-over-10 · Collect global pages · 125 · 696/810

- 2026-11-26T14:08:00+00:00 · 2026-11-26-over-10 · Collect global pages · 125 · 810/810

- 2026-11-26T14:08:00+00:00 · 2026-11-26-over-10 · Crawl · pages of 125 · 1/? eligible=124, lowest=701

- 2026-11-26T14:12:35+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 87200/101003 outstanding=13803, scores_remaining=[11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45], sources_checked=4

- 2026-11-26T14:13:46+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 90792/101003 outstanding=10211, scores_remaining=[11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45], sources_checked=12

- 2026-11-26T14:16:51+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 97593/101003 width=151, scores_remaining=[11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 36, 37, 38, 39, 40, 42]

- 2026-11-26T14:20:00+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 99735/101003 width=127, scores_remaining=[11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26, 27, 29, 30, 32, 33, 36, 37, 38]

- 2026-11-26T14:22:19+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 100547/101003 width=181, scores_remaining=[11, 12, 13, 14, 15, 16, 17, 18, 19, 23, 24, 26, 27, 30, 36, 37]

- 2026-11-26T14:25:06+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 100909/101003 width=199, scores_remaining=[11, 12, 13, 15, 16, 17, 18, 27, 30, 37]

- 2026-11-26T14:26:40+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 100980/101003 width=191, scores_remaining=[13, 16, 17]

- 2026-11-26T14:27:25+00:00 · 2026-11-26-over-10 · Verify tied ranks · pages of 125 · 101003/101003 width=157, scores_remaining=[]

- 2026-11-26T14:30:04+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 36275/100941 model=text-embedding-3-large, cache_hits=36275

- 2026-11-26T14:31:05+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 42291/100941 request_tokens=31760, cache_hits=36275, api_reserved_usd=0.352521, api_limit_usd=50.0

- 2026-11-26T14:32:05+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 49971/100941 request_tokens=33964, cache_hits=36275, api_reserved_usd=0.846203, api_limit_usd=50.0

- 2026-11-26T14:33:06+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 57523/100941 request_tokens=34302, cache_hits=36275, api_reserved_usd=1.340239, api_limit_usd=50.0

- 2026-11-26T14:34:06+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 65331/100941 request_tokens=32940, cache_hits=36275, api_reserved_usd=1.842617, api_limit_usd=50.0

- 2026-11-26T14:35:07+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 73011/100941 request_tokens=33180, cache_hits=36275, api_reserved_usd=2.337181, api_limit_usd=50.0

- 2026-11-26T14:36:07+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 80819/100941 request_tokens=33109, cache_hits=36275, api_reserved_usd=2.848093, api_limit_usd=50.0

- 2026-11-26T14:37:08+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 88627/100941 request_tokens=33950, cache_hits=36275, api_reserved_usd=3.357978, api_limit_usd=50.0

- 2026-11-26T14:38:09+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 96307/100941 request_tokens=34257, cache_hits=36275, api_reserved_usd=3.881218, api_limit_usd=50.0

- 2026-11-26T14:38:46+00:00 · 2026-11-26-over-10 · OpenAI embeddings · 100941/100941 request_tokens=7982, cache_hits=36275, api_reserved_usd=4.209947, api_limit_usd=50.0

- 2026-11-26T14:41:38+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 128/100942 device=CUDA

- 2026-11-26T14:42:40+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 16512/100942 device=CUDA

- 2026-11-26T14:43:41+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 32896/100942 device=CUDA

- 2026-11-26T14:44:50+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 49280/100942 device=CUDA

- 2026-11-26T14:46:01+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 65664/100942 device=CUDA

- 2026-11-26T14:47:11+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 82048/100942 device=CUDA

- 2026-11-26T14:48:23+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 98432/100942 device=CUDA

- 2026-11-26T14:48:35+00:00 · 2026-11-26-over-10 · Exact cosine neighbors · 100942/100942 device=CUDA

- 2026-11-26T14:48:59+00:00 · 2026-11-26-over-10 · Original neighbors and PCA · 0/2

- 2026-11-26T14:52:54+00:00 · 2026-11-26-over-10 · Primary UMAP and HDBSCAN · 1/2 seed=42

- 2026-11-26T15:01:23+00:00 · 2026-11-26-over-10 · Display seed and controls · 1/1 seed=42, clusters=725, unassigned=42441, umap_recall=0.0896187909888847, pca_recall=0.002074458599988112, shuffled_recall=0.00010104812664698539, verified_neighbor_entries=1009420, geometry_sha256=cf9c3381592ee4cc8e523c1c1fb9591095e8e228e56fcb5fcfb237650b70e267

- 2026-11-26T15:03:29+00:00 · 2026-11-26-over-10 · Luna cluster names · 0/725

- 2026-11-26T15:04:30+00:00 · 2026-11-26-over-10 · Luna cluster names · 155/725 name=Optical control in plasmonic nanophotonics, api_reserved_usd=5.223835, api_limit_usd=50.0

- 2026-11-26T15:05:30+00:00 · 2026-11-26-over-10 · Luna cluster names · 330/725 name=Open large language model development, api_reserved_usd=6.304614, api_limit_usd=50.0

- 2026-11-26T15:06:31+00:00 · 2026-11-26-over-10 · Luna cluster names · 510/725 name=Test-time adaptation of vision-language models, api_reserved_usd=7.428923, api_limit_usd=50.0

- 2026-11-26T15:07:32+00:00 · 2026-11-26-over-10 · Luna cluster names · 687/725 name=Test-time compute scaling for large language models, api_reserved_usd=8.532928, api_limit_usd=50.0

- 2026-11-26T15:07:45+00:00 · 2026-11-26-over-10 · Luna cluster names · 725/725 name=Vision-language-action models for robotic manipulation, api_reserved_usd=8.751246, api_limit_usd=50.0

- 2026-11-26T15:09:00+00:00 · 2026-11-26-over-10 · Seed evaluation · 1/10 seed=42, recall_at_10=0.0896

- 2026-11-26T15:17:13+00:00 · 2026-11-26-over-10 · Seed evaluation · 2/10 seed=43, recall_at_10=0.0888

- 2026-11-26T15:24:36+00:00 · 2026-11-26-over-10 · Seed evaluation · 5/10 seed=46, recall_at_10=0.0894

- 2026-11-26T15:31:53+00:00 · 2026-11-26-over-10 · Seed evaluation · 8/10 seed=49, recall_at_10=0.089

- 2026-11-26T15:31:58+00:00 · 2026-11-26-over-10 · Seed evaluation · 10/10 seed=51, recall_at_10=0.0912

- 2026-11-26T15:32:24+00:00 · 2026-11-26-over-10 · Offline build · 0/4

- 2026-11-26T15:33:19+00:00 · 2026-11-26-over-10 · Complete · 4/4 papers=100942, clusters=725, recall_at_10=0.0896187909888847, coverage=verified

- 2026-11-30T09:31:21+00:00 · 2026-11-30-all · Locate full-catalog boundary · 0/2 page_size=200

- 2026-11-30T09:32:07+00:00 · 2026-11-30-all · Full-catalog feed pages · 0/35291 raw_rows=0, model_spend_usd=0

- 2026-11-30T09:33:09+00:00 · 2026-11-30-all · Full-catalog feed pages · 213/35291 raw_rows=42282, model_spend_usd=0

- 2026-11-30T09:34:11+00:00 · 2026-11-30-all · Full-catalog feed pages · 438/35291 raw_rows=86943, model_spend_usd=0

- 2026-11-30T09:35:15+00:00 · 2026-11-30-all · Full-catalog feed pages · 673/35291 raw_rows=133592, model_spend_usd=0

- 2026-11-30T09:36:18+00:00 · 2026-11-30-all · Full-catalog feed pages · 895/35291 raw_rows=177659, model_spend_usd=0

- 2026-11-30T09:37:22+00:00 · 2026-11-30-all · Full-catalog feed pages · 1149/35291 raw_rows=228078, model_spend_usd=0

- 2026-11-30T09:38:27+00:00 · 2026-11-30-all · Full-catalog feed pages · 1405/35291 raw_rows=278894, model_spend_usd=0

- 2026-11-30T09:39:33+00:00 · 2026-11-30-all · Full-catalog feed pages · 1633/35291 raw_rows=324152, model_spend_usd=0

- 2026-11-30T09:40:36+00:00 · 2026-11-30-all · Full-catalog feed pages · 1830/35291 raw_rows=363255, model_spend_usd=0

- 2026-11-30T09:41:42+00:00 · 2026-11-30-all · Full-catalog feed pages · 2047/35291 raw_rows=406331, model_spend_usd=0

- 2026-11-30T09:42:47+00:00 · 2026-11-30-all · Full-catalog feed pages · 2244/35291 raw_rows=445434, model_spend_usd=0

- 2026-11-30T09:43:53+00:00 · 2026-11-30-all · Full-catalog feed pages · 2436/35291 raw_rows=483546, model_spend_usd=0

- 2026-11-30T09:44:57+00:00 · 2026-11-30-all · Full-catalog feed pages · 2604/35291 raw_rows=516894, model_spend_usd=0

- 2026-11-30T09:45:59+00:00 · 2026-11-30-all · Full-catalog feed pages · 2756/35291 raw_rows=547066, model_spend_usd=0

- 2026-11-30T09:47:32+00:00 · 2026-11-30-all · Full-catalog feed pages · 2916/35291 raw_rows=578826, model_spend_usd=0

- 2026-11-30T09:48:33+00:00 · 2026-11-30-all · Full-catalog feed pages · 3046/35291 raw_rows=604631, model_spend_usd=0

- 2026-11-30T09:49:34+00:00 · 2026-11-30-all · Full-catalog feed pages · 3173/35291 raw_rows=629842, model_spend_usd=0

- 2026-11-30T09:50:34+00:00 · 2026-11-30-all · Full-catalog feed pages · 3297/35291 raw_rows=654456, model_spend_usd=0

- 2026-11-30T09:51:39+00:00 · 2026-11-30-all · Full-catalog feed pages · 3442/35291 raw_rows=683237, model_spend_usd=0

- 2026-11-30T09:52:42+00:00 · 2026-11-30-all · Full-catalog feed pages · 3566/35291 raw_rows=707851, model_spend_usd=0

- 2026-11-30T09:53:49+00:00 · 2026-11-30-all · Full-catalog feed pages · 3688/35291 raw_rows=732068, model_spend_usd=0

- 2026-11-30T09:54:52+00:00 · 2026-11-30-all · Full-catalog feed pages · 3827/35291 raw_rows=759661, model_spend_usd=0

- 2026-11-30T09:55:58+00:00 · 2026-11-30-all · Full-catalog feed pages · 3969/35291 raw_rows=787848, model_spend_usd=0

- 2026-11-30T09:57:04+00:00 · 2026-11-30-all · Full-catalog feed pages · 4088/35291 raw_rows=811468, model_spend_usd=0

- 2026-11-30T09:58:09+00:00 · 2026-11-30-all · Full-catalog feed pages · 4208/35291 raw_rows=835288, model_spend_usd=0

- 2026-11-30T09:59:10+00:00 · 2026-11-30-all · Full-catalog feed pages · 4326/35291 raw_rows=858711, model_spend_usd=0

- 2026-11-30T10:00:13+00:00 · 2026-11-30-all · Full-catalog feed pages · 4457/35291 raw_rows=884716, model_spend_usd=0

- 2026-11-30T10:01:18+00:00 · 2026-11-30-all · Full-catalog feed pages · 4575/35291 raw_rows=908139, model_spend_usd=0

- 2026-11-30T10:02:24+00:00 · 2026-11-30-all · Full-catalog feed pages · 4697/35291 raw_rows=932356, model_spend_usd=0

- 2026-11-30T10:03:27+00:00 · 2026-11-30-all · Full-catalog feed pages · 4793/35291 raw_rows=951412, model_spend_usd=0

- 2026-11-30T10:04:28+00:00 · 2026-11-30-all · Full-catalog feed pages · 4898/35291 raw_rows=972253, model_spend_usd=0

- 2026-11-30T10:05:30+00:00 · 2026-11-30-all · Full-catalog feed pages · 4993/35291 raw_rows=991112, model_spend_usd=0

- 2026-11-30T10:06:33+00:00 · 2026-11-30-all · Full-catalog feed pages · 5061/35291 raw_rows=1004610, model_spend_usd=0

- 2026-11-30T10:07:42+00:00 · 2026-11-30-all · Full-catalog feed pages · 5169/35291 raw_rows=1026048, model_spend_usd=0

- 2026-11-30T10:08:45+00:00 · 2026-11-30-all · Full-catalog feed pages · 5264/35291 raw_rows=1044904, model_spend_usd=0

- 2026-11-30T10:10:47+00:00 · 2026-11-30-all · Full-catalog feed pages · 5318/35291 raw_rows=1055623, model_spend_usd=0

- 2026-11-30T10:11:53+00:00 · 2026-11-30-all · Full-catalog feed pages · 5389/35291 raw_rows=1069718, model_spend_usd=0

- 2026-11-30T10:12:53+00:00 · 2026-11-30-all · Full-catalog feed pages · 5491/35291 raw_rows=1089965, model_spend_usd=0

- 2026-11-30T10:13:56+00:00 · 2026-11-30-all · Full-catalog feed pages · 5615/35291 raw_rows=1114579, model_spend_usd=0
