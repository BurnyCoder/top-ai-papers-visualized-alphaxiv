// Read the merge order in the same child, child, next node convention as
// https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html
// The automatic cut replaces the lowest merges until a visitor requests finer detail.
import {sha256} from "./data.js?v=ebe0334fc04a";
import {topIndices} from "./ranking.js?v=8fff6385f77a";

const decoder=new TextDecoder("utf-8",{fatal:true});
function check(ok){if(!ok)throw Error("Invalid topic hierarchy for this catalog.");}
function integers(bytes,length){
  check(bytes.byteLength===4*length);
  return new Uint32Array(bytes.buffer,bytes.byteOffset,length);
}

// Each child has at most one parent. Zero is a safe root sentinel because parents start at n.
function connect(pairs,first,parents,available){
  for(let i=0;i<pairs.length;i++){
    const child=pairs[i],parent=first+(i>>1);
    check(child<parent&&!parents[child]&&(!available||child>=first||available[child]));
    parents[child]=parent;
  }
}

// Iterate left to right without recursion or a typed-array view per merge.
function visitLeaves(roots,pairs,first,visit){
  const stack=roots.slice();
  while(stack.length){
    const id=stack.pop();
    if(id<first){visit(id);continue;}
    const j=2*(id-first);
    stack.push(pairs[j+1],pairs[j]);
  }
}

// The overview uses stable colors. In a split, distinguish even siblings with similar hashes.
// The table is bounded even when each point is its own cluster.
const colors=Array.from({length:1024},(_,i)=>{
  const channel=shift=>Math.round(35+145*Math.max(0,Math.min(1,Math.abs((i*6/1024+shift)%6-3)-1)));
  return [channel(0),channel(4),channel(2)];
});
const rgb=id=>colors[Math.imul(id,0x9e3779b1)>>>22];
const blue=[18,107,169],orange=[195,79,22];

export async function readHierarchy(url,api){
  const response=await fetch(url,{cache:"no-cache"});
  if(!response.ok)throw Error("Could not load the hierarchy manifest.");
  const manifest=await response.json();
  const {count:n,auto_k:auto,components,presets}=manifest;
  check(manifest.version===1&&n===api.info.count&&manifest.snapshot===api.info.snapshot&&
    manifest.ordered_group_sha256===api.info.ordered_group_sha256&&Number.isInteger(components)&&
    Number.isInteger(auto)&&components>0&&components<=auto&&auto<=n&&
    Array.isArray(presets)&&presets.length&&presets.every(({name,k})=>
      typeof name==="string"&&name.length&&Number.isInteger(k)&&k>=components&&k<=n));
  async function bytes(key){
    const resource=manifest[key];
    check(resource&&typeof resource.url==="string"&&typeof resource.sha256==="string");
    const data=await api.bytes(new URL(resource.url,url),{cache:"no-cache"});
    if(await sha256(data)!==resource.sha256)throw Error("Hierarchy checksum mismatch ("+key+").");
    return data;
  }
  const [base,upper,names]=await Promise.all([bytes("base"),bytes("upper"),bytes("names")]);
  return new Hierarchy(manifest,bytes,integers(base,n),integers(upper,2*(auto-components)),
                       JSON.parse(decoder.decode(names)));
}

class Hierarchy {
  constructor(manifest,bytes,base,upper,names){
    const {count:n,auto_k:auto,components}=manifest,first=2*n-auto;
    this.manifest=manifest;this.bytes=bytes;this.base=base;this.names=names;this.upper=upper;
    this.n=n;this.auto=auto;this.first=first;
    this.parents=new Uint32Array(2*n-components);
    this.slots=new Uint32Array(this.parents.length);
    this.boundary=new Uint32Array(auto);
    let distinct=0;
    for(let i=0;i<n;i++){
      const id=base[i];
      check(id<first&&(id>=n||id===i));
      if(!this.slots[id]){this.slots[id]=1;this.boundary[distinct++]=id;}
    }
    check(distinct===auto);
    connect(upper,first,this.parents,this.slots);
    // The highest ID alone is insufficient for a disconnected forest.
    this.roots=[];
    for(const id of this.boundary)if(!this.parents[id])this.roots.push(id);
    for(let id=first;id<this.parents.length;id++)if(!this.parents[id])this.roots.push(id);
    check(this.roots.length===components);
    // Both upper nodes and multi-paper boundary nodes require names.
    const named=id=>{
      if(id<n)return;
      const label=names[id];
      check(label&&typeof label.name==="string"&&label.name.trim()&&Array.isArray(label.evidence)&&
        label.evidence.length>=2&&label.evidence.length<=4&&new Set(label.evidence).size===label.evidence.length&&
        label.evidence.every(row=>Number.isInteger(row)&&row>=0&&row<n));
    };
    for(const id of this.boundary)named(id);
    for(let id=first;id<this.parents.length;id++)named(id);
  }

