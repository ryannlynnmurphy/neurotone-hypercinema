import {Artwork} from './render.mjs';
import {GPUContext} from './gpu.mjs';
import {layout} from './physics.mjs';
let art,canvas,view='center',frame=null;
function draw(){
 if(!art||!frame)return;
 art.draw(frame,view);
}
globalThis.onmessage=e=>{
 const m=e.data;
 try{
  if(m.type==='init'){
   canvas=m.canvas;view=m.view;
   canvas.addEventListener?.('webglcontextlost',e=>{e.preventDefault();postMessage({type:'error',message:'GPU context lost. Reload the window or use renderer=canvas.'});});
   const context=m.renderer==='canvas'?null:new GPUContext(canvas);
   art=new Artwork(canvas,layout(m.config),(w,h)=>new OffscreenCanvas(w,h),context);
   postMessage({type:'ready',renderer:context?'WebGL2 GPU':'Canvas 2D'});
  }else if(m.type==='resize'){
   canvas.width=m.width;canvas.height=m.height;view=m.view;draw();
  }else if(m.type==='view'){view=m.view;draw();}
  else if(m.type==='frame'){frame=m.frame;draw();postMessage({type:'drawn',seq:frame.seq});}
 }catch(error){postMessage({type:'error',message:String(error)});}
};
