"""Exercise the actual versioned full-corpus site with credentials absent, using local frozen records as the reference."""
import argparse
import gzip
import hashlib
import json
import os
import time
from urllib.parse import quote,urljoin

import httpx
import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
from dotenv import load_dotenv
from playwright.sync_api import expect,sync_playwright

from atlas.batch_run import artifacts
from atlas.full_export import POINT,shard
from atlas.io import PAGES,RESULTS,ROOT,now,read_json,save_json


def wait_for_deployment(url,snapshot,version,xyz_url=None,hierarchy_url=None):
    for _ in range(90):
        try:
            reply=httpx.get(url+"edition.json",params={"snapshot":snapshot,"check":int(time.time())},timeout=30)
            if reply.is_success:
                edition=reply.json()
                if (edition["snapshot"]==snapshot and f"/resolve/{version}/" in edition["base"] and
                        (xyz_url is None or edition.get("umap3d")==xyz_url) and
                        (hierarchy_url is None or edition.get("hierarchy")==hierarchy_url)):return edition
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


def check_xyz(page,info,manifest,paper,mobile,shots,*,names=False):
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
    if names:observation["rotated_labels"]=check_labels(page)
    page.screenshot(path=shots/("mobile-3d.png" if mobile else "desktop-3d.png"),full_page=True,timeout=90000)
    page.get_by_role("searchbox",name="Search papers").fill(paper["id"])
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


