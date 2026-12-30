"""Verify the optional original-model viewer with one archived vector and no live provider."""
import argparse
import os
from urllib.parse import urlsplit

import numpy as np
from playwright.sync_api import expect, sync_playwright

from atlas.hierarchy import SNAPSHOT
from atlas.io import LOG, RESULTS, now, read_json, save_json, start_log
from check_semantic_viewer import prepare_index, top_rows, viewer, wait


def check(location):
    folder = RESULTS/SNAPSHOT
    name = "posthoc-semantic-archive-"+location
    start_log(name)
    row = read_json(folder/"posthoc-semantic-pq-openai.json")["protocol"]["dev"][0]
    vector = np.load(folder/"work"/"artifacts"/"embeddings.npy", mmap_mode="r")[row].tolist()
    result = dict(location=location, started=now(), snapshot=SNAPSHOT, query_row=row,
                  provider="Playwright mock returning an archived vector", passed=False)
    service = "https://reader.example/v1/embeddings"
    calls, blocked = [], []

    def intercept(route):
        # The reserved host is fulfilled in-process. No POST leaves the browser.
        request = route.request
        host = urlsplit(request.url).hostname
        if request.method == "POST" and request.url == service:
            calls.append(request.post_data_json["model"])
            return route.fulfill(json=dict(model="text-embedding-3-large", data=[dict(embedding=vector)]),
                                 headers={"Access-Control-Allow-Origin": "*"})
        if request.method not in ("GET", "HEAD") or (location == "local" and host not in ("127.0.0.1", None)):
            blocked.append(host)
            return route.abort()
        return route.continue_()

    with viewer(folder, location) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium"))
        try:
            page = browser.new_page(service_workers="block")
            page.set_default_timeout(180_000)
            page.route("**/*", intercept)
            page.goto(url, wait_until="domcontentloaded")
            page.locator("#semanticToggle").click()
            page.locator("#semanticModel").select_option("openai")
            page.locator("#semanticPrecision").select_option("full")
            expect(page.locator("#semanticSize")).to_contain_text("Full scan")
            result["full_offer"] = page.locator("#semanticSize").inner_text()
            page.locator("#semanticPrecision").select_option("compressed")
            expect(page.locator("#semanticSize")).to_contain_text("Approximate")
            result["compressed_offer"] = page.locator("#semanticSize").inner_text()
            page.locator("#semanticQuery").fill(f"Archived paper {row}")
            submit = page.locator("#semanticSubmit")
            expect(submit).to_be_disabled()
            prepare_index(page, result)
            page.locator("[data-route]").select_option("service")
            page.locator("[data-endpoint]").fill(service)
            page.locator("[data-token]").fill("atlas_"+"a"*43)
            page.locator("[data-connect]").click()
            expect(submit).to_be_disabled()
            if calls:
                raise ValueError("Request before consent")
            page.locator("[data-consent]").check()
            submit.click()
            wait(page)
            result["papers"], result["clusters"] = top_rows(page)
            if result["papers"][0]["id"] != row or not result["clusters"]:
                raise ValueError("Missing nearest paper or cluster")
            page.locator("#semanticSettings > summary").click()
            page.locator("#semanticMode").select_option("closest")
            wait(page)
            page.locator("[data-disconnect]").click()
            expect(submit).to_be_disabled()
            if calls != ["text-embedding-3-large"] or blocked:
                raise ValueError("Unexpected provider activity")
            LOG.info("Retrieved archived row %s with one intercepted request", row)
            result.update(passed=True, browser=browser.version)
        finally:
            result.update(finished=now(), mock_requests=len(calls), blocked_hosts=blocked)
            save_json(folder/(name+".json"), result)
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--location", choices=["local", "root", "all"], default="local")
    check(parser.parse_args().location)
