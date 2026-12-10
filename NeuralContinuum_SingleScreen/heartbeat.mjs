// Master clock: OSC counter increases trigger exactly once; repeat cached packets do not.
// Legacy bridges without per-address ages work via time since last counter change.
export const RING_LIFE=6.5;
export const MAX_RINGS=6;
export class Heartbeat {
 constructor(){this.events=[];this.count=null;this.lastChange=-Infinity;this.lastEvent=-Infinity;this.lastExternal=-Infinity;this.externalBpm=70;this.manualPending=0;}
 emit(t){this.events.push(t);if(this.events.length>MAX_RINGS)this.events.shift();this.lastEvent=t;}
 ingest(t,count,bpm,ages={}){
  if(Number.isFinite(bpm)&&bpm>0&&(ages['/neuro/pulse/bpm']??0)<3){this.externalBpm=Math.max(30,Math.min(200,bpm));this.lastExternal=t;}
  if(Number.isFinite(count)&&count>=0&&(ages['/neuro/pulse/beat_count']??0)<3){
   if(this.count===null){this.count=count;this.lastChange=t;}
   else if(count>this.count){this.count=count;this.lastChange=t;this.emit(t);}
   else if(count<this.count){this.count=count;this.lastChange=t;} // reset, not beat
  }
 }
 update(t,live,manualBpm=70){
  const bpm=live&&t-this.lastExternal<3?this.externalBpm:(live?70:Math.max(30,Math.min(200,manualBpm)));
  const period=60/bpm;
  // A stalled/missing counter gives way to BPM; returning counter resumes immediately.
  const waiting=live&&t-this.lastChange<Math.max(2.4,period*2.7);
  if(!waiting&&t-this.lastEvent>=period)this.emit(t);
  this.events=this.events.filter(x=>t-x<RING_LIFE);
  return bpm;
 }
 updateLive(t,connected,bpm){
  // In live mode never invent a 70 BPM pulse when the headset is absent.
  if(!connected){this.count=null;this.lastChange=-Infinity;this.lastExternal=-Infinity;}
  // BPM-only OSC senders may omit the count; otherwise use real beat events.
  if(connected&&this.count===null&&bpm>0&&t-this.lastEvent>=60/bpm)this.emit(t);
  this.events=this.events.filter(x=>t-x<RING_LIFE);
 }
 ages(t){return [...this.events].reverse().map(x=>Math.max(0,t-x)).concat(Array(MAX_RINGS).fill(99)).slice(0,MAX_RINGS);}
}
export function waveSpeed(L){
 const d=Math.max(...[L.x0,L.x1].flatMap(x=>[L.y0,L.y1].map(y=>Math.hypot(x-L.cx,y-L.cy))));
 return d*1.05/RING_LIFE;
}
export function shockField(r,ages,speed,scale){
 let amount=0;
 for(const a of ages){if(a>=RING_LIFE)continue;let d=(r-a*speed)/((16+a*7)*scale);if(Math.abs(d)<3)amount+=Math.exp(-d*d)*Math.exp(-a*.65);}
 return Math.min(18*scale,amount*12*scale);
}