def hierarchy_reference(folder, url, info, *, paper_table=None):
    """Compare the deployed manifest and automatic assignments with the local release receipts."""
    fit=read_json(folder/"posthoc-hierarchy.json")
    pilot=read_json(folder/"posthoc-hierarchy-pilot.json")
    release=read_json(folder/"posthoc-hierarchy-release.json")
    first,auto,n=fit["first"]["groups"],pilot["auto_k"],fit["inputs"]["count"]
    response=httpx.get(url,follow_redirects=True,timeout=90)
    response.raise_for_status()
    manifest=response.json()
    if (hashlib.sha256(response.content).hexdigest()!=release["manifest_sha256"] or
            n!=info["count"] or any(manifest[key]!=info[key] for key in ("snapshot","count","ordered_group_sha256")) or
            manifest["auto_k"]!=auto or not manifest["components"]<=auto<=first<=n):
        raise ValueError("Published hierarchy differs from the frozen fit, pilot or release")
    def resource(key):
        part=manifest[key]
        response=httpx.get(urljoin(url,part["url"]),follow_redirects=True,timeout=180)
        response.raise_for_status()
        raw=response.content
        if raw[:2]==b"\x1f\x8b":raw=gzip.decompress(raw)
        if hashlib.sha256(raw).hexdigest()!=part["sha256"]:
            raise ValueError(f"Published hierarchy {key} checksum mismatch")
        return raw

    raw=resource("base")
    if len(raw)!=4*n:
        raise ValueError("Published hierarchy assignments failed verification")
    labels=np.frombuffer(raw,dtype="<u4")
    ids,groups=np.unique(labels,return_inverse=True)
    if ids.size!=auto or labels.max()>=2*n-auto:
        raise ValueError("Unexpected number or IDs of hierarchy clusters")
    ref=dict(manifest=manifest,revision=release["revision"],url=url,first=first,labels=labels)
    if paper_table is not None:
        children=np.frombuffer(resource("upper"),dtype="<u4")
        ref["parents"]={int(child):2*n-auto+i//2 for i,child in enumerate(children)}
        ref["names"]=json.loads(resource("names"))
        # Use the release table, independently of the browser's plotted point tiles.
        likes=pq.read_table(paper_table,columns=["likes"])["likes"].to_numpy()
        if len(likes)!=n or likes.min()<0:raise ValueError("Invalid reference paper likes")
        def summarize(minimum):
            keep=likes>=minimum
            counts=np.bincount(groups[keep],minlength=len(ids))
            sums=np.zeros(len(ids),dtype=np.int64)
            np.add.at(sums,groups[keep],likes[keep])
            sizes=dict(zip(ids.tolist(),counts.tolist(),strict=True))
            totals=dict(zip(ids.tolist(),sums.tolist(),strict=True))
            for i,(a,b) in enumerate(children.reshape(-1,2)):
                sizes[2*n-auto+i]=sizes[int(a)]+sizes[int(b)]
                totals[2*n-auto+i]=totals[int(a)]+totals[int(b)]
            return sizes,totals
        ref["sizes"],ref["likes"]=summarize(0)
        ref["minimum"]=11
        ref["filtered_sizes"],ref["filtered_likes"]=summarize(ref["minimum"])
    return ref


def group_at(reference,row,k):
    """Replay the upper merges for a single row from the checked release."""
    node=int(reference["labels"][row])
    stop=2*reference["manifest"]["count"]-k
    while (parent:=reference["parents"].get(node)) is not None and parent<stop:
        node=parent
    return node


def check_hover(page,reference,info,web,row,paper,shots):
    """Find a known paper on the opening map directly from the exported coordinates."""
    broad=min(p["k"] for p in reference["manifest"]["presets"])
    node=group_at(reference,row,broad)
    name=reference["names"][str(node)]["name"]
    block,offset=divmod(row,info["point_chunk"])
    with gzip.open(web/"points"/f"{block}.bin.gz","rb") as src:
        x,y,likes,*_=POINT.unpack_from(src.read(),offset*POINT.size)
    if paper["likes"]!=likes:raise ValueError("Hover reference disagrees with the point tile")
    canvas=page.locator("#canvas")
    canvas.scroll_into_view_if_needed()
    box=canvas.bounding_box()
    x0,x1,y0,y1=info["bounds"]["umap"]
    scale=min((box["width"]-45)/(x1-x0),(box["height"]-45)/(y1-y0))
    px=box["x"]+box["width"]/2+(x-(x0+x1)/2)*scale
    py=box["y"]+box["height"]/2+((y0+y1)/2-y)*scale
    page.mouse.move(px,py)
    tip=page.locator("#tip")
    expect(tip).to_be_visible(timeout=15000)
    expect(tip.locator(".tip-topic")).to_have_text(name)
    expect(tip.locator(".tip-title")).to_have_text(paper["title"],timeout=45000)
    expect(tip.locator(".tip-likes")).to_have_text(f"{likes:,} "+("like" if likes==1 else "likes"))
    highlighted=page.locator("#treeList .tree-row.point-hover")
    expect(highlighted).to_have_count(1)
    expect(highlighted.locator("..")).to_have_attribute("data-node",str(node))
    if not highlighted.evaluate("""row=>{
        const panel=row.closest('#treeList').getBoundingClientRect(),box=row.getBoundingClientRect();
        return box.height>0 && box.top>=panel.top-1 && box.bottom<=panel.bottom+1;
    }"""):
        raise ValueError("The hovered paper's cluster is clipped by the tree viewport")
    label=page.locator(f'#mapLabels button[data-node="{node}"]')
    if label.count():expect(page.locator("#mapLabels button.point-hover")).to_have_text([name])
    if tip.evaluate("(t,[x,y])=>{const r=t.getBoundingClientRect();return x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom}",[px,py]):
        raise ValueError("Hover preview covers its paper")
    page.screenshot(path=shots/"desktop-hover.png",full_page=True)
    observation=dict(row=row,node=node,papers=reference["sizes"][node],name=tip.locator(".tip-topic").text_content(),
                     title=tip.locator(".tip-title").text_content(),likes=likes,map_label=bool(label.count()))
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    expect(page.locator(".point-hover")).to_have_count(0)
    expect(page.locator("#branchBack")).to_be_hidden()
    page.mouse.move(1,1)
    return observation


def check_labels(page, reference=None, k=None):
    """Verify rendered boxes and independently replay upper merges for their anchor papers."""
    expect(page.get_by_role("checkbox",name="Cluster names")).to_be_checked()
    labels=page.locator("#mapLabels button")
    expect(labels.first).to_be_visible(timeout=45000)
    # The mobile controls can reflow when the download message disappears. Wait
    # for stable bounds before hit testing in viewport coordinates.
    # https://playwright.dev/python/docs/actionability#stable
    plot=page.locator("#plot")
    plot.scroll_into_view_if_needed()
    # Edge may align a fractional plot boundary just beyond the last physical pixel.
    # Center the plot before checking visibility and each label's actual pointer target.
    # https://developer.mozilla.org/en-US/docs/Web/API/Element/scrollIntoView
    plot.evaluate("el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})")
    expect(plot).to_be_in_viewport(ratio=.999)
    rows=labels.evaluate_all("""elements => {
        const plot=document.querySelector('#plot').getBoundingClientRect();
        const boxes=[document.querySelector('.zoom').getBoundingClientRect()];
        return elements.map(el=>{
            const r=el.getBoundingClientRect();
            const target=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
            const overlap=boxes.find(b=>r.left<b.right&&r.right>b.left&&r.top<b.bottom&&r.bottom>b.top);
            if(target!==el || r.width<24 || r.height<24 || r.left<plot.left || r.right>plot.right ||
               r.top<plot.top || r.bottom>plot.bottom || el.scrollWidth>el.clientWidth || overlap)
                throw Error('Invalid map label '+JSON.stringify({name:el.textContent,r,plot,overlap,
                    target:target?.id,screen:[innerWidth,innerHeight],width:[el.scrollWidth,el.clientWidth]}));
            boxes.push(r);
            return {node:Number(el.dataset.node),row:Number(el.dataset.row),name:el.textContent};
        });
    }""")
    if not rows or len(set(r["node"] for r in rows))!=len(rows) or any(not r["name"].strip() for r in rows):
        raise ValueError("Missing or repeated map label node")
    if reference is not None:
        n=reference["manifest"]["count"]
        for item in rows:
            node=group_at(reference,item["row"],k)
            if item["node"]!=node or node<n or item["name"]!=reference["names"][str(node)]["name"]:
                raise ValueError("Map label disagrees with the verified membership or name")
    return rows


def ranked_siblings(nodes,sizes,totals):
    """Order a single parent's children using the independently summed paper table."""
    return sorted(nodes,key=lambda node:(totals[node],sizes[node],node),reverse=True)


def check_returned_cluster(page,reference,node,mobile):
    """The map and visible tree row should identify the same node even across cuts."""
    label=page.locator("#mapLabels button.retained")
    expect(label).to_have_attribute("data-node",str(node))
    expect(label).to_have_text(reference["names"][str(node)]["name"])
    row=int(label.get_attribute("data-row"))
    k=min(reference["manifest"]["auto_k"],2*reference["manifest"]["count"]-node-1)
    if group_at(reference,row,k)!=node:
        raise ValueError("The previous cluster label is anchored to another branch")
    expect(page.locator("#treeTab")).to_have_attribute("aria-pressed","true")
    marked=page.locator("#treeList .tree-row.retained")
    expect(marked).to_have_count(1)
    expect(marked.locator("..")).to_have_attribute("data-node",str(node))
    expect(marked.locator(".tree-name")).to_have_text(reference["names"][str(node)]["name"])
    # Inspect before interacting with the row. A click would scroll it into view.
    if not marked.evaluate("""row=>{
        const viewport=row.closest('#treeList').getBoundingClientRect(),box=row.getBoundingClientRect();
        return box.height>0 && box.top>=viewport.top-1 && box.bottom<=viewport.bottom+1;
    }"""):
        raise ValueError("The highlighted cluster is outside the visible tree panel")
    clear=page.locator("#clearHighlight")
    if mobile:clear.tap()
    else:clear.click()
    expect(label).to_have_count(0)
    expect(marked).to_have_count(0)
    expect(clear).to_be_hidden()


def check_tree(page,reference,broad,mobile):
    """Check each displayed edge, sibling rank, count and map marker before and after filtering."""
    n=reference["manifest"]["count"]
    parents,sizes=reference["parents"],reference["sizes"]
    page.locator("#treeTab").click()
    page.locator("#treeHome").click()
    outline=page.locator("#treeList")
    expect(outline).to_be_visible()
    expect(page.locator(".tree-key")).to_contain_text("Total likes")
    read_rows="""list=>{
        if(list.scrollWidth>list.clientWidth)throw Error('Tree overflows the panel');
        return [...list.querySelectorAll('li')].map(li=>{
            const parent=li.parentElement.closest('li');
            const row=li.firstElementChild,button=row.querySelector('.tree-toggle');
            const count=row.querySelector('.tree-count')?.textContent.replaceAll(',','')??1;
            const likes=row.querySelector('.tree-likes').textContent.replaceAll(',','');
            if(row.scrollWidth>row.clientWidth||button && button.offsetWidth<24)
                throw Error('Clipped tree row or small arrow');
            return {node:Number(li.dataset.node),parent:parent?Number(parent.dataset.node):null,
                    name:row.querySelector('.tree-name').textContent,papers:Number(count),likes:Number(likes),
                    expanded:button?.getAttribute('aria-expanded')==='true',on_map:row.classList.contains('on-map')};
        });
    }"""
    roots=sizes.keys()-parents.keys()
    children={}
    for child,parent in parents.items():
        children.setdefault(parent,[]).append(child)

    def verify(sizes,totals):
        rows=outline.evaluate(read_rows)
        actual={}
        for row in rows:
            node=row["node"]
            actual.setdefault(row["parent"],[]).append(node)
            if row["parent"]!=parents.get(node) or row["papers"]!=sizes[node] or row["likes"]!=totals[node]:
                raise ValueError("Tree parent, count or total likes disagree with the release")
            if node>=n and row["name"]!=reference["names"][str(node)]["name"]:
                raise ValueError("Tree name disagrees with the verified node")
            active=node<2*n-broad<=parents.get(node,2*n) and sizes[node]>0
            if row["on_map"]!=active:raise ValueError("Tree marker disagrees with the initial cut")
        expected={None:ranked_siblings(roots,sizes,totals)}
        for row in rows:
            if row["expanded"]:
                node=row["node"]
                expected[node]=ranked_siblings(children[node],sizes,totals)
        if actual!=expected:raise ValueError("Incorrect tree membership or sibling order")
        return rows

    rows=verify(sizes,reference["likes"])
    minimum=page.get_by_role("spinbutton",name="Minimum likes")
    minimum.fill(str(reference["minimum"]))
    filtered=verify(reference["filtered_sizes"],reference["filtered_likes"])
    minimum.fill("")
    if verify(sizes,reference["likes"])!=rows:raise ValueError("Clearing the like filter changed the tree")
    # Exercise the actual top of the hierarchy even when it is above the first preset.
    canvas=page.locator("#canvas")
    before=canvas.get_attribute("data-zoom")
    root=max(roots,key=sizes.get)
    target=outline.locator(f'li[data-node="{root}"] > .tree-row')
    if not mobile:
        target.locator(".tree-name").hover()
        expect(outline.locator(".tree-row.point-hover")).to_have_count(1)
        if len(roots)==1 and broad>1:
            # The root spans the catalog. Its sampled topic is a secondary label.
            expect(page.locator("#treePreview")).to_have_text("All papers")
            expect(page.locator("#treePreview")).to_be_visible()
        expect(canvas).to_have_attribute("data-zoom",before)
        expect(page.locator("#branchBack")).to_be_hidden()
        page.mouse.move(1,1)
        expect(outline.locator(".tree-row.point-hover")).to_have_count(0)
    arrow=target.locator(".tree-toggle")
    arrow.click()
    expect(arrow).to_have_attribute("aria-expanded","false")
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#branchBack")).to_be_hidden()
    arrow.click()
    link=target.locator(".tree-link")
    if mobile:link.tap()
    else:link.click()
    expect(link).to_have_attribute("aria-current","true")
    expect(page.locator("#activeCut")).to_have_text(f"{2*n-root:,} clusters")
    expect(page.locator("#count")).to_have_text(f"{sizes[root]:,} in cluster · {n:,} visible")
    others=page.get_by_role("checkbox",name="Show other clusters")
    expect(others).to_be_checked()
    others.uncheck()
    expect(page.locator("#count")).to_have_text(f"{sizes[root]:,} visible")
    expect(outline.locator(".on-map")).to_have_count(2)
    others.check()
    page.locator("#branchBack").click()
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#activeCut")).to_have_text(f"{broad:,} cluster"+("s" if broad!=1 else ""))
    # The tree changes immediately. The plot reports its restored zoom on the next animation frame.
    expect(canvas).to_have_attribute("data-zoom",before)
    check_returned_cluster(page,reference,root,mobile)
    return dict(rows=rows,opened=root,split_k=2*n-root,
                minimum_likes=reference["minimum"],filtered_rows=filtered)


def check_tree_search(page,reference,broad,mobile,shots):
    """Compare the first page with an independent search of all released names."""
    names={int(node):entry["name"] for node,entry in reference["names"].items()}
    sizes,parents=reference["sizes"],reference["parents"]
    n=reference["manifest"]["count"]
    query="mechanist" if any("mechanist" in s.lower() for s in names.values()) else names[min(names)]
    term=query.lower()
    matches=[node for node,label in names.items() if term in label.lower()]
    search=page.get_by_role("searchbox",name="Search cluster names")
    outline=page.locator("#treeList")
    canvas=page.locator("#canvas")
    before=canvas.get_attribute("data-zoom")
    search.fill(query)
    expect(page.locator("#treeMatches")).to_have_text(f"{len(matches):,} match"+("es" if len(matches)!=1 else ""))
    expect(page.locator("#count")).to_have_text(f"{n:,} visible")
    expect(page.locator("#followZoom")).to_be_checked()
    if canvas.get_attribute("data-zoom")!=before:raise ValueError("Searching moved the map")
    read_rows="""list=>{
        if(list.scrollWidth>list.clientWidth)throw Error('Search results overflow the panel');
        return [...list.querySelectorAll('li')].map(li=>({
            node:Number(li.dataset.node),name:li.querySelector('.tree-name').textContent,
            parent:li.querySelector('.tree-locate span').textContent,
            papers:Number(li.querySelector('.tree-count').textContent.replaceAll(',','')),
            likes:Number(li.querySelector('.tree-likes').textContent.replaceAll(',','')),
            marked:li.querySelector('mark').textContent
        }));
    }"""
    def verify(sizes,totals):
        expected=sorted(matches,key=lambda i:(names[i].lower()!=term,not names[i].lower().startswith(term),
                                              -totals[i],-sizes[i],-i))
        rows=outline.evaluate(read_rows)
        if [r["node"] for r in rows]!=expected[:20]:raise ValueError("Incorrect search ordering or membership")
        for row in rows:
            node=row["node"]
            if (row["name"]!=names[node] or row["parent"]!=names.get(parents.get(node),"Top level") or
                    row["papers"]!=sizes[node] or row["likes"]!=totals[node] or row["marked"].lower()!=term):
                raise ValueError("Search result disagrees with the verified name, parent, likes or count")
        return rows
    rows=verify(sizes,reference["likes"])
    page.screenshot(path=shots/("mobile-likes.png" if mobile else "desktop-likes.png"),full_page=True)
    minimum=page.get_by_role("spinbutton",name="Minimum likes")
    minimum.fill(str(reference["minimum"]))
    filtered=verify(reference["filtered_sizes"],reference["filtered_likes"])
    minimum.fill("")
    if verify(sizes,reference["likes"])!=rows:raise ValueError("Clearing the like filter changed the results")
    node=rows[0]["node"]
    target=outline.locator(f'li[data-node="{node}"] > .tree-row')
    locate=target.locator(".tree-locate")
    if mobile:locate.tap()
    else:locate.click()
    expect(search).to_be_empty()
    expect(target.locator(".tree-toggle")).to_be_focused()
    expect(page.locator("#branchBack")).to_be_hidden()
    search.fill(query)
    link=target.locator(".tree-link")
    if mobile:link.tap()
    else:link.click()
    expect(link).to_have_attribute("aria-current","true",timeout=90000)
    expect(page.locator("#activeCut")).to_have_text(f"{2*n-node:,} clusters")
    expect(page.locator("#count")).to_have_text(f"{sizes[node]:,} in cluster · {n:,} visible")
    page.locator("#branchBack").click()
    expect(search).to_have_value(query)
    expect(page.locator("#activeCut")).to_have_text(f"{broad:,} cluster"+("s" if broad!=1 else ""))
    expect(page.locator("#followZoom")).to_be_checked()
    expect(canvas).to_have_attribute("data-zoom",before)
    check_returned_cluster(page,reference,node,mobile)
    page.locator("#treeHome").click()
    expect(search).to_be_empty()
    return dict(query=query,matches=len(matches),rows=rows,opened=node,split_k=2*n-node,
                minimum_likes=reference["minimum"],filtered_rows=filtered)


def check_expand(page,reference,labels,broad,mobile,shots):
    """Activate a real annotation, compare both children with the linkage and return."""
    n=reference["manifest"]["count"]
    # Use the guide's example when available and the largest labeled group on other editions.
    item=max(labels,key=lambda x:(x["name"]=="Large Language Models",reference["sizes"][x["node"]]))
    node=item["node"]
    k=2*n-node
    expected={child for child,parent in reference["parents"].items() if parent==node}
    if len(expected)!=2:raise ValueError("Selected label requires two verified children")
    canvas=page.locator("#canvas")
    before=canvas.get_attribute("data-zoom")
    button=page.locator(f'#mapLabels button[data-node="{node}"]')
    if mobile:button.tap()
    else:button.click()
    expect(page.locator("#activeCut")).to_have_text(f"{k:,} clusters",timeout=45000)
    expect(page.locator("#followZoom")).not_to_be_checked()
    expect(page.locator("#count")).to_have_text(f"{reference['sizes'][node]:,} in cluster · {n:,} visible")
    selected=page.locator(f'#treeList li[data-node="{node}"] > .tree-row .tree-link')
    expect(selected).to_have_attribute("aria-current","true")
    siblings=page.locator(f'#treeList li[data-node="{node}"] > ul > li')
    tree_order=siblings.evaluate_all("items=>items.map(li=>Number(li.dataset.node))")
    if tree_order!=ranked_siblings(expected,reference["sizes"],reference["likes"]):
        raise ValueError("Focused branch has incorrect subcluster order")
    page.wait_for_function("old=>Number(document.querySelector('#canvas').dataset.zoom)>old",arg=float(before))
    zoom=canvas.get_attribute("data-zoom")
    after=float(zoom)
    page.mouse.move(1,1)
    annotations=check_labels(page,reference,k)
    children=[r for r in annotations if r["node"] in expected]
    if {r["node"] for r in children}!=expected:
        raise ValueError("Click opened the wrong subcluster labels")
    others=page.get_by_role("checkbox",name="Show other clusters")
    others.uncheck()
    expect(page.locator("#count")).to_have_text(f"{reference['sizes'][node]:,} visible")
    expect(page.locator("#treeList .on-map")).to_have_count(2)
    if {r["node"] for r in check_labels(page,reference,k)}!=expected:
        raise ValueError("Isolated view includes labels outside the branch")
    others.check()
    expect(canvas).to_have_attribute("data-zoom",zoom)
    for child in children:
        group=child["node"]
        entry=page.locator(f'#treeList li[data-node="{group}"] > .tree-row.on-map')
        expect(entry.locator(".tree-name")).to_have_text(child["name"])
        expect(entry.locator(".tree-count")).to_have_text(f"{reference['sizes'][group]:,}")
        expect(entry.locator(".tree-likes")).to_have_text(f"{reference['likes'][group]:,}")
        label=page.locator(f'#mapLabels button[data-node="{group}"]')
        if (entry.locator(".tree-dot").evaluate("el=>getComputedStyle(el).backgroundColor")!=
                label.evaluate("el=>getComputedStyle(el,'::before').backgroundColor")):
            raise ValueError("The tree and map disagree about the color of a child")
    page.screenshot(path=shots/("mobile-tree.png" if mobile else "desktop-tree.png"),full_page=True)
    page.locator("#topicTab").click()
    expect(page.locator("#side h2")).to_have_text(item["name"])
    expect(page.locator("#side .topic-row")).to_have_count(2)
    for child in children:
        group=child["node"]
        row=page.locator(f'#side .topic-row[data-node="{group}"]')
        expect(row.locator(".topic-name")).to_have_text(child["name"])
        child["papers"]=reference["sizes"][group]
        expect(row.locator(".topic-stats")).to_contain_text(f"{child['papers']:,} papers")
    if not page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
        raise ValueError("The focused branch overflows the viewport")
    page.screenshot(path=shots/("mobile-branch.png" if mobile else "desktop-branch.png"),full_page=True)
    back=page.locator("#branchBack")
    if mobile:back.tap()
    else:back.click()
    expect(back).to_be_hidden()
    expect(page.locator("#followZoom")).to_be_checked()
    expect(page.locator("#activeCut")).to_have_text(f"{broad:,} cluster"+("s" if broad!=1 else ""))
    expect(page.locator("#count")).to_have_text(f"{n:,} visible")
    expect(canvas).to_have_attribute("data-zoom",before)
    expect(button).to_be_visible(timeout=45000)
    check_returned_cluster(page,reference,node,mobile)
    return dict(parent=item,papers=reference["sizes"][node],k=k,children=children,tree_order=tree_order,
                zoom=after,restored_zoom=float(before),gesture="tap" if mobile else "click")


def check_hierarchy(page, reference, row, paper, mobile, shots):
    """Check zoom, an exact manual cut and the singleton title on one known row."""
    manifest=reference["manifest"]
    n,auto,first=manifest["count"],manifest["auto_k"],reference["first"]
    broad=min(p["k"] for p in manifest["presets"])
    active=page.locator("#activeCut")
    follow=page.locator("#followZoom")
    canvas=page.locator("#canvas")
    current=page.locator(".branch-path [aria-current]")

    def at(k):
        expect(active).to_have_text(f"{k:,} cluster"+("s" if k!=1 else ""),timeout=360000)
        expect(page.locator("#retryCut")).to_be_hidden()

    manual=min(n-1,2*auto) if first==auto and auto+1<n else first

    def select_manual():
        # If the first partition is also the automatic limit, exercise the finer text index.
        page.locator("#preset").select_option(str(first))
        at(first)
        if manual!=first:
            page.locator("#cutCount").fill(str(manual))
            page.locator("#cutCount").press("Enter")
            at(manual)

    expect(page.locator("#treeDownload")).to_have_attribute("href",manifest["download"])
    expect(follow).to_be_checked()
    canvas.press("Home")
    at(broad)
    annotations={}
    if "names" in reference:
        annotations["tree"]=check_tree(page,reference,broad,mobile)
        annotations["search"]=check_tree_search(page,reference,broad,mobile,shots)
        annotations["broad_labels"]=check_labels(page,reference,broad)
        toggle=page.get_by_role("checkbox",name="Cluster names")
        toggle.uncheck()
        expect(page.locator("#mapLabels button")).to_have_count(0)
        toggle.check()
        annotations["drill"]=check_expand(page,reference,annotations["broad_labels"],broad,mobile,shots)
    canvas.press("+")
    zoom=min(auto,int(broad*1.5**2+.5))
    at(zoom)
    if annotations:
        annotations["zoom_labels"]=check_labels(page,reference,zoom)
        page.mouse.move(1,1)
        # Capture the guide and README preview at a reproducible automatic resolution.
        page.screenshot(path=shots/("mobile-multiscale.png" if mobile else "desktop-multiscale.png"),full_page=True)
        page.locator("#plot").screenshot(path=shots/("mobile-zoom.png" if mobile else "desktop-zoom.png"))
    page.locator("#preset").select_option(str(auto))
    expect(follow).not_to_be_checked()
    canvas.press("Home")
    at(auto)
    if annotations:
        annotations["auto_labels"]=check_labels(page,reference,auto)
        # Inspect the manual map before narrowing the view to the known paper.
        if manual<n:
            select_manual()
            annotations["manual_labels"]=check_labels(page)
            page.locator("#preset").select_option(str(auto))
            at(auto)
    page.get_by_role("searchbox",name="Search papers").fill(paper["id"])
    expect(page.locator("#count")).to_have_text("1 visible",timeout=45000)
    page.locator("#side .paper-row").click(timeout=45000)
    expect(page.locator("#side h2")).to_have_text(paper["title"],timeout=45000)
    labels=reference["labels"]
    node=int(labels[row])
    support=int(np.count_nonzero(labels[paper["neighbors"]]==node))
    expect(current).to_have_attribute("data-node",str(node))
    expect(page.locator(".branch-support")).to_contain_text(f"{support} of 10")
    page.screenshot(path=shots/("mobile-hierarchy.png" if mobile else "desktop-hierarchy.png"),
                    full_page=True,timeout=90000)
    # The first published cut stays available even if it is finer than the automatic cap.
    select_manual()
    expect(current).to_have_attribute("data-k",str(manual))
    expect(page.locator("#count")).to_have_text("1 visible")
    page.get_by_role("slider",name="Topic resolution").press("End")
    at(n)
    if annotations:
        expect(page.get_by_role("checkbox",name="Cluster names")).to_be_disabled()
        expect(page.locator("#mapLabels button")).to_have_count(0)
    expect(current).to_have_attribute("data-node",str(row))
    expect(current).to_contain_text(paper["title"])
    expect(page.locator("#side .paper-row")).to_have_count(10,timeout=45000)
    if not page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
        raise ValueError("The hierarchy controls overflow the viewport")
    page.get_by_role("button",name="Reset filters").click()
    follow.check()
    at(broad)
    canvas.press("Home")
    expect(page.locator("#count")).to_have_text(f"{n:,} visible")
    return dict(zoom_k=zoom,auto_k=auto,auto_node=node,support_at_auto=support,first_k=first,
                manual_k=manual,singleton=row,download=manifest["download"],**annotations)


def check(folder,url,*,revision=None,display_only=False,numeric_root=None,xyz=False,hierarchy=None,names=False):
    url=url.rstrip("/")+"/"
    version=revision or "atlas-"+folder.name
    xyz_receipt=read_json(folder/"public-umap-3d-verification.json") if xyz else {}
    # The landing page points at the same pinned files as the existing /all/ route.
    assets=urljoin(url,"all/") if url==PAGES else url
    edition=wait_for_deployment(assets,folder.name,version,xyz_receipt.get("manifest"),hierarchy)
    web=(numeric_root or artifacts(folder))/"release"/"web"
    info=read_json(web/"catalog.json")
    paper_table=web.parent/"tables"/"papers.parquet"
    tree=hierarchy_reference(folder,urljoin(assets,edition["hierarchy"]),info,
                             paper_table=paper_table if names else None) if edition.get("hierarchy") else None
    if names and not tree:raise ValueError("Cluster name checks require a hierarchy release")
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
                if names:
                    expect(page).to_have_url(url)
                    expect(page.locator("#modeLabel")).to_have_text("Multiscale clustering")
                    expect(page.locator("#topicMode")).to_have_value("hierarchy")
                    expect(page.locator("#treeTab")).to_have_attribute("aria-pressed","true")
                    expect(page.locator("#mapLabels button").first).to_be_visible(timeout=45000)
                page.screenshot(path=shots/("mobile.png" if mobile else "desktop.png"),full_page=True)
                preview=check_hover(page,tree,info,web,int(rank[0]),highest,shots) if names and not mobile else None
                groups=check_hierarchy(page,tree,int(rank[0]),highest,mobile,shots) if tree else None
                if preview:groups["hover"]=preview
                ranges = check_publication_dates(page, paper_table)
                for ordinal,paper in ((int(rank[-1]),lowest),(int(rank[0]),highest)):
                    page.get_by_role("searchbox",name="Search papers").fill(paper["id"])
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
                spatial=check_xyz(page,info,read_json(web/"umap3d"/"manifest.json"),highest,mobile,shots,names=names) if xyz else None
                if not mobile:
                    for key in ("pca","shuffle","umap"):
                        page.locator("#projection").select_option(key)
                        expect(page.locator("#layoutScore")).to_contain_text(f"{100*info['recall'][key]:.2f}%",timeout=240000)
                if errors:raise ValueError("Browser errors: "+" / ".join(errors))
                observed=dict(viewport="mobile" if mobile else "desktop",all_points=info["count"],
                              low_id=lowest["id"],high_id=highest["id"],neighbors_per_paper=10,
                              publication_intervals=ranges)
                if spatial:observed["umap_3d"]=spatial
                if groups:observed["hierarchy"]=groups
                verified.append(observed)
            finally:browser.close()
    result=dict(snapshot=folder.name,version=version,url=url,verified_at=now(),layouts=["umap","pca","shuffle"],browser=verified)
    if xyz:
        result.update(xyz_revision=xyz_receipt["revision"],layouts=[*result["layouts"],"umap-3d"])
    if tree:
        result.update(hierarchy_manifest=tree["url"],hierarchy_revision=tree["revision"])
        receipt="public-multiscale-home-verification.json" if names else "public-hierarchy-browser-verification.json"
        save_json(folder/receipt,result)
    elif xyz:
        save_json(folder/"public-umap-3d-browser-verification.json",result)
    else:
        save_json(folder/("public-display-browser-verification.json" if display_only else "public-browser-verification.json"),result)
    return result


def print_result(result):
    """Escape non-ASCII names only in the terminal copy so legacy Windows pipes work."""
    # https://docs.python.org/3/library/json.html#json.dumps
    print(json.dumps(result,ensure_ascii=True))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("snapshot");cli.add_argument("--url",default=PAGES)
    cli.add_argument("--display-only",action="store_true",help="Verify the pinned single-seed edition")
    cli.add_argument("--umap-3d",action="store_true",help="Verify the pinned 3D extension in desktop and touch browsers")
    cli.add_argument("--hierarchy",metavar="MANIFEST_URL",help="Wait for this hierarchy URL and verify the release")
    cli.add_argument("--cluster-names",action="store_true",help="Verify tree search, map labels, membership, zoom and Back")
    cli.add_argument("--artifacts",help="External numeric archive for the 3D extension")
    args=cli.parse_args()
    folder=RESULTS/args.snapshot
    root=None
    if args.umap_3d or args.hierarchy:
        from atlas.umap3d import locations
        load_dotenv(ROOT/".env",override=False)
        folder,root=locations(args.snapshot,args.artifacts)
    display=bool(args.display_only or args.umap_3d or args.hierarchy)
    revision=read_json(folder/"public-display-map-verification.json")["revision"] if display else None
    print_result(check(folder,args.url,revision=revision,display_only=display,numeric_root=root,xyz=args.umap_3d,
                       hierarchy=args.hierarchy,names=args.cluster_names))
