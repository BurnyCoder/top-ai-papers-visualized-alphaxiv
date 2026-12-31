"""Offline export of the exact same group IDs to the browser, table, dataset and paper."""
from __future__ import annotations

import colorsys
import csv
import hashlib
import gzip
import io
import json
import os
import shutil
from collections import Counter
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .figures import figures
from .editions import CAPPED, PREVIOUS, above_threshold, edition_path, threshold_route
from .catalog import local_catalog
from .geometry import SEEDS, load_arrays, save_arrays
from .io import COLLECTION, GITHUB, HUB, PACKAGE, PAGES, ROOT, RESULTS, file_hash, papers_at, read_json, replace_block, save_bytes, save_json
from .paper import make_paper, pct
from .posthoc import load as load_posthoc
from .io import census_path, census_digest
from .web_assets import THRESHOLD_VIEWER, install_assets


def install_web_assets(destination,names=None):
    """Install both inline and chunked threshold viewers from the same source assets."""
    assets=PACKAGE/"web"
    paths=assets.iterdir() if names is None else (assets/name for name in names)
    # The original edition keeps its public data URLs, but a rebuild must leave the home map alone.
    entries = (destination / threshold_route(100),) if destination.name == "docs" else ()
    paper = (threshold_route(100)/"paper.pdf").as_posix() if entries else "paper.pdf"
    install_assets(destination, sorted(paths, key=lambda p: (p.name=="index.html", p.name=="atlas.js")),
                   entries=entries, paper_href=paper)


def color_for(group):
    if group<0: return "#91988e"
    palette=["#06765b","#a25238","#7763a6","#287aa4","#bd6c23","#427c39","#b75c82","#287f84","#8f6940","#786890"]
    if group<len(palette):return palette[group]
    r,g,b=colorsys.hls_to_rgb((group*.61803398875)%1,.39+.045*(group%3),.48+.06*(group%2))
    return "#{:02x}{:02x}{:02x}".format(round(r*255),round(g*255),round(b*255))


