"""Generate the PDF from measured results. Bibliographic source links are included at the point of use."""
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from matplotlib import get_data_path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak
from .io import GITHUB, HUB
from .editions import above_threshold, edition_path


AUTHOR = "Libor “Burny” Burian"
AFFILIATION = "Hypercurious Lab"
EMAIL = "burian.lib@gmail.com"
PLAN = GITHUB + "/blob/main/reports/posthoc/2026-12-18-audit-analyses.md"
# Numbered bibliography shared by every edition's paper; each entry was checked against its source on 19 December 2026.
REFERENCES = (
    ("McInnes, Healy & Melville (2018). UMAP: Uniform Manifold Approximation and Projection for Dimension Reduction. arXiv:1802.03426", "https://arxiv.org/abs/1802.03426"),
    ("McInnes, Healy & Astels (2017). hdbscan: Hierarchical density based clustering. JOSS 2(11):205", "https://doi.org/10.21105/joss.00205"),
    ("Lee & Verleysen (2009). Quality assessment of dimensionality reduction: rank-based criteria. Neurocomputing 72:1431–1443", "https://doi.org/10.1016/j.neucom.2008.12.017"),
    ("Lee & Verleysen (2010). Scale-independent quality criteria for dimensionality reduction. Pattern Recognition Letters 31:2248–2257", "https://doi.org/10.1016/j.patrec.2010.04.013"),
    ("Lee, Renard, Bernard, Dupont & Verleysen (2013). Type 1 and 2 mixtures of Kullback–Leibler divergences as cost functions in dimensionality reduction based on similarity preservation. Neurocomputing 112:92–108", "https://doi.org/10.1016/j.neucom.2012.12.036"),
    ("Venna, Peltonen, Nybo, Aidos & Kaski (2010). Information retrieval perspective to nonlinear dimensionality reduction for data visualization. JMLR 11:451–490", "https://www.jmlr.org/papers/v11/venna10a.html"),
    ("Kobak & Berens (2019). The art of using t-SNE for single-cell transcriptomics. Nature Communications 10:5416", "https://doi.org/10.1038/s41467-019-13056-x"),
    ("Kobak & Linderman (2021). Initialization is critical for preserving global data structure in both t-SNE and UMAP. Nature Biotechnology 39:156–157", "https://doi.org/10.1038/s41587-020-00809-z"),
    ("Huang, Wang, Rudin & Browne (2022). Towards a comprehensive evaluation of dimension reduction methods for transcriptomic data visualization. Communications Biology 5:719", "https://doi.org/10.1038/s42003-022-03628-x"),
    ("Poličar, Stražar & Zupan (2024). openTSNE: a modular Python library for t-SNE dimensionality reduction and embedding. Journal of Statistical Software 109(3)", "https://doi.org/10.18637/jss.v109.i03"),
    ("Grootendorst (2022). BERTopic: Neural topic modeling with a class-based TF-IDF procedure. arXiv:2203.05794", "https://arxiv.org/abs/2203.05794"),
    ("Murray, Ni, Gu & Hubbard (2025). Using language models to label clusters of scientific documents. arXiv:2511.02601", "https://arxiv.org/abs/2511.02601"),
    ("Lones (2021, revised 2024). How to avoid machine learning pitfalls: a guide for academic researchers. arXiv:2108.02497", "https://arxiv.org/abs/2108.02497"),
    ("OpenAI. Vector embeddings guide (text-embedding-3-large)", "https://developers.openai.com/api/docs/guides/embeddings"),
    ("OpenAI. GPT-6 Luna model page", "https://developers.openai.com/api/docs/models/gpt-6-luna"),
    ("alphaXiv. OpenAPI specification", "https://api-dev.alphaxiv.org/api.json"),
)


def pct(v):
    if v is not None and 0 < abs(v) < .01:
        return f"{100 * v:.3g}%"
    return "n/a" if v is None else f"{100*v:.2f}%"


def byline(date, audit=None):
    """Author, affiliation, contact and census date, plus the audit revision date when one exists."""
    return f"{AUTHOR} · {AFFILIATION} · {EMAIL} · {date}" + (f" · revised after an independent audit, {audit}" if audit else "")


