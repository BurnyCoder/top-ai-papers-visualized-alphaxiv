"""The atlas entry point composes census, remote inference, analysis and offline publication."""
import argparse
import re
import json
from decimal import Decimal
from datetime import datetime, timezone

from dotenv import load_dotenv
from filelock import FileLock
from .io import LOG, RESULTS, ROOT, Progress, papers_at, read_json, start_log
from .editions import CAPPED, CURRENT_THRESHOLD

STAGES = ("collect", "embed", "main", "label", "evaluate", "build")


def refresh(folder, through, progress, threshold=None, max_api_usd=None):
    """Stop only at complete, reusable stage boundaries."""
    from .collect import collect
    if threshold is None and not (folder/"manifest.json").exists():threshold=CURRENT_THRESHOLD
    manifest=collect(folder, progress, threshold, anonymous=threshold in CAPPED or max_api_usd is not None)
    if through == "collect":
        return
    from .inference import embed, name_clusters
    from .budget import CreditBudget, JOURNAL, cost_report
    budget=None
    ledger=folder/JOURNAL
    if manifest["threshold_exclusive"] in CAPPED or max_api_usd is not None or ledger.exists():
        if max_api_usd is None and ledger.exists():
            with ledger.open("rb") as f:max_api_usd=Decimal(json.loads(f.readline())["cap_micro_usd"])/1000000
        limit=max_api_usd if max_api_usd is not None else Decimal(50)
        if manifest["threshold_exclusive"] in CAPPED and limit>50:raise ValueError("This study has a USD 50 ceiling")
        budget=CreditBudget(folder,limit,fractional=manifest["threshold_exclusive"]==10)
    papers = papers_at(folder)
    vectors = embed(folder, papers, progress,budget=budget)
    if budget:cost_report(folder)
    if through == "embed":
        return
    from .geometry import geometry, evaluate
    main = geometry(folder, vectors, progress)
    if through == "main":
        return
    name_clusters(folder, papers, vectors, main["labels"], progress,budget=budget)
    if budget:cost_report(folder)
    if through == "label":
        return
    evaluate(folder, papers, vectors, progress)
    if through != "evaluate":
        from .publish import build
        build(folder, progress)


def full_edition(folder):
    if (folder/"manifest.json").is_file():
        return read_json(folder/"manifest.json").get("population")=="all paper groups"
    return (folder/"work"/"full-collection.json").is_file()


def refresh_full(folder,through,estimate,progress):
    from .full_catalog import collect_all
    manifest=collect_all(folder,progress,estimate=estimate)
    progress("Full-catalog census verified",manifest["count"],manifest["count"])
    if through=="collect":return
    from .batch_run import full_embed
    full_embed(folder,progress)
    if through=="embed":return
    from .full_geometry import evaluate_full
    evaluate_full(folder,progress,display_only=True)
    if through=="main":return
    from .full_labels import full_labels
    full_labels(folder,progress)
    if through=="label":return
    from .seed_schedule import sensitivity_deferred
    if sensitivity_deferred(folder):
        if through=="evaluate" and not (folder/"evaluation.json").is_file():
            raise RuntimeError("The requested ten-seed evaluation is deferred")
        progress("Display seed complete with sensitivity seeds deferred",1,1,seed=42)
    else:
        evaluate_full(folder,progress)
    if through=="build":
        from .full_build import build_full
        build_full(folder,progress)