def export_data(folder, docs, manifest, papers, A, labels, evaluation=None):
    """The compact browser neighbor arrays index the unmodified snapshot row order."""
    threshold=manifest["threshold_exclusive"]
    groups=Counter(map(int,A["labels"]))
    clusters={}
    for group,count in groups.items():
        entry=labels[str(group)] if group>=0 else {"name":"Unassigned","evidence":[],"representatives":[],"terms":[]}
        clusters[str(group)]={**entry,"count":count,"color":color_for(group)}
    repeated=Counter(c["name"].casefold() for c in clusters.values())
    for group,entry in clusters.items():
        if repeated[entry["name"].casefold()]>1:
            entry["display_name"]=entry["name"]+f" · group {group}"
    if set(labels)!=set(str(g) for g in groups if g>=0):
        raise ValueError("Host label IDs and assigned groups differ")
    ids=[p["id"] for p in papers]; public_ids={p["paper_id"] for p in papers}
    if len(set(ids))!=len(papers) or len(public_ids)!=len(papers) or len(A["xy"])!=len(papers):
        raise ValueError("Paper or coordinate identity mismatch")
    lookup={p["paper_id"]:int(A["labels"][i]) for i,p in enumerate(papers)}
    for g,c in clusters.items():
        if any(lookup.get(id_)!=int(g) for id_ in c["evidence"]):
            raise ValueError("A label cites a paper outside its cluster")
    if not np.isfinite(A["xy"]).all():
        raise ValueError("Nonfinite map coordinates")
    atlas_rows=[];table=[]
    for i,p in enumerate(papers):
        neigh=list(map(int,A["neighbors"][i]))
        if len(set(neigh))!=10 or i in neigh or min(neigh)<0 or max(neigh)>=len(papers) or p["likes"]<=threshold:
            raise ValueError("Invalid neighborhood or threshold in snapshot")
        record={**p,"x":float(A["xy"][i,0]),"y":float(A["xy"][i,1]),"cluster":int(A["labels"][i]),"neighbors":neigh}
        atlas_rows.append(record)
        table.append({**record,"neighbors":[papers[j]["paper_id"] for j in neigh],
                "cluster_name":clusters[str(record["cluster"])]["name"],"membership_strength":float(A["strength"][i])})
    catalog=dict(snapshot=folder.name,date=manifest["ended_at"][:10],threshold_exclusive=threshold,papers=atlas_rows,
                 clusters=clusters,cluster_count=sum(g>=0 for g in groups),unassigned=groups.get(-1,0))
    packed=threshold in CAPPED
    table_path=docs/("papers.csv.gz" if packed else "papers.csv")
    if packed:
        # The map and search need title/author/coordinates immediately. Fetch abstracts on demand.
        catalog.update(abstract_chunk_size=400,csv=table_path.name)
        for start in range(0,len(atlas_rows),400):
            part=[r.pop("abstract") for r in atlas_rows[start:start+400]]
            save_json(docs/"abstracts"/f"{start//400}.json",part,compact=True)
    if threshold==10:
        catalog.pop("papers")
        catalog.update(paper_count=len(atlas_rows),paper_parts=[])
        for start in range(0,len(atlas_rows),2000):
            name=f"points/{start//2000}.json"
            part=atlas_rows[start:start+2000]
            for row in part:
                row.pop("topics",None);row.pop("version",None)
            save_json(docs/name,part,compact=True)
            catalog["paper_parts"].append(name)
        if evaluation:
            row=evaluation["seeds"][0]
            catalog["controls"]=dict(file="projection-controls.json",seed=row["seed"],recall={
                "umap":row["umap_recall"],"pca":row["pca_recall"],"shuffled":row["shuffled_recall"]})
            save_json(docs/catalog["controls"]["file"],dict(pca=A["pca"][:,:2].tolist(),
                shuffled=np.random.default_rng(row["seed"]).permutation(len(papers)).tolist()),compact=True)
    save_json(docs/"atlas.json",catalog,compact=True)
    temp=table_path.with_suffix(".partial")
    with temp.open("wb") as stream:
        raw=gzip.GzipFile(filename="",mode="wb",mtime=0,fileobj=stream) if packed else stream
        with io.TextIOWrapper(raw,encoding="utf-8-sig",newline="") as output:
            writer=csv.DictWriter(output,fieldnames=list(table[0]),lineterminator="\n");writer.writeheader()
            for row in table:
                writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()})
    os.replace(temp,table_path)
    if threshold==10:
        # Infer the nested schema over the first batch and reuse it for every row group.
        first=pa.Table.from_pylist(table[:4096])
        target=folder/"papers.parquet"
        with pq.ParquetWriter(target.with_suffix(".partial"),first.schema,compression="zstd") as writer:
            writer.write_table(first)
            for start in range(4096,len(table),4096):
                writer.write_table(pa.Table.from_pylist(table[start:start+4096],schema=first.schema))
        os.replace(target.with_suffix(".partial"),target)
    else:pq.write_table(pa.Table.from_pylist(table), folder/"papers.parquet", compression="zstd")
    csv.field_size_limit(2**30)
    with (gzip.open if packed else open)(table_path,"rt",encoding="utf-8-sig",newline="") as f:
        csv_ids=[r["id"] for r in csv.DictReader(f)]
    del catalog,atlas_rows,table
    web_ids=[r["id"] for r in local_catalog(docs)["papers"]]
    parquet_ids=pq.read_table(folder/"papers.parquet",columns=["id"])["id"].to_pylist()
    if not ids==web_ids==csv_ids==parquet_ids or len(ids)!=manifest["count"]:
        raise ValueError("Census, browser map, CSV or Parquet IDs disagree")
    return clusters


