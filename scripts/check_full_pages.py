"""Exercise the actual versioned full-corpus site with credentials absent, using local frozen records as the reference."""
import argparse
import gzip
import json
import os
import time
from urllib.parse import quote

import httpx
import numpy as np
from playwright.sync_api import expect,sync_playwright

from atlas.batch_run import artifacts
from atlas.full_export import shard
from atlas.io import PAGES,RESULTS,ROOT,now,read_json,save_json


def wait_for_deployment(url,snapshot,version):
    for _ in range(90):
        try:
            reply=httpx.get(url+"edition.json",params={"snapshot":snapshot,"check":int(time.time())},timeout=30)
            if reply.is_success:
                edition=reply.json()
                if edition["snapshot"]==snapshot and f"/resolve/{version}/" in edition["base"]:return
        except (httpx.HTTPError,ValueError,KeyError):pass
        time.sleep(15)
    raise RuntimeError("GitHub Pages has not served the expected snapshot yet")


def local_row(web,kind,size,row):
    with gzip.open(web/shard(kind,row//size),"rt",encoding="utf-8") as src:return json.load(src)[row%size]


def check(folder,url,*,revision=None,display_only=False):
    url=url.rstrip("/")+"/"
    version=revision or "atlas-"+folder.name
    wait_for_deployment(url,folder.name,version)
    web=artifacts(folder)/"release"/"web"
    info=read_json(web/"catalog.json")
    with gzip.open(web/"rank.bin.gz","rb") as src:rank=np.frombuffer(src.read(),dtype="<u4")
    highest=local_row(web,"details",info["detail_chunk"],int(rank[0]))
    lowest=local_row(web,"details",info["detail_chunk"],int(rank[-1]))
    shots=ROOT/"tmp"/"full-public-browser"/folder.name;shots.mkdir(parents=True,exist_ok=True)
    verified=[]
    with sync_playwright() as pw:
        channel=os.environ.get("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        for mobile in (False,True):
            browser=pw.chromium.launch(channel=channel)
            page=browser.new_page(viewport={"width":390 if mobile else 1440,"height":900},device_scale_factor=1)
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            try:
                page.goto(url,wait_until="domcontentloaded",timeout=90000)
                while page.locator("html").get_attribute("data-ready")!="true":
                    status=page.locator("#count").inner_text()
                    if page.get_by_role("button",name="Retry loading the atlas").is_visible():raise RuntimeError(status)
                    page.wait_for_function("old=>document.documentElement.dataset.ready==='true'||document.getElementById('count').textContent!==old",
                                           arg=status,timeout=180000)
                expect(page.locator("#count")).to_have_text(f"{info['count']:,} visible")
                link=page.locator("#report")
                if display_only:expect(link).to_have_text("Seed 42 results ↗")
                else:expect(link).to_have_attribute("href","paper.pdf")
                page.screenshot(path=shots/("mobile.png" if mobile else "desktop.png"),full_page=True)
                for ordinal,paper in ((int(rank[-1]),lowest),(int(rank[0]),highest)):
                    page.get_by_role("searchbox").fill(paper["id"])
                    expect(page.locator("#count")).to_have_text("1 visible",timeout=45000)
                    result=page.locator("#side .paper-row")
                    expect(result).to_have_count(1,timeout=45000)
                    expect(result).to_have_attribute("data-row",str(ordinal),timeout=45000)
                    expect(result.locator("strong")).to_have_text(paper["title"],timeout=45000)
                    like_count=paper["likes"]
                    expect(result.locator(".paper-likes")).to_have_text(f"{like_count:,} {'like' if like_count==1 else 'likes'}")
                    result.click()
                    expect(page.locator("#side h2")).to_have_text(paper["title"],timeout=45000)
                    paper_url="https://www.alphaxiv.org/abs/"+quote(paper["paper_id"],safe="/!'()*")
                    expect(page.locator("#side a.external")).to_have_attribute("href",paper_url)
                    items=page.locator("#side .paper-row")
                    expect(items).to_have_count(10,timeout=45000)
                    actual=items.evaluate_all("es=>es.map(e=>Number(e.dataset.row))")
                    if actual!=paper["neighbors"]:raise ValueError("Public neighbor order differs from the frozen table")
                page.get_by_role("button",name="Reset filters").click()
                page.locator("#likes").fill("0")
                page.locator("#maxLikes").fill("0")
                eligible=read_json(folder/"manifest.json")["zero_likes"]
                expect(page.locator("#count")).to_have_text(f"{eligible:,} visible",timeout=45000)
                page.get_by_role("button",name="Reset filters").click()
                if not mobile:
                    for key in ("pca","shuffle","umap"):
                        page.locator("#projection").select_option(key)
                        expect(page.locator("#layoutScore")).to_contain_text(f"{100*info['recall'][key]:.2f}%",timeout=240000)
                if errors:raise ValueError("Browser errors: "+" / ".join(errors))
                verified.append(dict(viewport="mobile" if mobile else "desktop",all_points=info["count"],
                                     low_id=lowest["id"],high_id=highest["id"],neighbors_per_paper=10))
            finally:browser.close()
    result=dict(snapshot=folder.name,version=version,url=url,verified_at=now(),layouts=["umap","pca","shuffle"],browser=verified)
    save_json(folder/("public-display-browser-verification.json" if display_only else "public-browser-verification.json"),result)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("snapshot");cli.add_argument("--url",default=PAGES+"all/")
    cli.add_argument("--display-only",action="store_true",help="Verify the pinned single-seed edition")
    args=cli.parse_args()
    folder=RESULTS/args.snapshot
    revision=read_json(folder/"public-display-map-verification.json")["revision"] if args.display_only else None
    print(check(folder,args.url,revision=revision,display_only=args.display_only))
