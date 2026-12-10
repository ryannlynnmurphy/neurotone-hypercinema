import {Optics} from './optical.mjs';
import {renderArchitecture} from './architecture.mjs';
import {rand,clamp,smooth,TAU} from './physics.mjs';
import {RING_LIFE} from './heartbeat.mjs';
const ice=['#719bcf','#a7c8ed','#e1d6ef','#fff0d9','#e9f4ff','#ffffff','#91dbed','#d9b5f1'];
const spectrum=['#765dcf','#527fee','#47b3f6','#76f0d6','#d3eea7','#ffdb91','#f4a081','#df8dbe'];
const spectral=t=>spectrum[Math.min(7,Math.max(0,Math.floor(t*8)))];
export class Artwork{
 constructor(canvas,L,makeCanvas,context=null){
  this.canvas=canvas;this.g=context||canvas.getContext('2d',{alpha:false});this.L=L;this.scale=L.h/1080;
  this.glow=makeCanvas(128,128);let g=this.glow.getContext('2d'),r=g.createRadialGradient(64,64,0,64,64,64);
  for(const [k,c] of [[0,'#fff'],[.055,'#fffdf4'],[.14,'rgba(245,245,255,.95)'],[.24,'rgba(205,219,249,.44)'],[.48,'rgba(130,155,220,.10)'],[1,'rgba(20,30,65,0)']])r.addColorStop(k,c);
  g.fillStyle=r;g.fillRect(0,0,128,128);
  this.glitches=Array.from({length:80},(_,i)=>({x:rand(i+4900),y:rand(i+5900),w:rand(i+6900),h:rand(i+7900),p:rand(i+8900),type:i%8}));
  this.glass=Array.from({length:8},(_,i)=>this.makeGlass(makeCanvas,i));this.optics=new Optics(makeCanvas,L);this.styles=[];
  this.waveSpeed=L.extent*1.48/RING_LIFE;
  this.shocks=new Float32Array(Math.ceil(L.extent*3.3/(8*this.scale))+4);
 }
 makeGlass(makeCanvas,i){
  const c=makeCanvas(320,160),g=c.getContext('2d'),W=320,H=160;
  const rng=n=>rand(10000+i*731+n*7);
  g.clearRect(0,0,W,H);g.globalCompositeOperation='lighter';
  const baseY=65+rng(1)*55;
  for(let j=0;j<13;j++){
   const w=18+Math.floor(rng(j+18)*6)*15,h=12+Math.floor(rng(j+121)*5)*13;
   const x=12+Math.floor(rng(j+211)*13)*20,y=Math.max(5,Math.min(H-h-8,baseY-h+rng(j+312)*17));
   const color=spectral(rng(j+413)),brightness=.19+rng(j+514)*.39;
   // The transparent pane is darkest on top, refracted light concentrated at its edge.
   let face=g.createLinearGradient(x,y,x+w*.35,y+h);
   face.addColorStop(0,'rgba(65,95,125,0)');face.addColorStop(.40,'rgba(80,120,155,.14)');face.addColorStop(.75,'rgba(110,160,190,.35)');face.addColorStop(.92,color+'b0');face.addColorStop(1,'#fffbef');
   g.globalAlpha=brightness;g.fillStyle=face;g.fillRect(x,y,w,h);
   g.globalAlpha=.18+rng(j+615)*.26;g.strokeStyle='#bed3e2';g.lineWidth=.6;g.strokeRect(x,y,w,h);
   // A stepped prism spectrum along two edges, not a solid rainbow rectangle.
   let edge=g.createLinearGradient(x,y,x+w,y);for(let k=0;k<8;k++)edge.addColorStop(k/7,spectrum[k]);
   const eh=1.15+rng(j+716)*3.1;g.fillStyle=edge;g.globalAlpha=.75+rng(j+817)*.23;g.fillRect(x,y+h-eh,w,eh);
   g.globalAlpha=.24+rng(j+918)*.32;g.fillRect(x,y+h-eh-2,w,1.15);g.fillRect(x+1,y+h-eh-5,w*.86,1);
   // Broad diffractive halo hugs the luminous bottom edge.
   const bloom=g.createLinearGradient(x,y+h-15,x,y+h+5);bloom.addColorStop(0,'rgba(33,58,80,0)');bloom.addColorStop(.63,color);bloom.addColorStop(.78,'#e9f6ff');bloom.addColorStop(1,'rgba(44,78,99,0)');
   g.fillStyle=bloom;g.globalAlpha=.15+rng(j+920)*.25;g.fillRect(x,y+h-15,w,20);
   g.fillStyle=color;g.globalAlpha=.20;g.fillRect(x,y,1,h);g.fillRect(x+w-.8,y,1,h);
   // Split small glass facets inside the cell.
   g.globalAlpha=.12;g.fillStyle='#e4f5ff';g.beginPath();g.moveTo(x,y+h);g.lineTo(x+w*.32,y+h*.24);g.lineTo(x+w*.78,y+h);g.closePath();g.fill();
   if(rng(j+1019)>.48){
    g.globalAlpha=.78;g.fillStyle='#fff9e6';g.fillRect(x+w*(.12+rng(j+1020)*.55),y+h-1.2,w*.17,1.4);
    // Fine displaced fragments extend horizontally past the glass.
    for(let k=0;k<6;k++){const yy=y+h-7+k*2.7,len=w*(.4+rng(j*10+k+1111)*1.2);g.globalAlpha=.075+rng(j*12+k+1118)*.18;g.fillStyle=spectrum[(j+k)%8];g.fillRect(x-len*.2,yy,len,.7);}
   }
  }
  // One shared light seam ties together the independent translucent cells.
  let grad=g.createLinearGradient(0,0,W,0);grad.addColorStop(0,'#18273d00');grad.addColorStop(.29,'#7eeeff');grad.addColorStop(.5,'#fff9ef');grad.addColorStop(.68,'#ffe1a4');grad.addColorStop(1,'#231b3900');
  g.globalAlpha=.35;g.fillStyle=grad;g.fillRect(0,baseY,W,.9);g.globalAlpha=.15;g.fillRect(16,baseY-3,W-32,7);
  return c;
 }
 dimensions(view){const L=this.L;return view==='triptych'?{x:L.x0-36*this.scale,y:L.y0-40*this.scale,width:L.x1-L.x0+72*this.scale,height:L.y1-L.y0+80*this.scale}:L.screens[view]||L.c;}
 sprite(x,y,r,a){const g=this.g;g.globalAlpha=a;g.drawImage(this.glow,x-r,y-r,r*2,r*2);}
 line(x,y,x2,y2,c,a,w){const g=this.g;g.strokeStyle=c;g.globalAlpha=a;g.lineWidth=w;g.beginPath();g.moveTo(x,y);g.lineTo(x2,y2);g.stroke();}
 flare(x,y,r,a){
  let f=this.scale;this.sprite(x,y,r*.65,a*.8);
  for(let k=0;k<8;k++){let off=(k-3.5)*.78*f;this.line(x-r,y+off,x+r,y+off,spectrum[k],a*.26,.62*f);this.line(x+off,y-r*.77,x+off,y+r*.77,spectrum[k],a*.18,.59*f);}
  this.line(x-r*.72,y,x+r*.72,y,'#fff4d9',a*.50,.68*f);this.line(x,y-r*.62,x,y+r*.62,'#e0eaff',a*.44,.65*f);
  this.line(x-r*.24,y-r*.24,x+r*.24,y+r*.24,'#f4faff',a*.34,.7*f);this.line(x+r*.24,y-r*.24,x-r*.24,y+r*.24,'#f4faff',a*.34,.7*f);
  const g=this.g;g.globalAlpha=a;g.fillStyle='#fff';g.fillRect(x-f,y-f,2*f,2*f);
 }
 draw(frame,view='triptych'){
  this.g.beginFrame?.();
  const g=this.g,L=this.L,c=this.canvas,W=c.width,H=c.height,rect=this.dimensions(view),s=Math.min(W/rect.width,H/rect.height),f=this.scale;
  g.setTransform(1,0,0,1,0,0);g.globalCompositeOperation='source-over';g.globalAlpha=1;g.fillStyle=view==='triptych'?'#090a0d':'#000102';g.fillRect(0,0,W,H);
  g.setTransform(s,0,0,s,(W-rect.width*s)/2-rect.x*s,(H-rect.height*s)/2-rect.y*s);
  g.save();g.beginPath();for(const a of (view==='triptych'?Object.values(L.screens):[rect]))g.rect(a.x,a.y,a.width,a.height);g.clip();
  g.fillStyle='#000102';g.fillRect(L.x0,L.y0,L.x1-L.x0,L.y1-L.y0);
  if(frame){
   this.rect=rect;this.ages=frame.beatAges||[];this.strength=frame.waveResonance??1;
   this.buildShock();g.globalCompositeOperation='lighter';
   const q=Math.min(1,(1-.40*Math.pow(Math.abs(frame.roll),1.1))*(frame.lightIntensity??1));
   // ALL viewports draw the same global field, cropped only by the output screen.
   this.grid(frame);this.rings(frame);this.optics.draw(this,frame,q*(frame.radialField??.95));this.crystals(frame,q*(frame.radialField??.95));renderArchitecture(this,{...frame,architecture:frame.architecture*q});this.optics.axis(this,frame,q);this.grains(frame);
  }
  g.restore();g.globalAlpha=1;g.globalCompositeOperation='source-over';
  if(view==='triptych'){g.strokeStyle='#252a32';g.lineWidth=1/s;for(const a of Object.values(L.screens))g.strokeRect(a.x,a.y,a.width,a.height);}
  g.setTransform(1,0,0,1,0,0);g.endFrame?.();
 }
 contains(x,y,pad=0){const r=this.rect;return x>=r.x-pad&&y>=r.y-pad&&x<=r.x+r.width+pad&&y<=r.y+r.height+pad;}
 buildShock(){
  const f=this.scale,ds=8*f,ages=this.ages;
  for(let j=0;j<this.shocks.length;j++){
   const r=j*ds;let a=0;
   for(const age of ages){if(age<0||age>=RING_LIFE)continue;const d=r-age*this.waveSpeed,width=(48+age*14)*f;
    if(Math.abs(d)>width*5)continue;
    a+=Math.sin(d*.045/f)*Math.exp(-Math.abs(d)/width)*Math.exp(-age*.42);
   }this.shocks[j]=a*this.strength;
  }
 }
 shock(r){let u=r/(8*this.scale),i=Math.floor(u);return i>=0&&i+1<this.shocks.length?this.shocks[i]*(1-u+i)+this.shocks[i+1]*(u-i):0;}
 grid(frame){
  const L=this.L,g=this.g,f=this.scale,sig=frame.signals,t=frame.time,opacity=frame.gridOpacity??.21;
  if(opacity<=0)return;
  const eeg=(x,z)=>Math.sin(x/f*(.012+.013*sig.beta)+z*.48-t*(.8+sig.beta))+.45*Math.sin(x/f*.042-z*.31-t*1.9)+.2*Math.sin(x/f*.097+z*.82+t);
  const yy=(x,z,d)=>L.cy+45*f+Math.pow(d,1.7)*(L.y1-L.cy-45*f)+eeg(x,z)*(5+d*16)*f*(.55+sig.alpha);
  g.strokeStyle='#8aa2c1';g.lineWidth=.9*f;
  for(let z=0;z<36;z++){
   let d=z/35;g.globalAlpha=opacity*(.55+d*.25);g.beginPath();
   let a=L.x0-30*f,b=L.x1+30*f;
   for(let x=a;x<=b;x+=12*f){let y=yy(x,z,d);x===a?g.moveTo(x,y):g.lineTo(x,y);}g.stroke();
  }
  const n=Math.ceil((L.x1-L.x0)/(48*f));
  for(let j=-n;j<=n;j++){
   g.globalAlpha=opacity*.36;g.strokeStyle=j%4===0?'#c1d8ec':'#597ca2';g.lineWidth=.75*f;g.beginPath();
   for(let i=0;i<36;i++){let d=i/35,x=L.cx+j*(29+Math.pow(d,1.1)*85)*f,y=yy(x,i,d);i===0?g.moveTo(x,y):g.lineTo(x,y);}g.stroke();
  }
  // Very faint technical grid behind the upper signal field, extending to side panels.
  for(let x=L.x0;x<=L.x1;x+=105*f)this.line(x,L.y0,x,L.y1,'#6380a5',opacity*.10,.6*f);
  for(let y=L.y0;y<=L.cy;y+=105*f)this.line(L.x0,y,L.x1,y,'#6380a5',opacity*.10,.6*f);
 }
 rings(frame){
  const g=this.g,L=this.L,f=this.scale,x=L.cx,y=L.cy,t=frame.time;
  g.lineWidth=.85*f;g.setLineDash([1.3*f,7.8*f]);g.strokeStyle='#f4dce6';
  for(let r=260*f;r<L.extent*1.15;r+=195*f){
   g.globalAlpha=.26+Math.abs(this.shock(r))*.11;g.beginPath();g.arc(x,y,r,0,TAU);g.stroke();
  }g.setLineDash([]);
  for(const age of this.ages){
   if(age<.02||age>=RING_LIFE)continue;
   let R=age*this.waveSpeed,b=t-age,fade=Math.exp(-age*.39)*Math.min(1,age*6)*(1-smooth(5.4,RING_LIFE,age))*this.strength;
   // Irregular refractive pressure crest, soft internal echo and fine electric-blue/silver edges.
   for(let k=6;k>=0;k--){
    let r=R-k*(5+age*3.5)*f;if(r<1)continue;
    g.lineWidth=(k===0?1.45+age*.10:k===1?3.8:2+k*2.4)*f;g.globalAlpha=clamp(fade*(k===0?.19:k===1?.063:.032*(1-k/8)));
    g.strokeStyle=k%2?'#77a9ef':'#dae8ff';g.beginPath();
    for(let j=0;j<=360;j++){
     let a=j/360*TAU,w=((3+age*3)*(Math.sin(a*9+b*1.3)+.45*Math.sin(a*27-t*1.2))+(2+age)*Math.sin(a*51+b))*f;
     let d=r+w,px=x+Math.cos(a)*d,py=y+Math.sin(a)*d;j?g.lineTo(px,py):g.moveTo(px,py);
    }g.closePath();g.stroke();
   }
  }
 }
 crystals(frame,q){
  const g=this.g,L=this.L,f=this.scale,t=frame.time;
  for(const z of this.glitches){
   const px=L.x0+z.x*(L.x1-L.x0),py=z.type%3===0?L.cy-8*f:L.y0+z.y*(L.y1-L.y0);
   if(!this.contains(px,py,160*f))continue;
   const ww=(58+z.w*z.w*135)*f,hh=(24+z.h*z.h*62)*f;
   const a=(.32+z.p*z.p*.53)*q*(.6+.8*frame.signals.theta)*(.83+.17*Math.sin(t*.5+z.p*TAU));
   g.globalAlpha=clamp(a);g.drawImage(this.glass[z.type],px-ww*.5,py-hh*.5,ww,hh);
   if(z.p>.63)this.optics.node(g,px,py+hh*.12,0,ww*.85,hh*.56,a*.68,z.type%6);
  }
 }
 grains(frame){
  const g=this.g,L=this.L,f=this.scale,n=frame.count;
  if(this.styles.length!==n)this.styles=Array.from({length:n},(_,i)=>({s:rand(i+171),size:(.7+Math.pow(rand(i+738),2.8)*2.4)*f,color:ice[i%8]}));
  for(let i=0;i<n;i++){
   let x=frame.x[i],y=frame.y[i];if(!this.contains(x,y,30*f))continue;
   const st=frame.state[i],{s,size,color}=this.styles[i],fade=frame.opacity[i];
   // Optical displacement only; physical boundary collisions are kept intact.
   if(st!==1){const dx=x-L.cx,dy=y-L.cy,r=Math.hypot(dx,dy);if(r>1){let k=this.shock(r)*8*f/r;x+=dx*k;y+=dy*k;}}
   g.fillStyle=color;g.globalAlpha=(st===1?.33+s*.53:.07+s*.31)*fade;g.fillRect(x-size*.5,y-size*.5,size,size);
   if(st===1&&i%13===0){const vx=frame.vx[i],vy=frame.vy[i],v=Math.hypot(vx,vy),len=Math.min(42*f,v*.018);if(v>95*f)this.line(x-vx/v*len,y-vy/v*len,x,y,color,(.17+s*.24)*fade,.85*f);}
   if(i%105===0)this.sprite(x,y,6*f+size*3,(.30+s*.25)*fade);
  }
  for(const p of frame.fragments||[]){if(!this.contains(p.x,p.y,8*f))continue;g.globalAlpha=.65*clamp(1-p.age/p.life);g.fillStyle=ice[p.id%8];g.fillRect(p.x,p.y,1.8*f,1.8*f);}
 }
}
