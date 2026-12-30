"""Semantic search with the real map, filters, hierarchy, metadata and synthetic scores."""

import re

import pytest
from playwright.sync_api import expect

from test_hierarchy_browser import _show, hierarchy_url, viewer  # noqa: F401


# Isolate the client boundary so no model, provider or index request can leave localhost.
# The two repeated labels and paper IDs are part of the 48-paper hierarchy fixture.
CLIENT = """
export class SemanticClient {
  constructor({tree}) { this.tree=tree; window.calls=[]; }
  async info({model}) {
    if(window.missing&&model==="multilingual") throw Error("Missing multilingual index");
    return {bytes:100_000_000,cached:window.cached||0,modelBytes:35_000_000};
  }
  async prepare() { window.cached=100_000_000; }
  async remove() { window.cached=0; }
  async search({mask,branch,cut,mode,view,centroid,explicit,model,query,signal}) {
    const ids=Array.from(mask.keys()).filter(i=>mask[i]);
    window.calls.push({ids,branch,cut,mode,view,centroid,explicit,model,query});
    if (query==="slow") await new Promise(resolve=>window.finishSlow=resolve);
    await this.tree.ensureLower();
    const papers=ids.map(id=>({id,score:1-id/100}));
    const cluster=(id,start,end)=>{
      const members=ids.filter(i=>i>=start && i<end);
      return {id,score:.032,count:members.length,total:end-start,examples:members.slice(0,4),
              closestRank:1,overallRank:2,related:[]};
    };
    const first=cluster(84,0,8),second=cluster(85,8,16);
    if(view==="grouped") first.related=[cluster(72,0,4)];
    const clusters=view==="current"&&cut===48?[]:[first,second].filter(c=>c.count);
    return {papers,clusters,paperCount:ids.length,clusterCount:clusters.length};
  }
  cancel() {}
  clear() {}
}
"""


def _open(page, url, *, setup=None):
    def edition(route):
        response = route.fetch()
        route.fulfill(response=response, json=dict(response.json(), semantic="semantic.json"))

    page.route("**/edition.json", edition)
    page.route("**/semantic-client.js*", lambda r: r.fulfill(body=CLIENT, content_type="text/javascript"))
    page.route("**/semantic-providers.js*", lambda r: r.fulfill(
        body="export function setupConnection(el){el.textContent='Connect your account';}",
        content_type="text/javascript",
    ))
    _show(page, url)
    if setup:
        setup(page)
    expect(page.get_by_role("searchbox", name="Semantic search")).to_be_visible()
    expect(page.locator("#semanticSubmit")).to_be_enabled()
    expect(page.locator("#semanticTab")).to_be_hidden()
    page.locator("#semanticQuery").fill("wave propagation")
    expect(page.locator("#semanticSize")).to_contain_text("100 MB")
    assert page.evaluate("window.calls") == []
    page.locator("#semanticSubmit").click()
    expect(page.locator("#semanticPanel")).to_contain_text("Optical fields record ")


