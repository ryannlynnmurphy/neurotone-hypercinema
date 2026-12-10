// The layered biometric sculpture from the interactive Layered Resonance prototype.
// All coordinates are shared, including the three unequal output views.
import {rand,clamp,TAU,bend} from './physics.mjs';
const palette=['#7198c5','#c3d9f2','#fff1dd','#e5e3ff','#f9fcff','#97d6de','#dcb7f4','#f6d8a0'];
const spectral=['#7757e5','#537df4','#49c0ec','#8edacb','#c9efae','#ffe5a0','#f2a783','#df8dc3'];
const wave=(x,z,t,beta)=>Math.sin(x*(.009+beta*.022)+z*.43-t*(.7+beta))+.35*Math.sin(x*.039-z*.31-t*1.9)+.18*Math.sin(x*.098+z*.82+t);
export function renderArchitecture(art,frame){
 const q=frame.architecture??.8;if(q<=0)return;
 const {g,L,scale:f}=art,{time:t,signals,roll}=frame;
 const {alpha,beta,theta,delta}=signals,x0=L.cx,y0=L.cy;
 const top=(490+delta*280)*f,bottom=(460+delta*370)*f;
 const bx=y=>bend(y,L,roll);
 const w=(x,z)=>wave((x-x0)/f,z,t,beta);
 const pulse=Math.exp(-(frame.beatAges?.[0]??99)*4.5);
 const stroke=(c,a,width)=>{g.strokeStyle=c;g.globalAlpha=clamp(a);g.lineWidth=width*f;g.stroke()};
 function plane(y,r,k,opacity){
  const x=x0+bx(y),depth=.18+.025*k;
  for(let l=0;l<15;l++){
   let z=(l-7)/7,s=r*Math.sqrt(1-z*z);g.beginPath();
   for(let j=0;j<=80;j++){
    let xx=x-s+2*s*j/80,yy=y+z*r*depth+w(xx,k*5+l)*(.8+beta*5)*f;
    j?g.lineTo(xx,yy):g.moveTo(xx,yy);
   }stroke('#a3c7ed',opacity*(.055+(1-Math.abs(z))*.045),.65);
  }
  for(let l=-8;l<=8;l++){
   let z=l/8,s=Math.sqrt(1-z*z)*r*depth;art.line(x+z*r,y-s,x+z*r,y+s,'#779ec8',opacity*.065,.7*f);
  }
  const n=k===2?7:4;
  for(let j=0;j<n;j++){
   const rr=r*(.37+.63*j/(n-1))*(k===2?.86+.25*alpha+.035*Math.sin(t*1.2+j):1);
   g.beginPath();g.ellipse(x,y,rr,rr*depth,roll*.07,0,TAU);stroke(palette[(k+j)%8],opacity*(j===n-1?.28:.13),j===n-1?1:.75);
  }
  for(let i=0;i<130;i++){
   const a=(i/130*TAU+t*.10)*(k%2?-1:1),px=x+Math.cos(a)*r,py=y+Math.sin(a)*r*depth,v=(rand(i+341)>.96?2.7:.95)*f;
   g.globalAlpha=opacity*(.14+rand(i+k*221)*.4);g.fillStyle=palette[i%8];g.fillRect(px,py,v,v);
  }
  art.flare(x,y,55*f+r*.13,opacity*.64);
 }
 // Thin connected meridians. No filled polygon or mask.
 for(let i=0;i<390;i++){
  const a=i*TAU/390+t*.035,phase=rand(i+739)*TAU;g.beginPath();
  for(let j=0;j<=70;j++){
   const u=j/70,z=(u-.5)*2,y=y0+z*610*f,r=15*f+Math.pow(Math.abs(z),1.36)*(z<0?top:bottom);
   const angle=a+.09*Math.sin(u*5+phase+t*.12)+u*.15;
   const x=x0+bx(y)+Math.cos(angle)*r+Math.sin(u*43+phase-t)*beta*3*f,yy=y+Math.sin(angle)*r*.14;
   j?g.lineTo(x,yy):g.moveTo(x,yy);
  }stroke(palette[i%8],q*(.025+Math.pow(rand(i+718),2)*.13),.5+rand(i+180)*.48);
 }
 // Prism caustics along the vertical neural structure.
 for(let i=0;i<22;i++){
  const a=i*2.399963+t*.04,phase=rand(i+901)*TAU;
  for(let k=0;k<5;k++){
   g.beginPath();
   for(let j=0;j<=52;j++){
    const u=j/52,z=u*2-1,y=y0+z*610*f,r=12*f+Math.pow(Math.abs(z),1.36)*(z<0?top:bottom);
    const off=(k-2)*3*f*Math.sin(u*Math.PI)*Math.abs(Math.sin(u*9+phase));
    const x=x0+bx(y)+Math.cos(a+u*.15)*r+off,yy=y+Math.sin(a+u*.15)*r*.145;
    j?g.lineTo(x,yy):g.moveTo(x,yy);
   }stroke(spectral[(i+k)%8],q*(.07+.19*theta),.75);
  }
 }
 plane(y0-400*f,top*.94,0,q*(.6+theta*.4));
 plane(y0-205*f,(265+beta*135)*f,1,q*.9);
 plane(y0+125*f,(245+alpha*235)*f,2,q);
 plane(y0+360*f,bottom*.84,3,q*(.7+delta*.3));
 // Theta crystal dust and narrow spectral caustics at the upper levels.
 for(let i=0;i<80+Math.floor(theta*180);i++){
  const a=rand(i+311)*TAU+t*.055,d=rand(i+312)*top;
  const y=y0-365*f+Math.sin(a)*d*.20+Math.sin(t*.45+rand(i+317)*TAU)*16*f,x=x0+bx(y)+Math.cos(a)*d,v=(.9+rand(i+319)*1.9)*f;
  g.globalAlpha=q*(.15+theta*.38);g.fillStyle=palette[i%8];g.fillRect(x,y,v,v);
  if(i%23===0)art.flare(x,y,(11+theta*27)*f,q*.55);
 }
 // Beta waveform extends through all screens, not just through the center.
 for(let k=0;k<13;k++){
  const yc=y0+(-205+(k-6)*3)*f;g.beginPath();
  for(let x=L.x0-30*f;x<=L.x1+30*f;x+=10*f){
   const y=yc+w(x,k*.7)*(8+beta*28)*f*(.77+.23*Math.sin((x-x0)/f*.013+t));
   x===L.x0-30*f?g.moveTo(x,y):g.lineTo(x,y);
  }stroke(palette[k%8],q*(.025+beta*.07),.85);
 }
 // Delta changes the extent of the lower diffraction architecture.
 for(let i=0;i<36;i++){
  const a=i/36*TAU+t*.025,c=Math.cos(a),s=Math.sin(a),r=bottom*(.7+delta*.65),y=y0+360*f;
  g.beginPath();g.moveTo(x0+bx(y0),y0);g.lineTo(x0+bx(y)+c*r,y+s*r*.19);g.lineTo(x0+bx(y+185*f)+c*r*1.23,y+185*f+s*r*.23);
  stroke(palette[i%8],q*(.035+delta*.05),.8);
 }
 // Bent vertical column is continuous with the core; the original straight beam
 // fades out as architecture visibility increases.
 for(let k=-13;k<=13;k++){
  g.beginPath();
  for(let j=0;j<=100;j++){
   const y=L.y0+(L.y1-L.y0)*j/100,x=x0+bx(y)+k*(1.8+pulse*.5)*f;
   j?g.lineTo(x,y):g.moveTo(x,y);
  }stroke(spectral[(k+16)%8],q*(.035+(1-Math.abs(k)/14)*.24),.8);
 }
}
