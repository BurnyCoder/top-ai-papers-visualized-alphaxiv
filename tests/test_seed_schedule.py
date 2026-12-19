"""Use the frozen snapshot and the production release entry points to check a sensitivity hold."""
import hashlib
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader
import pytest

from atlas.full_build import build_full
from atlas.full_geometry import evaluate_full
from atlas.full_site import install_site
from atlas.io import file_hash, read_json, save_json
from atlas.seed_schedule import SEEDS, schedule_sensitivity, sensitivity_deferred
from test_full_release import fixture, report_inputs


def test_full_catalog_viewer_and_pinned_paper_on_the_dataset_card(tmp_path,monkeypatch):
    import httpx
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import run_full_study as driver
    folder=tmp_path/"results"/"fixture"
    save_json(folder/"manifest.json",dict(count=48))
    save_json(folder/"display-seed.json",dict(metrics=dict(seed=42,clusters=2,unassigned_fraction=.25,
              umap_recall=.2,pca_recall=.1,shuffled_recall=.05)))
    output=tmp_path/"README.md"
    old="---\nconfigs:\n- config_name: default\n---\n\n# Paper Atlas\n\nEarlier edition and its results.\n"
    def public(url,**kwargs):
        body=output.read_text(encoding="utf-8") if output.is_file() else old
        return httpx.Response(200,text=body,request=httpx.Request("GET",url))
    monkeypatch.setattr(driver.httpx,"get",public)
    for _ in range(2):
        driver.root_card(folder,tmp_path,display_revision="frozen")
    card=output.read_text(encoding="utf-8")
    assert card.count("path: snapshots/fixture/tables/papers.parquet")==1
    assert card.count("Earlier edition and its results.")==1 and "config_name: default" in card
    assert "/resolve/frozen/snapshots/fixture/seed-42-report/paper.pdf" in card
    assert card.count("<!-- full-feed:open -->")==1 and "20.00%" in card


def test_repeated_defer_and_explicit_resume(tmp_path):
    folder=tmp_path/"results"/"fixture"
    save_json(folder/"manifest.json", {"population": "all paper groups"})
    assert not sensitivity_deferred(folder)
    held = schedule_sensitivity(folder, defer=True)
    assert sensitivity_deferred(folder) and held["sensitivity_seeds"] == list(SEEDS[1:])
    assert schedule_sensitivity(folder, defer=True) == held
    attempted=subprocess.run([sys.executable,"-m","atlas.cli","refresh","--snapshot","fixture","--through","evaluate"],
                             cwd=tmp_path,capture_output=True,text=True)
    assert attempted.returncode==75 and "deferred" in attempted.stderr
    assert not (tmp_path/"logs").exists() and not (folder/"evaluation.json").exists()
    with pytest.raises(ValueError, match="deferred"):
        evaluate_full(folder, lambda *args: pytest.fail("Started numerical work during the hold"))
    assert schedule_sensitivity(folder, defer=False)["status"] == "enabled"
    assert not sensitivity_deferred(folder)


