// Map annotations use the current membership and visibility mask. The sample below
// affects only label placement. Point rendering and the topic counts use every row.
const sampleSize=32768,cellSize=24;

function* anchors(plot,tree,foregroundRows){
  // A mean of distant islands can land in empty space or inside a different topic.
  // Use a real member in a dense cell. Tie the grid to the projection so it pans with the map.
  const cells=new Map(),size=cellSize,columns=1+Math.ceil(plot.w/size);
  const [ax,ay]=plot.project(0),dx=(size-ax%size)%size,dy=(size-ay%size)%size;
  const n=plot.info.count,local=plot.localRows(sampleSize);
  const length=local?local.length:2**Math.ceil(Math.log2(n));
  const retained=plot.retained?.id;
  function record(row,id){
    const [x,y]=plot.project(row);
    if(x<0||x>plot.w||y<0||y>plot.h)return false;
    const cx=Math.floor((x+dx)/size),cy=Math.floor((y+dy)/size);
    const key=(cy*columns+cx)*(2*n)+id;
    const d=(x+dx-(cx+.5)*size)**2+(y+dy-(cy+.5)*size)**2;
    let cell=cells.get(key);
    if(!cell){cell={id,row,d,count:0};cells.set(key,cell);}
    cell.count++;
    if(d<cell.d){cell.d=d;cell.row=row;}
    return true;
  }
  // Give the selected papers their own sample. An open branch uses its
  // current child IDs while a branch we just left uses its original name.
  if(foregroundRows)for(const row of local??foregroundRows){
    if(plot.visible[row]!==2)continue;
    const id=retained??tree.group(row);
    if(id>=n)record(row,id);
  }
  let remaining=tree?.k===n?0:sampleSize,start=performance.now();
  for(let i=0;i<length&&remaining;i++){
    // An odd multiplier visits every row once modulo a power of two. Stop as soon
    // as the sample is full. For sparse searches, give the browser time to paint.
    if((i&65535)===0&&performance.now()-start>8){yield;start=performance.now();}
    const row=local?local[i]:(Math.imul(i,0x9e3779b1)&(length-1));
    if(row>=n||!plot.visible[row]||plot.context&&plot.visible[row]===2)continue;
    const id=tree?tree.group(row):plot.groups[row];
    if(id<(tree?n:0)||id===retained)continue;
    if(record(row,id))remaining--;
  }
  const groups=new Map();
  for(const cell of cells.values()){
    const group=groups.get(cell.id);
    if(!group){groups.set(cell.id,{hits:cell.count,best:cell});continue;}
    group.hits+=cell.count;
    if(cell.count>group.best.count||
        (cell.count===group.best.count&&plot.likes[cell.row]>plot.likes[group.best.row]))group.best=cell;
  }
  // Reserve a label before resolving other collisions, even for one remaining
  // match. Ordinary topics require a neighborhood and bounded keyword decoding.
  // https://maplibre.org/maplibre-style-spec/layers/#symbol-sort-key
  const priority=groups.get(retained);
  groups.delete(retained);
  // Place the branch's subclusters before higher-density neighboring groups.
  const result=[...groups.values()].filter(g=>g.hits>1).map(({best})=>{
    best.outside=Boolean(plot.context&&!tree.counts[tree.slots[best.id]]);
    return best;
  })
    .sort((a,b)=>a.outside-b.outside||b.count-a.count||plot.likes[b.row]-plot.likes[a.row]||a.id-b.id).slice(0,256);
  if(priority)result.unshift({...priority.best,retained:true});
  return result;
}

