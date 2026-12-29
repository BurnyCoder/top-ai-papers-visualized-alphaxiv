// One worker owns one tree and one versioned model/precision. Keep just the
// current query, eligible membership, centroid lengths and ranking. Settings
// and pagination can then reuse work without re-reading the embedding files.
import {PaperIndex} from "./semantic-scan.js?v=3ff6d430a49a";
import {prepareTree,eligibility,aggregate,rankNodes,clusterPage,paperPage} from "./semantic-rank.js?v=b3e254899a0a";

function same(a,b){
  if(a?.length!==b.length)return false;
  for(let i=0;i<b.length;i++)if(a[i]!==b[i])return false;
  return true;
}

class Search {
  constructor({n,pairs,source}){
    this.tree=prepareTree(n,pairs);
    this.index=new PaperIndex(source,this.tree);
  }

  async run(options,progress){
    const {vector,mask,branch,cut,mode,view,centroid}=options;
    if(!["combined","overall","closest"].includes(mode)||!["all","grouped","current"].includes(view)||
       !["full","filtered"].includes(centroid)||(view==="current"&&
       (!Number.isInteger(cut)||cut>this.tree.n||cut<this.tree.n-this.tree.total.length)))
      throw Error("Invalid semantic ranking settings.");
    if(!same(this.mask,mask)||branch!==this.scope.branch){
      this.metrics=this.ranks=this.filtered=null;
      this.scope=eligibility(this.tree,mask,branch);
      this.mask=mask;
    }
    if(!this.scope.paperCount)return {paperCount:0,clusterCount:0,papers:[],clusters:[]};
    if(!same(this.vector,vector)){
      this.scores=this.metrics=this.ranks=this.scope.top=null;
      this.scores=await this.index.scores(vector,progress);
      this.vector=vector;
    }
    if(!this.metrics||this.centroid!==centroid){
      this.metrics=this.ranks=null;
      const filtered=centroid==="filtered";
      if(filtered&&!this.filtered){
        const {counts,mask:inside}=this.scope;
        this.filtered=await this.index.filteredLengths(this.tree,inside,counts,branch,progress);
      }
      progress("Scoring cluster centers and supporting papers",0,1);
      this.metrics=aggregate(this.tree,this.scores,this.scope,
        filtered?this.filtered:this.index.source.norms,filtered);
      this.centroid=centroid;
    }
    // Grouping happens after ranking. Switching between all levels and grouped
    // levels leaves both component ranks and the paper order unchanged.
    const frontier=view==="current"?cut:null;
    if(!this.ranks||this.ranks.mode!==mode||this.frontier!==frontier){
      this.ranks=null;
      this.ranks=rankNodes(this.tree,this.scope,this.metrics,options,progress);
      this.frontier=frontier;
    }
    progress("Preparing matches",0,1);
    return {...paperPage(this.scope,this.scores,options),
      ...clusterPage(this.tree,this.scope,this.metrics,this.ranks,options)};
  }
}

let search;
self.onmessage=async({data:{id,initial,options}})=>{
  let last="";
  function progress(label,done,total){
    const message=label+" · "+Math.floor(100*done/total)+"%";
    if(last!==message)self.postMessage({id,progress:message});
    last=message;
  }
  try{
    if(initial)search=new Search(initial);
    const result=await search.run(options,progress);
    self.postMessage({id,result});
  }catch(error){
    self.postMessage({id,error:error.message||"Unable to rank this index."});
  }
};
