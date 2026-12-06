"""Serve the actual static release over HTTP and exercise both rendering backends in Chromium."""
import functools
from io import BytesIO
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from atlas.full_site import install_site
from test_full_release import fixture


@pytest.fixture(scope="module")
def fixture_url(tmp_path_factory,request):
    folder=tmp_path_factory.mktemp("full-browser")
    with pytest.MonkeyPatch.context() as settings:
        if hasattr(request,"param"):
            settings.setattr("atlas.full_export.LIGHT",request.param)
        release,_=fixture(folder)
    install_site(release,folder.name,base="web/",paper_table=release/"tables/papers.parquet")
    install_site(release/"first",folder.name,base="../web/",report="display-map.md")
    handler=functools.partial(SimpleHTTPRequestHandler,directory=release)
    server=ThreadingHTTPServer(("127.0.0.1",0),handler)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


# Give the delayed paper its own metadata request. Other browser checks use production shards.
@pytest.mark.parametrize("fixture_url",[1],indirect=True,scope="module")
def test_search_retires_old_rows_before_the_next_id_and_its_metadata_arrive(fixture_url):
    with sync_playwright() as pw:
        channel=os.getenv("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        browser=pw.chromium.launch(channel=channel)
        try:
            page=browser.new_page()
            page.goto(fixture_url)
            rows=page.locator("#side .paper-row")
            expect(rows).to_have_count(20)
            lookup,metadata=[],[]
            page.route("**/web/ids/*.json.gz",lambda route:lookup.append(route))
            page.route("**/web/light/0/0.json.gz",lambda route:metadata.append(route))
            search=page.get_by_role("searchbox")
            with page.expect_request("**/web/ids/*.json.gz"):
                search.fill("group-000")
            expect(rows).to_have_count(0)
            with page.expect_request("**/web/light/0/0.json.gz"):
                lookup.pop().continue_()
            expect(page.locator("#count")).to_have_text("1 visible")
            expect(rows).to_have_count(0)
            page.unroute("**/web/ids/*.json.gz")
            search.fill("group-004")
            expect(rows).to_have_attribute("data-row","4")
            rows.click()
            expect(page.locator("#side h2")).to_have_text("Optical fields record 4")
            with page.expect_request_finished(lambda req:"/web/light/0/0.json.gz" in req.url):
                metadata.pop().continue_()
            expect(page.locator("#side h2")).to_have_text("Optical fields record 4")
        finally:
            browser.close()


def test_topic_examples_show_their_like_counts_before_the_map_loads(fixture_url):
    with sync_playwright() as pw:
        channel=os.getenv("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        browser=pw.chromium.launch(channel=channel)
        try:
            page=browser.new_page()
            pending=[]
            summary=[]
            page.route("**/topic-likes.json?*",lambda route:summary.append(route))
            page.route("**/web/points/*.bin.gz",lambda route:pending.append(route))
            with page.expect_request("**/topic-likes.json?*"):
                page.goto(fixture_url,wait_until="domcontentloaded")
            expect(page.get_by_role("button",name="Topics",exact=True)).to_be_disabled()
            with page.expect_request("**/web/points/*.bin.gz"):
                summary.pop().continue_()
            page.get_by_role("button",name="Topics",exact=True).click()
            expect(page.locator(".topic-row .topic-likes")).to_have_text(["11,713 likes","6,848 likes","6,848 likes"])
            page.locator(".topic-row",has_text="Quantum inference").click()
            likes=page.locator("#side .paper-row .paper-likes")
            expect(likes).to_have_text(["0 likes","1 like"])
            for tile in pending:
                tile.continue_()
            expect(page.locator("#count")).to_have_text("20 visible")
            expect(likes).to_have_text(["0 likes","1 like"])
        finally:
            browser.close()


@pytest.mark.parametrize("touch",[False,True],ids=["desktop","phone"])
def test_topic_menu_reopens_after_a_selection_and_preserves_filters(fixture_url,touch):
    with sync_playwright() as pw:
        channel=os.getenv("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        browser=pw.chromium.launch(channel=channel)
        try:
            page=browser.new_page(viewport={"width":390 if touch else 1440,"height":850},
                                  has_touch=touch,is_mobile=touch)
            page.goto(fixture_url)
            count=page.locator("#count")
            expect(count).to_have_text("48 visible",timeout=20000)
            topic=page.get_by_role("combobox",name="Topic",exact=True)
            page.get_by_role("button",name="Topics",exact=True).click()
            page.locator(".topic-row",has_text="Quantum inference").click()
            expect(topic).to_have_value("Quantum inference")

            toggle=page.get_by_role("button",name="Toggle topic menu")
            menu=page.get_by_role("listbox",name="Topic choices")
            expect(toggle).to_be_visible()
            def activate(control):
                if touch:control.tap()
                else:control.click()
            activate(toggle)
            expect(menu).to_be_visible()
            expect(topic).to_have_attribute("aria-expanded","true")
            expect(menu.get_by_role("option",name="Optical fields",exact=True)).to_be_visible()
            expect(count).to_have_text("20 visible")
            activate(menu.get_by_role("option",name="Unassigned",exact=True))
            expect(menu).to_be_hidden()
            expect(topic).to_have_value("Unassigned")
            expect(count).to_have_text("8 visible")

            activate(topic)
            activate(menu.get_by_role("option",name="All topics",exact=True))
            expect(count).to_have_text("48 visible")
            topic.fill("tical")
            expect(count).to_have_text("20 visible")
            expect(menu.get_by_role("option").locator(".topic-name")).to_have_text("Optical fields")
            topic.press("ArrowDown")
            topic.press("Enter")
            expect(topic).to_have_value("Optical fields")
            activate(toggle)
            activate(toggle)
            expect(menu).to_be_hidden()
            topic.press("ArrowDown")
            expect(menu).to_be_visible()
            topic.press("Escape")
            expect(menu).to_be_hidden()
            expect(topic).to_have_value("Optical fields")
            activate(toggle)
            page.get_by_role("searchbox").click()
            expect(menu).to_be_hidden()
            page.get_by_role("button",name="Reset filters").click()
            expect(topic).to_have_value("")
            expect(count).to_have_text("48 visible")
        finally:
            browser.close()


def test_topic_lists_rank_the_same_matching_papers_by_total_likes(fixture_url):
    with sync_playwright() as pw:
        channel=os.getenv("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        browser=pw.chromium.launch(channel=channel)
        try:
            page=browser.new_page()
            page.goto(fixture_url)
            expect(page.locator("#count")).to_have_text("48 visible",timeout=20000)
            page.get_by_role("button",name="Topics",exact=True).click()
            rows=page.locator("#side .topic-row")
            menu=page.get_by_role("listbox",name="Topic choices")
            toggle=page.get_by_role("button",name="Toggle topic menu")
            def check(names,totals):
                expect(rows.locator(".topic-name")).to_have_text(names)
                expect(rows.locator(".topic-likes")).to_have_text(totals)
                toggle.click()
                expect(menu.get_by_role("option").first).to_have_accessible_name("All topics")
                expect(menu.locator(".topic-likes")).to_have_text(totals)
                expect(menu.locator(".topic-name")).to_have_text(names)
                toggle.click()
            check(["Unassigned","Optical fields","Quantum inference"],["11,713 likes","6,848 likes","6,848 likes"])
            page.locator("#year").select_option("2020")
            check(["Quantum inference","Optical fields","Unassigned"],["3,313 likes","1,812 likes","11 likes"])
            rows.filter(has_text="Unassigned").click()
            toggle.click()
            expect(menu.locator(".topic-name")).to_have_text(["Quantum inference","Optical fields","Unassigned"])
            menu.get_by_role("option",name="All topics",exact=True).click()
            page.locator("#maxLikes").fill("0")
            check(["Optical fields","Quantum inference","Unassigned"],["0 likes"]*3)
            page.get_by_role("button",name="Reset filters").click()
            check(["Unassigned","Optical fields","Quantum inference"],["11,713 likes","6,848 likes","6,848 likes"])
        finally:
            browser.close()


@pytest.mark.parametrize("mobile",[False,True])
def test_browse_full_population_and_change_projection(fixture_url,mobile):
    with sync_playwright() as pw:
        channel=os.getenv("ATLAS_BROWSER_CHANNEL","msedge" if os.name=="nt" else "chromium")
        browser=pw.chromium.launch(channel=channel,args=["--disable-webgl"] if mobile else [])
        page=browser.new_page(viewport={"width":390 if mobile else 1440,"height":850},device_scale_factor=1)
        failures=[]
        page.on("pageerror",lambda exc:failures.append(str(exc)))
        page.goto(fixture_url)
        count=page.locator("#count")
        expect(count).to_have_text("48 visible",timeout=20000)
        expect(page.locator("#projection")).to_be_enabled()
        # Map readiness precedes the independent metadata requests for the first 20 rows.
        expect(page.locator("#side .paper-row")).to_have_count(20,timeout=20000)
        most_liked=page.locator('#side .paper-row[data-row="4"]')
        expect(most_liked.locator(".paper-likes")).to_be_visible()
        expect(most_liked.locator("small")).to_have_text("1,600 likes · René Åström · 2611.00004")
        expect(page.locator("#report")).to_have_attribute("href","paper.pdf")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator("#canvas").bounding_box()["height"]>=300
        if mobile:
            assert page.locator("#canvas").evaluate("c=>!!c.getContext('2d')")
        search=page.get_by_role("searchbox")
        search.fill("optic fiel")
        expect(count).to_have_text("20 visible")
        search.fill("René Astrom")
        expect(count).to_have_text("24 visible")
        page.locator("#maxLikes").fill("0")
        expect(count).to_have_text("5 visible")
        expect(page.locator("#side .paper-likes")).to_have_text(["0 likes"]*5)
        page.locator("#year").select_option("2020")
        expect(count).to_have_text("2 visible")
        page.locator("#subject").select_option("physics.optics")
        expect(count).to_have_text("0 visible")
        page.get_by_role("button",name="Reset filters").click()
        search.fill("2611.00002v1")
        expect(count).to_have_text("1 visible")
        expect(page.locator("#side .paper-likes")).to_have_text("11 likes")
        page.locator("#side .paper-row").click()
        expect(page.locator("#side h2")).to_have_text("Optical fields record 2")
        expect(page.locator("#side .abstract")).to_contain_text("Title-only")
        expect(page.locator("#side .external")).to_have_attribute("href","https://www.alphaxiv.org/abs/2611.00002")
        expect(page.locator("#side .paper-row")).to_have_count(10)
        expect(page.locator('#side .paper-row[data-row="6"] .paper-likes')).to_have_text("1 like")
        page.locator("#side .paper-row").first.click()
        expect(page.locator("#side h2")).to_have_text("Optical fields record 3")
        page.get_by_role("button",name="Reset filters").click()
        page.get_by_role("button",name="Topics",exact=True).click()
        page.locator(".topic-row",has_text="Quantum inference").click()
        expect(count).to_have_text("20 visible")
        expect(page.locator("#side h3")).to_have_text("Papers supporting this name")
        expect(page.locator("#side .paper-row")).to_have_count(2)
        for layout,score in (("pca","10.00%"),("shuffle","5.00%"),("umap","20.00%")):
            page.locator("#projection").select_option(layout)
            expect(page.locator("#layoutScore")).to_contain_text(score)
        page.get_by_role("button",name="Reset filters").click()
        diameters=[]
        for ordinal in (3,4):
            search.fill(f"group-{ordinal:03d}")
            expect(count).to_have_text("1 visible")
            page.get_by_role("button",name="Fit the map").click()
            pixels=Image.open(BytesIO(page.locator("#canvas").screenshot())).convert("RGB")
            cx,cy=pixels.width//2,pixels.height//2
            background=pixels.getpixel((3,3))
            def filled(x):
                return max(abs(a-b) for a,b in zip(pixels.getpixel((x,cy)),background))>35
            left=right=cx
            while left>0 and filled(left):left-=1
            while right<pixels.width and filled(right):right+=1
            diameters.append(right-left-1)
        # A factor of sixteen in likes gives a factor of four in diameter, within a pixel of raster rounding.
        assert abs(diameters[0]-2*10**.5)<=2 and abs(diameters[1]-2*160**.5)<=2
        search.fill("group-004")
        expect(count).to_have_text("1 visible")
        page.get_by_role("button",name="Fit the map").click()
        canvas=page.locator("#canvas")
        canvas.press("+")
        canvas.press("ArrowLeft")
        page.get_by_role("button",name="Fit the map").click()
        box=canvas.bounding_box()
        # A 1,600-like point has a radius of sqrt(160), so a click ten CSS pixels out is still inside.
        canvas.click(position={"x":box["width"]/2+10,"y":box["height"]/2})
        expect(page.locator("#side h2")).to_have_text("Optical fields record 4")
        if not mobile:
            page.goto(fixture_url+"first/")
            expect(page.locator("#count")).to_have_text("48 visible")
            expect(page.get_by_role("link",name="Seed 42 results")).to_have_attribute("href","display-map.md")
            page.get_by_role("button",name="Topics",exact=True).click()
            expect(page.locator("#side .topic-likes")).to_have_text(["11,713 likes","6,848 likes","6,848 likes"])
        assert not failures,failures
        browser.close()
