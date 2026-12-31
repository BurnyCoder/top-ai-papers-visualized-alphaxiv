"""Narrative and data-driven exhibits for the full-catalog multiscale paper.

The analysis remains the exploratory 27 December study. The publication date is
the date of this manuscript revision and is intentionally stable on rebuild.
"""
from datetime import date

from .hierarchy import PROTOCOL, SNAPSHOT
from .hierarchy_evidence import MAX_EXAMPLES, MEMBER_SAMPLE
from .hierarchy_report import REPORT, _match
from .hierarchy_supplement import BOLD, EVIDENCE, LEFT, SANS, SPAN, TEAL, WEB
from .io import PAGES
from .multiscale_figures import CLOUD, TITLE
from .paper import AFFILIATION, AUTHOR, EMAIL

REVISION = date(2026, 12, 31)
DATE = REVISION.strftime("%d %B %Y")
STUDY = WEB + f"reports/experiments/{SNAPSHOT}/"
SUPPLEMENT = WEB + REPORT.replace("summary.md", "paper.pdf")
PROJECTION = STUDY + "seed-42/paper.pdf"
AUDIT = EVIDENCE + "posthoc-hierarchy-audit.json"
FIT = EVIDENCE + "posthoc-hierarchy.json"
TRIALS = EVIDENCE + "posthoc-hierarchy-pilot.json"
GUIDE = WEB + "docs/hierarchy-map.md"
BUILD = WEB + "docs/reproduce.md#rebuild-the-multiscale-paper"


def title(study):
    return f"Multiscale clustering of {study.n:,} alphaXiv papers"


def opening(p, s):
    """State the practical gain and the unfavorable comparison on the same page."""
    p.label(LEFT, p.y, "Multiscale clustering of", 34, TITLE)
    p.label(LEFT, p.y-36, f"{s.n:,} alphaXiv papers", 34, TITLE, TEAL)
    p.y -= 63
    p.label(LEFT, p.y, AUTHOR, 12, BOLD)
    p.right(LEFT+SPAN, p.y, f"{AFFILIATION}    /    {EMAIL}", 10)
    p.y -= 27
    p.heading("Abstract")
    original, matched = s.display["metrics"], s.matched
    h, base = matched["hierarchy"], matched["hdbscan"]
    p.prose(f"How can a reader move from broad fields to individual papers without losing the path back? "
            f"In this post hoc study we applied parallel average linkage to a sparse graph of text embeddings "
            f"from the frozen alphaXiv catalog. Each paper belongs to one cluster at every resolution. Our first "
            f"partition contains {s.tree['first']['groups']:,} clusters. A pilot balancing cluster size, name matching and "
            f"inference time selected {s.k:,} for automatic zoom. Local Qwen3.5 named {s.names['count']:,} nodes.")
    p.prose(f"The earlier HDBSCAN partition left {original['unassigned']:,} papers unassigned. On its "
            f"{base['papers']:,} assigned papers, with equal numbers of represented clusters, tagged pairs within "
            f"a cluster shared a subject less often in the hierarchy ({h['tag_agreement']['fraction']:.2%}) than "
            f"in HDBSCAN ({base['tag_agreement']['fraction']:.2%}).")
    p.prose(f"In a separate audit of {s.audit['pairs']:,} pairs of clusters, we tested whether a withheld "
            f"paper shared more vocabulary with its own label than with a neighboring label. Qwen scored "
            f"{_match(s.audit['qwen'])} with a 95% bootstrap interval, compared with {s.audit['keywords']['mean']:.2%} "
            f"for extracted terms and {s.audit['permuted']['mean']:.2%} for shuffled names. The hierarchy gives "
            "every paper a path, but the subject and naming results caution against treating that path as a "
            "definitive classification.")
    p.figure(p.map_image, PAGES)
    p.caption(f"Figure 1. The interactive map at {s.view['zoom_k']:,} clusters. Each dot represents one paper. "
              "Color follows the active cluster, area reflects positive likes and position comes from a separate "
              "two-dimensional projection. Select the image to explore the tree.")
    p.finish([("Interactive map", PAGES), ("Full tree and paths", s.release["download"]),
              ("Numerical results", WEB+REPORT), ("Technical supplement", SUPPLEMENT)])


