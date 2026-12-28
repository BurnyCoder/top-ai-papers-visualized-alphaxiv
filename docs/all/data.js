// Each visitor reads only public, version-pinned artifacts. Display strings are inserted as text by the explorer.
export const wordParts = text => text.normalize("NFKD").toLowerCase().replace(/\p{M}/gu,"").match(/[\p{L}\p{N}]+/gu) || [];
export const folderKey = (kind,n) => kind+"/"+Math.floor(n/256)+"/"+n+".json.gz";
export const alphaLink = id => "https://www.alphaxiv.org/abs/"+id.split("/").map(encodeURIComponent).join("/");
const utf8 = new TextDecoder();

export async function pool(count,work) {
  let cursor=0,stopped=false;
  await Promise.all(Array.from({length:Math.min(5,count)},async()=>{
    try {while(!stopped&&cursor<count)await work(cursor++);}
    catch(error){stopped=true;throw error;}
  }));
}

export async function sha256(bytes) {
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  return Array.from(digest,b=>b.toString(16).padStart(2,"0")).join("");
}

export async function readPublicationDays(edition,catalog) {
  const index=edition.publication_dates,info=catalog.info;
  if(edition.snapshot!==info.snapshot || index.count!==info.count ||
     index.ordered_group_sha256!==info.ordered_group_sha256)throw Error("Publication date catalog mismatch");
  const bytes=await catalog.bytes(new URL(index.url,document.baseURI),{cache:"no-cache"});
  if(bytes.byteLength!==4*info.count || await sha256(bytes)!==index.sha256)throw Error("Invalid publication date index");
  return new Uint32Array(bytes.buffer,bytes.byteOffset,info.count);
}

export async function readXYZ(url,catalog) {
  const response=await fetch(url);
  if(!response.ok)throw Error("Could not load the 3D manifest");
  const manifest=await response.json(),info=catalog.info,n=info.count,chunk=info.point_chunk;
  const {bounds,tile_sha256:hashes,matched_neighbors:hits}=manifest;
  if(manifest.version!==1||manifest.snapshot!==info.snapshot||manifest.count!==n||
     manifest.ordered_group_sha256!==info.ordered_group_sha256||manifest.seed!==42||manifest.n_components!==3||
     manifest.point_chunk!==chunk||manifest.dtype!=="<f4"||!Array.isArray(bounds)||bounds.length!==6||
     !bounds.every(Number.isFinite)||[0,2,4].some(i=>bounds[i]>bounds[i+1])||
     !Array.isArray(hashes)||hashes.length!==Math.ceil(n/chunk)||!Number.isInteger(hits)||hits<0||hits>n*10||
     manifest.possible_matches!==n*10||manifest.mean_recall!==hits/(n*10))
    throw Error("The 3D release does not match this paper catalog");
  const coords=new Float32Array(3*n);
  await pool(hashes.length,async j=>{
    const bytes=await catalog.bytes(new URL(j+".bin.gz",url));
    if(bytes.byteLength!==12*Math.min(chunk,n-j*chunk))throw Error("Incomplete 3D map tile");
    if(await sha256(bytes)!==hashes[j])throw Error("3D map tile checksum differs");
    coords.set(new Float32Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/4),3*j*chunk);
  });
  return {coords,manifest};
}

function integer(bytes,cursor) {
  let result=0, factor=1;
  for (;;) {
    if (cursor.i>=bytes.length || factor>2**35) throw Error("Invalid search index");
    const b=bytes[cursor.i++]; result+=(b&127)*factor;
    if (b<128) return result;
    factor*=128;
  }
}
function mark(bytes,start,end,hits) {
  let doc=-1;
  const c={i:start};
  while (c.i<end) { doc+=integer(bytes,c); hits[doc]=1; }
}
function shardFor(word) {
  const chars=Array.from(word), pair=chars.slice(0,2).join("");
  return /^[a-z0-9]{2}$/.test(pair)?pair:"u"+(chars[0].codePointAt(0)%64)+"_";
}
export class Catalog {
  constructor(base,config) {
    this.base=base; this.info=config;
    this.cache=new Map(); this.prefixes=new Set(config.search.prefixes); this.buckets=new Set(config.search.id_buckets);
  }
  async bytes(name,options) {
    const response=await fetch(new URL(name,this.base),options);
    if (!response.ok) throw Error("Could not load "+name+" ("+response.status+")");
    const b=new Uint8Array(await response.arrayBuffer());
    if (b[0]!==31 || b[1]!==139) return b;
    const plain=new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(plain).arrayBuffer());
  }
  get(name,json=false) {
    const key=name+(json?"#json":"");
    if (this.cache.has(key)) {
      const hit=this.cache.get(key); this.cache.delete(key); this.cache.set(key,hit); return hit;
    }
    const work=this.bytes(name).then(b=>json?JSON.parse(utf8.decode(b)):b).catch(e=>{this.cache.delete(key);throw e;});
    this.cache.set(key,work);
    if (this.cache.size>96) this.cache.delete(this.cache.keys().next().value);
    return work;
  }
  async paper(i,kind="light") {
    const count=kind==="light"?this.info.light_chunk:this.info.detail_chunk;
    const rows=await this.get(folderKey(kind,Math.floor(i/count)),true);
    return rows[i%count];
  }
  async exact(input) {
    const clean=input.trim().replace(/^https?:\/\/(?:www\.)?alphaxiv\.org\/abs\//i,"").replace(/^arxiv:\s*/i,"")
      .normalize("NFKD").toLowerCase().replace(/\p{M}/gu,"");
    if (/\s/.test(clean) || !/[.\-/]/.test(clean)) return [];
    const sha=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(clean)));
    const bucket=sha[0].toString(16).padStart(2,"0");
    if (!this.buckets.has(bucket)) return [];
    return (await this.get("ids/"+bucket+".json.gz",true)).filter(r=>r[0]===clean).map(r=>r[1]);
  }
  async query(input) {
    if (!input.trim()) return null;
    const n=this.info.count, exact=await this.exact(input);
    if (exact.length) {const hit=new Uint8Array(n); for(const i of exact)hit[i]=1;return hit;}
    const words=[...new Set(wordParts(input))];
    let result=null;
    for(const word of words) {
      const hits=new Uint8Array(n),shard=shardFor(word);
      if (/^[a-z0-9]$/.test(word) && this.info.search.initials.includes(word)) {
        const b=await this.get("initials/"+word+".bin.gz");mark(b,0,b.length,hits);
      } else if(this.prefixes.has(shard)) {
        const b=await this.get("terms/"+shard+".bin.gz"),c={i:0};
        while(c.i<b.length) {
          const size=integer(b,c), term=utf8.decode(b.subarray(c.i,c.i+size)); c.i+=size;
          const len=integer(b,c),end=c.i+len;
          if(term.startsWith(word))mark(b,c.i,end,hits);
          c.i=end;
        }
      }
      if(result===null)result=hits;
      else for(let i=0;i<n;i++)result[i]&=hits[i];
    }
    return result || new Uint8Array(n);
  }
}
