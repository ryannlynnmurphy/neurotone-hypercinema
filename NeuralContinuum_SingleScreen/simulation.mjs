// Single shared physics + OSC clock for all three Chrome windows.
// Rendering happens only in each window; its visibility cannot pause physics.
import {Matter,layout,clamp} from './physics.mjs';
import {Heartbeat} from './heartbeat.mjs';
import {liveVisuals} from './live-mapping.mjs';

const ports=new Map();
let config,L,model,frame=null,seq=0,wsConnected=false,lastOSC=-Infinity,values={},valueAges={},beat=0,history=[],visualTime=0;
const heart=new Heartbeat();
let signal={alpha:.57,beta:.48,theta:.62,delta:.54,energy:.45,pitch:0};
let c={mode:'mouse',gravity:0,bpm:70,amp:.57,freq:.48,theta:.62,delta:.54,turb:.45,architecture:.45,field:.95,grid:.13,wave:.84,force:1,count:36000,invert:false,paused:false};
let previous=performance.now(),accumulator=0,lastSync=0,lastUI=0,lastHistory=0,ready=false;
const dt=1/30;

function deliver(port,info){
 if(!frame||info.busy||info.lastSent===frame.seq)return;
 try{port.postMessage({type:'frame',frame});info.busy=true;info.lastSent=frame.seq;}catch{ports.delete(port);}
}
function broadcast(){for(const [p,i] of ports)deliver(p,i);}
function status(m){for(const [p,i] of ports)if(i.role==='master')try{p.postMessage(m)}catch{ports.delete(p);}}
function manualBeat(){heart.emit(visualTime);if(frame){frame={...frame,seq:seq++,beatAges:heart.ages(visualTime)};broadcast();}}
function read(path,fallback){const key='/neuro/'+path,v=values[key];return typeof v==='number'&&Number.isFinite(v)&&(valueAges[key]??0)<2?v:fallback;}
function connect(){
 const ws=new WebSocket(config.ws);
 ws.onopen=()=>wsConnected=true;
 ws.onmessage=e=>{try{const packet=JSON.parse(e.data);values=packet.values||{};valueAges=packet.ages||{};lastOSC=performance.now();if(c.mode==='live'&&!c.paused&&read('pulse/connected',1)>0&&read('connected',1)>0)heart.ingest(visualTime,read('pulse/beat_count',undefined),read('pulse/valid',1)>0?read('pulse/bpm',undefined):undefined,packet.ages||{});}catch{}};
 ws.onclose=()=>{wsConnected=false;setTimeout(connect,1300);};ws.onerror=()=>ws.close();
}
function tick(){
 const now=performance.now(),elapsed=Math.min(.25,(now-previous)/1000);previous=now;
 const live=c.mode==='live',auto=c.mode==='auto',fresh=wsConnected&&now-lastOSC<2000;
 let target=+c.gravity,bpm=+c.bpm;
 let goal={alpha:+c.amp,beta:+c.freq,theta:+c.theta,delta:+c.delta,energy:+c.turb,pitch:0};
 if(auto){[['alpha',.19],['beta',.29],['theta',.23],['delta',.13]].forEach(([k,f],i)=>goal[k]=.5+.42*Math.sin(visualTime*f+i*1.4));target=Math.sin(visualTime*.24)*.88;}
 const sourceFresh=fresh&&read('connected',1)>0;
 const eegLive=sourceFresh&&read('eeg/connected',0)>0&&['alpha','beta','theta','delta'].every(k=>Number.isFinite(read('eeg/'+k,undefined)));
 const pulseLive=sourceFresh&&read('pulse/connected',0)>0;
 const validBpm=pulseLive&&read('pulse/valid',0)>0&&read('pulse/bpm',0)>0;
 if(live){
  bpm=validBpm?read('pulse/bpm',0):0;
  target=sourceFresh&&read('motion/acc_connected',1)>0?2*read('motion/roll',.5+read('motion/roll_deg',0)/config.rollDegrees/2)-1:0;
  goal={alpha:eegLive?read('eeg/alpha',.5):.5,beta:eegLive?read('eeg/beta',.5):.5,theta:eegLive?read('eeg/theta',.5):.5,delta:eegLive?read('eeg/delta',.5):.5,energy:sourceFresh?read('motion/energy',.45):.45,pitch:sourceFresh?2*read('motion/pitch',.5)-1:0};
 }
 const rawTarget=target;
 target=clamp(target,-1,1)*config.rollSign*(c.invert?-1:1);
 if(!c.paused||!frame){
  for(const k of Object.keys(goal))signal[k]+=(clamp(goal[k],k==='pitch'?-1:0,1)-signal[k])*(1-Math.exp(-elapsed*4));
  visualTime+=elapsed;
  if(live)heart.updateLive(visualTime,pulseLive,validBpm?bpm:0);
  else bpm=heart.update(visualTime,false,+c.bpm);
  beat+=elapsed*bpm/60;
  if(now-lastHistory>config.historySeconds*1000/256){lastHistory=now;history.push({...signal});if(history.length>256)history.shift();}
  const old=history[Math.max(0,history.length-120)]||signal;
  const mapping=live?liveVisuals(signal,+c.architecture,+c.field):{rotationSpeed:.026,lightIntensity:1,architecture:+c.architecture,radialField:+c.field};
  const blended={...signal,...mapping,theta:.75*signal.theta+.25*old.theta,delta:.65*signal.delta+.35*old.delta};
  accumulator+=elapsed;let steps=0;
  while(accumulator>=dt&&steps<4){model.step(dt,target,blended,+c.force);accumulator-=dt;steps++;}
  if(steps===4)accumulator=0;
  frame=model.snapshot(blended,beat,seq++);Object.assign(frame,{beatAges:heart.ages(visualTime),gridOpacity:+c.grid,waveResonance:+c.wave,architecture:model.architecture,radialField:mapping.radialField,lightIntensity:mapping.lightIntensity});
 }
 if(frame&&now-lastSync>=32){broadcast();lastSync=now;}
 if(now-lastUI>220){
  lastUI=now;const n=frame?.state.reduce((a,b)=>a+(b===1?1:0),0)||0;
  const text=(live?(sourceFresh?(read('simulate',0)>0?'OSC SIMULATION':'LIVE OSC · SOURCE CONNECTED'):'WAITING FOR OSC'):auto?'AUTO SIMULATION':'MOUSE SIMULATION')+'\n'+(wsConnected?'Bridge connected':'Bridge offline')+'\n'+n.toLocaleString()+' free grains / '+model.count.toLocaleString()+(live?'\nEEG '+(eegLive?'receiving':'waiting')+' · PPG '+(validBpm?'valid':pulseLive?'acquiring':'waiting')+'\nA '+signal.alpha.toFixed(2)+' B '+signal.beta.toFixed(2)+' T '+signal.theta.toFixed(2)+' D '+signal.delta.toFixed(2):'')+'\nBPM '+(live&&!validBpm?'—':Math.round(bpm))+' | roll '+model.roll.toFixed(2);
  status({type:'status',mode:c.mode,signal,roll:model.roll,bpm,validBpm,target:rawTarget,text});
 }
}
const init=(async()=>{
 config=await fetch('./config.json').then(r=>{if(!r.ok)throw Error('config.json missing');return r.json();});
 L=layout(config);c={...c,bpm:config.simulationBpm??70,architecture:config.architecture??.45,field:config.radialField??.95,grid:config.gridOpacity??.13,wave:config.waveResonance??.84,count:config.particleCount??36000,...pendingControls};
 model=new Matter(L,+c.count);ready=true;previous=performance.now();connect();tick();setInterval(tick,1000/30);
})().catch(error=>{for(const p of ports.keys())p.postMessage({type:'error',message:String(error)});});
let pendingControls={};
globalThis.onconnect=e=>{
 const p=e.ports[0],info={role:'unknown',busy:false};ports.set(p,info);
 p.onmessage=e=>{
  const m=e.data;
  if(m.type==='join'){info.role=m.role;deliver(p,info);}
  if(m.type==='leave'){ports.delete(p);p.close();}
  if(m.type==='ack'){info.busy=false;if(frame&&m.seq!==frame.seq)deliver(p,info);}
  if(m.type==='beat-request'&&ready)manualBeat();
  if(m.type==='controls'&&info.role==='master'){
   if(!ready){pendingControls={...pendingControls,...m.controls};return;}
   const oldMode=c.mode,oldCount=+c.count;
   c={...c,...m.controls};
   if(c.mode!==oldMode){heart.count=null;heart.lastChange=-Infinity;heart.lastExternal=-Infinity;}
   if(+c.count!==oldCount){model=new Matter(L,+c.count);accumulator=0;}
  }
 };
 p.start();
};