def graph(p, s):
    """Follow a paper from the population definition to the sparse linkage objective."""
    n_neighbors = s.graph["n_neighbors"]-1
    p.heading("1.1   Why preserve a path?")
    p.prose("A reader looking for work on a method may start with a discipline, narrow the search and then "
            "inspect a single paper. If each zoom level comes from a separate clustering, one fine topic can "
            "straddle several earlier branches. A merge tree gives every cluster except the root one parent. The "
            "tradeoff is that a paper spanning two fields must take one path.")
    p.prose("Waltman and van Eck [1] build nested research areas from citations. Here the evidence for grouping "
            "comes from titles and abstracts. We apply an existing parallel algorithm [2] and publish its full "
            "merge sequence, compare candidate resolutions and test the names on withheld texts. The tree extends "
            "an earlier study of how faithfully a flat map preserves neighbors.")
    p.heading("1.2   From the feed to a graph")
    a, b = s.corpus["passes"][-2:]
    p.prose(f"The {s.corpus['publication_through_utc'][:10]} snapshot counts each alphaXiv paper group once. "
            f"Two passes through the chronological feed used pages of {a['page_size']} and {b['page_size']} "
            f"records. The census reconciled overlaps and versions and excluded external posts. The resulting "
            f"{s.n:,} groups include {s.corpus['zero_likes']:,} with zero likes. Coverage is relative to that "
            "feed and cutoff. Publications outside alphaXiv are out of scope.")
    p.pipeline(s)
    p.caption("Figure 2. Inputs to the hierarchy. Map coordinates, earlier clusters, publication dates, likes, "
              "subject tags and generated names play no role in the merge decisions.")
    p.prose(f"OpenAI {s.embedding['model']} [3] encoded the title and abstract of each paper. An embedding "
            "is a vector of numbers representing the text. We measured similarity by the cosine of the angle "
            "between two vectors. A larger cosine indicates a closer match under this encoder. From the "
            f"archived cosine neighbor lists we kept the {n_neighbors} other papers nearest to each row. "
            "Either direction creates an undirected edge. If both directions occur, we keep the larger positive "
            "similarity. Missing edges have weight zero.")
    p.heading("1.3   Sparse average linkage")
    p.prose("For disjoint active clusters A and B, add the weights of edges crossing between them and divide "
            "by the number of possible cross-cluster paper pairs.")
    p.box(LEFT, p.y+6, SPAN, 40, CLOUD)
    p.center(LEFT+SPAN/2, p.y-18, "similarity(A, B)   =   sum of crossing weights   /   (|A| × |B|)", 11, BOLD, TEAL)
    p.y -= 54
    p.prose("For example, suppose a paper links to one member of a two-paper cluster with weight 0.25 and "
            "has no edge to the other. We divide 0.25 by both possible pairs, giving 0.125. An omitted edge "
            "contributes zero even if the texts are similar. The sparse graph saves storage at the cost of "
            "discarding similarities that could change the order of merges.")
    p.finish([("Census", EVIDENCE+"manifest.json"), ("Encoder record", EVIDENCE+"embedding-info.json"),
              ("Graph inputs", EVIDENCE+"umap-3d.json"), ("Graph builder", WEB+"src/atlas/hierarchy_tree.py")])