export class MapLabels {
  constructor(plot,originalName,open){
    this.plot=plot;this.originalName=originalName;
    this.layer=document.getElementById("mapLabels");
    this.previewName=document.getElementById("treePreview");
    // Native buttons support Enter and Space. IDs distinguish identical topic names.
    // https://www.w3.org/WAI/ARIA/apg/patterns/button/
    this.layer.onclick=event=>{
      const target=event.target.closest("button");
      if(target)open(Number(target.dataset.node),Number(target.dataset.row));
    };
    this.toggle=document.getElementById("showNames");
    this.hint=document.getElementById("labelHint");
    this.toggle.onchange=()=>this.update(this.tree,this.layout);
    this.zoom=plot.canvas.parentElement.querySelector(".zoom");
  }
  previewBranch(id,name=""){
    this.previewId=id;
    this.layer.classList.toggle("tree-previewing",id!==null);
    this.previewName.textContent=name;
    this.markPreview();
  }
  markPreview(){
    // A row can span several visible labels or be finer than any of them.
    // Only emphasize a label for this exact node, even when names repeat.
    const id=this.previewId;
    const label=id==null?null:this.layer.querySelector('button[data-node="'+id+'"]');
    this.marked?.classList.remove("point-hover");
    this.marked=label;label?.classList.add("point-hover");
    this.previewName.hidden=id==null||!!label||!this.toggle.checked||this.toggle.disabled;
  }
  update(tree,layout){
    this.tree=tree;this.layout=layout;
    this.layer.classList.toggle("split",Boolean(tree?.split));
    const shuffled=layout==="shuffle",individual=tree?.k===this.plot.info.count;
    const retained=this.plot.retained,foreground=this.plot.context??retained;
    this.foregroundRows=foreground?.count?this.plot.sampleRows(foreground.count,true):null;
    this.layer.classList.toggle("retaining",Boolean(retained?.count));
    this.toggle.disabled=shuffled||(individual&&!retained?.count)||this.plot.loaded<this.plot.info.count;
    this.hint.hidden=this.toggle.disabled||!this.toggle.checked;
    this.hint.textContent=tree?"Select a name to explore subclusters.":"Select a name to zoom in.";
    this.toggle.parentElement.title=shuffled?"Shuffled positions have no topic neighborhoods.":
      individual&&!retained?.count?"Each paper is its own group.":"Show cluster names on the map";
    // Drop old names immediately when the cut or filter changes, including empty results.
    this.candidates=null;this.layer.replaceChildren();
    if(this.previewId!=null)this.markPreview();
    clearTimeout(this.timer);cancelAnimationFrame(this.pending);
    if(!this.toggle.disabled&&this.toggle.checked)this.pending=requestAnimationFrame(()=>this.draw());
  }
  draw(){
    if(this.toggle.disabled||!this.toggle.checked)return;
    clearTimeout(this.timer);cancelAnimationFrame(this.pending);
    if(!this.candidates||this.plot.info.count<=sampleSize){this.refresh();return;}
    // Keep the anchors moving with their papers during gestures. Recount only at rest.
    this.position();
    this.timer=setTimeout(()=>this.refresh(),130);
  }
  refresh(){
    const scan=anchors(this.plot,this.tree,this.foregroundRows);
    const next=()=>{
      const {value,done}=scan.next();
      if(done)this.measure(value);
      else this.pending=requestAnimationFrame(next);
    };
    next();
  }
  measure(rows){
    const {plot}=this,style=getComputedStyle(this.layer),pen=plot.pen;
    this.height=parseFloat(style.lineHeight);
    pen.font=style.fontWeight+" "+style.fontSize+" "+style.fontFamily;
    // Match the threshold maps' measured single-line boxes in CSS pixels.
    // https://developer.mozilla.org/en-US/docs/Web/API/CanvasRenderingContext2D/measureText
    this.candidates=rows.map(({id,row,retained,outside})=>{
      const text=this.tree?this.tree.label(id):this.originalName(id);
      const width=Math.max(24,Math.ceil(pen.measureText(text).width)+(this.tree?.split&&!outside?24:12));
      return {id,row,text,retained,outside,width:retained?Math.min(plot.w-12,width):width};
    });
    this.position();
  }
  position(){
    const {plot,height,layer,zoom}=this,limit=Math.max(3,Math.round(plot.w/80));
    const occupied=[{left:zoom.offsetLeft,right:zoom.offsetLeft+zoom.offsetWidth,top:zoom.offsetTop,bottom:plot.h}];
    // Retaining the element across camera frames keeps keyboard focus and pointer capture.
    const old=new Map([...layer.children].map(button=>[Number(button.dataset.node),button]));
    const focused=this.tree?.split;
    const gap=focused?4:12;
    let placed=0;
    for(const {id,row,text,width,retained,outside} of this.candidates){
      const [x,y]=plot.project(row);
      if(x<0||x>plot.w||y<0||y>plot.h||width>plot.w-12)continue;
      const left=Math.round(Math.max(6,Math.min(x-width/2,plot.w-width-6))),right=left+width;
      // Try both sides of the anchor before dropping a colliding label.
      // https://maplibre.org/maplibre-style-spec/layers/#text-variable-anchor
      const child=plot.context&&focused&&!outside;
      const offset=retained?16:child?10:2;
      const positions=[Math.round(y)-height-offset,Math.round(y)+offset];
      if(retained)positions.push(zoom.offsetTop-gap-height);
      if(focused&&placed&&!outside){
        // Nearby siblings can share almost the same anchor, especially after a 3D rotation.
        // Stack the second label just clear of the first if both normal positions collide.
        const first=occupied[1];
        positions.push(first.bottom+gap,first.top-gap-height);
      }
      for(const top of positions){
        const bottom=top+height;
        if((!retained&&Math.abs(top+height/2-y)>2*height)||top<6||bottom>plot.h-6||occupied.some(b=>
          left<b.right+gap&&right>b.left-gap&&top<b.bottom+gap&&bottom>b.top-gap))continue;
        occupied.push({left,right,top,bottom});
        // Keep the highlighted paper and the rest of its cell available for
        // picking. A competing name could otherwise cover the whole group.
        if(retained)occupied.push({left:x-cellSize,right:x+cellSize,top:y-cellSize,bottom:y+cellSize});
        const label=old.get(id)||document.createElement("button");
        if(!label.isConnected){
          label.type="button";label.textContent=text;label.dataset.node=id;
          label.title=retained?"Reopen "+text:this.tree?"Zoom in and explore subclusters":"Zoom in to this topic";
          if(retained)label.classList.add("retained");
          if(outside)label.classList.add("outside");
          else if(child)label.classList.add("in-branch");
          if(focused)label.style.setProperty("--topic","rgb("+this.tree.color(id)+")");
          layer.append(label);
        }
        old.delete(id);label.dataset.row=row;
        label.style.left=left+"px";label.style.top=top+"px";label.style.width=width+"px";
        placed++;
        break;
      }
      if(placed===limit)break;
    }
    for(const button of old.values())button.remove();
    if(this.previewId!=null)this.markPreview();
  }
}
