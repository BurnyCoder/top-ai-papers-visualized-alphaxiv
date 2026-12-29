// Exhaustive cosine scans over checked, catalog-ordered index files. Never create an
// n-by-dim array. The exact path reads contiguous blocks even for a sparse filter,
// because a fixed center still includes papers excluded from the result list.
// https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances
const blockBytes=8*1024*1024;
const codeBudget=128*1024*1024;
const invalid=()=>{throw Error("Invalid semantic index for this paper hierarchy.");};
const inverseLength=squared=>{
  if(!(squared>0&&Number.isFinite(squared)))throw Error("Missing or invalid embedding vector.");
  return 1/Math.sqrt(squared);
};

// For each possible byte, tabulate both the dot product and squared length of
// that subvector. Their sums reproduce cosine *after* normalizing the decoded row.
// https://faiss.ai/cpp_api/struct/structfaiss_1_1ProductQuantizer.html
function lookupTables(query,books,m,width){
  const dot=new Float64Array(m*256),length=new Float64Array(m*256);
  for(let code=0;code<dot.length;code++){
    const base=(code>>8)*width;
    for(let i=0;i<width;i++){
      const x=books[code*width+i];
      dot[code]+=x*query[base+i];
      length[code]+=x*x;
    }
  }
  return {dot,length};
}

// Use a synchronous reader only inside the dedicated, terminable worker. Reading
// one selected row avoids repeatedly scanning a many-gigabyte file by dimension.
// https://developer.mozilla.org/en-US/docs/Web/API/FileReaderSync
function rowReader(parts,bytes){
  const reader=new FileReaderSync();
  return row=>{
    let low=0,high=parts.length-1;
    while(low<high){
      const mid=(low+high)>>1;
      if(parts[mid].end<=row)low=mid+1;else high=mid;
    }
    const {file,start,offset}=parts[low],pos=offset+(row-start)*bytes;
    const data=reader.readAsArrayBuffer(file.slice(pos,pos+bytes));
    if(data.byteLength!==bytes)invalid();
    return new Float32Array(data);
  };
}

// Large child first in postorder means that every pending sibling halves the
// maximum remaining subtree size. Only floor(log2(n))+1 vector slots are needed,
// even on a chain. Construct the reverse traversal iteratively to avoid recursion.
function reverseOrder(tree,counts,branch){
  const {n,pairs,parents,total}=tree;
  const order=new Uint32Array(n+total.length),pending=[];
  let end=0;
  for(let j=0;j<total.length;j++){
    if((branch==null?parents[j]!==0:n+j!==branch)||counts[j]<2||counts[j]===total[j])continue;
    pending.push(n+j);
    while(pending.length){
      const id=pending.pop();
      order[end++]=id;
      // A wholly excluded subtree contributes a single zero vector.
      if(id>=n&&counts[id-n])pending.push(pairs[2*(id-n)],pairs[2*(id-n)+1]);
    }
  }
  return order.subarray(0,end);
}

function normalize(row){
  let squared=0;
  for(let j=0;j<row.length;j++)squared+=row[j]*row[j];
  const scale=inverseLength(squared);
  for(let j=0;j<row.length;j++)row[j]*=scale;
}

// Sum one coordinate range at a time. Children carry unnormalized vector sums,
// so a four-paper child contributes four unit vectors, not one. Squared norms
// add across disjoint coordinate ranges, including an uneven final tile.
function accumulate({tree,counts,mask,order,branch,lengths},dim,load,progress){
  const {n,parents,total}=tree;
  const stack=Array.from({length:Math.floor(Math.log2(n))+1},()=>new Float64Array(dim));
  let depth=0;
  for(let i=order.length-1;i>=0;i--){
    const id=order[i],node=id-n;
    if(id<n||!counts[node]){
      const vector=stack[depth++];
      if(id<n&&mask[id])load(id,vector);
      else vector.fill(0);
    }else{
      const right=stack[--depth],left=stack[depth-1];
      let squared=0;
      for(let j=0;j<dim;j++){
        left[j]+=right[j];squared+=left[j]*left[j];
      }
      if(counts[node]>1&&counts[node]!==total[node])lengths[node]+=squared;
      if(!parents[node]||id===branch)depth=0;
    }
    if(!(i%2048))progress("Recomputing filtered cluster centers",order.length-i,order.length);
  }
}

export class PaperIndex {
  constructor(source,tree,budget=codeBudget){
    const {n,dim,m,books,norms,parts}=source;
    if(n!==tree.n||!Number.isInteger(dim)||dim<1||!Number.isInteger(m)||m<0||
       (m&&(dim%m||!(books instanceof Float32Array)||books.length!==256*dim))||
       !(norms instanceof Float32Array||norms instanceof Float64Array)||norms.length!==tree.total.length)invalid();
    for(const norm of norms)if(!Number.isFinite(norm)||norm<0)invalid();
    this.source=source;
    this.budget=budget;
    this.bytes=m||4*dim;
    this.width=m?dim/m:dim;
    let next=0;
    for(const {start,end,offset,file} of parts){
      if(start!==next||!Number.isInteger(end)||end<=start||!Number.isInteger(offset)||
         offset<0||!(file instanceof Blob)||offset+(end-start)*this.bytes>file.size)invalid();
      next=end;
    }
    if(next!==n)invalid();
  }

