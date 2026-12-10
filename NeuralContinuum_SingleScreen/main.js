import {layout,clamp} from './physics.mjs';
import {Artwork} from './render.mjs';
import {GPUContext} from './gpu.mjs';
const $=id=>document.getElementById(id);
const config=await fetch('./config.json').then(r=>{if(!r.ok)throw Error('config.json not found');return r.json()});
const L=layout(config),query=new URLSearchParams(location.search),view=query.get('view')||'master',master=view==='master';
const canvas=$('visual'),makeCanvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
const one=Object.keys(config.screens).length===1;
const engine=query.get('renderer')==='canvas'?'canvas':'gpu';
let art=null,renderer=null,rendererName='Starting renderer',drawCount=0,fps=0,fpsAt=performance.now();
function outputView(){return one?'center':master?$('preview').value:view;}
function showError(message){$('panel').hidden=false;$('error').textContent=message;}
function mainRenderer(){
 let g=null;
 if(engine!=='canvas')g=new GPUContext(canvas);
 art=new Artwork(canvas,L,makeCanvas,g);
 rendererName=g?'WebGL2 GPU (main thread)':'Canvas 2D';
}
if(typeof canvas.transferControlToOffscreen==='function'){
 const off=canvas.transferControlToOffscreen();
 renderer=new Worker(new URL('./render-worker.mjs',import.meta.url),{type:'module'});
 renderer.onmessage=e=>{
  const m=e.data;
  if(m.type==='ready')rendererName=m.renderer+' · worker';
  if(m.type==='drawn'){drawCount++;port.postMessage({type:'ack',seq:m.seq});$('waiting').hidden=true;}
  if(m.type==='error'){showError(m.message+' — try adding &renderer=canvas to the URL.');}
 };
 renderer.onerror=e=>showError(e.message||'Render worker failed; use Chrome.');
 renderer.postMessage({type:'init',canvas:off,view:outputView(),config,renderer:engine},[off]);
}else{
 try{mainRenderer();}catch(e){showError('WebGL2 could not start. Add &renderer=canvas to the URL. '+e.message);}
}
if(one){$('output').hidden=true;$('output').style.display='none';$('preview').value='center';$('preview').parentElement.hidden=true;}

// One simulation lives in a SharedWorker, independent of any window's rendering.
const worker=new SharedWorker(new URL('./simulation.mjs',import.meta.url),{type:'module',name:'neural-continuum-fast-v10'});
const port=worker.port;
let frame=null,lastFrame=0,paused=false,lastAck=-1,lastUI=0;
function sendControls(){
 if(!master)return;
 const ids=['mode','gravity','bpm','amp','freq','theta','delta','turb','architecture','field','grid','wave','force','count','invert'];
 const c=Object.fromEntries(ids.map(id=>[id,$(id).type==='checkbox'?$(id).checked:$(id).value]));
 port.postMessage({type:'controls',controls:{...c,paused}});
}
$('grid').value=config.gridOpacity??.13;$('architecture').value=config.architecture??.45;$('field').value=config.radialField??.95;$('bpm').value=config.simulationBpm??70;$('bpmLabel').textContent=$('bpm').value;$('bpm').oninput=()=>{$('bpmLabel').textContent=$('bpm').value;};$('wave').value=config.waveResonance??.84;
if(![...$('count').options].some(o=>+o.value===config.particleCount)){
 const o=document.createElement('option');o.value=config.particleCount;o.textContent=Number(config.particleCount).toLocaleString();$('count').append(o);
}
$('count').value=config.particleCount||36000;

$('beat').onclick=manualBeat;
function setManualTilt(v){if(!master)return;if($('mode').value==='auto')$('mode').value='mouse';$('mouse').checked=false;$('gravity').value=v;sendControls();}
$('left').onclick=()=>setManualTilt(-1);
$('right').onclick=()=>setManualTilt(1);
$('gravity').oninput=()=>{if($('mode').value==='auto')$('mode').value='mouse';};
if(!master){$('panel').hidden=true;$('waiting').hidden=false;$('status').textContent='Output window · connecting to shared simulation';}
if(query.get('preview')==='center')$('preview').value='center';
if(query.get('mode')==='live')$('mode').value='live';
let dirty=true,lastDrawn=null;
function resize(){dirty=true;const px=Math.min(devicePixelRatio||1,1)*(config.quality||1),w=Math.round(innerWidth*px),h=Math.round(innerHeight*px);if(renderer)renderer.postMessage({type:'resize',width:w,height:h,view:outputView()});else{canvas.width=w;canvas.height=h;}}
addEventListener('resize',resize);resize();
const setStatus=txt=>{$('status').textContent=txt;};
function manualBeat(){port.postMessage({type:'beat-request'});}
canvas.addEventListener('click',manualBeat);
addEventListener('keydown',e=>{if(e.code==='Space'&&!e.repeat&&!['INPUT','SELECT','BUTTON','TEXTAREA'].includes(document.activeElement?.tagName)){e.preventDefault();manualBeat();}});

