"""Render the registered analysis, complete seed table, source links and author disclosure from frozen results."""
from datetime import datetime
from statistics import mean
from xml.sax.saxutils import escape

from reportlab.platypus import PageBreak

from .io import GITHUB, HUB, read_json
from .paper import (ai_statement, audit_date, byline as author_line, paper_layout, pct, posthoc_section,
                    references, related_work, write_document)
from .posthoc import load as load_posthoc

METHODS={
    "alphaXiv feed":"https://api-dev.alphaxiv.org/api.json",
    "OpenAI embeddings":"https://developers.openai.com/api/docs/models/text-embedding-3-large",
    "UMAP":"https://arxiv.org/abs/1802.03426",
    "Clustering with UMAP":"https://umap-learn.readthedocs.io/en/latest/clustering.html",
    "HDBSCAN":"https://doi.org/10.21105/joss.00205",
    "Minimum-samples convention":"https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html",
    "Neighborhood fidelity":"https://doi.org/10.1016/j.neucom.2008.12.017",
    "Cluster naming":"https://arxiv.org/abs/2511.02601",
    "GPT-6 Luna":"https://developers.openai.com/api/docs/models/gpt-6-luna",
}


def display_scores(metrics):
    """Use the same precision in dated progress reports as in the paper."""
    return (f"At display seed {metrics['seed']}, UMAP retained {pct(metrics['umap_recall'])} "
            f"of the original ten neighbors. PCA retained {pct(metrics['pca_recall'])} "
            f"and shuffled positions retained {pct(metrics['shuffled_recall'])}.")


def markdown_table(rows):
    lines=["| "+" | ".join(map(str,row))+" |" for row in rows]
    return "\n".join([lines[0],"| "+" | ".join(["---"]*len(rows[0]))+" |",*lines[1:]])


def census_note(manifest):
    """Keep the original group counts visible when a version mapping reconciled the passes."""
    if not manifest.get("resolved_group_aliases"):
        return "The two passes agreed on group membership."
    left, right = manifest["passes"]
    return (f"The passes yielded {left['raw_group_ids']:,} and {right['raw_group_ids']:,} raw group IDs. "
            f"Both contained the same {manifest['count']:,} groups after reconciling source versions "
            "with the archived alphaXiv identity records.")


