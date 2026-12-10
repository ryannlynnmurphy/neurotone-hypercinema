// Batched WebGL2 backend for the artwork's existing vector paths and optical sprites.
// Individual lines and dots become GPU instances. Additive ordering is commutative.
const VERT_LINE=`#version 300 es
precision highp float;
layout(location=0) in vec4 ends;
layout(location=1) in vec4 ink;
layout(location=2) in float width;
uniform vec2 resolution;
out vec4 color;
out float side;
out float halfWidth;
void main(){
 vec2 a=ends.xy,b=ends.zw,d=b-a; float len=max(length(d),.0001);
 vec2 n=vec2(-d.y,d.x)/len;
 int i=gl_VertexID; float u=(i==1||i==2||i==4)?1.:0.;
 float v=(i==0||i==1||i==3)?-1.:1.;
 // triangle strip expanded as six vertices
 if(i==2) v=1.; if(i==3) v=-1.;
 if(i==4) {u=1.;v=1.;} if(i==5){u=0.;v=1.;}
 halfWidth=max(width*.5,.42);
 float h=halfWidth+.65;
 vec2 p=mix(a,b,u)+n*h*v;
 side=h*v;color=ink; color.a*=min(1.,width/.84);
 gl_Position=vec4(2.*p.x/resolution.x-1.,1.-2.*p.y/resolution.y,0.,1.);
}`;
const FRAG_LINE=`#version 300 es
precision highp float;
in vec4 color; in float side; in float halfWidth; out vec4 result;
void main(){float a=(1.-smoothstep(max(0.,halfWidth-.55),halfWidth+.65,abs(side)))*color.a;result=vec4(color.rgb*a,1.);}`;
const VERT_QUAD=`#version 300 es
precision highp float;
layout(location=0) in vec2 origin;
layout(location=1) in vec4 basis;
layout(location=2) in vec4 ink;
uniform vec2 resolution;
out vec2 uv;out vec4 color;
void main(){
 int i=gl_VertexID;
 uv=vec2((i==1||i==2||i==4)?1.:0.,(i==2||i==4||i==5)?1.:0.);
 vec2 p=origin+basis.xy*uv.x+basis.zw*uv.y;
 gl_Position=vec4(2.*p.x/resolution.x-1.,1.-2.*p.y/resolution.y,0.,1.);color=ink;
}`;
const FRAG_QUAD=`#version 300 es
precision highp float;
in vec2 uv;in vec4 color;uniform sampler2D sprite;uniform bool textured;out vec4 result;
void main(){vec4 texel=textured?texture(sprite,uv):vec4(1.);result=vec4(texel.rgb*color.rgb*texel.a*color.a,1.);}`;
class Batch{
 constructor(stride){this.stride=stride;this.data=new Float32Array(stride*4096);this.n=0;}
 reset(){this.n=0;}
 reserve(){const i=this.n*this.stride;this.n++;if(i+this.stride>this.data.length){const a=new Float32Array(this.data.length*2);a.set(this.data);this.data=a;}return i;}
}
const colorCache=new Map();
function color(v){if(colorCache.has(v))return colorCache.get(v);let r=1,g=1,b=1,a=1;
 if(typeof v==='string'&&v[0]==='#'){
  let s=v.slice(1);if(s.length===3)s=s.split('').map(c=>c+c).join('');
  r=parseInt(s.slice(0,2),16)/255;g=parseInt(s.slice(2,4),16)/255;b=parseInt(s.slice(4,6),16)/255;
  if(s.length>=8)a=parseInt(s.slice(6,8),16)/255;
 }else if(typeof v==='string'&&v.startsWith('rgba')){const p=v.match(/[\d.]+/g).map(Number);[r,g,b,a]=[p[0]/255,p[1]/255,p[2]/255,p[3]];}
 const c=[r,g,b,a];colorCache.set(v,c);return c;
}
class Gradient{
 constructor(x,y,x1,y1){const dx=x1-x,dy=y1-y;Object.assign(this,{x,y,dx,dy,d:dx*dx+dy*dy||1,stops:[],tmp:[0,0,0,0]});}
 addColorStop(t,v){this.stops.push([t,color(v)]);}
 at(x,y){const t=Math.max(0,Math.min(1,((x-this.x)*this.dx+(y-this.y)*this.dy)/this.d));const s=this.stops;let j=1;while(j<s.length-1&&t>s[j][0])j++;const [u,a]=s[j-1],[v,b]=s[j],f=Math.max(0,Math.min(1,(t-u)/(v-u||1)));for(let k=0;k<4;k++)this.tmp[k]=a[k]+(b[k]-a[k])*f;return this.tmp;}
}
function program(gl,vs,fs){const p=gl.createProgram();for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));gl.attachShader(p,s);gl.deleteShader(s);}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
export class GPUContext{
 constructor(canvas,gl=canvas.getContext('webgl2',{alpha:false,antialias:false,powerPreference:'high-performance',preserveDrawingBuffer:false})){
  if(!gl)throw Error('WebGL2 not available');
  this.canvas=canvas;this.gl=gl;this.lines=new Batch(9);this.quads=new Batch(10);this.sprites=new Map();
  this.lineProgram=program(gl,VERT_LINE,FRAG_LINE);this.quadProgram=program(gl,VERT_QUAD,FRAG_QUAD);
  this.lineResolution=gl.getUniformLocation(this.lineProgram,'resolution');this.quadResolution=gl.getUniformLocation(this.quadProgram,'resolution');this.textured=gl.getUniformLocation(this.quadProgram,'textured');
  this.lineVAO=this.vao(9,[4,4,1]);this.quadVAO=this.vao(10,[2,4,4]);
  this.globalAlpha=1;this.strokeStyle='#fff';this.fillStyle='#fff';this.lineWidth=1;this.globalCompositeOperation='source-over';
  this.m=[1,0,0,1,0,0];this.stack=[];this.path=[];this.dash=[];this.clips=[];
 }
 vao(stride,attrs){const g=this.gl,vao=g.createVertexArray(),buffer=g.createBuffer();g.bindVertexArray(vao);g.bindBuffer(g.ARRAY_BUFFER,buffer);let offset=0;attrs.forEach((count,i)=>{g.enableVertexAttribArray(i);g.vertexAttribPointer(i,count,g.FLOAT,false,stride*4,offset*4);g.vertexAttribDivisor(i,1);offset+=count;});g.bindVertexArray(null);return {vao,buffer};}
 beginFrame(){this.lines.reset();this.quads.reset();for(const s of this.sprites.values())s.batch.reset();this.clips=[];this.stack=[];this.globalAlpha=1;this.m=[1,0,0,1,0,0];this.globalCompositeOperation='source-over';this.dash=[];}
 setTransform(a,b,c,d,e,f){this.m=[a,b,c,d,e,f];}
 save(){this.stack.push([this.m.slice(),this.globalAlpha,this.strokeStyle,this.fillStyle,this.lineWidth,this.globalCompositeOperation,this.dash.slice()]);}
 restore(){const s=this.stack.pop();if(s)[this.m,this.globalAlpha,this.strokeStyle,this.fillStyle,this.lineWidth,this.globalCompositeOperation,this.dash]=s;}
 translate(x,y){const m=this.m;m[4]+=m[0]*x+m[2]*y;m[5]+=m[1]*x+m[3]*y;}
 rotate(r){const m=this.m,c=Math.cos(r),s=Math.sin(r),a=m[0],b=m[1],d=m[2],e=m[3];m[0]=a*c+d*s;m[1]=b*c+e*s;m[2]=d*c-a*s;m[3]=e*c-b*s;}
 beginPath(){this.path.length=0;this.start=-1;}
 moveTo(x,y){this.path.push(NaN,NaN,x,y);this.start=this.path.length-2;}
 lineTo(x,y){this.path.push(x,y);}
 closePath(){if(this.start>=0)this.lineTo(this.path[this.start],this.path[this.start+1]);}
 rect(x,y,w,h){this.moveTo(x,y);this.lineTo(x+w,y);this.lineTo(x+w,y+h);this.lineTo(x,y+h);this.closePath();}
 clip(){const m=this.m,p=this.path;this.clips=[];for(let j=0;j<p.length;j+=12){if(!Number.isNaN(p[j]))break;const x=p[j+2],y=p[j+3],w=p[j+4]-x,h=p[j+7]-y;this.clips.push([x*m[0]+m[4],y*m[3]+m[5],w*m[0],h*m[3]]);}}
 setLineDash(a){this.dash=a;}
 arc(x,y,r,a,b){this.ellipse(x,y,r,r,0,a,b);}
 ellipse(x,y,rx,ry,rot,a,b){const n=Math.max(12,Math.min(512,Math.ceil(Math.abs(b-a)*Math.max(rx,ry)*Math.hypot(this.m[0],this.m[1])/7)));let cr=Math.cos(rot),sr=Math.sin(rot);for(let i=0;i<=n;i++){const u=a+(b-a)*i/n,c=Math.cos(u)*rx,s=Math.sin(u)*ry,px=x+c*cr-s*sr,py=y+c*sr+s*cr;i?this.lineTo(px,py):this.moveTo(px,py);}}
 createLinearGradient(x,y,x1,y1){return new Gradient(x,y,x1,y1);}
 // Existing art uses source-over only for the black clear and preview outlines.
 get bounds(){return [this.canvas.width,this.canvas.height];}
 segment(x0,y0,x1,y1,col,width){const m=this.m,a=x0*m[0]+y0*m[2]+m[4],b=x0*m[1]+y0*m[3]+m[5],c=x1*m[0]+y1*m[2]+m[4],d=x1*m[1]+y1*m[3]+m[5],pad=width+2;
  if((a< -pad&&c< -pad)||(b< -pad&&d< -pad)||(a>this.canvas.width+pad&&c>this.canvas.width+pad)||(b>this.canvas.height+pad&&d>this.canvas.height+pad))return;
  const alpha=col[3]*this.globalAlpha;if(alpha<=.0001||Math.abs(a-c)+Math.abs(b-d)<.001)return;
  const i=this.lines.reserve(),o=this.lines.data;o[i]=a;o[i+1]=b;o[i+2]=c;o[i+3]=d;o[i+4]=col[0];o[i+5]=col[1];o[i+6]=col[2];o[i+7]=alpha;o[i+8]=width;
 }
 stroke(){const p=this.path,style=this.strokeStyle,grad=style instanceof Gradient,col=grad?null:color(style),w=this.lineWidth*Math.hypot(this.m[0],this.m[1]);if(this.globalAlpha<=0)return;
  let x=NaN,y=NaN,dashIndex=0,dashUsed=0;
  for(let i=0;i<p.length;i+=2){const nx=p[i],ny=p[i+1];
   if(Number.isNaN(nx)){x=NaN;dashIndex=0;dashUsed=0;continue;}
   if(!Number.isNaN(x)){let ink=grad?style.at((x+nx)/2,(y+ny)/2):col;
    if(!this.dash.length)this.segment(x,y,nx,ny,ink,w);
    else{const dx=nx-x,dy=ny-y,len=Math.hypot(dx,dy);let t=0;while(t<len-.00001){const lenDash=Math.max(.01,this.dash[dashIndex]),step=Math.min(len-t,lenDash-dashUsed);if(dashIndex%2===0)this.segment(x+dx*t/len,y+dy*t/len,x+dx*(t+step)/len,y+dy*(t+step)/len,ink,w);t+=step;dashUsed+=step;if(dashUsed>=lenDash-.00001){dashUsed=0;dashIndex=(dashIndex+1)%this.dash.length;}}}
   }x=nx;y=ny;
  }
 }
 strokeRect(x,y,w,h){this.beginPath();this.rect(x,y,w,h);this.stroke();}
 quad(batch,x,y,w,h,col){const m=this.m,a=x*m[0]+y*m[2]+m[4],b=x*m[1]+y*m[3]+m[5],ux=m[0]*w,uy=m[1]*w,vx=m[2]*h,vy=m[3]*h,dx=Math.abs(ux)+Math.abs(vx),dy=Math.abs(uy)+Math.abs(vy);
  if(a+dx<0||b+dy<0||a-dx>this.canvas.width||b-dy>this.canvas.height)return;
  const alpha=col[3]*this.globalAlpha;if(alpha<=.0001)return;
  const i=batch.reserve(),o=batch.data;o[i]=a;o[i+1]=b;o[i+2]=ux;o[i+3]=uy;o[i+4]=vx;o[i+5]=vy;o[i+6]=col[0];o[i+7]=col[1];o[i+8]=col[2];o[i+9]=alpha;
 }
 fillRect(x,y,w,h){if(this.globalCompositeOperation!=='lighter')return;
  // Subpixel grains retain their optical energy instead of flickering out.
  const m=this.m,scale=Math.hypot(m[0],m[1]),min=1.15/Math.max(scale,.001),ww=Math.max(w,min),hh=Math.max(h,min);
  const old=this.globalAlpha;this.globalAlpha*=w*h/(ww*hh);
  this.quad(this.quads,x-(ww-w)/2,y-(hh-h)/2,ww,hh,color(this.fillStyle));this.globalAlpha=old;
 }
 drawImage(image,x,y,w=image.width,h=image.height){let s=this.sprites.get(image);if(!s){const g=this.gl,tex=g.createTexture();g.bindTexture(g.TEXTURE_2D,tex);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,image);s={tex,batch:new Batch(10)};this.sprites.set(image,s);}this.quad(s.batch,x,y,w,h,[1,1,1,1]);}
 uploadAndDraw(batch,vao){if(!batch.n)return;const g=this.gl;g.bindVertexArray(vao.vao);g.bindBuffer(g.ARRAY_BUFFER,vao.buffer);g.bufferData(g.ARRAY_BUFFER,batch.data.subarray(0,batch.n*batch.stride),g.STREAM_DRAW);g.drawArraysInstanced(g.TRIANGLES,0,6,batch.n);}
 endFrame(){const g=this.gl,W=this.canvas.width,H=this.canvas.height;g.viewport(0,0,W,H);g.disable(g.SCISSOR_TEST);g.clearColor(0,.003,.007,1);g.clear(g.COLOR_BUFFER_BIT);g.enable(g.BLEND);g.blendFunc(g.ONE,g.ONE);g.enable(g.SCISSOR_TEST);
 const draw=()=>{g.useProgram(this.lineProgram);g.uniform2f(this.lineResolution,W,H);this.uploadAndDraw(this.lines,this.lineVAO);g.useProgram(this.quadProgram);g.uniform2f(this.quadResolution,W,H);g.uniform1i(this.textured,0);this.uploadAndDraw(this.quads,this.quadVAO);g.uniform1i(this.textured,1);g.activeTexture(g.TEXTURE0);for(const s of this.sprites.values()){if(!s.batch.n)continue;g.bindTexture(g.TEXTURE_2D,s.tex);this.uploadAndDraw(s.batch,this.quadVAO);}};
  for(const [x,y,w,h] of this.clips.length?this.clips:[[0,0,W,H]]){const l=Math.max(0,Math.round(x)),r=Math.min(W,Math.round(x+w)),t=Math.max(0,Math.round(y)),b=Math.min(H,Math.round(y+h));if(r<=l||b<=t)continue;g.scissor(l,H-b,r-l,b-t);draw();}
  g.disable(g.SCISSOR_TEST);g.bindVertexArray(null);
 }
}