def audit_date(found):
    """Keep the original observation date separate from the manuscript correction date."""
    stats = (found or {}).get("stats")
    return max(datetime.fromisoformat(stats["created_at"]).date(), datetime(2026, 12, 31).date()).strftime(
        "%d %B %Y") if stats else None


def ai_statement(audit=None):
    text = "A human provided the exact specification. OpenAI Codex wrote the codebase and this paper to execute it."
    if audit:
        text += f" The independent statistical review led to manuscript corrections on {audit}."
    return text + " Human cleanup and rewriting are in progress."


def related_work(p, link):
    """Place the atlas among standard projection, evaluation and topic-labeling work."""
    p("Related work","Sub")
    p("UMAP builds a weighted k-nearest-neighbor graph and optimizes a low-dimensional layout against it [1]; HDBSCAN extracts stable density clusters and leaves sparse points unassigned [2]. "
      "The fidelity statistic used here, the share of each point's K nearest original-space neighbors that remain among its K nearest displayed neighbors, is the rank-based quality measure Q_NX(K) of Lee and Verleysen [3]. "
      "Under exchangeable random ranks, the expected score is K/(N−1) [4]. The rescaled R_NX(K) has expectation 0 at chance and equals 1 for perfect retention [5]. "
      "With equal neighborhood sizes Q_NX(K) is also the mean precision and recall of the information-retrieval view of visualization [6]. "
      "Single-cell studies report kNN preservation at k = 10 [7] and k = 5 [9]. Huang et al. found high local retention with t-SNE [9]. "
      "Kobak and Linderman showed that initialization can strongly affect global structure in both methods [8]. "
      "Topic pipelines that embed documents, reduce them with UMAP and cluster with HDBSCAN include BERTopic, which ranks terms with a class-based TF–IDF [11], "
      "and Murray et al., who label clusters of scientific documents with language models and count duplicate and vague labels [12].")


def references(p, link):
    p("References","Sub")
    for number, (text, url) in enumerate(REFERENCES, 1):
        p(f"[{number}] {escape(text)}. " + link(url, url), "CaptionText")


