// Rank the actual linkage nodes. Labels, likes and map coordinates never take
// part in scoring or grouping. Store offsets (node ID - n) in the work arrays.
import {topIndices} from "./ranking.js?v=8fff6385f77a";

// Keep the viewer's tree intact. On the worker copy, put the larger child first
// for bounded-depth vector accumulation in semantic-scan.js. Linkage row i creates
// node n+i: https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html
export function prepareTree(n,pairs){
  const size=pairs.length/2;
  if(!Number.isInteger(size)||size>=n)throw Error("Incomplete semantic hierarchy.");
  const parents=new Uint32Array(size),total=new Uint32Array(size),seen=new Uint8Array(n+size);
  for(let j=0;j<size;j++){
    const a=pairs[2*j],b=pairs[2*j+1];
    if(a>=n+j||b>=n+j||a===b||seen[a]||seen[b])throw Error("Invalid semantic hierarchy.");
    seen[a]=seen[b]=1;
    if(a>=n)parents[a-n]=n+j;
    if(b>=n)parents[b-n]=n+j;
    const left=a<n?1:total[a-n],right=b<n?1:total[b-n];
    total[j]=left+right;
    if(left<right){pairs[2*j]=b;pairs[2*j+1]=a;}
  }
  return {n,pairs,parents,total};
}

// Intersect the caller's filters with the chosen subtree before selecting any
// matches. A nonempty node with ID greater than the branch is an ancestor.
export function eligibility({n,pairs,total},mask,branch){
  if(!(mask instanceof Uint8Array)||mask.length!==n)throw Error("Invalid paper filter.");
  if(branch!=null){
    if(!Number.isInteger(branch)||branch<0||branch>=n+total.length)throw Error("Unknown branch.");
    const pending=[branch],inside=new Uint8Array(n);
    while(pending.length){
      const id=pending.pop();
      if(id<n)inside[id]=mask[id];
      else pending.push(pairs[2*(id-n)],pairs[2*(id-n)+1]);
    }
    mask=inside;
  }
  let paperCount=0;
  for(let i=0;i<n;i++)paperCount+=mask[i];
  const counts=new Uint32Array(total.length);
  for(let j=0;j<counts.length;j++){
    const a=pairs[2*j],b=pairs[2*j+1];
    counts[j]=(a<n?mask[a]:counts[a-n])+(b<n?mask[b]:counts[b-n]);
  }
  return {mask,branch,counts,paperCount};
}

// Merge already sorted child lists in constant space per node. A child can never
// contribute a fifth paper to a parent's top four. Keep IDs for the evidence panel.
export function aggregate({n,pairs},scores,{mask,counts},lengths,filtered){
  const size=counts.length,best=new Uint32Array(4*size);
  const overall=new Float64Array(size),closest=new Float64Array(size);
  for(let j=0;j<size;j++){
    const a=pairs[2*j],b=pairs[2*j+1];
    // Linearity gives q dot sum(v) from paper scores. Defer division until all
    // ancestors have consumed both children's *unnormalized* dot products.
    const left=a<n?(!filtered||mask[a]?scores[a]:0):overall[a-n];
    const right=b<n?(!filtered||mask[b]?scores[b]:0):overall[b-n];
    overall[j]=left+right;
    if(!counts[j])continue;
    const na=a<n?mask[a]:Math.min(4,counts[a-n]),nb=b<n?mask[b]:Math.min(4,counts[b-n]);
    const keep=Math.min(4,na+nb);
    let l=0,r=0,sum=0;
    for(let i=0;i<keep;i++){
      const x=l>=na?-1:a<n?a:best[4*(a-n)+l];
      const y=r>=nb?-1:b<n?b:best[4*(b-n)+r];
      const useLeft=y<0||(x>=0&&(scores[x]>scores[y]||(scores[x]===scores[y]&&x<y)));
      const id=useLeft?x:y;
      if(useLeft)l++;else r++;
      best[4*j+i]=id;sum+=scores[id];
    }
    closest[j]=sum/keep;
  }
  for(let j=0;j<size;j++){
    // A zero sum has no direction. Roundoff from stored float32 lengths may
    // push a collinear score just outside the cosine interval.
    overall[j]=lengths[j]?Math.max(-1,Math.min(1,overall[j]/lengths[j])):NaN;
  }
  return {overall,closest,best};
}

// Assign competition ranks (1, 1, 3) on the complete candidate set. Undefined
// centers sort last and have no rank. Only Closest can show such a cluster.
function componentRanks(order,values){
  const rank=new Uint32Array(values.length);
  order.sort((a,b)=>{
    const x=Number.isFinite(values[a])?values[a]:-Infinity;
    const y=Number.isFinite(values[b])?values[b]:-Infinity;
    return y-x||a-b;
  });
  let previous,position;
  for(let i=0;i<order.length;i++){
    const j=order[i],score=values[j];
    if(!Number.isFinite(score))break;
    if(score!==previous){position=i+1;previous=score;}
    rank[j]=position;
  }
  return rank;
}

