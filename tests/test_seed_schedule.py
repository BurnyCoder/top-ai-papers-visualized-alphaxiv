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
    pages=" ".join(" ".join(page.extract_text().split()) for page in paper.pages)
    assert len(paper.pages)==5 and "Burian" in paper.metadata.author
    assert "Hypercurious Lab" in paper.pages[0].extract_text() and "burian.lib@gmail.com" in paper.pages[0].extract_text()
    assert "deferred" in pages and "Human cleanup and rewriting are in progress." in pages
    assert "The registered directional hypothesis was" not in pages
    assert not any((folder/f).exists() for f in ("evaluation.json","release-audit.json"))
    assert not (release/"paper.pdf").exists()
    target = tmp_path/"pages"
    install_site(target, folder.name, revision="pinned-commit", report=read_json(release/"edition.json")["report"])
    assert "/resolve/pinned-commit/" in read_json(target/"edition.json")["base"]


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
    assert commits==["display-map","display-verification"] and len(commands)==3
    source=stage(folder,"main")
    restored=tmp_path/"fresh"/snapshot
    restore_source(source,restored,with_vectors=False,display_only=True)
    restored_release=build_full(restored,lambda *a,**kw:None,project=restored)
    report=Path("seed-42-report/paper.pdf")
    assert file_hash(restored_release/report)==file_hash(work/"artifacts"/"release"/report)
    driver.main()
    assert len(commands)==3 and len(commits)==2
    schedule_sensitivity(folder,defer=False)
    assert not study_finished(work)
    def observe_resume(command):
        assert command[-2:]==["--through","evaluate"]
        raise RuntimeError("Observed the explicit resumption")
    monkeypatch.setattr(driver,"command",observe_resume)
    with pytest.raises(RuntimeError,match="explicit resumption"):driver.main()
