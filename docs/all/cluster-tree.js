// Indented hierarchy with independent disclosure and map controls. Keep the native
// list/button semantics from https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/.
import {ClusterSearch} from "./cluster-search.js?v=bba085a73bd0";
import {TreePreview} from "./tree-preview.js?v=be5c8500d4c9";

const el=id=>document.getElementById(id);
const fmt=new Intl.NumberFormat("en-US");
const maxDepth=5;

function item(tag,cls,text){
  const node=document.createElement(tag);
  if(cls)node.className=cls;
  if(text!==undefined)node.textContent=text;
  return node;
}

// Keep both units in the accessible name, including for a cluster with no likes.
function statistics(likes,count,leaf){
  const box=item("span","tree-stats");
  const unit=likes===1?" like":" likes",papers=count===1?" paper":" papers";
  box.append(item("strong","tree-likes",fmt.format(likes)),item("span","tree-unit",unit));
  if(!leaf){
    const detail=item("small","tree-papers");
    detail.append(item("span","tree-count",fmt.format(count)),papers);
    box.append(detail);
  }
  box.title=fmt.format(likes)+unit+(leaf?"":" · "+fmt.format(count)+" matching"+papers+" across all branches");
  return box;
}

export class ClusterTree {
  constructor(api,plot,labels,included,activate){
    this.api=api;this.likes=plot.likes;this.included=included;this.activate=activate;
    this.list=el("treeList");this.status=el("treeStatus");this.ticket=0;
    this.preview=new TreePreview(this,plot,labels);
    // Rank siblings and equally close search matches by the same filtered totals.
    this.compare=(a,b)=>this.totals[b]-this.totals[a]||this.counts[b]-this.counts[a]||b-a;
    this.search=new ClusterSearch(this);
    el("treeHome").onclick=()=>{this.clearSearch();this.overview();this.draw();this.list.scrollTop=0;};
    el("treeUp").onclick=()=>{
      this.cancel();
      const previous=this.root;
      this.root=this.tree.parents[previous]||null;
      if(this.root!==null)this.expanded.add(this.root);
      this.draw(previous);
    };
    this.list.onkeydown=event=>this.move(event);
  }
  cancel(){
    this.stopFollowing();
    this.preview.clear();
    this.ticket++;this.status.textContent="";
  }
  clearSearch(){this.cancel();this.search.close();}
  overview(){
    const {manifest,n,roots,first,parents}=this.tree;
    this.root=null;this.expanded=new Set();
    // Reveal the broadest preset and at least one generation in each available root.
    const broad=Math.min(...manifest.presets.map(p=>p.k));
    for(let id=Math.max(first,2*n-broad);id<parents.length;id++)this.expanded.add(id);
    for(const id of roots)if(id>=first)this.expanded.add(id);
  }
  invalidate(){this.dirty=true;}
  snapshot(){
    return {root:this.root,expanded:new Set(this.expanded),scrollTop:this.list.scrollTop,
      search:this.search.snapshot()};
  }
  render(tree,{locate,restore,retained}={}){
    this.cancel();
    if(this.tree!==tree){
      this.search.close();this.tree=tree;this.overview();this.current=null;
      this.counts=new Uint32Array(tree.parents.length);
      this.totals=new Float64Array(tree.parents.length);this.invalidate();
    }
    const current=tree.branch?.id??null;
    const changed=current!==this.current;
    this.current=current;this.retained=retained;this.showOthers=el("showOthers").checked;
    if(restore){
      this.search.close();
      this.root=restore.root;this.expanded=restore.expanded;
      if(restore.search){this.refreshStats();this.search.restore(restore.search,locate);return;}
      this.draw();this.list.scrollTop=restore.scrollTop;
      // A map label can point outside the previously expanded rows.
      if(locate==null||this.scrollToRow(locate))return;
    }else{
      if(changed||locate!==undefined)this.search.close();
      if(changed&&current===null){this.overview();this.list.scrollTop=0;}
    }
    const target=locate??(changed?current:null);
    if(target!==null)this.reveal(target);
    this.draw(target);
  }
  reveal(id,openTarget=true){
    // Recenter deep paths instead of narrowing the text column at every generation.
    const path=[id];
    for(let parent=this.tree.parents[id];parent;parent=this.tree.parents[parent])path.push(parent);
    // Hover needs only the target row. A click also reveals its children.
    const depth=path.length-1,needed=depth+(openTarget&&id>=this.tree.n?1:0);
    this.root=needed>maxDepth?path[2]:null;
    for(const node of path)if((openTarget||node!==id)&&this.tree.children(node))this.expanded.add(node);
  }
  stopFollowing(){
    clearTimeout(this.followTimer);
    this.followed=undefined;
    this.pointRow?.classList.remove("point-hover");this.pointRow=null;
    if(this.extra){
      this.extra.remove();this.extra=null;
      this.list.scrollTop=this.previousScroll;
    }
  }
  follow(id){
    if(this.followed===id)return;
    this.stopFollowing();
    this.followed=id;
    // Only open a hidden path after the pointer settles, at the same delay
    // as the paper title. Keyword searches can also add rows asynchronously.
    const mark=()=>{
      this.pointRow=this.scrollToRow(id);
      this.pointRow?.classList.add("point-hover");
    };
    mark();
    if(this.pointRow)return;
    this.followTimer=setTimeout(()=>{
      if(this.followed!==id)return;
      const {tree,list}=this;
      const unloaded=id<tree.n&&!tree.lowerPairs&&tree.base[id]!==id;
      // Preserve a search, a keyboard user's focused control, and the lazy
      // download boundary when jumping straight to individual papers.
      if(this.search.active||unloaded||list.querySelector(":focus-visible"))this.showMapRow(id);
      else {this.reveal(id,false);this.draw();}
      mark();
    },100);
  }
  showMapRow(id){
    // Keep this read-only preview separate from the ranked search results.
    const leaf=id<this.tree.n,entry=item("li"),row=item("div","tree-row");
    const content=item("span","tree-link"),label=item("span","tree-catalog");
    const name=item("span","tree-name",this.tree.label(id));
    label.append(item("small",null,"From map"),name);
    content.append(label,statistics(leaf?this.likes[id]:this.totals[id],leaf?1:this.counts[id],leaf));
    row.append(content);entry.append(row);entry.dataset.node=id;
    this.previousScroll=this.list.scrollTop;this.extra=entry;
    this.list.prepend(entry);this.list.scrollTop=0;
    if(leaf)this.paperTitle(id,name);
  }
  paperTitle(id,name){
    // Late responses only update the original leaf, even after a new hover.
    this.api.paper(id).then(paper=>{
      name.textContent=paper[2];
      if(this.followed===id&&name.isConnected)this.scrollToRow(id);
    }).catch(()=>{ /* Keep the row ID. */ });
  }
  async choose(id,depth,zoom){
    this.cancel();
    if(!zoom&&this.expanded.has(id)&&depth<maxDepth)this.expanded.delete(id);
    else{
      const ticket=this.ticket;
      // Validate before moving the map. A later collapse, filter or tab change
      // supersedes this action even if the same download completes successfully.
      if(id>=this.tree.n&&!this.tree.children(id)){
        this.status.textContent="Loading finer topics…";
        try{await this.tree.ensureLower();}
        catch{
          if(ticket===this.ticket)this.status.textContent="Could not load this branch. Select it again to retry.";
          return;
        }
        if(ticket!==this.ticket)return;
        this.status.textContent="";
      }
      if(zoom){this.activate(id);return;}
      if(depth===maxDepth)this.reveal(id);
      this.expanded.add(id);
    }
    this.draw(id,true);
  }
  refreshStats(){
    const {tree}=this;
    if(this.dirty||this.lower!==tree.lowerPairs){
      tree.rollup(this.included,this.likes,this.counts,this.totals);
      this.lower=tree.lowerPairs;this.dirty=false;
    }
  }
  siblings(ids,depth){
    // children() returns a view into the stored merge pairs. Sort a copy for display only.
    // https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/TypedArray/subarray
    return Array.from(ids).sort(this.compare).map(id=>this.branch(id,depth));
  }
  draw(target,focus=false){
    const {tree,list}=this;
    this.refreshStats();
    if(this.search.active){this.search.draw(this.list.scrollTop);return;}
    el("treeUp").hidden=this.root===null;
    const roots=this.root===null?tree.roots:[this.root];
    list.replaceChildren(...this.siblings(roots,0));
    if(target!=null)this.scrollToRow(target,focus);
  }
  scrollToRow(target,focus=false){
    const {list}=this;
    const row=list.querySelector('li[data-node="'+target+'"] > .tree-row');
    if(!row)return null;
    // Measure wrapped names and scroll only the list, leaving the map in place.
    // https://developer.mozilla.org/en-US/docs/Web/API/Element/getBoundingClientRect
    const box=row.getBoundingClientRect(),top=box.top-list.getBoundingClientRect().top-list.clientTop;
    if(top<0||top+box.height>list.clientHeight)
      list.scrollTop+=top-Math.max(0,(list.clientHeight-box.height)/2);
    if(focus)row.querySelector("button").focus({preventScroll:true});
    return row;
  }
  branch(id,depth,pattern=null){
    const {tree}=this,leaf=id<tree.n,li=item("li"),row=item("div","tree-row");
    const children=tree.children(id),open=!pattern&&depth<maxDepth&&this.expanded.has(id)&&!!children;
    const label=tree.label(id),count=this.counts[id];
    li.dataset.node=id;li.append(row);
    const slot=tree.slots[id];
    // The full-tree count also covers nearby points outside the current branch.
    if(tree.ids[slot]===id&&(this.showOthers?count:tree.counts[slot])&&(!tree.match||tree.match[slot])){
      row.classList.add("on-map");row.style.setProperty("--color","rgb("+tree.color(id)+")");
    }
    if(leaf)row.append(item("span","tree-leaf"));
    else if(!pattern){
      const toggle=item("button","tree-toggle");
      toggle.type="button";toggle.setAttribute("aria-expanded",String(open));
      toggle.setAttribute("aria-label",(open?"Collapse ":"Expand ")+label);
      toggle.onclick=()=>this.choose(id,depth,false);
      row.append(toggle);
    }
    const link=item("button","tree-link"),name=item("span","tree-name",label);
    link.type="button";link.disabled=!count;
    if(id===this.current)link.setAttribute("aria-current","true");
    // The branch is highlighted in the overview without limiting the papers.
    if(id===this.retained){
      row.classList.add("retained");
      link.append(item("span","tree-unit","Highlighted cluster · "));
    }
    link.onclick=()=>this.choose(id,depth,true);
    const total=statistics(this.totals[id],count,leaf);
    // The single top node is the entire collection, even when the sampled name
    // describes only one field. Keep that name visible with its provenance.
    if(!leaf&&!tree.parents[id]&&tree.roots.length===1){
      const root=item("span","tree-catalog",count===tree.n?"All papers":"All matching papers");
      const sample=item("small",null,"Qwen label · ");
      sample.append(name);root.append(sample);
      link.append(item("i","tree-dot"),root,total);
    }else link.append(item("i","tree-dot"),name,total);
    row.append(link);
    if(pattern){
      // Highlight text nodes only. A matching name can contain literal HTML punctuation.
      const hit=pattern.exec(label);
      name.replaceChildren(label.slice(0,hit.index),item("mark",null,hit[0]),label.slice(hit.index+hit[0].length));
      row.classList.add("tree-result");
      const parent=tree.parents[id],context=parent?tree.label(parent):"Top level";
      const locate=item("button","tree-locate");
      locate.type="button";locate.title="Show in tree · "+context+" · #"+id;
      locate.setAttribute("aria-label","Show "+label+" in tree, "+context+", #"+id);
      locate.id="context-"+id;link.setAttribute("aria-describedby",locate.id);
      locate.append(item("span",null,context),item("span",null,"#"+id));
      locate.onclick=()=>{this.clearSearch();this.reveal(id);this.draw(id,true);};
      row.append(locate);
    }
    if(leaf)this.paperTitle(id,name);
    if(open){
      const group=item("ul");
      group.append(...this.siblings(children,depth+1));
      li.append(group);
    }
    return li;
  }
  move(event){
    // Native Tab/Enter/Space still work. Arrow keys move between visible rows.
    const row=event.target.closest(".tree-row");
    if(!row||!event.key.startsWith("Arrow"))return;
    const toggle=row.querySelector(".tree-toggle"),open=toggle?.getAttribute("aria-expanded")==="true";
    const rows=[...this.list.querySelectorAll(".tree-row")];
    let dest;
    event.preventDefault();
    if(event.key==="ArrowLeft"){
      if(open){toggle.click();return;}
      dest=row.parentElement.parentElement.closest("li")?.firstElementChild;
    }else if(event.key==="ArrowRight"){
      if(!toggle)return;
      if(!open){toggle.click();return;}
      dest=rows[rows.indexOf(row)+1];
    }else dest=rows[rows.indexOf(row)+(event.key==="ArrowDown"?1:-1)];
    dest?.querySelector("button:enabled")?.focus();
  }
}