// Equal-weight reciprocal rank fusion, using the constant from Cormack et al.
// https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf
function fused(a,b){return 1/(60+a)+1/(60+b);}

export function rankNodes({n,parents},{counts,branch},{overall,closest},options,progress){
  const {mode,view,cut}=options;
  // Replay n-cut merges, retaining exactly the internal nodes on the frontier.
  const stop=view==="current"?2*n-cut:n+counts.length;
  const candidates=new Uint32Array(counts.length);
  let count=0;
  for(let j=0;j<counts.length&&n+j<stop;j++){
    if(!counts[j]||(branch!=null&&n+j>branch)||(parents[j]&&parents[j]<stop&&view==="current"))continue;
    if(mode==="closest"||Number.isFinite(overall[j]))candidates[count++]=j;
  }
  const order=candidates.subarray(0,count);
  // Reuse the final component sort when only that component drives the list.
  progress("Ranking clusters",0,3);
  const first=mode==="overall"?closest:overall,second=mode==="overall"?overall:closest;
  const firstRank=componentRanks(order,first);
  progress("Ranking clusters",1,3);
  const secondRank=componentRanks(order,second);
  const overallRank=mode==="overall"?secondRank:firstRank;
  const closestRank=mode==="overall"?firstRank:secondRank;
  progress("Ranking clusters",2,3);
  if(mode==="combined"){
    const score=j=>fused(overallRank[j],closestRank[j]);
    order.sort((a,b)=>score(b)-score(a)||a-b);
  }
  progress("Ranking clusters",3,3);
  return {mode,stop,order,overallRank,closestRank};
}

// A parent has at most one child with >=80% of its eligible papers. Any
// qualifying ancestor/descendant pair must be connected by a chain of these
// edges. Independent siblings therefore never collide, even with identical names.
function group({n,pairs},counts,order){
  const chain=new Int32Array(counts.length);
  for(let j=0;j<counts.length;j++){
    const left=pairs[2*j]-n,right=pairs[2*j+1]-n;
    chain[j]=j;
    if(!counts[j])continue;
    if(left>=0&&5*counts[left]>=4*counts[j])chain[j]=chain[left];
    else if(right>=0&&5*counts[right]>=4*counts[j])chain[j]=chain[right];
  }
  const head=new Int32Array(counts.length).fill(-1),owner=new Uint32Array(counts.length);
  const reps=new Uint32Array(order.length);
  let found=0;
  for(const j of order){
    const key=chain[j],a=counts[j];
    let match=-1;
    // Scan newest to oldest, leaving the highest-ranked qualifying representative.
    // Representatives on one chain differ in size by a factor >1.25, so only
    // logarithmically many can exist. Reuse visited chain slots as link pointers.
    for(let k=head[key];k>=0;k=chain[k]){
      const b=counts[k];
      if(5*Math.min(a,b)>=4*Math.max(a,b))match=k;
    }
    if(match<0){
      chain[j]=head[key];head[key]=j;
      reps[found++]=j;match=j;
    }
    owner[j]=match;
  }
  return {ids:reps.subarray(0,found),owner};
}

// Materialize only the requested page as JS objects. The map can separately
// request a longer prefix without expanding every related hierarchy node.
export function clusterPage(tree,scope,metrics,ranks,options){
  const {n,total}=tree,{counts}=scope,{order,mode,overallRank,closestRank}=ranks;
  const {view,clusterOffset=0,clusterLimit=10,relatedLimit=10}=options;
  const grouped=view==="grouped"?(ranks.groups??=group(tree,counts,order)):null;
  const ids=grouped?grouped.ids:order;
  function result(j){
    const a=overallRank[j],b=closestRank[j];
    const score=mode==="combined"?fused(a,b):metrics[mode][j];
    return {id:n+j,count:counts[j],total:total[j],score,overallRank:a||null,closestRank:b,
      overall:a?metrics.overall[j]:null,closest:metrics.closest[j],
      examples:Array.from(metrics.best.subarray(j*4,j*4+Math.min(counts[j],4))),
      related:[],relatedCount:0};
  }
  const clusters=Array.from(ids.subarray(clusterOffset,clusterOffset+clusterLimit),result);
  if(grouped&&clusters.length){
    const page=new Map(clusters.map(row=>[row.id-n,row]));
    for(const j of order){
      const owner=grouped.owner[j];
      if(owner===j)continue;
      const row=page.get(owner);
      if(row&&row.relatedCount++<relatedLimit)row.related.push(result(j));
    }
  }
  return {clusters,clusterCount:ids.length};
}

// A bounded heap avoids sorting the entire catalog to display a few papers.
export function paperPage(scope,scores,{paperOffset=0,paperLimit=10}){
  const {paperCount,mask}=scope,end=Math.min(paperCount,paperOffset+paperLimit);
  if(!scope.top||scope.top.length<end){
    scope.top=topIndices(mask.length,Math.min(paperCount,Math.max(end,128)),
      (a,b)=>scores[b]-scores[a]||a-b,i=>mask[i]);
  }
  const papers=scope.top.slice(paperOffset,end).map(id=>({id,score:scores[id]}));
  return {papers,paperCount};
}
