"""Exercise the published site's normal controls in a real desktop and mobile Chromium browser."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect
from atlas.catalog import remote_catalog


def wait_for_index(page):
    """Allow a slow snapshot transfer to continue while the viewer reports progress."""
    status = page.locator("#subtitle")
    while not page.locator("#visible").inner_text():
        message = status.inner_text()
        if "could not be loaded" in message:
            raise AssertionError(message)
        # Restart the timeout only when another block arrives or the map is ready.
        page.wait_for_function("""previous => document.getElementById("visible").textContent ||
            document.getElementById("subtitle").textContent !== previous""",
            arg=message, timeout=120_000)


def check_like_sizes(page, papers, clusters):
    """Measure isolated dots on the rendered canvas, including their clickable edges."""
    legend = page.get_by_role("group", name="Likes per paper", exact=True)
    expect(legend).to_be_visible(timeout=5000)
    # Calibrate against the actual legend. Its samples and the plot use CSS pixels.
    sample = legend.locator("[data-likes]").last
    sample_likes = int(sample.get_attribute("data-likes"))
    sample_diameter = sample.locator("i").bounding_box()["width"]
    canvas = page.locator("canvas")
    search = page.get_by_role("searchbox")
    smallest = min(papers, key=lambda p: p["likes"])
    middle = min(papers, key=lambda p: abs(p["likes"] - 400))
    largest = max(papers, key=lambda p: p["likes"])
    for paper in (smallest, middle, largest):
        search.fill(paper["paper_id"])
        expect(page.locator("#visible")).to_have_text("1 visible")
        page.get_by_role("button", name="Fit visible papers").click()
        # Count contiguous, filled pixels on the center scanline after the redraw.
        diameter = canvas.evaluate("""async canvas => {
            await new Promise(requestAnimationFrame);
            const x = Math.floor(canvas.width / 2), y = Math.floor(canvas.height / 2);
            const row = canvas.getContext("2d").getImageData(0, y, canvas.width, 1).data;
            const filled = i => row[4 * i + 3] > 45;
            let left = x, right = x;
            while (left >= 0 && filled(left)) left--;
            while (right < canvas.width && filled(right)) right++;
            return (right - left - 1) * canvas.clientWidth / canvas.width;
        }""")
        expected = sample_diameter * (paper["likes"] / sample_likes) ** 0.5
        assert abs(diameter - expected) <= 2, (paper["paper_id"], diameter, expected)
    # The outer part of the largest paper's dot must behave like its center.
    box = canvas.bounding_box()
    x = box["x"] + box["width"] / 2 + diameter / 2 - 2
    y = box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    expect(page.locator("#tip")).to_contain_text(f'{largest["likes"]:,} likes')
    topic = clusters[str(largest["cluster"])]
    expect(page.locator("#tip .tip-topic")).to_have_text(topic.get("display_name") or topic["name"])
    expect(page.locator("#tip .tip-title")).to_have_text(largest["title"])
    expect(page.locator("#sideBody .row.point-hover")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("#tip")).to_be_hidden()
    expect(page.locator(".point-hover")).to_have_count(0)
    page.mouse.click(x, y)
    expect(page.locator("#sideBody h2")).to_have_text(largest["title"])
    page.get_by_role("button", name="Reset", exact=True).click()


def check_topic_order(page,papers):
    """Compare every menu total and visible topic row with a fresh sum of the matching records."""
    for year in ("",max(p["date"][:4] for p in papers)):
        page.locator("#year").select_option(year)
        page.locator("#topicTab").click()
        totals=Counter()
        for paper in papers:
            if not year or paper["date"][:4]==year:
                totals[paper["cluster"]]+=paper["likes"]
        options=page.locator("#cluster option").evaluate_all("opts=>opts.slice(1).map(o=>[Number(o.value),o.textContent])")
        sums=[totals[group] for group,_ in options]
        assert sums==sorted(totals.values(),reverse=True)+[0]*(len(options)-len(totals))
        def text(value):
            return f"{value:,} like" if value==1 else f"{value:,} likes"
        assert all(label.endswith(" · "+text(totals[group])) for group,label in options)
        assert page.locator("#sideBody .topic-likes").all_text_contents()==[text(value) for value in sums[:len(totals)]]
    page.get_by_role("button",name="Reset",exact=True).click()


def check_date_range(page, papers):
    """Compare the live date controls and topic totals against the edition's frozen records."""
    days = sorted({p["date"] for p in papers if p["date"]})
    first, last = next((a, b) for a, b in zip(days, days[1:]) if a[:4] != b[:4])
    year = page.get_by_label("Year", exact=True)
    year.select_option(label="Custom date range…")
    start, end = page.get_by_label("From", exact=True), page.get_by_label("To", exact=True)
    count = page.locator("#visible")
    for lower, upper in ((first, ""), (first, first), (first, last), ("", last), ("", "")):
        start.fill(lower)
        end.fill(upper)
        expected = sum((not lower and not upper) or
                       bool(p["date"] and (not lower or p["date"] >= lower) and (not upper or p["date"] <= upper))
                       for p in papers)
        expect(count).to_have_text(f"{expected:,} visible")
    start.fill(first)
    end.fill(last)
    page.locator("#topicTab").click()
    totals = Counter()
    for p in papers:
        if first <= p["date"] <= last:
            totals[p["cluster"]] += p["likes"]
    displayed = page.locator("#sideBody .topic-likes").all_text_contents()
    assert [int(label.split()[0].replace(",", "")) for label in displayed] == sorted(totals.values(), reverse=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Reset", exact=True).click()
    expect(count).to_have_text(f"{len(papers):,} visible")
    expect(start).to_be_hidden()


def run(url,channel,shots):
    url=url.rstrip("/")+"/"
    # The original map still reads its archived data from the project root.
    assets=urljoin(url,"../") if url.endswith("/over-100/") else url
    data=remote_catalog(assets)
    papers=data["papers"]
    leading=max(papers,key=lambda p:p["likes"])
    abstract=leading.get("abstract")
    if data.get("abstract_chunk_size"):
        i=papers.index(leading);size=data["abstract_chunk_size"]
        with urlopen(urljoin(assets,f"abstracts/{i//size}.json")) as r:abstract=json.load(r)[i%size]
    shots.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        # Match the CPU-only mode of the pytest suite for the standalone live-site check.
        flags = ["--disable-gpu", "--disable-webgpu", "--use-angle=swiftshader",
                 "--disable-accelerated-video-decode", "--disable-accelerated-video-encode"]
        browser=pw.chromium.launch(channel=channel or None,headless=True,
                                   args=flags if os.getenv("ATLAS_CPU_ONLY") == "1" else [])
        page=browser.new_page(viewport={"width":1440,"height":920},device_scale_factor=1)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url)
        wait_for_index(page)
        expect(page.locator("#visible")).to_have_text(f"{len(papers):,} visible")
        threshold=data.get("threshold_exclusive",100)
        expect(page.locator("#likes")).to_have_value(str(threshold+1))
        expect(page.locator("#subtitle")).to_contain_text(f"more than {threshold} likes")
        check_date_range(page,papers)
        check_topic_order(page,papers)
        check_like_sizes(page, papers, data["clusters"])
        if data.get("controls"):
            for mode in ("pca","shuffled","umap"):
                page.get_by_role("combobox",name="Map projection").select_option(mode)
                pct=100*data["controls"]["recall"][mode]
                expect(page.locator("#layoutScore")).to_contain_text(f"{pct:.2f}%",timeout=90000)
        page.screenshot(path=str(shots/"atlas-desktop.png"),full_page=True)
        search=page.get_by_role("searchbox")
        for value in (leading["title"],leading["authors"][0],leading["paper_id"]):
            search.fill(value)
            expect(page.locator("#sideBody")).to_contain_text(leading["title"])
        page.get_by_role("button",name="Fit visible papers").click()
        box=page.locator("canvas").bounding_box()
        page.mouse.click(box["x"]+box["width"]/2,box["y"]+box["height"]/2)
        expect(page.get_by_role("link",name="Open on alphaXiv")).to_have_attribute("href",urljoin("https://www.alphaxiv.org/abs/",leading["paper_id"]))
        page.get_by_text("Abstract",exact=True).click()
        expect(page.locator("details p")).to_have_text(abstract or "Title-only record",timeout=30000)
        nb=[papers[i]["title"] for i in leading["neighbors"]]
        assert page.locator("#sideBody .row").all_text_contents()==nb
        page.locator("#sideBody .row").first.click()
        expect(page.locator("#sideBody h2")).to_have_text(nb[0])
        page.reload()
        wait_for_index(page)
        expect(page.locator("#sideBody h2")).to_have_text(nb[0])
        page.get_by_role("button",name="Reset",exact=True).click()
        expect(page.locator("#likes")).to_have_value(str(threshold+1))
        before=hashlib.sha256(page.locator("canvas").screenshot()).digest()
        page.get_by_role("button",name="Zoom in").click()
        assert hashlib.sha256(page.locator("canvas").screenshot()).digest()!=before
        page.get_by_role("button",name="Zoom out").click()
        page.get_by_role("button",name="Fit visible papers").click()
        clustered=next(p for p in papers if p["cluster"]>=0 and p["subjects"])
        g=str(clustered["cluster"]);s=clustered["subjects"][0];y=clustered["date"][:4]
        page.locator("#cluster").select_option(g)
        expect(page.get_by_role("heading",name="Evidence for Luna’s label")).to_be_visible()
        page.locator("#subject").select_option(s);page.locator("#year").select_option(y)
        page.locator("#likes").fill(str(clustered["likes"]))
        expected=sum(str(p["cluster"])==g and s in p["subjects"] and p["date"][:4]==y and p["likes"]>=clustered["likes"] for p in papers)
        expect(page.locator("#visible")).to_have_text(f"{expected:,} visible")
        search.fill("impossible-title-xxxxxxxxxxx")
        expect(page.get_by_text("No papers match these filters.")).to_be_visible()
        page.get_by_role("button",name="Reset",exact=True).click()
        with page.expect_download() as downloaded:page.get_by_role("link",name="Download CSV").click()
        assert downloaded.value.suggested_filename==data.get("csv","papers.csv")
        expect(page.get_by_role("combobox",name="Atlas edition")).to_have_value(str(threshold))
        if threshold in (10,20):
            root = urljoin(url, "../")
            for other in ((20,50,100,10) if threshold==10 else (50,100,20)):
                page.get_by_role("combobox",name="Atlas edition").select_option(str(other))
                page.wait_for_url(urljoin(root, f"over-{other}/"))
                wait_for_index(page)
                expect(page.locator("#subtitle")).to_contain_text(f"more than {other} likes")
                expect(page.locator("#likes")).to_have_value(str(other+1))
        mobile=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=1)
        mobile.goto(url)
        wait_for_index(mobile)
        expect(mobile.locator("#visible")).to_have_text(f"{len(papers):,} visible")
        check_date_range(mobile,papers)
        expect(mobile.get_by_role("group", name="Likes per paper", exact=True)).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path=str(shots/"atlas-mobile.png"),full_page=True)
        mobile.get_by_role("searchbox").fill(clustered["paper_id"])
        mobile.locator("#sideBody .row").first.click()
        expect(mobile.get_by_role("link",name="Open on alphaXiv")).to_be_visible()
        assert not errors,errors
        browser.close()
    print("Browser checks passed for",url,"with",len(papers),"papers")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("url");ap.add_argument("--channel",default="chrome");ap.add_argument("--shots",type=Path,default=Path("tmp/qa"))
    args=ap.parse_args();run(args.url,args.channel,args.shots)