def cuts(p, s):
    fit, first = s.tree["fit"], s.tree["first"]
    ancestor, _, parent, children = s.branch
    p.heading("2.1   A resolution is a cut through the tree")
    p.prose(f"ParHAC [2] processes similar edge weights in randomized parallel rounds. We used the Google "
            f"implementation [4] with ε = {fit['epsilon']} and no positive stopping threshold. It documents "
            f"a factor (1 + ε)² = {(1+fit['epsilon'])**2:.2f} between the best available similarity and that of a "
            "chosen merge. We did not measure this ratio. It gives no bound on agreement with a dense graph, "
            "with another run or with a human classification.")
    p.prose(f"Start with N individual papers. Each valid merge replaces two active groups by their union. "
            f"Since the groups are disjoint, this preserves coverage and reduces the number of groups by one. "
            f"After N − k merges there are exactly k groups. Every finer group lies wholly within one coarser "
            f"group. The graph had one connected component and {fit['merges']:,} merges, so all integer cuts "
            f"from one to {s.n:,} are reachable.")
    p.heading("2.2   An observed split")
    p.branch(s)
    p.caption(f"Figure 3. Part of the released tree. Opening the highlighted branch #{parent['node']} reveals "
              f"its two children at global cut k = {s.view['drill']['k']}. Counts are unfiltered. Edges show "
              "parentage. Line length carries no similarity information.")
    p.prose(f"The parent and one child both read “{parent['name']}” despite covering {ancestor['papers']:,} "
            f"and {parent['papers']:,} papers respectively. The latter splits into “{children[0]['name']}” and "
            f"“{children[1]['name']}”. These labels illustrate how a short name can obscure diversity. Use "
            "numeric node IDs to follow branches or join tables.")
    p.heading("2.3   Replaying a cut as the reader zooms")
    p.prose(f"The first export applied {s.n-first['groups']:,} merges to obtain {first['groups']:,} clusters. "
            "The export checks row order, unique paper IDs and cluster sizes. Children must be active before a "
            "merge consumes them. Replaying the recorded order preserves this condition even when scores tie "
            "or a later similarity exceeds an earlier one.")
    broad = sum(row["on_map"] for row in s.view["tree"]["rows"])
    p.prose(f"At zoom factor z, the viewer rounds {broad} × z² to the nearest integer and limits the result "
            f"to the range {broad}–{s.k:,}. Doubling the scale thus asks for four times as many clusters before "
            "the cap, as the visible area of the plane falls by a factor of four. Selecting a branch jumps to "
            "the cut where that specific parent first splits.")
    p.finish([("Tree fit", FIT), ("ParHAC adapter", WEB+"scripts/parhac/atlas_parhac.cc"),
              ("Recorded branch", EVIDENCE+"public-multiscale-home-verification.json"),
              ("Zoom rule", WEB+"src/atlas/full_web/hierarchy.js"),
              ("Reconstruct any cut", WEB+"docs/hierarchy-export.md")])

