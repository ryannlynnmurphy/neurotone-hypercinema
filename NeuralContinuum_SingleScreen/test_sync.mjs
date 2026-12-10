// Run with Node 18+: exercise the actual worker module with mock browser ports.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {MessageChannel} from 'node:worker_threads';
const cfg=JSON.parse(fs.readFileSync(new URL('./config.json',import.meta.url)));
cfg.particleCount=4000;
globalThis.fetch=async()=>({ok:true,json:async()=>cfg});
globalThis.WebSocket=class {
 constructor(){globalThis.socket=this;setTimeout(()=>this.onopen?.(),0);}
};
await import('./simulation.mjs');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function client(role){
 const {port1,port2}=new MessageChannel();
 const state={frames:[],status:null,port:port1,ack:true};
 port1.on('message',m=>{
  if(m.type==='frame'){
   state.frames.push({seq:m.frame.seq,time:m.frame.time,roll:m.frame.roll,beats:m.frame.beatAges});
   if(state.ack)port1.postMessage({type:'ack',seq:m.frame.seq});
  }
  if(m.type==='status')state.status=m;
  if(m.type==='error')throw Error(m.message);
 });
 globalThis.onconnect({ports:[port2]});
 port1.postMessage({type:'join',role});return state;
}
async function until(predicate,label){for(let i=0;i<100;i++){if(predicate())return;await sleep(30);}throw Error(label);}
const master=client('master'),left=client('left'),right=client('right');
await until(()=>[master,left,right].every(x=>x.frames.length>=4),'initial 3 frames');
const at=left.frames.at(-1).seq;
master.ack=false; // No master drawing, equivalent to hidden window.
await until(()=>left.frames.at(-1).seq>at+5&&right.frames.at(-1).seq>at+5,'side outputs independent of master drawing');
master.port.postMessage({type:'controls',controls:{mode:'mouse',gravity:1}});
await until(()=>right.frames.at(-1).roll>.5,'right tilt');
master.port.postMessage({type:'controls',controls:{paused:true}});
await sleep(120);
const paused=right.frames.at(-1).seq;await sleep(180);assert.equal(right.frames.at(-1).seq,paused);
master.port.postMessage({type:'controls',controls:{paused:false}});
await until(()=>right.frames.at(-1).seq>paused+2,'pause resume');
master.port.postMessage({type:'controls',controls:{mode:'live'}});
await sleep(100);
const mock=(count,roll)=>{const values={'/neuro/connected':1,'/neuro/eeg/connected':1,'/neuro/eeg/alpha':.8,'/neuro/eeg/beta':.7,'/neuro/eeg/theta':.6,'/neuro/eeg/delta':.5,'/neuro/pulse/connected':1,'/neuro/pulse/valid':1,'/neuro/pulse/bpm':72,'/neuro/pulse/beat_count':count,'/neuro/motion/roll':roll};socket.onmessage({data:JSON.stringify({values,ages:{}})});};
mock(10,0);await sleep(200);mock(11,0);
await until(()=>left.frames.at(-1).beats[0]<.5&&left.frames.at(-1).roll<-.4,'OSC pulse and tilt');
master.port.postMessage({type:'leave'});master.port.close();
const late=client('right');await until(()=>late.frames.length>=3,'late joining output');
assert(late.frames.at(-1).seq>paused);
console.log('PASS: three clients, hidden master, pause/resume, live OSC, late join');
for(const x of [left,right,late]){x.port.postMessage({type:'leave'});x.port.close();}
process.exit(0);
