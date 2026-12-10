// Optical elements drawn procedurally, not a photograph or fixed background.
// Sprite atlases give lens-like halation and diffraction without a per-frame blur pass.
import {rand,clamp,TAU} from './physics.mjs';
const spectrum=['#7146d9','#5a7efa','#36bcff','#47e9d3','#b2f39b','#ffdf6a','#ff9e69','#ee83b5'];
const hues=['#7495bf','#b9c1e9','#f1c3ad','#e7d9f6','#d8eaff','#f8e9c9','#8bc5ca','#b395d4'];
const transparent='rgba(0,0,0,0)';
function linear(g,x0,y0,x1,y1,stops){let grad=g.createLinearGradient(x0,y0,x1,y1);for(const [u,c] of stops)grad.addColorStop(u,c);return grad;}
function radial(g,x,y,r,stops){let grad=g.createRadialGradient(x,y,0,x,y,r);for(const [u,c] of stops)grad.addColorStop(u,c);return grad;}
export class Optics{
 constructor(makeCanvas,L){
  this.L=L;this.f=L.h/1080;
  this.caustics=Array.from({length:6},(_,i)=>this.buildCaustic(makeCanvas,i));
  this.focus=this.buildFocus(makeCanvas);
  this.rays=Array.from({length:2450},(_,i)=>({
   a:rand(i+7721)*TAU,seed:rand(i+7241),phase:rand(i+1317),len:L.extent*(1.20+rand(i+1171)*1.4),w:rand(i+1699),color:hues[i%hues.length]
  }));
  const primary=[-.24,-.56,-.85,-1.22,-1.73,-2.09,-2.59,-2.91,.21,.48,.84,1.27,1.89,2.19,2.55,2.89];
  this.beams=Array.from({length:45},(_,i)=>({
   a:i<primary.length?primary[i]:i*2.399963+rand(i+437)*.21,p:rand(i+800)*TAU,s:rand(i+838),primary:i<primary.length,
   nodes:Array.from({length:5},(_,j)=>({d:(.13+j*.18+rand(i*39+j)*.13)*L.extent,kind:(i+j)%6,seed:rand(i*47+j+1100)}))
  }));
 }
 buildFocus(makeCanvas){
  const c=makeCanvas(512,512),g=c.getContext('2d'),x=256,y=256;
  g.globalCompositeOperation='lighter';
  g.fillStyle=radial(g,x,y,256,[[0,'#fff'],[.039,'#fff'],[.09,'rgba(255,248,245,.9)'],[.15,'rgba(250,197,216,.55)'],[.26,'rgba(178,143,236,.24)'],[.42,'rgba(110,138,234,.09)'],[.62,'rgba(81,118,200,.032)'],[1,transparent]]);
  g.fillRect(0,0,512,512);
  // Unequal radial glare streaks create a white-hot star instead of a round blob.
  for(let i=0;i<96;i++){
   let a=i*2.399963,rr=36+rand(i+801)*170,ww=.4+rand(i+431)*1.1;
   g.save();g.translate(x,y);g.rotate(a);
   g.fillStyle=linear(g,0,0,rr,0,[[0,'rgba(255,252,235,.72)'],[.15,'rgba(246,200,228,.35)'],[.48,'rgba(89,164,255,.12)'],[1,transparent]]);
   g.fillRect(0,-ww*.5,rr,ww);g.restore();
  }
  return c;
 }
 buildCaustic(makeCanvas,i){
  const c=makeCanvas(384,160),g=c.getContext('2d'),cx=192,cy=80;
  g.globalCompositeOperation='lighter';
  const a=.9+rand(i+307)*.1;
  // Longitudinal fading luminous ribbon, concentrated around a sharp white pinch.
  g.fillStyle=radial(g,cx,cy,60,[[0,'rgba(255,250,245,.99)'],[.025,'rgba(255,255,255,.96)'],[.12,'rgba(215,207,255,.45)'],[.32,'rgba(128,154,241,.12)'],[1,transparent]]);
  g.fillRect(cx-60,cy-60,120,120);
  for(let k=0;k<13;k++){
   let col=spectrum[Math.floor(k/12*7)],off=(k-6)*1.9;
   const grad=linear(g,8,cy,376,cy,[[0,transparent],[.16,col+'24'],[.37,col+'b0'],[.46,col+'ff'],[.50,'#fff9f4ff'],[.57,col+'ff'],[.65,col+'a0'],[.86,col+'27'],[1,transparent]]);
   g.strokeStyle=grad;g.globalAlpha=a;g.lineWidth=1.4+(k%4===0?.8:0);g.beginPath();
   for(let j=0;j<=70;j++){
    let u=j/70,x=8+368*u,pinch=Math.abs(2*u-1),w=off*Math.pow(pinch,.55)*(1+1.2*Math.sin(Math.PI*u))+.7*Math.sin(u*12+i+k*.3);
    j?g.lineTo(x,cy+w):g.moveTo(x,cy+w);
   }g.stroke();
  }
  for(let k=0;k<9;k++){
   const col=spectrum[Math.floor(k/8*7)],off=(k-4)*2.6;
   g.strokeStyle=linear(g,12,cy,372,cy,[[0,transparent],[.28,col+'20'],[.45,col+'a5'],[.5,col+'cc'],[.56,col+'a5'],[.76,col+'20'],[1,transparent]]);
   g.globalAlpha=.62;g.lineWidth=3.5;g.beginPath();
   for(let j=0;j<=64;j++){
    let u=j/64,x=12+360*u,v=off*Math.pow(Math.abs(2*u-1),.6)*(1+.7*Math.sin(u*Math.PI));
    j?g.lineTo(x,cy+v):g.moveTo(x,cy+v);
   }g.stroke();
  }
  // Optically crossed star glints with soft longitudinal tails.
  for(let k=0;k<7;k++){
   const off=(k-3)*1.15,col=spectrum[k],grad=linear(g,10,cy,374,cy,[[0,transparent],[.32,col+'35'],[.49,col+'d0'],[.5,'#fff'],[.51,col+'d0'],[.68,col+'35'],[1,transparent]]);
   g.fillStyle=grad;g.globalAlpha=.30;g.fillRect(10,cy+off,364,.75);
  }
  g.globalAlpha=.8;
  g.fillStyle=linear(g,cx,10,cx,150,[[0,transparent],[.35,'#92b5e948'],[.5,'#fff'],[.65,'#e7bacd48'],[1,transparent]]);
  g.fillRect(cx-.6,10,1.2,140);
  g.fillStyle=linear(g,0,cy,384,cy,[[0,transparent],[.25,'#bed3ff35'],[.5,'#fff'],[.75,'#ffe5d235'],[1,transparent]]);
  g.fillRect(0,cy-.7,384,1.4);
  return c;
 }
 node(g,x,y,a,w,h,opacity,index=0){
  if(opacity<=0)return;g.save();g.translate(x,y);g.rotate(a);g.globalAlpha=clamp(opacity);
  g.drawImage(this.caustics[index%6],-w*.5,-h*.5,w,h);g.restore();
 }
 draw(art,frame,q){
  const {g,L,scale:f}=art,{time:t,signals:sig}=frame,x=L.cx,y=L.cy,rot=frame.rayAngle??t*.026;
  if(q<=0)return;
  const far=L.extent+250*f;
  // Long hairlines with variable depth; random lengths all exceed the visible field.
  // The radial silhouette is not constrained to a circle or rectangle.
  for(let i=0;i<this.rays.length;i++){
   const r=this.rays[i],a=r.a+rot,c=Math.cos(a),s=Math.sin(a);
   const near=(10+r.phase*r.phase*86)*f,d=Math.min(r.len,far),mid=(180+310*r.w)*f;
   const amp=(.012+Math.pow(r.seed,2.4)*.125)*q;
   g.strokeStyle=r.color;g.lineWidth=(.21+.48*r.w)*f;g.globalAlpha=amp;
   g.beginPath();g.moveTo(x+c*near,y+s*near);
   const bend=art.shock(mid)*3*f+(r.phase-.5)*3*f;
   g.lineTo(x+c*mid-s*bend,y+s*mid+c*bend);g.lineTo(x+c*d,y+s*d);g.stroke();
   if(i%2===0){
    g.strokeStyle=r.color;g.lineWidth=(.32+.55*r.w)*f;g.globalAlpha=amp*.95;
    g.beginPath();g.moveTo(x+c*near,y+s*near);g.lineTo(x+c*mid-s*bend,y+s*mid+c*bend);g.stroke();
   }
   if(i%2===0){
    const u=(r.phase+t*(.035+.075*r.w))%1,rr=12*f+u*r.len;
    const len=(20+160*r.w*r.w)*f;
    if(rr<far){
     const fade=Math.min(1,rr/(140*f))*(.30+.70*Math.pow(1-rr/far,.7));
     art.line(x+c*rr,y+s*rr,x+c*(rr+len),y+s*(rr+len),r.color,amp*(1.5+r.w*2)*fade,(.38+.46*r.w)*f);
    }
   }
   if(i%3===0){
    // Tiny elongated highlights placed on the rays, instead of a flat uniform dust cloud.
    for(let j=0;j<3;j++){
     const u=(r.seed+j*.333+t*(.027+.025*r.w))%1,rr=r.len*u;
     if(rr>far)continue;
     const px=x+c*rr,py=y+s*rr;if(!art.contains(px,py,5*f))continue;
     const b=.19+rand(i+j*921)*.48,size=(.55+Math.pow(rand(i+j*309),4)*1.8)*f;
     g.globalAlpha=q*b;g.fillStyle=j%2?'#e0d5e8':'#fdf0df';g.fillRect(px,py,size,size);
    }
   }
  }
  // Long narrow spectral fans with occasional pinch points and a brighter silver spine.
  for(let i=0;i<this.beams.length;i++){
   const b=this.beams[i],a=b.a+rot,c=Math.cos(a),s=Math.sin(a),primary=b.primary,pts=[];
   for(let d=0;d<=far+24*f;d+=24*f){
    const u=d/f,pinch=Math.pow(Math.abs(Math.sin(u*.0040+b.p)),2.8);
    const width=(3+14*b.s)*(primary?1.15:.68)*f*Math.min(u/300,1)*pinch*(.73+.5*sig.theta);
    const w=(1.4+sig.beta*2)*f*Math.sin(u*.013+b.p-t*.65)+art.shock(d)*4*f;
    pts.push([x+c*d-s*w,y+s*d+c*w,width]);
   }
   for(let k=0;k<13;k++){
    g.beginPath();const off=(k-6)*.31;
    for(let j=0;j<pts.length;j++){
     const [px,py,width]=pts[j],v=off*width;
     j?g.lineTo(px-s*v,py+c*v):g.moveTo(px-s*v,py+c*v);
    }
    g.strokeStyle=spectrum[Math.floor(k/12*7)];g.lineWidth=(primary?.82:.49)*f;g.globalAlpha=q*(primary?.11+b.s*.16:.025+b.s*.095);g.stroke();
   }
   g.beginPath();for(let j=0;j<pts.length;j++){const [px,py]=pts[j];j?g.lineTo(px,py):g.moveTo(px,py);}
   g.strokeStyle=linear(g,x,y,x+c*far,y+s*far,[[0,'#fff9f0'],[.12,'#fae2dfcc'],[.48,'#e9d9f188'],[1,'#a4c5f12c']]);
   g.lineWidth=(primary?.92:.60)*f;g.globalAlpha=q*(primary?.62+b.s*.19:.15+b.s*.18);g.stroke();
   for(let j=0;j<30;j++){
    const d=(30+Math.pow((j/30+rand(i+273)+t*.036)%1,1.5)*1350)*f;
    const px=x+c*d,py=y+s*d;if(!art.contains(px,py,12*f))continue;
    const rr=rand(i*61+j+204),a0=q*(.25+rr*.63)*(primary?1:.60),sz=(.55+Math.pow(rr,3)*1.9)*f;
    g.fillStyle=j%3===0?'#ffead6':'#fcf7ff';g.globalAlpha=a0;g.fillRect(px-sz*.5,py-sz*.5,sz,sz);
    if(j%7===0)this.node(g,px,py,a,(20+rr*36)*f,(9+rr*14)*f,a0*.75,j%6);
   }
   for(const n of b.nodes){
    // The lens glints move with the rays and are phase-locked to their brightness.
    const d=(n.d+t*(11+8*n.seed)*f)%far,px=x+c*d,py=y+s*d;
    if(!art.contains(px,py,170*f))continue;
    const twinkle=.78+.22*Math.cos(t*.85+n.seed*TAU),op=q*twinkle*(primary?.95:.46)*( .6+.4*n.seed);
    this.node(g,px,py,a,(125+235*n.seed)*(primary?1:.70)*f,(50+110*n.seed)*(primary?1:.70)*f,op,n.kind);
   }
  }
  for(let k=0;k<7;k++){
   const r=(180+153*k)*f,steps=Math.ceil(TAU*r/(7.8*f));
   for(let j=0;j<steps;j++){
    const a=j/steps*TAU+rand(k+187)*TAU,px=x+Math.cos(a)*r,py=y+Math.sin(a)*r;
    if(!art.contains(px,py,3*f))continue;
    const h=rand(k*951+j+189),size=(.7+Math.pow(h,4)*1.1)*f;
    g.globalAlpha=q*(.24+.70*h);g.fillStyle=k%2?'#f6d9e7':'#fff0d1';g.fillRect(px-size*.5,py-size*.5,size,size);
   }
  }
  // Delicate measurement-like nodes: open rings, not opaque bubbles, aligned to rays.
  const chainAngles=[-.90,-.70,1.40,1.85,1.10];
  for(let i=0;i<chainAngles.length;i++){
   const a=chainAngles[i]+rot,c=Math.cos(a),s=Math.sin(a);
   art.line(x,y,x+c*far,y+s*far,'#f6d9ea',q*.28,.67*f);
   for(let j=0;j<130;j++){
    const d=(70+j*24+8*rand(i*137+j)+t*13)*f%far,px=x+c*d,py=y+s*d;
    if(!art.contains(px,py,18*f))continue;
    const r=(1.0+Math.pow(rand(i*129+j+190),7)*12.8)*f;
    g.globalAlpha=q*(.45+.4*rand(i*81+j+241));g.strokeStyle=j%5===0?'#e2c2f4':'#fff0dd';g.lineWidth=(r>5*f?1.1:.72)*f;g.beginPath();g.arc(px,py,r,0,TAU);g.stroke();
    if(j%6===0)this.node(g,px,py,a,30*f,14*f,q*.55,j%6);
   }
  }
 }
 axis(art,frame,q){
  const {g,L,scale:f}=art,x=L.cx,y=L.cy,t=frame.time;
  const vertical=1-(frame.architecture??.45)*Math.min(1,Math.abs(frame.roll)*1.4);
  // Subpixel chromatic aberration on both persistent optical axes.
  for(let k=-14;k<=14;k++){
   const v=1-Math.abs(k)/15,col=spectrum[(k+16)%8],off=k*1.35*f;
   art.line(L.x0,y+off,L.x1,y+off,col,q*(.035+v*.22),(.55+.48*v)*f);
   art.line(x+off,L.y0,x+off,L.y1,col,q*vertical*(.035+v*.22),(.55+.48*v)*f);
  }
  art.line(L.x0,y,L.x1,y,'#fff2dc',q*.86,1.2*f);
  art.line(x,L.y0,x,L.y1,'#fff4e4',q*.60*vertical,1.1*f);
  // A few intense horizontal/vertical optical seams instead of randomly scattered glow.
  for(let i=0;i<43;i++){
   let xx=L.x0+rand(i+1800)*(L.x1-L.x0),v=rand(i+1801);
   if(art.contains(xx,y,130*f))this.node(g,xx,y,0,(52+v*150)*f,(24+v*38)*f,q*(.55+v*.45),i%6);
   let yy=L.y0+rand(i+1811)*(L.y1-L.y0);
   if(i%2===0&&art.contains(x,yy,100*f))this.node(g,x,yy,Math.PI*.5,(48+v*128)*f,(18+v*43)*f,q*vertical*(.3+v*.35),(i+2)%6);
  }
  if(art.contains(x,y,350*f)){
   let p=Math.exp(-(frame.beatAges?.[0]??99)*4.2),r=(330+35*p)*f;
   g.globalAlpha=clamp(q*(.94+.10*p));g.drawImage(this.focus,x-r,y-r,2*r,2*r);
   this.node(g,x,y,0,590*f,130*f,q*1.1,1);
   this.node(g,x,y,Math.PI*.5,580*f,125*f,q*.98,2);
  }
 }
}
