// Store independently hashed row blocks, so a failed multi-GB transfer can resume.
// https://developer.mozilla.org/en-US/docs/Web/API/File_System_API/Origin_private_file_system
import {sha256} from "./data.js?v=ebe0334fc04a";

export function check(value){
  if(!value)throw Error("Search index does not match the selected model, paper catalog or hierarchy.");
}

const hash=value=>typeof value==="string"&&/^[0-9a-f]{64}$/.test(value);
const encoders={
  english:["BAAI/bge-small-en-v1.5","5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",384],
  multilingual:["intfloat/multilingual-e5-small","614241f622f53c4eeff9890bdc4f31cfecc418b3",384],
  openai:["text-embedding-3-large","original",3072]
};

export async function plan(release,base,model,precision,tree,info){
  const n=tree.n,manifest=tree.manifest;
  check(release.version===1&&release.count===n&&info.count===n&&
    release.snapshot===manifest.snapshot&&release.snapshot===info.snapshot&&
    hash(release.ordered_group_sha256)&&release.ordered_group_sha256===manifest.ordered_group_sha256&&
    release.ordered_group_sha256===info.ordered_group_sha256&&
    ["lower","upper"].every(k=>hash(release[k])&&release[k]===manifest[k].sha256));
  const spec=release.models?.[model],index=spec?.[precision];
  if(!index)throw Error("This search index is not available in this release. Try another model or precision.");
  const {dim}=spec,{m,parts,step}=index;
  const [repo,revision,width]=encoders[model]||[];
  check(width===dim&&spec.repo===repo&&spec.revision===revision&&Number.isInteger(m)&&
    (precision==="compressed"?m>0&&dim%m===0:precision==="full"&&m===0));
  const stride=m||dim*4;
  check(Number.isSafeInteger(step)&&step>0&&step*stride<=64*1024*1024&&Array.isArray(parts));
  const blocks=[];
  function append(item,name,bytes){
    check(item?.bytes===bytes&&hash(item.sha256)&&typeof item.url==="string");
    blocks.push({...item,name});
  }
  check(index.norm_dtype===undefined||index.norm_dtype==="float64");
  const normWidth=index.norm_dtype==="float64"?8:4;
  append(index.norms,"norms",(n-(manifest.components??1))*normWidth);
  blocks[0].wide=normWidth===8;
  if(m)append(index.books,"books",dim*256*4);
  let row=0;
  for(const part of parts){
    const {url,start,end,offset,hashes}=part;
    check(typeof url==="string"&&start===row&&Number.isInteger(end)&&end>start&&end<=n&&
      (offset===0||offset===128)&&Array.isArray(hashes)&&hashes.length===Math.ceil((end-start)/step));
    for(const sha256 of hashes){
      check(hash(sha256));
      const stop=Math.min(end,row+step);
      blocks.push({url,part,start:row,end:stop,pos:offset+(row-start)*stride,bytes:(stop-row)*stride,sha256});
      row=stop;
    }
  }
  check(row===n);
  for(const [i,block] of blocks.entries()){
    const url=new URL(block.url,base);
    check((url.protocol==="https:"||url.origin===location.origin)&&!url.username&&!url.password);
    block.href=url.href;
    block.id=i+"-"+block.sha256;
  }
  // Release identity is independent of the mirror so verified local files remain usable.
  const key="paper-atlas-"+model+"-"+precision+"-"+await sha256(new TextEncoder().encode(
    JSON.stringify([release.snapshot,release.ordered_group_sha256,release.upper,release.lower,revision,index])));
  return {key,n,dim,m,stride,blocks,parts,bytes:blocks.reduce((sum,b)=>sum+b.bytes,0)};
}

async function directory(key,create=false){
  try{
    const root=await navigator.storage.getDirectory();
    return await root.getDirectoryHandle(key,{create});
  }catch(error){
    if(!create||error.name==="NotFoundError")return null;
    throw Error("Allow browser file storage or use a local viewer with sufficient disk space.");
  }
}

export async function cached(plan){
  const dir=await directory(plan.key);
  let bytes=0;
  if(dir){
    const entries=new Set();
    for await(const id of dir.keys())entries.add(id);
    for(const block of plan.blocks)if(entries.has(block.id))bytes+=block.bytes;
  }
  return bytes;
}

export async function discard(key){
  const root=await navigator.storage.getDirectory();
  try{await root.removeEntry(key,{recursive:true});}
  catch(error){if(error.name!=="NotFoundError")throw error;}
}

