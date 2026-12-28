// Both viewers display the same paper preview. Link text by numeric node and row,
// since distinct clusters can share a Qwen label or even the same map color.
export class PaperHover {
  constructor(dismiss){
    this.tip=document.getElementById("tip");
    this.plot=this.tip.parentElement;
    this.row=-1;
    for(const key of ["topic","title","likes"]){
      this[key]=document.createElement("span");
      this[key].className="tip-"+key;
      this.tip.append(this[key]);
    }
    // Let readers dismiss a preview without moving the pointer or changing selection.
    // https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html
    document.addEventListener("keydown",event=>{if(event.key==="Escape")dismiss();});
    window.addEventListener("blur",dismiss);
  }
  hide(){
    if(this.row<0)return;
    this.row=-1;this.tip.hidden=true;clearTimeout(this.timer);
    this.plot.classList.remove("previewing");
    for(const element of this.marked)element.classList.remove("point-hover");
  }
  show(data){
    const {row,id,name,color,likes,title}=data;
    if(row===this.row)return;
    this.hide();
    this.row=row;
    const node='[data-node="'+id+'"]',paper='[data-row="'+row+'"]';
    const selectors=[".paper-row"+paper,".row"+paper,"h2"+paper];
    if(id>=0)selectors.push("#mapLabels button"+node,"#treeList li"+node+" > .tree-row",
      ".topic-row"+node,".row"+node,"h2"+node,".branch-path button"+node);
    this.marked=document.querySelectorAll(selectors.join(","));
    for(const element of this.marked)element.classList.add("point-hover");
    this.plot.classList.toggle("previewing",id>=0);
    this.topic.textContent=name;
    this.tip.style.setProperty("--topic",color);
    this.likes.textContent=likes;
    this.title.textContent=typeof title==="string"?title:"Loading paper title…";
    this.tip.hidden=false;
    this.place(data);
    if(typeof title!=="function")return;
    // Only the large viewer fetches light metadata. Avoid loading a shard for
    // every point crossed on the way to a paper, and ignore late responses.
    const timer=this.timer=setTimeout(async()=>{
      let text;
      try{text=await title();}
      catch{text="Title unavailable. Select the point to retry.";}
      if(this.row!==row||this.timer!==timer)return;
      this.title.textContent=text;
      this.place(data);
    },100);
  }
  place({point:[x,y],radius,label}){
    // Measure again when the title arrives. Keep the point and active map
    // label clear, even for wrapped titles near a corner of the viewport.
    const {tip,plot}=this,w=tip.offsetWidth,h=tip.offsetHeight;
    const right=plot.clientWidth-w-6,bottom=plot.clientHeight-h-6;
    const left=Math.round(Math.max(6,Math.min(right,x-w/2)));
    const top=Math.round(Math.max(6,Math.min(bottom,y-h/2)));
    const gap=Math.ceil(radius)+10;
    const button=plot.querySelector("#mapLabels .point-hover");
    const box=button?[button.offsetLeft,button.offsetTop,button.offsetWidth,button.offsetHeight]:
      label?[label.x-label.w/2,label.y-9,label.w,18]:null;
    // Prefer the outer margin, then try above and below the marker. When
    // possible slide the card along the margin to clear the active label.
    const sides=[x+gap,x-w-gap];
    if(x<plot.clientWidth/2)sides.reverse();
    const positions=sides.flatMap(a=>box?[[a,top],[a,box[1]+box[3]+7],[a,box[1]-h-7]]:[[a,top]]);
    positions.push([left,y-h-gap],[left,y+gap]);
    const fits=([a,b])=>a>=6&&a<=right&&b>=6&&b<=bottom;
    const [a,b]=positions.find(p=>fits(p)&&(!box||
      p[0]+w+5<box[0]||p[0]>box[0]+box[2]+5||p[1]+h+5<box[1]||p[1]>box[1]+box[3]+5))||
      positions.find(fits)||[left,top];
    tip.style.left=Math.round(a)+"px";tip.style.top=Math.round(b)+"px";
  }
}
