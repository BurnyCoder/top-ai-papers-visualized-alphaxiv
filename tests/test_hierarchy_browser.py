"""Verify hierarchy navigation on the real static viewer with a synthetic 48-paper tree."""
from functools import partial
import gzip
import hashlib
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
import os
import re
from runpy import run_path
from shutil import copyfile
from threading import Thread

import httpx
import numpy as np
import pytest
from PIL import Image
from playwright.sync_api import Error as BrowserError, expect, sync_playwright

from atlas.full_site import install_site, install_viewer
from atlas.io import PAGES, ROOT, read_json, save_json
from atlas.publish import install_web_assets
from atlas.web_assets import THRESHOLD_VIEWER
from atlas.umap3d import export_tiles
from test_full_browser import StaticSiteHandler
from test_full_release import fixture


def _hierarchy(folder, info):
    """Create two disconnected roots and six automatic clusters of eight papers each."""
    folder.mkdir()
    n = info["count"]
    groups = {i: [i] for i in range(n)}
    pairs = []
    for level in (range(0, 48), range(48, 72), range(72, 84), range(84, 90), [90, 91]):
        for a, b in zip(level[::2], level[1::2], strict=True):
            groups[n + len(pairs)] = groups[a] + groups[b]
            pairs.append((a, b))
    names = {i: dict(name=f"Group {i}", evidence=members[:2]) for i, members in groups.items() if i >= 84}
    names[84]["name"] = names[85]["name"] = "Shared name"

    def resource(name, data):
        blob = data if isinstance(data, bytes) else np.asarray(data, dtype="<u4").tobytes()
        (folder / name).write_bytes(gzip.compress(blob))
        return dict(url=name, sha256=hashlib.sha256(blob).hexdigest())

    manifest = {k: info[k] for k in ("snapshot", "count", "ordered_group_sha256")}
    manifest.update(version=1, components=2, auto_k=6, download="https://example.org/hierarchy",
                    presets=[dict(name="Fields", k=2), dict(name="Areas", k=3), dict(name="Topics", k=6)],
                    base=resource("base.gz", 84 + np.arange(n) // 8),
                    upper=resource("upper.gz", pairs[42:]), lower=resource("lower.gz", pairs[:42]),
                    names=resource("names.gz", json.dumps(names).encode()),
                    keywords=resource("keywords.gz", "".join(f"Words {i}\n" for i in range(48, 90)).encode()))
    save_json(folder / "manifest.json", manifest)


@pytest.fixture(scope="module")
def hierarchy_url(tmp_path_factory, request):
    folder = tmp_path_factory.mktemp("hierarchy")
    with pytest.MonkeyPatch.context() as settings:
        if hasattr(request, "param"):
            settings.setattr("atlas.full_export.LIGHT", request.param)
        release, info = fixture(folder)
    _hierarchy(release / "tree", info)
    n = info["count"]
    angle = np.arange(n)*2*np.pi/n
    xyz = np.column_stack((np.cos(angle), np.sin(angle), np.zeros_like(angle))).astype("<f4")
    identity = {k: info[k] for k in ("snapshot", "count", "ordered_group_sha256", "seed")}
    export_tiles(release / "web" / "umap3d", xyz, dict(identity, n_components=3),
                 dict(matched_neighbors=120, mean_recall=.25), info["point_chunk"])
    install_site(release, folder.name, base="web/", paper_table=release / "tables" / "papers.parquet")
    edition = release / "edition.json"
    save_json(edition, dict(read_json(edition), hierarchy="tree/manifest.json"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticSiteHandler, directory=release))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def viewer(request):
    mobile = getattr(request, "param", False)
    with sync_playwright() as pw:
        channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
        flags = ["--disable-webgl"] if mobile else ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        browser = pw.chromium.launch(channel=channel, args=flags)
        page = browser.new_page(viewport={"width": 390 if mobile else 1320, "height": 900}, has_touch=mobile)
        page.set_default_timeout(60_000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            yield page
            assert not errors, errors
        finally:
            browser.close()


def _show(page, url, *, isolated=False):
    page.goto(url)
    page.wait_for_function("document.documentElement.dataset.ready === 'true'")
    if isolated:
        page.get_by_role("checkbox", name="Show other clusters").uncheck()


def _expect_returned_row(page, node):
    """Measure without clicking, focusing or scrolling the expected row in the test."""
    expect(page.locator("#treeTab")).to_have_attribute("aria-pressed", "true")
    tree = page.locator("#treeList")
    expect(tree.locator("[aria-current]")).to_have_count(0)
    row = tree.locator(".tree-row.retained")
    expect(row).to_have_count(1)
    expect(row.locator("..")).to_have_attribute("data-node", str(node))
    expect(row.locator(".tree-link")).to_have_accessible_name(re.compile("Highlighted cluster"))
    _expect_in_tree_view(row)


def _expect_in_tree_view(row):
    """Check both edges of the row without asking the browser to bring it into view."""
    assert row.evaluate("""row=>{
        const panel = row.closest('#treeList').getBoundingClientRect(), box = row.getBoundingClientRect();
        return box.height > 0 && box.top >= panel.top - 1 && box.bottom <= panel.bottom + 1;
    }""")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_multiscale_home_and_original_edition(tmp_path, viewer):
    """Rebuild both entry points under a project prefix, then follow real edition links."""
    release, info = fixture(tmp_path / "snapshot")
    docs = tmp_path / "docs"
    site = docs / "all"
    base = (release / "web").relative_to(site, walk_up=True).as_posix() + "/"
    install_site(site, info["snapshot"], base=base,
                 hierarchy="tree/manifest.json", paper_table=release / "tables/papers.parquet")
    _hierarchy(site / "tree", info)
    home = docs / "index.html"
    before = home.read_bytes()
    copyfile(ROOT / "docs/atlas.json", docs / "atlas.json")
    install_web_assets(docs)
    install_web_assets(docs, THRESHOLD_VIEWER)
    assert home.read_bytes() == before
    original = docs / "over-100/index.html"
    saved = original.read_bytes()
    install_viewer(site)
    assert home.read_bytes() == before and original.read_bytes() == saved

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticSiteHandler, directory=tmp_path))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    page = viewer
    url = f"http://127.0.0.1:{server.server_port}/docs/"
    try:
        for route in ("", "all/"):
            _show(page, url + route)
            assert page.url == url + route
            expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", PAGES)
            expect(page.locator('meta[property="og:url"]')).to_have_attribute("content", PAGES)
            preview = page.locator('meta[property="og:image"]').get_attribute("content")
            assert preview == PAGES + "images/multiscale-social.png"
            expect(page.locator('meta[name="twitter:image"]')).to_have_attribute("content", preview)
            alt = page.locator('meta[property="og:image:alt"]').get_attribute("content")
            assert "tree" in alt and "clusters" in alt
            expect(page.locator('meta[name="twitter:image:alt"]')).to_have_attribute("content", alt)
            with Image.open(ROOT / "docs/images/multiscale-social.png") as card:
                assert alt == card.info["Description"]
                for dim, pixels in zip(("width", "height"), card.size, strict=True):
                    expect(page.locator(f'meta[property="og:image:{dim}"]')).to_have_attribute("content", str(pixels))
            assert preview.startswith(PAGES) and (ROOT / "docs" / preview.removeprefix(PAGES)).is_file()
            expect(page.locator("#topicMode")).to_have_value("hierarchy")
            expect(page.locator("#followZoom")).to_be_checked()
            expect(page.locator("#treePanel")).to_be_visible()
            expect(page.locator("#count")).to_have_text("48 visible")
            expect(page.locator(".heading")).to_contain_text("Multiscale clustering")
            paper = page.get_by_role("link", name="Research paper")
            expect(paper).to_be_visible()
            assert paper.evaluate("a=>a.href") == url + "paper.pdf"
            poster = page.get_by_role("link", name="Conference poster")
            expect(poster).to_be_visible()
            assert poster.evaluate("a=>a.href") == url + "poster.pdf"
            if page.viewport_size["width"] <= 520:
                # The selector sits above the links on phones. Include padding in both tap targets.
                selector = page.locator("#edition").bounding_box()
                for link in page.locator("header nav a").all():
                    assert selector["y"] + selector["height"] <= link.bounding_box()["y"]
            assert page.locator("#report").evaluate("a=>a.href") == url + "all/paper.pdf"
            assert page.locator(".brand").evaluate("a=>a.href") == url
            assert page.locator('a[href="progress.html"]').evaluate("a=>a.href") == url + "all/progress.html"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#year").select_option("custom")
            page.locator("#dateFrom").fill("2020-02-29")
            page.locator("#dateTo").fill("2020-02-29")
            expect(page.locator("#count")).to_have_text("1 visible")
            page.locator("#edition").select_option(label="Over 100 likes")
            page.wait_for_url(url + "over-100/")
            expect(page.locator("#edition")).to_have_value("100")
            expect(page.locator("#likes")).to_have_value("101")
            assert page.locator("#csvDownload").evaluate("a=>a.href") == url + "papers.csv"
            assert page.get_by_role("link", name="Research paper").evaluate("a=>a.href") == url + "over-100/paper.pdf"
            assert page.locator(".brand").evaluate("a=>a.href") == url
            page.locator("#paperTab").click()
            page.locator("#sideBody .row").first.click()
            assert page.url.startswith(url + "over-100/#paper=")
            page.reload()
            expect(page.locator("#sideBody h2")).to_be_visible()
            page.locator("#edition").select_option("all")
            page.wait_for_url(url)
            expect(page.locator("#treePanel")).to_be_visible()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _rim(page):
    """Locate a fixture paper from its known angle without reading application hover state."""
    plot = page.locator("#canvas")
    plot.scroll_into_view_if_needed()
    box = plot.bounding_box()
    radius = (min(box["width"], box["height"]) - 45) / 2

    def point(row):
        angle = row * 2 * np.pi / 48
        return (round(box["width"] / 2 + np.cos(angle) * radius),
                round(box["height"] / 2 - np.sin(angle) * radius))

    def move(row):
        x, y = point(row)
        page.mouse.move(box["x"] + x, box["y"] + y)

    return point, move


@pytest.mark.parametrize("viewer,spatial", [(False, False), (True, False), (False, True)],
                         indirect=["viewer"], ids=["webgl", "canvas-touch", "3d"])
