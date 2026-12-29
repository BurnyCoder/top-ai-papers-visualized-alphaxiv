import {readHierarchy} from "./hierarchy-data.js?v=ea169852ede8";

const el=id=>document.getElementById(id);
const fmt=k=>k.toLocaleString("en-US");
const caption=k=>fmt(k)+(k===1?" cluster":" clusters");

// Keep the first published partition one click away, even if the naming pilot
// selects a coarser automatic limit. This shortcut never raises the zoom cap.
export function addPresets(select,{presets,auto_k,count}){
  for(const {name,k} of presets)select.add(new Option(name+" · "+fmt(k),k));
  if(auto_k<100000&&count>100000&&!presets.some(p=>p.k===100000))
    select.add(new Option("100,000 · Manual",100000));
  if(!presets.some(p=>p.k===count))select.add(new Option("Individual papers",count));
}

// Keep the resolution control separate from the viewer's filters. No intermediate state
// becomes a live cut until all its resources have arrived and passed validation.
export function installHierarchy(url,api,plot,changed){
  const mode=el("topicMode"),preset=el("preset"),follow=el("followZoom");
  const slider=el("resolution"),count=el("cutCount"),message=el("cutMessage"),retry=el("retryCut");
  const n=api.info.count;
  let tree,min,broad,span,desired,timer,generation=0,visiting=false;
  const clamp=k=>Math.max(min,Math.min(n,k));
  // With fixed positions, doubling screen scale reduces the visible plane area fourfold.
  const automatic=()=>Math.min(tree.auto,Math.max(broad,Math.round(broad*plot.zoomRatio()**2)));
  function preview(k){
    preset.value=[...preset.options].some(o=>o.value===String(k))?String(k):"";
    count.value=k;
    slider.value=span?Math.round(slider.max*Math.log(k/min)/span):0;
    slider.setAttribute("aria-valuetext",caption(k));
  }
  function status(text="",again=null){
    message.textContent=text;retry.hidden=!again;retry.onclick=again;
  }
  function cancel(){
    generation++;clearTimeout(timer);status();visiting=false;
  }
  // A click can require the lower tree. Keep the current branch, controls and
  // camera intact until the requested split is verified and still wanted.
  function cancelVisit(){
    if(!visiting)return;
    cancel();desired=tree.k;preview(tree.k);
  }
  async function apply(k,ticket,pick){
    try{
      if(k!==tree.k){
        if(k>tree.auto&&k<n&&!tree.words)status("Loading finer topics…");
        await tree.prepare(k);
        if(ticket!==generation)return;
        tree.cut(k);
      }
      if(ticket!==generation)return;
      status();el("activeCut").textContent=caption(k);
      visiting=false;
      if(pick?.visit)follow.checked=pick.follow;
      changed(tree,pick);
    }catch(error){
      if(ticket!==generation)return;
      if(tree.k)preview(tree.k);
      desired=tree.k;
      status(error.message,()=>schedule(k,0,pick));
    }
  }
  function schedule(k,delay=0,pick){
    cancel();desired=k;preview(k);visiting=Boolean(pick?.visit);
    const ticket=generation;
    if(delay)timer=setTimeout(()=>apply(k,ticket,pick),delay);
    else return apply(k,ticket,pick);
  }
  function manual(k,pick,delay=0){
    follow.checked=false;
    schedule(clamp(k),delay,pick);
  }
  function zoom(){
    if(!tree||(visiting&&retry.hidden)||mode.value==="original"||!follow.checked)return;
    const k=automatic();
    if(k!==desired)schedule(k,90);
  }
  follow.onchange=()=>{
    if(follow.checked)schedule(automatic());
    else if(tree.k){cancel();desired=tree.k;preview(tree.k);}
  };
  preset.onchange=()=>{if(preset.value)manual(Number(preset.value));};
  // Log position gives broad fields and very fine splits usable travel on the same slider.
  // https://www.w3.org/WAI/ARIA/apg/patterns/slider/
  slider.oninput=()=>manual(Math.round(min*Math.exp(span*slider.value/slider.max)),undefined,80);
  slider.onkeydown=e=>{
    const direction={ArrowDown:-1,ArrowLeft:-1,ArrowUp:1,ArrowRight:1}[e.key];
    if(direction){e.preventDefault();manual(desired+direction,undefined,80);}
  };
  count.onchange=()=>{
    if(count.value&&count.checkValidity())manual(count.valueAsNumber);
    else{count.reportValidity();count.value=desired;}
  };
  count.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();count.blur();}};
  mode.onchange=()=>{
    cancel();
    const original=mode.value==="original";
    el("treeControls").hidden=original;
    if(original){
      tree.pin(null);
      plot.nodes.set(plot.groups);plot.upload("cluster",plot.nodes);
      for(let i=0;i<n;i++)plot.colors.set(plot.palette.get(plot.groups[i]),3*i);
      plot.upload("color",plot.colors);changed(null);
    }else{
      // Reapply even the same k to restore hierarchy colors after the original palette.
      const k=follow.checked?automatic():tree.k;
      tree.k=0;schedule(k);
    }
  };
  async function start(){
    el("hierarchy").hidden=false;
    status("Loading topics…");
    try{
      const manifest=new URL(url,document.baseURI);
      tree=await readHierarchy(manifest,api);
      const {presets,download}=tree.manifest;
      // Tree navigation can open a parent above the broadest automatic preset.
      min=tree.manifest.components;
      broad=Math.min(tree.auto,...presets.map(p=>p.k));
      span=Math.log(n/min);count.min=min;count.max=n;
      addPresets(preset,tree.manifest);
      if(download){
        const target=new URL(download,manifest);
        if(["http:","https:"].includes(target.protocol)){
          el("treeDownload").href=target;el("treeDownload").hidden=false;
        }
      }
      el("topicMode").hidden=false;el("treeControls").hidden=false;
      await schedule(automatic());
    }catch(error){status(error.message,start);}
  }
  const navigate=(k,visit,follow=false)=>schedule(clamp(k),0,{visit,follow});
  return {start,zoom,manual,navigate,cancelVisit,automatic};
}
