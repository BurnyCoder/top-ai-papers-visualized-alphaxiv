// Link a transient tree row to the point cloud independently of click navigation.
// https://vega.github.io/vega-lite/examples/interactive_bar_select_highlight.html
export class TreePreview {
  constructor(outline,plot,labels){
    this.outline=outline;this.plot=plot;this.labels=labels;
    const list=outline.list;
    // Delegate across expanded rows and search results. A stationary pointer
    // over a newly redrawn row after a click must not start another preview.
    list.onpointermove=event=>{
      if(event.pointerType==="touch"||event.buttons)return;
      this.pointer=[event.clientX,event.clientY];
      this.request(event.target);
    };
    list.onpointerleave=list.onpointercancel=list.onpointerdown=()=>this.clear();
    // Scrolling can put a different row under a stationary mouse.
    // https://developer.mozilla.org/en-US/docs/Web/API/Document/elementFromPoint
    list.onscroll=()=>{
      if(!this.pointer)return;
      const target=document.elementFromPoint(...this.pointer);
      if(list.contains(target))this.request(target);else this.clear();
    };
    // Both events bubble from focusable descendants, including search results.
    // https://developer.mozilla.org/en-US/docs/Web/API/Element/focusin_event
    list.addEventListener("focusin",event=>{
      if(event.target.matches(":focus-visible")){
        this.pointer=null;this.request(event.target);
      }
    });
    list.addEventListener("focusout",()=>this.clear());
  }
  request(target){
    const row=target.closest(".tree-row");
    if(row&&row===this.requested)return;
    if(!row||row.querySelector(".tree-link").disabled){this.hide();return;}
    this.requested=row;
    // A fast sweep through several rows only paints the last one per frame.
    // https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame
    cancelAnimationFrame(this.frame);
    this.frame=requestAnimationFrame(()=>{
      if(!row.isConnected){this.clear();return;}
      const {tree,showOthers}=this.outline,id=Number(row.parentElement.dataset.node);
      const range=tree.interval(id);
      if(!showOthers&&tree.branch){
        const selected=tree.interval(tree.branch.id);
        if(range.end<=selected.start||range.start>=selected.end){this.hide();return;}
      }
      this.plot.clearHover();
      this.active?.classList.remove("point-hover");
      this.active=row;row.classList.add("point-hover");
      this.plot.previewBranch(range);
      // At the single root the sampled topic is a subtitle, not the catalog name.
      const catalog=row.querySelector(".tree-catalog");
      this.labels.previewBranch(id,catalog?catalog.firstChild.textContent:row.querySelector(".tree-name").textContent);
    });
  }
  clear(){
    this.pointer=null;this.hide();
  }
  hide(){
    cancelAnimationFrame(this.frame);
    this.requested=null;
    if(!this.active)return;
    this.active.classList.remove("point-hover");this.active=null;
    this.labels.previewBranch(null);
    this.plot.previewBranch(null);
  }
}
