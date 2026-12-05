// Flat typed arrays keep coordinates on screen while titles and abstracts stay in on-demand shards.
const vertex=`#version 300 es
precision highp float;
in vec2 point; in vec3 color; in float likes; in float visible;
uniform vec2 center,viewport; uniform float scale,dpi;
out vec3 rgb; out float radius,extent,zero;
void main(){
  gl_Position=visible<0.5?vec4(3.,3.,0.,1.):vec4(2.*(point-center)*scale/viewport,0.,1.);
  radius=likes<=0.?1.35:sqrt(likes/10.); zero=likes<=0.?1.:0.;
  extent=2.*(radius+1.); gl_PointSize=extent*dpi; rgb=color;
}`;
const fragment=`#version 300 es
precision highp float;
in vec3 rgb; in float radius,extent,zero; out vec4 pixel;
void main(){
  float d=length(gl_PointCoord-vec2(.5))*extent;
  float a=1.-smoothstep(max(0.,radius-.42),radius+.42,d);
  if(zero>.5) a*=smoothstep(.35,.9,d);
  if(a<.015)discard;
  pixel=vec4(rgb,a*.82);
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
    for(const k of ["center","viewport","scale","dpi"])this.uniforms[k]=gl.getUniformLocation(p,k);
    for(const [key,array,width,type,normal] of [
      ["point",this.xy,2,gl.FLOAT,false],["color",this.colors,3,gl.UNSIGNED_BYTE,true],
      ["likes",this.likes,1,gl.FLOAT,false],["visible",this.visible,1,gl.UNSIGNED_BYTE,false]]) {
      const buf=gl.createBuffer();this.buffers[key]=buf;gl.bindBuffer(gl.ARRAY_BUFFER,buf);
      gl.bufferData(gl.ARRAY_BUFFER,array.byteLength,gl.DYNAMIC_DRAW);
      const loc=gl.getAttribLocation(p,key);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,width,type,normal,0,0);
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
    this.scale=Math.max(.001,this.scale);this.draw();
  }
  sx(x){return (x-this.cx)*this.scale+this.w/2;}
  sy(y){return this.h/2-(y-this.cy)*this.scale;}
  cell(value,min,max){return clamp(Math.floor(256*(value-min)/Math.max(1e-10,max-min)),0,255);}
  addToGrid(i) {
    const [x,X,y,Y]=this.bounds;
    const c=this.cell(this.xy[2*i],x,X)+256*this.cell(this.xy[2*i+1],y,Y);
    this.next[i]=this.head[c];this.head[c]=i;
  }
  put(start,bytes,active) {
    const ints=new Int32Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/4);
    const vals=new Float32Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/4);
    if(vals.length%6)throw Error("Malformed paper positions");
    const stop=start+vals.length/6;
    for(let i=start,j=0;i<stop;i++,j+=6) {
      this.xy[2*i]=vals[j];this.xy[2*i+1]=vals[j+1];this.likes[i]=ints[j+2];this.groups[i]=ints[j+3];
      this.years[i]=ints[j+4];this.tags[i]=ints[j+5];
      this.colors.set(this.palette.get(this.groups[i]),3*i);this.live[i]=1;this.visible[i]=active(i)?1:0;
      this.addToGrid(i);
    }
    this.loaded+=stop-start;
    this.upload("point",this.xy.subarray(2*start,2*stop),8*start);
    this.upload("likes",this.likes.subarray(start,stop),4*start);
    this.upload("color",this.colors.subarray(3*start,3*stop),3*start);
    this.upload("visible",this.visible.subarray(start,stop),start);this.draw();
  }
  positions(array,bounds) {
    this.xy=array;this.bounds=bounds;this.head.fill(-1);
    for(let i=0;i<this.live.length;i++)if(this.live[i])this.addToGrid(i);
    this.upload("point",array);this.fit();
  }
  draw() {
    this.serial++;if(this.pending)return;
    this.pending=true;requestAnimationFrame(()=>{
      this.pending=false;
      if(this.gl) {
        const g=this.gl,u=this.uniforms;g.clear(g.COLOR_BUFFER_BIT);
        g.uniform2f(u.center,this.cx,this.cy);g.uniform2f(u.viewport,this.w,this.h);
        g.uniform1f(u.scale,this.scale);g.uniform1f(u.dpi,this.dpi);
        if(this.elements)g.drawElements(g.POINTS,this.live.length,g.UNSIGNED_INT,0);
        else g.drawArrays(g.POINTS,0,this.live.length);
      }else this.paintCanvas(this.serial);
      this.highlight();
    });
  }
  paintCanvas(serial) {
    const ctx=this.ctx;if(!ctx)return;
    ctx.setTransform(this.dpi,0,0,this.dpi,0,0);ctx.clearRect(0,0,this.w,this.h);
    let j=this.live.length-1;
    const next=()=>{
      if(serial!==this.serial)return;
      const end=Math.max(-1,j-30000);
      for(;j>end;j--){
        const i=this.rank?this.rank[j]:j;if(!this.visible[i])continue;
        const x=this.sx(this.xy[2*i]),y=this.sy(this.xy[2*i+1]),r=radius(this.likes[i]);
        if(x< -r||y< -r||x>this.w+r||y>this.h+r)continue;
        const [a,b,c]=this.palette.get(this.groups[i]);ctx.fillStyle=ctx.strokeStyle=`rgba(${a},${b},${c},.8)`;
        ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);if(this.likes[i]<=0)ctx.stroke();else ctx.fill();
      }
      if(j>=0)requestAnimationFrame(next);
    };next();
  }
  highlight() {
    const p=this.pen;p.clearRect(0,0,this.w,this.h);
    if(this.selected<0||!this.visible[this.selected])return;
    const i=this.selected,x=this.sx(this.xy[2*i]),y=this.sy(this.xy[2*i+1]);
    p.beginPath();p.arc(x,y,radius(this.likes[i])+3,0,Math.PI*2);p.lineWidth=4.5;p.strokeStyle="white";p.stroke();
    p.lineWidth=2;p.strokeStyle="#153c31";p.stroke();
  }
  nearest(px,py) {
    const wx=this.cx+(px-this.w/2)/this.scale,wy=this.cy-(py-this.h/2)/this.scale;
    const reach=(radius(this.info.likes[1])+7)/this.scale,[x,X,y,Y]=this.bounds;
    let winner=-1,best=Infinity,inside=false,score=-Infinity;
    for(let a=this.cell(wx-reach,x,X);a<=this.cell(wx+reach,x,X);a++)
      for(let b=this.cell(wy-reach,y,Y);b<=this.cell(wy+reach,y,Y);b++)
        for(let i=this.head[a+256*b];i>=0;i=this.next[i]){
          if(!this.visible[i])continue;
          const r=radius(this.likes[i]),d=(this.sx(this.xy[2*i])-px)**2+(this.sy(this.xy[2*i+1])-py)**2;
          const hit=d<=r*r;
          if((hit&&(!inside||this.likes[i]>score||(this.likes[i]===score&&d<best)))||(!inside&&d<best&&d<36)){
            winner=i;inside=hit;score=this.likes[i];best=d;
          }
        }
    return winner;
  }
  controls() {
    const c=this.canvas,pos=e=>{const r=c.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
    let drag=null,hoverFrame=0;
    this.zoom=(factor,x=this.w/2,y=this.h/2)=>{
      const old=this.scale;this.scale=clamp(old*factor,.001,1000000);
      this.cx+=(x-this.w/2)*(1/old-1/this.scale);this.cy-=(y-this.h/2)*(1/old-1/this.scale);this.draw();
    };
    c.onwheel=e=>{e.preventDefault();this.zoom(Math.exp(clamp(-e.deltaY*.0015,-1,1)),...pos(e));};
    c.onpointerdown=e=>{drag={xy:pos(e),moved:false,origin:pos(e)};c.setPointerCapture(e.pointerId);};
    c.onpointermove=e=>{
      const [x,y]=pos(e);
      if(drag){
        drag.moved ||= Math.hypot(x-drag.origin[0],y-drag.origin[1])>4;
        if(drag.moved){this.cx-=(x-drag.xy[0])/this.scale;this.cy+=(y-drag.xy[1])/this.scale;this.draw();}
        drag.xy=[x,y];this.events.hover(-1,x,y);
      }else{
        cancelAnimationFrame(hoverFrame);
        hoverFrame=requestAnimationFrame(()=>this.events.hover(this.nearest(x,y),x,y));
      }
    };
    c.onpointerup=e=>{if(drag&&!drag.moved){const p=this.nearest(...pos(e));if(p>=0)this.events.select(p);}drag=null;};
    c.onpointercancel=()=>{drag=null;};c.onpointerleave=()=>this.events.hover(-1,0,0);
    c.onkeydown=e=>{
      if(e.key==="+"||e.key==="=")this.zoom(1.5);else if(e.key==="-")this.zoom(1/1.5);
      else if(e.key.startsWith("Arrow")){
        if(e.key==="ArrowLeft")this.cx-=45/this.scale;if(e.key==="ArrowRight")this.cx+=45/this.scale;
        if(e.key==="ArrowUp")this.cy+=45/this.scale;if(e.key==="ArrowDown")this.cy-=45/this.scale;
        this.draw();
      }else return;e.preventDefault();
    };
  }
}