def resolution(p, s):
    trials = s.pilot["trials"]
    chosen = next(t for t in trials if t["groups"] == s.k)
    fastest = min(trials, key=lambda t: t["seconds_per_accepted"])
    limit = 1.25 * fastest["seconds_per_accepted"]
    p.heading("3.1   What changes when a branch splits?")
    p.prose(f"At {trials[0]['groups']:,} clusters the median group contained "
            f"{trials[0]['sizes_p05_p25_p50_p75_p95'][2]:,.0f} papers. At {s.k:,} clusters it contained "
            f"{chosen['sizes_p05_p25_p50_p75_p95'][2]:,.0f}. Both cuts include all papers. To decide how far "
            "automatic zoom should go, we asked whether groups were large enough to illustrate, whether their "
            "names distinguished adjacent branches and how quickly names could be generated.")
    p.size_plot(trials)
    p.caption("Figure 4. Each group contributes once to the size distribution. The horizontal axis is logarithmic. "
              "The table below instead counts the fraction of papers in groups with at least ten members.")
    p.heading("3.2   The decision rule")
    p.prose("We required at least 90% of papers to have nine or more cluster mates and the lower bound of the "
            "95% matching interval to exceed 50%. We chose the finest cut within 25% of the fastest qualifying "
            "time per accepted name. The rule sets a practical limit for this interface.")
    p.table(["Clusters", "In groups ≥10", "Qwen score (95% interval)", "Failures", "s / name"],
            [[f"{t['groups']:,}", f"{t['share_at_least_ten']:.2%}", _match(t["qwen"]), str(t["failed"]),
              f"{t['seconds_per_accepted']:.3f}"] for t in trials], height=21)
    p.caption(f"Table 1. Selection stage. Each cut used {chosen['pairs']:,} pairs of groups, sampled with seed "
              f"{chosen['seed']}. Failures count "
              "rejected names after normal retries. Time includes validation and retries and excludes startup, "
              "evidence preparation and cached results. The technical supplement reports every control.")
    p.prose(f"All tested cuts passed the size and matching requirements. The fastest was {fastest['groups']:,} "
            f"at {fastest['seconds_per_accepted']:.3f} seconds per accepted name, giving a limit of "
            f"{limit:.3f} seconds. The {s.k:,} cut qualified at {chosen['seconds_per_accepted']:.3f} seconds. "
            f"The two finer candidates exceeded the limit despite higher matching scores.")
    p.heading("3.3   The consequence for readers")
    p.prose(f"Automatic zoom stops at {s.k:,} clusters. The manual slider continues through "
            f"{s.tree['first']['groups']:,} to individual papers. Finer internal nodes use terms extracted from "
            "member titles. A leaf displays the paper title. Changing resolution follows the same merge history.")
    p.finish([("Decision protocol", WEB+PROTOCOL), ("Pilot measurements", TRIALS),
              ("Scoring code", WEB+"src/atlas/hierarchy_eval.py"), ("All controls", SUPPLEMENT)])


def naming(p, s):
    a = s.audit
    p.heading("4.1   Separating membership from naming")
    p.prose(f"Local Qwen3.5-4B [5] received up to three phrases and {MAX_EXAMPLES} titles per cluster. A retry "
            f"added abstract excerpts. From up to {MEMBER_SAMPLE} members we ranked examples by similarity to the "
            "mean term vector and phrases by frequency weighted for rarity. We required two to seven words "
            "and two to four distinct references to supplied examples. These checks cannot certify meaning.")
    p.prose(f"We paired consecutive clusters in a left-to-right tree traversal. A pair need not share an immediate "
            f"parent. The audit at {s.k:,} excluded {a['sampling']['overlap']:,} pairs overlapping any sampled "
            f"selection branch. With seed {a['seed']}, we drew {a['pairs']} of {a['sampling']['eligible']:,} "
            "eligible pairs. Each trial excluded one text per group and its exact duplicates from its naming "
            "examples, vocabulary and phrase counts. Some final audit texts entered earlier vocabulary samples. "
            "All papers contributed to the graph.")
    p.heading("4.2   Matching labels on fresh pairs")
    p.prose("We fit term frequency and inverse document frequency (TF–IDF) weights [6] on withheld titles "
            "and abstracts. A text earned one point if its own label had higher cosine similarity than the "
            "alternative, half for a tie and zero for a loss or missing own label. A missing alternative had "
            "zero similarity. We averaged the two scores per pair, then across pairs. This adapts topic intrusion "
            "[7], where an evaluator identifies a topic that does not belong.")
    p.intervals(a)
    p.caption("Figure 5. Means and 95% percentile intervals from 2,000 resamples of whole pairs with a fixed vocabulary, "
              "tree and predictions. The line marks 50%. All methods used the same withheld texts.")
    p.prose(f"Qwen scored {a['qwen']['mean']:.2%}, above the shuffled mean of {a['permuted']['mean']:.2%}. "
            f"Extracted terms scored {a['keywords']['mean']:.2%}. Across {2*a['pairs']} Qwen decisions there "
            f"were {a['qwen']['ties']} ties and {a['qwen']['missing']} missing own names. Word matching rewards "
            "literal overlap and can miss accurate paraphrases. These intervals describe each score separately. "
            "They do not test a difference between Qwen and terms. Murray et al. [8] discuss why a reader "
            "may find a descriptive phrase easier to understand even when a keyword matches directly.")
    p.heading("4.3   The first recorded audit pair")
    for row in a["examples"][:2]:
        title_text = row["excerpt"].splitlines()[0]
        p.prose(f"“{title_text}”", size=11.5, gap=1)
        p.prose(f"Qwen   {row['name']}     /     Terms   {row['terms']}", size=9, face=SANS, color=TEAL, gap=7)
    p.caption("Examples follow the saved sample order. Terms retain repetitions from overlapping phrases. "
              "Matching used the complete title and abstract.")
    p.finish([("Audit and examples", AUDIT), ("Naming evidence", WEB+"src/atlas/hierarchy_evidence.py"),
              ("Vocabulary replay", EVIDENCE+"verification-holdouts.json"),
              ("Model and prompts", WEB+"docs/hierarchy-naming.md"), ("Selection scores", TRIALS)])