@pytest.mark.parametrize("viewer", [False, True], indirect=True, ids=["mouse", "touch"])
def test_semantic_results_and_navigation(hierarchy_url, viewer):
    page = viewer
    _open(page, hierarchy_url)
    assert page.evaluate("window.calls[0]") == dict(
        ids=list(range(48)), branch=None, cut=int(page.locator("#cutCount").input_value()),
        mode="combined", view="grouped", centroid="full", explicit=True,
        model="english", query="wave propagation",
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#semanticSettings summary").click()
    page.locator("#semanticPapers").fill("2")
    page.locator("#semanticClusters").fill("1")
    page.locator("#semanticDisplay").select_option("only")
    expect(page.locator("#count")).to_contain_text("8 matches")
    page.locator("#semanticMatches").select_option("papers")
    expect(page.locator("#count")).to_contain_text("2 matches")
    page.locator("#semanticDisplay").select_option("preview")
    expect(page.locator("#count")).to_contain_text("48 visible")
    assert page.evaluate("window.calls.length") == 1
    first = page.locator('#semanticPanel [data-result="84"]')
    second = page.locator('#semanticPanel [data-result="85"]')
    for row in (first, second):
        expect(row).to_contain_text("Shared name")
    first.locator(".semantic-related > summary").click()
    expect(page.locator('#semanticPanel [data-result="72"]')).to_be_visible()
    first.locator(".semantic-evidence > summary").first.click()
    expect(first.locator(".semantic-evidence").first).to_contain_text("Optical fields record 0")
    if page.viewport_size["width"] < 630:
        first.locator(".semantic-preview").first.tap()
    else:
        first.locator(".semantic-open").first.focus()
    expect(page.locator("#treePreview")).to_contain_text("Shared name")
    first.locator(".semantic-open").first.click()
    expect(page.locator("#clearBranch")).to_contain_text("Shared name")
    expect(page.locator("#semanticQuery")).to_be_visible()
    page.locator("#branchBack").click()
    expect(first.locator(".semantic-open").first).to_be_focused()
    expect(page.locator('#semanticPanel [data-result="72"]')).to_be_visible()
    assert page.evaluate("window.calls.length") == 1
    paper = page.locator('#semanticPanel [data-result="1"] .semantic-open').first
    paper.click()
    expect(page.locator("#side h2")).to_contain_text("Optical fields record 1")
    page.get_by_role("button", name="Back to results").click()
    expect(paper).to_be_focused()
    assert page.evaluate("window.calls.length") == 1
    page.locator("#topicMode").select_option("original")
    expect(page.locator("#semanticSearch")).to_be_hidden()
    expect(page.locator("#semanticPanel")).to_be_hidden()
    page.locator("#topicMode").select_option("hierarchy")
    expect(page.locator("#semanticQuery")).to_be_visible()
    expect(page.locator("#semanticSubmit")).to_be_enabled()


def test_semantic_scope_and_stale_response(hierarchy_url, viewer):
    page = viewer
    _open(page, hierarchy_url)
    page.locator("#year").select_option("custom")
    page.locator("#dateFrom").fill("2021-12-31")
    page.locator("#dateTo").fill("2021-12-31")
    page.wait_for_function("window.calls.at(-1).ids.join()==='1'")
    page.locator("#dateTo").fill("2021-12-30")
    expect(page.locator("#dateFeedback")).to_contain_text("last valid range")
    page.locator("#semanticSettings summary").click()
    page.locator("#semanticMode").select_option("overall")
    page.locator("#semanticCentroid").select_option("filtered")
    page.wait_for_function("window.calls.at(-1).centroid==='filtered'")
    assert page.evaluate("window.calls.at(-1).ids") == [1]
    page.locator("#semanticScope").select_option("catalog")
    page.wait_for_function("window.calls.at(-1).ids.length===48")
    expect(page.locator('#semanticPanel [data-result="0"]').first).to_contain_text("Outside")
    assert page.evaluate("window.calls.filter(call=>call.explicit).length") == 1
    page.locator("#semanticQuery").fill("slow")
    page.locator("#semanticSubmit").click()
    page.wait_for_function("!!window.finishSlow")
    page.locator("#semanticCancel").click()
    page.locator("#semanticQuery").fill("new question")
    page.locator("#semanticSubmit").click()
    page.evaluate("window.finishSlow()")
    expect(page.locator("#semanticPanel")).to_contain_text("new question")
    page.locator("#semanticView").select_option("current")
    page.locator("#preset").select_option("48")
    expect(page.locator("#semanticPanel")).to_contain_text("all levels")
    page.locator("#semanticModel").select_option("openai")
    expect(page.locator("#semanticConnection")).to_contain_text("Connect your account")
    expect(page.locator("#semanticSubmit")).to_be_disabled()
    assert page.evaluate("window.calls.every(call=>call.model==='english')")
    # A query started with a paid connection cannot carry over to another account.
    permission = """allowed=>document.getElementById('semanticConnection').dispatchEvent(
        new CustomEvent('connectionchange',{detail:{authorized:allowed}}))"""
    page.evaluate(permission, True)
    page.evaluate("delete window.finishSlow")
    page.locator("#semanticQuery").fill("slow")
    page.locator("#semanticSubmit").click()
    page.wait_for_function("!!window.finishSlow")
    page.evaluate(permission, False)
    expect(page.locator("#semanticStatus")).to_contain_text("may still be charged")
    page.evaluate(permission, True)
    page.evaluate("window.finishSlow()")
    expect(page.locator("#semanticPanel")).to_contain_text("canceled")
    assert page.evaluate("window.calls.filter(call=>call.model==='openai').length") == 1
    page.locator("#reset").click()
    expect(page.locator("#semanticPanel")).to_be_hidden()
    expect(page.locator("#semanticQuery")).to_be_visible()
    expect(page.locator("#semanticSubmit")).to_be_enabled()
    expect(page.locator("#count")).to_have_text(re.compile("48 visible"))


def test_search_on_3d_branch_and_out_of_scope_paper(hierarchy_url, viewer):
    page = viewer

    def branch(page):
        page.locator("#mode3").click()
        expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
        page.locator('#mapLabels button[data-node="93"]').click()
        page.locator("#showOthers").uncheck()
        page.locator("#likes").fill("11")
        page.locator("#year").select_option("custom")
        page.locator("#dateFrom").fill("2020-02-29")
        page.locator("#dateTo").fill("2020-02-29")
        expect(page.locator("#count")).to_have_text("1 visible")
        page.locator("#dateTo").fill("2020-02-28")
        expect(page.locator("#dateFeedback")).to_contain_text("last valid range")

    # A query typed in an open branch uses only its filtered members.
    _open(page, hierarchy_url, setup=branch)
    assert page.evaluate("window.calls[0].branch") == 93
    assert page.evaluate("window.calls[0].ids") == [3]
    original_zoom = page.locator("#canvas").get_attribute("data-zoom")
    page.locator("#semanticScope").select_option("filtered")
    page.wait_for_function("window.calls.at(-1).branch===null")
    assert page.evaluate("window.calls.at(-1).ids") == [3]
    page.locator("#semanticScope").select_option("catalog")
    expect(page.locator("#count")).to_contain_text("48 matches")
    paper = page.locator('#semanticPanel [data-result="0"] .semantic-open').first
    expect(paper).to_contain_text("Outside")
    paper.press("Enter")
    expect(page.locator("#side h2")).to_contain_text("Optical fields record 0")
    expect(page.locator("#year")).to_have_value("")
    page.locator("#canvas").press("+")
    page.locator("#mode2").click()
    expect(page.locator("#canvas")).to_have_attribute("data-view", "2d")
    page.get_by_role("button", name="Back to results").click()
    expect(paper).to_be_focused()
    expect(page.locator("#canvas")).to_have_attribute("data-view", "3d")
    expect(page.locator("#canvas")).to_have_attribute("data-zoom", original_zoom)
    expect(page.locator("#clearBranch")).to_contain_text("Group 93")
    expect(page.locator("#likes")).to_have_value("11")
    expect(page.locator("#dateTo")).to_have_value("2020-02-28")
    expect(page.locator("#dateFeedback")).to_contain_text("last valid range")
    page.locator("#semanticScope").select_option("branch")
    expect(page.locator("#count")).to_contain_text("1 match")
    assert page.evaluate("window.calls.at(-1).ids") == [3]
    assert page.evaluate("window.calls.filter(call=>call.explicit).length") == 1


def test_no_query_on_missing_index_download_or_local_files(hierarchy_url, viewer):
    page = viewer
    _open(page, hierarchy_url)
    page.evaluate("window.missing=true")
    page.locator("#semanticModel").select_option("multilingual")
    expect(page.locator("#semanticStatus")).to_contain_text("Missing multilingual index")
    expect(page.locator("#semanticSubmit")).to_be_disabled()
    page.evaluate("window.missing=false")
    page.locator("#semanticRetry").click()
    page.locator("#semanticDownload").click()
    expect(page.locator("#semanticSize")).to_contain_text("installed")
    page.locator("#semanticRemove").click()
    expect(page.locator("#semanticDownload")).to_be_visible()
    page.locator("#semanticPrecision").select_option("full")
    page.locator("#semanticFiles").set_input_files(
        {"name": "test.f32", "mimeType": "application/octet-stream", "buffer": b"synthetic"}
    )
    expect(page.locator("#semanticStatus")).to_contain_text("verified")
    assert page.evaluate("window.calls.length") == 1
    page.locator("#semanticSubmit").click()
    page.wait_for_function("window.calls.at(-1).model==='multilingual'")
    expect(page.locator("#semanticPanel")).to_contain_text("Free multilingual")
    page.locator("#semanticPanel .more").first.click()
    expect(page.locator('#semanticPanel [data-result="12"]').first).to_be_visible()
    assert page.evaluate("window.calls.length") == 2
    page.locator("#semanticPanel .semantic-open").first.click()
    page.locator("#reset").click()
    expect(page.locator("#treePanel")).to_be_visible()
    expect(page.locator("#semanticPanel")).to_be_hidden()
