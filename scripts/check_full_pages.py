"""Exercise the actual versioned full-corpus site with credentials absent, using local frozen records as the reference."""
import argparse
import gzip
import json
import os
import time
from urllib.parse import quote

import httpx
import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
from dotenv import load_dotenv
from playwright.sync_api import expect,sync_playwright

from atlas.batch_run import artifacts
from atlas.full_export import shard
from atlas.io import PAGES,RESULTS,ROOT,now,read_json,save_json


def wait_for_deployment(url,snapshot,version,xyz_url=None):
    for _ in range(90):
        try:
            reply=httpx.get(url+"edition.json",params={"snapshot":snapshot,"check":int(time.time())},timeout=30)
            if reply.is_success:
                edition=reply.json()
                if (edition["snapshot"]==snapshot and f"/resolve/{version}/" in edition["base"] and
                        (xyz_url is None or edition.get("umap3d")==xyz_url)):return
        except (httpx.HTTPError,ValueError,KeyError):pass
        time.sleep(15)
    raise RuntimeError("GitHub Pages has not served the expected snapshot yet")


def local_row(web,kind,size,row):
    with gzip.open(web/shard(kind,row//size),"rt",encoding="utf-8") as src:return json.load(src)[row%size]


def alpha_url(paper):
    return "https://www.alphaxiv.org/abs/"+quote(paper["paper_id"],safe="/!'()*")


def check_publication_dates(page, paper_table):
    """Compare leap-day and cross-year results with an independent filter on the frozen table."""
    days = pq.read_table(paper_table, columns=["date"]).column("date")
    page.get_by_label("Year", exact=True).select_option(label="Custom date range…")
    verified = []
    for lower, upper in (("2024-02-29", "2024-02-29"), ("2023-12-31", "2024-01-01")):
        expected = pc.sum(pc.and_(pc.greater_equal(days, lower), pc.less_equal(days, upper))).as_py()
        page.get_by_label("From", exact=True).fill(lower)
        page.get_by_label("To", exact=True).fill(upper)
        expect(page.locator("#count")).to_have_text(f"{expected:,} visible", timeout=90000)
        verified.append(dict(first=lower, last=upper, papers=expected))
    page.get_by_role("button", name="Reset filters").click()
    return verified


def check_xyz(page,info,manifest,paper,mobile,shots):
    """Open a known paper by tapping its plotted XYZ point after rotating the full public release."""
    canvas=page.locator("#canvas")
    expect(canvas).to_have_attribute("data-view","2d")
    page.get_by_role("button",name="3D",exact=True).click()
    expect(canvas).to_have_attribute("data-view","3d",timeout=300000)
    expect(page.locator("#count")).to_have_text(f"{info['count']:,} visible")
    expect(page.locator("#layoutScore")).to_contain_text(f"{100*manifest['mean_recall']:.2f}%")
    observation=dict(visible=page.locator("#count").inner_text(),score=page.locator("#layoutScore").inner_text(),
                     viewer_script=page.locator('script[type="module"]').get_attribute("src"))
    canvas.press("ArrowRight")
    page.screenshot(path=shots/("mobile-3d.png" if mobile else "desktop-3d.png"),full_page=True,timeout=90000)
    page.get_by_role("searchbox").fill(paper["id"])
    expect(page.locator("#count")).to_have_text("1 visible",timeout=45000)
    page.get_by_role("button",name="Fit the map").click()
    box=canvas.bounding_box()
    center={"x":box["width"]/2,"y":box["height"]/2}
    if mobile:canvas.tap(position=center,timeout=45000)
    else:canvas.click(position=center,timeout=45000)
    expect(page.locator("#side h2")).to_have_text(paper["title"],timeout=45000)
    expect(page.locator("#side .paper-row")).to_have_count(10,timeout=45000)
    paper_url=alpha_url(paper)
    expect(page.locator("#side a.external")).to_have_attribute("href",paper_url)
    observation.update(selected_title=page.locator("#side h2").inner_text(),selected_url=paper_url,
                       picked_with="tap" if mobile else "click")
    page.get_by_role("button",name="2D",exact=True).click()
    expect(canvas).to_have_attribute("data-view","2d")
    expect(page.locator("#side h2")).to_have_text(paper["title"])
    expect(page.locator("#count")).to_have_text("1 visible")
    page.get_by_role("button",name="Reset filters").click()
    return observation


def check(folder,url,*,revision=None,display_only=False,numeric_root=None,xyz=False):
    url=url.rstrip("/")+"/"
    version=revision or "atlas-"+folder.name
    xyz_receipt=read_json(folder/"public-umap-3d-verification.json") if xyz else {}
    wait_for_deployment(url,folder.name,version,xyz_receipt.get("manifest"))
    web=(numeric_root or artifacts(folder))/"release"/"web"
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
            page=browser.new_page(viewport={"width":390 if mobile else 1440,"height":900},device_scale_factor=1,has_touch=mobile)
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
                ranges = check_publication_dates(page, web.parent/"tables"/"papers.parquet")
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
                    expect(page.locator("#side a.external")).to_have_attribute("href",alpha_url(paper))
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
                spatial=check_xyz(page,info,read_json(web/"umap3d"/"manifest.json"),highest,mobile,shots) if xyz else None
                if not mobile:
                    for key in ("pca","shuffle","umap"):
                        page.locator("#projection").select_option(key)
                        expect(page.locator("#layoutScore")).to_contain_text(f"{100*info['recall'][key]:.2f}%",timeout=240000)
                if errors:raise ValueError("Browser errors: "+" / ".join(errors))
                observed=dict(viewport="mobile" if mobile else "desktop",all_points=info["count"],
                              low_id=lowest["id"],high_id=highest["id"],neighbors_per_paper=10,
                              publication_intervals=ranges)
                if spatial:observed["umap_3d"]=spatial
                verified.append(observed)
            finally:browser.close()
    result=dict(snapshot=folder.name,version=version,url=url,verified_at=now(),layouts=["umap","pca","shuffle"],browser=verified)
    if xyz:
        result.update(xyz_revision=xyz_receipt["revision"],layouts=[*result["layouts"],"umap-3d"])
        save_json(folder/"public-umap-3d-browser-verification.json",result)
    else:
        save_json(folder/("public-display-browser-verification.json" if display_only else "public-browser-verification.json"),result)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("snapshot");cli.add_argument("--url",default=PAGES+"all/")
    cli.add_argument("--display-only",action="store_true",help="Verify the pinned single-seed edition")
    cli.add_argument("--umap-3d",action="store_true",help="Verify the pinned 3D extension in desktop and touch browsers")
    cli.add_argument("--artifacts",help="External numeric archive for the 3D extension")
    args=cli.parse_args()
    folder=RESULTS/args.snapshot
    root=None
    if args.umap_3d:
        from atlas.umap3d import locations
        load_dotenv(ROOT/".env",override=False)
        folder,root=locations(args.snapshot,args.artifacts)
    display=args.display_only or args.umap_3d
    revision=read_json(folder/"public-display-map-verification.json")["revision"] if display else None
    print(check(folder,args.url,revision=revision,display_only=display,numeric_root=root,xyz=args.umap_3d))
