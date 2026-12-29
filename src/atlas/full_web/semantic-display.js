// Result rows and transient map marks share IDs, never the map's visibility as a scoring filter.
const el=id=>document.getElementById(id);
const fmt=value=>value.toLocaleString("en-US");
const score=value=>Number.isFinite(value)?value.toFixed(3):"unavailable";
function node(tag,text,cls){
  const item=document.createElement(tag);
  if(text!==undefined)item.textContent=text;
  if(cls)item.className=cls;
  return item;
}
function button(text,cls,action){
  const b=node("button",text,cls);
  b.type="button";b.onclick=action;return b;
}

// Each subtree is a contiguous range in the existing depth-first leaf order.
// Fill a union, then intersect once with eligibility. A paper in multiple hits counts once.
function markResults(tree,plot,mask,result,{display,matches,papers,clusters}){
  const n=tree.n,rows=matches==="clusters"?[]:result.papers.slice(0,papers).map(hit=>hit.id);
  const membership=new Uint8Array(n),order=tree.leaves.rows;
  if(matches!=="papers")for(const {id} of result.clusters.slice(0,clusters)){
    const {start,end}=tree.interval(id);
    membership.fill(1,start,end);
  }
  for(const id of rows)membership[order[id]]=1;
  let count=0,visible=0;
  for(let i=0;i<n;i++){
    const hit=mask[i]&&membership[order[i]];
    plot.visible[i]=hit?2:display==="highlight"&&plot.visible[i]?1:0;
    if(hit)count++;
    if(plot.visible[i])visible++;
  }
  plot.semantic={rows,count,visible};
  el("colorKey").textContent=matches==="papers"?"Rings mark individual paper matches":
    matches==="clusters"?"Teal marks eligible papers in matching clusters":"Teal marks cluster matches · rings mark individual papers";
}