def test_single_seed_build_validates_all_rows_and_preserves_pending_research(tmp_path):
    folder = tmp_path/"results"/"fixture"
    fixture(folder)
    report_inputs(folder)
    ev = read_json(folder/"evaluation.json")
    save_json(folder/"display-seed.json", dict(snapshot="fixture", n=ev["n"], metrics=ev["seeds"][0],
                                              pca_ablation=ev["pca_ablation"],tagged=ev["tagged"]))
    (folder/"evaluation.json").unlink()
    schedule_sensitivity(folder, defer=True)
    release = build_full(folder, lambda *a, **k: None, project=tmp_path)
    audit = read_json(folder/"display-map-audit.json")
    assert audit["count"] == ev["n"] and audit["all_id_sequences_equal"]
    assert read_json(release/"web"/"catalog.json")["recall"]["umap"] == ev["seeds"][0]["umap_recall"]
    assert read_json(release/"edition.json")["base"] == "web/"
    assert read_json(release/"edition.json")["report"]=="seed-42-report/paper.pdf"
    paper=PdfReader(release/"seed-42-report"/"paper.pdf")
    from PIL import Image
    supplement=tmp_path/"reports"/"experiments"/folder.name/"seed-42"
    poster=PdfReader(supplement/"poster.pdf").pages[0]
    assert float(poster.mediabox.width)==pytest.approx(140*72/2.54,abs=.01)
    assert float(poster.mediabox.height)==pytest.approx(90*72/2.54,abs=.01)
    assert "20.00%" in poster.extract_text() and "seed 42" in poster.extract_text().lower()
    with Image.open(supplement/"social.png") as card:
        assert card.size==(1600,900)
    with Image.open(supplement/"poster.png") as preview:
        assert preview.size[0]/preview.size[1]==pytest.approx(140/90,abs=.01)
    assert (supplement/"paper.pdf").read_bytes()==(release/"seed-42-report"/"paper.pdf").read_bytes()
    pages=" ".join(" ".join(page.extract_text().split()) for page in paper.pages)
    assert len(paper.pages)>=5 and "Burian" in paper.metadata.author and "References" in pages
    assert "Hypercurious Lab" in paper.pages[0].extract_text() and "burian.lib@gmail.com" in paper.pages[0].extract_text()
    assert "deferred" in pages and "Human cleanup and rewriting are in progress." in pages
    assert "The registered directional hypothesis was" not in pages
    assert not any((folder/f).exists() for f in ("evaluation.json","release-audit.json"))
    assert not (release/"paper.pdf").exists()
    target = tmp_path/"pages"
    install_site(target, folder.name, revision="pinned-commit", report=read_json(release/"edition.json")["report"])
    assert "/resolve/pinned-commit/" in read_json(target/"edition.json")["base"]


def test_recovered_names_must_match_every_saved_receipt(tmp_path, monkeypatch):
    import json
    from atlas.batch_inputs import open_inputs
    from atlas.batch_jobs import setup
    from atlas.io import file_hash
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import run_full_study as driver

    folder = tmp_path/"results"/"fixture"
    work = folder/"work"
    member = work/"artifacts"/"seed-42"/"labels.npy"
    member.parent.mkdir(parents=True)
    member.write_bytes(b"fixture memberships")
    save_json(work/"published-main.json", {"phase":"main","hub":"published"})
    save_json(work/"artifacts"/"label-inputs.json", {"clusters":1,"memberships_sha256":file_hash(member)})
    name = {"name":"Paper optics","evidence":["a","b"]}
    with open_inputs(folder) as db:
        setup(db)
        db.execute("INSERT INTO label_tasks VALUES(0,?,?)",("{}",json.dumps(name)))
    assert not driver.verified_saved_names(folder)
    save_json(folder/"labels.json", {"0":name})
    assert driver.verified_saved_names(folder)
    save_json(folder/"labels.json", {"0":{**name,"evidence":["a","z"]}})
    with pytest.raises(ValueError,match="ledger"):
        driver.verified_saved_names(folder)


def test_export_overlaps_label_publication_and_render_waits_for_revision(tmp_path, monkeypatch):
    import threading
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import run_full_study as driver

    folder = tmp_path/"snapshot"
    export_started = threading.Event()
    publishing = threading.Event()
    published = threading.Event()
    files = (tmp_path/"release", {"count":3})
    def publish(f,phase,staged=None):
        assert f==folder and phase=="labels"
        publishing.set()
        assert export_started.wait(5)
        published.set()
    def export(f,progress,*,display_only):
        assert f==folder and display_only and publishing.wait(5)
        export_started.set()
        return files
    def display(f,*,public_data):
        assert f==folder and published.is_set() and public_data is files
    monkeypatch.setattr(driver,"publish_phase_checkpoint",publish)
    monkeypatch.setattr(driver,"write_public_data",export)
    monkeypatch.setattr(driver,"publish_display_map",display)
    driver.publish_names_and_display(folder)