def subjects(p, s):
    d = s.diagnostic
    cut = d["endpoint"]
    h, base = s.matched["hierarchy"], s.matched["hdbscan"]
    prev = s.display["metrics"]
    p.heading("5.1   A check on complete assignment")
    p.prose(f"The earlier density-based method, HDBSCAN [9], extracted a flat partition from a hierarchy of "
            f"dense regions in a separate ten-dimensional UMAP space. "
            f"It assigned {base['papers']:,} papers ({base['papers']/s.n:.2%}) and left "
            f"{prev['unassigned']:,} outside its selected clusters. A cut through our connected tree covers "
            "every paper by construction. A weakly related paper still receives a group. We therefore checked "
            "how often cluster mates share an arXiv subject, using tags withheld from fitting.")
    p.prose(f"Of {s.n:,} papers, {cut['tagged']:,} ({cut['tagged_fraction']:.2%}) carry recognized tags. "
            "We counted unordered pairs of tagged papers inside each cluster and pooled the counts. A pair "
            "agrees if the two tag sets intersect. The control permutes whole tag sets among tagged papers "
            f"with seed {d['seed']}, preserving cluster membership.")
    p.table(["Population and method", "Shared pairs", "All pairs", "Agree", "Shuffled"],
            [[label, f"{r['tag_agreement']['shared']:,}", f"{r['tag_agreement']['pairs']:,}",
              f"{r['tag_agreement']['fraction']:.2%}", f"{r['shuffled_tag_agreement']['fraction']:.2%}"]
             for label, r in (("Full · hierarchy", cut), ("Assigned · hierarchy", h), ("Assigned · HDBSCAN", base))],
            height=22)
    p.caption(f"Table 2. The full row uses {s.k:,} clusters. The last two rows compare the same "
              f"{base['papers']:,} papers, including {base['tagged']:,} tagged papers, with "
              f"{base['groups']:,} represented groups per method. Only these two rows match the population.")
    p.heading("5.2   Why the two denominators differ")
    p.prose(f"To match the HDBSCAN count we cut the full tree at {s.matched['cut_k']:,} groups and restricted "
            f"it to assigned papers. The largest remaining group contained {h['largest']:,} papers versus "
            f"{base['largest']:,} for HDBSCAN. A group with m tagged papers contributes m(m − 1)/2 pairs. "
            "Larger groups thus have greater influence, and individual papers recur in many comparisons.")
    p.prose(f"On this matched set the hierarchy scored {h['tag_agreement']['fraction']:.2%} against "
            f"{base['tag_agreement']['fraction']:.2%} for HDBSCAN. The two partitions produce different "
            "sets of pairs. These descriptive results cannot isolate the effect of the linkage rule.")
    support = d["support"]
    p.heading("5.3   How much local evidence supports a group?")
    p.support(support)
    p.caption(f"Figure 6. Number of papers by how many of their {support['neighbors']} nearest embedding "
              f"neighbors share their group at k = {s.k:,}. Mean support is {support['mean_fraction']:.2%}. "
              f"The {support['histogram'][0]:,} papers at zero illustrate why full coverage need not imply "
              "strong local support. This measure reuses fitting edges and cannot estimate correctness.")
    p.finish([("Subject counts and support", AUDIT), ("Comparison code", WEB+"src/atlas/hierarchy_subjects.py"),
              ("Original assignments", EVIDENCE+"display-seed.json")])

