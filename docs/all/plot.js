// Flat typed arrays keep coordinates on screen while titles and abstracts stay in on-demand shards.
import {Orbit,PickBuffer} from "./orbit.js?v=c16c548d198b";
const retainedColor=[8,102,84]; // Match the highlighted name in full.css.
const vertex=`#version 300 es
precision highp float;
in vec2 point; in vec3 xyz,color; in float likes; in float visible;
in highp int cluster; uniform highp int focused; uniform bool retaining,contextual;
in highp uint ordinal; uniform highp uvec2 interval;
uniform vec2 center,viewport; uniform float scale,dpi;
uniform bool spatial; uniform mat3 basis; uniform vec3 target; uniform float depth;
flat out highp uint paper;
out vec3 rgb; out float radius,extent,zero;
void main(){
  vec3 q=spatial?basis*(xyz-target):vec3(point-center,0.);
  gl_Position=visible<0.5?vec4(3.,3.,3.,1.):vec4(2.*q.xy*scale/viewport,spatial?-q.z/depth:0.,1.);
  paper=uint(gl_VertexID)+1u;
  radius=likes<=0.?1.35:sqrt(likes/10.); zero=likes<=0.?1.:0.;
  extent=2.*(radius+1.); gl_PointSize=extent*dpi; rgb=color;
  // Keep the selected branch in front while preserving depth within each
  // layer. Its children keep their colors until the reader leaves the branch.
  if(contextual||retaining||focused>=0){
    bool front=interval.y>0u ? ordinal>=interval.x&&ordinal<interval.y : visible>1.5;
    bool member=focused>=0&&cluster==focused;
    bool first=retaining?front:member;
    gl_Position.z=gl_Position.z*.32+(first?-.66:(front||member)?0.:.66);
    if(retaining&&front)rgb=vec3(${retainedColor})/255.;
    else if(!member){
      float weight=(retaining||focused>=0) ? .14 : (front ? 1. : .35);
      rgb=mix(vec3(.949,.957,.929),color,weight);
    }
  }
}`;
const fragment=`#version 300 es
precision highp float;
precision highp int;
uniform bool picking; flat in highp uint paper;
in vec3 rgb; in float radius,extent,zero; out vec4 pixel;
void main(){
  float d=length(gl_PointCoord-vec2(.5))*extent;
  float a=1.-smoothstep(max(0.,radius-.42),radius+.42,d);
  if(zero>.5) a*=smoothstep(.35,.9,d);
  if(a<.015)discard;
  if(picking) pixel=vec4(uvec4(paper,paper>>8u,paper>>16u,paper>>24u)&uvec4(255u))/255.;
  else pixel=vec4(rgb,a*.82);
}`;
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
export const radius=likes=>likes<=0?1.35:Math.sqrt(likes/10);

function shader(gl,type,source) {
  const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
  return s;
}

