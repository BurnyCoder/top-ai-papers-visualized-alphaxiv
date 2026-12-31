import {Catalog,alphaLink,pool,readPublicationDays,readXYZ} from "./data.js?v=ebe0334fc04a";
import {installDateRange} from "./date-range.js?v=4e2026ccd7d5";
import {Plot,radius} from "./plot.js?v=c48cb13490a0";
import {MapLabels} from "./map-labels.js?v=1ccd1c19c1b2";
import {ClusterTree} from "./cluster-tree.js?v=eb8f3dbfb699";
import {PaperHover} from "./paper-hover.js?v=82fa3c597034";

const el=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString("en-US");
const likeCount=n=>fmt(n)+(n===1?" like":" likes");
const paperCount=n=>fmt(n)+(n===1?" paper":" papers");
function node(tag,text,cls){
  const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;
}
function button(label,cls,click){const b=node("button",label,cls);b.type="button";b.onclick=click;return b;}
function link(label,url){const a=node("a",label,"external");a.href=url;a.target="_blank";a.rel="noopener";return a;}
function option(target,label,value=label){const o=node("option",label);o.value=value;target.append(o);}
async function json(url,options){const r=await fetch(url,options);if(!r.ok)throw Error("Could not load "+url);return r.json();}

function topicStats(topic){
  const stats=node("small",undefined,"topic-stats");
  if(topic.likes===null)stats.textContent="Loading topic totals…";
  else stats.append(node("span",likeCount(topic.likes),"topic-likes")," · "+paperCount(topic.count));
  return stats;
}

// Keep the applied filter when browsing alternatives. Typing still filters the map immediately.
// Keyboard and focus behavior follow https://www.w3.org/WAI/ARIA/apg/patterns/combobox/.
function installTopicMenu(getRanking,onChange,api){
  const picker=el("topicPicker"),input=el("topic"),toggle=el("topicToggle"),list=el("topicOptions");
  const clear={id:null,name:"All topics"};
  let choices=[],active=-1,browsing=false,loadMore;
  // Singleton rows reuse the catalog title. Only request light shards as an option appears.
  const titles=new IntersectionObserver(entries=>{
    for(const {target,isIntersecting} of entries)if(isIntersecting){
      titles.unobserve(target);
      api.paper(Number(target.dataset.leaf)).then(paper=>{
        if(!target.isConnected)return;
        target.querySelector(".topic-name").textContent=paper[2];
        target.setAttribute("aria-label",paper[2]);
      }).catch(()=>{/* Keep the row ID available if metadata is temporarily unavailable. */});
    }
  },{root:list});

  function expand(show){
    list.hidden=!show;
    if(!show)titles.disconnect();
    input.setAttribute("aria-expanded",String(show));
    toggle.setAttribute("aria-expanded",String(show));
    input.removeAttribute("aria-activedescendant");
    active=-1;
  }
  function appendPage(){
    const start=list.children.length,end=Math.min(start+100,choices.length);
    const rows=document.createDocumentFragment();
    for(let i=start;i<end;i++){
      const topic=choices[i],row=node("div");
      if(topic===clear)row.textContent=clear.name;
      else{
        const stats=topicStats(topic);stats.id="topic-stats-"+i;
        row.append(node("span",topic.name,"topic-name"),stats);
        row.setAttribute("aria-label",topic.name);row.setAttribute("aria-describedby",stats.id);
        if(topic.leaf){row.dataset.leaf=topic.id;titles.observe(row);}
      }
      row.id="topic-choice-"+i;row.dataset.index=i;row.setAttribute("role","option");
      row.setAttribute("aria-selected",String(topic===clear?!input.value:topic.name===input.value));
      row.setAttribute("aria-posinset",String(i+1));row.setAttribute("aria-setsize",String(choices.length));
      rows.append(row);
    }
    list.append(rows);
  }
  function open(text=""){
    const query=text.trim().toLowerCase(),ranking=getRanking();
    browsing=!query;
    loadMore=null;
    if(ranking.top){
      // Request only the next page of potentially millions of active clusters.
      loadMore=limit=>{
        const rows=ranking.top(query,limit+1);
        if(rows.length<=limit)loadMore=null;
        choices=rows.slice(0,limit);
        if(browsing)choices.unshift(clear);
      };
      loadMore(100);
    }else{
      const all=[clear,...ranking.rows];
      choices=browsing?all:all.filter(topic=>topic.name.toLowerCase().includes(query));
    }
    titles.disconnect();list.replaceChildren();expand(true);list.scrollTop=0;
    if(choices.length)appendPage();
    else{
      const empty=node("div","No matching topics");
      empty.setAttribute("role","option");empty.setAttribute("aria-disabled","true");list.append(empty);
    }
  }
  function choose(index){
    input.value=choices[index]===clear?"":choices[index].name;expand(false);onChange(choices[index]);
  }
  list.onscroll=()=>{
    if(list.hidden||list.scrollTop+list.clientHeight<list.scrollHeight-32)return;
    if(list.children.length>=choices.length)loadMore?.(choices.length+100);
    if(list.children.length<choices.length)appendPage();
  };
  list.onmousedown=e=>{if(e.target.closest("[data-index]"))e.preventDefault();};
  list.onclick=e=>{
    const row=e.target.closest("[data-index]");
    if(row)choose(Number(row.dataset.index));
  };
  input.onclick=()=>{if(list.hidden)open();};
  input.oninput=()=>{open(input.value);onChange();};
  toggle.onclick=e=>{
    if(list.hidden||!browsing)open();else expand(false);
    if(e.pointerType!=="touch")input.focus({preventScroll:true});
  };
  input.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){
      e.preventDefault();if(list.hidden)open();
      if(!choices.length)return;
      if(active>=0)list.children[active].classList.remove("active");
      if(active===choices.length-1&&e.key==="ArrowDown")loadMore?.(choices.length+100);
      active=Math.max(0,Math.min(choices.length-1,active+(e.key==="ArrowDown"?1:-1)));
      if(active>=list.children.length)appendPage();
      const row=list.children[active];row.classList.add("active");
      input.setAttribute("aria-activedescendant",row.id);row.scrollIntoView({block:"nearest"});
    }else if(!list.hidden&&e.key==="Enter"){
      e.preventDefault();if(active>=0)choose(active);else expand(false);
    }else if(!list.hidden&&(e.key==="Escape"||e.key==="Tab")){
      if(e.key==="Escape")e.preventDefault();expand(false);
    }
  };
  for(const event of ["pointerdown","focusin"])document.addEventListener(event,e=>{
    if(!list.hidden&&!picker.contains(e.target))expand(false);
  });
  input.disabled=false;toggle.disabled=false;
  return {close:()=>expand(false),refresh:()=>{if(!list.hidden)open(browsing?"":input.value);}};
}