// Read sequentially, limiting the working set to one hash block plus the current network buffer.
// If a static host ignores Range, consume its prefix without trusting or storing it.
// https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Range_requests
async function openStream(block,signal){
  const pos=block.pos||0;
  const response=await fetch(block.href,{credentials:"omit",referrerPolicy:"no-referrer",
    cache:"no-store",headers:pos?{Range:"bytes="+pos+"-"}:{},signal});
  if(!(response.status===200||response.status===206)||!response.body)
    throw Error("Search download unavailable ("+response.status+"). Resume to retry.");
  if(response.status===206&&!(response.headers.get("Content-Range")||"").startsWith("bytes "+pos+"-"))
    throw Error("Incorrect search download range.");
  let cursor=response.status===206?pos:0,tail=new Uint8Array();
  const reader=response.body.getReader();
  async function take(length,save){
    const data=save?new Uint8Array(length):null;
    let used=0;
    while(used<length){
      signal?.throwIfAborted();
      if(!tail.length){
        const {done,value}=await reader.read();
        if(done)throw Error("Interrupted search download. Resume to retry.");
        tail=value;
      }
      const size=Math.min(tail.length,length-used);
      if(save)data.set(tail.subarray(0,size),used);
      used+=size;cursor+=size;tail=tail.subarray(size);
    }
    return data;
  }
  return {part:block.part,async read(b){
    await take((b.pos||0)-cursor,false);
    return take(b.bytes,true);
  },close:()=>reader.cancel().catch(()=>{})};
}

function selected(files,{n,stride,m,parts}){
  if(!files?.length)return ()=>null;
  if(m)throw Error("Select full precision to open original vectors.");
  const list=Array.from(files);
  const single=list.length===1&&[n*stride,n*stride+128].includes(list[0].size);
  const byName=new Map(list.map(f=>[f.name,f]));
  if(!single&&(list.length!==parts.length||parts.some(part=>
      byName.get(part.url.split("/").pop())?.size!==part.offset+(part.end-part.start)*stride)))
    throw Error("Select the complete ordered vector file or all matching release shards.");
  return b=>{
    if(!b.part)return null;
    const file=single?list[0]:byName.get(b.url.split("/").pop());
    const pos=single?file.size-n*stride+b.start*stride:b.pos;
    return file.slice(pos,pos+b.bytes);
  };
}

async function write(dir,block,bytes){
  const handle=await dir.getFileHandle(block.id,{create:true});
  const sink=await handle.createWritable();
  try{await sink.write(bytes);await sink.close();}
  catch(error){await sink.abort().catch(()=>{});throw error;}
  return handle.getFile();
}

export async function install(plan,files,signal,onProgress){
  const local=selected(files,plan);
  const {key,n,dim,m,blocks,bytes}=plan,source={key,n,dim,m,parts:[],books:null};
  const dir=await directory(key,true);
  const {quota,usage}=await navigator.storage.estimate();
  const missing=(files?.length?blocks[0].bytes:bytes)-await cached(plan);
  if(missing>0&&quota-usage<missing)
    throw Error("Insufficient browser storage. Free disk space, choose compressed search or select local files.");
  let stream,done=0;
  try{
    for(const block of blocks){
      signal?.throwIfAborted();
      const chosen=local(block);
      let file=chosen,buffer;
      if(!file){
        try{file=await (await dir.getFileHandle(block.id)).getFile();}
        catch(error){if(error.name!=="NotFoundError")throw error;}
      }
      onProgress((file?"Checking":"Downloading")+" search files · "+Math.floor(100*done/bytes)+"%");
      if(file){
        buffer=await file.arrayBuffer();
        if(buffer.byteLength!==block.bytes||await sha256(buffer)!==block.sha256){
          if(chosen)throw Error("Local file checksum mismatch. Check model, snapshot and row order.");
          await dir.removeEntry(block.id);
          file=null;
        }
      }
      if(!file){
        if(!stream||!block.part||stream.part!==block.part){
          await stream?.close();
          stream=await openStream(block,signal);
        }
        buffer=await stream.read(block);
        if(await sha256(buffer)!==block.sha256)throw Error("Search file checksum mismatch. Resume to retry.");
        signal?.throwIfAborted();
        file=await write(dir,block,buffer);
      }
      if(block.name){
        const values=block.wide?new Float64Array(buffer.buffer||buffer):new Float32Array(buffer.buffer||buffer);
        check(values.every(v=>Number.isFinite(v)&&(block.name!=="norms"||v>=0)));
        source[block.name]=values;
      }else source.parts.push({file,start:block.start,end:block.end,offset:0});
      done+=block.bytes;
    }
    return source;
  }catch(error){
    if(error.name==="QuotaExceededError")throw Error("Browser storage limit reached. Try a regular window, remove an unused index or open local files in Full precision. Verified blocks can be reused here.");
    throw error;
  }finally{await stream?.close();}
}