  // Validate the lower tree independently before replacing any live state. Sharing the promise
  // lets a new slider position reuse a download even if its predecessor is no longer wanted.
  async loadLower(){
    const {n,auto}=this;
    const [lower,words]=await Promise.all([this.bytes("lower"),this.bytes("keywords")]);
    const parents=this.parents.slice();
    const pairs=integers(lower,2*(n-auto));
    connect(pairs,n,parents);
    // Validate each lower subtree against the published boundary assignments.
    // Keep its paper order ready for hover once both files have passed validation.
    const leaves=this.leafOrder(pairs);
    // Keep an offset table instead of allocating millions of JavaScript keyword strings.
    const offsets=new Uint32Array(n-auto+1);
    let lines=0;
    for(let i=0;i<words.length;i++)if(words[i]===10)offsets[++lines]=i+1;
    check(lines===n-auto&&offsets[lines]===words.length);
    this.words=words;this.offsets=offsets;this.parents=parents;this.lowerPairs=pairs;this.leaves=leaves;
  }
  ensureLower(){
    return this.lower??=this.loadLower().catch(error=>{this.lower=null;throw error;});
  }
  async prepare(k){
    if(k>this.auto&&k<this.n)await this.ensureLower();
  }
  // Each pair occupies one row in the same linkage used by the resolution control.
  children(id){
    if(id<this.n)return null;
    const upper=id>=this.first,pairs=upper?this.upper:this.lowerPairs;
    const offset=2*(id-(upper?this.first:this.n));
    return pairs?.subarray(offset,offset+2);
  }
  // Sum each matching paper once, across branches and before topic selection.
  // The merge order visits both children before their parent, as in
  // https://d3js.org/d3-hierarchy/hierarchy#node_sum
  rollup(included,likes,counts,totals){
    const {upper,lowerPairs,first,n,base,boundary}=this;
    function sum(pairs,id){
      for(let j=0;j<pairs.length;j+=2,id++){
        const left=pairs[j],right=pairs[j+1];
        counts[id]=counts[left]+counts[right];
        totals[id]=totals[left]+totals[right];
      }
    }
    if(lowerPairs){
      for(let i=0;i<n;i++){
        const keep=included(i);
        counts[i]=keep?1:0;totals[i]=keep?likes[i]:0;
      }
      sum(lowerPairs,n);
    }else{
      // Only touch the automatic boundary until finer branches are requested.
      for(const id of boundary)counts[id]=totals[id]=0;
      for(let i=0;i<n;i++)if(included(i)){
        const id=base[i];counts[id]++;totals[id]+=likes[i];
      }
    }
    sum(upper,first);
  }
  label(id){
    if(id<this.n)return "Paper #"+id;
    if(this.names[id])return this.names[id].name;
    const j=id-this.n;
    return decoder.decode(this.words.subarray(this.offsets[j],this.offsets[j+1]-1));
  }
  // At k clusters we have replayed n-k merges. Descending IDs visit every eligible parent
  // before its children, so assigning the entire cut is linear even for a very deep tree.
  cut(k){
    const {n,slots,parents,first}=this,stop=2*n-k;
    const ids=new Uint32Array(k);
    let next=0;
    function assign(id){
      const p=parents[id];
      if(p&&p<stop)slots[id]=slots[p];
      else {slots[id]=next;ids[next++]=id;}
    }
    if(k<=this.auto){
      for(let id=stop-1;id>=first;id--)assign(id);
      for(const id of this.boundary)assign(id);
    }else for(let id=stop-1;id>=0;id--)assign(id);
    check(next===k);
    this.k=k;this.ids=ids;this.split=undefined;
    this.totals=new Float64Array(k);this.counts=new Uint32Array(k);this.sizes=new Uint32Array(k);
    for(let i=0;i<n;i++)this.sizes[this.slot(i)]++;
  }
  slot(i){return this.slots[this.k<=this.auto?this.base[i]:i];}
  group(i){return this.ids[this.slot(i)];}
  ancestor(row,k){
    let id=k<=this.auto?this.base[row]:row;
    while(this.parents[id]&&this.parents[id]<2*this.n-k)id=this.parents[id];
    return id;
  }
  // In depth-first order, all the leaves of a subtree form one interval.
  // https://usaco.guide/gold/tree-euler
  // Until finer topics are requested the boundary nodes act as leaves. Their
  // papers share an ordinal, so previewing a named row needs no extra download.
  leafOrder(lower){
    const {n,first,upper,base}=this;
    const order=new Uint32Array(lower?n:this.parents.length);
    let next=0;
    visitLeaves(this.roots,upper,first,group=>{
      if(!lower){order[group]=next++;return;}
      visitLeaves([group],lower,n,row=>{
        check(base[row]===group);
        order[row]=next++;
      });
    });
    // connect() ensures a unique parent. Also require full leaf coverage.
    if(lower)check(next===n);
    else for(let i=0;i<n;i++)order[i]=order[base[i]];
    return {order,rows:order.subarray(0,n)};
  }
  interval(id){
    this.leaves??=this.leafOrder();
    const {order,rows}=this.leaves;
    const edge=side=>{
      let node=id,pair;
      while((pair=this.children(node)))node=pair[side];
      return order[node];
    };
    return {rows,start:edge(0),end:edge(1)+1};
  }
  // Pin by node even after its split. Descending merge IDs visit each parent before
  // its children, so Back can rebuild a branch from one ID instead of saving masks.
  pin(id){
    if(id===null){this.branch=null;return;}
    const members=new Uint8Array(this.n);
    if(this.ids[this.slots[id]]===id){
      for(let i=0;i<this.n;i++)members[i]=this.group(i)===id;
    }else{
      const inside=new Uint8Array(this.parents.length);
      inside[id]=1;
      for(let child=id-1;child>=0;child--)inside[child]=inside[this.parents[child]];
      if(this.words)members.set(inside.subarray(0,this.n));
      else for(let i=0;i<this.n;i++)members[i]=inside[this.base[i]];
    }
    this.branch={id,members,name:this.label(id)};
  }
  color(id){
    if(this.split&&this.parents[id]===this.split)return id===this.firstChild?blue:orange;
    return rgb(id);
  }
  filter(plot,included,query){
    const {counts,totals,branch,ids}=this;
    // Both the open branch and the last branch in the overview can use the
    // foreground byte. Only one of the two is active at a time.
    const foreground=plot.context??plot.retained;
    if(foreground)foreground.count=0;
    // Recolor only on a new cut or a change between overview and sibling comparison.
    // Select the pair before filtering so a hidden sibling never changes the other's color.
    const split=branch?.id===2*this.n-this.k?branch.id:null,repaint=this.split!==split;
    this.split=split;
    if(repaint&&split)this.firstChild=ids.find(id=>this.parents[id]===split);
    counts.fill(0);totals.fill(0);
    const match=query?new Uint8Array(this.k):null;
    this.match=match;
    if(match)for(let s=0;s<this.k;s++)match[s]=this.label(ids[s]).toLowerCase().includes(query);
    let displayed=0;
    for(let i=0;i<this.n;i++){
      const slot=this.slot(i);
      if(repaint){
        plot.nodes[i]=ids[slot];
        const c=this.color(ids[slot]);
        plot.colors[3*i]=c[0];plot.colors[3*i+1]=c[1];plot.colors[3*i+2]=c[2];
      }
      const selected=!branch||branch.members[i];
      if((selected||plot.context)&&included(i)){
        // The extra points belong on the map only. Keep the Topics ranking,
        // paper list and subcluster totals scoped to the chosen branch.
        if(selected){counts[slot]++;totals[slot]+=plot.likes[i];}
        if(!match||match[slot]){
          const marked=foreground&&foreground.members[i];
          plot.visible[i]=marked?2:1;
          if(marked)foreground.count++;
          displayed++;continue;
        }
      }
      plot.visible[i]=0;
    }
    if(repaint){
      plot.upload("cluster",plot.nodes);
      plot.upload("color",plot.colors);
    }
    return displayed;
  }
  topic(slot){
    const id=this.ids[slot];
    return {id,name:this.label(id),leaf:id<this.n,count:this.counts[slot],likes:this.totals[slot],color:"rgb("+this.color(id)+")"};
  }
  // Only rank nonempty slots. A bounded heap avoids a full sort or one object per cluster.
  top(query,limit){
    const {ids,counts,totals}=this;
    const compare=(a,b)=>totals[b]-totals[a]||ids[a]-ids[b];
    const include=s=>counts[s]&&(!query||this.label(ids[s]).toLowerCase().includes(query));
    return topIndices(ids.length,limit,compare,include).map(s=>this.topic(s));
  }
}
