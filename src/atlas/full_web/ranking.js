// Keep the best requested indices in a bounded heap. The worst retained
// candidate is at the root, so most of a long result list needs one comparison.
// The comparator follows https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/sort
export function topIndices(length,limit,compare,include){
  if(limit<=0)return [];
  const heap=[];
  for(let i=0;i<length;i++){
    if(include&&!include(i))continue;
    if(heap.length<limit){
      let j=heap.length;
      while(j&&compare(heap[(j-1)>>1],i)<0){heap[j]=heap[(j-1)>>1];j=(j-1)>>1;}
      heap[j]=i;
    }else if(compare(i,heap[0])<0){
      let j=0;
      while(2*j+1<limit){
        let child=2*j+1;
        if(child+1<limit&&compare(heap[child+1],heap[child])>0)child++;
        if(compare(i,heap[child])>=0)break;
        heap[j]=heap[child];j=child;
      }
      heap[j]=i;
    }
  }
  return heap.sort(compare);
}
