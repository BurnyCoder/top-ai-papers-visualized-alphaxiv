"""Exercise production search workers with synthetic two-coordinate papers on the real hierarchy.

Run with uv run --with psutil --no-sync python scripts/check_semantic_worker.py --save.
No embeddings, paid requests, model downloads or external servers are involved.
"""
import argparse
from datetime import datetime, timezone
from functools import partial
import gzip
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
from threading import Event, Thread

from playwright.sync_api import sync_playwright

from atlas.io import ROOT, file_hash, results_root, save_json


WORKLOAD = """
async ({n,m})=>{
  const {SemanticEngine}=await import("./semantic-engine.js");
  const load=async file=>new Uint32Array(await (await fetch(file)).arrayBuffer());
  const [lowerPairs,upper]=await Promise.all([load("lower.bin"),load("upper.bin")]);
  const tree={n,lowerPairs,upper},dim=384,books=new Float32Array(256*dim);
  // Distinct scores from a 2D subspace. Nonzero entries occupy only the first codebook.
  // The actual 16/32-byte rows exercise the same file reads and score lookup loops.
  for(let i=0;i<256;i++){
    books[i*dim/m]=Math.cos(i/128);
    books[i*dim/m+1]=Math.sin(i/128);
  }
  const codes=new Uint8Array(n*m),x=new Float64Array(2*n),y=new Float64Array(2*n);
  let seed=42;
  for(let i=0;i<n;i++){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const c=codes[i*m]=seed>>>24;
    x[i]=books[c*dim/m];y[i]=books[c*dim/m+1];
  }
  const norms=new Float32Array((lowerPairs.length+upper.length)/2);
  let j=n;
  for(const pairs of [lowerPairs,upper])for(let i=0;i<pairs.length;i+=2){
    const a=pairs[i],b=pairs[i+1];
    x[j]=x[a]+x[b];y[j]=y[a]+y[b];
    norms[j-n]=Math.hypot(x[j],y[j]);j++;
  }
  const vector=new Float32Array(dim);vector[0]=1;
  const source={key:"synthetic-"+m,n,dim,m,books,norms,
    parts:[{start:0,end:n,offset:0,file:new Blob([codes])}]};
  const mask=new Uint8Array(n).fill(1),engine=new SemanticEngine({tree});
  const options={source,vector,mask,mode:"combined",view:"grouped",centroid:"full",
    paperLimit:100,clusterLimit:5,relatedLimit:10};
  let canceled=false,start=performance.now();
  const cancel=new AbortController();
  engine.onProgress=()=>cancel.abort();
  try {await engine.run({...options,signal:cancel.signal});}
  catch(error){if(error.name!=="AbortError")throw error;canceled=true;}
  const cancelMs=performance.now()-start;
  engine.onProgress=()=>{};
  start=performance.now();
  const first=await engine.run(options);
  const elapsedMs=performance.now()-start;
  start=performance.now();
  const page=await engine.run({...options,paperOffset:100,clusterOffset:5});
  const nextPageMs=performance.now()-start;
  engine.clear();
  if(!canceled||first.paperCount!==n||first.papers.length!==100||first.clusters.length!==5||
     first.papers[0].score!==1||page.papers.length!==100||page.clusters.length!==5||
     page.papers[0].id===first.papers[0].id)throw Error("Worker smoke test failed");
  return {n,m,codeBytes:codes.byteLength,canceled,cancelMs,elapsedMs,nextPageMs,
    groups:first.clusterCount,topPapers:first.papers.slice(0,5).map(x=>x.id),
    topClusters:first.clusters.map(x=>x.id)};
}
"""


def memory_sample(pid_list, done, readings):
    """Approximate whole-browser RSS. Includes synthetic setup and counts shared pages repeatedly."""
    try:
        import psutil
    except ImportError:
        return
    while not done.is_set():
        total = 0
        for pid in pid_list:
            try:
                total += psutil.Process(pid).memory_info().rss
            except psutil.Error:
                pass
        readings.append(total)
        done.wait(0.1)


def describe_host():
    """Record hardware context without the computer name or user account."""
    host = dict(os=platform.system(), release=platform.release(), arch=platform.machine(),
                cpu=platform.processor(), logicalCpus=os.cpu_count())
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            host["cpu"] = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    try:
        import psutil
        host["memoryBytes"] = psutil.virtual_memory().total
    except ImportError:
        pass
    return host


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=ROOT / ".atlas-cache/hierarchy/2026-11-30-all/release")
    parser.add_argument("--save", action="store_true", help="Write the completed check to ATLAS_RESULTS.")
    args = parser.parse_args()
    manifest = json.loads((args.release / "manifest.json").read_text(encoding="utf-8"))
    pairs = {}
    for key in ("lower", "upper"):
        part = manifest[key]
        data = gzip.decompress((args.release / part["url"]).read_bytes())
        if hashlib.sha256(data).hexdigest() != part["sha256"]:
            raise ValueError(f"{key} does not match the manifest")
        pairs[f"/{key}.bin"] = data

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if self.path not in pairs:
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Length", str(len(pairs[self.path])))
            self.end_headers()
            self.wfile.write(pairs[self.path])

    modules = ROOT / "src/atlas/full_web"
    hashes = {path.name: file_hash(path) for path in [
        Path(__file__), *(modules / f"semantic-{name}.js" for name in ("engine", "worker", "scan", "rank"))
    ]}
    report = dict(
        kind="synthetic desktop feasibility check", startedUtc=datetime.now(timezone.utc).isoformat(),
        host=describe_host(), snapshot=manifest["snapshot"], ordered_group_sha256=manifest["ordered_group_sha256"],
        hierarchyManifestSha256=file_hash(args.release / "manifest.json"), sourceSha256=hashes,
        workload="Combined, all levels grouped, full centers, every paper eligible. Seed 42. "
                 "Synthetic 384-dimensional PQ, only the first codebook varies. Identical scores by design.",
        limitations=[
            "One run per width with other processes active. Timings are descriptive, not a model comparison.",
            "No language model, network download, full-precision scan, map rendering or mobile hardware.",
            "Peak summed RSS sampled every 100 ms for processes present at page load. "
            "Includes synthetic setup, may double-count shared pages or miss short peaks.",
            "cancelMs includes startup through abort on the first progress event. "
            "elapsedMs times the replacement worker through its first completed results.",
        ],
        runs=[],
    )
    handler = partial(Handler, directory=modules)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for width in (16, 32):
                channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
                browser = pw.chromium.launch(channel=channel)
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/ranking.js")
                cdp = browser.new_browser_cdp_session()
                pids = [p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"]]
                done, readings = Event(), []
                sampler = Thread(target=memory_sample, args=(pids, done, readings), daemon=True)
                sampler.start()
                try:
                    result = page.evaluate(WORKLOAD, dict(n=manifest["count"], m=width))
                    result.update(browser=channel, version=browser.version,
                                  sampledBrowserRssBytes=max(readings, default=None))
                    print(json.dumps(result), flush=True)
                    report["runs"].append(result)
                finally:
                    done.set()
                    sampler.join()
                    browser.close()
        finally:
            server.shutdown()
            thread.join()
    if args.save:
        report["finishedUtc"] = datetime.now(timezone.utc).isoformat()
        save_json(results_root() / manifest["snapshot"] / "posthoc-semantic-browser-check.json", report)


if __name__ == "__main__":
    main()