async function main(){
  // The home page and /all/ resolve the same edition, including its relative side files.
  const edition=await json("edition.json",{cache:"no-cache"}),base=new URL(edition.base,document.baseURI);
  if(edition.report){el("report").href=edition.report;el("report").textContent="Seed 42 results ↗";}
  const [info,snapshotLikes]=await Promise.all([json(new URL("catalog.json",base)),
    edition.topic_likes?json(new URL(edition.topic_likes,document.baseURI)).catch(()=>null):null]);
  const api=new Catalog(base,info),n=info.count;
  const collections=new Map(info.topics.map(t=>[t[0],t]));
  const duplicateNames=new Map();
  for(const [,name] of info.topics)duplicateNames.set(name,(duplicateNames.get(name)||0)+1);
  const titleFor=g=>{const t=collections.get(g);return t[1]+(duplicateNames.get(t[1])>1?" · group "+g:"");};
  const nameOrder=new Intl.Collator("en");
  el("hub").href=edition.dataset;el("csv").href=new URL("../tables/papers.csv.gz",base);
  el("stamp").textContent=info.date+" snapshot";
  const catalogSummary=fmt(n)+" papers across all subjects, including papers with zero likes.";
  el("subtitle").textContent=catalogSummary;
  if(!edition.hierarchy){
    el("modeLabel").hidden=el("guide").hidden=true;
    document.title="All alphaXiv papers · Paper Atlas";
    document.querySelector("h1").textContent="All alphaXiv papers";
  }
  const originalNote="Neighbors use original title and abstract embeddings. Gray points are unassigned.";
  el("note").textContent=originalNote;
  el("edition").onchange=e=>{location.href=new URL(e.target.value,document.baseURI);};
  for(const a of [0,25,100,400,1600]){
    const sample=node("span",undefined,"size-example"),dot=node("i",undefined,a===0?"hollow":"");
    sample.dataset.likes=a;dot.style.width=(2*radius(a))+"px";dot.setAttribute("aria-hidden","true");sample.append(dot,fmt(a));el("sizeKey").append(sample);
  }
  const allSubjects=[...new Set(info.subject_sets.flat())].sort();
  for(const s of allSubjects)option(el("subject"),s);
  for(const y of info.years.slice().reverse())option(el("year"),y<0?"Unknown":String(y),String(y));
  let plot,rank,layout="umap",baseXY=null,sel=-1,tab="papers",limit=20,displayed=0;
  let matches=null,topicSet=null,tagSet=null,year=null,min=-Infinity,max=Infinity;
  let publicationDays,validDates=["",""],restoringDates=false,semantic;
  let querySeq=0,renderSeq=0,changeLayout=0,timer;
  let queryStatus="";
  // Literal lookup and on-screen visibility never narrow the independent semantic ranking.
  const metadataMatch=i=>(!tagSet||tagSet[plot.tags[i]])&&(year===null||plot.years[i]===year)&&plot.likes[i]>=min&&plot.likes[i]<=max&&
    (!dates.bounded||dates.includes(publicationDays[i]));
  const included=i=>(!matches||matches[i])&&metadataMatch(i);
  const active=i=>included(i)&&(!topicSet||topicSet.has(plot.groups[i]));
  let ranking=null,hierarchy,tree=null;
  let firstTree=true,treeView;
  const trail=[],back=el("branchBack"),clearHighlight=el("clearHighlight");
  const showOthers=el("showOthers");
  const branchCount=()=>plot.context?.count??displayed;
  function topicRanking(){
    if(tree)return tree;
    if(ranking)return ranking;
    // The topic selection narrows the map; the other filters determine comparable totals for every topic choice.
    const saved=snapshotLikes&&!matches&&!tagSet&&year===null&&!dates.bounded&&min===-Infinity&&max===Infinity;
    const pending=!saved&&plot.loaded<n;
    const byId=new Map(info.topics.map(([id,,count,color])=>[id,{id,name:titleFor(id),color,
      count:saved?count:0,likes:pending?null:saved?snapshotLikes[id]:0}]));
    if(!saved&&!pending){
      for(let i=0;i<n;i++)if(included(i)){
        const group=byId.get(plot.groups[i]);group.likes+=plot.likes[i];group.count++;
      }
    }
    const rows=[...byId.values()].sort((a,b)=>b.likes-a.likes||nameOrder.compare(a.name,b.name)||a.id-b.id);
    ranking={rows,byId,pending};
    return ranking;
  }
  const tabVisual=()=>{
    for(const [id,key] of [["treeTab","tree"],["paperTab","papers"],["topicTab","topics"],["semanticTab","semantic"]])
      el(id).setAttribute("aria-pressed",String(tab===key));
    el("treeTab").hidden=!tree;
    el("treePanel").hidden=tab!=="tree";el("semanticPanel").hidden=tab!=="semantic";
    el("side").hidden=tab==="tree"||tab==="semantic";
    if(tab!=="tree")outline.cancel();
  };
  const countText=()=>{
    if(plot.semantic){
      const {count,visible}=plot.semantic;
      el("count").textContent=fmt(count)+(count===1?" match":" matches")+" · "+fmt(visible)+" visible";
      return;
    }
    const branch=plot.context?fmt(branchCount())+" in cluster · ":"";
    el("count").textContent=queryStatus || branch+fmt(displayed)+" visible"+(plot.loaded<n?" · "+fmt(plot.loaded)+" of "+fmt(n)+" loaded":"");
  };
  function filter(topicOnly=false){
    hierarchy?.cancelVisit();
    semantic?.clearPreview();
    const q=el("topic").value.trim().toLowerCase(),s=el("subject").value,y=dates.year;
    tagSet=s?info.subject_sets.map(t=>t.includes(s)):null;year=y===""?null:Number(y);
    min=el("likes").value===""?-Infinity:Number(el("likes").value);
    max=el("maxLikes").value===""?Infinity:Number(el("maxLikes").value);
    if(!topicOnly){ranking=null;outline.invalidate();}
    // Keep at most one saved membership mask. A new branch or the original
    // topics replace the previous selection, even if they share its name.
    if(!tree||tree.branch)plot.retained=null;
    plot.context=showOthers.checked?tree?.branch:null;
    if(tree)displayed=tree.filter(plot,included,q);
    else{
      const exact=info.topics.find(t=>titleFor(t[0]).toLowerCase()===q);
      topicSet=q?new Set(exact?[exact[0]]:info.topics.filter(t=>titleFor(t[0]).toLowerCase().includes(q)).map(t=>t[0])):null;
      displayed=0;
      for(let i=0;i<n;i++){const yes=plot.live[i]&&active(i);plot.visible[i]=yes?1:0;if(yes)displayed++;}
    }
    back.hidden=!trail.length;
    el("clearBranch").hidden=!tree?.branch;
    if(tree?.branch)el("clearBranch").textContent="Within "+tree.branch.name+" ×";
    clearHighlight.hidden=!plot.retained;
    if(plot.retained)clearHighlight.textContent="Highlighted · "+plot.retained.name+
      (plot.retained.count?"":" · no matches")+" ×";
    el("colorKey").textContent=plot.context?"Lighter points belong to other clusters":
      plot.retained?.count?"Teal marks the highlighted cluster":"Color shows topic";
    semantic?.sync(tab==="semantic");
    if(plot.semantic)displayed=plot.semantic.visible;
    plot.upload("visible",plot.visible);labels.update(tree,layout);plot.draw();countText();limit=20;renderList();
    if(!topicOnly)topicMenu.refresh();
  }
  function dismiss(){
    // Retire buttons and in-flight details together, before another result count can become visible.
    renderSeq++;sel=-1;plot.selected=-1;plot.highlight();
    el("side").replaceChildren(node("p",queryStatus || "Loading results…"));
  }
  function reset(){
    clearTimeout(timer);querySeq++;queryStatus="";matches=null;dismiss();
    semantic?.reset();if(tab==="semantic")tab="tree";validDates=["",""];
    for(const id of ["query","topic","subject","year","likes","maxLikes"])el(id).value="";
    dates.reset();outline.clearSearch();outline.invalidate();returnTo(0,"reset");
  }
  async function showQuery(text,ticket){
    try{
      const result=await api.query(text);if(ticket!==querySeq)return;
      queryStatus="";matches=result;dismiss();tab="papers";tabVisual();filter();
    }catch(error){
      if(ticket===querySeq){queryStatus=error.message;dismiss();countText();}
    }
  }
  async function paperButton(i){
    let pid,title,authors,likes;
    if(plot.live[i]){
      [,pid,title,authors]=await api.paper(i);
      likes=plot.likes[i];
    }else{
      // Topic examples and neighbors can be opened before their map tiles arrive.
      ({paper_id:pid,title,authors,likes}=await api.paper(i,"details"));
    }
    const meta=node("small");
    const byline=[authors.slice(0,2).join(", "),pid].filter(Boolean).join(" · ");
    meta.append(node("span",likeCount(likes),"paper-likes")," · "+byline);
    const b=button("","paper-row",()=>selectPaper(i,true));
    b.dataset.row=i;b.append(node("strong",title),meta);
    return b;
  }
  async function pickTopic(g){
    if(tree&&g<n){topicMenu.close();el("topic").value="";filter(true);selectPaper(g,true);return;}
    if(tree&&showOthers.checked){
      // Keep the topic's examples and current resolution available before splitting it.
      el("topic").value="";openCluster(g,undefined,{details:true});return;
    }
    dismiss();
    if(tree){tree.pin(g);el("topic").value="";}
    else el("topic").value=titleFor(g);
    topicMenu.close();tab="topics";tabVisual();filter(true);
  }
  // A result may lie outside the current branch, dates or literal lookup. Save the original
  // selection and the last *applied* interval separately from any invalid draft in the inputs.
  const filterFields=["subject","year","likes","maxLikes","query","dateFrom","dateTo"];
  function snapshot(details=false){
    return {k:tree?.k,branch:tree?.branch?.id??null,topic:el("topic").value,details,
      outline:tab==="tree"?outline.snapshot():null,
      follow:el("followZoom").checked,camera:plot.camera(),layout,tab,sel};
  }
  function leaveSearch(previous){
    if(previous.tab!=="semantic")return;
    previous.search={...semantic.capture(),validDates,matches,retained:plot.retained,
      showOthers:showOthers.checked,showNames:el("showNames").checked,
      fields:Object.fromEntries(filterFields.map(id=>[id,el(id).value]))};
    matches=null;el("query").value=el("topic").value="";plot.retained=null;
    if(previous.search.scope==="catalog"){
      for(const id of ["subject","year","likes","maxLikes"])el(id).value="";
      dates.reset();validDates=["",""];
    }
    if(previous.search.scope!=="branch")tree.pin(null);
    ranking=null;outline.invalidate();
  }
  function restoreSearch(saved){
    clearTimeout(timer);querySeq++;queryStatus="";
    matches=saved.matches;plot.retained=saved.retained;validDates=saved.validDates;
    showOthers.checked=saved.showOthers;el("showNames").checked=saved.showNames;
    for(const id of filterFields)el(id).value=saved.fields[id];
    restoringDates=true;
    [el("dateFrom").value,el("dateTo").value]=validDates;
    el("year").dispatchEvent(new Event("change"));
    if(el("year").value==="custom"&&(validDates[0]!==saved.fields.dateFrom||validDates[1]!==saved.fields.dateTo)){
      el("dateFrom").value=saved.fields.dateFrom;el("dateTo").value=saved.fields.dateTo;
      el("dateFrom").dispatchEvent(new Event("input"));
    }
    restoringDates=false;
  }
  // Split immediately before this node's merge, just as in the saved linkage.
  // https://maplibre.org/maplibre-gl-js/docs/examples/create-and-style-clusters/
  function openCluster(id,row,{paper,details=false}={}){
    // A retained name can be above or below the current resolution.
    const retained=plot.retained?.id===id&&plot.retained.members[row];
    if(queryStatus||row!==undefined&&(!plot.visible[row]||!retained&&(tree?tree.group(row):plot.groups[row])!==id))return;
    const fromTree=!details&&tab==="tree"&&row===undefined;
    if(fromTree&&tree.split===id&&paper===undefined){
      outline.render(tree,{locate:id});plot.frameCluster(displayed,"fit");return;
    }
    const previous=snapshot(details);
    function enter(){
      leaveSearch(previous);
      trail.push(previous);dismiss();topicMenu.close();
      if(tree){tree.pin(id);el("topic").value="";}
      else el("topic").value=titleFor(id);
      if(previous.tab==="tree"&&!details){tab="tree";treeView={locate:id};}
      else tab=tree?.k===n?"papers":"topics";
      tabVisual();el("side").scrollTop=0;filter(true);
      plot.frameCluster(displayed,fromTree||details||previous.search?"fit":"in",row);
      if(paper!==undefined){selectPaper(paper,true);return;}
      if(fromTree){
        el("treeList").querySelector("[aria-current]")?.focus({preventScroll:true});
        // Restoring keyboard focus after Enter is part of navigation. Keep the
        // two new child colors until the reader moves to another row.
        outline.preview.clear();
        if(plot.canvas.getBoundingClientRect().top<0)back.scrollIntoView({block:"start"});
      }else back.focus({preventScroll:true});
    }
    if(tree)hierarchy.navigate(details?tree.k:2*n-id,enter);
    else if(!trail.length||previous.topic!==titleFor(id))enter();
    else plot.frameCluster(displayed,"in",row);
  }
  function returnTo(index,action="back"){
    const previous=trail[index],clear=action!=="back";
    if(!previous&&!clear)return;
    const center=action==="clear"&&tree?.branch&&branchCount()>0;
    function restore(){
      // Measure the innermost branch before filter() changes the foreground.
      if(center)plot.frameCluster(displayed,"center");
      trail.length=index;dismiss();topicMenu.close();
      // Save the exact node before unpinning. Back within a branch restores
      // its parent normally. The last Back restores the overview with a highlight.
      plot.retained=action!=="reset"&&branchCount()&&(clear||previous.branch===null)?tree?.branch:null;
      tree?.pin(clear?null:previous.branch);
      el("topic").value=clear?"":previous.topic;
      // Reveal the exact node once, even when the branch was opened from Topics.
      // Later renders keep the highlight without fighting the reader's scroll.
      treeView={restore:!clear&&previous.outline,locate:plot.retained?.id};
      if(previous?.search&&!clear){restoreSearch(previous.search);tab="semantic";}
      else if(plot.retained)tab="tree";
      else if(previous)tab=previous.search?"tree":previous.tab;
      tabVisual();filter();
      if(previous&&!center){
        if(previous.layout===layout&&previous.camera.spatial===Boolean(plot.spatial))
          plot.restoreCamera(previous.camera);
        else if(previous.search&&!clear)restoreProjection(previous);
        else plot.fitVisible(displayed);
      }
      if(!clear&&previous.sel>=0&&plot.visible[previous.sel])selectPaper(previous.sel);
      if(!clear&&previous.search)semantic.restore(previous.search);
      else if(previous||center)plot.canvas.focus({preventScroll:true});
    }
    // Resume automatic resolution at the retained zoom. A manual cut chosen
    // inside the branch already cleared tree.split and should stay in place.
    const last=trail.at(-1);
    if(previous&&tree&&(!clear||tree.split||last.details&&last.k===tree.k)){
      const k=center&&previous.follow?hierarchy.automatic():previous.k;
      hierarchy.navigate(k,restore,previous.follow);
    }else restore();
  }
  const clearBranch=()=>returnTo(0,"clear");
  back.onclick=()=>returnTo(trail.length-1);
  showOthers.onchange=()=>{
    if(!tree?.branch)return;
    filter(true);
    if(sel>=0&&!plot.visible[sel]){dismiss();renderList();}
  };
  clearHighlight.onclick=()=>{
    plot.retained=null;filter(true);
    plot.canvas.focus({preventScroll:true});
  };
  function topicButton(t){
    const b=button("","topic-row",()=>pickTopic(t.id)),sw=node("i",undefined,"topic-swatch");
    sw.style.background=t.color;b.append(sw,node("span",t.name,"topic-name"),topicStats(t));
    b.dataset.node=t.id;
    return b;
  }
  async function hierarchyList(body){
    const id=tree.branch?.id,slot=tree.slots[id];
    if(id!==undefined&&tree.ids[slot]===id&&branchCount()){
      const cluster=tree.topic(slot);
      const heading=node("h2",cluster.name);heading.dataset.node=cluster.id;
      body.append(heading,topicStats(cluster),
        button("Explore children","smallbtn",()=>openCluster(id)),
        button("Browse matching papers","textbutton",()=>{tab="papers";tabVisual();renderList();}));
      const evidence=tree.names[id]?.evidence;
      if(evidence?.length){
        const namedAt=Math.min(tree.auto,2*n-id-1);
        if(evidence.some(row=>tree.ancestor(row,namedAt)!==id))throw Error("Mismatched topic examples.");
        body.append(node("h3","Papers supporting this name"),
          node("small","Qwen3.5 used examples from this group before filtering. The name may describe only part of a broad group.","paper-meta"),
          ...await Promise.all(evidence.map(paperButton)));
      }else body.append(node("p","Keywords from the papers in this cluster.","paper-meta"));
      return;
    }
    const rows=tree.top(el("topic").value.trim().toLowerCase(),limit+1);
    if(tree.split)body.append(node("h2",tree.branch.name),node("h3","Subclusters by total likes","sectitle"));
    else body.append(node("h3","Topics by total likes","sectitle"));
    if(!rows.length)body.append(node("p","No topics match these filters."));
    const more=rows.length>limit;
    if(more)rows.pop();
    await Promise.all(rows.map(async t=>{if(t.id<n)t.name=(await api.paper(t.id))[2];}));
    for(const t of rows)body.append(topicButton(t));
    if(more)body.append(button("More topics","more",()=>{limit+=40;renderList();}));
  }
  async function renderList(){
    if(sel>=0 || queryStatus || tab==="semantic")return;
    const ticket=++renderSeq,side=el("side"),body=document.createDocumentFragment();
    try{
      if(tab==="tree"&&tree){
        outline.render(tree,{...treeView,retained:plot.retained?.id});treeView=undefined;return;
      }
      if(tab==="topics"&&tree&&tree.k!==n)await hierarchyList(body);
      else if(tab==="topics"&&!tree){
        const topics=topicRanking();
        const g=topicSet?.size===1?[...topicSet][0]:null;
        if(g!==null){
          const heading=node("h2",titleFor(g));heading.dataset.node=g;
          body.append(heading,topicStats(topics.byId.get(g)));
          if(g>=0){
            const chunk=await api.get("clusters/"+info.topic_parts[g]+".json.gz",true),topic=chunk[g];
            body.append(node("p",topic.terms.join(" · "),"paper-meta"),node("h3","Papers supporting this name"));
            const rows=await Promise.all(topic.evidence.map(paperButton));body.append(...rows);
          }
          body.append(button("Browse matching papers","textbutton",()=>{tab="papers";tabVisual();renderList();}));
        }else{
          const eligible=topics.rows.filter(t=>(topics.pending||t.count>0)&&(!topicSet||topicSet.has(t.id)));
          body.append(node("h3",topics.pending?"Loading topic totals…":"Topics by total likes","sectitle"));
          for(const t of eligible.slice(0,limit))body.append(topicButton(t));
          if(!eligible.length)body.append(node("p","No topics match these filters."));
          if(eligible.length>limit)body.append(button("More topics","more",()=>{limit+=40;renderList();}));
        }
      }else if(rank){
        const rows=[];
        const minimum=plot.context?2:1;
        for(let j=0;j<rank.length&&rows.length<limit;j++){const i=rank[j];if(plot.visible[i]>=minimum)rows.push(i);}
        if(!rows.length)body.append(node("p",plot.loaded<n?"Waiting for matching points…":"No papers match these filters."));
        else body.append(...await Promise.all(rows.map(paperButton)));
        if(branchCount()>rows.length)body.append(button("More papers","more",()=>{limit+=20;renderList();}));
      }else body.append(node("p","Loading the paper list…"));
      if(ticket===renderSeq&&sel<0)side.replaceChildren(body);
    }catch(error){if(ticket===renderSeq)side.replaceChildren(node("p",error.message));}
  }
  function paperPath(i,paper){
    const box=node("div"),path=node("div",undefined,"branch-path"),current=tree.group(i);
    const levels=new Map(tree.manifest.presets.filter(p=>p.k<=tree.auto).map(p=>[p.k,p.name]));
    if(!levels.has(tree.k))levels.set(tree.k,tree.k===n?"Paper":"Current");
    for(const [k,name] of [...levels].sort((a,b)=>a[0]-b[0])){
      const id=tree.ancestor(i,k),label=id===i?paper.title:tree.label(id);
      const target=button("", "textbutton",()=>hierarchy.manual(k,id));
      target.dataset.node=id;target.dataset.k=k;
      target.append(node("small",name+" · "+fmt(k)),label);
      if(k===tree.k)target.setAttribute("aria-current","step");
      path.append(target);
    }
    // Frozen neighbors and global sizes are deliberately independent of the visible subset.
    const support=new Map(),size=tree.sizes[tree.slot(i)];
    for(const row of paper.neighbors){
      const group=tree.group(row);support.set(group,(support.get(group)||0)+1);
    }
    const same=support.get(current)||0;
    const explanation=node("p",undefined,"branch-support");
    if(size>1&&Math.max(...support.values())>same)explanation.append(node("strong","Weak match. "));
    explanation.append(paperCount(size)+" in this cluster. "+same+" of "+paper.neighbors.length+
      " closest papers share it across the full catalog.");
    box.append(path,explanation);
    return box;
  }
  async function selectPaper(i,focus=false){
    if(queryStatus)return;
    hierarchy?.cancelVisit();
    if(tab==="semantic"){
      const previous=snapshot();
      previous.paperVisit=true;
      leaveSearch(previous);trail.push(previous);
      tab="papers";tabVisual();filter();
    }
    const ticket=++renderSeq;sel=i;plot.selected=i;tab="papers";tabVisual();
    if(focus&&plot.live[i]&&plot.visible[i]){
      plot.focusPaper(i);
    }else plot.highlight();
    const side=el("side");side.replaceChildren(node("p","Loading paper…"));
    try{
      const paper=await api.paper(i,"details");if(ticket!==renderSeq)return;
      const body=document.createDocumentFragment();
      const heading=node("h2",paper.title);heading.dataset.row=i;
      body.append(button("← Back to results","textbutton",()=>{
        if(trail.at(-1)?.paperVisit){back.click();return;}
        dismiss();renderList();
      }),heading,
        node("p",paper.authors.join(", "),"paper-meta"),node("p",[paper.date,likeCount(paper.likes),paper.paper_id].join(" · "),"paper-meta"),
        link("Open on alphaXiv ↗",alphaLink(paper.paper_id)),node("p",paper.subjects.join(" · "),"paper-meta"),
        tree?paperPath(i,paper):button(titleFor(paper.cluster),"textbutton",()=>pickTopic(paper.cluster)));
      if(!plot.visible[i])body.append(button("Show this paper on the map","textbutton",()=>{reset();selectPaper(i,true);}));
      body.append(node("h3","Abstract"),node("p",paper.abstract||"Title-only record. alphaXiv supplied no abstract.","abstract"),
                  node("h3","Closest papers in the original embeddings"));
      const companion=node("div");body.append(companion);
      side.replaceChildren(body);side.scrollTop=0;
      if(trail.at(-1)?.paperVisit)side.firstChild.focus({preventScroll:true});
      const neighbors=await Promise.all(paper.neighbors.map(paperButton));
      if(ticket===renderSeq)companion.replaceChildren(...neighbors);
    }catch(error){if(ticket===renderSeq)side.replaceChildren(node("p",error.message));}
  }
  // Use the same ID and color as the plotted point, including keyword levels
  // beyond automatic zoom. Unassigned papers share no topic with one another.
  const preview=new PaperHover(()=>{plot.clearHover();outline.preview.clear();});
  function hover(i){
    if(i>=0)outline.preview.clear();
    if(i===plot.hovered)return;
    plot.preview(i);
    if(i<0){outline.stopFollowing();preview.hide();return;}
    const id=plot.nodes[i],name=tree?(id<n?"Individual paper":tree.label(id)):titleFor(id);
    if(tree&&tab==="tree")outline.follow(id);
    const color="rgb("+plot.colors.subarray(i*3,i*3+3)+")";
    preview.show({row:i,id,name,color,likes:likeCount(plot.likes[i]),title:async()=>(await api.paper(i))[2],
      point:plot.project(i),radius:radius(plot.likes[i])});
  }
  const fit=()=>plot.fitVisible(displayed);
  plot=new Plot(el("canvas"),el("overlay"),info,{
    hover,select:selectPaper,fit,zoom:()=>hierarchy?.zoom(),frame:()=>labels.draw()
  });
  const labels=new MapLabels(plot,titleFor,openCluster);
  const outline=new ClusterTree(api,plot,labels,included,id=>{
    if(id>=n)openCluster(id);
    else if(plot.visible[id])selectPaper(id,true);
    else openCluster(tree.parents[id],undefined,{paper:id});
  });
  const dates=installDateRange(()=>{
    if(restoringDates)return;
    validDates=[el("dateFrom").value,el("dateTo").value];
    dismiss();filter();
  },async()=>{
    publicationDays=await readPublicationDays(edition,api);
  });
  const customYear=el("year").querySelector('[value="custom"]');
  if(edition.publication_dates)customYear.disabled=false;
  else customYear.remove();
  const topicMenu=installTopicMenu(topicRanking,choice=>{
    if(tree&&choice){
      if(choice.id!==null){pickTopic(choice.id);return;}
      clearBranch();return;
    }
    dismiss();filter(true);
  },api);
  el("clearBranch").onclick=clearBranch;
  // Show the form with the hierarchy. Large search assets still require a reader action.
  let installingSearch=false;
  async function showSearch(){
    if(installingSearch||semantic||!tree||!edition.semantic)return;
    installingSearch=true;
    try{
      const {installSemantic}=await import("./semantic-ui.js?v=221a4de1be0a");
      if(!tree)return;
      semantic=installSemantic({tree,edition,catalog:api,plot,labels,
        eligible:{includes:metadataMatch,signature:()=>[el("subject").value,year,min,max,...validDates]},
        activate:()=>{
          // A new query in a result's branch supersedes its saved search.
          for(const entry of trail)if(entry.search){delete entry.search;entry.tab="tree";}
          showTab("semantic");
        },refresh:()=>filter(true),
        open:(id,target)=>{
          target.focus({preventScroll:true});
          if(id<tree.n)selectPaper(id,true);else openCluster(id);
        },
        level:k=>hierarchy.manual(k)});
      el("semanticSearch").hidden=false;
    }catch(error){el("cutMessage").textContent="Could not open semantic search. "+error.message;}
    finally{installingSearch=false;}
  }
  function changeCut(next,pick){
    const single=next?.k===n;
    topicMenu.close();
    if(tree!==next)trail.length=0;
    if(tree!==next||single)el("topic").value="";
    tree=next;
    el("semanticSearch").hidden=!tree||!semantic;
    if(tree)showSearch();
    if(!tree){semantic?.reset();if(tab==="semantic")tab="topics";}
    el("modeLabel").textContent=tree?"Multiscale clustering":"Original HDBSCAN topics";
    el("subtitle").textContent=tree?
      fmt(n)+" papers across all subjects. Zoom in for finer topics or select a cluster to explore its branches.":catalogSummary;
    if(tree&&firstTree&&sel<0&&!el("query").value)tab="tree";
    if(tree)firstTree=false;
    if(!tree&&tab==="tree")tab="topics";
    tabVisual();
    el("topic").disabled=el("topicToggle").disabled=single;
    el("topic").placeholder=single?"Use paper search":"All topics";
    el("note").textContent=tree?
      "Zoom adjusts up to "+fmt(tree.auto)+" clusters. Presets and the slider lock the level. Qwen names reflect sampled papers and can be narrow or repeated. Neighbors use title and abstract embeddings.":originalNote;
    if(pick?.visit){pick.visit();return;}
    if(pick!==undefined&&pick>=n){pickTopic(pick);return;}
    filter(true);
    if(sel>=0)selectPaper(sel);
  }
  tabVisual();
  el("plus").onclick=()=>plot.zoom(1.5);el("minus").onclick=()=>plot.zoom(1/1.5);
  el("fit").onclick=fit;
  el("reset").onclick=reset;
  function showTab(next){
    firstTree=false;
    const switching=tab==="semantic"||next==="semantic";
    if(next==="semantic"&&queryStatus){clearTimeout(timer);querySeq++;queryStatus="";}
    if(next==="tree"&&sel>=0)treeView={locate:tree.lowerPairs?sel:tree.base[sel]};
    dismiss();tab=next;tabVisual();
    if(switching)filter(true);else renderList();
  }
  el("semanticTab").onclick=()=>{
    const saved=trail.findIndex(entry=>entry.search);
    if(saved>=0)returnTo(saved);else showTab("semantic");
  };
  el("treeTab").onclick=()=>showTab("tree");
  el("paperTab").onclick=()=>showTab("papers");
  el("topicTab").onclick=()=>showTab("topics");
  el("paperTab").disabled=el("topicTab").disabled=false;
  el("query").oninput=()=>{
    hierarchy?.cancelVisit();
    const ticket=++querySeq,text=el("query").value;
    clearTimeout(timer);queryStatus="Searching the catalog…";dismiss();countText();
    timer=setTimeout(()=>showQuery(text,ticket),180);
  };
  for(const id of ["subject","likes","maxLikes"])el(id).oninput=()=>{dismiss();filter();};
  const dims=el("dimensions"),help=el("viewHelp"),canvas=el("canvas"),planeKeys=canvas.getAttribute("aria-label");
  let xyzPromise,xyz,umapCamera;
  function score(){
    const three=Boolean(plot.spatial),value=three?xyz.manifest.mean_recall:info.recall[layout];
    // Filtering changes visible points. The stored recall still covers the full release.
    const percent=100*value,display=percent>0&&percent<1?percent.toPrecision(3):percent.toFixed(2);
    el("layoutScore").textContent="Full catalog · "+(three?"Exploratory 3D UMAP · seed 42":"Seed 42")+" · "+
      display+"% of the original ten neighbors retained"+(three?" in XYZ.":".");
  }
  function viewControls(){
    const three=Boolean(plot.spatial);
    dims.hidden=!edition.umap3d||el("projection").value!=="umap"||el("projection").disabled;
    el("mode3").disabled=!plot.gl;
    el("mode2").setAttribute("aria-pressed",String(!three));el("mode3").setAttribute("aria-pressed",String(three));
    const keys="3D paper map. Arrow keys rotate, Shift and arrows pan, plus and minus zoom, Home fits visible papers.";
    canvas.setAttribute("aria-label",three?keys:planeKeys);
    help.textContent=dims.hidden?"":!plot.gl?"3D requires WebGL2 in this browser.":three?
      "Drag to rotate. Shift-drag or use two fingers to pan. Scroll or pinch to zoom.":"";
    help.hidden=!help.textContent;
    labels.update(tree,layout);
  }
  async function setDimension(three){
    hierarchy?.cancelVisit();
    const ticket=++changeLayout;
    if(three){
      help.hidden=false;help.textContent="Loading 3D coordinates…";
      try{
        xyzPromise??=readXYZ(new URL(edition.umap3d,document.baseURI),api).catch(error=>{xyzPromise=null;throw error;});
        xyz=await xyzPromise;
      }catch(error){
        if(ticket===changeLayout){
          help.replaceChildren(node("span",error.message),button("Retry 3D","textbutton",()=>setDimension(true)));
        }
        return;
      }
    }
    if(ticket!==changeLayout)return;
    const first=three&&!plot.orbit;
    plot.dimension(three,xyz);
    if(first&&displayed>0&&displayed<n)plot.fitVisible(displayed);
    score();viewControls();
  }
  // A result can be explored in another projection. Restore the original camera only
  // after its coordinates are active, never on a projection the user chose in the meantime.
  async function restoreProjection(previous){
    if(layout!==previous.layout){
      el("projection").value=previous.layout;
      await el("projection").onchange();
    }
    if(tab!=="semantic"||layout!==previous.layout)return;
    if(Boolean(plot.spatial)!==previous.camera.spatial)await setDimension(previous.camera.spatial);
    if(tab==="semantic"&&layout===previous.layout&&Boolean(plot.spatial)===previous.camera.spatial)
      plot.restoreCamera(previous.camera);
  }
  el("mode2").onclick=()=>setDimension(false);el("mode3").onclick=()=>setDimension(true);
  el("projection").onchange=async()=>{
    hierarchy?.cancelVisit();
    const which=el("projection").value,ticket=++changeLayout;
    viewControls();
    try {
      el("layoutScore").textContent="Loading projection…";
      if(!baseXY)baseXY=plot.xy;
      const coords=which==="umap"?baseXY:new Float32Array(2*n);
      if(which!=="umap")await pool(Math.ceil(n/info.point_chunk),async j=>{
        const b=await api.bytes(which+"/"+j+".bin.gz");coords.set(new Float32Array(b.buffer,b.byteOffset,b.byteLength/4),2*j*info.point_chunk);
      });
      if(ticket!==changeLayout)return;
      if(plot.spatial)plot.dimension(false);
      if(layout!==which){
        if(layout==="umap")umapCamera=[plot.cx,plot.cy,plot.scale];
        plot.positions(coords,info.bounds[which]);
        if(which==="umap"&&umapCamera){[plot.cx,plot.cy,plot.scale]=umapCamera;plot.draw();}
      }
      layout=which;score();viewControls();
    }catch(error){if(ticket===changeLayout){el("projection").value=layout;el("layoutScore").textContent=error.message;viewControls();}}
  };
  const ordering=api.bytes("rank.bin.gz").then(b=>{
    rank=new Uint32Array(b.buffer,b.byteOffset,b.byteLength/4);
    if(rank.length!==n)throw Error("Incomplete paper order");plot.ranking(rank);renderList();
  });
  let finished=0;
  await pool(Math.ceil(n/info.point_chunk),async j=>{
    const start=j*info.point_chunk,b=await api.bytes("points/"+j+".bin.gz");
    if(b.byteLength!==Math.min(info.point_chunk,n-start)*24)throw Error("Incomplete map tile");
    plot.put(start,b,active);
    for(let i=start;i<start+b.byteLength/24;i++)displayed+=plot.visible[i];
    countText();if(++finished%5===1)renderList();
  });
  await ordering;
  if(ranking?.pending){ranking=null;topicMenu.refresh();}
  if(edition.hierarchy){
    const {installHierarchy}=await import("./hierarchy.js?v=0ee2b183a81d");
    hierarchy=installHierarchy(edition.hierarchy,api,plot,changeCut);
    await hierarchy.start();
  }
  el("projection").disabled=false;score();viewControls();countText();renderList();
  document.documentElement.dataset.ready="true";
  const shared=location.hash.match(/^#paper=(.*)$/);
  if(shared){const hits=await api.exact(decodeURIComponent(shared[1]));if(hits.length)selectPaper(hits[0],true);}
}
main().catch(error=>{el("count").textContent=error.message;el("side").replaceChildren(button("Retry loading the atlas","more",()=>location.reload()));});
