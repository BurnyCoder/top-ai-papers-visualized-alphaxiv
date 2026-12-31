"""Reproduce the dated progress comparison from the census, earlier evaluations and workstation timings."""
import argparse
import json
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import ceil
from pathlib import Path
import re
import sqlite3
from statistics import mean

from atlas.batch_dispatch import INITIAL_EMBEDDING_QUEUE, WORKERS
from atlas.geometry import SEEDS
from atlas.io import HUB, PAGES, RESULTS, ROOT, file_hash, now, read_json, save_json
from atlas.naming_timing import individual_batch_wait
from atlas.seed_schedule import sensitivity_deferred


def record_processing(folder):
    """Freeze aggregate provider counts from the durable ledger after the complete matrix is available."""
    meta = read_json(folder / "embedding-info.json")
    uri = (folder / "work" / "batch.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        counts = db.execute("""SELECT COUNT(*), SUM(p.completed), SUM(p.failed), SUM(p.total)
            FROM provider_progress p JOIN jobs j ON j.id=p.job WHERE j.phase='embeddings'""").fetchone()
        last, total_jobs = db.execute("SELECT MAX(updated),COUNT(remote) FROM jobs WHERE phase='embeddings'").fetchone()
        pending = db.execute("SELECT 1 FROM pieces WHERE vec IS NULL LIMIT 1").fetchone()
    if pending or counts[0] != total_jobs:
        raise ValueError("The ledger still has unfinished embeddings or unobserved batches")
    save_json(folder / "embedding-processing.json", dict(snapshot=folder.name,ledger_updated_at=last,
              rows=meta["rows"],dimensions=meta["dimensions"],provider_batches=counts[0],
              successful_requests=counts[1],failed_requests=counts[2],reported_requests=counts[3]))


def earlier_editions():
    """Order the nested like-threshold editions by measured population."""
    editions = []
    for path in RESULTS.glob("*/evaluation.json"):
        manifest = read_json(path.parent / "manifest.json")
        if manifest.get("population") == "all paper groups":
            continue
        threshold = path.parent.name.partition("-over-")[2] or "100"
        editions.append((threshold, read_json(path)))
    return sorted(editions, key=lambda edition: edition[1]["n"])


def record_display_timings(folder):
    """Pair each earlier display fit's stage log with its own first-seed checkpoint time."""
    records = []
    marker = re.compile(r"^(\S+) INFO Primary UMAP and HDBSCAN 1/2 \{'seed': 42\}")
    for _, evaluation in earlier_editions():
        name = evaluation["snapshot"]
        artifact = RESULTS/name/"work"/"seed-42.npz"
        if not artifact.is_file():
            continue
        end = datetime.fromtimestamp(artifact.stat().st_mtime, timezone.utc)
        starts = []
        for log in (ROOT/"logs").glob(f"{name}-[0-9]*Z.log"):
            with log.open(encoding="utf-8") as source:
                for line in source:
                    match = marker.match(line)
                    if match and (start := datetime.fromisoformat(match[1])) < end:
                        starts.append((start, log))
        if starts:
            start, log = max(starts)
            records.append(dict(snapshot=name, rows=evaluation["n"], started_at=start.isoformat(),
                                checkpoint_written_at=end.isoformat(), seconds=(end-start).total_seconds(),
                                log=log.name, log_sha256=file_hash(log), checkpoint_sha256=file_hash(artifact)))
    if not records:
        raise ValueError("No matching display-fit start and completed seed checkpoint")
    save_json(folder/"historical-display-timings.json", dict(recorded_at=now(), fits=records))


def record_graph_log(folder, source):
    """Measure throughput between completed checkpoints inside one uninterrupted GPU invocation."""
    meta = read_json(folder / "embedding-info.json")
    raw = source.read_bytes()
    pattern = r"^(\S+) INFO Exact original-space cosine neighbors (\d+)/(\d+) \{[^}\n]*'device': 'cuda'[,}]"
    points = []
    for timestamp, row, total in re.findall(pattern, raw.decode("utf-8"), flags=re.MULTILINE):
        when, done = datetime.fromisoformat(timestamp), int(row)
        if int(total) != meta["rows"] or not 0 <= done <= meta["rows"] or when.utcoffset() is None:
            raise ValueError("Graph log does not match the frozen corpus or UTC timing")
        if points and (when <= points[-1][0] or done <= points[-1][1]):
            raise ValueError("Each graph checkpoint in a worker log must advance in time and rows")
        points.append((when, done))
    if len(points) < 2:
        raise ValueError("Need two completed or resumed row checkpoints in the same worker log")
    (start, first), (end, last) = points[0], points[-1]
    rate = (last - first) / (end - start).total_seconds()
    dest = folder / "graph-timings.json"
    result = (read_json(dest) if dest.is_file() else
              dict(vectors_sha256=meta["vectors_sha256"], rows=meta["rows"], runs={}))
    if (result["vectors_sha256"], result["rows"]) != (meta["vectors_sha256"], meta["rows"]):
        raise ValueError("Earlier graph observations use a different matrix")
    result["runs"][source.name] = dict(log_bytes_observed=len(raw), log_sha256=sha256(raw).hexdigest(),
        checkpoints=[dict(at=t.isoformat(), done=n) for t,n in points], rows_per_second=rate,
        remaining_seconds_at_last_checkpoint=(meta["rows"]-last)/rate)
    save_json(dest, result)


def describe_gpu_overlap(points, reference):
    """Compare equal-size GPU checkpoints immediately before and during the observed CPU scan."""
    intervals = [(datetime.fromisoformat(a["at"]), datetime.fromisoformat(b["at"]), b["done"]-a["done"])
                 for a,b in zip(points, points[1:])]
    start = datetime.fromisoformat(reference["started_at"])
    ready = datetime.fromisoformat(reference["reference_ready_at"])
    before = [interval for interval in intervals if interval[1] <= start]
    if not before:
        return ""
    a,b,rows = before[-1]
    minutes = [(end-begin).total_seconds()/60 for begin,end,width in intervals
               if width == rows and begin < ready and end > start]
    if not minutes:
        return ""
    observed = ", ".join(f"{value:.1f}" for value in minutes)
    return (f"The last {rows:,}-row GPU interval before the CPU scan took {(b-a).total_seconds()/60:.1f} minutes. "
            f"Overlapping intervals of the same size took {observed} minutes. Both jobs read the same embedding file. "
            "Measuring total time saved would require a comparable full run with the jobs scheduled consecutively. ")


def record_pca_restart(folder,shutdown,boot,previous,current):
    """Keep the Windows kernel event times and corresponding worker-log records for each interrupted fit."""
    pre,post=Path(previous),Path(current)
    if not all(p.name.startswith(folder.name+"-") for p in (pre,post)):raise ValueError("Wrong snapshot log")
    prior,later=(p.read_bytes() for p in (pre,post))
    stage=b" INFO Cluster ten-dimensional PCA baseline 0/1"
    def stamp(raw,marker):
        hits=[line.split(b" ",1)[0].decode("ascii") for line in raw.splitlines() if marker in line]
        if len(hits)!=1:raise ValueError("Expected one matching stage transition per log")
        return datetime.fromisoformat(hits[0])
    start=stamp(prior,stage)
    end,reboot=datetime.fromisoformat(shutdown),datetime.fromisoformat(boot)
    check=stamp(later,b" INFO Verify saved embedding matrix 1/1")
    resumed=stamp(later,stage)
    if (b" INFO Cluster ten-dimensional PCA baseline 1/1" in prior or
            not start<end<=reboot<=check<=resumed):raise ValueError("Log order does not show an interrupted PCA fit")
    path=folder/"pca-restarts.json"
    result=read_json(path) if path.is_file() else dict(snapshot=folder.name,events={})
    result["events"][post.name]=dict(previous_log=pre.name,previous_start=start.isoformat(),kernel_shutdown=end.isoformat(),
              kernel_boot=reboot.isoformat(),windows_provider="Microsoft-Windows-Kernel-General",event_ids=[13,12],
              prior_elapsed_to_shutdown_seconds=(end-start).total_seconds(),matrix_checksum_verified=check.isoformat(),
              resumed_start=resumed.isoformat(),previous_log_sha256=sha256(prior).hexdigest(),
              resumed_log_prefix_bytes=len(later),resumed_log_prefix_sha256=sha256(later).hexdigest())
    save_json(path,result)


def record_layout_timing(folder, log_path):
    """Date the completed stages and extrapolate the current epoch rate from observed loop counters."""
    data = log_path.read_bytes()
    def started(message):
        hits = re.findall(r"^([\dT:.-]+Z) INFO " + re.escape(message) + r" \{", data.decode(), re.M)
        if len(hits) != 1:
            raise ValueError(f"Expected one worker event for {message}")
        return datetime.fromisoformat(hits[0])

    pca_start = started("Cluster ten-dimensional PCA baseline 0/1")
    pca_end = started("Cluster ten-dimensional PCA baseline 1/1")
    map_start = started("UMAP in 2 dimensions 0/1")
    z_start = started("UMAP in 10 dimensions 0/1")
    rows = [json.loads(line) for line in (folder/"work"/"umap-epoch-observations.jsonl").read_text().splitlines()]
    fields = ("observed_at","stage_started_at","seed","dimensions","completed_epochs","total_epochs","worker_started_at")
    samples = [{key:r[key] for key in fields} for r in rows if r["seed"] == 42 and r["dimensions"] == 10 and
               datetime.fromisoformat(r["stage_started_at"]) == z_start]
    if len(samples) < 2:
        raise ValueError("At least two same-run epoch observations are required")
    first, last = samples[0], samples[-1]
    clock = [datetime.fromisoformat(r["observed_at"]) for r in samples]
    epochs = [r["completed_epochs"] for r in samples]
    total = last["total_epochs"]
    if (epochs != sorted(epochs) or clock != sorted(clock) or epochs[-1]-epochs[0] < 5
            or not 0 <= epochs[0] < epochs[-1] < total or not pca_start < pca_end <= map_start < z_start < clock[0]
            or any(r["worker_started_at"] != first["worker_started_at"] or r["total_epochs"] != total for r in samples)):
        raise ValueError("Invalid same-run timing observations")
    seconds = (clock[-1] - clock[0]).total_seconds()/(epochs[-1]-epochs[0])
    remaining = seconds * (total-epochs[-1])
    public = read_json(folder/"public-layout-verification.json")
    result = dict(snapshot=folder.name, seed=42, papers=public["rows"], worker_log=log_path.name,
                  log_prefix_bytes=len(data), log_prefix_sha256=sha256(data).hexdigest(),
                  pca_started_at=pca_start.isoformat(), pca_finished_at=pca_end.isoformat(),
                  pca_seconds=(pca_end-pca_start).total_seconds(), xy_started_at=map_start.isoformat(),
                  z10_started_at=z_start.isoformat(), xy_seconds=(z_start-map_start).total_seconds(),
                  samples=samples, observed_seconds_per_epoch=seconds,
                  projected_optimizer_end=(clock[-1]+timedelta(seconds=remaining)).isoformat())
    save_json(folder/"layout-timing.json", result)


def naming_progress(folder,files):
    """Describe the measured clusters, provider work and conditional estimate after a restart."""
    path=folder/"naming-recovery.json"
    if not path.is_file():
        return []
    saved=read_json(path)
    live=saved["observations"][-1]
    d=read_json(folder/"display-seed.json")
    m=d["metrics"]
    lines=["",f"The seed-{m['seed']} 10D map and density assignments are complete. HDBSCAN assigned "
           f"{d['n']-m['unassigned']:,} papers to **{m['clusters']:,} clusters** and left {m['unassigned']:,} "
           f"unassigned ({m['unassigned_fraction']:.2%}). Among {m['tag_agreement']['pairs']:,} tagged "
           f"within-cluster pairs, {m['tag_agreement']['fraction']:.2%} shared a subject. After permuting the "
           f"tags, {m['shuffled_tag_agreement']['fraction']:.2%} shared a subject. "
           f"[Seed scores and denominators]({files}/display-seed.json)"]
    if "geometry" in saved:
        times=saved["geometry"]
        lines += ["",f"The 10D fit took {times['z10_seconds']/3600:.2f} hours and finished at {times['z10_finished']}. "
                  f"Density clustering took {times['clustering_seconds']/60:.1f} minutes through the saved "
                  f"memberships at {times['assignments_finished']}. The full-catalog clustering exceeded both "
                  f"earlier runtime scenarios. Windows restarted at {saved['windows_boot']}. "
                  f"[Published coordinates and memberships]({HUB}/tree/{times['published']['hub']}/snapshots/{folder.name}/numeric/seed-42) "
                  f"· [Actual times]({files}/{path.name})"]
    lines += ["",f"As of {live['observed_at']}, OpenAI reported {live['provider_completed']:,} successful "
              f"and {live['provider_failed']:,} failed requests among {live['submitted_requests']:,} submitted. "
              f"The local ledger had validated {live['names_validated']:,} names for {live['clusters']:,} topics. "
              f"It had rejected the supporting evidence on {live['rejected_evidence_attempts']:,} attempts. "
              f"Each accepted name must cite example paper IDs from its own cluster. The spending ledger recorded "
              f"USD {live['confirmed_usd']:.2f} in charges and USD {live['reserved_usd']:.4f} in outstanding "
              f"reservations at {live['spend_recorded_at']}, under the USD {live['cap_usd']:.2f} cap. "
              f"[Provider and ledger observations]({files}/{path.name})"]
    if "unique_topics_submitted" in live:
        lines += ["",f"The submitted requests covered {live['unique_topics_submitted']:,} distinct topics. "
                  f"OpenAI had processed {live['successful_in_open_batches']:,} successful responses in batches "
                  f"that were still open. The validator reads their output when a batch delivers its file. "
                  f"[Queue and topic counts]({files}/{path.name})"]
    if "pending_in_open_batches" in live:
        lines += ["",f"In open batches, {live['pending_in_open_batches']:,} attempts still awaited a "
                  f"provider result. {live['repaired_evidence_topics']:,} topics with a previous evidence rejection "
                  f"already had an accepted name. [Attempt counts]({files}/{path.name})"]
    complete = live["names_validated"] == live["clusters"]
    wait=individual_batch_wait(live)
    citation_audit=folder/"naming-citation-audit.json"
    if citation_audit.is_file():
        audit=read_json(citation_audit)
        recovery = audit.get("accepted_recovery")
        outcome = (f"The final response arrived at {recovery['completed_at']} after "
                   f"{recovery['turnaround_seconds']/3600:.2f} hours. Its {len(recovery['cited'])} citations "
                   f"matched the supplied IDs. The receipt cost USD {recovery['billed_usd']:.6f}."
                   if recovery else "The registered recovery permits one exact-choice retry.")
        lines += ["",f"For topic {audit['group']}, the first {len(audit['attempts'])} attempts cited an unknown "
                  f"paper ID. The recovery schema enumerates the {len(audit['representative_ids'])} supplied IDs. {outcome} "
                  f"[Exact citation comparisons]({files}/{citation_audit.name}) · "
                  "[Dated protocol](planned-runs.md#citation-recovery-5-december)"]
    checked_citations=folder/"accepted-citation-verification.json"
    if checked_citations.is_file():
        audit=read_json(checked_citations)
        lines += ["",f"At {audit['observed_at']}, an independent check compared {audit['checked_citations']:,} "
                  f"stored citations across {audit['checked_topics']:,} accepted names with the original prompt "
                  f"IDs. It found {len(audit['invalid_groups'])} invalid topics. Topics awaiting a name at that "
                  f"point numbered {len(audit['pending_groups'])}. [Citation check]({files}/{checked_citations.name})"]
    if wait:
        lines += ["",f"{wait} [Job timings]({files}/{path.name})"]
    elif live.get("completed_small_batches") and not complete:
        lines += ["",f"Among the {live['completed_small_batches']:,} completed jobs with at most ten requests, "
                  f"the median time to a result file was {live['median_small_batch_seconds']/60:.0f} minutes and "
                  f"the longest was {live['longest_small_batch_seconds']/3600:.1f} hours. A late retry can extend "
                  f"the wait beyond either recent validation-rate projection. [Job timings]({files}/{path.name})"]
    priced=live["priced_completed_batch_requests"]
    if priced:
        charge=live["priced_completed_batch_usd"]
        lines += ["",f"Completed batches reported aggregate token usage for {priced:,} successful requests. "
                  f"Pricing the fields in those summaries gives USD {charge:.4f}. "
                  f"[Provider usage sample]({files}/{path.name})"]
    if complete:
        lines += ["", f"All {live['clusters']:,} topics have a validated name. The provider reported "
                  f"{len(live.get('open_batches', []))} open naming jobs. Individual naming receipts total "
                  f"USD {live['label_receipt_usd']:.4f}, including rejected attempts. "
                  f"[Naming receipts]({files}/{path.name})"]
    elif live["names_validated"]:
        actual=live["label_receipt_usd"]
        lines += ["",f"The individual receipts include cache-write usage. The ledger prices "
                  f"{live['receipts_settled']:,} naming receipts at USD {actual:.4f}. The observed cost per "
                  f"validated topic, including rejected attempts, projects to **USD "
                  f"{actual*live['clusters']/live['names_validated']:.2f} for all names** if later inputs, outputs "
                  f"and retry rates are similar. [Individual receipt totals]({files}/{path.name})"]
    timing=live["average_rate_scenario"]
    if timing and not wait:
        lines += ["",f"The provider has returned {timing['responses_per_hour']:,.0f} successful responses per "
                  f"hour on average since the first submission. At that rate, the count of successful attempts "
                  f"would reach the topic count at {timing['finish']}. Repeat attempts count toward this total. "
                  f"New submissions and provider load can change the rate. "
                  f"[Dated calculation]({files}/{path.name})"]
    if live.get("validation_windows") and not wait and live.get("open_batches",True):
        lines += ["","| Recent validation window | Accepted topics per hour | Projected finish for names (UTC) |",
                  "|---|---:|---|"]
        for window in live["validation_windows"]:
            lines.append(f"| {window['hours']} hours | {window['validated_per_hour']:,.0f} | {window['finish']} |")
        lines += ["",f"Each projection extends the measured local acceptance rate from "
                  f"{live['local_validated_at']} until all topics have accepted names and supporting paper IDs. "
                  f"Batch files arrive unevenly. Export, upload and public browser tests follow naming. "
                  f"[Time-stamped counts and calculations]({files}/{path.name})"]
    if live["search"]:
        search=live["search"]
        lines += ["",f"The parallel search worker reported **{search['stage']}** at {search['updated_at']}, "
                  f"with {search['done']:,} of {search['total']:,} paper rows ({search['done']/search['total']:.1%}). "
                  f"[Live search and naming progress]({PAGES}all/progress.html)"]
    public_search=folder/"public-search-verification.json"
    if public_search.is_file():
        checked=read_json(public_search)
        lines += ["",f"The browser search files for all {checked['rows']:,} papers are public. "
                  f"All {checked['files']:,} files ({checked['bytes']:,} bytes) matched the frozen index. "
                  f"[Download search files]({checked['web']}) · [Verification]({files}/{public_search.name})"]
    return lines


def record_export_progress(folder):
    """Freeze the current full-size row rate after the exporter has timed two map checkpoints."""
    state = read_json(RESULTS / "progress.json")
    if (state.get("snapshot") != folder.name or state.get("stage") != "Export every paper to the full atlas"
            or state.get("total") != read_json(folder/"manifest.json")["count"]
            or "estimated_stage_seconds_left" not in state or not 0 < state["done"] < state["total"]):
        raise ValueError("A timed row checkpoint from the active full export is required")
    path = folder / "export-timing.json"
    timing = read_json(path)
    if timing["snapshot"] != folder.name or timing["full_rows"] != state["total"]:
        raise ValueError("The export timing reference belongs to a different census")
    observations = timing.setdefault("full_export_checkpoints", [])
    checkpoint = {key: state[key] for key in ("done", "total", "updated_at", "elapsed_seconds", "estimated_stage_seconds_left")}
    if not observations or observations[-1] != checkpoint:
        observations.append(checkpoint)
        save_json(path, timing)


def export_progress(folder, files):
    """Keep local export measurements and alternative upload extrapolations individually inspectable."""
    path=folder/"export-timing.json"
    if not path.is_file():
        return []
    result=read_json(path)
    small,held=result["calibration"],result["held_out"]
    p,transfer=result["projection"],result["search_publication"]
    lines = ["","### Map export and publication time",""]
    hub_file=folder/"public-display-map-verification.json"
    if hub_file.is_file():
        published=read_json(hub_file)
        built=read_json(folder/"display-map-audit.json")["first_built_at"]
        elapsed=(datetime.fromisoformat(published["verified_at"])-datetime.fromisoformat(built)).total_seconds()
        lines += [f"The full-catalog tables and map passed the ordered-ID checks by {built}. "
                  f"From that checkpoint to the verified Hub release took {elapsed/60:.1f} minutes of wall time, "
                  f"including rendering, transfer, interruption and verification. The earlier projections below "
                  f"were recorded while the work was underway. [ID audit]({files}/display-map-audit.json) · "
                  f"[Published files]({files}/{hub_file.name})",""]
    if result.get("full_export_checkpoints"):
        observed = result["full_export_checkpoints"][-1]
        left = observed["estimated_stage_seconds_left"]
        lines += [f"At {observed['updated_at']}, the full export had written {observed['done']:,} of "
                  f"{observed['total']:,} rows ({observed['done']/observed['total']:.1%}). The rate between "
                  f"completed checkpoints in this invocation projected {left/3600:.1f} more hours for "
                  f"row writing. Independent ID checks, upload and public browser checks follow. "
                  f"[Full-size timing observations]({files}/{path.name})",""]
    lines += [
            f"The production browser and table export, including independent ID checks, took {small['seconds']:.1f} "
            f"seconds for {small['rows']:,} archived papers. Linear scaling predicted "
            f"{p['held_out_predicted_seconds']:.1f} seconds for {held['rows']:,} held-out papers. "
            f"The measured time was {held['seconds']:.1f} seconds. At the larger cohort’s throughput, "
            f"the full local export would take **{p['local_export_seconds']/60:.0f} minutes**. Search files "
            f"were already prepared for both pilot runs, as they are for the full release. "
            f"[Measurements and ID fingerprints]({files}/{path.name})","",
            f"The earlier {transfer['files']:,}-file search index ({transfer['bytes']/1e6:.1f} MB) took "
            f"{transfer['seconds']/60:.1f} minutes from local readiness to verification on the Hub. "
            f"Scaling the held-out export by paper count projects about {p['core_files']:,} additional "
            f"browser and table objects and {p['core_bytes']/1e9:.2f} GB. At the search publication’s "
            f"file rate the transfer and verification would take {p['publication_seconds_at_file_rate']/60:.0f} "
            f"minutes. At its byte rate they would take {p['publication_seconds_at_byte_rate']/60:.0f} minutes. "
            f"These are alternative scenarios. Disk caching, article length, file sizes and Hub speeds can "
            f"change both. Topic-checkpoint publication, paper rendering, Pages deployment and browser "
            f"tests add time. [Timing protocol](planned-runs.md) · [Public search receipt]({files}/public-search-verification.json)"]
    return lines


def display_progress(folder, files):
    """Describe verified coordinates, directional single-seed scores and separately measured runtime scenarios."""
    lines = []
    path = folder / "public-layout-verification.json"
    if path.is_file():
        public = read_json(path)
        raw = public["objects"]
        ablation = raw["pca-labels.npy"]
        lines += ["", f"All **{public['rows']:,}** groups have verified 2D coordinates. The ten-PC clustering "
                  f"ablation found {ablation['clusters']:,} clusters and left {ablation['unassigned']:,} groups "
                  f"unassigned ({ablation['unassigned']/public['rows']:.2%}). "
                  f"[Download the 2D map]({raw['seed-42/xy.npy']['url']}) · [Paper IDs in row order]({public['paper_ids']})"
                  f" · [File verification]({files}/{path.name})"]
    path = folder / "layout-recall.json"
    if path.is_file():
        scores = read_json(path)
        lines += ["", f"Among {scores['possible_matches']:,} directed neighbor positions in the frozen corpus, "
                  f"the seed-{scores['seed']} display retained the following original top-ten neighbors.", "",
                  "| Layout | Original neighbors retained | Recall at ten |", "|---|---:|---:|"]
        for key, name in (("umap", "UMAP"), ("pca","PCA"), ("shuffled","Shuffled UMAP positions")):
            row = scores[key]
            lines.append(f"| {name} | {row['matched_neighbors']:,} | {row['mean_recall']:.5%} |")
        lines += ["", f"UMAP exceeded PCA by **{100*scores['difference']:.3f} percentage points** at this seed. "
                  f"On average {1-scores['umap']['mean_recall']:.2%} of the original neighbors fell outside the ten "
                  f"nearest screen positions. The UMAP and shuffled audits each checked {len(scores['umap']['audit']['query_rows'])} "
                  f"papers against every candidate and reproduced every rank. [Counts and audits]({files}/{path.name})"]
    path = folder / "layout-timing.json"
    if path.is_file():
        timed = read_json(path)
        recent = timed["samples"][-1]
        lines += ["", f"The ten-PC clustering ablation took {timed['pca_seconds']/3600:.2f} hours. The full 2D "
                  f"UMAP fit took {timed['xy_seconds']/3600:.2f} hours. At {recent['observed_at']}, the 10D fit had "
                  f"completed {recent['completed_epochs']} of {recent['total_epochs']} optimizer epochs. Over the "
                  f"sampled interval, each epoch took {timed['observed_seconds_per_epoch']:.1f} seconds on average. "
                  f"At that point the projected end of optimization was {timed['projected_optimizer_end']}. "
                  f"[Timestamped observations]({files}/{path.name})"]
    path = folder / "umap-clustering-timing.json"
    if path.is_file() and "size_check" in (pilot := read_json(path)):
        check = pilot["size_check"]
        lines += ["", f"Using the earlier 10D UMAP coordinates, constant time per paper predicted {60*pilot['linear_hours']:.1f} "
                  f"minutes for full-catalog HDBSCAN. Extrapolating the last two sample sizes predicted "
                  f"{60*pilot['power_hours']:.1f} minutes. At the held-out size of {check['rows']:,} papers the "
                  f"power estimate was {check['predicted_seconds']:.1f} seconds and the observed fit took "
                  f"{check['measured_seconds']:.1f} seconds. Geometry, tree leaf size and paging at full scale can "
                  f"change both estimates. [Timing measurements]({files}/{path.name})"]
    return lines


def make_report(folder):
    """Keep local timing projections and observed research results in their respective units."""
    manifest = read_json(folder / "manifest.json")
    forecast = read_json(folder / "planning-cost.json")
    timing = read_json(folder / "graph-throughput-pilot.json")
    n = manifest["count"]
    progress = read_json(RESULTS / "progress.json")
    stage = progress.get("stage")
    if stage == "Price frozen embedding inputs" and (folder / "independent-price-audit.json").is_file():
        stage = "Prepare embedding request files"
    files = f"../../results/{folder.name}"
    lines = ["# Full-catalog status", "", f"Recorded {now()}.",
             "", f"The frozen feed contains **{n:,} unique papers**, including {manifest['zero_likes']:,} "
             f"with zero likes and {manifest['title_only']:,} without an abstract. The two chronological passes "
             f"agree after resolving {manifest['resolved_group_aliases']} changed group ID. "
             f"[Census]({files}/manifest.json) · [Identity evidence]({files}/group-identity-evidence.json)",
             "", f"The archived worker reported **{stage}** at {progress['updated_at']}."
             if progress.get("snapshot") == folder.name else "See the dashboard for the current stage."]
    if (progress.get("snapshot") == folder.name and progress.get("total")
            and not (stage == "UMAP in 10 dimensions" and (folder/"layout-timing.json").is_file())):
        lines[-1] += f" It had processed {progress['done']:,} of {progress['total']:,} units in that stage."
    lines[-1] += f" [Stage record]({PAGES}all/progress.html)"
    browser_file=folder/"public-display-browser-verification.json"
    if browser_file.is_file():
        browser=read_json(browser_file)
        published=read_json(folder/"public-display-map-verification.json")
        if (browser["version"]!=published["revision"] or published["papers"]!=n
                or sorted(checked["viewport"] for checked in browser["browser"])!=["desktop","mobile"]
                or any(checked["all_points"]!=n for checked in browser["browser"])):
            raise ValueError("The live browser and published data receipts differ")
        viewports=" and ".join(check["viewport"] for check in browser["browser"])
        lines += ["",f"The public atlas is ready. All {published['verified_files']:,} files matched the "
                  f"published revision. The {viewports} browsers loaded all {n:,} points and verified exact-ID "
                  f"selection and ordered original-space neighbors at {browser['verified_at']}. "
                  f"[Open the atlas]({browser['url']}) · [Browser receipt]({files}/{browser_file.name}) · "
                  f"[Download the data]({HUB}/tree/{published['revision']}/snapshots/{folder.name})"]
    lines.extend(naming_progress(folder,files))
    lines.extend(export_progress(folder,files))
    lines.extend(display_progress(folder, files))
    recovery=folder/"pca-restarts.json"
    if recovery.is_file():
        event=max(read_json(recovery)["events"].values(),key=lambda x:x["resumed_start"])
        lines.extend(["", f"The previous ten-PC clustering attempt started at {event['previous_start']}. "
                      f"Windows recorded shutdown {event['prior_elapsed_to_shutdown_seconds']/3600:.2f} hours later. "
                      f"The earlier fit had no completed labels. The resumed worker verified the saved embedding "
                      f"matrix at {event['matrix_checksum_verified']} and began a fresh clustering fit at "
                      f"{event['resumed_start']}. [Kernel events and worker-log evidence]({files}/{recovery.name})"])
    baseline=folder/"pca-baseline-recall.json"
    if baseline.is_file() and not (folder/"layout-recall.json").is_file():
        score=read_json(baseline)
        checked=score["audit"]
        lines.extend(["", f"The 2D PCA plane retained **{score['mean_recall']:.4%}** of the original ten nearest "
                      f"neighbors across all {score['papers']:,} papers ({score['matched_neighbors']:,} matches "
                      f"among {score['possible_matches']:,} directed neighbor positions). The exhaustive check "
                      f"found {checked['mismatched_rows']} differing rows among {len(checked['query_rows']):,} sampled "
                      f"papers, each compared with {checked['candidates_per_query']:,} candidates. "
                      f"[Full-catalog PCA score]({files}/{baseline.name})"])
    held = sensitivity_deferred(folder)
    if held:
        lines.extend(["", f"Seed {SEEDS[0]} supplies the first public map and its topic clusters. "
                      f"Seeds {SEEDS[1]}–{SEEDS[-1]} repeat the same fits with different random seeds. "
                      "They are deferred until explicitly resumed. Single-seed controls, Luna naming, search export "
                      "and publication proceed independently. The primary ten-seed interval and cross-seed stability "
                      f"remain pending. [Run schedule]({files}/seed-schedule.json)"])
    meta = folder / "embedding-info.json"
    if meta.is_file():
        vectors = read_json(meta)
        settled = read_json(folder / "batch-spend.json")
        lines.extend(["", f"The local {vectors['model']} matrix contains {vectors['rows']:,} papers with "
                      f"{vectors['dimensions']:,} values per row. Embedding receipts total "
                      f"USD {settled['by_phase']['embeddings']:.2f}. "
                      f"[Matrix receipt]({files}/{meta.name}) · [Spend]({files}/batch-spend.json)"])
        processing = folder / "embedding-processing.json"
        if processing.is_file():
            end = read_json(processing)
            lines[-1] += (f" Across {end['provider_batches']:,} batches, OpenAI reported "
                          f"{end['successful_requests']:,} successful requests and {end['failed_requests']:,} failed. "
                          f"[Final provider counts]({files}/{processing.name})")
    receipt = folder / "initial-batch-queue.json"
    upload_sample = folder / "embedding-transfer-sample.json"
    public = folder / "public-embedding-verification.json"
    if public.is_file():
        published = read_json(public)
        lines.extend(["", f"All {published['shards']} embedding files were verified on Hugging Face at "
                      f"{published['verified_at']}. They cover {published['rows']:,} paper rows. "
                      f"[Download index]({published['vectors']}) · [Verification receipt]({files}/{public.name})"])
    elif upload_sample.is_file():
        sample = read_json(upload_sample)
        rate = sample["size_bytes"] / sample["elapsed_seconds"]
        remaining = (sample["total_shard_bytes"] - sample["size_bytes"]) / rate / 3600
        lines.extend(["", f"The first public shard measured {sample['size_bytes'] / 1e6:.1f} MB and took "
                      f"{sample['elapsed_seconds']:.1f} seconds to upload. At that end-to-end rate the remaining "
                      f"vector files would take {remaining:.1f} hours from the time of this sample. Parallel "
                      f"uploads and available bandwidth can change that estimate. [Timed transfer]({files}/{upload_sample.name})"])
    recovered = folder / "graph-restart-verification.json"
    if recovered.is_file():
        check = read_json(recovered)
        if check["prefix_unchanged"]:
            lines.extend(["", f"The neighbor IDs and distances for the first {check['restored_rows']:,} papers "
                          f"retained their checksums after the restarted GPU committed another "
                          f"{check['new_rows_checked']:,} papers. The new rows passed checks for valid, distinct "
                          f"IDs and sorted finite distances. "
                          f"[Checkpoint verification]({files}/{recovered.name})"])
    audit_pilot = folder / "parallel-audit-pilot.json"
    if audit_pilot.is_file():
        pilot = read_json(audit_pilot)
        serial, parallel = (mean(r["seconds"] for r in pilot["runs"] if r["workers"] == w) for w in (1,4))
        matches = sum(r["identical_ids"] for r in pilot["runs"])
        lines.extend(["", f"On {pilot['rows']:,} historical papers, one CPU worker took {serial:.2f} seconds "
                      f"on average to compute the audit reference and four took {parallel:.2f} seconds "
                      f"({pilot['speedup']:.2f}× speedup). {matches} of {len(pilot['runs'])} runs returned the "
                      f"same {pilot['neighbors_checked']} ranked IDs for all {pilot['queries']} sampled papers. "
                      f"[Paired timing measurements]({files}/{audit_pilot.name})"])
    audit_run = folder / "parallel-audit-run.json"
    if audit_run.is_file():
        run = read_json(audit_run)
        audit = read_json(folder / "neighbor-audit.json")
        if (run["vectors_sha256"] != audit["vectors_sha256"] or run["queries"] != len(audit["query_rows"])
                or run["total"] != n or audit["candidates_per_query"] != n - 1
                or run["mismatched_rows"] != audit["mismatched_rows"]):
            raise ValueError("The audit receipts disagree about their corpus, sample or verdict")
        lines.extend(["", f"The independent CPU check compared {audit['neighbors_checked']} ranked neighbors "
                      f"for each of {run['queries']} sampled papers against the completed GPU graph. "
                      f"Each query had {audit['candidates_per_query']:,} other papers as candidates. "
                      f"The number of sampled rows with any difference was **{audit['mismatched_rows']}**. "
                      f"The reference used {run['workers']} workers and took "
                      f"{run['reference_seconds_this_invocation']/60:.1f} minutes in its final invocation. "
                      f"During that interval, committed GPU rows increased from {run['graph_rows_at_start']:,} "
                      f"to {run['graph_rows_at_reference_ready']:,}. "
                      f"[Sample and comparison]({files}/neighbor-audit.json) · [Overlap timing]({files}/{audit_run.name})"])
    measured = folder / "initial-provider-observation.json"
    launch = read_json(receipt) if receipt.is_file() else {}
    observed = read_json(measured) if measured.is_file() else {}
    if launch:
        lines.extend(["", f"OpenAI accepted the first {launch['accepted_jobs']} embedding batches, covering "
                      f"{launch['submitted_input_tokens']:,} tokens. The ledger reserved USD {launch['held_usd']:.2f} "
                      f"for those jobs. [Submission receipt]({files}/{receipt.name})"])
        if observed:
            completed = observed['provider_jobs_by_state'].get('completed', 0)
            lines[-1] += (f" By {observed['provider_observed_at']}, {completed} batches had completed and OpenAI "
                          f"reported {observed['provider_requests_completed']:,} successful requests and "
                          f"{observed['provider_requests_failed']:,} failed requests. "
                          f"[Provider observation]({files}/{measured.name})")
            median_seconds = observed.get("median_completed_batch_seconds")
            if median_seconds is not None:
                lines[-1] += f" Median creation-to-completion time among the finished jobs was {median_seconds:g} seconds."
    lines.extend(["", "## Previously published experiments", "",
                  "Recall is the fraction of each paper’s ten closest original embedding neighbors retained on screen, "
                  "averaged over seeds. The cluster count and unassigned fraction use the display seed.", "",
                  "| Likes | Papers | Topic clusters | UMAP recall | PCA recall | Shuffled recall | Unassigned |",
                  "|---:|---:|---:|---:|---:|---:|---:|"])
    for threshold, evaluation in earlier_editions():
        seeds = evaluation["seeds"]
        display = next(row for row in seeds if row["seed"] == 42)
        recall = [mean(row[key] for row in seeds) for key in ("umap_recall", "pca_recall", "shuffled_recall")]
        source = f"../../results/{evaluation['snapshot']}/evaluation.json"
        lines.append(f"| [>{threshold}]({source}) | {evaluation['n']:,} | {display['clusters']:,} | "
                     f"{recall[0]:.2%} | {recall[1]:.2%} | {recall[2]:.3%} | {display['unassigned_fraction']:.2%} |")
    lines.extend(["", "All editions use the same hosted embedding and naming models. Each population gets its own "
                  "two-dimensional map, ten-dimensional clustering space, PCA baseline, shuffled control, "
                  "ten-PC clustering ablation and cross-seed stability measurements. The full edition adds zero- "
                  "and low-like papers and uses OpenAI Batch. "
                  f"[Registered runs](planned-runs.md) · [Available embeddings]({HUB}/blob/main/EMBEDDINGS.md)",
                  "", "## Time and credit estimates", ""])
    pca_timing = folder/"pca-clustering-timing.json"
    if pca_timing.is_file() and "power_hours" in (profile := read_json(pca_timing)):
        samples = ", ".join(f"{r['rows']:,} rows in {r['seconds']:.1f} s" for r in profile["fits"])
        lines.extend(["", f"The ten-PC clustering timing measured {samples}. Scaling the last sample's "
                      f"per-row time to {n:,} rows gives {profile['linear_hours']:.1f} hours. Fitting the last "
                      f"two timings gives an exponent of {profile['fitted_exponent']:.2f} and an estimate of "
                      f"{profile['power_hours']:.1f} hours. The full tree uses a different leaf size. "
                      f"[PCA clustering timings]({files}/{pca_timing.name})"])
        history = folder/"historical-display-timings.json"
        if history.is_file():
            fits = read_json(history)["fits"]
            hours = [row["seconds"]*n/row["rows"]/3600 for row in fits]
            seeds = len(SEEDS)
            low,high = min(hours),max(hours)
            remaining = (f"The {seeds-1} deferred fits would take a further {(seeds-1)*low:.1f}–{(seeds-1)*high:.1f} "
                         "hours at those rates, outside the first-map schedule." if held else
                         f"The estimate through {seeds} sequential fits is {profile['power_hours']+seeds*low:.1f}–"
                         f"{profile['power_hours']+seeds*high:.1f} hours.")
            lines.extend(["", f"Earlier display fits with timestamped checkpoints took "
                          + ", ".join(f"{r['seconds']/60:.1f} minutes for {r['rows']:,} papers" for r in fits)
                          + f". At the corresponding rates, one full-size pair of UMAP projections with clustering "
                          f"would take {low:.1f}–{high:.1f} hours. Adding the fitted PCA clustering estimate gives "
                          f"{profile['power_hours']+low:.1f}–{profile['power_hours']+high:.1f} hours through the first "
                          f"fit. {remaining} These pre-seed timing scenarios assume the smaller "
                          "editions' per-paper rates carry over despite the larger graph, available RAM and change "
                          "of HDBSCAN implementation. Scoring, topic naming, uploads and release checks add time. "
                          f"[Historical timing evidence]({files}/{history.name})"])
            if (stage=="Cluster ten-dimensional PCA baseline" and progress.get("snapshot")==folder.name
                    and progress["done"]==0):
                start=datetime.fromisoformat(progress["updated_at"])
                end=[start+timedelta(hours=profile["power_hours"]+t) for t in (low,high)]
                lines.extend(["", f"The current clustering attempt began at {start:%Y-%m-%d %H:%M} UTC. "
                              f"From that start the scenarios above place completion of the seed-42 geometry between "
                              f"{end[0]:%Y-%m-%d %H:%M} and {end[1]:%Y-%m-%d %H:%M} UTC. "
                              "They exclude scoring the UMAP layouts, naming, export and publication."])
    pca_public = folder/"public-pca-verification.json"
    if pca_public.is_file():
        receipt_pca = read_json(pca_public)
        lines.extend(["", f"The published PCA file contains {receipt_pca['dimensions']} coordinates for each of "
                      f"{receipt_pca['rows']:,} papers. The Hub content hash matches the local array. "
                      f"[Download PCA]({receipt_pca['pca']}) · [Paper IDs in row order]({receipt_pca['paper_ids']})"])
    price = folder / "cost-preflight.json"
    if not price.exists():
        price = folder / "independent-price-audit.json"
    if price.exists():
        exact = read_json(price)
        tokens = exact["uncached_tokens"]
        lines.append(f"The frozen corpus has {tokens:,} uncached embedding tokens, priced at "
                     f"USD {float(exact['embedding_usd']):.2f}. This reuses {exact['cached_inputs']:,} distinct cached inputs. "
                     f"[Exact input price]({files}/{price.name})")
        funding_path = folder / "funding-check.json"
        if funding_path.is_file():
            funding = read_json(funding_path)
            lines[-1] += (f" Topic names are projected at USD {float(funding['projected_label_usd']):.2f}, giving "
                          f"USD {float(funding['projected_total_usd']):.2f} against the USD {funding['cap_usd']} cap. "
                          f"[Funding check]({files}/funding-check.json)")
    else:
        tokens = round(forecast["projected_uncached_tokens"])
        cost = forecast["projected_batch_usd"]
        lines.append(f"The planning sample estimates {tokens:,} new embedding tokens, USD {cost['embeddings']:.2f} "
                     f"for embeddings and USD {cost['labels']:.2f} for topic names. "
                     f"[Sampling assumptions]({files}/planning-cost.json)")
    queues = ceil(tokens / INITIAL_EMBEDDING_QUEUE)
    if launch and observed:
        seconds = observed.get("successful_wave_seconds")
        if seconds and observed["fully_successful_batch_tokens"] == launch["submitted_input_tokens"]:
            hours = tokens * seconds / launch["submitted_input_tokens"] / 3600
            lines.extend(["", f"The first parallel group processed {launch['submitted_input_tokens']:,} tokens in "
                          f"{seconds:,} seconds from first job creation to last completion. Sustaining that rate "
                          f"would put OpenAI processing at about {hours:.1f} hours for all uncached inputs. "
                          "Request preparation, output downloads, disk writes and vector verification add time. "
                          f"[First group timing]({files}/initial-provider-observation.json)"])
    lines.extend(["", f"The dispatcher can submit {WORKERS} files concurrently. At a constant capacity of "
                  f"{INITIAL_EMBEDDING_QUEUE:,} pending tokens, the input would fill about {queues} queues. "
                  f"If each queue cleared in 15 or 60 minutes, embeddings would take about {queues / 4:g} or "
                  f"{queues:g} hours respectively. The worker tests larger capacities, within the project’s shared quota. "
                  "[OpenAI Batch limits](https://developers.openai.com/api/docs/guides/batch#rate-limits)"])
    graph_times = folder / "graph-timings.json"
    if graph_times.is_file():
        runs = read_json(graph_times)["runs"].values()
        latest = max(runs, key=lambda run: run["checkpoints"][-1]["at"])
        first, last = latest["checkpoints"][0], latest["checkpoints"][-1]
        lines.extend(["", f"The full-catalog GPU search advanced from {first['done']:,} to {last['done']:,} "
                      f"completed queries between {first['at']} and {last['at']}, averaging "
                      f"{latest['rows_per_second']:.2f} queries per second. "])
        if last["done"] == n:
            lines[-1] += "This checkpoint contains every graph row. "
        else:
            lines[-1] += (f"At that rate the remaining graph work would take "
                          f"{latest['remaining_seconds_at_last_checkpoint']/3600:.1f} hours of uninterrupted execution. ")
        if audit_run.is_file():
            lines[-1] += describe_gpu_overlap(latest["checkpoints"], read_json(audit_run))
        lines[-1] += f"[Measured checkpoint intervals]({files}/{graph_times.name})"
    rates = timing["steady_comparisons_per_second"]
    hours = {name: n * (n - 1) / rate / 3600 for name, rate in rates.items()}
    scans = ceil(n / timing["query_block"])
    terabytes = scans * n * timing["dimensions"] * 4 / 1e12
    lines.extend(["", f"On {timing['device']}, the measured median tile throughput implies {hours['median']:.1f} "
                  f"hours of score comparisons and selection. The fastest and slowest steady tiles imply "
                  f"{hours['high']:.1f}–{hours['low']:.1f} hours. At the observed query-block size, "
                  f"{scans:,} logical matrix scans read {terabytes:.1f} TB. If every byte came from storage at a "
                  f"sustained 100 MB/s, reads alone would take {terabytes * 1e6 / 100 / 3600:.1f} hours. "
                  "The OS cache, workstation load and tile size affect actual timings. The full projections and "
                  f"release will have their own timings. [All tile measurements]({files}/graph-throughput-pilot.json)"])
    pilot = folder / "graph-residency-pilot.json"
    if pilot.exists():
        measured = read_json(pilot)
        accepted = measured["retries"][-1]["query_block"] if measured["retries"] else measured["query_block"]
        full_scans = ceil(n / accepted)
        new_tb = full_scans * n * measured["dimensions"] * 4 / 1e12
        h = measured["historical_rows"]
        scaled_hours = measured["graph_seconds"] * n * (n - 1) / (h * (h - 1)) / 3600
        lines.extend(["", f"A subsequent test kept {accepted:,} queries on the GPU by loading at most "
                      f"{measured['transfer_rows']:,} rows per transfer. The whole {measured['historical_rows']:,}-paper "
                      f"historical graph took {measured['graph_seconds']:.1f} seconds. The independent CPU check found "
                      f"{measured['mismatched_rows']} mismatched rows among {measured['checked_queries']} audited, checking "
                      f"all {measured['neighbors_checked']} non-self ranks. At that verified block size the full edition "
                      f"would require **{full_scans} logical scans** or **{new_tb:.1f} TB**. At the same hypothetical "
                      f"100 MB/s, this is {new_tb * 1e6 / 100 / 3600:.1f} hours of storage reads. "
                      f"If the full search sustained the historical run’s end-to-end comparison rate, its graph time "
                      f"would be {scaled_hours:.1f} hours. The historical matrix fits in system memory. "
                      f"[Historical run and audit]({files}/graph-residency-pilot.json)"])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--record-completed-embeddings", action="store_true")
    cli.add_argument("--record-display-timings", action="store_true")
    cli.add_argument("--record-export-progress", action="store_true")
    cli.add_argument("--record-layout-timing", type=Path, help="Record stage timestamps and sampled 10D optimizer epochs")
    cli.add_argument("--record-graph-log", type=Path, help="Record completed row intervals from one full-size GPU run")
    cli.add_argument("--record-pca-restart",nargs=4,metavar=("UTC_SHUTDOWN","UTC_BOOT","OLD_LOG","NEW_LOG"))
    options = cli.parse_args()
    if options.record_completed_embeddings:
        record_processing(RESULTS / options.snapshot)
    if options.record_display_timings:
        record_display_timings(RESULTS / options.snapshot)
    if options.record_export_progress:
        record_export_progress(RESULTS / options.snapshot)
    if options.record_layout_timing:
        record_layout_timing(RESULTS / options.snapshot, options.record_layout_timing)
    if options.record_graph_log:
        record_graph_log(RESULTS / options.snapshot, options.record_graph_log)
    if options.record_pca_restart:
        record_pca_restart(RESULTS / options.snapshot,*options.record_pca_restart)
    destination = ROOT / "reports" / "all" / "run-status.md"
    destination.write_text(make_report(RESULTS / options.snapshot), encoding="utf-8", newline="\n")