def robustness(p, s):
    pilot = s.tree["pilot"]
    one, two = pilot["runs"]
    p.heading("6.1   Replaying a fit and repeating a fit")
    p.prose("The saved merge order fixes the membership of every cut. A new parallel fit can resolve near-ties "
            "differently. Before the full run we repeated ParHAC on the same induced subgraph, sampled without "
            f"replacement with seed {pilot['sample_seed']}. Removing the other papers left {one['papers']:,} "
            f"vertices, {one['directed_entries']//2:,} edges and {one['components']:,} components. None of "
            "these disconnected components were artificially joined.")
    p.table(["Pilot cut", "Merges per run", "Adjusted Rand index"],
            [[f"{int(groups):,} groups", f"{one['papers']-int(groups):,}", f"{score:.6f}"]
             for groups, score in pilot["adjusted_rand_by_groups"].items()])
    p.caption("Table 3. Agreement between partitions of the same induced sample, corrected for chance [10]. "
              "A value of one denotes identical partitions up to renaming. These estimates concern the smaller "
              "graph and cannot establish stability on the full catalog.")
    p.prose(f"The two native runs took {one['elapsed_seconds']:.2f} and {two['elapsed_seconds']:.2f} seconds. "
            f"For the main study we kept the first structurally valid full fit. The pilot sampled "
            f"{one['papers']:,} papers. The first release instead grouped all {s.n:,} papers into "
            f"{s.tree['first']['groups']:,} clusters.")
    p.heading("6.2   Screen distance answers a different question")
    m, alt = s.display["metrics"], s.display["pca_ablation"]
    p.prose("The display study compared the ten nearest papers on screen with the ten nearest in the embedding "
            "space, excluding the query. Recall is the overlap divided by ten, averaged across papers. Uniform "
            "Manifold Approximation and Projection (UMAP) [11] and principal component analysis (PCA) place "
            "points in a plane. The hierarchy uses the original "
            "graph even when the reader switches projections.")
    p.table(["Display projection", "Recall at ten", "Assignment method", "Clusters"],
            [["UMAP", f"{m['umap_recall']:.2%}", "UMAP + HDBSCAN", f"{m['clusters']:,}"],
             ["PCA", f"{m['pca_recall']:.4%}", "UMAP + HDBSCAN", f"{m['clusters']:,}"],
             ["Shuffled positions", f"{m['shuffled_recall']:.6%}", "UMAP + HDBSCAN", f"{m['clusters']:,}"],
             ["PCA", f"{m['pca_recall']:.4%}", "Ten PCs + HDBSCAN", f"{alt['clusters']:,}"]])
    p.caption(f"Table 4. Earlier display study, seed {m['seed']}. The first three rows keep the original density "
              "clusters fixed. The last row changes the clustering input and leaves PCA screen coordinates fixed.")
    p.prose(f"The ten-component PCA ablation left {alt['unassigned_fraction']:.2%} unassigned and reached "
            f"{alt['tag_agreement']['fraction']:.2%} shared-subject agreement. Its different group count rules "
            "out a direct comparison with Table 2. Low screen recall is one reason the interface lists original "
            "embedding neighbors alongside a paper.")
    seeds = s.schedule["sensitivity_seeds"]
    p.prose(f"The original preregistration compares UMAP and PCA across seeds {m['seed']}–{seeds[-1]}. "
            f"Seeds {seeds[0]}–{seeds[-1]} remain deferred. The planned cross-seed interval is unavailable. "
            "The multiscale analysis was specified later and changes no registered decision.")
    p.finish([("Stability pilot", FIT), ("Display report", PROJECTION), ("Preregistration", WEB+"reports/all/preregistration.md"),
              ("Seed schedule", EVIDENCE+"seed-schedule.json")])


