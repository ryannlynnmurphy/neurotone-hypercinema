// World-space continuous optical particles with gravity, rebounds and transient debris.
// No circular/rectangular spawn mask: unique ray lifetimes end outside all displays.
export const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
export const smooth=(a,b,x)=>{let u=clamp((x-a)/(b-a));return u*u*(3-2*u)};
export const rand=i=>{let v=Math.sin(i*127.1+311.7)*43758.5453123;return v-Math.floor(v)};
export const TAU=2*Math.PI;
export function layout(config){
 const s=config.screens,c=s.center;
 const L={screens:s,c,x0:Math.min(...Object.values(s).map(v=>v.x)),x1:Math.max(...Object.values(s).map(v=>v.x+v.width)),y0:Math.min(...Object.values(s).map(v=>v.y)),y1:Math.max(...Object.values(s).map(v=>v.y+v.height)),cx:c.x+c.width*.5,cy:c.y+c.height*.5,w:c.width,h:c.height};
 L.ports=Object.values(s);L.extent=Math.max(...[L.x0,L.x1].flatMap(x=>[L.y0,L.y1].map(y=>Math.hypot(x-L.cx,y-L.cy))));return L;
}
export function visible(L,x,y){for(const s of L.ports??Object.values(L.screens))if(x>=s.x&&x<=s.x+s.width&&y>=s.y&&y<=s.y+s.height)return true;return false;}
export const spin=t=>t*.028;
export function bend(y,L,roll){const f=L.h/1080,d=y-L.cy;return roll*(d*.38+Math.sin(d/f*.006)*105*f);}
export function waveform(d,t,phase,sig,f=1){
 return ((1.5+10*sig.alpha)*Math.sin(d/f*(.008+.018*sig.beta)+phase-t*(.7+sig.beta))+
 (1+4*sig.theta)*Math.sin(d/f*.006+phase*1.7-t*.6)+2*sig.delta*Math.sin(d/f*.035+phase*2.3-t*1.1))*f;
}
export class Matter{
 constructor(L,n=36000){
  this.L=L;this.count=n;this.time=0;this.rayAngle=0;this.roll=0;this.tiltTime=0;this.fragmentSerial=0;this.fragments=[];this.f=L.h/1080;this.architecture=.8;
  for(const k of ['x','y','vx','vy','angle','phase','u','seed','threshold','releaseDelay','maxR','speed','floor','opacity','hx','hy','returnAge','returnX','returnY','wallCooldown'])this[k]=new Float32Array(n);
  this.state=new Uint8Array(n);
  // A separate, deterministic seed per grain; no common radial endpoint inside any screen.
  for(let i=0;i<n;i++){
   this.angle[i]=rand(i+1301)*TAU;this.u[i]=rand(i+2701);this.seed[i]=rand(i+171);this.phase[i]=rand(i+4812)*TAU;
   this.threshold[i]=.06+rand(i+903)*.82;this.releaseDelay[i]=rand(i+910)*.85;
   this.maxR[i]=L.extent*(1.55+rand(i+883)*1.55);this.speed[i]=.035+rand(i+122)*.065;this.opacity[i]=1;
  }
  this.updateHomes({alpha:.57,beta:.48,theta:.62,delta:.54,pitch:0});
  this.x.set(this.hx);this.y.set(this.hy);
 }
 updateHomes(sig){
  const f=this.f,L=this.L,t=this.time,rot=this.rayAngle,decay=Math.expm1(3.7);
  for(let i=0;i<this.count;i++){
   const u=(this.u[i]+t*this.speed[i]*(.8+.4*sig.beta))%1;
   const r=this.maxR[i]*Math.expm1(u*3.7)/decay;
   const a=this.angle[i]+rot+.010*Math.sin(r/f*.009+this.phase[i]-t*.6),c=Math.cos(a),s=Math.sin(a);
   const wob=waveform(r,t,this.phase[i],sig,f)*Math.min(r/(280*f),1);
   this.hx[i]=L.cx+c*r-s*wob;this.hy[i]=L.cy+s*r+c*wob+(sig.pitch||0)*Math.min(r,700*f)*.045;
   // A subset of grains travels along the hourglass filaments. The remaining
   // grains never have a visible radial endpoint or distribution mask.
   if(i%3===0){
    const z=(this.u[i]+t*.022)%1,yy=(z-.5)*1120*f;
    const spread=Math.pow(Math.abs(z-.5)*2,.85)*(230+490*sig.delta)*f;
    const aa=this.angle[i]+t*.045,ax=L.cx+Math.cos(aa)*spread+Math.sin(this.phase[i]+t*.09)*19*f+bend(L.cy+yy,L,this.roll);
    const ay=L.cy+yy+Math.sin(aa)*spread*.16;
    const mix=clamp(this.architecture/.8);
    this.hx[i]+=(ax-this.hx[i])*mix;this.hy[i]+=(ay-this.hy[i])*mix;
   }
  }
 }
 burst(x,y,side,v){
  for(let j=0;j<5;j++){
   const id=this.fragmentSerial++,q=rand(id+871);
   if(this.fragments.length>=4800)break;
   this.fragments.push({id,x,y,vx:-side*(40+q*Math.min(340,v*.45))*this.f,vy:(-90+rand(id+897)*350)*this.f,age:0,life:.45+rand(id+684)*.75});
  }
 }
 step(dt,target,sig,force=1){
  this.time+=dt;this.rayAngle=(this.rayAngle+dt*(sig.rotationSpeed??.028))%TAU;this.architecture+=(clamp(sig.architecture??.8)-this.architecture)*(1-Math.exp(-dt*4));this.roll+=(target-this.roll)*(1-Math.exp(-dt*4.8));
  const r=this.roll,ar=Math.abs(r),side=Math.sign(r),L=this.L,f=this.f;
  this.tiltTime=ar>.12?this.tiltTime+dt:0;this.updateHomes(sig);
  const x0=L.x0+f,x1=L.x1-f,floorY=L.y1-2*f;
  for(let i=0;i<this.count;i++){
   const hx=this.hx[i],hy=this.hy[i],s=this.seed[i],st=this.state[i];let x=this.x[i],y=this.y[i],vx=this.vx[i],vy=this.vy[i];
   if(st===0){
    this.x[i]=hx;this.y[i]=hy;this.opacity[i]=1;
    if(ar>this.threshold[i]&&this.tiltTime>this.releaseDelay[i]&&visible(L,hx,hy)){
     this.state[i]=1;this.floor[i]=0;
     this.vx[i]=(side*(80+s*360)+Math.cos(this.angle[i])*120)*f;
     this.vy[i]=(50+s*130+Math.sin(this.angle[i])*90)*f;
    }continue;
   }
   if(st===1&&ar<.09){this.state[i]=2;this.floor[i]=0;this.returnAge[i]=0;this.returnX[i]=x;this.returnY[i]=y;continue;}
   if(st===2){
    this.opacity[i]=Math.min(1,this.opacity[i]+dt*3);
    if(ar>this.threshold[i]+.05){this.state[i]=1;this.floor[i]=0;continue;}
    // Time-bounded interpolation towards moving rays avoids a lagging spring chasing
    // a continuously advancing optical emitter forever.
    this.returnAge[i]+=dt;const u=smooth(0,2.0+s*1.5,this.returnAge[i]);
    const nx=this.returnX[i]*(1-u)+hx*u,ny=this.returnY[i]*(1-u)+hy*u;
    vx=(nx-x)/dt;vy=(ny-y)/dt;x=nx;y=ny;
    if(u>=1){this.state[i]=0;x=hx;y=hy;vx=vy=0;}

   }else{
    this.wallCooldown[i]=Math.max(0,this.wallCooldown[i]-dt);
    vx+=r*2350*force*f*dt*(this.wallCooldown[i]>0?.18:1);vy+=(500+s*180+120*sig.energy)*f*dt;
    vx=clamp(vx*Math.exp(-dt*.38),-2400*f,2400*f);vy=clamp(vy*Math.exp(-dt*.25),-1400*f,1600*f);
    x+=vx*dt;y+=vy*dt;
    if(x<x0||x>x1){
     const wall=x<x0?-1:1,v=Math.abs(vx);x=wall<0?x0:x1;
     if(v>200*f&&i%6===0&&y>=L.y0&&y<=L.y1)this.burst(x,y,wall,v/f);
     vx=-wall*v*(.24+.42*s);vy*=.91;this.wallCooldown[i]=.13+s*.12;
    }
    if(y>floorY){
     y=floorY;if(vy>0)vy*=-.28;vx*=Math.pow(.86,dt*60);
     if(this.floor[i]===0)this.floor[i]=.18+s*.55;
    }
    if(this.floor[i]>0){
     this.floor[i]-=dt;this.opacity[i]=clamp(this.floor[i]*3.0,0,1);
     if(this.floor[i]<=0){
      // Fade and recycle as an ongoing optical stream; never pin grains into a wall or build up a static pile.
      x=L.cx+Math.cos(this.angle[i])*(40+s*600)*f;y=L.cy+Math.sin(this.angle[i])*(40+s*490)*f;
      vx=side*(100+s*400)*f;vy=(60+s*100)*f;this.floor[i]=0;this.opacity[i]=.12;
     }
    }else this.opacity[i]=Math.min(1,this.opacity[i]+dt*6);
   }
   this.x[i]=x;this.y[i]=y;this.vx[i]=vx;this.vy[i]=vy;
  }
  this.fragments=this.fragments.filter(p=>{
   p.age+=dt;if(p.age>=p.life)return false;
   p.vy+=700*f*dt;p.x+=p.vx*dt;p.y+=p.vy*dt;
   if(p.x<x0||p.x>x1){p.x=clamp(p.x,x0,x1);p.vx*=-.3;}
   if(p.y>floorY){p.y=floorY;p.vy*=-.25;}
   return true;
  });
 }
 snapshot(signals,beat,seq){return {type:'frame',count:this.count,x:this.x,y:this.y,vx:this.vx,vy:this.vy,state:this.state,opacity:this.opacity,fragments:this.fragments,time:this.time,rayAngle:this.rayAngle,roll:this.roll,signals,beat,seq};}
}
