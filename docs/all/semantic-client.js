// Keep downloads, query encoding and worker lifetime separate from map navigation.
import {SemanticEngine} from "./semantic-engine.js?v=95f958ec1075";
import {embed} from "./semantic-providers.js?v=31bfeff5ba14";
import {plan,cached,discard,install} from "./semantic-storage.js?v=fae36e0638dc";

async function runtime(edition,model,signal){
  if(model==="openai")return;
  if(edition.semantic_runtime)return edition.semantic_runtime;
  if(["127.0.0.1","localhost","[::1]"].includes(location.hostname)){
    const base="semantic-runtime/";
    try{
      const response=await fetch(base+"installed.json",{signal,cache:"no-cache"});
      if(response.ok&&(await response.json())[model]===true)return base;
    }catch{signal?.throwIfAborted();}
  }
}

export class SemanticClient {
  constructor({tree,edition,catalog,onProgress=()=>{}}){
    Object.assign(this,{tree,edition,catalog,onProgress});
    this.engine=new SemanticEngine({tree,onProgress});
    this.plans=new Map();
  }
  async index({model,precision}){
    const type=model+"-"+precision;
    if(this.plans.has(type))return this.plans.get(type);
    if(!this.edition.semantic)throw Error("Semantic search files are not installed for this edition.");
    const url=new URL(this.edition.semantic,document.baseURI);
    if(!this.release){
      const response=await fetch(url,{cache:"no-cache",credentials:"omit"});
      if(!response.ok)throw Error("Unable to load the search manifest. Check your connection.");
      this.release=await response.json();
    }
    const result=await plan(this.release,url,model,precision,this.tree,this.catalog.info);
    this.plans.set(type,result);
    return result;
  }

  async info(options){
    const index=await this.index(options);
    const saved=this.source?.key===index.key?index.bytes:await cached(index);
    return {bytes:index.bytes,cached:saved,modelBytes:{english:35e6,multilingual:135e6,openai:0}[options.model]};
  }

  async prepare(options){
    const index=await this.index(options);
    const {signal,files}=options;
    signal?.throwIfAborted();
    if(!files?.length&&this.source?.key===index.key)return this.source;
    this.engine.clear();
    this.source=null;
    const source=await install(index,files,signal,this.onProgress);
    signal?.throwIfAborted();
    this.source=source;
    return source;
  }

  async search(options){
    const {signal,query,model,explicit,mask}=options;
    if(!query?.trim())throw Error("Enter a question or research idea.");
    if(!(mask instanceof Uint8Array)||mask.length!==this.tree.n)throw Error("Invalid paper filters.");
    if(!mask.includes(1))return {papers:[],clusters:[],paperCount:0,clusterCount:0};
    const source=await this.prepare(options);
    this.onProgress("Loading the complete topic hierarchy…");
    await this.tree.ensureLower();
    signal?.throwIfAborted();
    // Never submit a billable request for missing files, a failed tree or an empty scope.
    const local=await runtime(this.edition,model,signal);
    const vector=await embed({model,query,explicit,signal,local,onProgress:this.onProgress});
    signal?.throwIfAborted();
    return this.engine.run({...options,source,vector});
  }

  cancel(){this.engine.cancel();}
  clear(){this.engine.clear();this.source=null;}
  async remove(options){
    const index=await this.index(options);
    if(this.source?.key===index.key)this.clear();
    await discard(index.key);
  }
}