def posthoc_section(p, table, link, found, n):
    """Exploratory analyses added by the audit, read from posthoc-*.json; nothing is written when none exist."""
    if not found:
        return
    p("Post-hoc audit analyses (exploratory)","Sub")
    p("An independent audit added these analyses after the registered results were public, so they are exploratory and change no registered decision. "
      "Q_NX(10) is the registered recall at 10. R_NX(10) = ((N−1)·Q_NX − 10)/(N−11) has expectation 0 under exchangeable random ranks [5]. "+link(PLAN,"Post-hoc plan"))
    stats = found.get("stats")
    if stats:
        u, pc, sh, chance = stats["umap"], stats["pca"], stats["shuffled_against_chance"], stats["chance_q_nx"]
        text = (f"With N = {n:,} the chance level is {pct(chance)}. Mean R_NX(10) was {u['mean_r_nx']:.4f} for UMAP and {pc['mean_r_nx']:.4f} for PCA. "
                f"The shuffled control matched {sh['matched']:,} of {sh['slots']:,} neighbor slots against {sh['expected']:,.1f} expected by chance. "
                "Each list samples IDs without replacement and all queries share a permutation within a seed. "
                "This dependence invalidates the archived slot-wise binomial test. "
                + link("https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.hypergeom.html", "Sampling without replacement") + ". ")
        if "sign_test" in stats:
            sign, check = stats["sign_test"], stats["recall_check"]
            text += (f"UMAP retained more than PCA at {sign['umap_wins']} of {sign['seeds']} untied seeds (two-sided sign test p = {sign['p_two_sided']:.4f}). "
                     "This exploratory test assumes independent fair signs under the null and has no multiple-testing adjustment. "
                     f"Brute-force scikit-learn search reproduced seed-42 recall ({pct(check['umap']['recomputed'])} for UMAP, {pct(check['pca']['recomputed'])} for PCA), "
                     "and SciPy reproduced the registered interval " + ("exactly. " if stats['interval_check']['max_abs_difference'] == 0
                                                                     else f"to within {stats['interval_check']['max_abs_difference']:.1e}. "))
        names = stats["names"]
        text += (f"{names['outside_2_to_7_words']} of {names['topics']:,} topic names fell outside the requested two to seven words, "
                 f"and {names['topics_sharing_a_name']} topics shared a name with another topic; the code validates cited paper IDs, not word counts or uniqueness.")
        p(text)
    tsne = found.get("tsne")
    if tsne:
        d = tsne["tsne_minus_umap"]
        table([["Layout (seeds)", "Mean Q_NX(10)", "Mean R_NX(10)"],
               [f"t-SNE ({len(tsne['tsne']['q_nx'])})", pct(tsne["tsne"]["mean_q_nx"]), f"{tsne['tsne']['mean_r_nx']:.4f}"],
               [f"UMAP ({len(tsne['umap']['q_nx'])})", pct(tsne["umap"]["mean_q_nx"]), f"{tsne['umap']['mean_r_nx']:.4f}"],
               ["PCA (deterministic)", pct(tsne["pca"]["mean_q_nx"]), f"{tsne['pca']['mean_r_nx']:.4f}"]], [56, 40, 40])
        p(f"t-SNE baseline (openTSNE, perplexity 30, cosine, PCA initialization [10]). t-SNE minus UMAP was {100*d['difference']:.2f} percentage points "
          f"(nominal Welch 95% interval {100*d['ci95'][0]:.2f} to {100*d['ci95'][1]:.2f}). The interval assumes independent samples despite shared seed numbers. "
          "Like UMAP, t-SNE uses local relationships when fitting the layout. Neither method directly optimizes this recall score.", "CaptionText")
    clusters = found.get("clusters")
    if clusters:
        m, reg = clusters["mean_shared"], clusters["registered_hdbscan"]
        p(f"Topics at matched granularity. The registered ablation compares {reg['primary_clusters']} primary topics with {reg['ablation_clusters']} PCA clusters "
          f"({pct(reg['primary'])} against {pct(reg['ablation'])} shared subject). Coverage and cluster sizes change which pairs contribute. "
          f"With k-means at k = {clusters['parameters']['k']} in both spaces and every paper assigned, mean agreement was {pct(m['umap_10d'])} on 10D UMAP "
          f"and {pct(m['pca_10'])} on 10 principal components. UMAP was higher in {clusters['umap_wins']} of {len(clusters['fits']['umap_10d'])} runs "
          f"with {clusters['parameters']['n_init']} initializations each. Cluster sizes may still differ.")
    subsample = found.get("subsample")
    if subsample:
        rows = [["Papers (nested subsets)", "Mean Q_NX(10)", "Mean R_NX(10)", "Chance"]]
        rows += [[f"{int(size):,}", pct(v["mean_q_nx"]), f"{v['mean_r_nx']:.4f}", pct(v["chance_q_nx"])] for size, v in subsample["sizes"].items()]
        table(rows, [46, 36, 36, 30])
        steps = "; ".join(f"{s['smaller']:,} to {s['larger']:,}: {100*s['difference']:.2f} pp (Welch 95% {100*s['ci95'][0]:.2f} to {100*s['ci95'][1]:.2f})"
                          for s in subsample["size_steps"])
        e, pop = subsample["epoch_control"], subsample["population_control"]["control_minus_subset"]
        p(f"Corpus size within one population: subsets of the {subsample['population_papers']:,}-paper edition, each with its own exact graph and 200 UMAP epochs, seeds 42–44. "
          f"Smaller minus larger retention: {steps}. "
          f"The {e['papers']:,}-paper edition ({e['snapshot']}) at 200 epochs retained {pct(e['at_200_epochs']['mean_q_nx'])} against {pct(e['registered_500_epochs']['mean_q_nx'])} at its registered 500 "
          f"(difference {100*e['difference_200_minus_500']['difference']:.2f} pp). At equal size and epochs, that edition minus the random subset was "
          f"{100*pop['difference']:.2f} pp (Welch 95% {100*pop['ci95'][0]:.2f} to {100*pop['ci95'][1]:.2f}). "
          "The subsets are nested within each seed and the comparisons reuse seeds. Treat these historical bounds as descriptive. "
          "The population comparison also changes UMAP graph ranking precision from single in the earlier edition to double in the subsets. "
          + link(GITHUB + "/blob/main/src/atlas/posthoc.py", "Subset construction") + ". "
          + link("https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html", "Welch intervals assume independent samples") + ".", "CaptionText")
    epochs = found.get("epochs")
    if epochs and not subsample:
        diff = epochs["difference_200_minus_500"]
        p(f"Epoch budget. With the registered graph and 200 instead of 500 UMAP epochs, mean Q_NX(10) was {pct(epochs['at_200_epochs']['mean_q_nx'])} against "
          f"{pct(epochs['registered_500_epochs']['mean_q_nx'])} (difference {100*diff['difference']:.2f} pp, Welch 95% {100*diff['ci95'][0]:.2f} to {100*diff['ci95'][1]:.2f}). "
          "The same seeds were used at both budgets. The historical Welch bounds ignore the pairing and are descriptive only.")


