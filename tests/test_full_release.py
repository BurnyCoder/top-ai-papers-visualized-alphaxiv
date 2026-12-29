"""Construct a small complete offline release through the same export used for the actual catalog."""
import gzip
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.batch_run import artifacts
from atlas.full_export import write_public_data, verify_tables
from atlas.full_search import prefix,tokens
from atlas.full_site import install_site
from atlas.io import file_hash,save_json,write_census


def test_hierarchy_pointer_follows_only_the_same_frozen_catalog(tmp_path):
    base = "https://example.org/catalog/"
    url = "https://example.org/verified/manifest.json"
    install_site(tmp_path, "sample", base=base, hierarchy=url)
    install_site(tmp_path, "sample", base=base)
    assert json.loads((tmp_path/"edition.json").read_bytes())["hierarchy"] == url
    install_site(tmp_path, "sample", base=base+"changed/")
    assert "hierarchy" not in json.loads((tmp_path/"edition.json").read_bytes())


def test_publication_dates_follow_the_verified_map_order(tmp_path):
    from atlas.publication_dates import write_date_index

    ids = ["a", "b", "c", "d", "e"]
    dates = ["1965-12-31", "2024-02-29", "", None, "2024-02-30"]
    catalog = dict(snapshot="fixture", count=len(ids),
                   ordered_group_sha256=hashlib.sha256(b"a\nb\nc\nd\ne\n").hexdigest())
    table = tmp_path / "papers.parquet"
    pq.write_table(pa.table({"id": ids, "date": dates}), table, row_group_size=2)
    index = write_date_index(tmp_path, table, catalog, "fixture")
    raw = gzip.decompress((tmp_path / index["url"].split("?")[0]).read_bytes())
    assert struct.unpack("<5I", raw) == (19651231, 20240229, 0, 0, 0)
    assert index["sha256"] == hashlib.sha256(raw).hexdigest()
    assert index["count"] == len(ids) and index["ordered_group_sha256"] == catalog["ordered_group_sha256"]
    for changed in (dict(snapshot="other"), dict(count=4), dict(count=6), dict(ordered_group_sha256="wrong")):
        with pytest.raises(ValueError):
            write_date_index(tmp_path, table, {**catalog, **changed}, "fixture")


def test_installed_page_requests_the_current_script_and_styles(tmp_path):
    table=tmp_path/"papers.parquet"
    pq.write_table(pa.table({"cluster":[2,-1,2,4],"likes":pa.array([2**30,1,2**30,0],type=pa.int32())}),table)
    install_site(tmp_path,"fixture",base="web/",paper_table=table)
    page=(tmp_path/"index.html").read_text(encoding="utf-8")
    for asset in ("atlas.css","full.css","explore.js"):
        assert f'"{asset}?v={file_hash(tmp_path/asset)[:12]}"' in page
    for module,dependency in (("explore.js","plot.js"),("explore.js","data.js"),("explore.js","date-range.js"),
                              ("explore.js","map-labels.js"),("explore.js","cluster-tree.js"),
                              ("cluster-tree.js","cluster-search.js"),
                              ("cluster-tree.js","tree-preview.js"),
                              ("cluster-search.js","ranking.js"),("hierarchy-data.js","ranking.js"),
                              ("explore.js","paper-hover.js"),("plot.js","orbit.js")):
        assert f'./{dependency}?v={file_hash(tmp_path/dependency)[:12]}' in (tmp_path/module).read_text(encoding="utf-8")
    assert "umap3d" not in json.loads((tmp_path/"edition.json").read_bytes())
    totals=tmp_path/"topic-likes.json"
    assert json.loads(totals.read_bytes())=={"-1":1,"2":2**31,"4":0}
    assert json.loads((tmp_path/"edition.json").read_bytes())["topic_likes"]=="topic-likes.json?v="+file_hash(totals)[:12]


def fixture(folder,n=48):
    folder.mkdir(parents=True,exist_ok=True)
    papers=[dict(id=f"group-{i:03d}",paper_id=f"2611.{i:05d}",version=f"2611.{i:05d}v1",
             title=("Optical fields" if i<20 else "Quantum inference")+f" record {i}",
             abstract="" if i==2 else "A frozen test abstract.",title_only=i==2,
             authors=["René Åström"] if i%2==0 else ["Han Lee"],topics=["physics.optics"],subjects=["physics.optics"] if i%3 else ["cs.AI"],
             date=f"{2020+i%3}-04-01",likes=10_000 if i==47 else [0,1,11,100,1600][i%5]) for i in range(n)]
    for i, day in ((1, "2021-12-31"), (2, "2022-01-01"), (3, "2020-02-29"), (5, "")):
        papers[i]["date"] = day
    sha=write_census(folder,papers,compressed=True)
    save_json(folder/"manifest.json",dict(coverage="verified",population="all paper groups",count=n,ended_at="2026-11-30T10:00:00Z",content_sha256=sha))
    labels=np.array([0]*20+[1]*20+[-1]*(n-40),"i4")
    root=artifacts(folder)
    (root/"graph").mkdir(exist_ok=True)
    (root/"seed-42").mkdir(exist_ok=True)
    angle=np.arange(n)*2*np.pi/n
    xy=np.c_[np.cos(angle),np.sin(angle)].astype("f4")
    np.save(root/"graph"/"knn-indices.npy",(np.arange(n)[:,None]+np.arange(11))%n)
    np.save(root/"seed-42"/"xy.npy",xy)
    np.save(root/"seed-42"/"labels.npy",labels)
    np.save(root/"seed-42"/"strength.npy",np.ones(n))
    np.save(root/"pca.npy",xy[:,::-1]*1.5)
    naming={}
    for g,start in ((0,0),(1,20)):
        ids=[p["paper_id"] for p in papers[start:start+3]]
        naming[str(g)]=dict(name=["Optical fields","Quantum inference"][g],terms=["field"],representatives=ids,evidence=ids[:2])
    save_json(folder/"labels.json",naming)
    save_json(folder/"evaluation.json",dict(n=n,seeds=[dict(umap_recall=.2,pca_recall=.1,shuffled_recall=.05)]))
    return write_public_data(folder,lambda *a,**k:None)