  // Blob slices are in bytes, independent of the alignment of the file header.
  // https://developer.mozilla.org/en-US/docs/Web/API/Blob/slice
  async blocks(visit){
    const {bytes,source:{parts,m}}=this,step=Math.max(1,Math.floor(blockBytes/bytes));
    for(const {start,end,offset,file} of parts){
      for(let at=start;at<end;at+=step){
        const stop=Math.min(end,at+step),pos=offset+(at-start)*bytes,size=(stop-at)*bytes;
        const data=await file.slice(pos,pos+size).arrayBuffer();
        if(data.byteLength!==size)invalid();
        visit(m?new Uint8Array(data):new Float32Array(data),at,stop);
      }
    }
  }

  async scores(vector,progress){
    const {n,m,dim,books}=this.source;
    if(vector.length!==dim)throw Error("Query dimension differs from the semantic index.");
    const query=Float64Array.from(vector);
    const scale=inverseLength(query.reduce((sum,x)=>sum+x*x,0));
    for(let i=0;i<dim;i++)query[i]*=scale;
    const result=new Float64Array(n),tables=m&&lookupTables(query,books,m,this.width);
    if(m)this.codeLengths=tables.length;
    await this.blocks((data,start,end)=>{
      for(let row=start,pos=0;row<end;row++){
        let dot=0,squared=0;
        if(m){
          for(let j=0;j<m;j++){
            const code=256*j+data[pos++];
            dot+=tables.dot[code];squared+=tables.length[code];
          }
        }else{
          for(let j=0;j<dim;j++){
            const x=data[pos++];
            dot+=x*query[j];squared+=x*x;
          }
        }
        result[row]=Math.max(-1,Math.min(1,dot*inverseLength(squared)));
      }
      progress("Scoring papers",end,n);
    });
    return result;
  }

  // Wide codebooks would require millions of tiny random reads if they don't
  // fit whole. Read consecutive blocks instead, caching only the chosen papers
  // and a bounded range of subquantizers. Normalize by the *whole* decoded row.
  async compressedLengths(context,progress){
    const {n,m,books}=this.source,{width,codeLengths}=this;
    const slot=new Uint32Array(n),{mask}=context;
    let active=0;
    for(let i=0;i<n;i++)if(mask[i])slot[i]=active++;
    const tile=Math.max(1,Math.min(m,Math.floor(this.budget/active)));
    const codes=new Uint8Array(active*tile);
    const scales=tile<m?new Float64Array(active):null;
    for(let base=0;base<m;base+=tile){
      const take=Math.min(m-base,tile);
      const update=(label,done,total)=>progress(label+" ("+(base+take)+"/"+m+" bytes)",done,total);
      await this.blocks((data,start,end)=>{
        for(let i=start;i<end;i++)if(mask[i]){
          const pos=m*(i-start),out=tile*slot[i];
          for(let j=0;j<take;j++)codes[out+j]=data[pos+base+j];
          if(!base&&scales){
            let squared=0;
            for(let j=0;j<m;j++)squared+=codeLengths[j*256+data[pos+j]];
            scales[slot[i]]=inverseLength(squared);
          }
        }
        update("Reading compressed vectors",end,n);
      });
      accumulate(context,take*width,(id,vector)=>{
        const index=slot[id],scale=scales?scales[index]:1;
        for(let j=0;j<take;j++){
          const code=256*(base+j)+codes[index*tile+j];
          for(let k=0;k<width;k++)vector[j*width+k]=books[code*width+k]*scale;
        }
        if(!scales)normalize(vector);
      },update);
    }
  }

  // Only changed memberships need this pass. For full precision, read eligible
  // rows in tree order. This can be much slower than a fixed-center scan.
  async filteredLengths(tree,mask,counts,branch,progress){
    const {dim,m,parts,norms}=this.source;
    const lengths=Float64Array.from(norms);
    for(let j=0;j<counts.length;j++){
      if(counts[j]!==tree.total[j])lengths[j]=counts[j]===1?1:0;
    }
    const order=reverseOrder(tree,counts,branch);
    if(!order.length)return lengths;
    const context={tree,mask,counts,branch,lengths,order};
    if(m)await this.compressedLengths(context,progress);
    else{
      const read=rowReader(parts,this.bytes);
      accumulate(context,dim,(id,vector)=>{vector.set(read(id));normalize(vector);},progress);
    }
    for(let j=0;j<counts.length;j++)if(counts[j]!==tree.total[j])lengths[j]=Math.sqrt(lengths[j]);
    return lengths;
  }
}