def render_report(folder,out,config,*,display_at=None,input_revision=None):
    m=read_json(folder/"manifest.json")
    if display_at:
        d=read_json(folder/"display-seed.json")
        e=dict(seeds=[d["metrics"]],pca_ablation=d["pca_ablation"],tagged=d["tagged"],evaluated_at=display_at)
    else:
        e=read_json(folder/"evaluation.json")
    budget=read_json(folder/"batch-spend.json")
    cost=read_json(folder/"cost-preflight.json")
    audit=read_json(folder/"neighbor-audit.json")
    names=read_json(folder/"labels.json")
    found=load_posthoc(folder)
    audited=audit_date(found)
    rows=e["seeds"]
    r,alt=rows[0],e["pca_ablation"]
    if [s["seed"] for s in rows]!=([42] if display_at else list(range(42,52))):
        raise ValueError("Requested seed rows are incomplete")
    version=input_revision or "atlas-"+folder.name
    data=f"{HUB}/tree/{version}/snapshots/{folder.name}"
    protocol=f"{GITHUB}/blob/main/reports/all/preregistration.md"
    date=datetime.fromisoformat(e["evaluated_at"]).strftime("%d %B %Y")
    byline=author_line(date,audited)
    title="A semantic atlas of the full alphaXiv paper feed"
    pp=lambda x:f"{100*x:.2f}"
    first=(f"The verified feed contained {m['count']:,} distinct paper groups, including {m['zero_likes']:,} "
           f"with zero public likes and {m['title_only']:,} represented by their titles alone.")
    pending="Seeds 43–51 are deferred. The registered cross-seed interval and cluster stability are pending."
    if display_at:
        title+=" · seed 42"
        result=(f"At seed 42, two-dimensional UMAP retained {pct(r['umap_recall'])} of each paper’s ten original "
                f"neighbors on average. Two-dimensional PCA retained {pct(r['pca_recall'])}. The observed UMAP "
                f"minus PCA difference was {pp(r['difference'])} percentage points. {pending}")
    else:
        primary=e["primary"]
        lo,hi=primary["ci95"]
        result=(f"Across {len(rows)} seeds, two-dimensional UMAP retained {pct(mean(s['umap_recall'] for s in rows))} "
                f"of the original ten nearest neighbors. Centered PCA retained {pct(r['pca_recall'])}. The paired difference "
                f"was {pp(primary['mean_difference'])} percentage points (95% seed interval {pp(lo)} to {pp(hi)}). "
                f"The registered directional hypothesis was {primary['conclusion']}.")
    limits=(f"The shuffled-position control retained {pct(mean(s['shuffled_recall'] for s in rows))}. At the display seed "
            f"{r['unassigned']:,} papers ({pct(r['unassigned_fraction'])}) received no cluster assignment. "
            f"{pct(1-r['umap_recall'])} of the original neighbors fell outside each paper’s ten nearest screen points on average.")
    spending=(f"Provider receipts priced at the approved Batch rates total USD {budget['confirmed_usd']:.4f}. "
              f"USD {budget['held_usd']:.4f} remains reserved for unsettled attempts under the USD {budget['cap_usd']:.2f} ceiling.")
    display=[["Display and assignments","Recall at 10","Clusters","Unassigned","Shared tag"],
             *[[name,pct(score),f"{g['clusters']:,}",pct(g["unassigned_fraction"]),pct(g["tag_agreement"]["fraction"])]
               for name,score,g in (("UMAP / primary",r["umap_recall"],r),("PCA / primary",r["pca_recall"],r),
                  ("Shuffled / primary",r["shuffled_recall"],r),("PCA / ten-PC ablation",r["pca_recall"],alt))]]
    seed_table=[["Seed","UMAP","PCA","Shuffled","Unassigned","ARI (all)","ARI (joint)"],
                *[[s["seed"],pct(s["umap_recall"]),pct(s["pca_recall"]),pct(s["shuffled_recall"]),
                   pct(s["unassigned_fraction"]),f"{s['ari_all']:.3f}",
                   "n/a" if s['ari_joint'] is None else f"{s['ari_joint']:.3f}"] for s in rows]]
    if display_at:seed_table=[row[:5] for row in seed_table]
    seed_heading="Observed seed" if display_at else "All registered seeds"
    interval_note=pending if display_at else "The interval describes seed variation for this frozen corpus."
    agreement_note="" if display_at else "ARI is adjusted Rand agreement with seed 42. Joint ARI includes papers assigned in both runs. "
    sources=f"[Frozen data]({data}) · [Preregistration]({protocol})"
    identity = f"{GITHUB}/blob/main/results/{folder.name}/group-identity-evidence.json"
    note = census_note(m)
    evidence = f" [Identity evidence]({identity})" if m.get("resolved_group_aliases") else ""
    summary=(f"# Full alphaXiv paper atlas\n\n{byline}\n\n{first} {note}{evidence}\n\n{result}\n\n"
             f"{limits}\n\n{spending} {sources}\n\n## Display seed\n\n{markdown_table(display)}\n\n"
             f"## {seed_heading}\n\n{markdown_table(seed_table)}\n\n{agreement_note}"
             f"Shared tag is the fraction of tagged, within-cluster pairs with at least one common arXiv subject. "
             f"The shuffled-tag control at seed 42 gives {pct(r['shuffled_tag_agreement']['fraction'])}. "
             f"{interval_note} {sources}\n")
    (out/"summary.md").write_text(summary,encoding="utf-8",newline="\n")
    story,p,image,table,link=paper_layout(out/"figures")
    def refs(*keys):return " · ".join(link(METHODS[key],key) for key in keys)
    p(title,"PaperTitle");p(byline,"CaptionText")
    p("Abstract","Sub");p(first+" "+result+" "+limits)
    p("Motivation and contribution","Sub")
    p("A popularity ranking makes frequently liked papers easy to find. The full-feed atlas also locates papers that have received no likes. This work contributes a dated, independently checked collection, original-space recommendations and an evaluation of what survives projection to a screen. "+link(data,"Frozen observations")+" · "+link(protocol,"Registered analysis"))
    related_work(p,link)
    # Reserve room for the caption on the same page as the figure.
    image("atlas.png",70)
    p("Figure 1. Every paper contributes to a spatial bin. Color averages the colors of its topic assignments. Opacity increases with the log of the bin count. The interactive map draws individual papers with area proportional to positive likes and a hollow mark for zero.","CaptionText")
    story.append(PageBreak())
    p("Methods and provenance","SectionTitle")
    p("Population and observation window","Sub")
    p(f"The two authenticated, chronological traversals ran between {m['started_at']} and {m['ended_at']}. We anchored the population to the captured head, retained native alphaXiv submissions, excluded external entries and combined versions by group ID. Released bibliographic fields use the latest accepted observation. "+refs("alphaXiv feed")+" · "+link(protocol.rsplit("/",1)[0]+"/collection-amendment.md","Collection amendment"))
    table([["Page width","Base rows","Repeated ID/versions","Repair pages","Unique groups"],
           *[[q["page_size"],f"{q['raw_rows']:,}",f"{q['repeated_base_id_versions']:,}",q["supplemental_pages"],f"{q['unique_papers']:,}"] for q in m["passes"]]],
           [23,28,42,31,36])
    p(note + ((" " + link(identity, "Identity evidence")) if evidence else "") +
      f" The combined chronology had {m['chronological_nodes']:,} dated nodes and {m['unwitnessed_transitions']:,} "
      "unwitnessed transitions. Each pass ended on an empty page. The live feed can change.")
    p("Representation and retrieval","Sub")
    p(f"OpenAI text-embedding-3-large encoded the title and abstract into 3,072 dimensions. Oversize inputs were split at 8,000 tokens, averaged by token count and normalized. The input hash included the model. Of {cost['distinct_inputs']:,} distinct inputs, {cost['cached_inputs']:,} matched cached vectors. Exact cosine rankings broke ties by sorted group ID. An independent CPU scan checked {len(audit['query_rows']):,} sampled queries against {audit['candidates_per_query']:,} other papers each and found {audit['mismatched_rows']:,} mismatched rankings. "+refs("OpenAI embeddings"))
    p("Projection and density clustering","Sub")
    p("Separate cosine UMAP optimizations used the fixed original-space neighbor graph with 30 entries including self. Minimum distance was 0.1 for the display and zero in ten dimensions. Euclidean HDBSCAN used excess-of-mass selection, minimum cluster size 20 and a minimum-samples count of five including self. Centered PCA supplied the two-axis display baseline and the separate ten-PC clustering ablation. "+refs("UMAP","Clustering with UMAP","HDBSCAN","Minimum-samples convention"))
    image("architecture.png",43)
    p("Figure 2. Map positions, density assignments and original-space retrieval use the same frozen representations.","CaptionText")
    story.append(PageBreak())
    p("Projection fidelity","SectionTitle");p(result+" "+link(protocol,"Preregistered decision rule")+" · "+refs("Neighborhood fidelity"))
    table(display,[46,30,25,29,30]);image("comparisons.png",111)
    p("Figure 3. All four panels use all paper identities. The shuffled panel permutes locations while preserving their distribution. The fourth panel replaces the clustering representation with ten principal components.","CaptionText")
    p("We measured the fraction of each paper’s ten original neighbors that also appeared among its ten neighbors in the displayed Euclidean plane. This is Lee and Verleysen’s Q_NX(10) [3]. The original neighbors describe relatedness as the embedding model measures it, not an external ground truth. The population mean gives each paper equal weight. The registered analysis uses a two-sided Student interval over the paired seed differences.")
    story.append(PageBreak())
    p("Topics, stability and interpretation","SectionTitle")
    p(f"At seed 42 the density model returned {r['clusters']:,} groups. Available arXiv subject tags covered {e['tagged']:,} papers. Among tagged within-cluster pairs, {pct(r['tag_agreement']['fraction'])} shared at least one subject. Permuting the available tags among tagged papers yielded {pct(r['shuffled_tag_agreement']['fraction'])}. Larger groups contribute more pairs to this statistic.")
    image("metrics.png",66)
    right=("The right compares observed subject agreement with a permutation of the held-out tags." if display_at else
           "The right compares each seed with seed 42. Its reference point is a self-comparison.")
    p("Figure 4. The left panel measures original neighbors recovered. "+right,"CaptionText")
    p("Inspecting Luna’s labels","Sub")
    p("For each cluster, Luna received up to seven papers nearest its original-space mean, abstract excerpts and up to twelve distinctive phrases. The phrase vocabulary came from a fixed random sample, with counts calculated on every assigned paper and weighted by a cluster-level TF–IDF with scikit-learn’s smoothed inverse document frequency, which resembles but is not BERTopic’s class-based TF–IDF [11]. Luna was asked for two to seven words; the validator checks that returned evidence IDs belong to the prompt and that names have at most 100 characters, not word counts or uniqueness. "+refs("GPT-6 Luna","Cluster naming"))
    constrained = sum(label.get("evidence_schema") == "representative_ids" for label in names.values())
    if constrained:
        unit = "topic" if constrained == 1 else "topics"
        p(f"Luna used an enumerated list of the supplied paper IDs for {constrained:,} {unit} after earlier "
          "answers cited an unknown ID. The local validator checked every returned citation against the examples. "
          +link(GITHUB+"/blob/main/reports/all/planned-runs.md#citation-recovery-5-december","Dated recovery protocol"))
    for group,name,size,_ in sorted((t for t in config["topics"] if t[0]>=0),key=lambda t:-t[2])[:3]:
        support=names[str(group)]["evidence"][:2]
        p(escape(name)+f" ({size:,} papers). "+" · ".join(link("https://www.alphaxiv.org/abs/"+i,i) for i in support),"CaptionText")
    posthoc_section(p,table,link,found,m["count"])
    p("Limits and conclusion","Sub")
    p("This is a transductive, descriptive study of public feed records. Subject tags are incomplete and cross-listed, and language models can misname topics. Ages and exposure can affect likes. The released source-space neighbors let readers inspect relationships that disappear in the screen projection.")
    story.append(PageBreak())
    p("Appendix · seed results and reproduction","SectionTitle")
    table(seed_table,[20,35,35,35,35] if display_at else [13,23,23,23,29,24,25])
    p(pending if display_at else "The appendix reports every planned seed. Joint ARI conditions on assignment in both partitions. The full evaluation also preserves joint coverage, shuffled-tag agreement and pair counts for each seed.")
    p("Cost and reproducibility","Sub");p(spending)
    p("Restore the version-pinned release into the project checkout and run the offline atlas build. Archived group IDs align the ordered input corpus, embeddings, neighbor indices, coordinates and table rows. "+link(data,"Dataset and checksums")+" · "+link(GITHUB+"/blob/main/docs/full-catalog.md","Reproduction instructions")+" · "+link(protocol,"Preregistration"))
    references(p,link)
    p("AI statement","Sub")
    p(ai_statement(audited),"CaptionText")
    write_document(out/"paper.pdf",title,folder.name,story)
    return dict(first=first,result=result,limits=limits,spending=spending,table=markdown_table(display),sources=sources)
