"""The atlas entry point composes census, remote inference, analysis and offline publication."""
import argparse
import re
import json
from decimal import Decimal
from datetime import datetime, timezone

from dotenv import load_dotenv
from filelock import FileLock
from .io import LOG, RESULTS, ROOT, Progress, papers_at, start_log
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


def main():
    parser = argparse.ArgumentParser(description="alphaXiv Paper Atlas")
    commands = parser.add_subparsers(dest="action", required=True)
    update = commands.add_parser("refresh", help="Collect a new snapshot or resume a named one")
    update.add_argument("--snapshot", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ"))
    update.add_argument("--through", choices=STAGES, default="build")
    update.add_argument("--threshold", type=int, help=f"Exclusive public-like cutoff (new snapshots default to {CURRENT_THRESHOLD})")
    update.add_argument("--all-papers", action="store_true", help="Collect the entire chronological paper feed, including zero likes")
    update.add_argument("--estimate-rows", type=int, default=0, help="Optional full-catalog page-search starting point; never a cutoff")
    update.add_argument("--max-api-usd",type=Decimal,help="Hard cumulative reservation ceiling for this snapshot")
    rebuild = commands.add_parser("build", help="Rebuild static outputs from the frozen files without API calls")
    rebuild.add_argument("--snapshot", required=True)
    preflight = commands.add_parser("preflight",help="Price every uncached input in a verified full catalog without model calls")
    preflight.add_argument("--snapshot",required=True)
    monitor = commands.add_parser("monitor", help="Serve the local run dashboard on loopback")
    monitor.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.action=="refresh" and args.threshold is not None and args.threshold < 0:
        parser.error("The exclusive vote threshold must be nonnegative")
    if args.action == "refresh" and args.all_papers:
        from .batch_inputs import CAP_USD
        if args.threshold is not None or args.max_api_usd not in (None,Decimal(CAP_USD)):
            parser.error(f"The registered all-paper edition uses no threshold and a USD {CAP_USD} Batch ceiling")
        if args.through=="build":
            parser.error("Choose --through collect, embed, main, label or evaluate for the full-catalog run")
    if args.action == "monitor":
        from .monitor import serve
        return serve(args.port)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}", args.snapshot):
        parser.error("Use a snapshot name made from letters, numbers, underscores and hyphens")
    folder = RESULTS / args.snapshot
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
                if args.all_papers:
                    from .full_catalog import collect_all
                    result = collect_all(folder, progress, estimate=args.estimate_rows)
                    progress("Full-catalog census verified", result["count"], result["count"], model_spend_usd=0)
                    if args.through!="collect":
                        from .batch_run import full_embed
                        full_embed(folder,progress)
                    if args.through in ("main","label","evaluate"):
                        from .full_geometry import main_arrays
                        main_arrays(folder,progress)
                    if args.through in ("label","evaluate"):
                        from .full_labels import full_labels
                        full_labels(folder,progress)
                    if args.through=="evaluate":
                        from .full_geometry import evaluate_full
                        evaluate_full(folder,progress)
                else:
                    refresh(folder, args.through, progress, args.threshold, args.max_api_usd)
            elif args.action == "preflight":
                from .batch_inputs import prepare_inputs
                prepare_inputs(folder,progress)
            else:
                from .publish import build
                build(folder, progress)
        except Exception as error:
            progress("Stopped", 0, None, error=str(error))
            LOG.exception("Pipeline stopped")
            raise


if __name__ == "__main__":
    main()
