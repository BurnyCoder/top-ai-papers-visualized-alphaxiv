"""Exercise a released free search through the visible UI and record observed rankings."""
from contextlib import contextmanager
import argparse
import os
import re
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

from atlas.hierarchy import SNAPSHOT
from atlas.io import LOG, PAGES, RESULTS, ROOT, now, save_json, start_log
from atlas.semantic_local import prepare, serve
from check_semantic_worker import describe_host, memory_sample

# Qualitative examples fixed before opening the catalog. No reader-supplied text,
# authorization values, request logs, real paid connections or external uploads.
QUERIES = {
    "english": ["recovering 3D surfaces from photographs", "how to forecast the weather"],
    "multilingual": ["rekonstrukce 3D povrchů z fotografií", "jak předpovídat počasí"],
}


@contextmanager
def viewer(folder, location):
    if location != "local":
        yield PAGES+("all/" if location == "all" else "")
        return
    target = folder/"work"/"semantic"/"viewer"
    mounts = prepare(folder, ROOT/"docs"/"all", target)
    with serve(target, mounts, 0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


def wait(page, timeout=1_800_000):
    page.wait_for_function("""() => document.querySelector('#semanticPanel').ariaBusy === 'false'
        && (document.querySelector('.semantic-item') || document.querySelector('#semanticStatus.semantic-error'))""",
                           timeout=timeout)
    if page.locator("#semanticStatus.semantic-error").count():
        raise ValueError(page.locator("#semanticStatus").inner_text())
    expect(page.locator(".semantic-section").first.locator(".semantic-open strong").first).to_have_text(
        re.compile(r"^1\. (?!.*unavailable).+"), timeout=90_000)


def top_rows(page):
    return page.locator(".semantic-section").evaluate_all("""sections=>sections.map(section=>
      [...section.querySelectorAll(':scope > ol > .semantic-item')].map(item=>({
        id:Number(item.dataset.result), label:item.querySelector('.semantic-open strong').textContent,
        details:item.querySelector('.semantic-open small').innerText
      })))""")


def prepare_index(page, result):
    """Measure the download separately. Stop after a complete block, then resume."""
    download = page.locator("#semanticDownload")
    start = perf_counter()
    download.click()
    page.wait_for_function("""() => /files · [1-9]/.test(document.querySelector('#semanticStatus').textContent)
        || document.querySelector('#semanticPanel').ariaBusy === 'false'""", timeout=600_000)
    tick = perf_counter()
    # A cached transfer can finish between two Playwright actions.
    if page.evaluate("""() => {
        const pause=document.querySelector('#semanticCancel');
        if (pause.hidden) return false;
        pause.click();
        return true;
    }"""):
        expect(download).to_have_text("Resume download", timeout=60_000)
        result.update(pause_seconds=perf_counter()-tick, partial=page.locator("#semanticSize").inner_text())
        LOG.info("Resuming after %s", result["partial"])
        download.click()
    page.wait_for_function("""() => document.querySelector('#semanticPanel').ariaBusy === 'false'""",
                           timeout=3_600_000)
    expect(page.locator("#semanticStatus")).to_have_text("Index ready.")
    expect(page.locator("#semanticSize")).to_contain_text("installed")
    result["download_seconds"] = perf_counter()-start
    LOG.info("Index ready after %.1f seconds", result["download_seconds"])


def repeat(page, result, public):
    """Alternate warm queries. Check already displayed results again without external access."""
    if public:
        page.context.set_offline(True)
    result.update(warm_seconds=[], repeated_offline=public)
    for query in result["queries"]:
        page.locator("#semanticQuery").fill(query["text"])
        start = perf_counter()
        page.locator("#semanticSubmit").click()
        wait(page)
        result["warm_seconds"].append(perf_counter()-start)
        for observed, kind in zip(top_rows(page), ("papers", "clusters"), strict=True):
            if [r["id"] for r in observed] != [r["id"] for r in query[kind]]:
                raise ValueError(f"Different {kind} on repeat search")


def inspect(page, args, folder, name):
    toggle = page.locator("#semanticToggle")
    expect(toggle).to_be_visible(timeout=180_000)
    toggle.click()
    if args.model != "english":
        page.locator("#semanticModel").select_option(args.model)
    if args.full:
        page.locator("#semanticPrecision").select_option("full")
    submit = page.locator("#semanticSubmit")
    expect(submit).to_be_enabled(timeout=60_000)
    result = dict(size=page.locator("#semanticSize").inner_text(), queries=[])
    LOG.info("Ready with %s", result["size"])
    if args.full and args.location == "local":
        path = folder/"work"/"semantic"/args.model/"vectors.f32"
        started = perf_counter()
        page.locator("#semanticFiles").set_input_files(path, timeout=120_000)
        expect(page.locator("#semanticStatus")).to_contain_text("verified", timeout=1_800_000)
        result["file_check_seconds"] = perf_counter()-started
    else:
        prepare_index(page, result)
    for i, query in enumerate(QUERIES[args.model]):
        LOG.info("Submitting %s on device", query)
        page.locator("#semanticQuery").fill(query)
        start = perf_counter()
        submit.click()
        wait(page)
        elapsed = perf_counter()-start
        # The time above measures first title. Wait for the remaining visible
        # metadata before saving example rows and capturing the map.
        expect(page.locator(".semantic-section").first.locator(".semantic-open strong").filter(
            has_text=re.compile(r"^Paper #"))).to_have_count(0, timeout=90_000)
        papers, clusters = top_rows(page)
        if not papers or not clusters:
            raise ValueError("Expected both result lists")
        LOG.info("Query %s -> %s and %s in %.2fs", query, papers[0]["label"], clusters[0]["label"], elapsed)
        result["queries"].append(dict(text=query, papers=papers, clusters=clusters, seconds=elapsed))
        if i:
            continue
        if not args.phone:
            page.locator("#semanticSearch").evaluate("el => el.scrollIntoView({block:'start'})")
        page.screenshot(path=str(ROOT/"tmp"/f"{name}.png"))
        page.locator(".semantic-section").last.locator(".semantic-open").first.click()
        expect(page.locator("#branchBack")).to_be_visible(timeout=30_000)
        page.locator("#branchBack").click()
        wait(page)
        if [[r["id"] for r in section] for section in top_rows(page)] != [
                [r["id"] for r in section] for section in (papers, clusters)]:
            raise ValueError("Back did not restore the result lists")
        result["back_restored"] = True
        start = perf_counter()
        page.get_by_role("button", name="More papers", exact=True).click()
        expect(page.locator(".semantic-section").first.locator("ol > li").nth(len(papers))).to_be_visible(timeout=90_000)
        result["pagination_seconds"] = perf_counter()-start
        page.locator("#semanticSettings > summary").click()
        for value in ("only", "preview", "highlight"):
            page.locator("#semanticDisplay").select_option(value)
        page.locator("#semanticSettings > summary").click()
        start = perf_counter()
        page.locator("#likes").fill("10")
        wait(page)
        result["filter_seconds"] = perf_counter()-start
        result["filtered"] = top_rows(page)
        page.locator("#likes").fill("")
        wait(page)
    repeat(page, result, args.location != "local")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--location", choices=["local", "root", "all"], default="local")
    parser.add_argument("--model", choices=QUERIES, default="english")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--phone", action="store_true", help="Emulate a narrow touch screen on this computer")
    parser.add_argument("--profile", action="store_true", help="Use a fresh disk-backed profile for large transfers")
    args = parser.parse_args()
    folder = RESULTS/SNAPSHOT
    name = "posthoc-semantic-viewer-"+args.location+"-"+args.model+("-full" if args.full else "-compact")
    if args.phone:
        name += "-phone"
    if args.profile:
        name += "-profile"
    start_log(name)
    result = dict(snapshot=SNAPSHOT, model=args.model, full=args.full, location=args.location,
                  phone_emulation=args.phone, started=now(), passed=False, host=describe_host())
    errors, blocked = [], []
    with viewer(folder, args.location) as url, sync_playwright() as pw, TemporaryDirectory(
            prefix="atlas-test-", ignore_cleanup_errors=True) as profile:
        channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
        options = dict(viewport=dict(width=390, height=844) if args.phone else dict(width=1536, height=960),
                       has_touch=args.phone, is_mobile=args.phone)
        # Never reuse a reader's real profile. The context owns the browser in persistent mode.
        # https://playwright.dev/python/docs/api/class-browsertype#browser-type-launch-persistent-context
        if args.profile:
            context = pw.chromium.launch_persistent_context(profile, channel=channel, **options)
            browser = context.browser
        else:
            browser = pw.chromium.launch(channel=channel)
            context = browser.new_context(**options)
        done, readings = Event(), []
        sampler = None
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(120_000)
            def restrict(route):
                request = route.request
                host = urlsplit(request.url).hostname
                if request.method not in ("GET", "HEAD") or (args.location == "local" and host not in ("127.0.0.1", None)):
                    blocked.append(host)
                    return route.abort()
                return route.continue_()
            page.route("**/*", restrict)
            page.on("pageerror", lambda e: errors.append(str(e)[:250]))
            result.update(browser=browser.version, viewport=page.viewport_size, url=url, disk_profile=args.profile)
            page.goto(url, wait_until="domcontentloaded")
            result["initial_storage"] = page.evaluate("async()=>navigator.storage.estimate()")
            cdp = browser.new_browser_cdp_session()
            pids = [p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"]]
            sampler = Thread(target=memory_sample, args=(pids, done, readings), daemon=True)
            sampler.start()
            result.update(inspect(page, args, folder, name))
            result.update(storage=page.evaluate("async()=>navigator.storage.estimate()"))
            if errors or blocked:
                raise RuntimeError("Unexpected browser error or blocked network request")
            result["passed"] = True
        except Exception:
            if not page.is_closed() and page.locator("#semanticStatus.semantic-error").count():
                result["viewer_error"] = page.locator("#semanticStatus").inner_text()
            raise
        finally:
            done.set()
            if sampler:
                sampler.join()
            result.update(sampled_browser_rss_bytes=max(readings, default=None))
            result.update(finished=now(), page_errors=errors, blocked_hosts=blocked)
            save_json(folder/(name+".json"), result)
            context.close()
            if not args.profile:
                browser.close()


if __name__ == "__main__":
    main()