def discussion(p, s):
    fit, names = s.tree["fit"], s.names
    settings = names["identity"]["settings"]
    p.heading("7.1   What the reader can infer")
    p.prose("For browsing, the main gain is continuity. A reader can inspect a large branch, follow a smaller "
            "topic and return to the same parent. The tree orders siblings by the sum of likes on matching "
            "papers. Applying a date, subject or likes filter can change that order while preserving membership. "
            "Likes describe platform attention and play no role in the evidence for scientific quality.")
    p.prose("Two results argue for caution. The original density clusters had greater subject agreement on the "
            "assigned intersection. Extracted terms had a slightly higher lexical score than generated names. "
            "Neither metric tells us whether a researcher finds a useful paper more quickly. A direct test could "
            "give readers the same search tasks under different navigation methods and measure successful retrieval.")
    p.heading("7.2   Computing time and production labels")
    p.table(["Stage", "Work completed", "Elapsed time"],
            [["ParHAC, native CPU", f"{fit['merges']:,} merges", f"{fit['elapsed_seconds']:.2f} s"],
             ["Fit invocation", "Checks, fit and first export", f"{s.tree['wall_seconds']:.2f} s"],
             ["Production naming", f"{names['count']:,} validated names", f"{names['seconds']/3600:.2f} h"]])
    p.caption(f"Table 5. The native run is part of the fit invocation. Its peak resident memory was "
              f"{fit['peak_rss_kib']/2**20:.2f} GiB. Stages reuse existing embeddings and neighbors. The native "
              "timing excludes their construction. Elapsed times describe this run and need not transfer to other hardware.")
    p.prose(f"The selected cut had {s.k:,} active groups and no singletons. Its {s.k-1:,} earlier branch "
            f"points also needed names, giving {names['count']:,} distinct nodes. The pilot projected "
            f"{s.pilot['production_hours']:.2f} hours from measured throughput. The projection excluded "
            "evidence preparation and additional production retries. The table gives measured times.")
    gpu = names["gpu"].splitlines()[-1].split(",")[0]
    p.prose(f"Local inference used an {gpu}, the Q4_K_M weights [5], {settings['slots']} concurrent slots of "
            f"{settings['context']:,} tokens and thinking disabled. For production, a post hoc amendment "
            "permitted up to three further attempts after the first three failed. These "
            f"constrained retries recovered {names['recovered']:,} names. All comparison "
            "scores retain the original failures. The naming audit does not evaluate these additional retries.")
    p.heading("7.3   Limits and conclusion")
    p.prose("One encoder, one neighbor-list width and one full-catalog fit define the released tree. A sparse "
            "graph can suppress distant connections. Subject tags are incomplete and cross disciplinary "
            "boundaries. A disjoint audit checks naming at the selected cut, leaving broad ancestors and much finer "
            "term labels unevaluated. Human review of repeated names and papers with weak support remains important.")
    p.prose(f"The release provides one complete path for each of {s.n:,} papers. The pilot supports a practical "
            f"automatic limit of {s.k:,} clusters for this setup. Researchers needing a different level can replay "
            "the same tree and inspect its members without another model run.")
    p.finish([("Model records", EVIDENCE+"posthoc-hierarchy-names.json"), ("Retry amendment", WEB+PROTOCOL),
              ("Label validation", WEB+"src/atlas/hierarchy_production.py"), ("Map guide", GUIDE)])