export function semanticDisplay({tree,catalog,plot,labels,open,more,levels}){
  const panel=el("semanticPanel");
  let current,original,preview,temporary;

  // Temporarily reveal eligible rows outside the saved filters or a Matches only overlay.
  // Keep the original map mask available so leaving the result restores it exactly.
  function clearPreview(){
    if(!preview)return;
    preview.classList.remove("point-hover");preview=null;
    plot.semanticPaper=undefined;
    labels.previewBranch(null);plot.previewBranch(null);
    if(temporary){
      plot.visible.set(temporary);temporary=null;
      plot.upload("visible",plot.visible);plot.draw();
    }
    plot.highlight();
  }
  function locate(row,id,example){
    if(preview===row)return;
    clearPreview();plot.clearHover();
    preview=row;row.classList.add("point-hover");
    // Keep an eligible example in view even if the whole cluster is beyond the camera.
    plot.semanticPaper=id<tree.n?id:example;
    if(id<tree.n){
      plot.highlight();
    }else{
      const range=tree.interval(id);
      if(current.map.display==="only"||row.dataset.outside==="true"){
        temporary=plot.visible.slice();
        for(let i=0;i<tree.n;i++)if(current.mask[i]&&range.rows[i]>=range.start&&range.rows[i]<range.end)plot.visible[i]=2;
        plot.upload("visible",plot.visible);plot.draw();
      }
      plot.previewBranch(range);plot.highlight();labels.previewBranch(id,tree.label(id));
    }
  }

  function rowFor(id,title,info,outside,example){
    const item=node("li",undefined,"semantic-item"),row=node("div",undefined,"semantic-row");
    item.dataset.result=id;
    const target=button("", "semantic-open",()=>{clearPreview();open(id,target);});
    target.append(title,info);
    if(outside){
      row.dataset.outside="true";
      target.append(node("small",id<tree.n?"Outside current map filters or branch":"Includes papers outside this map selection","semantic-outside"));
    }
    const show=()=>locate(row,id,example);
    const inspect=button("◎","semantic-preview",()=>{
      if(preview===row){clearPreview();return;}
      show();
      if(matchMedia("(max-width:630px)").matches)plot.canvas.scrollIntoView({block:"center"});
    });
    inspect.setAttribute("aria-label","Preview "+(id<tree.n?"paper":"cluster")+" on map");
    inspect.title="Preview on map";
    row.onpointerenter=event=>{if(event.pointerType!=="touch")show();};
    row.onpointerleave=event=>{if(event.pointerType!=="touch"&&preview===row)clearPreview();};
    target.onfocus=show;
    row.onfocusout=()=>{if(preview===row)clearPreview();};
    row.append(target,inspect);item.append(row);return item;
  }
  function paper({id,score:value},rank){
    const title=node("strong","Paper #"+id),info=node("small");
    const prefix=rank?fmt(rank)+". ":"";
    info.textContent=value===undefined?"":score(value)+" similarity";
    catalog.paper(id).then(([,pid,name])=>{
      title.textContent=prefix+name;
      info.textContent=[info.textContent,pid].filter(Boolean).join(" · ");
    }).catch(()=>{title.textContent=prefix+"Paper #"+id+" · title unavailable";});
    return rowFor(id,title,info,!original[id]);
  }
  function cluster(hit,rank){
    const {id,examples,related,count,total,overallRank,closestRank}=hit;
    const parent=tree.parents[id],title=node("strong",(rank?fmt(rank)+". ":"")+tree.label(id)),info=node("small");
    const path=(parent?tree.label(parent)+" › ":"")+"#"+id;
    const kind=current.mode==="combined"?"fusion score":"similarity";
    info.append(path,node("br"),fmt(count)+" of "+fmt(total)+" eligible · "+score(hit.score)+" "+kind,
      node("br"),"Overall "+(overallRank?"#"+fmt(overallRank):"unavailable")+" · Closest papers #"+fmt(closestRank));
    const range=tree.interval(id);
    const outside=current.visibleCounts[range.end]-current.visibleCounts[range.start]<count;
    const item=rowFor(id,title,info,outside,examples[0]);
    // Native disclosures keep extending a group separate from navigating to its branch.
    // https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details
    const evidence=node("details",undefined,"semantic-evidence");
    evidence.append(node("summary",examples.length===1?"1 supporting paper":examples.length+" supporting papers"));
    evidence.ontoggle=()=>{
      if(!evidence.open||evidence.children.length>1)return;
      const list=node("ol");
      for(const row of examples)list.append(paper({id:row}));
      evidence.append(list);
    };
    item.append(evidence);
    if(related?.length){
      const details=node("details",undefined,"semantic-related"),list=node("ol");
      const size=hit.relatedCount??related.length;
      details.append(node("summary",fmt(size)+(size===1?" related cluster":" related clusters")),list);
      for(const child of related)list.append(cluster(child));
      if(size>related.length)details.append(button("More related clusters","textbutton",()=>more("related")));
      item.append(details);
    }
    return item;
  }
  function section(key,label,render){
    const result=current.result,shown=result[key+"s"].slice(0,current.pages[key]),total=result[key+"Count"];
    const box=node("details",undefined,"semantic-section"),list=node("ol");
    box.open=true;
    box.append(node("summary",label+" · "+fmt(total)),list);
    shown.forEach((hit,i)=>list.append(render(hit,i+1)));
    if(total>shown.length)box.append(button("More "+label.toLowerCase(),"more",()=>more(key)));
    if(!total&&key==="cluster"){
      if(current.view==="current"){
        box.append(node("p",tree.k===tree.n?"Each paper stands alone at this resolution.":"No eligible clusters at this resolution."),
          button("Search all levels","textbutton",()=>levels(false)));
        if(tree.branch&&tree.k<2*tree.n-tree.branch.id-1)
          box.append(button("Use branch level","textbutton",()=>levels(true)));
      }else box.append(node("p","No clusters have a defined score in this selection."));
    }
    return box;
  }
  function render(){
    const {query,result,description}=current;
    const previous=panel.scrollTop;
    const expanded=new Set([...panel.querySelectorAll(".semantic-item > details[open]")].map(d=>d.parentElement.dataset.result+":"+d.className));
    const collapsed=[...panel.querySelectorAll(".semantic-section")].map(d=>!d.open);
    panel.replaceChildren(node("h2","“"+query+"”"),node("p",description,"semantic-byline"));
    if(!result.paperCount)panel.append(node("p","No eligible papers. Widen your search scope or adjust your filters."));
    else{
      panel.append(section("paper","Papers",paper),section("cluster","Clusters",cluster),
        node("p","Similarity measures closeness to your question. A high rank does not guarantee a relevant answer.","semantic-byline"));
    }
    for(const d of panel.querySelectorAll(".semantic-item > details"))
      d.open=expanded.has(d.parentElement.dataset.result+":"+d.className);
    panel.querySelectorAll(".semantic-section").forEach((d,i)=>{if(collapsed[i])d.open=false;});
    panel.scrollTop=previous;
  }
  function apply(enabled,signature){
    plot.semantic=null;
    if(!enabled||!current)return;
    // An empty mask deliberately bypasses index and hierarchy downloads. No leaf order
    // exists yet when it is the very first query in a session.
    if(!current.result.paperCount){
      if(current.needsRender)render();
      current.needsRender=false;
      if(current.map.display==="only")plot.visible.fill(0);
      if(current.map.display!=="preview")plot.semantic={rows:[],count:0,visible:plot.visible.reduce((n,v)=>n+Boolean(v),0)};
      return;
    }
    if(current.needsRender||current.signature!==signature){
      original=plot.visible.slice();
      // Prefix counts in tree order let repeated labels and overlapping results be checked by ID.
      const counts=new Uint32Array(tree.n+1),order=tree.leaves.rows;
      for(let i=0;i<tree.n;i++){
        if(tree.branch&&!tree.branch.members[i])original[i]=0;
        if(original[i]&&current.mask[i])counts[order[i]+1]=1;
      }
      for(let j=1;j<=tree.n;j++)counts[j]+=counts[j-1];
      current.visibleCounts=counts;
      render();current.needsRender=false;current.signature=signature;
    }
    if(current.map.display!=="preview")markResults(tree,plot,current.mask,current.result,current.map);
  }
  function empty(message){
    clearPreview();current=original=null;
    panel.replaceChildren(node("p",message));
  }
  return {
    apply,clearPreview,empty,
    show(data){current={...data,needsRender:true};},
    get current(){return current;},
    capture(){return {scroll:panel.scrollTop,target:document.activeElement,pageScroll:window.scrollY};},
    restore({scroll,target,pageScroll}){
      // Avoid losing the user's place to the browser's default focus scrolling.
      // https://developer.mozilla.org/en-US/docs/Web/API/HTMLElement/focus
      window.scrollTo(0,pageScroll);
      panel.scrollTop=scroll;
      if(panel.contains(target))target.focus({preventScroll:true});
      clearPreview();
    }
  };
}