function neutral(){setManualTilt(0);}
$('neutral').onclick=neutral;$('pause').onclick=()=>{paused=!paused;$('pause').textContent=paused?'Resume':'Pause';sendControls()};
$('full').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else document.documentElement.requestFullscreen?.()};
addEventListener('keydown',e=>{if(e.key.toLowerCase()==='h')$('panel').hidden=!$('panel').hidden;if(e.key.toLowerCase()==='f')$('full').click();if(e.key.toLowerCase()==='r'&&master)neutral()});
let dragging=false;
canvas.addEventListener('pointerdown',e=>{if(master&&$('mode').value!=='live'){dragging=true;canvas.setPointerCapture(e.pointerId);}});
canvas.addEventListener('pointermove',e=>{if(master&&$('mode').value!=='live'&&(dragging||$('mouse').checked)){if($('mode').value==='auto')$('mode').value='mouse';$('gravity').value=clamp(e.clientX/innerWidth*2-1,-1,1);sendControls();}});
function endDrag(){if(dragging){dragging=false;setManualTilt(0);}}
canvas.addEventListener('pointerup',endDrag);canvas.addEventListener('pointercancel',endDrag);

let lastStatus=null;
port.onmessage=e=>{
 const m=e.data;
 if(m.type==='frame'){
  frame=m.frame;lastFrame=performance.now();
  if(renderer){
   // Transferring typed array buffers avoids copying each particle a second time.
   const arrays=['x','y','vx','vy','state','opacity'].map(k=>frame[k].buffer);
   renderer.postMessage({type:'frame',frame},arrays);
  }else $('waiting').hidden=true;
 }
 if(m.type==='status'){
  lastStatus=m;
  if(master){
   if(m.mode==='live'||m.mode==='auto'){
    $('amp').value=m.signal.alpha;$('freq').value=m.signal.beta;$('theta').value=m.signal.theta;$('delta').value=m.signal.delta;
    if(m.mode==='auto')$('gravity').value=m.target;
   }
   $('bpmLabel').textContent=m.mode==='live'?(m.validBpm?Math.round(m.bpm):'—'):$('bpm').value;
   $('rollValue').textContent=m.roll.toFixed(2);
   setStatus(m.text+'\n'+rendererName+' · '+fps+' fps');
  }
 }
 if(m.type==='error'){ $('waiting').hidden=true; $('panel').hidden=false;$('error').textContent=m.message; }
};
worker.onerror=e=>{$('panel').hidden=false;$('error').textContent=e.message||'Shared simulation could not start. Open in Chrome via the local HTTP server.';};
port.start();
port.postMessage({type:'join',role:master?'master':view});
if(master){
 $('panel').addEventListener('input',sendControls);
 $('panel').addEventListener('change',sendControls);
 sendControls();
}
$('preview').onchange=()=>{dirty=true;if(renderer)renderer.postMessage({type:'view',view:outputView()});};
function tick(now){
 requestAnimationFrame(tick);
 if(!master&&now-lastUI>350){lastUI=now;setStatus(frame?'Shared simulation · '+view:'Connecting to shared simulation');}
 if(now-fpsAt>=1000){fps=Math.round(drawCount*1000/(now-fpsAt));drawCount=0;fpsAt=now;}
 if(!renderer&&art&&(dirty||frame!==lastDrawn)){
  art.draw(frame,outputView());dirty=false;lastDrawn=frame;drawCount++;
  if(frame&&frame.seq!==lastAck){lastAck=frame.seq;port.postMessage({type:'ack',seq:lastAck});}
 }
}
addEventListener('pagehide',()=>port.postMessage({type:'leave'}));
addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
requestAnimationFrame(tick);