def paper_layout(figdir):
    """Common publication fonts and measure for the historical and full-catalog editions."""
    fonts=Path(get_data_path())/"fonts/ttf"
    for alias,name in [("AtlasSans","DejaVuSans.ttf"),("AtlasSerif","DejaVuSerif.ttf"),("AtlasBold","DejaVuSans-Bold.ttf")]:
        pdfmetrics.registerFont(TTFont(alias,str(fonts/name)))
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="PaperTitle",fontName="AtlasSerif",fontSize=26,leading=32,textColor=colors.HexColor("#143f35"),spaceAfter=9))
    styles.add(ParagraphStyle(name="SectionTitle",fontName="AtlasSerif",fontSize=20,leading=25,spaceAfter=9,textColor=colors.HexColor("#143f35")))
    styles.add(ParagraphStyle(name="Sub",fontName="AtlasBold",fontSize=10.4,leading=13,spaceBefore=6,spaceAfter=3,textColor=colors.HexColor("#245646")))
    styles.add(ParagraphStyle(name="Copy",fontName="AtlasSans",fontSize=9.0,leading=13.3,spaceAfter=6))
    styles.add(ParagraphStyle(name="CaptionText",fontName="AtlasSans",fontSize=8,leading=11,spaceAfter=6,textColor=colors.HexColor("#435b50")))
    story=[]
    def p(value,style="Copy"): story.append(Paragraph(value,styles[style]))
    def image(name,height):
        obj=Image(str(figdir/name));obj._restrictSize(166*mm,height*mm);story.append(obj)
    def table(rows,widths):
        data=[[Paragraph(escape(str(v)),styles["CaptionText"]) for v in row] for row in rows]
        obj=Table(data,colWidths=[w*mm for w in widths],hAlign="LEFT",repeatRows=1)
        obj.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#eaf1e6")),
                ("VALIGN",(0,0),(-1,-1),"TOP"),("LINEBELOW",(0,0),(-1,-1),.3,colors.HexColor("#d1d9ce")),
                ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),2)]));story.extend([obj,Spacer(1,6)])
    def link(url,title): return '<link color="#006c5b" href="'+escape(url)+'">'+escape(title)+'</link>'
    return story,p,image,table,link


def write_document(path,title,snapshot,story):
    path.parent.mkdir(parents=True,exist_ok=True)
    def footer(canvas,doc):
        canvas.setFont("AtlasSans",8);canvas.setFillColor(colors.HexColor("#51685b"))
        canvas.drawString(22*mm,12*mm,"PAPER ATLAS   /   "+snapshot)
        canvas.drawRightString(A4[0]-22*mm,12*mm,str(doc.page))
    doc=SimpleDocTemplate(str(path),pagesize=A4,leftMargin=20*mm,rightMargin=20*mm,topMargin=16*mm,bottomMargin=21*mm,
              title=title,author="Libor “Burny” Burian",invariant=1)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)


