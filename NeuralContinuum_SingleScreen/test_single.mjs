import {Matter,layout} from './physics.mjs';
import fs from 'node:fs';import assert from 'node:assert/strict';
const cfg=JSON.parse(fs.readFileSync(new URL('./config.json',import.meta.url))),L=layout(cfg),m=new Matter(L,cfg.particleCount);
assert.equal(Object.keys(L.screens).length,1);assert.equal(L.x0,0);assert.equal(L.x1,1920);
const sig={alpha:.57,beta:.48,theta:.62,delta:.54,energy:.45,pitch:0,architecture:.45};
for(const target of [1,0,-1,0]){
 for(let t=0;t<150;t++)m.step(1/30,target,sig,1);
 let freed=0;for(let i=0;i<m.count;i++){assert(Number.isFinite(m.x[i]+m.y[i]));if(m.state[i]===1){freed++;assert(m.x[i]>=L.x0&&m.x[i]<=L.x1&&m.y[i]<=L.y1);}}
 if(target!==0){assert(freed>0);assert(m.fragmentSerial>0);}else assert.equal(freed,0);
 console.log('tilt',target,'free',freed,'fragments spawned',m.fragmentSerial);
}
console.log('PASS: independent single-screen physics and reconstruction');
