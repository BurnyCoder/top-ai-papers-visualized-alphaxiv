"""Compare the browser worker to a direct, unoptimized calculation on known papers."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import product
import os
from threading import Thread

import numpy as np
from playwright.sync_api import sync_playwright
import pytest

from atlas.io import ROOT


# Labels deliberately play no role. Node 9 cancels, 8 and 10 point along different
# axes and 14 has more than four eligible papers. No inference or external files.
VECTORS = [[2, 0], [1, 0], [3, 0], [-4, 0], [0, 3], [0, 1], [-1, 0], [0, 2]]
PAIRS = [[0, 1], [2, 3], [4, 5], [6, 7], [8, 9], [12, 10], [13, 11]]
N = len(VECTORS)
UNIT = VECTORS / np.linalg.norm(VECTORS, axis=1, keepdims=True)
MEMBERS = {i: {i} for i in range(N)}
PARENTS = {}
for node, (a, b) in enumerate(PAIRS, N):
    MEMBERS[node] = MEMBERS[a] | MEMBERS[b]
    PARENTS[a] = PARENTS[b] = node


@pytest.fixture(scope="module")
def browser_engine():
    """Use the production ES modules and a real Worker, with a localhost-only fixture."""
    handler = partial(SimpleHTTPRequestHandler, directory=ROOT / "src/atlas/full_web")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
            browser = pw.chromium.launch(channel=channel)
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/ranking.js")
            page.evaluate("""async ({vectors,pairs,norms})=>{
              const {SemanticEngine}=await import("./semantic-engine.js");
              const n=vectors.length;
              const tree={n,lowerPairs:Uint32Array.from(pairs.slice(0,4).flat()),
                          upper:Uint32Array.from(pairs.slice(4).flat())};
              window.messages=[];
              window.engine=new SemanticEngine({tree,onProgress:msg=>messages.push(msg)});
              window.options=(options={},pq=false)=>{
                // Two independent byte codes, one for each axis. Non-aligned headers in
                // both parts check that offsets are bytes and row numbers stay global.
                const books=pq?new Float32Array(2*256):null;
                if(pq)vectors.forEach(([x,y],i)=>{books[i]=x;books[256+i]=y;});
                const parts=[[0,3],[3,n]].map(([start,end])=>{
                  const rows=vectors.slice(start,end);
                  const data=pq?Uint8Array.from(rows.flatMap((_,i)=>[start+i,start+i])):
                                Float32Array.from(rows.flat());
                  return {start,end,offset:5,file:new Blob([new Uint8Array(5),data])};
                });
                const source={key:pq?"pq":"exact",n,dim:2,m:pq?2:0,books,parts,
                              norms:Float32Array.from(norms)};
                return {source,vector:new Float32Array([7,0]),mode:"combined",view:"all",
                        branch:null,centroid:"full",cut:3,paperLimit:20,clusterLimit:20,
                        ...options,mask:Uint8Array.from(options.mask??Array(n).fill(1))};
              };
            }""", dict(vectors=VECTORS, pairs=PAIRS, norms=[
                np.linalg.norm(UNIT[list(MEMBERS[i])].sum(axis=0)) for i in range(N, 2*N-1)
            ]))
            yield page
            browser.close()
        finally:
            server.shutdown()
            thread.join()


def _reference(mask, branch, mode, view, centroid, cut):
    """Enumerate sets and recompute each centroid from scratch, independent of rollup."""
    allowed = MEMBERS[branch] if branch is not None else set(range(N))
    eligible = {i for i in allowed if mask[i]}
    papers = sorted(eligible, key=lambda i: (-UNIT[i, 0], i))
    rows = {}
    for node in range(N, 2*N-1):
        members = MEMBERS[node]
        keep = members & eligible
        if not keep or not members <= allowed:
            continue
        if view == "current" and not node < 2*N-cut <= PARENTS.get(node, 2*N):
            continue
        center = UNIT[list(members if centroid == "full" else keep)].sum(axis=0)
        size = np.linalg.norm(center)
        if not size and mode != "closest":
            continue
        top = [i for i in papers if i in keep][:4]
        rows[node] = dict(id=node, count=len(keep), total=len(members), examples=top,
                          overall=center[0]/size if size else None,
                          closest=UNIT[top, 0].mean(), related=[], relatedCount=0)
    for row in rows.values():
        for component in ("overall", "closest"):
            value = row[component]
            row[component+"Rank"] = None if value is None else 1 + sum(
                x[component] is not None and x[component] > value for x in rows.values())
        row["score"] = (1/(60+row["overallRank"]) + 1/(60+row["closestRank"])
                        if mode == "combined" else row[mode])
    groups = []
    for row in sorted(rows.values(), key=lambda x: (-x["score"], x["id"])):
        for rep in groups if view == "grouped" else []:
            a, b = MEMBERS[row["id"]], MEMBERS[rep["id"]]
            if (a <= b or b <= a) and 5*len(a & b & eligible) >= 4*max(row["count"], rep["count"]):
                rep["related"].append(row)
                rep["relatedCount"] += 1
                break
        else:
            groups.append(row)
    return papers, groups


def _check(actual, expected):
    assert len(actual) == len(expected)
    for row, ref in zip(actual, expected, strict=True):
        for key in ("id", "examples", "count", "total", "overallRank", "closestRank", "relatedCount"):
            assert row[key] == ref[key]
        for key in ("overall", "closest", "score"):
            assert row[key] == pytest.approx(ref[key]) if ref[key] is not None else row[key] is None
        _check(row["related"], ref["related"])


@pytest.mark.parametrize("pq", [False, True])
def test_modes_against_direct_reference(browser_engine, pq):
    scopes = [([1]*N, None), ([1, 0, 0, 1, 1, 0, 1, 1], None), ([1]*N, 13),
              ([1]+[0]*7, None), ([0]*N, None)]
    cases = [dict(mask=mask, branch=branch, mode=mode, view=view, centroid=center, cut=3)
             for (mask, branch), center, view, mode in product(
                 scopes, ("full", "filtered"), ("all", "grouped", "current"),
                 ("overall", "closest", "combined"))]
    actual = browser_engine.evaluate("""async ([cases,pq])=>{
      const results=[];
      for(const item of cases)results.push(await engine.run(options(item,pq)));
      return results;
    }""", [cases, pq])
    for item, result in zip(cases, actual, strict=True):
        papers, groups = _reference(**item)
        assert result["paperCount"] == len(papers)
        assert [x["id"] for x in result["papers"]] == papers
        assert [x["score"] for x in result["papers"]] == pytest.approx(UNIT[papers, 0])
        assert result["clusterCount"] == len(groups)
        _check(result["clusters"], groups)


def test_paging_and_change_of_query(browser_engine):
    page, expanded, individual = browser_engine.evaluate("""async ()=>{
      const base={mask:[1,0,0,0,0,0,0,0],view:"grouped",centroid:"filtered"};
      return [await engine.run(options({paperOffset:1,paperLimit:2,clusterOffset:1,clusterLimit:1})),
              await engine.run(options({...base,relatedLimit:1})),
              await engine.run(options({vector:new Float32Array([-1,0]),view:"current",cut:8}))];
    }""")
    assert page["paperCount"] == N
    assert [p["id"] for p in page["papers"]] == [1, 2]
    assert page["clusterCount"] == 6 and len(page["clusters"]) == 1
    assert expanded["clusterCount"] == 1
    assert expanded["clusters"][0]["relatedCount"] == 3
    assert len(expanded["clusters"][0]["related"]) == 1
    assert individual["clusters"] == []
    assert individual["papers"][0] == dict(id=3, score=1)


def test_wide_byte_codes_use_whole_row_norms_across_tiles(browser_engine):
    """Force an uneven 2+1 code split and prune one entirely excluded subtree."""
    rng = np.random.default_rng(42)
    vectors = rng.standard_normal((N, 6), dtype=np.float32)
    query = rng.standard_normal(6, dtype=np.float32)
    mask = np.array([1, 0, 0, 0, 1, 1, 0, 1], bool)
    units = vectors.astype(float) / np.linalg.norm(vectors.astype(float), axis=1, keepdims=True)
    direction = query.astype(float)/np.linalg.norm(query.astype(float))
    norms, expected = [], []
    for node in range(N, 2*N-1):
        rows = list(MEMBERS[node])
        norms.append(np.linalg.norm(units[rows].sum(axis=0)))
        expected.append(np.linalg.norm(units[rows][mask[rows]].sum(axis=0)))
    results = browser_engine.evaluate("""async ({vectors,pairs,norms,mask,query})=>{
      const {PaperIndex}=await import("./semantic-scan.js");
      const {prepareTree,eligibility}=await import("./semantic-rank.js");
      const n=vectors.length,books=new Float32Array(3*256*2),codes=new Uint8Array(3*n);
      vectors.forEach((v,i)=>{
        for(let j=0;j<3;j++){
          const code=i+10*j;
          books.set(v.slice(j*2,j*2+2),(j*256+code)*2);
          codes[3*i+j]=code;
        }
      });
      const source={n,dim:6,m:3,books,norms:Float32Array.from(norms),
                    parts:[{start:0,end:n,offset:0,file:new Blob([codes])}]};
      const tree=prepareTree(n,Uint32Array.from(pairs.flat()));
      const active=eligibility(tree,Uint8Array.from(mask),null);
      const results=[];
      for(const budget of [8,100]){
        const index=new PaperIndex(source,tree,budget),messages=[];
        const scores=await index.scores(query,()=>{});
        const lengths=await index.filteredLengths(tree,active.mask,active.counts,null,msg=>messages.push(msg));
        results.push({scores:[...scores],lengths:[...lengths],messages});
      }
      return results;
    }""", dict(vectors=vectors.tolist(), query=query.tolist(), mask=mask.tolist(), pairs=PAIRS, norms=norms))
    assert any("2/3" in text for text in results[0]["messages"])
    assert not any("2/3" in text for text in results[1]["messages"])
    for result in results:
        np.testing.assert_allclose(result["scores"], units @ direction, atol=1e-12)
        np.testing.assert_allclose(result["lengths"], expected, atol=1e-7)


def test_abort_invalid_input_and_recovery(browser_engine):
    assert browser_engine.evaluate("""async ()=>{
      const error=task=>task.then(()=>"ok",e=>e.name);
      const controller=new AbortController();
      const a=error(engine.run(options({signal:controller.signal})));
      controller.abort();
      const b=error(engine.run(options()));
      const c=error(engine.run(options()));
      const statuses=await Promise.all([a,b,c]);
      engine.clear();
      const bad=options();
      bad.source.parts[1].start++;
      statuses.push(await error(engine.run(bad)));
      statuses.push(await error(engine.run(options({vector:new Float32Array(2)}))));
      statuses.push(await error(engine.run(options())));
      engine.clear();
      return statuses;
    }""") == ["AbortError", "AbortError", "ok", "Error", "Error", "ok"]
