"""Resume the named full study and publish its measured checkpoints to the project's existing GitHub and Hub repos."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import httpx
from filelock import FileLock

from atlas.batch_inputs import open_inputs
from atlas.full_archive import EVIDENCE_FILES, METADATA
from atlas.full_export import write_public_data
from atlas.full_labels import full_labels
from atlas.hub_embeddings import API,REPO
from atlas.io import CACHE,HUB,PAGES,RESULTS,ROOT,Progress,now,read_json,save_json
from atlas.seed_schedule import DEFERRED_STAGE, sensitivity_deferred
from embedding_downloads import DOWNLOADS,write_downloads
from embedding_transfer import upload_embeddings
from stage_full_hub import stage
from verify_full_hub import verify

PHASES=("census","embeddings","main","labels","evaluation","release")
THROUGH=dict(census="collect",embeddings="embed",main="main",labels="label",evaluation="evaluate")


def command(parts,*,env=None,capture=False):
    result=subprocess.run(parts,cwd=ROOT,check=True,env=env,encoding="utf-8",capture_output=capture)
    return result.stdout.strip() if capture else None


def get_revision(revision):
    response=httpx.get(f"{API}/revision/{revision}",timeout=60)
    if response.status_code==404:return None
    response.raise_for_status()
    return response.json()["sha"]


def root_card(folder,target,*,display_revision=None,card_revision="main"):
    """Keep earlier configurations and describe the public paper for the edition being released."""
    card=httpx.get(f"{HUB}/resolve/{card_revision}/README.md",follow_redirects=True,timeout=60)
    card.raise_for_status()
    header,front,body=card.text.replace("\r\n","\n").split("---",2)
    name=folder.name
    entry=f"  - split: train\n    path: snapshots/{name}/tables/papers.parquet"
    if entry not in front:
        if "configs:\n" not in front:raise ValueError("Unexpected Hub dataset-card configuration")
        front=front.replace("configs:\n",f"configs:\n- config_name: 'all-{name}'\n  data_files:\n{entry}\n",1)
    mark="<!-- full-feed:open -->";end="<!-- full-feed:close -->"
    if display_revision:
        from atlas.full_report import display_scores
        metric=read_json(folder/"display-seed.json")["metrics"]
        rows=read_json(folder/"manifest.json")["count"]
        base=f"{HUB}/resolve/{display_revision}/snapshots/{name}"
        section=(f"{mark}\n\n## Full-catalog atlas\n\nThe frozen {name} edition contains {rows:,} "
                 f"papers across all public like counts. {display_scores(metric)} HDBSCAN found "
                 f"{metric['clusters']:,} groups and left {metric['unassigned_fraction']:.2%} of papers "
                 f"unassigned. The cross-seed interval and cluster stability are deferred.\n\n"
                 f"[Open the map]({PAGES}all/) · [Dated paper]({base}/seed-42-report/paper.pdf) · "
                 f"[All embeddings]({base}/embeddings/index.json) · [Download Parquet]({base}/tables/papers.parquet) · "
                 f"[Poster](studies/all/presentations/{name}/poster.pdf) · [Results and controls]({base}/seed-42-report/summary.md)\n\n{end}")
    else:
        section=(f"{mark}\n\n[Explore the full alphaXiv feed]({PAGES}all/) · [Dated corpus and vectors]"
                 f"(snapshots/{name}) · [Research paper](snapshots/{name}/reports/paper.pdf)\n\n{end}")
    if mark in body and end in body:
        body=body.split(mark,1)[0]+section+body.split(end,1)[1]
    else:
        title,content=body.lstrip().split("\n",1)
        body="\n\n"+title+"\n\n"+section+"\n\n## Earlier editions\n"+content
    (target/"README.md").write_text(header+"---"+front+"---"+body,encoding="utf-8",newline="\n")


def publish_hub(folder,phase,resume_staged=None):
    target=(folder/"work"/"hub"/"snapshots"/folder.name if resume_staged is not None else stage(folder,phase))
    if phase=="release":
        root=target.parent.parent
        root_card(folder,root)
        command(["hf","upload-large-folder",REPO,str(root),"--type","dataset","--num-workers","4","--no-bars"])
        tag="atlas-"+folder.name
        existing=get_revision(tag)
        revision=existing or get_revision("main")
        evidence=verify(target,folder.name,revision)
        if existing is None:
            command(["hf","repos","tag","create",REPO,tag,"--type","dataset","--revision",revision])
        if get_revision(tag)!=revision:raise ValueError("Published version tag points to a different commit")
        save_json(folder/"public-hub-verification.json",{**evidence,"tag":tag,"verified_at":now()})
    elif phase=="embeddings":
        revision,checked=upload_embeddings(folder,target,resume_staged or 0)
        receipt=folder/"public-embedding-verification.json"
        save_json(receipt,dict(verified_at=now(),**checked))
        command(["hf","upload",REPO,str(receipt),f"studies/all/verifications/{folder.name}-embeddings.json",
                 "--type","dataset","--commit-message","Verify every published vector shard and its paper rows"])
        command(["hf","upload",REPO,str(write_downloads()),"EMBEDDINGS.md","--type","dataset",
                 "--commit-message","Add the verified full-catalog embeddings to the download index"])
    else:
        upload=["hf","upload",REPO,str(target),f"snapshots/{folder.name}","--type","dataset",
                "--commit-message",f"Publish full-feed {phase} checkpoint"]
        if (folder/"public-embedding-verification.json").is_file():
            upload.extend(["--exclude","embeddings/*"])
        command(upload)
        revision=get_revision("main")
        remote=httpx.get(f"{HUB}/resolve/{revision}/snapshots/{folder.name}/manifest.json",follow_redirects=True,timeout=90)
        remote.raise_for_status()
        if remote.json()!=read_json(folder/"manifest.json"):raise ValueError("Published census manifest differs")
    return revision


def checkpoint(folder,phase,revision):
    from atlas.full_report import display_scores

    run=ROOT/"reports"/"experiments"/folder.name
    run.mkdir(parents=True,exist_ok=True)
    m=read_json(folder/"manifest.json")
    lines=[f"# Full feed · {phase}",f"Recorded {now()}.",
           f"The chronological census contains {m['count']:,} unique paper groups. "
           f"It includes {m['zero_likes']:,} zero-like papers and {m['title_only']:,} title-only inputs."]
    price=read_json(folder/"cost-preflight.json")
    lines.append(f"Exact tokenization identified {price['uncached_tokens']:,} uncached embedding tokens. "
                 f"Their Batch price is USD {price['embedding_usd']}.")
    for name,describe in (
        ("embedding-info.json",lambda d:f"The saved {d['model']} matrix has {d['rows']:,} rows and {d['dimensions']:,} columns."),
        ("display-seed.json",lambda d:display_scores(d["metrics"])),
        ("labels.json",lambda d:f"Luna supplied names and member-paper evidence for {len(d):,} groups."),
        ("evaluation.json",lambda d:f"The primary mean difference was {100*d['primary']['mean_difference']:.2f} percentage points. "
             f"The 95% seed interval was {100*d['primary']['ci95'][0]:.2f} to {100*d['primary']['ci95'][1]:.2f}."),
        ("batch-spend.json",lambda d:f"Usage receipts total USD {d['confirmed_usd']:.4f}, with USD {d['held_usd']:.4f} held against a USD {d['cap_usd']:.2f} limit.")):
        if (folder/name).exists():lines.append(describe(read_json(folder/name)))
    if (folder/"public-embedding-verification.json").exists():
        vector=read_json(folder/"public-embedding-verification.json")
        lines.append(f"[Download the {vector['shards']} verified vector shards]({vector['vectors']}) · "
                     f"[Paper IDs in matrix order]({vector['paper_ids']})")
    if phase in ("display-map","display-verification"):
        metrics=read_json(folder/"display-seed.json")["metrics"]
        lines.append(f"The display fit has {metrics['clusters']:,} named clusters. "
                     f"{metrics['unassigned_fraction']:.2%} of papers are unassigned. "
                     "Seeds 43–51 are deferred. The registered cross-seed interval and cluster stability are pending.")
        lines.append(f"[Explore the map]({PAGES}all/) · "
                     f"[Single-seed paper]({HUB}/resolve/{revision}/snapshots/{folder.name}/seed-42-report/paper.pdf) · "
                     f"[Single-seed scores, subject agreement and PCA clustering ablation]"
                     f"({HUB}/resolve/{revision}/snapshots/{folder.name}/display-seed.json)")
    lines.append(f"[Dated evidence]({HUB}/tree/{revision}/snapshots/{folder.name}) · [Preregistration](../../all/preregistration.md)")
    path=run/f"{phase}.md"
    path.write_text("\n\n".join(lines)+"\n",encoding="utf-8",newline="\n")
    return path


def publish_git(folder,phase,report):
    """An isolated temporary Git index publishes only measured files, preserving the working branch and staging area."""
    paths=[report,*[folder/n for n in (*METADATA,*EVIDENCE_FILES,"public-embedding-verification.json","public-hub-verification.json","public-browser-verification.json")
           if n!="papers.jsonl.gz" and (folder/n).exists() and (folder/n).stat().st_size<40_000_000]]
    if phase=="embeddings":paths.append(DOWNLOADS)
    if phase=="display-map":
        paths.append(ROOT/"docs"/"all")
        presentation=report.parent/"seed-42"
        if presentation.is_dir():
            paths.append(presentation)
    if phase=="release":
        paths.extend([ROOT/"docs"/"all",ROOT/"reports"/"all"])
        paths.extend(ROOT/"docs"/d/name for d in ("","over-10","over-20","over-50") for name in ("index.html","atlas.js"))
    with tempfile.TemporaryDirectory(dir=folder/"work") as directory:
        tmp=Path(directory)
        env={**os.environ,"GIT_INDEX_FILE":str(tmp/"git-index")}
        def git(*args,capture=False):return command(["git",*args],env=env,capture=capture)
        git("fetch","origin","main")
        base=git("rev-parse","origin/main",capture=True)
        git("read-tree",base)
        git("add","--",*(str(p.relative_to(ROOT)) for p in paths))
        if phase in ("release","display-map"):
            previous=git("show",base+":README.md",capture=True)
            start,end="<!-- results-all:start -->","<!-- results-all:end -->"
            added=(ROOT/"README.md").read_text(encoding="utf-8").split(start,1)[1].split(end,1)[0]
            merged=previous.split(start,1)[0]+start+added+end+previous.split(end,1)[1]+"\n"
            md=tmp/"README.md";md.write_text(merged,encoding="utf-8",newline="\n")
            blob=git("hash-object","-w",str(md),capture=True)
            git("update-index","--add","--cacheinfo","100644,"+blob+",README.md")
        tree=git("write-tree",capture=True)
        if tree==git("rev-parse",base+"^{tree}",capture=True):return base
        title=f"Publish the {folder.name} {phase} research checkpoint"
        commit=git("commit-tree",tree,"-p",base,"-m",title,capture=True)
        branch=f"release/{folder.name}-{phase}-{tree[:8]}"
        remote=git("ls-remote","--heads","origin",branch,capture=True)
        if remote:
            git("fetch","origin","refs/heads/"+branch)
            if git("rev-parse","FETCH_HEAD^{tree}",capture=True)!=tree:raise ValueError("The checkpoint branch has a different tree")
        else:git("push","origin",commit+":refs/heads/"+branch)
        description=tmp/"body.md"
        description.write_text(report.read_text(encoding="utf-8"),encoding="utf-8")
        prs=json.loads(command(["gh","pr","list","--head",branch,"--base","main","--json","number"],capture=True))
        pr=str(prs[0]["number"]) if prs else command(["gh","pr","create","--head",branch,"--base","main",
                "--title",title,"--body-file",str(description)],capture=True)
        command(["gh","pr","merge",pr,"--merge"])
        return command(["gh","pr","view",pr,"--json","mergeCommit","--jq",".mergeCommit.oid"],capture=True)


def verified_saved_names(folder):
    """Resume a finished naming stage only when the frozen memberships and every stored answer agree."""
    work = folder/"work"
    if not all(path.is_file() for path in (work/"published-main.json",work/"artifacts"/"label-inputs.json",
                                           work/"batch.sqlite3",folder/"labels.json")):
        return False
    # With both checkpoint files present, full_labels verifies the assignment hash and reads the saved JSON.
    names = full_labels(folder, Progress(folder.name))
    expected = read_json(work/"artifacts"/"label-inputs.json")["clusters"]
    with open_inputs(folder) as db:
        checked = 0
        for group, raw in db.execute("SELECT id,result FROM label_tasks ORDER BY id"):
            if raw is None or names.get(str(group)) != json.loads(raw):
                raise ValueError(f"Saved name for topic {group} differs from the naming ledger")
            checked += 1
    if checked != expected or len(names) != checked:
        raise ValueError("Saved topic count differs from the naming ledger and membership checkpoint")
    return True


def publish_phase_checkpoint(folder,phase,staged=None):
    """Resume between Hub upload and Git publication using the recorded immutable revision."""
    work=folder/"work"
    uploaded=work/f"hub-published-{phase}.json"
    if uploaded.is_file():
        details=read_json(uploaded)
        hub,report=details["revision"],ROOT/details["report"]
    else:
        hub=publish_hub(folder,phase,staged)
        report=checkpoint(folder,phase,hub)
        save_json(uploaded,dict(revision=hub,report=report.relative_to(ROOT).as_posix()))
    commit=publish_git(folder,phase,report)
    save_json(work/f"published-{phase}.json",dict(phase=phase,hub=hub,github=commit,completed_at=now()))


def publish_names_and_display(folder):
    """Overlap the verified paper export with publishing the inputs, then render against the pinned revision."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        publishing=pool.submit(publish_phase_checkpoint,folder,"labels")
        public_data=write_public_data(folder,Progress(folder.name),display_only=True)
        publishing.result()
    publish_display_map(folder,public_data=public_data)


