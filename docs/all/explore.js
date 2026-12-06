import {Catalog,alphaLink} from "./data.js";
import {Plot,radius} from "./plot.js";

const el=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString("en-US");
const likeCount=n=>fmt(n)+(n===1?" like":" likes");
function node(tag,text,cls){
  const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;
}
function button(label,cls,click){const b=node("button",label,cls);b.type="button";b.onclick=click;return b;}
function link(label,url){const a=node("a",label,"external");a.href=url;a.target="_blank";a.rel="noopener";return a;}
function option(target,label,value=label){const o=node("option",label);o.value=value;target.append(o);}
async function json(url){const r=await fetch(url);if(!r.ok)throw Error("Could not load "+url);return r.json();}
async function pool(count,work) {
  let cursor=0;
  await Promise.all(Array.from({length:Math.min(5,count)},async()=>{while(cursor<count)await work(cursor++);}));
}

// Keep the applied filter when browsing alternatives. Typing still filters the map immediately.
// Keyboard and focus behavior follow https://www.w3.org/WAI/ARIA/apg/patterns/combobox/.
function installTopicMenu(names,onChange){
  const picker=el("topicPicker"),input=el("topic"),toggle=el("topicToggle"),list=el("topicOptions");
  const all=["",...names],label=value=>value||"All topics";
  let choices=[],active=-1,browsing=false;

  function expand(show){
    list.hidden=!show;
    input.setAttribute("aria-expanded",String(show));
    toggle.setAttribute("aria-expanded",String(show));
    input.removeAttribute("aria-activedescendant");
    active=-1;
  }
  function appendPage(){
    const start=list.children.length,end=Math.min(start+100,choices.length);
    const rows=document.createDocumentFragment();
    for(let i=start;i<end;i++){
      const row=node("div",label(choices[i]));
      row.id="topic-choice-"+i;row.dataset.index=i;row.setAttribute("role","option");
      row.setAttribute("aria-selected",String(choices[i]===input.value));
      row.setAttribute("aria-posinset",String(i+1));row.setAttribute("aria-setsize",String(choices.length));
      rows.append(row);
    }
    list.append(rows);
  }
  function open(text=""){
    const query=text.trim().toLowerCase(),selected=input.value;
    browsing=!query;
    if(!browsing)choices=all.filter(name=>label(name).toLowerCase().includes(query));
    else if(selected&&names.includes(selected))choices=["",selected,...names.filter(name=>name!==selected)];
    else choices=all;
    list.replaceChildren();expand(true);list.scrollTop=0;
    if(choices.length)appendPage();
    else{
      const empty=node("div","No matching topics");
      empty.setAttribute("role","option");empty.setAttribute("aria-disabled","true");list.append(empty);
    }
  }
  function choose(index){
    input.value=choices[index];expand(false);onChange();
  }
  list.onscroll=()=>{
    if(!list.hidden&&list.children.length<choices.length&&list.scrollTop+list.clientHeight>=list.scrollHeight-32)appendPage();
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
  return ()=>expand(false);
}

async function main(){
  const edition=await json("edition.json"),base=new URL(edition.base,location.href);
  if(edition.report){el("report").href=edition.report;el("report").textContent="Seed 42 results ↗";}
  const info=await json(new URL("catalog.json",base)), api=new Catalog(base,info),n=info.count;
  const collections=new Map(info.topics.map(t=>[t[0],t]));
  const byPopularity=info.topics.slice().sort((a,b)=>b[2]-a[2]);
  const duplicateNames=new Map();
  for(const [,name] of info.topics)duplicateNames.set(name,(duplicateNames.get(name)||0)+1);
  const titleFor=g=>{const t=collections.get(g);return t[1]+(duplicateNames.get(t[1])>1?" · group "+g:"");};
  el("hub").href=edition.dataset;el("csv").href=new URL("../tables/papers.csv.gz",base);
  el("stamp").textContent=info.date+" snapshot";
  el("subtitle").textContent=fmt(n)+" papers across all subjects, including papers with zero likes.";
  el("note").textContent="Neighbors use original title and abstract embeddings. Gray points are unassigned.";
  el("edition").onchange=e=>{location.href=e.target.value;};
  for(const a of [0,25,100,400,1600]){
    const sample=node("span",undefined,"size-example"),dot=node("i",undefined,a===0?"hollow":"");
    sample.dataset.likes=a;dot.style.width=(2*radius(a))+"px";dot.setAttribute("aria-hidden","true");sample.append(dot,fmt(a));el("sizeKey").append(sample);
  }
  const allSubjects=[...new Set(info.subject_sets.flat())].sort();
  for(const s of allSubjects)option(el("subject"),s);
  for(const y of info.years.slice().reverse())option(el("year"),y<0?"Unknown":String(y),String(y));
  let plot,rank,layout="umap",baseXY=null,sel=-1,tab="papers",limit=20,displayed=0;
  let matches=null,topicSet=null,tagSet=null,year=null,min=-Infinity,max=Infinity;
  let querySeq=0,renderSeq=0,hoverSeq=0,changeLayout=0,hoverTimer,timer;
  let queryStatus="";
  const active=i=>(!matches||matches[i])&&(!topicSet||topicSet.has(plot.groups[i]))&&
    (!tagSet||tagSet[plot.tags[i]])&&(year===null||plot.years[i]===year)&&plot.likes[i]>=min&&plot.likes[i]<=max;
  const tabVisual=()=>{
    el("paperTab").setAttribute("aria-pressed",String(tab==="papers"));el("topicTab").setAttribute("aria-pressed",String(tab==="topics"));
  };
  const countText=()=>{
    el("count").textContent=queryStatus || fmt(displayed)+" visible"+(plot.loaded<n?" · "+fmt(plot.loaded)+" of "+fmt(n)+" loaded":"");
  };
  function filter(){
    const q=el("topic").value.trim().toLowerCase(),s=el("subject").value, y=el("year").value;
    const exact=info.topics.find(t=>titleFor(t[0]).toLowerCase()===q);
    topicSet=q?new Set(exact?[exact[0]]:info.topics.filter(t=>titleFor(t[0]).toLowerCase().includes(q)).map(t=>t[0])):null;
    tagSet=s?info.subject_sets.map(t=>t.includes(s)):null;year=y===""?null:Number(y);
    min=el("likes").value===""?-Infinity:Number(el("likes").value);
    max=el("maxLikes").value===""?Infinity:Number(el("maxLikes").value);
    displayed=0;
    for(let i=0;i<n;i++){const yes=plot.live[i]&&active(i);plot.visible[i]=yes?1:0;if(yes)displayed++;}
    plot.upload("visible",plot.visible);plot.draw();countText();limit=20;renderList();
  }
  function dismiss(){
    // Retire buttons and in-flight details together, before another result count can become visible.
    renderSeq++;sel=-1;plot.selected=-1;plot.highlight();
    el("side").replaceChildren(node("p",queryStatus || "Loading results…"));
  }
  function reset(){
    clearTimeout(timer);querySeq++;queryStatus="";matches=null;dismiss();
    for(const id of ["query","topic","subject","year","likes","maxLikes"])el(id).value="";
    closeTopics();filter();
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
    dismiss();el("topic").value=titleFor(g);closeTopics();tab="topics";tabVisual();filter();
  }
  async function renderList(){
    if(sel>=0 || queryStatus)return;
    const ticket=++renderSeq,side=el("side"),body=document.createDocumentFragment();
    try{
      if(tab==="topics"){
        const g=topicSet?.size===1?[...topicSet][0]:null;
        if(g!==null){
          body.append(node("h2",titleFor(g)),node("p",fmt(collections.get(g)[2])+" papers in the full catalog","paper-meta"));
          if(g>=0){
            const chunk=await api.get("clusters/"+info.topic_parts[g]+".json.gz",true),topic=chunk[g];
            body.append(node("p",topic.terms.join(" · "),"paper-meta"),node("h3","Papers supporting this name"));
            const rows=await Promise.all(topic.evidence.map(paperButton));body.append(...rows);
          }
          body.append(button("Browse matching papers","textbutton",()=>{tab="papers";tabVisual();renderList();}));
        }else{
          for(const [g,,number,color] of byPopularity.filter(t=>!topicSet||topicSet.has(t[0])).slice(0,limit)){
            const b=button("","topic-row",()=>pickTopic(g)),sw=node("i",undefined,"topic-swatch");
            sw.style.background=color;b.append(sw,titleFor(g)+" · "+fmt(number));body.append(b);
          }
          if((topicSet?.size??byPopularity.length)>limit)body.append(button("More topics","more",()=>{limit+=40;renderList();}));
        }
      }else if(rank){
        const rows=[];
        for(let j=0;j<rank.length&&rows.length<limit;j++){const i=rank[j];if(plot.visible[i])rows.push(i);}
        if(!rows.length)body.append(node("p",plot.loaded<n?"Waiting for matching points…":"No papers match these filters."));
        else body.append(...await Promise.all(rows.map(paperButton)));
        if(displayed>rows.length)body.append(button("More papers","more",()=>{limit+=20;renderList();}));
      }else body.append(node("p","Loading the paper list…"));
      if(ticket===renderSeq&&sel<0)side.replaceChildren(body);
    }catch(error){if(ticket===renderSeq)side.replaceChildren(node("p",error.message));}
  }
  async function selectPaper(i,focus=false){
    if(queryStatus)return;
    const ticket=++renderSeq;sel=i;plot.selected=i;tab="papers";tabVisual();
    if(focus&&plot.live[i]&&plot.visible[i]){
      plot.cx=plot.xy[i*2];plot.cy=plot.xy[i*2+1];plot.draw();
    }else plot.highlight();
    const side=el("side");side.replaceChildren(node("p","Loading paper…"));
    try{
      const paper=await api.paper(i,"details");if(ticket!==renderSeq)return;
      const body=document.createDocumentFragment();
      body.append(button("← Back to results","textbutton",()=>{dismiss();renderList();}),node("h2",paper.title),
        node("p",paper.authors.join(", "),"paper-meta"),node("p",[paper.date,likeCount(paper.likes),paper.paper_id].join(" · "),"paper-meta"),
        link("Open on alphaXiv ↗",alphaLink(paper.paper_id)),node("p",paper.subjects.join(" · "),"paper-meta"),
        button(titleFor(paper.cluster),"textbutton",()=>pickTopic(paper.cluster)));
      if(!plot.visible[i])body.append(button("Show this paper on the map","textbutton",()=>{reset();selectPaper(i,true);}));
      body.append(node("h3","Abstract"),node("p",paper.abstract||"Title-only record. alphaXiv supplied no abstract.","abstract"),
                  node("h3","Closest papers in the original embeddings"));
      const companion=node("div");body.append(companion);
      side.replaceChildren(body);side.scrollTop=0;
      const neighbors=await Promise.all(paper.neighbors.map(paperButton));
      if(ticket===renderSeq)companion.replaceChildren(...neighbors);
    }catch(error){if(ticket===renderSeq)side.replaceChildren(node("p",error.message));}
  }
  let previousHover=-1;
  function hover(i,x,y){
    const tip=el("tip");tip.style.left=clamp(x+9,0,Math.max(0,plot.w-250))+"px";tip.style.top=Math.max(0,y-45)+"px";
    if(i===previousHover)return;
    previousHover=i;clearTimeout(hoverTimer);const ticket=++hoverSeq;tip.hidden=true;
    if(i<0)return;
    hoverTimer=setTimeout(async()=>{try{
      const p=await api.paper(i);if(ticket!==hoverSeq)return;
      tip.textContent=p[2]+" · "+likeCount(plot.likes[i]);tip.hidden=false;
    }catch{/* The selected-paper panel provides a retryable metadata lookup. */}},120);
  }
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  plot=new Plot(el("canvas"),el("overlay"),info,{hover,select:selectPaper});
  const closeTopics=installTopicMenu(byPopularity.map(t=>titleFor(t[0])),()=>{dismiss();filter();});
  tabVisual();
  el("plus").onclick=()=>plot.zoom(1.5);el("minus").onclick=()=>plot.zoom(1/1.5);
  el("fit").onclick=()=>{
    if(!displayed||displayed===n){plot.fit();return;}
    let x=Infinity,X=-Infinity,y=Infinity,Y=-Infinity;
    for(let i=0;i<n;i++)if(plot.visible[i]){x=Math.min(x,plot.xy[2*i]);X=Math.max(X,plot.xy[2*i]);y=Math.min(y,plot.xy[2*i+1]);Y=Math.max(Y,plot.xy[2*i+1]);}
    plot.fit([x,X,y,Y]);
  };
  el("reset").onclick=reset;
  el("paperTab").onclick=()=>{dismiss();tab="papers";tabVisual();renderList();};
  el("topicTab").onclick=()=>{dismiss();tab="topics";tabVisual();renderList();};
  el("query").oninput=()=>{
    const ticket=++querySeq,text=el("query").value;
    clearTimeout(timer);queryStatus="Searching the catalog…";dismiss();countText();
    timer=setTimeout(()=>showQuery(text,ticket),180);
  };
  for(const id of ["subject","year","likes","maxLikes"])el(id).oninput=()=>{dismiss();filter();};
  function score(){el("layoutScore").textContent="Seed 42 · "+(100*info.recall[layout]).toFixed(2)+"% of the original ten neighbors retained.";}
  el("projection").onchange=async()=>{
    const which=el("projection").value,ticket=++changeLayout;
    try {
      el("layoutScore").textContent="Loading projection…";
      if(!baseXY)baseXY=plot.xy;
      const coords=which==="umap"?baseXY:new Float32Array(2*n);
      if(which!=="umap")await pool(Math.ceil(n/info.point_chunk),async j=>{
        const b=await api.bytes(which+"/"+j+".bin.gz");coords.set(new Float32Array(b.buffer,b.byteOffset,b.byteLength/4),2*j*info.point_chunk);
      });
      if(ticket!==changeLayout)return;
      layout=which;plot.positions(coords,info.bounds[which]);score();
    }catch(error){if(ticket===changeLayout){el("projection").value=layout;el("layoutScore").textContent=error.message;}}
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
  await ordering;el("projection").disabled=false;score();countText();renderList();
  document.documentElement.dataset.ready="true";
  const shared=location.hash.match(/^#paper=(.*)$/);
  if(shared){const hits=await api.exact(decodeURIComponent(shared[1]));if(hits.length)selectPaper(hits[0],true);}
}
main().catch(error=>{el("count").textContent=error.message;el("side").replaceChildren(button("Retry loading the atlas","more",()=>location.reload()));});