def references(p, s):
    """Make every reference clickable and retain stable, inspectable primary evidence."""
    fit = s.tree["fit"]
    weights = s.names["identity"]["settings"]
    refs = [
        ("Waltman & van Eck (2012). A new methodology for constructing a publication-level classification system of science.",
         "https://arxiv.org/abs/1203.0532"),
        ("Dhulipala, Eisenstat, Łącki, Mirrokni & Shi (2022). Hierarchical Agglomerative Graph Clustering in Poly-Logarithmic Depth. NeurIPS.",
         "https://arxiv.org/abs/2206.11654"),
        ("OpenAI. Text embedding model, text-embedding-3-large. Model documentation.",
         "https://developers.openai.com/api/docs/models/text-embedding-3-large"),
        (f"Google Graph Mining. ParHAC implementation, revision {fit['graph_mining'][:12]}. Approximation and stopping rules.",
         f"https://github.com/google/graph-mining/blob/{fit['graph_mining']}/in_memory/clustering/hac/parhac.h#L50-L69"),
        (f"Qwen team. Qwen3.5-4B. Local quantized weights from Unsloth, revision {weights['revision'][:12]}.",
         f"https://huggingface.co/{weights['model']}/tree/{weights['revision']}"),
        ("Scikit-learn. TfidfVectorizer. Default word tokenization, inverse document frequencies and normalization.",
         "https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html"),
        ("Bhatia, Lau & Baldwin (2018). Topic Intrusion for Automatic Topic Model Evaluation. EMNLP.",
         "https://aclanthology.org/D18-1098/"),
        ("Murray, Ni, Gu & Hubbard (2025). Using language models to label clusters of scientific documents.",
         "https://arxiv.org/abs/2511.02601"),
        ("McInnes, Healy & Astels (2017). hdbscan. Hierarchical density based clustering. Journal of Open Source Software.",
         "https://doi.org/10.21105/joss.00205"),
        ("Scikit-learn. Adjusted Rand index for comparing partitions.",
         "https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html"),
        ("McInnes, Healy & Melville (2018). UMAP. Uniform Manifold Approximation and Projection for Dimension Reduction.",
         "https://arxiv.org/abs/1802.03426"),
    ]
    p.heading("8.1   Data and reproducibility")
    p.prose(f"Use the {SNAPSHOT} snapshot and release {s.release['revision'][:12]}. The paper table and "
            "graph arrays were verified against published hashes and ordered IDs. The fit relied on the earlier "
            "embedding verification and neighbor audit. It did not rehash the local matrix or recompute distances.")
    p.prose("For a cut at k clusters, read manifest.json, paths.parquet and merges.parquet. The reader verifies "
            "checksums and row order. It returns a stable paper ID, the active node ID and its size. The export "
            f"checked cuts at {', '.join(f'{k:,}' for k in s.export['verified_cuts'])} clusters. Original "
            "paper titles and abstracts remain credited to their authors.")
    p.table(["Released file", "Contents", "Size (MiB)"],
            [[name, detail, f"{s.export['files'][name]['bytes']/2**20:.2f}"] for name, detail in (
                ("merges.parquet", "Ordered merges and child IDs"),
                ("paths.parquet", "Paper IDs and preset paths"),
                (s.tree["first"]["file"], "First partition and group sizes"),
                ("names.parquet", "Automatic names and evidence IDs"))])
    p.caption("Table 6. Selected files in the release. The manifest includes their SHA-256 checksums. "
              "The manuscript itself requires only published records and the map image in the repository.")
    p.prose(f"Offline build     uv run atlas build --snapshot {SNAPSHOT} --paper-only", size=9.4, face=SANS, color=TEAL)
    p.heading("8.2   References")
    for number, (text, url) in enumerate(refs, 1):
        top = p.y
        p.label(LEFT, top, f"[{number}]", 9.2, BOLD, TEAL)
        p.saveState()
        p.translate(28, 0)
        p.prose(text, size=10.6, gap=5, width=SPAN-28)
        p.restoreState()
        p.linkURL(url, (LEFT, p.y+14, LEFT+SPAN, top+10))
    p.finish([("Release manifest", s.release["manifest"]), ("Rebuild guide", BUILD), ("Study protocol", WEB+PROTOCOL),
              ("Model card", "https://huggingface.co/Qwen/Qwen3.5-4B"), ("Neighbor audit", EVIDENCE+"neighbor-audit.json")])