def reports(folder,manifest,evaluation,clusters,embedding,new_above=None):
    """Generate numbers in prose, tables and every experiment index from archived results."""
    rows=evaluation["seeds"]; r=rows[0]; a=evaluation["pca_ablation"]; pri=evaluation["primary"]
    def mean(k):return sum(row[k] for row in rows)/len(rows)
    def pp(v):return f"{100*v:.2f}"
    n=manifest["count"];first,last=manifest["passes"][-2:]
    threshold=manifest["threshold_exclusive"]
    edition=edition_path(threshold)
    report=ROOT/"reports"; publication=report/threshold_route(threshold)
    protocol=report/edition/"preregistration.md"
    # Published links point at the tracked repository copy (results/<snapshot>), wherever the local
    # working copy lives (ATLAS_RESULTS may be on another drive, where a relative path cannot exist).
    data_url=(ROOT/"results"/folder.name).relative_to(publication,walk_up=True).as_posix()
    change=f"{pp(pri['mean_difference'])} percentage points (95% seed interval {pp(pri['ci95'][0])} to {pp(pri['ci95'][1])})"
    def scoretable():
        header=(f"| Display / assignments (seed {r['seed']}) | Recall at 10 | Clusters | Unassigned | "
                "Tagged within-cluster pairs sharing a subject |\n|---|---:|---:|---:|---:|")
        entries=[("UMAP / primary",r["umap_recall"],r),("PCA / primary",r["pca_recall"],r),
                 ("Shuffled positions / primary",r["shuffled_recall"],r),("PCA / PCA-clustering ablation",r["pca_recall"],a)]
        return header+"\n"+"\n".join(f"| {name} | {pct(score)} | {c['clusters']} | {pct(c['unassigned_fraction'])} | {pct(c['tag_agreement']['fraction'])} |" for name,score,c in entries)
    desc=(f"The {manifest['ended_at'][:10]} snapshot contains **{n:,} distinct paper groups** above {threshold} likes and **{r['clusters']} named clusters**. "
          f"The two final reconstructions agreed on membership. Of {sum(map(above_threshold,first['pages'])):,} entries above the threshold, "
          f"{first['excluded_blogs']} were marked as external posts. The public map shows all {r['unassigned']:,} unassigned papers in gray.\n\n"
          f"Across {len(rows)} seeds, UMAP retained **{pct(mean('umap_recall'))}** of the original ten nearest neighbors, "
          f"compared with **{pct(r['pca_recall'])}** under PCA. The gain was {change}. "
          f"Even with UMAP, {pct(1-mean('umap_recall'))} of those neighbors fell outside a paper’s ten closest screen points. "
          "Select a paper to recover its original-space recommendations.")
    if threshold in CAPPED:
        desc+=f" Shuffling the paper-to-position assignment retained {pct(mean('shuffled_recall'))} across the same seeds."
    method_note=""
    if (folder/"comparison.json").exists():
        comparison=read_json(folder/"comparison.json")
        desc+=(f"\n\nOf these papers, **{comparison['within_added_band']:,}** had {threshold+1}–{comparison.get('previous_threshold',100)} likes. "
               f"The two dated editions share {comparison['shared']:,} paper groups. "
               f"{comparison['new_only']:,} groups appear only in the expanded edition and "
               f"{comparison['prior_only']:,} appear only in the earlier one. "
               f"[Group comparison]({GITHUB}/blob/main/results/{folder.name}/comparison.json)")
        if new_above:
            desc+=(f" {new_above:,} of the new groups had more than {comparison.get('previous_threshold',100)} likes "
                   "when this edition was collected. The snapshots alone cannot distinguish changes in votes from changes in feed coverage.")
        method_note=(f"UMAP's default optimization budget was {comparison['current_layout_epochs']} epochs here and "
                     f"{comparison['previous_layout_epochs']} in the earlier edition. The rule depends on corpus size. "
                     "Each edition has an independently fitted coordinate system. Cross-edition differences in recall "
                     "can reflect the corpus and the optimization budget. "
                     "[UMAP implementation](https://umap-learn.readthedocs.io/en/latest/_modules/umap/umap_.html#simplicial_set_embedding)")
        if comparison['current_layout_epochs']==comparison['previous_layout_epochs']:
            method_note=(f"Both editions used {comparison['current_layout_epochs']} UMAP epochs per fit. "
                         "The larger corpus changes each paper’s potential neighbors, and the two maps have independent coordinate systems.")
    if (folder/"budget.json").exists():
        b=read_json(folder/"budget.json")
        desc+=(f"\n\nOpenAI usage receipts priced at standard rates total **USD {b['estimated_usd']:.4f}** "
               f"for this edition. The ledger reserved USD {b['reserved_usd']:.4f} against the USD {b['cap_usd']:.2f} ceiling. "
               f"Attempts without a usage receipt: {b['unconfirmed_attempts']}. [Credit ledger]({GITHUB}/blob/main/results/{folder.name}/budget.json)")
    cache_note=""
    if "cache_hits_at_start" in embedding:
        cache_note=(f" The embedding cache supplied {embedding['cache_hits_at_start']:,} distinct inputs at the start "
                    f"of the completed embedding invocation. OpenAI embedded {embedding['new_inputs']:,} other inputs.")
        if embedding["distinct_inputs"]!=embedding["rows"]:
            cache_note+=(f" Identical title-and-abstract text occurred in separate paper groups. "
                         f"{embedding['distinct_inputs']:,} distinct inputs cover {embedding['rows']:,} map points.")
    coverage_note=""
    if "rank_certificate" in first:
        evidence=[]
        for accepted in (first,last):
            proof=read_json(folder/accepted["rank_certificate"])
            evidence.append(f"| {accepted['page_size']} | {len(accepted['pages'])} | {sum(proof['initial_missing'].values()):,} | "
                            f"{sum(x['pages'] for x in proof['supplements']):,} | {sum(proof['remaining'].values())} |")
        coverage_note=("Unfiltered pages repeated groups within tied scores. Supplemental queries recovered the skipped IDs. "
                       f"The last qualifying global rank was {first['boundary']['last_above']['rank']:,} at {first['boundary']['last_above']['likes']} likes. "
                       f"The next entry had {first['boundary']['first_at_or_below']['likes']} likes. "
                       f"{len(manifest['accepted_vote_changes'])} papers had different vote observations in the two accepted passes.\n\n"
                       "| Page size | Global pages | Initially missing ranks | Supplementary pages | Unresolved ranks |\n"
                       "|---:|---:|---:|---:|---:|\n"+"\n".join(evidence)+
                       f"\n\n[First rank certificate]({data_url}/{first['rank_certificate']}) · [Second rank certificate]({data_url}/{last['rank_certificate']}) · [Collection amendment](collection-amendment.md)")
    found=load_posthoc(folder)
    readme_url=(ROOT/"README.md").relative_to(publication,walk_up=True).as_posix()
    # Exploratory audit results are only pointed to here; their numbers are generated in the README and paper sections.
    analyses=[label for key,label in (("stats","chance-rescaled R_NX(10) with independent recomputation"),("tsne","a t-SNE baseline"),
                                      ("clusters","topic agreement at matched granularity"),("epochs","a 200-epoch UMAP control"),
                                      ("subsample","corpus size within one population"),
                                      ("seed-pairs","paired differences by seed")) if key in found]
    posthoc_note=("## Post-hoc audit (exploratory)\n\nAn independent audit added analyses after these results were public: "
                  +(", ".join(analyses[:-1])+" and " if len(analyses)>1 else "")+analyses[-1]
                  +f". They change no registered decision. [Results]({readme_url}#post-hoc-audit-analyses-exploratory) · [Paper, post-hoc section](paper.pdf)\n\n") if found else ""
    examples=sorted((c for g,c in clusters.items() if int(g)>=0),key=lambda c:-c["count"])[:4]
    ex="\n".join(f"- **{c['name']}** ({c['count']} papers). "+", ".join("["+i+"](https://www.alphaxiv.org/abs/"+i+")" for i in c["evidence"]) for c in examples)
    full=f"""# Snapshot summary · {folder.name}

{desc}

## Display seed and controls

{scoretable()}

The PCA and shuffled projections retain the primary assignments in their corresponding rows. Across other seeds, adjusted Rand agreement with seed {r['seed']} ranged from {min(s['ari_all'] for s in rows[1:]):.3f} to {max(s['ari_all'] for s in rows[1:]):.3f} when unassigned papers counted as one group. {evaluation['tagged']:,} papers had recognized arXiv subject tags. Shuffled tag sets yielded {pct(r['shuffled_tag_agreement']['fraction'])} agreement for the primary assignments and {pct(a['shuffled_tag_agreement']['fraction'])} for the ablation. The clusterings cover different pairs.

## Example topics

{ex}

{posthoc_note}## Coverage and provenance

The collection window was {manifest['started_at']} to {manifest['ended_at']}. The two global passes used page sizes {first['page_size']} and {last['page_size']}, taking {len(first['pages'])} and {len(last['pages'])} pages. The [embedding matrix]({data_url}/embedding-info.json) has {embedding['rows']:,} rows and {embedding['dimensions']:,} columns. Counting each paper once, including cached inputs, gives {embedding['input_tokens']:,} tokens. {manifest['title_only']} papers used title-only input.{cache_note}

{"".join(note+"\n\n" for note in (coverage_note,method_note) if note)}[Coverage audit]({data_url}/manifest.json) · [Per-seed results]({data_url}/evaluation.json) · [Research protocol]({protocol.relative_to(publication,walk_up=True).as_posix()}) · [Published dataset]({HUB})
"""
    exp=report/"experiments"/folder.name;exp.mkdir(parents=True,exist_ok=True)
    save_bytes(publication/"summary.md",full.encode())
    save_bytes(exp/"experiment.md",(f"# Experiment · {folder.name}\n\n"+desc+"\n\n"+scoretable()+
        f"\n\n[Methods and parameter choices]({protocol.relative_to(exp,walk_up=True).as_posix()}) · [Per-seed records](../../../results/"+folder.name+"/evaluation.json)\n").encode())
    learning=(f"# Learnings · {folder.name}\n\nThe [feed ranks](../../../results/{folder.name}/manifest.json) above the cutoff included {first['excluded_blogs']} externally marked posts. "
             "The final count excludes these entries and counts each eligible paper group once.\n\n"
             f"UMAP’s {change} gain measures local neighborhood fidelity. The lost-neighbor fraction motivates the separate recommendation list. "
             f"At seed 42 the ten-PC ablation assigned {pct(1-a['unassigned_fraction'])} of papers, compared with {pct(1-r['unassigned_fraction'])} for ten-dimensional UMAP. "
             f"Shared subject agreement among assigned and tagged pairs was {pct(a['tag_agreement']['fraction'])} and {pct(r['tag_agreement']['fraction'])}, respectively. "
             f"These are conditional comparisons because the assigned sets can differ. The [evaluation](../../../results/{folder.name}/evaluation.json) uses the frozen corpus and held-out tags.\n")
    boundary=folder/"precision-check"/"boundary.json"
    if boundary.exists():
        count=len(read_json(boundary))
        learning+=(f"\nThe precision audit found a change in the tenth neighbor for {count:,} of {n:,} papers. "
                   "The released recommendations rank the archived vectors in float64. "
                   "[Boundary evidence and correction](../../reviews/precision.md)\n")
    if method_note:learning+="\n"+method_note+"\n"
    if "rank_certificate" in first:
        counts=[sum(read_json(folder/p["rank_certificate"])["initial_missing"].values()) for p in (first,last)]
        learning+=(f"\nThe unfiltered passes initially left {counts[0]:,} and {counts[1]:,} qualifying ranks unaccounted for "
                   "before excluding external entries. Pages overlapped within tied vote scores. Checking the cutoff rank alone "
                   "would have missed them. Supplementary public queries and group-level rank accounting recovered "
                   f"the same final paper membership twice. [Coverage amendment](../../{edition.as_posix()}/collection-amendment.md)\n")
    save_bytes(exp/"learnings.md",learning.encode())
    # The cross-edition experiment index is generated with the README tables (readme.experiment_index).
    marker="results" if threshold==100 else f"results-over-{threshold}"
    block=desc+"\n\n![Map and largest topics](reports/figures/atlas.png)\n\n"+scoretable()+"\n\n[All seed results and cluster examples](reports/summary.md) · [Comparison figures](reports/figures/comparisons.png) · [Seed sensitivity](reports/figures/metrics.png)"
    block=block.replace("reports/summary.md",publication.relative_to(ROOT).as_posix()+"/summary.md")
    replace_block(ROOT/"README.md",marker,block.replace("reports/figures/",(report/edition/"figures").relative_to(ROOT).as_posix()+"/"))
    return desc