def make_paper(path,manifest,evaluation,clusters,figdir,comparison=None,budget=None,posthoc=None):
    """Report reportable units, comparators and uncertainty on fixed-layout pages, plus any post-hoc audit results."""
    story,p,image,table,link=paper_layout(figdir)
    audit=audit_date(posthoc)
    primary=evaluation["primary"];rows=evaluation["seeds"];r=rows[0];alt=evaluation["pca_ablation"]
    def avg(key):return sum(row[key] for row in rows)/len(rows)
    def pp(v):return f"{100*v:.2f}"
    threshold=manifest["threshold_exclusive"]
    protocol_dir=(Path("reports")/edition_path(threshold)).as_posix()
    n=manifest["count"];first=manifest["passes"][-2];date=datetime.fromisoformat(manifest["ended_at"]).strftime("%d %B %Y")
    title=("A semantic atlas of highly liked alphaXiv papers" if threshold==100 else
           f"A semantic atlas of alphaXiv papers with more than {threshold} likes")
    p(title,"PaperTitle")
    p(byline(date,audit),"CaptionText")
    p("Abstract","Sub")
    p(f"We collected {n:,} distinct alphaXiv paper groups with more than {threshold} public likes. We embedded their titles and available abstracts, projected them for display, and grouped them in a separate ten-dimensional space. Across {len(rows)} seeds, two-dimensional UMAP preserved {pct(avg('umap_recall'))} of each paper’s ten original neighbors on average. PCA preserved {pct(r['pca_recall'])}. The paired difference was {pp(primary['mean_difference'])} percentage points, with a 95% seed interval of {pp(primary['ci95'][0])} to {pp(primary['ci95'][1])}. At the display seed, {r['unassigned']:,} papers remained unassigned.")
    p("Motivation and contribution","Sub")
    p("A ranked feed answers which papers attracted attention. A researcher looking for related work also needs to know which papers discuss similar ideas and how much a two-dimensional view distorts those relationships. This release combines a verified selection boundary, source-space recommendations and inspectable topic labels in a downloadable atlas. The contribution is the audited collection and evaluation of this map.")
    if comparison:
        p(f"The two dated editions share {comparison['shared']:,} papers. The expanded corpus includes {comparison['within_added_band']:,} papers with {threshold+1}–{comparison.get('previous_threshold',100)} likes. "+link(GITHUB+f"/blob/main/results/{manifest['snapshot']}/comparison.json","Group-ID comparison"))
    related_work(p,link)
    image("atlas.png",102)
    p("Figure 1. One point represents one paper. The legend lists the largest assigned groups and the unassigned set. Distances between distant regions have no calibrated interpretation.","CaptionText")
    story.append(PageBreak())
    p("Collection and methods","SectionTitle")
    p("Census","Sub")
    if "rank_certificate" in first:
        p(f"The two accepted passes ran from {escape(manifest['started_at'])} to {escape(manifest['ended_at'])}. The global feed contained {sum(map(above_threshold,first['pages'])):,} qualifying ranks, including {first['excluded_blogs']} distinct marked external posts. Pages of {first['page_size']} initially yielded only {first['global_unique_papers']:,} distinct research papers because equal-score pages overlapped. Subject-filtered queries and other page sizes recovered the missing groups. Both independent reconstructions filled the ranks at every score and agreed on all {n:,} eligible paper IDs. {manifest['title_only']} papers needed the title-only fallback. "+link("https://api-dev.alphaxiv.org/api.json","alphaXiv API specification")+" · "+link(f"{GITHUB}/blob/main/{protocol_dir}/collection-amendment.md","Collection amendment"))
    else:
        p(f"The two accepted passes ran between {escape(first['started_at'])} and {escape(manifest['ended_at'])}. We sorted by all-time public votes, disabled both blog flags, and removed records explicitly marked as external posts. The first accepted pass encountered {sum(map(above_threshold,first['pages'])):,} entries above the threshold, excluded {first['excluded_blogs']} marked posts and deduplicated {first['duplicates']} group occurrences. The independent pass reproduced the eligible IDs. {manifest['title_only']} papers used the title-only fallback. "+link("https://api-dev.alphaxiv.org/api.json","alphaXiv API specification"))
    p("Representation and algorithms","Sub")
    if threshold==10:
        p("The same exhaustive double-precision cosine ranking supplied the ten original recommendations and the 30-entry graph for both UMAP fits. The graph includes self in its first column. Remaining ties use sorted paper-group ID order.")
    else:
        p("The UMAP graph used single-precision vectors and included self as its first entry. The evaluation separately ranked candidates in double precision, breaking ties by paper-group ID. "+link(GITHUB+"/blob/main/src/atlas/geometry.py","Graph and evaluation code"))
    p("The text-embedding-3-large input was the title followed by a blank line and the abstract when available. The pipeline combines long inputs in token-weighted chunks of up to 8,000 tokens and normalizes the resulting vector. We excluded self from cosine recommendations. UMAP used 30 graph entries and cosine distance. Display coordinates used two dimensions and minimum distance 0.1. A separate ten-dimensional fit used minimum distance zero, followed by Euclidean excess-of-mass HDBSCAN with minimum cluster size 20 and minimum samples 5, including the point. Seed 42 determined the public map. "+" · ".join([link("https://developers.openai.com/api/docs/guides/embeddings","OpenAI embeddings"),link(GITHUB+"/blob/main/src/atlas/inference.py","Input processing"),link("https://umap-learn.readthedocs.io/en/latest/clustering.html","UMAP clustering guide"),link("https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html","HDBSCAN implementation")]))
    image("architecture.png",41)
    p("Figure 2. Display positions, group assignments and nearest-paper recommendations use three different transformations of the same hosted vectors.","CaptionText")
    p("Primary analysis","Sub")
    p("For each paper we divided the intersection of its original and displayed ten nearest neighbors by ten. This is Lee and Verleysen’s Q_NX(10) [3], reported as recall at 10. The reference neighbors describe relatedness as the embedding model measures it, not an external ground truth. We averaged across papers and calculated the UMAP minus PCA difference for seeds 42–51. The two-sided Student t interval uses seed-level differences. The shuffled-position control randomly reassigned the UMAP coordinates to paper IDs once per seed. The ablation replaced ten-dimensional UMAP with ten principal components while retaining the clustering settings. "+link(f"{GITHUB}/blob/main/{protocol_dir}/preregistration.md","Preregistered analysis")+" · "+link("https://doi.org/10.1038/s42003-022-03628-x","Huang et al. on neighborhood preservation"))
    p("Labeling","Sub")
    p("Luna received up to twelve distinctive phrases and excerpts from the seven members nearest the cluster centroid in the original vector space. The phrases come from a cluster-level TF–IDF: one- and two-word counts summed per cluster and weighted with scikit-learn’s smoothed inverse document frequency, which resembles but is not BERTopic’s class-based TF–IDF [11]. Luna was asked for a two-to-seven-word name and two to four supporting member IDs. The validator checks that the cited IDs were in the prompt and that the name has at most 100 characters; it does not check word count or uniqueness. These are generated descriptions [12]. "+link("https://arxiv.org/abs/2511.02601","Murray et al. on labeling scientific documents"))
    story.append(PageBreak())
    p("Results and controls","SectionTitle")
    table([["Projection / assignment","Recall at 10","Clusters","Unassigned","Shared subject*"],
           ["UMAP / UMAP–HDBSCAN",pct(r["umap_recall"]),r["clusters"],pct(r["unassigned_fraction"]),pct(r["tag_agreement"]["fraction"])],
           ["PCA / primary assignments",pct(r["pca_recall"]),r["clusters"],pct(r["unassigned_fraction"]),pct(r["tag_agreement"]["fraction"])],
           ["Shuffled / primary assignments",pct(r["shuffled_recall"]),r["clusters"],pct(r["unassigned_fraction"]),pct(r["tag_agreement"]["fraction"])],
           ["PCA / PCA–HDBSCAN",pct(r["pca_recall"]),alt["clusters"],pct(alt["unassigned_fraction"]),pct(alt["tag_agreement"]["fraction"])]],[56,25,19,30,36])
    p(f"Table 1. Display seed {r['seed']}. *Fraction of tagged within-cluster pairs sharing an arXiv category. The shuffled-tag control for primary assignments was {pct(r['shuffled_tag_agreement']['fraction'])}. Tags were available for {evaluation['tagged']:,} of {n:,} papers. The middle two rows reuse the primary labels to isolate changes in projection. The last row changes cluster count, coverage and the mix of pairs. These differences complicate comparisons of the two spaces.","CaptionText")
    image("comparisons.png",102)
    p("Figure 3. Panels A–C retain the assignments while changing coordinates. Panel D clusters PCA coordinates. Colors repeat across groups and do not link D to the other panels.","CaptionText")
    p("What the map loses","Sub")
    p(f"Even with the primary projection, a mean of {pct(1-avg('umap_recall'))} of the original ten neighbors fell outside the ten closest displayed points. The neighbor list exposes those relationships directly. The directional primary hypothesis was {primary['conclusion']} under the preregistered criterion.")
    if threshold in (10,20):p(f"The mean recall under shuffled paper positions was {pct(avg('shuffled_recall'))} across the same seeds.")
    story.append(PageBreak())
    p("Stability, limitations and reproducibility","SectionTitle")
    image("metrics.png",59)
    p("Figure 4. Each marker is one full-corpus run; seeds are unordered replicates, and horizontal lines mark the means. The right panel compares seeds 43–51 with seed 42 by adjusted Rand index, counting unassigned papers as one group, and by the fraction assigned in both runs. The hollow marker is seed 42, the reference.","CaptionText")
    sensitivity=rows[1:]
    p(f"Across the other seeds, adjusted Rand agreement including unassigned points ranged from {min(s['ari_all'] for s in sensitivity):.3f} to {max(s['ari_all'] for s in sensitivity):.3f}. The original and permuted subject agreement estimates pool within-cluster pairs, giving larger groups more weight. Cross-listed subjects are a coarse, incomplete external reference.")
    p("Example topics","Sub")
    leaders=sorted((g for g in clusters.values() if g.get("evidence")),key=lambda g:-g["count"])[:3]
    for g in leaders:
        evidence=" · ".join(link("https://www.alphaxiv.org/abs/"+i,i) for i in g["evidence"][:2])
        p(escape(g["name"])+f" ({g['count']} papers). "+evidence,"CaptionText")
    p("Scope and limitations","Sub")
    p(f"UMAP ran umap-learn’s default {500 if n<=10000 else 200} optimization epochs for this corpus size (500 up to 10,000 papers, 200 above), so differences between editions mix population, size and optimizer budget. Each edition has its own independent layouts. "+link("https://umap-learn.readthedocs.io/en/latest/_modules/umap/umap_.html#simplicial_set_embedding","UMAP implementation"))
    p("The census represents public feed membership during the recorded window. Likes condition selection on platform attention. Older papers, topic popularity and exposure can affect inclusion. The analysis is descriptive and transductive. The interval quantifies variation from projection seeds conditional on these inputs. It does not estimate uncertainty across future papers. Hosted model revisions may alter a fresh run, so the exact vectors and returned labels accompany the release.")
    posthoc_section(p,table,link,posthoc,n)
    p("Conclusion","Sub")
    wins = sum(row["umap_recall"] > row["pca_recall"] for row in rows)
    p(f"On this frozen corpus, two-dimensional UMAP had higher mean neighbor recall than PCA at {wins} of {len(rows)} seeds. The registered hypothesis was {primary['conclusion']}. For individual papers, the atlas also lists the original embedding-space neighbors directly.")
    tsne = (posthoc or {}).get("tsne")
    if tsne:
        t, u = tsne["tsne"]["q_nx"], tsne["umap"]["q_nx"]
        p(f"Mean neighbor recall for the exploratory comparison was {pct(sum(t)/len(t))} for t-SNE and {pct(sum(u)/len(u))} for UMAP. "
          "A comparison with PCA alone cannot establish the best layout for local neighborhoods. The registered decision remains unchanged.")
    p("Reproduction and review","Sub")
    if budget:
        p(f"Usage receipts priced at standard rates total USD {budget['estimated_usd']:.4f}. Reservations for all physical attempts total USD {budget['reserved_usd']:.4f} against the USD {budget['cap_usd']:.2f} limit. "+link(f"{GITHUB}/blob/main/results/{manifest['snapshot']}/budget.json","Cost breakdown"))
    data = f"{GITHUB}/blob/main/results/{manifest['snapshot']}"
    p("Restore the dated snapshot and run the offline build to reproduce tables, figures and the website. "
      + " · ".join([link(HUB,"Dataset and numerical artifacts"), link(GITHUB+"/blob/main/docs/reproduce.md","Instructions"),
                    link(f"{GITHUB}/blob/main/{protocol_dir}/planned-runs.md","Run matrix"),
                    link(data+"/manifest.json","Census"), link(data+"/checksums.json","Checksums"),
                    link(data+"/evaluation.json","Per-seed scores"), link(data+"/labels.json","Topic evidence")]))
    references(p,link)
    p("AI statement","Sub")
    p(ai_statement(audit),"CaptionText")
    write_document(path,title,manifest["snapshot"],story)
