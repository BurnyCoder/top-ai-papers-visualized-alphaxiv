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
function rowReader(parts,bytes,m){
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
    return m?new Uint8Array(data):new Float32Array(data);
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
      if(id>=n)pending.push(pairs[2*(id-n)],pairs[2*(id-n)+1]);
    }
  }
  return order.subarray(0,end);
}

// Decode only while constructing changed centroids. Children carry unnormalized
// vector sums, so a four-paper child contributes four unit vectors, not one.
function decode(data,offset,row,books,width){
  let squared=0;
  for(let j=0;j<row.length;j++){
    const group=Math.floor(j/width);
    const x=books?books[(256*group+data[offset+group])*width+j%width]:data[offset+j];
    row[j]=x;squared+=x*x;
  }
  const scale=inverseLength(squared);
  for(let j=0;j<row.length;j++)row[j]*=scale;
}

export class PaperIndex {
  constructor(source,tree){
    const {n,dim,m,books,norms,parts}=source;
    if(n!==tree.n||!Number.isInteger(dim)||dim<1||!Number.isInteger(m)||m<0||
       (m&&(dim%m||!(books instanceof Float32Array)||books.length!==256*dim))||
       !(norms instanceof Float32Array)||norms.length!==tree.total.length)invalid();
    for(const norm of norms)if(!Number.isFinite(norm)||norm<0)invalid();
    this.source=source;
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

  // Only an actual change in eligible membership needs this pass. The compact
  // index can fit a bounded byte cache. For larger indexes read one row at a time
  // in tree order. These reads can be much slower than a fixed-center scan.
  async filteredLengths(tree,mask,counts,branch,progress){
    const {n,dim,m,books,parts,norms}=this.source;
    const lengths=Float64Array.from(norms);
    for(let j=0;j<counts.length;j++)if(counts[j]<2)lengths[j]=counts[j];
    const order=reverseOrder(tree,counts,branch);
    if(!order.length)return lengths;
    const codes=m&&m*n<=codeBudget?new Uint8Array(m*n):null;
    if(codes)await this.blocks((data,start,end)=>{
      codes.set(data,start*m);
      progress("Reading compressed vectors",end,n);
    });
    const read=codes?null:rowReader(parts,this.bytes,m);
    const stack=Array.from({length:Math.floor(Math.log2(n))+1},()=>new Float64Array(dim));
    let depth=0;
    for(let i=order.length-1;i>=0;i--){
      const id=order[i];
      if(id<n){
        const vector=stack[depth++];
        if(mask[id])decode(codes||read(id),codes?id*m:0,vector,books,this.width);
        else vector.fill(0);
      }else{
        const right=stack[--depth],left=stack[depth-1];
        let squared=0;
        for(let j=0;j<dim;j++){
          left[j]+=right[j];squared+=left[j]*left[j];
        }
        const node=id-n;
        if(counts[node]>1&&counts[node]!==tree.total[node])lengths[node]=Math.sqrt(squared);
        if(!tree.parents[node]||id===branch)depth=0;
      }
      if(!(i%2048))progress("Recomputing filtered cluster centers",order.length-i,order.length);
    }
    return lengths;
  }
}