def test_zoom_with_other_clusters_lets_readers_pan_and_open_neighbors(hierarchy_url, viewer, spatial):
    """A real background marker must receive clicks while lists stay scoped to the branch."""
    page = viewer
    _show(page, hierarchy_url)
    touch = page.viewport_size["width"] < 400
    canvas, labels = page.locator("#canvas"), page.locator("#mapLabels")
    toggle = page.get_by_role("checkbox", name="Show other clusters")
    expect(toggle).to_be_checked()
    if spatial:
        page.locator("#mode3").click()
        expect(canvas).to_have_attribute("data-view", "3d")

    def activate(button):
        button.tap() if touch else button.click()

    def label(node):
        return labels.locator(f'button[data-node="{node}"]')

    activate(label(93))
    expect(page.locator("#count")).to_have_text("32 in cluster · 48 visible")
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    page.wait_for_function("Number(document.querySelector('#canvas').dataset.zoom) > 1")
    zoom = canvas.get_attribute("data-zoom")
    expect(page.locator("#treeList .on-map")).to_have_count(3)
    # The checkbox changes the map layer without changing the camera or history.
    toggle.press("Space")
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(label(92)).to_have_count(0)
    expect(canvas).to_have_attribute("data-zoom", zoom)
    activate(toggle)
    expect(canvas).to_have_attribute("data-zoom", zoom)
    canvas.press("Home")
    expect(canvas).to_have_attribute("data-zoom", "1")
    for node in (90, 91, 92):
        expect(label(node)).to_be_visible()
    activate(page.locator("#topicTab"))
    expect(page.locator("#side .topic-row")).to_have_count(2)
    activate(label(92))
    expect(page.locator("#count")).to_have_text("16 in cluster · 48 visible")
    activate(page.locator("#paperTab"))
    expect(page.locator("#side .paper-row")).to_have_count(16)
    rows = page.locator("#side .paper-row").evaluate_all("els=>els.map(e=>Number(e.dataset.row))")
    assert sorted(rows) == list(range(32, 48))
    activate(page.locator("#branchBack"))
    expect(page.locator("#count")).to_have_text("32 in cluster · 48 visible")
    expect(canvas).to_have_attribute("data-zoom", "1")
    page.locator("#showNames").uncheck()
    # Paper 34 belongs to the other component. Pan 45 CSS pixels and pick it there.
    # Pan away from the bottom-left zoom buttons on a narrow phone.
    canvas.press("Shift+ArrowLeft" if spatial else "ArrowLeft")
    page.mouse.move(1, 1)
    point, _ = _rim(page)
    x, y = point(34)
    target = {"x": x + 45, "y": y}
    assert canvas.evaluate("""(el,p)=>{
        const r=el.getBoundingClientRect();
        return document.elementFromPoint(r.left+p.x,r.top+p.y)===el;
    }""", target)

    def contrast():
        image = Image.open(BytesIO(page.locator("#plot").screenshot())).convert("RGB")
        return np.linalg.norm(np.array(image.getpixel((target["x"], target["y"]))) - image.getpixel((4, 4)))

    visible = contrast()
    assert visible > 40
    canvas.hover(position=target)
    expect(page.locator("#tip .tip-title")).to_have_text("Quantum inference record 34")
    expect(page.locator("#tip .tip-topic")).to_have_text("Group 92")
    assert contrast() > visible
    page.mouse.move(1, 1)
    toggle.uncheck()
    assert contrast() < 5
    toggle.check()
    canvas.tap(position=target) if touch else canvas.click(position=target)
    expect(page.locator("#side h2")).to_have_attribute("data-row", "34")
    expect(page.locator("#clearBranch")).to_contain_text("Group 93")
    toggle.uncheck()
    expect(page.locator("#side h2")).to_have_count(0)
    expect(page.locator("#count")).to_have_text("32 visible")
    toggle.check()
    activate(page.locator("#clearBranch"))
    _expect_returned_row(page, 93)
    expect(page.locator("#mapLabels button")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_topic_zoom_preserves_examples_and_returns_to_the_previous_cut(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#topicTab").click()
    page.locator('.topic-row[data-node="85"]').click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    expect(page.locator("#side h2")).to_have_attribute("data-node", "85")
    expect(page.locator("#side .paper-row")).to_have_count(2)
    page.wait_for_function("Number(document.querySelector('#canvas').dataset.zoom)>1.5")
    zoom = page.locator("#canvas").get_attribute("data-zoom")
    page.get_by_role("button", name="Explore children").click()
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#side .topic-row")).to_have_count(2)
    page.locator("#branchBack").click()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#canvas")).to_have_attribute("data-zoom", zoom)
    expect(page.locator("#side h2")).to_have_attribute("data-node", "85")
    page.locator("#branchBack").click()
    _expect_returned_row(page, 85)
    expect(page.locator("#canvas")).to_have_attribute("data-zoom", "1")


def test_zoom_with_other_clusters_frames_members_and_respects_filters(hierarchy_url, viewer):
    """The other 40 papers must not influence the camera or the branch's lists."""
    page = viewer
    _show(page, hierarchy_url)
    canvas = page.locator("#canvas")
    toggle = page.get_by_role("checkbox", name="Show other clusters")
    page.locator("#preset").select_option("6")
    page.locator("#treeSearch").fill("Shared")
    entry = page.locator('#treeList li[data-node="85"] > .tree-row .tree-link')
    entry.click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    page.wait_for_function("Number(document.querySelector('#canvas').dataset.zoom)>1.5")
    zoom = canvas.get_attribute("data-zoom")
    page.locator("#branchBack").click()
    expect(canvas).to_have_attribute("data-zoom", "1")
    toggle.uncheck()
    entry.click()
    expect(page.locator("#count")).to_have_text("8 visible")
    expect(canvas).to_have_attribute("data-zoom", zoom)
    toggle.check()
    page.locator("#subject").select_option("cs.AI")
    page.locator("#likes").fill("1600")
    expect(page.locator("#count")).to_have_text("1 in cluster · 3 visible")
    page.locator("#paperTab").click()
    expect(page.locator("#side .paper-row")).to_have_attribute("data-row", "9")
    page.locator("#likes").fill("9000")
    expect(page.locator("#count")).to_have_text("0 in cluster · 0 visible")
    page.locator("#subject").select_option("")
    expect(page.locator("#count")).to_have_text("0 in cluster · 1 visible")
    expect(page.locator("#side .paper-row")).to_have_count(0)
    page.locator("#clearBranch").click()
    expect(page.locator("#count")).to_have_text("1 visible")
    expect(page.locator("#clearHighlight")).to_be_hidden()
    # With no selected paper to frame, return to the saved overview camera.
    expect(canvas).to_have_attribute("data-zoom", "1")


def _tree_row(page, node):
    return page.locator(f'#treeList li[data-node="{node}"] > .tree-row')


@pytest.mark.parametrize("viewer,spatial", [(False, False), (True, False), (False, True)],
                         indirect=["viewer"], ids=["webgl", "canvas", "3d"])
def test_tree_preview_paints_exact_descendants_without_changing_the_cut(hierarchy_url, viewer, spatial):
    """Compare rendered markers with known siblings, both finer and coarser than the map."""
    page = viewer
    # Keep both the tree and the fallback canvas in view during screenshot measurements.
    if page.viewport_size["width"] < 400:
        page.set_viewport_size({"width": 390, "height": 2050})
    _show(page, hierarchy_url)
    if spatial:
        page.locator("#mode3").click()
        expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
    page.locator("#showNames").uncheck()
    point, _ = _rim(page)
    plot = page.locator("#plot")
    requests = []
    page.on("request", lambda r: requests.append(r.url))

    def marked():
        image = Image.open(BytesIO(plot.screenshot())).convert("RGB")
        background = np.array(image.getpixel((4, 4)))
        # Five large, well separated markers from four different automatic groups.
        return {i for i in (4, 9, 14, 19, 34) if np.linalg.norm(background - image.getpixel(point(i))) > 90}

    def preview(node, part=".tree-name"):
        row = _tree_row(page, node)
        row.locator(part).hover()
        expect(row).to_have_class(re.compile("point-hover"))
        expect(page.locator("#tip")).to_be_hidden()

    baseline = marked()
    assert baseline == {4, 9, 14, 19, 34}
    preview(90, ".tree-likes")
    assert marked() == {4, 9, 14}
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.mouse.move(1, 1)
    expect(page.locator("#treeList .point-hover")).to_have_count(0)
    assert marked() == baseline
    _tree_row(page, 90).locator(".tree-toggle").click()
    preview(84)
    assert marked() == {4}
    preview(85)
    assert marked() == {9, 14}
    assert not any(url.endswith(("lower.gz", "keywords.gz")) for url in requests)
    page.keyboard.press("Escape")
    assert marked() == baseline
    page.locator("#preset").select_option("6")
    preview(93, ".tree-toggle")
    assert marked() == {4, 9, 14, 19}
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    # Loading the detailed tree must refine the index without disturbing the current cut.
    _tree_row(page, 84).locator(".tree-toggle").click()
    preview(73)
    assert marked() == {4}
    preview(72)
    assert marked() == set()
    page.mouse.move(1, 1)
    assert marked() == baseline
    expect(page.locator("#canvas")).to_have_attribute("data-zoom", "1")
    expect(page.locator("#count")).to_have_text("48 visible")


def test_tree_preview_search_keyboard_and_retained_membership(hierarchy_url, viewer):
    """Names can repeat. Link by node, restore saved highlights, and leave clicks intact."""
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    search = page.locator("#treeSearch")
    search.fill("Shared")
    label = page.locator("#mapLabels button.point-hover")
    for node in (84, 85):
        _tree_row(page, node).locator("mark").hover()
        expect(label).to_have_attribute("data-node", str(node))
    page.mouse.move(1, 1)
    expect(label).to_have_count(0)
    search.press("ArrowDown")
    first = page.locator("#treeList li").first.get_attribute("data-node")
    expect(label).to_have_attribute("data-node", first)
    page.keyboard.press("ArrowDown")
    second = page.locator("#treeList li").nth(1).get_attribute("data-node")
    assert first != second
    expect(label).to_have_attribute("data-node", second)
    page.keyboard.press("Enter")
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    expect(page.locator("#treeList [aria-current]")).to_be_focused()
    # Programmatic focus on the newly opened branch must leave both child colors visible.
    expect(page.locator("#mapLabels button.in-branch").first).to_be_visible()
    expect(page.locator("#treeList .point-hover")).to_have_count(0)
    page.locator("#clearBranch").click()
    _expect_returned_row(page, int(second))
    page.locator("#canvas").press("Home")
    saved = page.locator("#mapLabels .retained")
    expect(saved).to_have_attribute("data-node", second)
    _tree_row(page, first).locator(".tree-name").hover()
    expect(label).to_have_attribute("data-node", first)
    page.mouse.move(1, 1)
    expect(label).to_have_count(0)
    expect(saved).to_have_attribute("data-node", second)
    _expect_returned_row(page, int(second))


def test_tree_preview_honors_isolation_filters_and_dismissal(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    badge = page.locator("#treePreview")
    _tree_row(page, 90).locator(".tree-toggle").hover()
    expect(badge).to_have_text("Group 90")
    expect(badge).to_be_visible()
    page.keyboard.press("Escape")
    expect(badge).to_be_hidden()
    _tree_row(page, 93).locator(".tree-link").click()
    expect(page.locator("#count")).to_have_text("32 in cluster · 48 visible")
    page.locator("#canvas").press("Home")
    _tree_row(page, 92).locator(".tree-name").hover()
    expect(page.locator("#mapLabels .point-hover")).to_have_attribute("data-node", "92")
    page.locator("#showOthers").uncheck()
    expect(page.locator("#count")).to_have_text("32 visible")
    _tree_row(page, 92).locator(".tree-name").hover()
    page.evaluate("() => new Promise(requestAnimationFrame)")
    expect(page.locator("#treeList .point-hover")).to_have_count(0)
    expect(badge).to_be_hidden()
    page.locator("#showOthers").check()
    page.locator("#likes").fill("10000")
    expect(page.locator("#count")).to_have_text("0 in cluster · 1 visible")
    expect(_tree_row(page, 93).locator(".tree-link")).to_be_disabled()
    _tree_row(page, 93).locator(".tree-toggle").hover()
    page.evaluate("() => new Promise(requestAnimationFrame)")
    expect(page.locator("#treeList .point-hover")).to_have_count(0)
    _tree_row(page, 92).locator(".tree-name").hover()
    expect(badge).to_have_text("Group 92")
    expect(badge).to_be_visible()
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    expect(badge).to_be_hidden()
    expect(page.locator("#count")).to_have_text("0 in cluster · 1 visible")


def test_tree_preview_tracks_the_row_scrolling_under_a_stationary_pointer(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    for node in (90, 91, 84):
        _tree_row(page, node).locator(".tree-toggle").click()
    tree = page.locator("#treeList")
    tree.evaluate("el=>el.scrollTop=0")
    tree.hover(position={"x": 120, "y": 77})

    def underneath():
        return tree.evaluate("""el=>{
            const box=el.getBoundingClientRect();
            return document.elementFromPoint(box.x+120,box.y+77).closest('li').dataset.node;
        }""")

    before = underneath()
    expect(_tree_row(page, before)).to_have_class(re.compile("point-hover"))
    tree.evaluate("el=>el.scrollTop=123")
    after = underneath()
    assert before != after
    expect(_tree_row(page, after)).to_have_class(re.compile("point-hover"))
    expect(page.locator("#treeList .point-hover")).to_have_count(1)
    page.mouse.move(1, 1)
    tree.evaluate("el=>el.scrollTop=0")
    expect(page.locator("#treeList .point-hover")).to_have_count(0)


def test_tree_preview_intervals_match_every_node_before_and_after_loading(hierarchy_url, viewer):
    """Derive members from merge pairs, independently of leaf order and displayed cut."""
    _show(viewer, hierarchy_url)
    actual = viewer.evaluate("""async () => {
        const {Catalog} = await import('./data.js');
        const {readHierarchy} = await import('./hierarchy-data.js');
        const api = new Catalog(new URL('web/', location.href), await (await fetch('web/catalog.json')).json());
        const tree = await readHierarchy(new URL('tree/manifest.json', location.href), api);
        function snapshot(first){
            const groups=[];
            for(let id=first;id<tree.parents.length;id++){
                const {rows,start,end}=tree.interval(id);
                groups.push([...rows.keys()].filter(i=>start<=rows[i]&&rows[i]<end));
            }
            return groups;
        }
        const initial=snapshot(84);
        await tree.ensureLower();
        return [initial,snapshot(0)];
    }""")
    groups = [[i] for i in range(48)]
    for i in range(46):
        groups.append(groups[2*i] + groups[2*i + 1])
    assert actual == [groups[84:], groups]


def test_tree_preview_rejects_a_different_tree_with_the_same_sizes(hierarchy_url, viewer):
    """A valid set of merge pairs can still assign papers to the wrong automatic group."""
    page = viewer
    manifest = httpx.get(hierarchy_url + "tree/manifest.json").json()
    lower = gzip.decompress(httpx.get(hierarchy_url + "tree/lower.gz").content)
    pairs = np.frombuffer(lower, dtype="<u4").copy()
    # Exchange two leaves from different groups while preserving sizes and order constraints.
    pairs[[0, 8]] = pairs[[8, 0]]
    manifest["lower"]["sha256"] = hashlib.sha256(pairs.tobytes()).hexdigest()
    page.route("**/tree/manifest.json", lambda route: route.fulfill(json=manifest))
    page.route("**/tree/lower.gz", lambda route: route.fulfill(body=gzip.compress(pairs.tobytes())))
    _show(page, hierarchy_url)
    page.locator("#treeSearch").fill("Shared")
    row = _tree_row(page, 84)
    row.locator(".tree-name").hover()
    expect(page.locator("#treePreview")).to_have_text("Shared name")
    row.locator(".tree-link").click()
    expect(page.locator("#treeStatus")).to_contain_text("retry")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#branchBack")).to_be_hidden()
    row.locator(".tree-likes").hover()
    expect(page.locator("#treePreview")).to_be_visible()
    expect(row).to_have_class(re.compile("point-hover"))


@pytest.mark.parametrize("viewer,spatial", [(False, False), (True, False), (False, True)],
                         indirect=["viewer"], ids=["webgl", "canvas", "3d"])
def test_point_tree_reveals_the_current_node_and_scrolls_only_the_list(hierarchy_url, viewer, spatial):
    """Adjacent topics have the same label. The pointer must follow the correct node."""
    page = viewer
    _show(page, hierarchy_url)
    if spatial:
        page.locator("#mode3").click()
        expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
    page.locator("#preset").select_option("6")
    page.locator("#showNames").uncheck()
    page.add_style_tag(content="#treeList {max-height:150px}")
    tree = page.locator("#treeList")
    expect(_tree_row(page, 84)).to_have_count(0)
    _, move = _rim(page)
    page.locator("#canvas").evaluate("el=>el.focus({preventScroll:true})")
    state = "()=>[scrollY,document.activeElement.id,document.querySelector('#canvas').dataset.zoom]"
    before = page.evaluate(state)
    for paper, node in [(4, 84), (9, 85), (34, 88), (4, 84)]:
        move(paper)
        row = _tree_row(page, node)
        expect(row).to_have_class(re.compile("point-hover"))
        expect(tree.locator(".point-hover")).to_have_count(1)
        _expect_in_tree_view(row)
        assert page.evaluate(state) == before
        if node == 84:
            assert tree.evaluate("el=>el.scrollTop") > 0
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.mouse.move(1, 1)
    expect(tree.locator(".point-hover")).to_have_count(0)
    _expect_in_tree_view(_tree_row(page, 84))


def test_point_tree_preserves_search_and_dismisses_before_clearing_it(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#showNames").uncheck()
    search = page.locator("#treeSearch")
    search.fill("Group 92")
    result = page.locator("#treeList .tree-result")
    expect(result).to_have_count(1)
    _, move = _rim(page)
    move(4)
    row = _tree_row(page, 84)
    expect(row).to_have_class(re.compile("point-hover"))
    _expect_in_tree_view(row)
    expect(row).to_contain_text("Shared name")
    expect(result).to_have_count(1)
    expect(search).to_be_focused()
    page.keyboard.press("Escape")
    expect(row).to_have_count(0)
    expect(search).to_have_value("Group 92")
    expect(result).to_have_count(1)
    page.keyboard.press("Escape")
    expect(search).to_have_value("")


def test_point_tree_scrolls_real_matches_and_restores_search_after_a_preview(hierarchy_url, viewer):
    """Keep the original ranked rows and scroll offset around a non-matching preview."""
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#showNames").uncheck()
    page.add_style_tag(content="#treeList {max-height:150px}")
    page.locator("#treeSearch").fill("Group")
    tree = page.locator("#treeList")
    result = tree.locator(".tree-result")
    expect(result).to_have_count(8)
    names = result.all_text_contents()
    _, move = _rim(page)
    # Put the end of the results page in view opposite the expected result.
    row = _tree_row(page, 88)
    start = row.evaluate("""row=>{
        const list=row.closest('#treeList');
        const top=row.getBoundingClientRect().top-list.getBoundingClientRect().top+list.scrollTop;
        list.scrollTop=top < list.scrollHeight/2 ? list.scrollHeight : 0;
        return list.scrollTop;
    }""")
    move(34)
    expect(row).to_have_class(re.compile("point-hover"))
    _expect_in_tree_view(row)
    offset = tree.evaluate("el=>el.scrollTop")
    assert offset != start
    move(4)
    expect(_tree_row(page, 84)).to_contain_text("From map")
    expect(page.locator("#treeMatches")).to_have_text("8 matches")
    page.mouse.move(1, 1)
    expect(_tree_row(page, 84)).to_have_count(0)
    assert result.all_text_contents() == names
    assert tree.evaluate("el=>el.scrollTop") == offset


def test_point_tree_single_paper_needs_no_finer_tree_download(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.locator("#showNames").uncheck()
    page.locator("#preset").select_option("48")
    _, move = _rim(page)
    move(19)
    leaf = _tree_row(page, 19)
    expect(leaf).to_have_class(re.compile("point-hover"))
    expect(leaf.locator(".tree-name")).to_have_text("Optical fields record 19")
    _expect_in_tree_view(leaf)
    page.mouse.move(1, 1)
    expect(leaf).to_have_count(0)
    assert not any(url.endswith(("lower.gz", "keywords.gz")) for url in requests)


def test_point_tree_follows_manual_cuts_and_cancels_stale_previews(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#showNames").uncheck()
    page.locator("#cutCount").fill("12")
    page.locator("#cutCount").press("Enter")
    expect(page.locator("#activeCut")).to_have_text("12 clusters")
    _, move = _rim(page)
    move(4)
    move(19)
    expect(_tree_row(page, 76)).to_have_class(re.compile("point-hover"))
    _expect_in_tree_view(_tree_row(page, 76))
    page.locator("#preset").select_option("48")
    _, move = _rim(page)
    move(4)
    leaf = _tree_row(page, 4)
    expect(leaf).to_have_class(re.compile("point-hover"))
    expect(leaf.locator(".tree-name")).to_have_text("Optical fields record 4")
    _expect_in_tree_view(leaf)
    page.keyboard.press("Escape")
    expect(page.locator("#treeList .point-hover")).to_have_count(0)


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["webgl", "canvas"])
def test_hover_lights_the_current_cluster_without_navigating(hierarchy_url, viewer):
    """Compare actual pixels of a second member and an outsider before and after a hover."""
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#showNames").uncheck()
    point, move = _rim(page)
    tip = page.locator("#tip")
    plot = page.locator("#plot")

    def contrast(row):
        pixels = Image.open(BytesIO(plot.screenshot())).convert("RGB")
        # The large fixture markers have opaque centers in both renderers.
        center = np.array(pixels.getpixel(point(row)))
        return np.linalg.norm(center - pixels.getpixel((4, 4)))

    same, other = contrast(4), contrast(34)
    assert min(same, other) > 80
    move(19)
    expect(tip.locator(".tip-topic")).to_have_text("Group 93")
    expect(tip.locator(".tip-title")).to_have_text("Optical fields record 19")
    expect(tip).to_contain_text("1,600 likes")
    expect(page.locator("#treeList .tree-row.point-hover .tree-name")).to_have_text("Group 93")
    assert contrast(4) > .85 * same
    assert contrast(34) < .35 * other
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    expect(page.locator(".point-hover")).to_have_count(0)
    assert abs(contrast(34) - other) < 3
    move(34)
    expect(tip.locator(".tip-topic")).to_have_text("Group 92")
    expect(tip.locator(".tip-title")).to_have_text("Quantum inference record 34")
    page.mouse.move(1, 1)
    expect(tip).to_be_hidden()
    assert abs(contrast(4) - same) < 3


def test_hover_uses_ids_and_keeps_paper_and_cluster_clicks(hierarchy_url, viewer):
    """Rows 4 and 12 belong to different clusters with the same display name."""
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#topicTab").click()
    names = page.locator("#mapLabels")
    expect(names.locator("button", has_text="Shared name")).to_have_count(2)
    tip = page.locator("#tip")
    _, move = _rim(page)
    for row, node_id in ((3, 84), (11, 85)):
        move(row)
        expect(tip.locator(".tip-title")).to_have_text(f"Optical fields record {row}")
        expect(tip.locator(".tip-topic")).to_have_text("Shared name")
        for selector in ("#mapLabels button", "#side .topic-row"):
            expect(page.locator(selector + ".point-hover")).to_have_attribute("data-node", str(node_id))
    page.mouse.down()
    page.mouse.up()
    expect(page.locator("#side h2")).to_have_text("Optical fields record 11")
    expect(tip).to_be_hidden()
    names.locator('[data-node="85"]').click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    expect(tip).to_be_hidden()
    page.locator("#branchBack").click()
    expect(page.locator("#side h2")).to_have_text("Optical fields record 11")
    page.locator("#treeTab").click()
    _expect_returned_row(page, 85)


def test_hover_follows_3d_keywords_singletons_and_original_topics(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#showNames").uncheck()
    page.locator("#preset").select_option("6")
    page.locator("#mode3").click()
    expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
    tip = page.locator("#tip")
    _, move = _rim(page)
    move(19)
    expect(tip.locator(".tip-topic")).to_have_text("Group 86")
    expect(tip.locator(".tip-title")).to_have_text("Optical fields record 19")
    page.mouse.wheel(0, -180)
    expect(tip).to_be_hidden()
    page.locator("#mode2").click()
    page.locator("#cutCount").fill("12")
    page.locator("#cutCount").press("Enter")
    expect(page.locator("#activeCut")).to_have_text("12 clusters")
    _, move = _rim(page)
    move(19)
    expect(tip.locator(".tip-topic")).to_have_text("Words 76")
    page.locator("#preset").select_option("48")
    expect(tip).to_be_hidden()
    move(19)
    expect(tip.locator(".tip-topic")).to_have_text("Individual paper")
    expect(tip.locator(".tip-title")).to_have_text("Optical fields record 19")
    page.locator("#topicMode").select_option("original")
    move(19)
    expect(tip.locator(".tip-topic")).to_have_text("Optical fields")
    move(44)
    expect(tip.locator(".tip-topic")).to_contain_text("Unassigned")
    expect(tip.locator(".tip-title")).to_have_text("Quantum inference record 44")
    expect(page.locator("#mapLabels .point-hover")).to_have_count(0)
    page.locator("#likes").fill("10001")
    expect(page.locator("#count")).to_have_text("0 visible")
    expect(tip).to_be_hidden()


@pytest.mark.parametrize("hierarchy_url", [1], indirect=True, scope="module")
def test_hover_discards_late_titles_and_respects_existing_selection(hierarchy_url, viewer):
    """Deliver title metadata out of order without changing any paper or cluster data."""
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#showNames").uncheck()
    page.locator("#paperTab").click()
    expect(page.locator(".paper-row").first).to_be_visible()
    result = page.locator('.paper-row[data-row="19"]')
    background = result.evaluate("row => getComputedStyle(row).backgroundColor")
    _, move = _rim(page)
    move(19)
    expect(page.locator(".paper-row.point-hover strong")).to_have_text("Optical fields record 19")
    expect(result).not_to_have_css("background-color", background)
    page.mouse.down()
    page.mouse.up()
    expect(page.locator("#side h2")).to_have_text("Optical fields record 19")
    # Give a hollow dot its own metadata shard so the browser can hold just that request.
    pending = []
    path = "**/web/light/0/5.json.gz"
    page.route(path, lambda route: pending.append(route))
    with page.expect_request(path, timeout=8000):
        move(5)
    expect(page.locator("#tip .tip-topic")).to_have_text("Group 93")
    expect(page.locator("#tip .tip-title")).to_have_text("Loading paper title…")
    move(34)
    expect(page.locator("#tip .tip-title")).to_have_text("Quantum inference record 34")
    with page.expect_request_finished(lambda r: "/web/light/0/5.json.gz" in r.url):
        pending.pop().continue_()
    page.evaluate("() => new Promise(requestAnimationFrame)")
    expect(page.locator("#tip .tip-title")).to_have_text("Quantum inference record 34")
    expect(page.locator("#tip .tip-topic")).to_have_text("Group 92")
    expect(page.locator("#side h2")).to_have_text("Optical fields record 19")
    page.mouse.move(1, 1)
    expect(page.locator("#tip")).to_be_hidden()
    expect(page.locator("#side h2")).to_have_text("Optical fields record 19")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_cluster_tree_browsing_and_map_share_the_same_nodes(hierarchy_url, viewer):
    """Use a forest so an incorrect last-merge-only root fails the opening check."""
    page = viewer
    requested = []
    page.on("request", lambda r: requested.append(r.url.split("/")[-1]))
    _show(page, hierarchy_url, isolated=True)
    tree = page.locator("#treePanel")
    expect(page.locator("#treeTab")).to_have_attribute("aria-pressed", "true")
    expect(tree).to_be_visible()
    expect(tree.locator("#treeList > li")).to_have_count(2)
    expect(tree.locator(".tree-name")).to_have_count(6)

    def row(node):
        return tree.locator(f'li[data-node="{node}"] > .tree-row')

    def activate(button):
        if page.viewport_size["width"] < 400:
            button.tap()
        else:
            button.click()

    expect(row(93).locator(".tree-count")).to_have_text("32")
    expect(row(92).locator(".tree-count")).to_have_text("16")
    expect(row(90).locator(".tree-toggle")).to_have_attribute("aria-expanded", "false")
    activate(row(90).locator(".tree-toggle"))
    expect(row(84).locator(".tree-name")).to_have_text("Shared name")
    expect(row(85).locator(".tree-name")).to_have_text("Shared name")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#branchBack")).to_be_hidden()
    assert "lower.gz" not in requested and "keywords.gz" not in requested
    # A click on a map label reveals the corresponding branch in the open tree.
    activate(page.locator('#mapLabels button[data-node="93"]'))
    expect(row(93).locator(".tree-link")).to_have_attribute("aria-current", "true")
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    expect(tree.locator(".on-map > .tree-link")).to_have_count(2)
    for node in (90, 91):
        dot = row(node).locator(".tree-dot").evaluate("el=>getComputedStyle(el).backgroundColor")
        label = page.locator(f'#mapLabels button[data-node="{node}"]')
        assert dot == label.evaluate("el=>getComputedStyle(el,'::before').backgroundColor")
    activate(row(90).locator(".tree-link"))
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(row(90).locator(".tree-link")).to_have_attribute("aria-current", "true")
    expect(page.locator("#count")).to_have_text("16 visible")
    activate(row(85).locator(".tree-link"))
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#count")).to_have_text("8 visible")
    expect(row(74).locator(".tree-name")).to_have_text("Words 74")
    expect(row(75).locator(".tree-name")).to_have_text("Words 75")
    expect(row(85).locator(".tree-link")).to_have_attribute("aria-current", "true")
    activate(page.locator("#branchBack"))
    expect(row(90).locator(".tree-link")).to_have_attribute("aria-current", "true")
    expect(tree.locator(".tree-row.retained")).to_have_count(0)
    expect(page.locator("#count")).to_have_text("16 visible")
    # Select a different component, outside the previous branch.
    activate(row(92).locator(".tree-link"))
    expect(page.locator("#activeCut")).to_have_text("4 clusters")
    expect(row(92).locator(".tree-link")).to_have_attribute("aria-current", "true")
    expect(page.locator("#count")).to_have_text("16 visible")
    page.locator("#clearBranch").click()
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(tree.locator("[aria-current]")).to_have_count(0)
    _expect_returned_row(page, 92)
    assert requested.count("lower.gz") == requested.count("keywords.gz") == 1
    assert tree.evaluate("p=>p.scrollWidth<=p.clientWidth")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_tree_orders_children_by_filtered_likes(hierarchy_url, viewer):
    """Compare direct siblings, including repeated names and a lazily loaded pair."""
    page = viewer
    _show(page, hierarchy_url)
    tree = page.locator("#treeList")

    def children(parent):
        prefix = f'li[data-node="{parent}"] > ul' if parent else ":scope"
        return tree.locator(prefix + " > li").evaluate_all("rows=>rows.map(li=>Number(li.dataset.node))")

    def toggle(node):
        return tree.locator(f'li[data-node="{node}"] > .tree-row .tree-toggle')

    assert children(None) == [92, 93]
    assert children(92) == [89, 88]
    assert children(93) == [91, 90]
    toggle(90).click()
    assert children(90) == [85, 84]
    toggle(85).click()
    expect(toggle(85)).to_have_attribute("aria-expanded", "true")
    assert children(85) == [75, 74]
    toggle(75).click()
    assert children(75) == [55, 54]
    toggle(54).click()
    assert children(54) == [13, 12]

    # Subject filtering reverses several pairs. The children of 93 tie on
    # likes, so the one with more matching papers comes first.
    page.locator("#subject").select_option("cs.AI")
    assert children(None) == [93, 92]
    assert children(92) == [88, 89]
    assert children(93) == [90, 91]
    assert children(85) == [74, 75]
    assert children(54) == [12, 13]
    page.locator("#likes").fill("1601")
    assert children(93) == [91, 90]  # No matching papers in either child.
    page.locator("#reset").click()
    assert children(92) == [89, 88]
    assert children(85) == [75, 74]
    toggle(85).press("ArrowRight")
    expect(toggle(75)).to_be_focused()
    expect(page.locator("#branchBack")).to_be_hidden()
    expect(page.locator("#activeCut")).to_have_text("2 clusters")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_tree_likes_rank_matches_and_follow_paper_filters(hierarchy_url, viewer):
    """The smaller root has more likes. A subject filter reverses the order."""
    page = viewer
    _show(page, hierarchy_url)
    tree = page.locator("#treeList")
    search = page.locator("#treeSearch")
    expect(page.locator(".tree-key")).to_contain_text("Total likes")

    def row(node):
        return tree.locator(f'li[data-node="{node}"] > .tree-row')

    def stats(node, likes, papers):
        current = row(node)
        total = current.locator(".tree-likes")
        expect(total).to_have_text(f"{likes:,}")
        expect(current.locator(".tree-papers")).to_have_text(f"{papers:,} " + ("paper" if papers == 1 else "papers"))
        expect(current.locator(".tree-link")).to_have_accessible_name(
            re.compile(rf"{likes:,} likes? {papers:,} papers?$"))
        expect(total).to_have_css("font-weight", "700")

    stats(92, 15136, 16)
    stats(93, 10273, 32)
    search.fill("Group")
    expect(tree.locator("li").first).to_have_attribute("data-node", "92")
    stats(92, 15136, 16)
    stats(93, 10273, 32)
    assert tree.evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.locator("#subject").select_option("cs.AI")
    expect(tree.locator("li").first).to_have_attribute("data-node", "93")
    stats(93, 3424, 11)
    stats(92, 1712, 5)
    page.locator("#subject").select_option("")
    search.fill("Shared")
    stats(85, 3412, 8)
    stats(84, 1724, 8)
    row(85).locator(".tree-link").click()
    # The result and the newly opened branch share a node ID. Wait for the
    # actual switch before measuring the replacement row's style.
    expect(row(85).locator(".tree-link")).to_have_attribute("aria-current", "true")
    # Loading the lower hierarchy must preserve the parent total. Search
    # across branches still includes the sibling outside the pinned cluster.
    stats(85, 3412, 8)
    stats(74, 1701, 4)
    stats(75, 1711, 4)
    search.fill("Shared")
    stats(84, 1724, 8)
    page.locator("#maxLikes").fill("1")
    stats(85, 1, 3)
    page.locator("#maxLikes").fill("0")
    stats(85, 0, 2)
    expect(row(85).locator(".tree-link")).to_be_enabled()
    page.locator("#likes").fill("1")
    stats(85, 0, 0)
    expect(row(85).locator(".tree-link")).to_be_disabled()


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_tree_search_finds_collapsed_names_and_preserves_navigation(hierarchy_url, viewer):
    """Same name and parent, distinct nodes. Finding either must not move the camera."""
    page = viewer
    requested = []
    page.on("request", lambda r: requested.append(r.url.split("/")[-1]))
    _show(page, hierarchy_url)
    search = page.get_by_role("searchbox", name="Search cluster names")
    outline = page.locator("#treeList")
    count = page.locator("#treeMatches")
    mobile = page.viewport_size["width"] < 400

    def row(node):
        return outline.locator(f'li[data-node="{node}"] > .tree-row')

    def select(button):
        button.tap() if mobile else button.click()

    expect(row(84)).to_have_count(0)
    initial = outline.locator(".tree-name").all_text_contents()
    before = page.locator("#canvas").get_attribute("data-zoom")
    search.fill("  aReD nA  ")
    expect(count).to_have_text("2 matches")
    expect(outline.locator("mark")).to_have_text(["ared na", "ared na"])
    for node in (84, 85):
        expect(row(node).locator(".tree-count")).to_have_text("8")
        expect(row(node).locator(".tree-locate")).to_contain_text("Group 90")
        expect(row(node).locator(".tree-locate")).to_contain_text(f"#{node}")
    assert outline.evaluate("el=>el.scrollWidth<=el.clientWidth")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.get_by_role("searchbox", name="Search papers")).to_be_empty()
    assert page.locator("#canvas").get_attribute("data-zoom") == before
    search.fill(".*")
    expect(count).to_have_text("No matches")
    expect(outline.locator("li")).to_have_count(0)
    search.press("Escape")
    expect(search).to_be_empty()
    assert outline.locator(".tree-name").all_text_contents() == initial
    search.fill("Shared")
    select(row(85).locator(".tree-locate"))
    expect(search).to_be_empty()
    expect(row(90).locator(".tree-toggle")).to_have_attribute("aria-expanded", "true")
    expect(row(85).locator(".tree-toggle")).to_be_focused()
    assert row(85).evaluate("row=>getComputedStyle(row).backgroundColor") != row(84).evaluate(
        "row=>getComputedStyle(row).backgroundColor")
    expect(page.locator("#branchBack")).to_be_hidden()
    assert "lower.gz" not in requested and "keywords.gz" not in requested
    search.fill("Shared")
    select(row(85).locator(".tree-link"))
    expect(row(85).locator(".tree-link")).to_have_attribute("aria-current", "true")
    expect(search).to_be_empty()
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    expect(row(74).locator(".tree-name")).to_have_text("Words 74")
    select(page.locator("#branchBack"))
    expect(search).to_have_value("Shared")
    expect(count).to_have_text("2 matches")
    _expect_returned_row(page, 85)
    select(page.get_by_role("button", name="Clear cluster search"))
    expect(row(90).locator(".tree-toggle")).to_have_attribute("aria-expanded", "true")
    expect(search).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def test_tree_search_keyboard_filters_and_fine_labels(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    search = page.locator("#treeSearch")
    count = page.locator("#treeMatches")
    outline = page.locator("#treeList")
    search.fill("group 91")
    expect(count).to_have_text("1 match")
    search.press("ArrowDown")
    expect(outline.locator(".tree-link")).to_be_focused()
    page.keyboard.press("Escape")
    expect(search).to_be_focused()
    search.fill("group 91")
    search.press("Enter")
    expect(page.locator("#count")).to_have_text("16 in cluster · 48 visible")
    expect(page.locator("#activeCut")).to_have_text("5 clusters")
    page.locator("#branchBack").click()
    search.fill("Words")
    expect(count).to_have_text("No matches")
    page.locator("#treeKeywords").check()
    # 42 lower pairs, but six already have Qwen names at the automatic boundary.
    expect(count).to_have_text("36 matches")
    expect(outline.locator(".tree-name")).to_have_count(20)
    def keyword_rows():
        return outline.locator("li").evaluate_all("""rows=>rows.map(row=>[
            Number(row.querySelector('.tree-likes').textContent.replaceAll(',','')),
            Number(row.querySelector('.tree-count').textContent),Number(row.dataset.node)
        ])""")

    first_page = keyword_rows()
    page.get_by_role("button", name="Next matches").click()
    expect(outline.locator(".tree-name")).to_have_count(16)
    all_matches = first_page + keyword_rows()
    assert all_matches == sorted(all_matches, reverse=True)
    assert {node for _, _, node in all_matches} == set(range(48, 84))
    expect(outline.locator('li[data-node="48"] .tree-name')).to_have_text("Words 48")
    last = outline.locator('li[data-node="48"] .tree-link')
    last.scroll_into_view_if_needed()
    previous = outline.evaluate("el=>el.scrollTop")
    last.click()
    expect(page.locator("#count")).to_have_text("2 in cluster · 48 visible")
    page.locator("#branchBack").click()
    expect(search).to_have_value("Words")
    expect(page.locator("#treeKeywords")).to_be_checked()
    expect(page.locator("#treeRange")).to_have_text("21–36")
    assert previous > 0 and outline.evaluate("el=>el.scrollTop") == previous
    _expect_returned_row(page, 48)
    page.get_by_role("button", name="Previous matches").click()
    expect(outline.locator('li[data-node="83"] .tree-name')).to_have_text("Words 83")
    page.locator("#subject").select_option("cs.AI")
    expect(outline.locator(".tree-name").first).not_to_have_text("Words 83")
    filtered = outline.locator(".tree-likes").all_text_contents()
    assert filtered == sorted(filtered, key=lambda x: int(x.replace(",", "")), reverse=True)
    page.locator("#subject").select_option("")
    search.fill("Words 49")
    expect(outline.locator(".tree-count")).to_have_text("2")
    expect(outline.locator(".tree-likes")).to_have_text("111")
    page.locator("#subject").select_option("cs.AI")
    expect(outline.locator(".tree-count")).to_have_text("1")
    expect(outline.locator(".tree-likes")).to_have_text("100")
    search.fill("Words 50")
    expect(outline.locator(".tree-count")).to_have_text("0")
    expect(outline.locator(".tree-likes")).to_have_text("0")
    expect(outline.locator(".tree-link")).to_be_disabled()
    page.get_by_role("button", name="Reset filters").click()
    expect(search).to_be_empty()
    expect(page.locator("#treeKeywords")).not_to_be_checked()
    expect(page.locator("#count")).to_have_text("48 visible")


def test_tree_search_ignores_late_download_and_can_retry(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    search = page.locator("#treeSearch")
    pending = []
    page.route("**/tree/lower.gz", lambda route: pending.append(route))
    search.fill("Shared")
    with page.expect_request("**/tree/lower.gz"):
        page.locator("#treeList .tree-link").first.click()
    search.fill("Group 86")
    with page.expect_request_finished(lambda r: r.url.endswith("/tree/lower.gz")):
        pending.pop().continue_()
    expect(page.locator("#treeList .tree-name")).to_have_text("Group 86")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.unroute("**/tree/lower.gz")
    _show(page, hierarchy_url)
    page.route("**/tree/lower.gz", lambda route: route.fulfill(status=503))
    search.fill("Words 81")
    # A fast error can reset the box before Playwright's check() verifies it.
    # Observe the failed request and the recovery state instead.
    with page.expect_response("**/tree/lower.gz") as failure:
        page.locator("#treeKeywords").click()
    assert failure.value.status == 503
    expect(page.locator("#treeStatus")).to_contain_text("retry")
    expect(page.locator("#treeKeywords")).not_to_be_checked()
    page.unroute("**/tree/lower.gz")
    page.locator("#treeKeywords").check()
    expect(page.locator("#treeList .tree-name")).to_have_text("Words 81")
    search.press("Enter")
    expect(page.locator("#activeCut")).to_have_text("15 clusters")
    expect(page.locator("#count")).to_have_text("4 in cluster · 48 visible")


def test_tree_disclosures_download_retry_filters_and_leaf(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    tree = page.locator("#treePanel")

    def toggle(node):
        return tree.locator(f'li[data-node="{node}"] > .tree-row .tree-toggle')

    page.locator("#subject").select_option("cs.AI")
    expect(tree.locator('li[data-node="93"] > .tree-row .tree-count')).to_have_text("11")
    toggle(90).press("Enter")
    expect(toggle(90)).to_be_focused()
    page.route("**/tree/lower.gz", lambda route: route.fulfill(status=503))
    toggle(84).press("Space")
    expect(tree.locator("#treeStatus")).to_contain_text("retry")
    expect(toggle(84)).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    page.unroute("**/tree/lower.gz")
    toggle(84).click()
    expect(toggle(72)).to_be_visible()
    toggle(72).click()
    toggle(48).click()
    leaf = tree.locator('li[data-node="0"] .tree-link')
    expect(leaf.locator(".tree-name")).to_have_text("Optical fields record 0")
    expect(leaf.locator(".tree-likes")).to_have_text("0")
    expect(tree.locator('li[data-node="1"] .tree-link')).to_be_disabled()
    expect(page.locator("#count")).to_have_text("16 visible")
    leaf.click()
    expect(page.locator("#side h2")).to_have_text("Optical fields record 0")
    page.locator("#treeTab").click()
    expect(leaf).to_be_visible()
    toggle(90).click()
    expect(leaf).to_have_count(0)
    page.locator("#topicMode").select_option("original")
    expect(page.locator("#treeTab")).to_be_hidden()
    expect(tree).to_be_hidden()
    expect(page.locator("#side")).to_be_visible()


@pytest.mark.parametrize("control", ["tree-toggle", "tree-link"])
def test_tree_does_not_reopen_a_collapsed_branch_on_late_download(hierarchy_url, viewer, control):
    page = viewer
    _show(page, hierarchy_url)
    pending = []
    page.route("**/tree/lower.gz", lambda route: pending.append(route))
    def toggle(node):
        return page.locator(f'#treeList li[data-node="{node}"] > .tree-row .tree-toggle')

    toggle(90).click()
    with page.expect_request("**/tree/lower.gz"):
        page.locator(f'#treeList li[data-node="84"] > .tree-row .{control}').click()
    expect(page.locator("#treeStatus")).to_contain_text("Loading")
    toggle(90).click()
    with page.expect_request_finished(lambda request: request.url.endswith("/tree/lower.gz")):
        pending.pop().continue_()
    expect(toggle(90)).to_have_attribute("aria-expanded", "false")
    expect(toggle(84)).to_have_count(0)
    expect(page.locator("#treeStatus")).to_be_empty()
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    # Let the shared download finish validation, then reuse it for a different split.
    toggle(90).click()
    toggle(85).click()
    expect(toggle(74)).to_be_visible()
    expect(toggle(84)).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#branchBack")).to_be_hidden()
    expect(page.locator("#count")).to_have_text("48 visible")


@pytest.mark.parametrize("clipped", [False, True], ids=["already-visible", "clipped"])
def test_tree_back_restores_expansion_and_scroll_above_the_first_preset(hierarchy_url, viewer, clipped):
    page = viewer

    def broader_than_preset(route):
        response = route.fetch()
        data = response.json()
        data["presets"] = data["presets"][-1:]
        route.fulfill(response=response, json=data)

    page.route("**/tree/manifest.json", broader_than_preset)
    _show(page, hierarchy_url)
    tree = page.locator("#treeList")
    active = page.locator("#activeCut")
    expect(active).to_have_text("6 clusters")
    expect(page.locator("#cutCount")).to_have_attribute("min", "2")
    # Expand enough rows to exercise the scroll position as well as an arbitrary cut.
    for node in (84, 72, 48, 73, 85, 74, 75, 86):
        tree.locator(f'li[data-node="{node}"] > .tree-row .tree-toggle').click()
    before = tree.locator(".tree-name").all_text_contents()
    position = tree.evaluate("""(el,clipped)=>{
        const row=el.querySelector('li[data-node="89"] > .tree-row');
        el.scrollTop+=row.getBoundingClientRect().top-el.getBoundingClientRect().top+(clipped?18:-20);
        return el.scrollTop;
    }""", clipped)
    search = page.locator("#treeSearch")
    search.fill("Shared")
    search.press("Escape")
    assert tree.locator(".tree-name").all_text_contents() == before
    assert tree.evaluate("el=>el.scrollTop") == position
    assert position > 0
    page.locator('#mapLabels button[data-node="89"]').click()
    tree.locator('li[data-node="92"] > .tree-row .tree-link').click()
    expect(active).to_have_text("4 clusters")
    page.locator("#branchBack").click()
    expect(active).to_have_text("7 clusters")
    page.locator("#branchBack").click()
    expect(active).to_have_text("6 clusters")
    expect(page.locator("#followZoom")).to_be_checked()
    assert tree.locator(".tree-name").all_text_contents() == before
    _expect_returned_row(page, 89)
    if clipped:
        assert tree.evaluate("el=>el.scrollTop") < position
    else:
        assert tree.evaluate("el=>el.scrollTop") == position
    page.locator("#treeHome").click()
    expect(tree.locator(".tree-name")).to_have_count(10)


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_return_to_all_reveals_highlighted_tree_row(hierarchy_url, viewer):
    """Even a collapsed, offscreen cluster must reappear by ID alongside its namesake."""
    page = viewer
    _show(page, hierarchy_url)
    page.add_style_tag(content="#treeList {max-height:120px}")
    tree = page.locator("#treeList")
    page.locator("#treeSearch").fill("Shared")
    tree.locator('li[data-node="85"] .tree-link').click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    page.locator("#treeHome").click()
    expect(tree.locator('li[data-node="85"]')).to_have_count(0)
    page.locator("#paperTab").click()
    clear = page.locator("#clearBranch")
    clear.scroll_into_view_if_needed()
    top = page.evaluate("window.scrollY")
    clear.tap() if page.viewport_size["width"] < 400 else clear.click()
    expect(page.locator("#count")).to_have_text("48 visible")
    _expect_returned_row(page, 85)
    expect(page.locator("#canvas")).to_be_focused()
    assert abs(page.evaluate("window.scrollY") - top) <= 1
    assert tree.evaluate("el=>el.scrollTop") > 0
    expect(tree.locator('li[data-node="90"] > .tree-row .tree-toggle')).to_have_attribute("aria-expanded", "true")
    expect(tree.locator(".tree-name", has_text="Shared name")).to_have_count(2)
    assert tree.locator(".retained").evaluate("r=>getComputedStyle(r).backgroundColor") != tree.locator(
        'li[data-node="84"] > .tree-row').evaluate("r=>getComputedStyle(r).backgroundColor")
    # A user can scroll elsewhere. Repainting at a different cut must not pull them back.
    tree.evaluate("el=>el.scrollTop=0")
    page.locator("#preset").select_option("2")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    assert tree.evaluate("el=>el.scrollTop") == 0
    expect(tree.locator(".tree-row.retained")).to_have_count(1)
    page.locator("#clearHighlight").click()
    expect(tree.locator(".tree-row.retained")).to_have_count(0)
    expect(page.locator("#mapLabels .retained")).to_have_count(0)


def test_back_reveals_cluster_outside_previous_tree_search(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#treeSearch").fill("Group 92")
    page.locator('#mapLabels button[data-node="85"]').click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    page.locator("#branchBack").click()
    _expect_returned_row(page, 85)
    expect(page.locator("#treeSearch")).to_be_empty()
    expect(page.locator("#treeList .tree-result")).to_have_count(0)


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_click_cluster_name_opens_exact_children_and_back_restores_view(hierarchy_url, viewer):
    """Drill by node, even when two labels have the same text, and return level by level."""
    page = viewer
    _show(page, hierarchy_url, isolated=True)
    page.locator("#paperTab").click()
    labels = page.locator("#mapLabels")
    back = page.locator("#branchBack")
    canvas = page.locator("#canvas")

    def open_label(node):
        label = labels.locator(f'button[data-node="{node}"]')
        expect(label).to_be_visible()
        if page.viewport_size["width"] < 400:
            label.tap()
        else:
            label.click()

    def snapshot():
        # Center the entire plot. A fractional pixel at the viewport edge can clip
        # the last row of the screenshot even when the canvas pixels are identical.
        expect(labels.locator("button")).to_have_count(2)
        canvas.evaluate("el=>el.scrollIntoView({block:'center'})")
        page.mouse.move(1, 1)
        return canvas.screenshot()

    before = snapshot()
    expect(page.locator("#labelHint")).to_contain_text("subclusters")
    open_label(93)
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    expect(page.locator("#followZoom")).not_to_be_checked()
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(page.locator("#clearBranch")).to_contain_text("Group 93")
    expect(page.locator("#topicTab")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#side .topic-row")).to_have_count(2)
    expect(page.locator("#side h2")).to_have_text("Group 93")
    expect(labels.locator("button")).to_have_count(2)
    assert set(labels.locator("button").all_text_contents()) == {"Group 90", "Group 91"}
    page.wait_for_function("Number(document.querySelector('#canvas').dataset.zoom) > 1")
    colors = page.locator("#side .topic-swatch").evaluate_all("els=>els.map(e=>e.style.backgroundColor)")
    assert len(set(colors)) == 2
    assert set(colors) == set(labels.locator("button").evaluate_all(
        "els=>els.map(e=>getComputedStyle(e,'::before').backgroundColor)"))
    middle = snapshot()
    open_label(90)
    expect(page.locator("#count")).to_have_text("16 visible")
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(labels.locator("button")).to_have_text(["Shared name", "Shared name"])
    open_label(85)
    expect(page.locator("#count")).to_have_text("8 visible")
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#side .topic-row")).to_have_count(2)
    assert set(page.locator("#side .topic-name").all_text_contents()) == {"Words 74", "Words 75"}
    back.click()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#count")).to_have_text("16 visible")
    back.click()
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    assert snapshot() == middle
    back.click()
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(back).to_be_hidden()
    expect(canvas).to_have_attribute("data-zoom", "1")
    # The final Back restores the camera with the branch still highlighted.
    # Dismissing just the highlight must recover the original pixels.
    expect(labels.locator(".retained")).to_have_attribute("data-node", "93")
    _expect_returned_row(page, 93)
    page.locator("#clearHighlight").click()
    assert snapshot() == before
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_clear_branch_centers_the_innermost_filtered_cluster(hierarchy_url, viewer):
    """The center should pick the last branch's member, even after panning away."""
    page = viewer
    _show(page, hierarchy_url)
    canvas = page.locator("#canvas")
    touch = page.viewport_size["width"] < 400
    for node in (93, 90, 85):
        label = page.locator(f'#mapLabels button[data-node="{node}"]')
        label.tap() if touch else label.click()
    # This split fetches the lower tree. Filtering while it loads intentionally
    # cancels the visit, so wait for node 85 to become the active branch.
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    # Nodes 84 and 85 have identical names. Only row 9 matches both filters in 85.
    page.locator("#subject").select_option("cs.AI")
    page.locator("#likes").fill("1600")
    expect(page.locator("#count")).to_have_text("1 in cluster · 3 visible")
    before = float(canvas.get_attribute("data-zoom"))
    canvas.press("+")
    page.wait_for_function("old => Number(document.querySelector('#canvas').dataset.zoom) > old", arg=before)
    canvas.press("ArrowRight")
    canvas.press("ArrowUp")
    zoom = canvas.get_attribute("data-zoom")
    clear = page.locator("#clearBranch")
    clear.tap() if touch else clear.click()
    # Rows 9, 24 and 39 match across the whole catalog.
    expect(page.locator("#count")).to_have_text("3 visible")
    expect(clear).to_be_hidden()
    expect(page.locator("#branchBack")).to_be_hidden()
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(canvas).to_have_attribute("data-zoom", zoom)
    retained = page.locator("#mapLabels button.retained")
    expect(retained).to_have_text("Shared name")
    expect(retained).to_have_attribute("data-node", "85")
    expect(retained).to_have_attribute("data-row", "9")
    canvas.tap() if touch else canvas.click()
    expect(page.locator("#side h2")).to_have_attribute("data-row", "9", timeout=3500)


@pytest.mark.parametrize("projection", ["pca", "3d"])
def test_clear_branch_centers_projected_members_at_the_current_scale(hierarchy_url, viewer, projection):
    """Pick two distinct points from the known circle, independent of any camera state hooks."""
    page = viewer
    _show(page, hierarchy_url, isolated=True)
    canvas = page.locator("#canvas")
    page.locator("#showNames").uncheck()
    page.locator("#preset").select_option("6")
    page.locator("#topicTab").click()
    page.locator('.topic-row[data-node="85"]').click()
    expect(page.locator("#count")).to_have_text("8 visible")
    expect(page.locator("#branchBack")).to_be_hidden()
    angles = np.arange(8, 16)*2*np.pi/48
    if projection == "3d":
        page.locator("#mode3").click()
        expect(canvas).to_have_attribute("data-view", "3d")
        for _ in range(3):
            canvas.press("ArrowRight")
        # The fixture has z = 0. A 45-degree yaw foreshortens only the x axis.
        xy = np.column_stack((np.cos(angles)*np.cos(np.pi/4), np.sin(angles)))
    else:
        page.locator("#projection").select_option("pca")
        expect(page.locator("#layoutScore")).to_contain_text("10.00%")
        xy = np.column_stack((np.sin(angles), np.cos(angles)))
    # Fit all eight explicitly, then pan away. The scale must survive clearing.
    canvas.press("Home")
    canvas.press("Shift+ArrowLeft")
    # In 3D the first fit can already exceed 1 before the rotated Home fit is painted.
    page.evaluate("() => new Promise(requestAnimationFrame)")
    zoom = canvas.get_attribute("data-zoom")
    if projection == "3d":
        page.locator("#clearBranch").press("Enter")
    else:
        page.locator("#topicToggle").click()
        page.get_by_role("option", name="All topics").click()
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#clearBranch")).to_be_hidden()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(canvas).to_have_attribute("data-zoom", zoom)
    expect(page.locator("#clearHighlight")).to_contain_text("Shared name")
    expect(page.locator("#mapLabels button")).to_have_count(0)
    _expect_returned_row(page, 85)
    size = canvas.bounding_box()
    center = (xy.min(axis=0)+xy.max(axis=0))/2
    radius = (min(size["width"], size["height"])-45)*float(zoom)/2
    for row in (9, 14):
        x, y = (xy[row-8]-center)*radius
        canvas.click(position={"x": size["width"]/2+x, "y": size["height"]/2-y})
        expect(page.locator("#side h2")).to_have_attribute("data-row", str(row), timeout=3500)
    page.locator("#showNames").check()
    expect(page.locator("#mapLabels button.retained")).to_have_attribute("data-node", "85")


def test_clear_branch_with_no_matching_papers_and_reset(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url, isolated=True)
    canvas = page.locator("#canvas")
    for control in ("clearBranch", "reset"):
        page.locator('#mapLabels button[data-node="93"]').click()
        expect(page.locator("#count")).to_have_text("32 visible")
        if control == "clearBranch":
            page.locator("#likes").fill("9000")
            expect(page.locator("#count")).to_have_text("0 visible")
        page.locator("#"+control).click()
        expect(page.locator("#count")).to_have_text("1 visible" if control == "clearBranch" else "48 visible")
        expect(canvas).to_have_attribute("data-zoom", "1")
        expect(page.locator("#branchBack")).to_be_hidden()
        expect(page.locator("#clearHighlight")).to_be_hidden()
        if control == "clearBranch":
            page.locator("#likes").fill("")
    _rim(page)[1](34)
    expect(page.locator("#tip .tip-title")).to_have_text("Quantum inference record 34")


def test_label_gestures_filters_keyboard_3d_and_original(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#topicTab").click()
    names = page.locator("#mapLabels")
    label = names.locator('[data-node="93"]')
    expect(label).to_be_visible()
    label.hover()
    page.mouse.down()
    box = label.bounding_box()
    page.mouse.move(box["x"]+box["width"]/2+40, box["y"]+10, steps=4)
    page.mouse.up()
    expect(page.locator("#branchBack")).to_be_hidden()
    expect(page.locator("#count")).to_have_text("48 visible")
    page.locator("#fit").click()
    page.locator("#mode3").click()
    expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
    page.locator("#canvas").press("ArrowRight")
    page.locator("#subject").select_option("cs.AI")
    expect(page.locator("#count")).to_have_text("16 visible")
    label.press("Enter")
    expect(page.locator("#count")).to_have_text("11 in cluster · 16 visible")
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    expect(page.locator("#side .topic-row")).to_have_count(2)
    expect(page.locator("#subject")).to_have_value("cs.AI")
    page.locator("#branchBack").click()
    expect(page.locator("#count")).to_have_text("16 visible")
    expect(page.locator("#followZoom")).to_be_checked()
    page.locator("#reset").click()
    page.locator("#mode2").click()
    page.locator("#topicMode").select_option("original")
    expect(page.locator("#showOthers")).to_be_hidden()
    expect(page.locator("#labelHint")).to_have_text("Select a name to zoom in.")
    names.get_by_role("button", name="Optical fields", exact=True).click()
    expect(page.locator("#count")).to_have_text("20 visible")
    expect(page.locator("#side h2")).to_have_text("Optical fields")
    page.locator("#branchBack").click()
    expect(page.locator("#count")).to_have_text("48 visible")


def test_open_label_waits_for_lower_tree_and_handles_paper_children(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url, isolated=True)
    page.locator("#paperTab").click()
    names = page.locator("#mapLabels")
    page.locator("#preset").select_option("6")
    page.route("**/tree/lower.gz", lambda route: route.fulfill(status=503))
    names.locator('[data-node="84"]').click()
    expect(page.locator("#retryCut")).to_be_visible()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.unroute("**/tree/lower.gz")
    page.locator("#retryCut").click()
    expect(page.locator("#activeCut")).to_have_text("12 clusters")
    expect(page.locator("#count")).to_have_text("8 visible")
    names.locator('[data-node="72"]').click()
    expect(page.locator("#count")).to_have_text("4 visible")
    expect(names.locator("button")).to_have_count(2)
    names.locator('[data-node="48"]').click()
    expect(page.locator("#count")).to_have_text("2 visible")
    expect(page.locator("#side .paper-row")).to_have_count(2)
    expect(names.locator("button")).to_have_count(0)
    expect(page.locator("#labelHint")).to_be_hidden()
    page.locator("#clearBranch").click()
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#followZoom")).not_to_be_checked()
    expect(page.locator("#branchBack")).to_be_hidden()
    # A previous branch can be finer than the current cut and have a keyword name.
    retained = names.locator("button.retained")
    expect(retained).to_have_text("Words 48")
    retained.press("Enter")
    expect(page.locator("#count")).to_have_text("2 visible")
    expect(page.locator("#clearHighlight")).to_be_hidden()


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["webgl", "canvas-phone"])
def test_retained_cluster_survives_hover_and_a_coarser_cut(hierarchy_url, viewer):
    """Only papers 8–15 belong to node 85, even when 0–31 share one color at cut 2."""
    page = viewer
    _show(page, hierarchy_url)
    touch = page.viewport_size["width"] < 400
    canvas, plot = page.locator("#canvas"), page.locator("#plot")
    labels = page.locator("#mapLabels")
    retained = labels.locator("button.retained")
    clear = page.locator("#clearHighlight")

    def activate(button):
        button.tap() if touch else button.click()

    def contrast():
        # Compare actual pixels, including the fallback canvas, with labels hidden.
        image = Image.open(BytesIO(plot.screenshot())).convert("RGB")
        background = np.array(image.getpixel((4, 4)))
        return [np.linalg.norm(background - image.getpixel(point(row))) for row in (9, 14, 4, 34)]

    page.locator("#preset").select_option("6")
    activate(labels.locator('button[data-node="85"]'))
    activate(page.locator("#clearBranch"))
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(retained).to_have_text("Shared name")
    expect(retained).to_have_attribute("data-node", "85")
    expect(labels.locator('button[data-node="85"]')).to_have_count(1)
    expect(clear).to_contain_text("Shared name")
    page.locator("#preset").select_option("2")
    canvas.press("Home")
    expect(canvas).to_have_attribute("data-zoom", "1")
    expect(retained).to_have_attribute("data-node", "85")
    assert 8 <= int(retained.get_attribute("data-row")) < 16
    page.locator("#showNames").uncheck()
    point, move = _rim(page)
    expect(labels.locator("button")).to_have_count(0)
    original = contrast()
    assert min(original[:2]) > 85 and max(original[2:]) < 65
    move(34)
    expect(page.locator("#tip .tip-title")).to_have_text("Quantum inference record 34")
    assert min(contrast()[:2]) > 85
    page.mouse.move(1, 1)
    expect(page.locator("#tip")).to_be_hidden()
    assert np.allclose(contrast(), original, atol=3)
    page.locator("#showNames").check()
    # Even though the current cut only contains nodes 92 and 93, this name
    # must reopen 85. Its sibling has the same text.
    activate(retained)
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    expect(clear).to_be_hidden()
    activate(page.locator("#branchBack"))
    expect(retained).to_have_attribute("data-node", "85")
    activate(clear)
    expect(retained).to_have_count(0)
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(canvas).to_have_attribute("data-zoom", "1")
    page.locator("#showNames").uncheck()
    assert min(contrast()) > 80


def test_retained_name_prefers_dense_members_and_picks_the_foreground(hierarchy_url, viewer):
    """The center paper is isolated. The dense group overlaps a more popular outsider."""
    page = viewer
    tile = "web/points/0.bin.gz"
    data = bytearray(gzip.decompress(httpx.get(hierarchy_url + tile).content))
    xy = np.frombuffer(data, dtype="<f4").reshape(-1, 6)[:, :2]
    xy[8], xy[9] = (0, 0), (-.6, 0)
    xy[10:16] = xy[47] = (.6, 0)
    # A neighboring group's label would fall directly over the retained points.
    xy[40:47] = (.6, 0)
    page.route("**/" + tile, lambda route: route.fulfill(body=gzip.compress(data)))
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#topicTab").click()
    page.locator('.topic-row[data-node="85"]').click()
    expect(page.locator("#count")).to_have_text("8 in cluster · 48 visible")
    canvas = page.locator("#canvas")
    canvas.press("Home")
    expect(canvas).to_have_attribute("data-zoom", "1")
    size = canvas.bounding_box()
    x = size["width"]/2 + .6*(min(size["width"], size["height"])-45)/2
    # Foreground paper 14 must win over the more popular outsider, even before clearing.
    page.locator("#showNames").uncheck()
    canvas.click(position={"x": x, "y": size["height"]/2})
    expect(page.locator("#side h2")).to_have_attribute("data-row", "14")
    page.locator("#showNames").check()
    page.locator("#clearBranch").click()
    label = page.locator("#mapLabels button.retained")
    expect(label).to_have_attribute("data-node", "85")
    assert 10 <= int(label.get_attribute("data-row")) < 16
    canvas.evaluate("el=>el.scrollIntoView({block:'center'})")
    assert canvas.evaluate("""(el,x) => {
        const r=el.getBoundingClientRect();
        return [-6,0,6].every(dy=>document.elementFromPoint(r.left+x,r.top+r.height/2+dy)===el);
    }""", x)
    expect(page.locator("#colorKey")).to_contain_text("Teal")
    # At the broader cut the hover card names the parent. It must leave the
    # saved branch name readable when the full paper title comes in.
    page.locator("#preset").select_option("2")
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(label).to_be_visible()
    canvas.hover(position={"x": x, "y": size["height"]/2})
    expect(page.locator("#tip .tip-title")).to_have_text("Optical fields record 14")
    expect(page.locator("#tip .tip-topic")).to_have_text("Group 93")
    assert label.evaluate("""el => {
        const a=el.getBoundingClientRect(),b=document.querySelector('#tip').getBoundingClientRect();
        return a.right<=b.left || a.left>=b.right || a.bottom<=b.top || a.top>=b.bottom;
    }""")
    for row in (14, 47):
        if row == 47:
            page.locator("#showNames").uncheck()
            page.locator("#clearHighlight").click()
            expect(page.locator("#colorKey")).to_have_text("Color shows topic")
        canvas.click(position={"x": x, "y": size["height"]/2})
        expect(page.locator("#side h2")).to_have_attribute("data-row", str(row))


def test_retained_name_tracks_filters_and_clears_on_reset_or_mode_change(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    page.locator("#topicTab").click()
    page.locator('.topic-row[data-node="85"]').click()
    page.locator("#clearBranch").click()
    label = page.locator("#mapLabels button.retained")
    expect(label).to_have_attribute("data-node", "85")
    page.locator("#query").fill("group-034")
    expect(page.locator("#count")).to_have_text("1 visible")
    expect(label).to_have_count(0)
    page.locator("#query").fill("")
    expect(page.locator("#count")).to_have_text("48 visible")
    expect(label).to_have_attribute("data-node", "85")
    page.locator("#reset").click()
    expect(page.locator("#clearHighlight")).to_be_hidden()
    expect(label).to_have_count(0)
    # The Topics click zoomed to 85. Fit the full map to reach its sibling.
    page.locator("#fit").click()
    page.locator('#mapLabels button[data-node="84"]').click()
    page.locator("#clearBranch").click()
    expect(label).to_have_attribute("data-node", "84")
    page.locator("#topicMode").select_option("original")
    expect(page.locator("#clearHighlight")).to_be_hidden()
    expect(label).to_have_count(0)
    page.locator("#topicMode").select_option("hierarchy")
    expect(page.locator("#clearHighlight")).to_be_hidden()


def test_filter_cancels_pending_label_without_losing_the_download(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url)
    page.locator("#preset").select_option("6")
    pending = []
    page.route("**/tree/lower.gz", lambda route: pending.append(route))
    with page.expect_request("**/tree/lower.gz"):
        page.locator('#mapLabels button[data-node="84"]').click()
    page.locator("#subject").select_option("cs.AI")
    with page.expect_request_finished(lambda request: request.url.endswith("/tree/lower.gz")):
        pending.pop().continue_()
    expect(page.locator("#cutCount")).to_have_value("6")
    expect(page.locator("#count")).to_have_text("16 visible")
    expect(page.locator("#branchBack")).to_be_hidden()
    page.locator('#mapLabels button[data-node="85"]').click()
    expect(page.locator("#activeCut")).to_have_text("11 clusters")
    expect(page.locator("#count")).to_have_text("3 in cluster · 16 visible")
    assert not pending


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["webgl", "canvas-phone"])
def test_map_names_follow_visible_groups_and_receive_clicks(hierarchy_url, viewer):
    """The same on-map names must work for WebGL, canvas fallback and branch filters."""
    page = viewer
    _show(page, hierarchy_url)
    labels = page.locator("#mapLabels button")
    toggle = page.get_by_role("checkbox", name="Cluster names")
    expect(toggle).to_be_checked()
    expect(labels).to_have_count(2)
    assert set(labels.all_text_contents()) == {"Group 92", "Group 93"}
    check_labels = run_path("scripts/check_full_pages.py")["check_labels"]
    assert len(check_labels(page)) == 2
    # A real obstruction must still fail after scrolling and waiting for layout.
    blocker = page.add_style_tag(content="#mapLabels button { pointer-events: none }")
    with pytest.raises(BrowserError, match="Invalid map label"):
        check_labels(page)
    blocker.evaluate("style => style.remove()")
    toggle.uncheck()
    expect(labels).to_have_count(0)
    toggle.check()
    expect(labels).to_have_count(2)
    page.locator("#topicTab").click()
    page.locator(".topic-row", has_text="Group 93").click()
    # Topics opens the selected group at the current cut. Its neighbor keeps
    # a clickable label until the reader explicitly isolates the selection.
    expect(page.locator("#count")).to_have_text("32 in cluster · 48 visible")
    expect(page.locator("#mapLabels button.outside")).to_have_text("Group 92")
    expect(page.locator("#mapLabels button:not(.outside)")).to_have_text("Group 93")
    assert len(check_labels(page)) == 2
    page.get_by_role("checkbox", name="Show other clusters").uncheck()
    expect(labels).to_have_text(["Group 93"])
    page.get_by_role("button", name="Explore children").click()
    expect(labels).to_have_count(2)
    assert set(labels.all_text_contents()) == {"Group 90", "Group 91"}
    page.locator("#clearBranch").click()
    expect(page.locator("#mapLabels .retained")).to_have_text("Group 93")
    page.locator("#clearHighlight").click()
    page.locator("#cutCount").fill("12")
    page.locator("#cutCount").press("Enter")
    expect(labels.first).to_have_text(re.compile(r"Words 7\d|Words 8[0-3]"))
    assert all(text.startswith("Words ") for text in labels.all_text_contents())
    assert len(check_labels(page)) >= 2
    page.locator("#resolution").press("End")
    expect(labels).to_have_count(0)
    expect(toggle).to_be_disabled()
    page.locator("#topicMode").select_option("original")
    expect(labels).to_have_count(2)
    assert set(labels.all_text_contents()) == {"Optical fields", "Quantum inference"}
    page.locator("#year").select_option("custom")
    page.locator("#dateFrom").fill("2020-02-29")
    page.locator("#dateTo").fill("2020-02-29")
    expect(page.locator("#count")).to_have_text("1 visible")
    expect(labels).to_have_count(0)
    page.locator("#fit").click()
    expect(labels).to_have_count(0)
    page.locator("#reset").click()
    page.locator("#fit").click()
    page.locator("#topicMode").select_option("hierarchy")
    page.locator("#preset").select_option("6")
    page.locator("#topic").fill("Shared name")
    page.locator("#topic").press("Escape")
    expect(page.locator("#count")).to_have_text("16 visible")
    expect(labels.first).to_have_text("Shared name")
    assert all(text == "Shared name" for text in labels.all_text_contents())
    page.locator("#likes").fill("20000")
    expect(labels).to_have_count(0)
    page.locator("#reset").click()
    page.locator("#projection").select_option("shuffle")
    expect(toggle).to_be_disabled()
    expect(labels).to_have_count(0)
    page.locator("#projection").select_option("pca")
    expect(labels.first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_label_anchors_move_with_the_camera(hierarchy_url, viewer):
    """A fixed manual cut stays attached to its own points across camera changes."""
    page = viewer
    _show(page, hierarchy_url)
    canvas = page.locator("#canvas")
    labels = page.locator("#mapLabels button")
    page.locator("#preset").select_option("6")
    expect(labels.first).to_be_visible()
    page.locator("#topic").fill("Group 86")
    page.locator("#topic").press("Escape")
    expect(labels).to_have_text(["Group 86"])
    label = labels.first
    before = label.bounding_box()
    canvas.press("ArrowRight")
    page.wait_for_function("""old => document.querySelector('#mapLabels button')
                           ?.getBoundingClientRect().left < old - 30""", arg=before["x"])
    for _ in range(12):
        canvas.press("ArrowRight")
    expect(labels).to_have_count(0)
    canvas.press("Home")
    expect(labels).to_have_text(["Group 86"])
    page.locator("#reset").click()
    canvas.press("Home")
    page.locator("#mode3").click()
    expect(canvas).to_have_attribute("data-view", "3d")
    expect(page.locator('#mapLabels [data-node="86"]')).to_be_visible()
    for _ in range(6):
        canvas.press("ArrowRight")
    # A quarter rotation projects the planar fixture onto a single vertical line.
    page.wait_for_function("""() => {
        const plot = document.querySelector('#plot').getBoundingClientRect();
        const names = [...document.querySelectorAll('#mapLabels button')];
        return names.length >= 2 && names.every(name => {
            const box = name.getBoundingClientRect();
            return Math.abs(box.left + box.width/2 - plot.left - plot.width/2) < 2;
        });
    }""")


def test_zoomed_label_grid_keeps_edge_papers_and_falls_back_if_dense(hierarchy_url, viewer):
    """Every on-screen point survives the grid shortlist, including boundary cells."""
    _show(viewer, hierarchy_url)
    sample = viewer.evaluate("""async () => {
        const {Plot} = await import('./plot.js');
        const plot = Object.create(Plot.prototype);
        const xy = [-5,-5, 0,0, 5,5, -50,50, 50,-50, -4,3];
        Object.assign(plot, {xy:new Float32Array(xy), bounds:[-50,50,-50,50],
            head:new Int32Array(256*256).fill(-1), next:new Int32Array(xy.length/2),
            w:100, h:100, cx:0, cy:0, scale:10, fullScale:1});
        for(let i=0;i<plot.next.length;i++)plot.addToGrid(i);
        const center=[...plot.localRows(4)].sort();
        const dense=plot.localRows(3);
        plot.cx=-50;plot.cy=50;
        const corner=[...plot.localRows(4)];
        plot.spatial=true;
        return {center, dense, corner, orbit:plot.localRows(4)};
    }""")
    assert sample == dict(center=[0, 1, 2, 5], dense=None, corner=[3], orbit=None)


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["webgl", "canvas-phone"])
def test_auto_manual_and_singletons(hierarchy_url, viewer):
    page = viewer
    requests = []
    page.on("request", lambda req: requests.append(req.url.split("/")[-1]) if "/tree/" in req.url else None)
    _show(page, hierarchy_url + "#paper=group-004")
    active = page.locator("#activeCut")
    expect(active).to_have_text("2 clusters")
    expect(page.locator("#side h2")).to_have_text("Optical fields record 4")
    expect(page.locator(".branch-path [aria-current]")).to_contain_text("Group 93")
    expect(page.locator(".branch-support")).to_contain_text("10 of 10")
    expect(page.locator("#treeDownload")).to_have_attribute("href", "https://example.org/hierarchy")
    assert "lower.gz" not in requests and "keywords.gz" not in requests
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    canvas = page.locator("#canvas")
    before = canvas.screenshot()
    page.locator("#preset").select_option("6")
    expect(active).to_have_text("6 clusters")
    expect(page.locator(".branch-support")).to_contain_text("3 of 10")
    expect(page.locator(".branch-support")).to_contain_text("Weak match")
    expect(page.locator("#followZoom")).not_to_be_checked()
    assert canvas.screenshot() != before
    if page.viewport_size["width"] > 400:
        page.locator("#mode3").click()
        expect(canvas).to_have_attribute("data-view", "3d")
    page.locator("#fit").click()
    expect(active).to_have_text("6 clusters")
    page.locator("#followZoom").check()
    expect(active).to_have_text("2 clusters")
    for _ in range(3):
        canvas.press("+")
    expect(active).to_have_text("6 clusters")
    assert "lower.gz" not in requests and "keywords.gz" not in requests
    page.locator("#cutCount").fill("12")
    page.locator("#cutCount").press("Enter")
    expect(active).to_have_text("12 clusters")
    expect(page.locator(".branch-path [aria-current]")).to_contain_text("Words 73")
    assert requests.count("lower.gz") == requests.count("keywords.gz") == 1
    slider = page.get_by_role("slider", name="Topic resolution")
    slider.press("End")
    expect(active).to_have_text("48 clusters")
    expect(page.locator(".branch-path [aria-current]")).to_contain_text("Optical fields record 4")
    expect(page.locator(".branch-support")).not_to_contain_text("Weak match")
    expect(page.locator("#side .paper-row")).to_have_count(10)
    page.locator("#topicTab").click()
    expect(page.locator("#side .paper-row").first).to_have_attribute("data-row", "47")
    slider.press("ArrowLeft")
    expect(active).to_have_text("47 clusters")
    expect(page.locator("#side .topic-name").first).to_have_text("Quantum inference record 47")
    page.locator("#topicToggle").click()
    expect(page.locator("#topicOptions .topic-name").first).to_have_text("Quantum inference record 47")
    page.locator("#topic").press("Escape")
    slider.press("Home")
    expect(active).to_have_text("2 clusters")
    page.locator("#topicMode").select_option("original")
    expect(page.locator("#side .topic-name")).to_have_text(["Unassigned", "Optical fields", "Quantum inference"])
    expect(page.locator("#count")).to_have_text("48 visible")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_branch_selection_preserves_filters_and_support(hierarchy_url, viewer):
    page = viewer
    _show(page, hierarchy_url, isolated=True)
    expect(page.locator("#activeCut")).to_have_text("2 clusters")
    expect(page.locator("#note")).to_contain_text("sampled papers")
    page.locator("#topicTab").click()
    page.locator(".topic-row", has_text="Group 93").click()
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(page.locator("#side .paper-row")).to_have_count(2)
    page.locator("#side").get_by_role("button", name="Explore children").click()
    expect(page.locator("#activeCut")).to_have_text("3 clusters")
    expect(page.locator("#count")).to_have_text("32 visible")
    expect(page.locator(".topic-row")).to_have_count(2)
    page.locator("#preset").select_option("6")
    expect(page.locator(".topic-row")).to_have_count(4)
    page.locator("#clearBranch").click()
    expect(page.locator("#count")).to_have_text("48 visible")
    page.locator("#topic").fill("Shared name")
    expect(page.locator("#count")).to_have_text("16 visible")
    page.locator("#topic").press("ArrowDown")
    page.locator("#topic").press("Enter")
    expect(page.locator("#count")).to_have_text("8 visible")
    page.locator("#reset").click()
    page.locator("#year").select_option("custom")
    page.locator("#dateFrom").fill("2020-02-29")
    page.locator("#dateTo").fill("2020-02-29")
    expect(page.locator("#count")).to_have_text("1 visible")
    expect(page.locator(".topic-row .topic-stats")).to_have_text("100 likes · 1 paper")
    page.locator("#paperTab").click()
    page.locator(".paper-row").click()
    expect(page.locator(".branch-support")).to_contain_text("4 of 10")
    page.locator("#preset").select_option("2")
    expect(page.locator(".branch-support")).to_contain_text("10 of 10")
    expect(page.locator("#count")).to_have_text("1 visible")
    expect(page.locator("#dateFrom")).to_have_value("2020-02-29")
    page.locator("#reset").click()
    expect(page.locator("#count")).to_have_text("48 visible")
    page.locator("#query").fill("group-004")
    expect(page.locator("#count")).to_have_text("1 visible")
    page.locator("#side .paper-row").click()
    page.locator(".branch-path button", has_text="Shared name").click()
    expect(page.locator("#activeCut")).to_have_text("6 clusters")
    expect(page.locator("#side .topic-stats")).to_have_text("1,600 likes · 1 paper")
    expect(page.locator("#side .paper-row")).to_have_count(2)


def test_invalid_tree_retry_and_stale_cuts(hierarchy_url, viewer):
    page = viewer
    page.route("**/tree/base.gz", lambda route: route.fulfill(status=200, body=bytes(4*48)))
    _show(page, hierarchy_url)
    retry = page.locator("#retryCut")
    expect(retry).to_be_visible()
    expect(page.locator("#count")).to_have_text("48 visible")
    page.unroute("**/tree/base.gz")
    retry.click()
    active = page.locator("#activeCut")
    expect(active).to_have_text("2 clusters")
    page.route("**/tree/lower.gz", lambda route: route.fulfill(status=503))
    page.locator("#cutCount").fill("11")
    page.locator("#cutCount").press("Enter")
    expect(retry).to_be_visible()
    expect(active).to_have_text("2 clusters")
    page.unroute("**/tree/lower.gz")
    pending = []
    page.route("**/tree/lower.gz", lambda route: pending.append(route))
    with page.expect_request("**/tree/lower.gz"):
        retry.click()
    page.locator("#preset").select_option("3")
    expect(active).to_have_text("3 clusters")
    with page.expect_request_finished(lambda request: request.url.endswith("/tree/lower.gz")):
        pending.pop().continue_()
    expect(active).to_have_text("3 clusters")
    page.locator("#cutCount").fill("12")
    page.locator("#cutCount").press("Enter")
    expect(active).to_have_text("12 clusters")
    expect(retry).to_be_hidden()


def test_all_cuts_match_forward_replay(hierarchy_url, viewer):
    """Compare every raw node ID with an independent, per-merge relabeling of the leaves."""
    _show(viewer, hierarchy_url)
    observed = viewer.evaluate("""async () => {
        const {Catalog} = await import('./data.js');
        const {readHierarchy} = await import('./hierarchy-data.js');
        const api = new Catalog(new URL('web/', location.href), await (await fetch('web/catalog.json')).json());
        const tree = await readHierarchy(new URL('tree/manifest.json', location.href), api);
        const rows = Array.from({length:tree.n}, (_, i) => i);
        const cuts = [];
        for(let k=tree.n;k>=tree.manifest.components;k--){
            await tree.prepare(k);
            tree.cut(k);
            cuts.push(rows.map(i => tree.group(i)));
        }
        return cuts;
    }""")
    labels = np.arange(48)
    assert observed[0] == labels.tolist()
    for i, cut in enumerate(observed[1:]):
        # In this synthetic forest merge i always combines child IDs 2i and 2i+1.
        labels[labels // 2 == i] = 48 + i
        assert cut == labels.tolist()
    assert len(observed) == 47 and set(observed[-1]) == {92, 93}
    options = viewer.evaluate("""async () => {
        const {addPresets} = await import('./hierarchy.js');
        const select = document.createElement('select');
        addPresets(select,{presets:[{name:'Topics',k:50000}],auto_k:50000,count:200000});
        return [...select.options].map(o=>[o.value,o.text]);
    }""")
    assert options == [["50000", "Topics · 50,000"], ["100000", "100,000 · Manual"], ["200000", "Individual papers"]]


def test_public_check_prints_unicode_labels_on_windows(capsys):
    """Redirected command output can use a legacy code page even for a UTF-8 site."""
    result = {"manual_labels": [{"name": "α_s · parton · dis"}]}
    run_path("scripts/check_full_pages.py")["print_result"](result)
    assert json.loads(capsys.readouterr().out.encode("cp1252")) == result


def test_deployment_checks_on_installed_fixture(hierarchy_url, viewer, tmp_path):
    """Run the same independent receipt and UI checks used after a public release."""
    audit = run_path("scripts/check_full_pages.py")
    manifest_url = hierarchy_url + "tree/manifest.json"
    payload = httpx.get(manifest_url).content
    info = httpx.get(hierarchy_url + "web/catalog.json").json()
    save_json(tmp_path / "posthoc-hierarchy.json", dict(first=dict(groups=6), inputs=info))
    save_json(tmp_path / "posthoc-hierarchy-pilot.json", dict(auto_k=6))
    save_json(tmp_path / "posthoc-hierarchy-release.json",
              dict(revision="fixture", manifest_sha256=hashlib.sha256(payload).hexdigest()))
    papers = httpx.get(hierarchy_url + "tables/papers.parquet")
    papers.raise_for_status()
    reference = audit["hierarchy_reference"](tmp_path, manifest_url, info, paper_table=BytesIO(papers.content))
    _show(viewer, hierarchy_url)
    (tmp_path / "points").mkdir()
    tile = httpx.get(hierarchy_url + "web/points/0.bin.gz").content
    (tmp_path / "points" / "0.bin.gz").write_bytes(tile)
    hovered = audit["check_hover"](viewer, reference, info, tmp_path, 47,
                                    dict(title="Quantum inference record 47", likes=10000), tmp_path)
    assert hovered["node"] == 92 and hovered["papers"] == 16 and hovered["map_label"]
    assert (tmp_path / "desktop-hover.png").is_file()
    paper = dict(id="group-004", title="Optical fields record 4", neighbors=list(range(5, 15)))
    result = audit["check_hierarchy"](viewer, reference, 4, paper, False, tmp_path)
    assert result["auto_node"] == 84 and result["support_at_auto"] == 3
    assert (tmp_path / "desktop-zoom.png").is_file()
    assert (tmp_path / "desktop-multiscale.png").is_file()
    assert (tmp_path / "desktop-branch.png").is_file()
    assert (tmp_path / "desktop-tree.png").is_file()
    assert (tmp_path / "desktop-likes.png").is_file()
    assert result["search"]["matches"] == 2 and result["search"]["opened"] == 85
    assert {r["node"] for r in result["search"]["rows"]} == {84, 85}
    assert [r["likes"] for r in result["search"]["rows"]] == [3412, 1724]
    assert [r["likes"] for r in result["search"]["filtered_rows"]] == [3411, 1722]
    assert len(result["tree"]["rows"]) == 6 and result["tree"]["split_k"] == 3
    for key in ("rows", "filtered_rows"):
        assert [r["node"] for r in result["tree"][key] if r["parent"] == 92] == [89, 88]
    assert result["drill"]["tree_order"] == [91, 90]
    assert result["drill"]["papers"] == 32
    assert {r["node"] for r in result["drill"]["children"]} == {90, 91}
    assert result["drill"]["zoom"] > result["drill"]["restored_zoom"]
    assert result["manual_k"] == 12 and result["singleton"] == 4
    assert {label["name"] for label in result["broad_labels"]} == {"Group 92", "Group 93"}
    assert all(84 <= label["node"] <= 89 for label in result["auto_labels"])
    assert all(label["name"].startswith("Words ") for label in result["manual_labels"])
    # Check that correct-looking positions cannot hide labels from a different cut.
    reference["names"]["92"]["name"] = "Incorrect"
    with pytest.raises(ValueError, match="label"):
        audit["check_labels"](viewer, reference, 2)
    save_json(tmp_path / "posthoc-hierarchy-pilot.json", dict(auto_k=4))
    with pytest.raises(ValueError, match="hierarchy"):
        audit["hierarchy_reference"](tmp_path, manifest_url, info)