def main():
    parser = argparse.ArgumentParser(description="alphaXiv Paper Atlas")
    commands = parser.add_subparsers(dest="action", required=True)
    update = commands.add_parser("refresh", help="Collect a new snapshot or resume a named one")
    update.add_argument("--snapshot", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ"))
    update.add_argument("--through", choices=STAGES, default="build")
    update.add_argument("--threshold", type=int, help="Select a historical exclusive public-like cutoff. New editions default to all papers.")
    update.add_argument("--all-papers", action="store_true", help="Collect the entire chronological paper feed, including zero likes")
    update.add_argument("--spool-pages", action="store_true", help="Checkpoint new full-feed pages on the project disk before archiving them")
    update.add_argument("--estimate-rows", type=int, default=0, help="Optional full-catalog page-search starting point; never a cutoff")
    update.add_argument("--max-api-usd",type=Decimal,help="Hard cumulative reservation ceiling for this snapshot")
    rebuild = commands.add_parser("build", help="Rebuild static outputs from the frozen files without API calls")
    rebuild.add_argument("--snapshot", required=True)
    publication = rebuild.add_mutually_exclusive_group()
    publication.add_argument("--paper-only", action="store_true",
                             help="Rebuild the multiscale research paper from published records without running models")
    publication.add_argument("--graphics-only", action="store_true",
                             help="Rebuild the multiscale conference poster and X summary image offline")
    xyz = commands.add_parser("umap-3d", help="Fit, resume and export the exploratory full-catalog 3D display offline")
    xyz.add_argument("--snapshot", required=True)
    xyz.add_argument("--artifacts", help="Numerical archive containing embeddings.npy and the frozen graph")
    sensitivity = commands.add_parser("sensitivity", help="Defer or re-enable only the nine repeat seeds for a full snapshot")
    sensitivity.add_argument("setting", choices=("defer", "resume"))
    sensitivity.add_argument("--snapshot", required=True)
    preflight = commands.add_parser("preflight",help="Price every uncached input in a verified full catalog without model calls")
    preflight.add_argument("--snapshot",required=True)
    monitor = commands.add_parser("monitor", help="Serve the local run dashboard on loopback")
    monitor.add_argument("--port", type=int, default=8765)
    monitor.add_argument("--hierarchy", action="store_true", help="Inspect local Qwen topic naming progress")
    posthoc = commands.add_parser("posthoc", help="Run one exploratory analysis on a frozen snapshot")
    posthoc.add_argument("--snapshot", required=True)
    posthoc.add_argument("--analysis", required=True,
                         choices=("stats", "tsne", "clusters", "subsample", "seed-pairs", "hierarchy",
                                  "hierarchy-pilot", "hierarchy-names", "hierarchy-audit", "hierarchy-export",
                                  "semantic-check", "semantic-english", "semantic-multilingual", "semantic-openai",
                                  "semantic-package-english", "semantic-package-multilingual", "semantic-package-openai"),
                         help="See the dated protocols in reports/posthoc")
    readme = commands.add_parser("readme", help="Regenerate the README comparison tables and neighbor examples from saved results")
    readme.add_argument("--results", help="Folder holding the snapshot results; defaults to ATLAS_RESULTS in .env, then ./results")
    args = parser.parse_args()
    if args.action=="refresh" and args.threshold is not None and args.threshold < 0:
        parser.error("The exclusive vote threshold must be nonnegative")
    if args.action == "monitor":
        from .monitor import serve
        if args.hierarchy:
            load_dotenv(ROOT / ".env", override=False)
            return serve(args.port, hierarchy=True)
        return serve(args.port)
    if args.action == "readme":
        # Results can live outside the checkout, so the location is local configuration rather than code.
        load_dotenv(ROOT / ".env", override=False)
        from .readme import write_readme
        start_log("readme")
        write_readme(ROOT, args.results or RESULTS)
        return
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}", args.snapshot):
        parser.error("Use a snapshot name made from letters, numbers, underscores and hyphens")
    if args.action == "umap-3d":
        from .umap3d import locations, run
        load_dotenv(ROOT / ".env", override=False)
        start_log(args.snapshot + "-umap-3d")
        run(*locations(args.snapshot, args.artifacts))
        return
    if args.action == "posthoc":
        load_dotenv(ROOT / ".env", override=False)
        from .posthoc import run as posthoc
        start_log(f"{args.snapshot}-posthoc-{args.analysis}")
        posthoc(RESULTS / args.snapshot, args.analysis)
        return
    folder = RESULTS / args.snapshot
    if args.action == "build" and (args.paper_only or args.graphics_only):
        from .hierarchy import SNAPSHOT
        if args.graphics_only:
            from .multiscale_graphics import build
        else:
            from .multiscale_paper import build
        if args.snapshot != SNAPSHOT:
            parser.error(f"The published multiscale study uses --snapshot {SNAPSHOT}")
        start_log(args.snapshot + ("-multiscale-graphics" if args.graphics_only else "-multiscale-paper"))
        build(folder, ROOT)
        return
    full=full_edition(folder)
    if args.action == "sensitivity":
        if not full:
            parser.error("Choose an existing full-catalog snapshot")
        from .seed_schedule import schedule_sensitivity
        print(json.dumps(schedule_sensitivity(folder, defer=args.setting=="defer"), indent=2))
        return
    if args.action=="refresh":
        from .batch_inputs import CAP_USD
        new_edition=not (folder/"manifest.json").exists() and not any((folder/"work").glob("feed-*"))
        full=full or args.all_papers or (new_edition and args.threshold is None and args.max_api_usd in (None,Decimal(CAP_USD)))
        if full:
            from .seed_schedule import sensitivity_deferred
            if args.threshold is not None or args.max_api_usd not in (None,Decimal(CAP_USD)):
                parser.error(f"The registered all-paper edition uses no threshold and a USD {CAP_USD} Batch ceiling")
            if args.through=="evaluate" and sensitivity_deferred(folder) and not (folder/"evaluation.json").is_file():
                parser.exit(75,"The nine sensitivity repeats are deferred. The seed-42 map can publish independently.\n")
        elif args.spool_pages:
            parser.error("--spool-pages applies to the full chronological feed")
    folder.mkdir(parents=True, exist_ok=True)
    start_log(args.snapshot)
    progress = Progress(args.snapshot)
    # A single output directory is shared by offline reports and the browser build.
    from .io import CACHE
    CACHE.mkdir(exist_ok=True)
    with FileLock(str(CACHE / "pipeline.lock"), timeout=0):
        try:
            if args.action == "refresh":
                load_dotenv(ROOT / ".env", override=True)
                if full:
                    if args.spool_pages:
                        from .feed_spool import MARKER
                        (folder / "work").mkdir(exist_ok=True)
                        (folder / "work" / MARKER).touch()
                    refresh_full(folder,args.through,args.estimate_rows,progress)
                else:
                    refresh(folder, args.through, progress, args.threshold, args.max_api_usd)
            elif args.action == "preflight":
                from .batch_inputs import prepare_inputs
                from .batch_run import funding_check
                funding_check(folder,prepare_inputs(folder,progress))
            elif full:
                from .full_build import build_full
                build_full(folder,progress)
            else:
                from .publish import build
                build(folder, progress)
            if args.action == "build":
                # A rebuilt edition can change the cross-edition table; skip with a warning if another edition is absent.
                from .readme import write_readme
                write_readme(ROOT, RESULTS, strict=False)
        except Exception as error:
            progress("Stopped", 0, None, error=str(error))
            LOG.exception("Pipeline stopped")
            raise


if __name__ == "__main__":
    main()
