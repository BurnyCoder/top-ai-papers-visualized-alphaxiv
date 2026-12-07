// Orthographic projection keeps a paper's like-encoded diameter constant as it moves in depth.
export class Orbit {
  constructor(bounds,width,height) {
    this.yaw=0;this.pitch=0;
    this.depth=Math.max(.001,Math.hypot(bounds[1]-bounds[0],bounds[3]-bounds[2],bounds[5]-bounds[4]))*1.01;
    this.rotate(0,0);
    this.fit(bounds,width,height);
  }
  rotate(horizontal,vertical) {
    this.yaw+=horizontal;
    this.pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,this.pitch+vertical));
    const c=Math.cos(this.yaw),s=Math.sin(this.yaw),p=Math.cos(this.pitch),q=Math.sin(this.pitch);
    // Columns map world axes into camera right, up and toward-camera components in GLSL.
    this.basis=new Float32Array([c,-s*q,s*p, 0,p,q, -s,-c*q,c*p]);
  }
  fit(bounds,width,height) {
    this.center=[0,1,2].map(axis=>(bounds[axis*2]+bounds[axis*2+1])/2);
    // Project the visible bounding box onto the same right and up axes used by the point shader.
    const dx=bounds[1]-bounds[0],dy=bounds[3]-bounds[2],dz=bounds[5]-bounds[4];
    const span=axis=>Math.abs(this.basis[axis])*dx+Math.abs(this.basis[axis+3])*dy+Math.abs(this.basis[axis+6])*dz;
    this.scale=Math.max(.001,Math.min(1e6,(width-45)/Math.max(.001,span(0)),(height-45)/Math.max(.001,span(1))));
  }
  pan(dx,dy) {
    for(let i=0;i<3;i++)this.center[i]+=(-dx*this.basis[3*i]+dy*this.basis[3*i+1])/this.scale;
  }
  zoom(factor,x,y,width,height) {
    const old=this.scale;
    this.scale=Math.max(.001,Math.min(1e6,old*factor));
    this.pan((x-width/2)*(1-this.scale/old),(y-height/2)*(1-this.scale/old));
  }
  project(xyz,row,width,height) {
    let x=0,y=0;
    for(let i=0;i<3;i++){
      const offset=xyz[row*3+i]-this.center[i];
      x+=offset*this.basis[3*i];y+=offset*this.basis[3*i+1];
    }
    return [width/2+x*this.scale,height/2-y*this.scale];
  }
}

// Pick with the same point shader, depth test and visibility mask as the displayed scene.
// https://webgl2fundamentals.org/webgl/lessons/webgl-picking.html
export class PickBuffer {
  constructor(gl) {
    this.gl=gl;
    this.frame=gl.createFramebuffer();
    this.color=gl.createRenderbuffer();this.depth=gl.createRenderbuffer();
    this.revision=-1;
  }
  paperAt(x,y,plot) {
    const gl=this.gl,w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
    gl.bindFramebuffer(gl.FRAMEBUFFER,this.frame);
    try {
      if(this.width!==w||this.height!==h){
        for(const [buffer,format,attachment] of [[this.color,gl.RGBA8,gl.COLOR_ATTACHMENT0],
                                                 [this.depth,gl.DEPTH_COMPONENT24,gl.DEPTH_ATTACHMENT]]){
          gl.bindRenderbuffer(gl.RENDERBUFFER,buffer);gl.renderbufferStorage(gl.RENDERBUFFER,format,w,h);
          gl.framebufferRenderbuffer(gl.FRAMEBUFFER,attachment,gl.RENDERBUFFER,buffer);
        }
        if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("3D picking buffer is incomplete");
        this.width=w;this.height=h;this.revision=-1;
      }
      if(this.revision!==plot.serial){
        plot.paintGL(true);
        this.revision=plot.serial;
      }
      const px=Math.max(0,Math.min(w-1,Math.floor(x*w/plot.w)));
      const py=Math.max(0,Math.min(h-1,h-1-Math.floor(y*h/plot.h)));
      // The exact pointer pixel wins. The surrounding pixels also let a tap land inside a hollow marker.
      const pad=Math.ceil(2*plot.dpi),left=Math.max(0,px-pad),bottom=Math.max(0,py-pad);
      const width=Math.min(w,px+pad+1)-left,height=Math.min(h,py+pad+1)-bottom;
      const bytes=new Uint8Array(width*height*4);
      gl.readPixels(left,bottom,width,height,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
      let winner=-1,best=Infinity;
      for(let j=0;j<width*height;j++){
        const k=4*j,id=bytes[k]+256*bytes[k+1]+65536*bytes[k+2]+16777216*bytes[k+3];
        const distance=(left+j%width-px)**2+(bottom+Math.floor(j/width)-py)**2;
        if(id&&distance<best){best=distance;winner=id-1;}
      }
      return winner;
    } finally {gl.bindFramebuffer(gl.FRAMEBUFFER,null);}
  }
}