def report_inputs(folder):
    """Synthetic, explicitly test-only evidence for the actual offline CLI and typesetting path."""
    from atlas.io import read_json
    raw=read_json(folder/"manifest.json")
    n=raw["count"]
    raw.update(started_at="2026-11-30T08:00:00Z",zero_likes=(n+4)//5,title_only=1,chronological_nodes=n,
               unwitnessed_transitions=0,passes=[dict(page_size=w,raw_rows=n,repeated_base_id_versions=0,
               supplemental_pages=0,unique_papers=n) for w in (200,197)])
    save_json(folder/"manifest.json",raw)
    shared=dict(clusters=2,unassigned=n-40,unassigned_fraction=(n-40)/n,ari_all=.7,ari_joint=.8,
                jointly_assigned_fraction=40/n,tag_agreement=dict(fraction=.6),shuffled_tag_agreement=dict(fraction=.25))
    rows=[dict(seed=i,umap_recall=.2,pca_recall=.1,shuffled_recall=.05,difference=.1,**shared) for i in range(42,52)]
    save_json(folder/"evaluation.json",dict(n=n,tagged=n,evaluated_at="2026-11-30T16:00:00Z",seeds=rows,pca_ablation=shared,
              primary=dict(mean_difference=.1,ci95=[.1,.1],conclusion="supported")))
    save_json(folder/"cost-preflight.json",dict(distinct_inputs=n,cached_inputs=0))
    save_json(folder/"batch-spend.json",dict(cap_usd=65,confirmed_usd=0,held_usd=0))
    save_json(folder/"neighbor-audit.json",dict(query_rows=[0,1,2],mismatched_rows=0,candidates_per_query=n-1))
    root=artifacts(folder)
    np.save(root/"pca-labels.npy",np.load(root/"seed-42"/"labels.npy"))


def test_public_offline_build_uses_frozen_data_and_generates_dated_paper(tmp_path):
    from pypdf import PdfReader
    folder=tmp_path/"results"/"fixture"
    fixture(folder)
    report_inputs(folder)
    (tmp_path/"README.md").write_text("# Example\n\n<!-- results-all:start -->\n<!-- results-all:end -->\n")
    subprocess.run([sys.executable,"-m","atlas.cli","build","--snapshot","fixture"],cwd=tmp_path,check=True,capture_output=True)
    report=tmp_path/"reports"/"all"
    paper=PdfReader(report/"paper.pdf")
    text=" ".join(" ".join(page.extract_text().split()) for page in paper.pages)
    assert len(paper.pages)>=5 and "Burian" in paper.metadata.author
    assert "Related work" in text and "References" in text and "Hypercurious Lab" in text
    assert "Human cleanup and rewriting are in progress." in " ".join(paper.pages[-1].extract_text().split())
    assert "Codex wrote" not in (tmp_path/"README.md").read_text(encoding="utf-8")
    assert all((report/"figures"/(name+".png")).is_file() for name in ("atlas","comparisons","architecture","metrics"))
    local=artifacts(folder)/"release"
    assert json.loads((local/"edition.json").read_bytes())["base"]=="web/"
    dates = json.loads((local/"edition.json").read_bytes())["publication_dates"]
    assert dates == json.loads((tmp_path/"docs"/"all"/"edition.json").read_bytes())["publication_dates"]
    assert dates["count"] == 48
    assert "/resolve/atlas-fixture/" in json.loads((tmp_path/"docs"/"all"/"edition.json").read_bytes())["base"]
    assert b"resolve/main/studies/all/progress.json" in (tmp_path/"docs"/"all"/"progress.html").read_bytes()
    assert json.loads((folder/"release-audit.json").read_bytes())["count"]==48


def test_binary_points_search_shards_and_table_share_the_census(tmp_path):
    release,config=fixture(tmp_path)
    web=release/"web"
    with gzip.open(web/"points"/"0.bin.gz","rb") as f:raw=f.read()
    first=struct.unpack_from("<ffiiii",raw)
    assert first[2:5]==(0,0,2020) and config["count"]==48
    assert tokens("René Åström")==["rene","astrom"]
    assert prefix("astrom") in config["search"]["prefixes"]
    with gzip.open(web/"clusters"/"0.json.gz","rt",encoding="utf-8") as src:
        assert json.load(src)["0"]["evidence"]==[0,1]
    table=web/"light"/"0"/"0.json.gz"
    with gzip.open(table,"rt",encoding="utf-8") as r:data=json.load(r)
    data[0][0]="altered"
    with gzip.open(table,"wt",encoding="utf-8") as out:json.dump(data,out)
    with pytest.raises(ValueError,match="identities"):verify_tables(web,release/"tables",config)