def publish_display_map(folder,*,public_data=None):
    """Release the first map independently of the remaining seeds, with resumable Hub and Pages checks."""
    from atlas.batch_run import artifacts
    from atlas.full_build import build_display_map,update_readme
    from atlas.full_site import install_site
    from check_full_pages import check
    from publish_display_data import publish_data

    work=folder/"work"
    progress=Progress(folder.name)
    receipt=work/"published-display-map.json"
    if not receipt.is_file():
        release=artifacts(folder)/"release"
        if not (folder/"display-map-audit.json").is_file() or not (release/"seed-42-report"/"paper.pdf").is_file():
            build_display_map(folder,progress,public_data=public_data,project=ROOT)
        hub=folder/"public-display-map-verification.json"
        if not hub.is_file():
            progress("Publish and verify display map files",0,1)
            save_json(hub,publish_data(folder,release,command,get_revision))
        verification=read_json(hub)
        revision=verification["revision"]
        site=work/"display-pages.json"
        if not site.is_file():
            report=f"{HUB}/resolve/{revision}/snapshots/{folder.name}/seed-42-report/paper.pdf"
            install_site(ROOT/"docs"/"all",folder.name,revision=revision,report=report,paper_table=release/"tables/papers.parquet")
            update_readme(ROOT,f"Explore all {verification['papers']:,} papers in the dated full-catalog atlas. "
                          "Point area shows positive like counts and hollow markers show zero likes. "
                          "Seed 42 supplies the layout and topic assignments. The sensitivity runs are deferred. "
                          f"[Open the map]({PAGES}all/) · [Seed 42 results]({report}) · "
                          f"[Download the data]({HUB}/tree/{revision}/snapshots/{folder.name})")
            commit=publish_git(folder,"display-map",checkpoint(folder,"display-map",revision))
            save_json(site,dict(github=commit,hub=revision))
        browser=folder/"public-display-browser-verification.json"
        if not browser.is_file():
            progress("Verify the deployed display map",0,1)
            check(folder,PAGES+"all/",revision=revision,display_only=True)
        for evidence in (hub,browser):
            command(["hf","upload",REPO,str(evidence),f"studies/all/verifications/{folder.name}-{evidence.name}",
                     "--type","dataset","--commit-message","Record full-catalog display map verification"])
        presentation=ROOT/"reports"/"experiments"/folder.name/"seed-42"
        if presentation.is_dir():
            command(["hf","upload",REPO,str(presentation),f"studies/all/presentations/{folder.name}",
                     "--type","dataset","--commit-message","Publish the measured display-seed paper and figures"])
            card=work/"display-card"
            card.mkdir(exist_ok=True)
            root_card(folder,card,display_revision=revision,card_revision=get_revision("main"))
            command(["hf","upload",REPO,str(card/"README.md"),"README.md","--type","dataset",
                     "--commit-message","Link the verified full-catalog edition from the dataset card"])
        commit=publish_git(folder,"display-verification",checkpoint(folder,"display-verification",revision))
        save_json(receipt,dict(hub=revision,github=commit,completed_at=now()))
    progress(DEFERRED_STAGE,1,1,seed=42)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--publish",action="store_true",required=True,help="Publish this run's measured checkpoints")
    cli.add_argument("--after-current",action="store_true",help="Take over after the running study driver releases its lock")
    cli.add_argument("--start-priced-queue",action="store_true",
                     help="Start embedding a prepared prefix after publishing the independent full-corpus price")
    cli.add_argument("--resume-staged-embeddings",nargs="?",const=0,type=int,metavar="WINDOWS_UPLOAD_PID",
                     help="Resume a prepared vector publication, optionally following a running Windows upload")
    args=cli.parse_args()
    if Path(args.snapshot).name!=args.snapshot or args.snapshot in (".",".."):cli.error("Invalid snapshot ID")
    folder=RESULTS/args.snapshot
    work=folder/"work";work.mkdir(parents=True,exist_ok=True)
    os.environ.setdefault("HF_XET_CACHE",str(work/"hf-xet-cache"))
    CACHE.mkdir(exist_ok=True)
    guard=FileLock(str(work/"study-driver.lock"))
    if args.after_current:print(now(),"Waiting for the running study driver to finish its current work",flush=True)
    with guard.acquire(timeout=-1 if args.after_current else 0,poll_interval=15):
        # The standalone collector may already be running, holding the ordinary pipeline lock.
        with FileLock(str(CACHE/"pipeline.lock")):pass
        try:
            for phase in PHASES:
                if phase=="evaluation" and sensitivity_deferred(folder) and not (folder/"evaluation.json").is_file():
                    publish_display_map(folder)
                    return
                receipt=work/f"published-{phase}.json"
                if receipt.exists():continue
                print(now(),phase,flush=True)
                uploaded=work/f"hub-published-{phase}.json"
                staged=args.resume_staged_embeddings if phase=="embeddings" else None
                if not uploaded.is_file():
                    atlas=[sys.executable,"-m","atlas.cli"]
                    if phase=="release":command([*atlas,"build","--snapshot",folder.name])
                    elif staged is None and not (phase=="labels" and verified_saved_names(folder)):
                        try:command([*atlas,"refresh","--all-papers","--snapshot",folder.name,"--through",THROUGH[phase]])
                        except subprocess.CalledProcessError:
                            if phase!="evaluation" or not sensitivity_deferred(folder):raise
                        if phase=="evaluation" and not (folder/"evaluation.json").is_file():
                            if sensitivity_deferred(folder):
                                publish_display_map(folder)
                                return
                            raise ValueError("The evaluation worker exited before writing the ten-seed results")
                    if phase=="census":
                        if args.start_priced_queue:
                            command([sys.executable,"scripts/start_priced_embedding_queue.py",folder.name])
                        command([*atlas,"preflight","--snapshot",folder.name])
                if (phase=="labels" and sensitivity_deferred(folder) and not (folder/"evaluation.json").is_file()
                        and not (folder/"display-map-audit.json").is_file()):
                    publish_names_and_display(folder)
                    return
                publish_phase_checkpoint(folder,phase,staged)
            verified=work/"published-verification.json"
            if not verified.exists():
                from check_full_pages import check
                Progress(folder.name)("Verify the deployed full edition",0,2)
                check(folder,PAGES+"all/")
                command(["hf","upload",REPO,str(folder/"public-browser-verification.json"),
                         f"studies/all/verifications/{folder.name}.json","--type","dataset",
                         "--commit-message","Verify the public full-catalog explorer on desktop and mobile"])
                hub=get_revision("atlas-"+folder.name)
                commit=publish_git(folder,"verification",checkpoint(folder,"verification",hub))
                save_json(verified,dict(hub=hub,github=commit,completed_at=now()))
            Progress(folder.name)("Full edition published",len(PHASES),len(PHASES))
        except Exception as error:
            Progress(folder.name)("Stopped",0,None,error=str(error))
            raise


if __name__=="__main__":main()