export class Plot {
  constructor(canvas,overlay,info,callbacks) {
    this.canvas=canvas;this.overlay=overlay;this.pen=overlay.getContext("2d");this.info=info;this.events=callbacks;
    const n=info.count;
    this.xy=new Float32Array(2*n);this.likes=new Float32Array(n);this.groups=new Int32Array(n);
    // Keep the original groups for switching back from the active hierarchy cut.
    this.nodes=new Int32Array(n);this.hovered=-1;this.focused=-1;
    this.years=new Int32Array(n);this.tags=new Int32Array(n);this.colors=new Uint8Array(3*n);
    this.live=new Uint8Array(n);this.visible=new Uint8Array(n);
    this.next=new Int32Array(n);this.head=new Int32Array(256*256).fill(-1);
    this.palette=new Map(info.topics.map(([g,,,s])=>[g,[1,3,5].map(i=>parseInt(s.slice(i,i+2),16))]));
    this.bounds=info.bounds.umap;this.selected=-1;this.loaded=0;this.serial=0;this.pending=false;
    const gl=canvas.getContext("webgl2",{alpha:false,antialias:true,powerPreference:"high-performance"});
    if(gl)this.initGL(gl);else this.ctx=canvas.getContext("2d");
    this.resize();this.fit();this.controls();
    new ResizeObserver(()=>this.resize()).observe(canvas.parentElement);
  }
  initGL(gl) {
    this.gl=gl;
    const p=gl.createProgram();
    gl.attachShader(p,shader(gl,gl.VERTEX_SHADER,vertex));gl.attachShader(p,shader(gl,gl.FRAGMENT_SHADER,fragment));
    gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
    gl.useProgram(p);this.program=p;
    this.buffers={};this.uniforms={};
    // The integer attribute stays constant until the first tree preview.
    // https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/vertexAttribI4ui
    this.ordinal=gl.getAttribLocation(p,"ordinal");
    gl.vertexAttribI4ui(this.ordinal,0,0,0,0);
    for(const k of ["center","viewport","scale","dpi","spatial","basis","target","depth","picking","focused","retaining","contextual","interval"])
      this.uniforms[k]=gl.getUniformLocation(p,k);
    for(const [key,array,width,type,normal] of [
      ["point",this.xy,2,gl.FLOAT,false],["color",this.colors,3,gl.UNSIGNED_BYTE,true],
      ["cluster",this.nodes,1,gl.INT,false],
      ["likes",this.likes,1,gl.FLOAT,false],["visible",this.visible,1,gl.UNSIGNED_BYTE,false]]) {
      const buf=gl.createBuffer();this.buffers[key]=buf;gl.bindBuffer(gl.ARRAY_BUFFER,buf);
      gl.bufferData(gl.ARRAY_BUFFER,array.byteLength,gl.DYNAMIC_DRAW);
      const loc=gl.getAttribLocation(p,key);gl.enableVertexAttribArray(loc);
      // https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/vertexAttribIPointer
      if(type===gl.INT)gl.vertexAttribIPointer(loc,width,type,0,0);
      else gl.vertexAttribPointer(loc,width,type,normal,0,0);
    }
    gl.clearColor(.949,.957,.929,1);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
  }
  upload(key,arr,start=0) {
    if(!this.gl)return;
    const gl=this.gl;gl.bindBuffer(gl.ARRAY_BUFFER,this.buffers[key]);gl.bufferSubData(gl.ARRAY_BUFFER,start,arr);
  }
  ranking(indices) {
    this.rank=indices;
    if(this.gl) {
      const gl=this.gl,ascending=indices.slice().reverse();
      this.elements=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,this.elements);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,ascending,gl.STATIC_DRAW);
    }
    this.draw();
  }
  resize() {
    const rect=this.canvas.parentElement.getBoundingClientRect();
    this.w=Math.max(1,rect.width);this.h=Math.max(1,rect.height);this.dpi=Math.min(2,devicePixelRatio||1);
    for(const c of [this.canvas,this.overlay]){c.width=Math.round(this.w*this.dpi);c.height=Math.round(this.h*this.dpi);}
    this.pen.setTransform(this.dpi,0,0,this.dpi,0,0);
    if(this.gl)this.gl.viewport(0,0,this.canvas.width,this.canvas.height);
    if(this.scale)this.draw();
  }
  fit(bounds=this.bounds) {
    const [x,X,y,Y]=bounds;this.cx=(x+X)/2;this.cy=(y+Y)/2;
    this.scale=Math.min((this.w-45)/Math.max(.001,X-x),(this.h-45)/Math.max(.001,Y-y));
    this.scale=Math.max(.001,this.scale);
    if(bounds===this.bounds)this.fullScale=this.scale;
    this.draw();
  }
  zoomRatio(){return this.spatial?this.orbit.scale/this.orbit.fullScale:this.scale/this.fullScale;}
  sx(x){return (x-this.cx)*this.scale+this.w/2;}
  sy(y){return this.h/2-(y-this.cy)*this.scale;}
  // Labels and selection rings use the same CSS-pixel projection, including the 3D orbit.
  project(i){
    return this.spatial?this.orbit.project(this.xyz,i,this.w,this.h):
      [this.sx(this.xy[2*i]),this.sy(this.xy[2*i+1])];
  }
  cell(value,min,max){return clamp(Math.floor(256*(value-min)/Math.max(1e-10,max-min)),0,255);}
  addToGrid(i) {
    const [x,X,y,Y]=this.bounds;
    const c=this.cell(this.xy[2*i],x,X)+256*this.cell(this.xy[2*i+1],y,Y);
    this.next[i]=this.head[c];this.head[c]=i;
  }
  // At high magnification use the picking grid to shortlist the entire 2D viewport.
  // If the cells overflow, fall back to sampling across the whole view, never one corner.
  localRows(limit){
    if(this.spatial||this.zoomRatio()<8)return null;
    const [x,X,y,Y]=this.bounds,dx=this.w/(2*this.scale),dy=this.h/(2*this.scale);
    const left=this.cell(this.cx-dx,x,X),right=this.cell(this.cx+dx,x,X);
    const bottom=this.cell(this.cy-dy,y,Y),top=this.cell(this.cy+dy,y,Y);
    const rows=new Uint32Array(limit);
    let count=0;
    for(let b=bottom;b<=top;b++)for(let a=left;a<=right;a++)
      for(let i=this.head[a+256*b];i>=0;i=this.next[i]){
        if(count===limit)return null;
        rows[count++]=i;
      }
    return rows.subarray(0,count);
  }
  put(start,bytes,active) {
    const ints=new Int32Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/4);
    const vals=new Float32Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/4);
    if(vals.length%6)throw Error("Malformed paper positions");
    const stop=start+vals.length/6;
    for(let i=start,j=0;i<stop;i++,j+=6) {
      this.xy[2*i]=vals[j];this.xy[2*i+1]=vals[j+1];this.likes[i]=ints[j+2];this.groups[i]=this.nodes[i]=ints[j+3];
      this.years[i]=ints[j+4];this.tags[i]=ints[j+5];
      this.colors.set(this.palette.get(this.groups[i]),3*i);this.live[i]=1;this.visible[i]=active(i)?1:0;
      this.addToGrid(i);
    }
    this.loaded+=stop-start;
    this.upload("point",this.xy.subarray(2*start,2*stop),8*start);
    this.upload("likes",this.likes.subarray(start,stop),4*start);
    this.upload("color",this.colors.subarray(3*start,3*stop),3*start);
    this.upload("cluster",this.nodes.subarray(start,stop),4*start);
    this.upload("visible",this.visible.subarray(start,stop),start);this.draw();
  }
  positions(array,bounds) {
    this.xy=array;this.bounds=bounds;this.head.fill(-1);
    for(let i=0;i<this.live.length;i++)if(this.live[i])this.addToGrid(i);
    this.upload("point",array);this.fit();
  }
  dimension(three,data) {
    if(three&&!this.orbit){
      const gl=this.gl,loc=gl.getAttribLocation(this.program,"xyz");
      this.xyz=data.coords;this.xyzBounds=data.manifest.bounds;
      this.orbit=new Orbit(this.xyzBounds,this.w,this.h);
      this.orbit.fullScale=this.orbit.scale;
      this.picker=new PickBuffer(gl);
      this.buffers.xyz=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.buffers.xyz);
      gl.bufferData(gl.ARRAY_BUFFER,this.xyz,gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);
    }
    this.spatial=three;this.canvas.dataset.view=three?"3d":"2d";
    this.draw();
  }
  focusPaper(i) {
    if(this.spatial)this.orbit.center=Array.from(this.xyz.subarray(3*i,3*i+3));
    else {this.cx=this.xy[i*2];this.cy=this.xy[i*2+1];}
    this.draw();
  }
  // Preserve the camera rather than millions of coordinates for each Back step.
  camera(){
    if(!this.spatial)return {spatial:false,cx:this.cx,cy:this.cy,scale:this.scale};
    const {center,scale,yaw,pitch}=this.orbit;
    return {spatial:true,center:[...center],scale,yaw,pitch};
  }
  restoreCamera(view){
    if(view.spatial){
      const orbit=this.orbit;
      orbit.center=view.center;orbit.scale=view.scale;
      orbit.rotate(view.yaw-orbit.yaw,view.pitch-orbit.pitch);
    }else{
      this.cx=view.cx;this.cy=view.cy;this.scale=view.scale;
    }
    this.draw();
  }
  sampleRows(count,foreground=false){
    // Bound the work for camera framing and label placement only. The renderer
    // always uses the complete visibility buffer, including every saved member.
    const rows=[],step=Math.ceil(count/8192);
    for(let i=0,seen=0;i<this.visible.length;i++){
      if(this.visible[i]<(foreground?2:1))continue;
      if(seen++%step===0)rows.push(i);
      if(seen===count)break;
    }
    return rows;
  }
  frameCluster(visibleCount,mode,anchor){
    // Outside markers are selectable, but they must never widen the branch's frame.
    const count=this.context?.count??visibleCount;
    if(!count)return;
    // Frame the bulk of the selected papers in camera coordinates. A distant outlier
    // should not prevent a visible zoom. The Fit control still includes every member.
    const xs=[],ys=[];
    for(const i of this.sampleRows(count,Boolean(this.context))){
      const [x,y]=this.project(i);xs.push(x);ys.push(y);
    }
    xs.sort((a,b)=>a-b);ys.sort((a,b)=>a-b);
    const lo=Math.floor(.02*xs.length),hi=xs.length-lo-1;
    // Clearing the branch only translates the camera. A tree jump can also zoom
    // out to an ancestor, while opening a label on the map always zooms in.
    // https://d3js.org/d3-zoom#zoom_translateTo
    const factor=mode==="center"?1:clamp(Math.min((this.w-64)/Math.max(.01,xs[hi]-xs[lo]),
      (this.h-64)/Math.max(.01,ys[hi]-ys[lo])),mode==="fit"?0:1.2,32);
    let x=(xs[lo]+xs[hi])/2,y=(ys[lo]+ys[hi])/2;
    if(anchor!==undefined&&this.visible[anchor]){
      // When already zoomed in, keep the clicked neighborhood in the new frame.
      const [a,b]=this.project(anchor),dx=(this.w/2-24)/factor,dy=(this.h/2-24)/factor;
      x=clamp(x,a-dx,a+dx);y=clamp(y,b-dy,b+dy);
    }
    if(this.spatial)this.orbit.pan(this.w/2-x,this.h/2-y);
    else {this.cx+=(x-this.w/2)/this.scale;this.cy-=(y-this.h/2)/this.scale;}
    this.zoom(factor);
  }
  fitVisible(count) {
    const dimensions=this.spatial?3:2,coords=this.spatial?this.xyz:this.xy;
    let bounds=this.spatial?this.xyzBounds:this.bounds;
    if(count>0&&count<this.live.length){
      bounds=Array.from({length:dimensions},()=>[Infinity,-Infinity]).flat();
      for(let i=0;i<this.live.length;i++)if(this.visible[i]){
        for(let d=0;d<dimensions;d++){
          const value=coords[dimensions*i+d];
          bounds[d*2]=Math.min(bounds[d*2],value);bounds[d*2+1]=Math.max(bounds[d*2+1],value);
        }
      }
    }
    if(this.spatial){
      this.orbit.fit(bounds,this.w,this.h);
      if(bounds===this.xyzBounds)this.orbit.fullScale=this.orbit.scale;
      this.draw();
    }
    else this.fit(bounds);
  }
  paintGL(picking=false) {
    const g=this.gl,u=this.uniforms,spatial=Boolean(this.spatial);
    // Pick the retained foreground but ignore transient hover so the pointer
    // can still move between papers. The picking shader encodes the paper ID.
    const range=picking?null:this.treeRange;
    const focused=picking?-1:this.focused,retaining=Boolean(range||this.semantic||this.retained?.count);
    g.uniform2ui(u.interval,range?.start??0,range?.end??0);
    g.uniform1i(u.focused,focused);
    g.uniform1i(u.retaining,retaining);
    g.uniform1i(u.contextual,Boolean(this.context));
    if(picking){g.disable(g.BLEND);g.disable(g.DITHER);g.clearColor(0,0,0,0);}
    else {g.enable(g.BLEND);g.enable(g.DITHER);g.clearColor(.949,.957,.929,1);}
    if(spatial||focused>=0||retaining||this.context)g.enable(g.DEPTH_TEST);else g.disable(g.DEPTH_TEST);
    // Equal-depth 2D papers retain the existing draw order by likes.
    // https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/depthFunc
    g.depthFunc(spatial?g.LESS:g.LEQUAL);
    g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
    g.uniform1i(u.spatial,spatial);g.uniform1i(u.picking,picking);
    g.uniform2f(u.center,this.cx,this.cy);g.uniform2f(u.viewport,this.w,this.h);
    g.uniform1f(u.scale,spatial?this.orbit.scale:this.scale);g.uniform1f(u.dpi,this.dpi);
    if(spatial){
      g.uniform3fv(u.target,this.orbit.center);g.uniformMatrix3fv(u.basis,false,this.orbit.basis);
      g.uniform1f(u.depth,this.orbit.depth);
      g.drawArrays(g.POINTS,0,this.live.length);
    }else if(this.elements)g.drawElements(g.POINTS,this.live.length,g.UNSIGNED_INT,0);
    else g.drawArrays(g.POINTS,0,this.live.length);
  }
  draw() {
    cancelAnimationFrame(this.hoverFrame);
    this.serial++;if(this.pending)return;
    this.pending=true;
    if(this.hovered>=0)this.events.hover(-1);
    requestAnimationFrame(()=>{
      this.pending=false;
      const zoom=this.zoomRatio();
      this.canvas.dataset.zoom=zoom;
      if(zoom!==this.lastZoom){this.lastZoom=zoom;this.events.zoom?.();}
      if(this.gl)this.paintGL();else this.paintCanvas(this.serial);
      this.events.frame?.();this.highlight();
    });
  }
  paintCanvas(serial) {
    const ctx=this.ctx;if(!ctx)return;
    this.previewCanvas(this.focused);
    ctx.setTransform(this.dpi,0,0,this.dpi,0,0);ctx.clearRect(0,0,this.w,this.h);
    let j=this.live.length-1;
    const next=()=>{
      if(serial!==this.serial)return;
      const end=Math.max(-1,j-30000);
      for(;j>end;j--){
        const i=this.rank?this.rank[j]:j;if(!this.visible[i])continue;
        const x=this.sx(this.xy[2*i]),y=this.sy(this.xy[2*i+1]),r=radius(this.likes[i]);
        if(x< -r||y< -r||x>this.w+r||y>this.h+r)continue;
        const index=3*i,color=this.colors;
        ctx.fillStyle=ctx.strokeStyle=`rgba(${color[index]},${color[index+1]},${color[index+2]},.8)`;
        ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);if(this.likes[i]<=0)ctx.stroke();else ctx.fill();
      }
      if(j>=0)requestAnimationFrame(next);
    };next();
  }
  // Hovering another paper in the same group only moves the ring. Do not
  // invalidate the camera, picking buffer, label positions or zoom controls.
  preview(row) {
    this.hovered=row;
    const id=row<0?-1:this.nodes[row];
    if(id!==this.focused){
      this.focused=id;
      this.paintPreview();
    }
    this.highlight();
  }
  previewBranch(range){
    // A row change needs only two new endpoints. Leave visibility, the
    // current cut, the retained branch and the picking buffer untouched.
    const gl=this.gl;
    if(gl&&range&&this.uploadedOrder!==range.rows){
      this.buffers.ordinal??=gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER,this.buffers.ordinal);
      gl.bufferData(gl.ARRAY_BUFFER,range.rows,gl.STATIC_DRAW);
      gl.enableVertexAttribArray(this.ordinal);
      gl.vertexAttribIPointer(this.ordinal,1,gl.UNSIGNED_INT,0,0);
      this.uploadedOrder=range.rows;
    }
    this.treeRange=range;
    this.paintPreview();
  }
  paintPreview(){
    if(this.pending)return;
    if(this.gl)this.paintGL();else this.previewCanvas(this.focused);
  }
  previewCanvas(id) {
    cancelAnimationFrame(this.inkFrame);
    const range=this.treeRange,retaining=Boolean(range||this.semantic||this.retained?.count);
    const contextual=Boolean(this.context)&&id<0&&!range&&!this.semantic;
    if(id<0&&!retaining&&!contextual){if(this.ink)this.ink.hidden=true;return;}
    // On browsers without WebGL, keep the progressively rendered base intact.
    // https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API/Tutorial/Optimizing_canvas
    if(!this.ink){
      this.ink=document.createElement("canvas");this.ink.className="cluster-ink";
      this.ink.setAttribute("aria-hidden","true");this.canvas.after(this.ink);
    }
    const layer=this.ink,ctx=layer.getContext("2d");
    layer.classList.toggle("surroundings",contextual);
    layer.width=this.canvas.width;layer.height=this.canvas.height;layer.hidden=false;
    ctx.setTransform(this.dpi,0,0,this.dpi,0,0);
    let i=0,kept=id<0;
    const paint=()=>{
      const color=kept?retainedColor:this.colors.subarray(3*this.hovered,3*this.hovered+3);
      ctx.fillStyle=ctx.strokeStyle="rgb("+color+")";
      const start=performance.now();
      for(;i<this.nodes.length;i++){
        if((i&8191)===0&&performance.now()-start>8){this.inkFrame=requestAnimationFrame(paint);return;}
        if(!this.visible[i])continue;
        if(range){
          const ordinal=range.rows[i];
          if(ordinal<range.start||ordinal>=range.end)continue;
        }else if(kept?this.visible[i]!==2:this.nodes[i]!==id)continue;
        const x=this.sx(this.xy[2*i]),y=this.sy(this.xy[2*i+1]),r=radius(this.likes[i]);
        if(x< -r||y< -r||x>this.w+r||y>this.h+r)continue;
        if(contextual)ctx.fillStyle=ctx.strokeStyle="rgb("+this.colors.subarray(3*i,3*i+3)+")";
        ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);if(this.likes[i]<=0)ctx.stroke();else ctx.fill();
      }
      if(retaining&&!kept){kept=true;i=0;paint();}
    };
    paint();
  }
  highlight() {
    const p=this.pen;p.clearRect(0,0,this.w,this.h);
    // Rerender individual matches with the current camera in both 2D and 3D.
    // Their outline distinguishes them from the union of matching clusters.
    if(this.semantic&&!this.treeRange){
      for(const row of this.semantic.rows)this.ring(row,"#bd4b1f");
    }
    if(this.semanticPaper!==undefined)this.locator(this.semanticPaper);
    if(this.selected!==this.hovered)this.ring(this.selected);
    this.ring(this.hovered);
  }
  // Preview without moving the camera. A directional arrow remains on the edge when a
  // ranked paper lies beyond the current viewport after panning, zooming or rotating.
  locator(i){
    const p=this.pen,[x,y]=this.project(i),cx=this.w/2,cy=this.h/2,dx=x-cx,dy=y-cy;
    const scale=Math.max(Math.abs(dx)/(cx-16),Math.abs(dy)/(cy-16));
    p.save();p.beginPath();
    if(scale>1){
      p.translate(cx+dx/scale,cy+dy/scale);p.rotate(Math.atan2(dy,dx));
      p.moveTo(10,0);p.lineTo(-8,-8);p.lineTo(-8,8);p.closePath();
      p.fillStyle="#a83211";p.fill();
    }else{
      p.arc(x,y,radius(this.likes[i])+8,0,Math.PI*2);
      p.fillStyle="#dc502338";p.fill();
    }
    p.lineWidth=5;p.strokeStyle="white";p.stroke();
    p.lineWidth=2.5;p.strokeStyle="#953303";p.stroke();p.restore();
  }
  ring(i,color="#153c31") {
    if(i<0||!this.visible[i])return;
    const p=this.pen,[x,y]=this.project(i);
    p.beginPath();p.arc(x,y,radius(this.likes[i])+3,0,Math.PI*2);p.lineWidth=4.5;p.strokeStyle="white";p.stroke();
    p.lineWidth=2;p.strokeStyle=color;p.stroke();
  }
  nearest(px,py) {
    if(this.spatial)return this.picker.paperAt(px,py,this);
    const wx=this.cx+(px-this.w/2)/this.scale,wy=this.cy-(py-this.h/2)/this.scale;
    const reach=(radius(this.info.likes[1])+7)/this.scale,[x,X,y,Y]=this.bounds;
    let winner=-1,best=Infinity,inside=false,score=-Infinity;
    for(let a=this.cell(wx-reach,x,X);a<=this.cell(wx+reach,x,X);a++)
      for(let b=this.cell(wy-reach,y,Y);b<=this.cell(wy+reach,y,Y);b++)
        for(let i=this.head[a+256*b];i>=0;i=this.next[i]){
          if(!this.visible[i])continue;
          const r=radius(this.likes[i]),d=(this.sx(this.xy[2*i])-px)**2+(this.sy(this.xy[2*i+1])-py)**2;
          const hit=d<=r*r;
          // A hit on a foreground marker wins over surrounding papers. Within
          // either layer keep the existing likes order and proximity tie break.
          const layer=inside?this.visible[i]-this.visible[winner]:0;
          if((hit&&(!inside||layer>0||layer===0&&(this.likes[i]>score||this.likes[i]===score&&d<best)))||(!inside&&d<best&&d<36)){
            winner=i;inside=hit;score=this.likes[i];best=d;
          }
        }
    return winner;
  }
  controls() {
    const c=this.canvas,pos=e=>{const r=c.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
    const pointers=new Map();
    const clearHover=()=>{cancelAnimationFrame(this.hoverFrame);if(this.hovered>=0)this.events.hover(-1);};
    this.clearHover=clearHover;
    this.zoom=(factor,x=this.w/2,y=this.h/2)=>{
      if(this.spatial){this.orbit.zoom(factor,x,y,this.w,this.h);this.draw();return;}
      const old=this.scale;this.scale=clamp(old*factor,.001,1000000);
      this.cx+=(x-this.w/2)*(1/old-1/this.scale);this.cy-=(y-this.h/2)*(1/old-1/this.scale);this.draw();
    };
    c.onwheel=e=>{e.preventDefault();this.zoom(Math.exp(clamp(-e.deltaY*.0015,-1,1)),...pos(e));};
    c.oncontextmenu=e=>{if(this.spatial)e.preventDefault();};
    c.onpointerdown=e=>{
      clearHover();
      const xy=pos(e);
      const label=e.target.closest("#mapLabels button");
      pointers.set(e.pointerId,{xy,origin:xy,label,moved:false,pan:e.shiftKey||e.button===2});
      if(pointers.size>1)for(const p of pointers.values())p.moved=true;
      c.setPointerCapture(e.pointerId);
    };
    c.onpointermove=e=>{
      const [x,y]=pos(e),drag=pointers.get(e.pointerId);
      if(drag){
        drag.moved ||= Math.hypot(x-drag.origin[0],y-drag.origin[1])>4;
        const [lastX,lastY]=drag.xy,dx=x-lastX,dy=y-lastY;
        if(pointers.size===2){
          const other=[...pointers.values()].find(p=>p!==drag).xy;
          const before=Math.hypot(lastX-other[0],lastY-other[1]),after=Math.hypot(x-other[0],y-other[1]);
          if(before>1&&after>1)this.zoom(after/before,(lastX+other[0])/2,(lastY+other[1])/2);
          if(this.spatial)this.orbit.pan(dx/2,dy/2);
          else{this.cx-=dx/(2*this.scale);this.cy+=dy/(2*this.scale);}
          this.draw();
        }else if(drag.moved){
          if(!this.spatial){this.cx-=dx/this.scale;this.cy+=dy/this.scale;}
          else if(drag.pan||e.shiftKey)this.orbit.pan(dx,dy);
          else this.orbit.rotate(dx*.008,-dy*.008);
          this.draw();
        }
        drag.xy=[x,y];
      }else if(e.pointerType!=="touch"){
        cancelAnimationFrame(this.hoverFrame);
        this.hoverFrame=requestAnimationFrame(()=>this.events.hover(this.nearest(x,y)));
      }
    };
    c.onpointerup=e=>{
      const drag=pointers.get(e.pointerId);pointers.delete(e.pointerId);
      if(!drag||drag.moved||e.button!==0)return;
      // Capture directs pointerup to the canvas even if the gesture started on a name.
      // Only a stationary primary tap should activate the original button.
      if(drag.label){if(drag.label.isConnected)drag.label.click();return;}
      const p=this.nearest(...pos(e));if(p>=0)this.events.select(p);
    };
    c.onlostpointercapture=c.onpointercancel=e=>{pointers.delete(e.pointerId);clearHover();};
    c.onpointerleave=clearHover;
    // Share pointer capture and wheel handling so names never form dead zones for gestures.
    // https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events#capturing_the_pointer
    const names=c.parentElement.querySelector("#mapLabels");
    names.onpointerdown=c.onpointerdown;names.onwheel=c.onwheel;names.oncontextmenu=c.oncontextmenu;
    c.onkeydown=e=>{
      if(e.key==="+"||e.key==="=")this.zoom(1.5);else if(e.key==="-")this.zoom(1/1.5);
      else if(e.key.startsWith("Arrow")){
        const dx=Number(e.key==="ArrowRight")-Number(e.key==="ArrowLeft");
        const dy=Number(e.key==="ArrowUp")-Number(e.key==="ArrowDown");
        if(this.spatial&&e.shiftKey)this.orbit.pan(-dx*45,dy*45);
        else if(this.spatial)this.orbit.rotate(dx*Math.PI/12,dy*Math.PI/12);
        else {this.cx+=dx*45/this.scale;this.cy+=dy*45/this.scale;}
        this.draw();
      }else if(e.key==="Home")this.events.fit();
      else return;
      e.preventDefault();
    };
  }
}
