// Search the released labels by node ID, independently of the visible map cut,
// current branch and which disclosures the reader has opened.
import {topIndices} from "./ranking.js?v=8fff6385f77a";

const el=id=>document.getElementById(id);
const pageSize=20,fmt=new Intl.NumberFormat("en-US");

function literal(text){
  // The pattern is a whole literal with no surrounding regex syntax.
  // https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/RegExp/escape
  const escaped=RegExp.escape?RegExp.escape(text):text.replace(/[\\^$.*+?()[\]{}|]/g,"\\$&");
  return new RegExp(escaped,"iu");
}

function namedMatches(tree,ids,pattern,compare){
  const exact=[],prefix=[],inside=[];
  for(const id of ids){
    const name=tree.names[id].name,hit=pattern.exec(name);
    if(hit)(hit.index?inside:hit[0].length===name.length?exact:prefix).push(id);
  }
  return exact.sort(compare).concat(prefix.sort(compare),inside.sort(compare));
}

// Below the named boundary, scan whole UTF-8 lines in bounded batches. Never
// retain millions of decoded strings or let an old query overwrite a new one.
// https://developer.mozilla.org/en-US/docs/Web/API/Scheduler/yield
async function keywordMatches(tree,pattern,stale){
  const {words,offsets,n,first,names}=tree,decoder=new TextDecoder();
  const matches=new Uint32Array(first-n);
  let length=0,last=performance.now();
  for(let end=first-n;end>0;){
    const start=Math.max(0,end-4096);
    const block=decoder.decode(words.subarray(offsets[start],offsets[end]));
    if(pattern.test(block)){
      const lines=block.split("\n");
      for(let j=end-1;j>=start;j--){
        if(!names[n+j]&&pattern.test(lines[j-start]))matches[length++]=n+j;
      }
    }
    end=start;
    if(performance.now()-last>8){
      await (globalThis.scheduler?.yield?.()??new Promise(resolve=>setTimeout(resolve,0)));
      if(stale())return;
      last=performance.now();
    }
  }
  return matches.subarray(0,length);
}

export class ClusterSearch {
  constructor(outline){
    this.outline=outline;this.input=el("treeSearch");this.keywords=el("treeKeywords");
    // The standard input event also covers paste and a browser's native clear action.
    // https://developer.mozilla.org/en-US/docs/Web/API/Element/input_event
    this.input.oninput=this.keywords.onchange=event=>{
      const previous=this.before??outline.list.scrollTop;
      outline.cancel();this.start=0;this.fine=null;
      if(!this.input.value.trim()){
        this.close();outline.draw();outline.list.scrollTop=previous;
      }else{
        this.before=previous;this.draw(0,event.target===this.input);
      }
    };
    el("treeClear").onclick=()=>{
      this.input.value="";this.input.oninput();this.input.focus({preventScroll:true});
    };
    el("treePrev").onclick=()=>this.page(this.start-pageSize);
    el("treeNext").onclick=()=>this.page(this.start+pageSize);
    el("treePanel").addEventListener("keydown",event=>{
      if(event.isComposing||!this.active)return;
      if(event.key==="Escape"){
        event.preventDefault();
        // The document-level Escape handler dismisses the paper preview first.
        if(outline.followed==null)el("treeClear").click();
      }else if(event.target===this.input&&["ArrowDown","Enter"].includes(event.key)){
        event.preventDefault();
        const first=outline.list.querySelector(".tree-link:enabled");
        if(event.key==="Enter")first?.click();
        else (first??outline.list.querySelector(".tree-locate"))?.focus();
      }
    });
  }
  get active(){return this.before!==undefined;}
  snapshot(){
    return this.active?{query:this.input.value,keywords:this.keywords.checked,start:this.start,
      before:this.before,scroll:this.outline.list.scrollTop}:null;
  }
  async restore(saved,target){
    const {outline}=this,{ticket}=outline;
    this.input.value=saved.query;this.keywords.checked=saved.keywords;
    this.before=saved.before;this.start=saved.start;
    await this.draw(saved.scroll);
    // Wait for keyword rows before deciding the previous page lacks this node.
    // A newer query, page or navigation takes precedence over the return.
    if(target==null||ticket!==outline.ticket||this.start!==saved.start||outline.scrollToRow(target))return;
    outline.clearSearch();outline.reveal(target);outline.draw(target);
  }
  close(){
    this.before=undefined;this.input.value="";this.keywords.checked=false;
    this.fine=null;this.named=null;
    el("treeClear").hidden=el("treePages").hidden=el("treeOptions").hidden=true;
    el("treeHelp").hidden=el("treeLegend").hidden=false;
    el("treeMatches").textContent="";
    this.outline.list.setAttribute("aria-label","Cluster hierarchy");
  }
  async draw(scroll=0,typing=false){
    const {outline}=this,{ticket,tree,list}=outline;
    const stale=()=>ticket!==outline.ticket;
    if(this.tree!==tree){
      this.tree=tree;this.ids=Object.keys(tree.names).map(Number).filter(id=>id>=tree.n);
    }
    el("treeUp").hidden=el("treeHelp").hidden=el("treeLegend").hidden=true;
    el("treeClear").hidden=el("treeOptions").hidden=false;
    list.setAttribute("aria-label","Matching clusters");
    this.pattern=literal(this.input.value.trim());
    this.named=namedMatches(tree,this.ids,this.pattern,outline.compare);
    this.page(this.start,scroll);
    // Reuse the matching keyword IDs after filtering. Each page uses the current totals.
    if(!this.keywords.checked||this.fine)return;
    outline.status.textContent=tree.words?"Searching finer labels…":"Loading finer topics…";
    try{
      if(typing){
        await new Promise(resolve=>setTimeout(resolve,150));
        if(stale())return;
      }
      await tree.ensureLower();
      if(stale())return;
      outline.refreshStats();
      const matches=await keywordMatches(tree,this.pattern,stale);
      if(stale())return;
      outline.status.textContent="";this.fine=matches;
      this.page(this.start,list.scrollTop||scroll,true);
    }catch{
      if(stale())return;
      this.keywords.checked=false;
      this.page(0);
      outline.status.textContent="Could not search finer labels. Check the box to retry.";
    }
  }
  page(start,scroll=0,append=false){
    const {outline,named,fine}=this,total=named.length+(fine?.length??0);
    const end=Math.min(start+pageSize,total);
    this.start=start;
    const pending=this.keywords.checked&&!fine;
    el("treeMatches").textContent=total?fmt.format(total)+(total===1?" match":" matches"):
      pending?"Searching…":"No matches";
    el("treePages").hidden=total<=pageSize||start>=total;
    el("treePrev").disabled=!start;el("treeNext").disabled=end>=total;
    el("treeRange").textContent=fmt.format(start+1)+"–"+fmt.format(end);
    // Avoid sorting millions of keyword hits, especially on pages of named results.
    const ranked=topIndices(fine?.length??0,end-named.length,(a,b)=>outline.compare(fine[a],fine[b]));
    const rows=[];
    // Keep focus on a named result when the optional keyword search completes.
    for(let i=append?Math.max(start,named.length):start;i<end;i++){
      const id=named[i]??fine[ranked[i-named.length]];
      rows.push(outline.branch(id,0,this.pattern));
    }
    // A late keyword match can replace a temporary map row with the real result.
    const hovered=outline.followed;
    outline.stopFollowing();
    if(append)outline.list.append(...rows);
    else{
      outline.preview.clear();
      outline.list.replaceChildren(...rows);
    }
    outline.list.scrollTop=scroll;
    if(hovered!=null)outline.follow(hovered);
  }
}
