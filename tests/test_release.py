"""Check the frozen export contract independently of live network and hosted models."""
import csv
import gzip
import hashlib
import json
import numpy as np
import pytest
from atlas.publish import export_data
from atlas.catalog import local_catalog


def test_static_asset_bytes_match_git_line_endings(tmp_path,monkeypatch):
    from atlas import publish
    src=tmp_path/"package"/"web";src.mkdir(parents=True)
    (src/"progress.html").write_bytes(b"<h1>Progress</h1>\r\n")
    (src/"index.html").write_bytes(b'<script defer src="atlas.js"></script>\r\n')
    (src/"date-range.js").write_bytes(b"export const range = {};\r\n")
    (src/"atlas.js").write_bytes(b'import {range} from "./date-range.js";\r\n')
    monkeypatch.setattr(publish,"PACKAGE",src.parent)
    dest=tmp_path/"page";dest.mkdir()
    publish.install_web_assets(dest)
    assert (dest/"progress.html").read_bytes()==b"<h1>Progress</h1>\n"
    version=hashlib.sha256((dest/"atlas.js").read_bytes()).hexdigest()[:12]
    dependency=hashlib.sha256((dest/"date-range.js").read_bytes()).hexdigest()[:12]
    assert (dest/"atlas.js").read_text()==f'import {{range}} from "./date-range.js?v={dependency}";\n'
    assert (dest/"index.html").read_text()==f'<script defer src="atlas.js?v={version}"></script>\n'


def test_viewer_refresh_matches_a_full_install(tmp_path,monkeypatch):
    """Refreshing an older edition's viewer must give the same page as building that edition, whatever the build order."""
    from atlas import publish
    from atlas.web_assets import THRESHOLD_VIEWER
    src=tmp_path/"package"/"web";src.mkdir(parents=True)
    (src/"progress.html").write_bytes(b"<h1>Progress</h1>\n")
    (src/"index.html").write_bytes(b'<a href="progress.html">Run details</a><script defer src="atlas.js"></script>\n')
    (src/"date-range.js").write_bytes(b"export const range = {};\n")
    (src/"paper-hover.js").write_bytes(b"export class PaperHover {}\n")
    (src/"atlas.css").write_bytes(b"body{}\n")
    (src/"atlas.js").write_bytes(b'import {range} from "./date-range.js";\n')
    monkeypatch.setattr(publish,"PACKAGE",src.parent)
    full,refreshed=tmp_path/"full",tmp_path/"refreshed";full.mkdir();refreshed.mkdir()
    publish.install_web_assets(full)
    publish.install_web_assets(refreshed,THRESHOLD_VIEWER)
    assert "progress.html?v=" in (full/"index.html").read_text()
    assert (refreshed/"index.html").read_bytes()==(full/"index.html").read_bytes()


@pytest.mark.parametrize("threshold",[10,20,50,100])
def test_all_eligible_groups_exported_in_order(tmp_path,threshold):
    papers=[dict(id=str(i),paper_id=str(i),title=str(i),likes=threshold+1,abstract="x") for i in range(12)]
    knn=np.array([[i]+[j for j in range(12) if j!=i][:10] for i in range(12)])
    geo=dict(neighbors=knn[:,1:11],xy=np.zeros((12,2)),labels=np.full(12,-1),strength=np.zeros(12),
             pca=np.arange(36).reshape(12,3))
    docs=tmp_path/"docs";docs.mkdir()
    manifest=dict(count=12,ended_at="2026-11-26",threshold_exclusive=threshold)
    evaluation={"seeds":[dict(seed=42,umap_recall=.2,pca_recall=.1,shuffled_recall=.01)]}
    export_data(tmp_path,docs,manifest,papers,geo,{},evaluation)
    site=local_catalog(docs)
    if threshold==10:
        assert site["paper_parts"]==["points/0.json"] and site["paper_count"]==12
        controls=json.loads((docs/site["controls"]["file"]).read_bytes())
        np.testing.assert_array_equal(controls["pca"],geo["pca"][:,:2])
        assert controls["shuffled"]==np.random.default_rng(42).permutation(12).tolist()
    name=site.get("csv","papers.csv")
    with (gzip.open if name.endswith(".gz") else open)(docs/name,"rt",encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    if threshold<=20:
        assert json.loads((docs/"abstracts"/"0.json").read_text())==[p["abstract"] for p in papers]
        assert all("abstract" not in p for p in site["papers"])
    assert [r["id"] for r in rows]==[p["id"] for p in site["papers"]]==[p["id"] for p in papers]
    assert site["unassigned"]==12 and all(len(p["neighbors"])==10 for p in site["papers"])
    assert site["threshold_exclusive"]==threshold
    papers[0]["likes"]=threshold
    with pytest.raises(ValueError,match="threshold"):export_data(tmp_path,docs,manifest,papers,geo,{})