def test_restart_publishes_only_first_map_and_resume_reopens_evaluation(tmp_path,monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import check_full_pages
    import publish_display_data
    import run_full_study as driver
    from resume_windows import study_finished
    from stage_full_hub import stage
    from atlas.full_archive import restore_source

    snapshot="fixture"
    folder=tmp_path/"results"/snapshot
    fixture(folder)
    report_inputs(folder)
    ev=read_json(folder/"evaluation.json")
    (folder/"evaluation.json").unlink()
    save_json(folder/"display-seed.json",dict(snapshot=snapshot,n=ev["n"],metrics=ev["seeds"][0],
                                            pca_ablation=ev["pca_ablation"],tagged=ev["tagged"]))
    save_json(folder/"cost-preflight.json",dict(uncached_tokens=48,embedding_usd=0,distinct_inputs=48,cached_inputs=0))
    save_json(folder/"batch-spend.json",dict(confirmed_usd=0,held_usd=0,cap_usd=65))
    schedule_sensitivity(folder,defer=True)
    work=folder/"work"
    save_json(folder/"embedding-info.json",dict(model="fixture-encoder",rows=ev["n"],dimensions=2))
    save_json(work/"hub"/"snapshots"/snapshot/"embeddings"/"index.json",dict(shape=[ev["n"],2]))
    (tmp_path/"README.md").write_text("<!-- results-all:start -->\n<!-- results-all:end -->\n")
    for phase in ("census","embeddings","main","labels"):
        save_json(work/f"published-{phase}.json",dict(phase=phase,hub="fixture-inputs"))
    assert not study_finished(work)
    for name,value in dict(ROOT=tmp_path,RESULTS=folder.parent,CACHE=tmp_path/"cache").items():
        monkeypatch.setattr(driver,name,value)
    monkeypatch.setattr(sys,"argv",["run_full_study.py",snapshot,"--publish"])
    stages,commands,commits=[],[],[]
    monkeypatch.setattr(driver,"Progress",lambda snapshot:lambda stage,*a,**kw:stages.append(stage))
    monkeypatch.setattr(driver,"command",lambda command:commands.append(command))
    monkeypatch.setattr(driver,"get_revision",lambda ref:"frozen-sha")
    import httpx
    monkeypatch.setattr(driver.httpx,"get",lambda url,**kwargs:httpx.Response(200,
        text="---\nconfigs:\n- config_name: default\n---\n# Atlas\n",request=httpx.Request("GET",url)))
    monkeypatch.setattr(driver,"publish_git",lambda f,phase,report:commits.append(phase) or "git-sha")

    def tree(client,revision,prefix,*,recursive=False):
        destination=work/"display-hub"
        assert revision=="frozen-sha"
        for path in (destination/prefix).glob("**/*" if recursive else "*"):
            if path.is_file():
                data=path.read_bytes()
                yield dict(path=path.relative_to(destination).as_posix(),size=len(data),
                           oid=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest())

    def browser_check(f,url,*,revision,display_only):
        edition=read_json(tmp_path/"docs"/"all"/"edition.json")
        assert display_only and f"/{revision}/" in edition["base"]
        assert "95% seed interval was" not in (tmp_path/"reports"/"experiments"/snapshot/"display-map.md").read_text()
        save_json(f/"public-display-browser-verification.json",dict(snapshot=snapshot,version=revision))

    monkeypatch.setattr(publish_display_data,"remote_files",tree)
    monkeypatch.setattr(check_full_pages,"check",browser_check)
    driver.main()
    assert stages[-1]==driver.DEFERRED_STAGE and study_finished(work)
    assert f"Explore all {ev['n']:,} papers" in (tmp_path/"README.md").read_text()
    assert not (work/"published-evaluation.json").exists() and not (work/"published-release.json").exists()
    assert commits==["display-map","display-verification"] and len(commands)==5
    assert commands[-2][4] == f"studies/all/presentations/{snapshot}" and commands[-1][4]=="README.md"
    published_commands, published_commits = list(commands), list(commits)
    source=stage(folder,"main")
    restored=tmp_path/"fresh"/snapshot
    restore_source(source,restored,with_vectors=False,display_only=True)
    restored_release=build_full(restored,lambda *a,**kw:None,project=restored)
    report=Path("seed-42-report/paper.pdf")
    assert file_hash(restored_release/report)==file_hash(work/"artifacts"/"release"/report)
    driver.main()
    assert commands==published_commands and commits==published_commits
    schedule_sensitivity(folder,defer=False)
    assert not study_finished(work)
    def observe_resume(command):
        assert command[-2:]==["--through","evaluate"]
        raise RuntimeError("Observed the explicit resumption")
    monkeypatch.setattr(driver,"command",observe_resume)
    with pytest.raises(RuntimeError,match="explicit resumption"):driver.main()