def build(folder,progress):
    """Rebuild from saved observations and numerical artifacts, without a network dependency."""
    manifest=read_json(folder/"manifest.json");papers=papers_at(folder)
    threshold=manifest["threshold_exclusive"]
    edition=edition_path(threshold)
    docs=ROOT/"docs"/edition;docs.mkdir(parents=True,exist_ok=True)
    # Reserve both root paper paths for the full-catalog study, including on an old-edition rebuild.
    report=ROOT/"reports"/threshold_route(threshold)
    figdir=ROOT/"reports"/edition/"figures"
    if manifest["coverage"]!="verified" or census_digest(folder)!=manifest["content_sha256"]:
        raise ValueError("Snapshot membership or checksum failed verification")
    A=load_arrays(folder/"geometry.npz");labels=read_json(folder/"labels.json")
    evaluation=read_json(folder/"evaluation.json");embedding=read_json(folder/"embedding-info.json")
    if hashlib.sha256(A["neighbors"].astype("<i4").tobytes()).hexdigest()!=evaluation["reference_sha256"]:
        raise ValueError("The score references a different nearest-neighbor table")
    if str(A["paper_sha256"])!=manifest["content_sha256"] or str(A["vector_sha256"])!=embedding["vectors_sha256"]:
        raise ValueError("Geometry was fitted to a different paper order or vector matrix")
    if (folder/"embeddings.npy").exists() and file_hash(folder/"embeddings.npy")!=embedding["vectors_sha256"]:
        raise ValueError("The frozen embedding matrix failed its SHA-256 integrity check")
    progress("Offline build",0,4)
    clusters=export_data(folder,docs,manifest,papers,A,labels,evaluation)
    install_web_assets(docs)
    new_above=None
    if threshold in PREVIOUS:
        previous_id,previous_threshold=PREVIOUS[threshold]
        for other in (n for n in (100,50,20) if n>threshold):
            dest=ROOT/"docs"/edition_path(other)
            if dest.exists():install_web_assets(dest,THRESHOLD_VIEWER)
        prior=RESULTS/previous_id
        if census_path(prior).exists():
            earlier={p["id"] for p in papers_at(prior)}
            current={p["id"] for p in papers}
            # The pinned compatibility implementation uses 500 epochs through 10,000 rows, then 200.
            save_json(folder/"comparison.json",dict(previous_snapshot=prior.name,shared=len(earlier&current),
                      new_only=len(current-earlier),prior_only=len(earlier-current),
                      within_added_band=sum(threshold<p["likes"]<=previous_threshold for p in papers),
                      **({"previous_threshold":previous_threshold} if threshold in CAPPED else {}),
                      current_layout_epochs=500 if len(current)<=10000 else 200,
                      previous_layout_epochs=500 if len(earlier)<=10000 else 200))
            # New groups already above the earlier cutoff: likes or feed membership changed between the two windows.
            # Reported in the text only, so the checksummed comparison.json keeps its published bytes.
            new_above=sum(p["id"] not in earlier and p["likes"]>previous_threshold for p in papers)
    save_bytes(docs/".nojekyll",b"");progress("Offline build",1,4)
    figures(figdir,A,clusters,evaluation,threshold);progress("Offline build",2,4)
    reports(folder,manifest,evaluation,clusters,embedding,new_above)
    comparison=folder/"comparison.json"
    make_paper(report/"paper.pdf",manifest,evaluation,clusters,figdir,read_json(comparison) if comparison.exists() else None,
               read_json(folder/"budget.json") if (folder/"budget.json").exists() else None,load_posthoc(folder))
    shutil.copyfile(report/"paper.pdf",ROOT/"docs"/threshold_route(threshold)/"paper.pdf")
    # Publish each fitted layout so readers can recompute seed statistics without rerunning UMAP.
    archive=folder/"seed-layouts.npz"
    seed_files={s:folder/"work"/f"seed-{s}.npz" for s in SEEDS}
    if not archive.exists() and all(p.exists() for p in seed_files.values()):
        layouts={f"seed_{s}_{key}":arr for s,p in seed_files.items() for key,arr in load_arrays(p).items()}
        save_arrays(archive,paper_sha256=A["paper_sha256"],**layouts)
    checksum_files=["manifest.json",census_path(folder).name,"embedding-info.json","embeddings.npy","geometry.npz","seed-layouts.npz","labels.json","evaluation.json","papers.parquet","comparison.json"]
    if (folder/"boundary-probes.json").exists():checksum_files.append("boundary-probes.json")
    if threshold in CAPPED:
        checksum_files.extend(["budget.json","budget-preflight.json","budget-reservations.jsonl","api-usage.jsonl","label-traces.jsonl"])
        checksum_files.extend(path.name for path in sorted(folder.glob("rank-certificate-*.json")))
    checks={}
    previous=(folder/"checksums.json")
    if previous.exists():checks.update(read_json(previous))
    for file in checksum_files:
        if (folder/file).exists():checks[file]=file_hash(folder/file)
    save_json(previous,checks)
    progress("Complete",4,4,papers=manifest["count"],clusters=evaluation["seeds"][0]["clusters"],
             recall_at_10=evaluation["seeds"][0]["umap_recall"],coverage=manifest["coverage"])
    # The published run summary has a stable observation timestamp, unlike the live progress clock.
    save_json(docs/"progress.json",dict(snapshot=folder.name,stage="Complete",done=4,total=4,updated_at=manifest["ended_at"],
              papers=manifest["count"],clusters=evaluation["seeds"][0]["clusters"],seed_42_recall_at_10=evaluation["seeds"][0]["umap_recall"],
              **({k:read_json(folder/"budget.json")[k] for k in ("estimated_usd","reserved_usd","cap_usd","unconfirmed_attempts")} if (folder/"budget.json").exists() else {}),
              collection_window_end=manifest["ended_at"]))
