// The static and local viewers use identical controls. Only the search form can authorize
// a new query. Index preparation, pagination, filtering and map changes never opt in.
import {SemanticClient} from "./semantic-client.js?v=e36fb3f0aed3";
import {semanticDisplay} from "./semantic-display.js?v=f0c84956fc0b";
import {setupConnection} from "./semantic-providers.js?v=31bfeff5ba14";

const el=id=>document.getElementById("semantic"+id);
const value=id=>el(id).value;
const label=id=>el(id).selectedOptions[0].textContent;
const size=bytes=>bytes>=1e9?(bytes/1e9).toFixed(2)+" GB":Math.ceil(bytes/1e6)+" MB";
const selection=()=>({model:value("Model"),precision:value("Precision")});
const pageSizes=()=>({paper:3,cluster:5,related:10});
function limit(id){
  const field=el(id);
  return Number(field.checkValidity()?field.value:field.defaultValue);
}
const maps=()=>({display:value("Display"),matches:value("Matches"),
  papers:limit("Papers"),clusters:limit("Clusters")});

export function installSemantic({tree,edition,catalog,plot,labels,eligible,activate,refresh,open,level}){
  const form=el("Form"),status=el("Status"),files=el("Files"),toggle=el("Toggle");
  let task,generation=0,infoGeneration=0,ready=false,authorized=false;
  let query="",key="",pages=pageSizes(),active=false;
  const client=new SemanticClient({tree,edition,catalog,onProgress:text=>{if(task)status.textContent=text;}});
  const display=semanticDisplay({tree,catalog,plot,labels,open,more,levels:branch=>{
    if(branch)level(2*tree.n-tree.branch.id-1);
    else{el("View").value="grouped";settings();}
  }});
  const options=()=>({mode:value("Mode"),view:value("View"),centroid:value("Centroid"),scope:value("Scope")});
  function signature(){
    const {scope,mode,view,centroid}=options();
    return JSON.stringify([scope,mode,view,centroid,scope==="branch"?tree.branch?.id:null,
      view==="current"?tree.k:null,scope==="catalog"?null:eligible.signature()]);
  }
  function busy(b){
    el("Cancel").hidden=!b;
    el("Submit").disabled=b||!ready||(value("Model")==="openai"&&!authorized);
    for(const id of ["Download","Remove","Files"])el(id).disabled=b||!ready;
    el("Panel").setAttribute("aria-busy",String(b));
  }
  function stop(){
    // Aborting a fetch need not prevent already-completed callbacks from arriving.
    // Retire the ticket as well. https://developer.mozilla.org/en-US/docs/Web/API/AbortController
    ++generation;
    if(task){task.abort();client.cancel();task=null;}
    busy(false);
  }
  function notice(text="",error=false){
    status.textContent=text;
    status.classList.toggle("semantic-error",error);
    el("Compact").hidden=!error||value("Precision")!=="full";
    el("Retry").hidden=!error;
  }
  async function checkIndex(){
    const ticket=++infoGeneration,{model,precision}=selection();
    ready=false;busy(Boolean(task));el("Download").hidden=el("Remove").hidden=true;
    el("Local").hidden=precision!=="full";
    el("Connection").hidden=model!=="openai";
    el("Destination").textContent=model==="openai"?"You pay through your selected connection.":"Your query stays on this device.";
    el("Submit").textContent=model==="openai"?"Paid search":"Search";
    el("Size").textContent="Checking index…";
    try{
      const {bytes,cached,modelBytes}=await client.info({model,precision});
      if(ticket!==infoGeneration)return;
      const details=[size(bytes)+" index"+(cached>=bytes?" installed":cached?" · "+size(cached)+" saved":"")];
      if(modelBytes)details.push("~"+size(modelBytes)+" model + ~30 MB runtime on first use");
      if(cached<bytes)details.push("Search downloads missing files");
      details.push(precision==="full"?"Full scan per query":"Approximate ranking");
      el("Size").textContent=details.join(" · ");
      el("Download").textContent=cached?"Resume download":"Download index";
      el("Download").hidden=cached>=bytes;
      el("Remove").hidden=!cached;
      ready=true;busy(Boolean(task));
    }catch(error){
      if(ticket!==infoGeneration)return;
      el("Size").textContent="Index unavailable.";
      notice(error.message,true);
    }
  }
  function clear(message="Describe an idea and press Search to find the closest papers and clusters."){
    stop();notice();query=key="";
    display.empty(message);
  }
  function switchIndex(){
    clear();files.value="";
    refresh();checkIndex();
  }
  async function run(kind,explicit=false){
    stop();
    const ticket=generation;
    task=new AbortController();
    const params={...selection(),signal:task.signal};
    busy(true);
    el("Cancel").textContent=kind==="download"?"Pause":"Cancel";
    notice(kind==="remove"?"Removing index…":"Checking search files…");
    try{
      if(kind==="remove")await client.remove(params);
      else if(kind!=="search")await client.prepare({...params,files:kind==="local"?files.files:undefined});
      else{
        const {scope,view,mode,centroid}=options(),map=maps(),mask=new Uint8Array(tree.n);
        const branch=scope==="branch"?tree.branch:null;
        if(scope==="catalog")mask.fill(1);
        else for(let i=0;i<tree.n;i++)mask[i]=eligible.includes(i)&&(!branch||branch.members[i])?1:0;
        key=signature();
        const result=await client.search({...params,query,mask,branch:branch?.id??null,cut:tree.k,mode,view,centroid,
          explicit,paperLimit:Math.max(pages.paper,map.papers),clusterLimit:Math.max(pages.cluster,map.clusters),
          relatedLimit:pages.related});
        if(ticket!==generation)return;
        // A live date or scope edit must not interrupt a still-running authorized request.
        // Finish that request once and then use the cached query for the updated mask.
        const latest=maps(),needsMore=latest.papers>map.papers&&result.papers.length<Math.min(latest.papers,result.paperCount)||
          latest.clusters>map.clusters&&result.clusters.length<Math.min(latest.clusters,result.clusterCount);
        if(active&&(signature()!==key||needsMore)){
          task=null;
          if(explicit)checkIndex();
          run("search");return;
        }
        const description=[label("Model"),label("Precision"),label("Scope"),label("Mode")].join(" · ");
        display.show({query,mask,result,description,mode,view,pages,map:latest});
        if(active)refresh();
        if(explicit&&active)el("Tab").scrollIntoView({block:"nearest"});
      }
      if(ticket!==generation)return;
      notice(kind==="search"?"":kind==="remove"?"Index removed.":kind==="local"?"Local files verified.":"Index ready.");
    }catch(error){
      if(ticket!==generation)return;
      if(kind==="search"){
        display.empty("Search did not finish. Check the message above the map.");
        query=key="";refresh();
      }
      notice(error.message,true);
    }finally{
      if(ticket===generation){
        task=null;busy(false);
        if(kind!=="search"||explicit)checkIndex();
      }
    }
  }
  function explain(){
    const text={combined:"Combines the overall and closest-paper ranks with equal weight.",
      closest:"Ranks clusters by the average similarity of up to four closest eligible papers.",
      overall:"Ranks clusters by the similarity of their average paper vector."};
    el("Centroid").disabled=value("Mode")==="closest";
    el("Explanation").textContent=text[value("Mode")]+
      " Map counts apply independently of list length. A paper in multiple matches counts once.";
  }
  function settings(){
    explain();
    if(!active)return;
    if(query&&!task&&key!==signature()){
      pages=pageSizes();
      display.empty("Updating results…");
      run("search");
    }
    refresh();
  }
  function more(kind){
    if(!display.current||task)return;
    pages[kind]+=10;
    const previous=display.current;
    if(kind!=="related"&&previous.result[kind+"s"].length>=Math.min(pages[kind],previous.result[kind+"Count"])){
      display.show(previous);refresh();
    }else run("search");
  }
  function mapChange(){
    if(!display.current||task)return;
    const current=display.current,map=maps(),result=current.result;
    if(!el("Papers").checkValidity()||!el("Clusters").checkValidity())return;
    if(result.papers.length<Math.min(map.papers,result.paperCount)||result.clusters.length<Math.min(map.clusters,result.clusterCount))
      run("search");
    else{current.map=map;refresh();}
  }
  function setOpen(show){
    // https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/
    toggle.setAttribute("aria-expanded",String(show));el("Search").hidden=el("Tab").hidden=!show;
  }
  function reset(){
    clear();setOpen(false);form.reset();files.value="";
    for(const id of ["Mode","View","Centroid","Display","Matches"])el(id).selectedIndex=0;
    for(const id of ["Papers","Clusters"])el(id).value=el(id).defaultValue;
    el("Settings").open=false;explain();client.clear();++infoGeneration;
  }
  el("Connection").addEventListener("connectionchange",event=>{
    authorized=event.detail.authorized;
    // Permission belongs to one connection. A later sign-in cannot inherit a pending submit.
    if(!authorized&&task&&value("Model")==="openai")el("Cancel").click();
    busy(Boolean(task));
  });
  setupConnection(el("Connection"));
  toggle.onclick=()=>{
    if(!el("Search").hidden){clear();setOpen(false);activate(false);return;}
    clear();setOpen(true);activate(true);checkIndex();el("Query").focus();
  };
  form.onsubmit=event=>{
    event.preventDefault();
    if(!ready||task||el("Submit").disabled)return;
    const text=value("Query").trim();
    if(!text){el("Query").focus();notice("Enter a question or research idea.");return;}
    clear("Searching…");pages=pageSizes();activate(true);query=text;run("search",true);
  };
  el("Cancel").onclick=()=>{
    stop();query=key="";display.empty("Search canceled.");refresh();
    notice(value("Model")==="openai"?"Canceled. A paid request already sent may still be charged.":
      "Canceled. Verified index files can be reused.");checkIndex();
  };
  el("Retry").onclick=()=>{notice();checkIndex();};
  el("Compact").onclick=()=>{el("Precision").value="compressed";switchIndex();};
  el("Download").onclick=()=>run("download");
  el("Remove").onclick=()=>{clear();files.value="";refresh();run("remove");};
  files.onchange=()=>{if(files.files.length){clear();refresh();run("local");}};
  el("Model").onchange=el("Precision").onchange=switchIndex;
  for(const id of ["Scope","Mode","View","Centroid"])el(id).onchange=settings;
  for(const id of ["Display","Matches","Papers","Clusters"])el(id).onchange=mapChange;
  explain();
  return {
    reset,clearPreview:display.clearPreview,
    sync(enabled){
      active=enabled;
      if(active&&query&&!task&&signature()!==key){
        pages=pageSizes();display.empty("Updating results…");run("search");
      }
      if(active&&display.current)display.current.map=maps();
      display.apply(active,JSON.stringify([eligible.signature(),tree.branch?.id,
        document.getElementById("query").value,document.getElementById("topic").value]));
    },
    capture(){
      const saved={...display.capture(),scope:value("Scope")};
      setOpen(false);
      return saved;
    },
    restore(saved){setOpen(true);display.restore(saved);},
  };
}
