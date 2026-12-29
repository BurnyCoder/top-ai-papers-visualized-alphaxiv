// Small controller for a single dedicated module worker. The UI keeps its live
// map buffers. Transfer an independent linkage copy once and thereafter send only
// query coordinates, a paper mask and presentation settings, never query text.
// https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API/Transferable_objects
const aborted=()=>new DOMException("Semantic search canceled.","AbortError");

export class SemanticEngine {
  constructor({tree,onProgress=()=>{}}){
    this.tree=tree;
    this.onProgress=onProgress;
    this.sequence=0;
  }

  // Termination interrupts synchronous scans and typed-array sorts immediately.
  // An idle cancel leaves cached rankings available for the next page.
  // https://developer.mozilla.org/en-US/docs/Web/API/Worker/terminate
  cancel(){
    if(this.pending)this.clear();
  }
  clear(){
    this.worker?.terminate();
    this.worker=null;
    this.key=null;
    this.finish(aborted());
  }
  finish(error,result){
    const request=this.pending;
    if(!request)return;
    this.pending=null;
    request.signal?.removeEventListener("abort",request.stop);
    if(error)request.reject(error);else request.resolve(result);
  }
  fail(error){
    this.finish(error);
    this.clear();
  }

  start(source){
    const {n,lowerPairs,upper}=this.tree;
    if(!lowerPairs||!upper||source.n!==n)throw Error("Semantic search needs the complete matching hierarchy.");
    const pairs=new Uint32Array(lowerPairs.length+upper.length);
    pairs.set(lowerPairs);pairs.set(upper,lowerPairs.length);
    const worker=new Worker(new URL("./semantic-worker.js?v=3f5f236a9aca",import.meta.url),{type:"module"});
    this.worker=worker;
    this.key=source.key;
    worker.onmessage=({data})=>{
      if(worker!==this.worker||data.id!==this.pending?.id)return;
      if(data.progress)this.onProgress(data.progress);
      else if(data.error)this.fail(Error(data.error));
      else this.finish(null,data.result);
    };
    worker.onerror=worker.onmessageerror=()=>{
      if(worker===this.worker)this.fail(Error("Search worker stopped. Check device memory and search files."));
    };
    return {source,n,pairs};
  }

  async run({source,signal,vector,mask,branch=null,cut,mode="combined",view="grouped",centroid="full",
             paperLimit,clusterLimit,paperOffset,clusterOffset,relatedLimit}){
    if(signal?.aborted)throw aborted();
    this.cancel();
    if(this.worker&&this.key!==source.key)this.clear();
    const initial=this.worker?null:this.start(source);
    const options={vector,mask,branch,cut,mode,view,centroid,paperLimit,clusterLimit,
      paperOffset,clusterOffset,relatedLimit};
    const id=++this.sequence;
    return new Promise((resolve,reject)=>{
      const stop=()=>this.cancel();
      this.pending={id,signal,stop,resolve,reject};
      signal?.addEventListener("abort",stop,{once:true});
      try{
        this.worker.postMessage({id,initial,options},initial?[initial.pairs.buffer]:[]);
      }catch(error){this.fail(error);}
    });
  }
}
