'use strict';
// Resize the SVG itself. CSS transforms of a composited bitmap lose detail at high zoom.
function currentDocument(){return documentsById.get(ds?.uid);}
function applyViewport(surface,entry){
 if(!entry||!surface)return;
 const camera=entry.camera;
 const canvas=surface.querySelector('.canvas');
 const image=surface.querySelector('.graph');
 const level=camera.z;
 canvas.style.width=canvas.style.height=(100*level)+'%';
 canvas.style.left=(50-50*level+camera.x*100)+'%';
 canvas.style.top=(50-50*level+camera.y*100)+'%';
 const pane=surface.closest('article');
 const percent=Math.round(100*level)+'%';
 if(pane.id==='figure'){
  zoom=level;text('zoom',percent);
  $('minus').disabled=zoom<=.5;$('plus').disabled=zoom>=16;
 }else{
  pane.querySelector('.magnification').textContent=percent;
 }
 image.draggable=false;
}
function clampCamera(c){
 const max=.5+c.z*.42;
 c.x=Math.min(max,Math.max(-max,c.x));c.y=Math.min(max,Math.max(-max,c.y));
}
function zoomAt(surface,entry,scale,point){
 if(!entry)return;
 const c=entry.camera, before=c.z;
 c.z=Math.min(16,Math.max(.5,scale));
 const t=c.z/before;
 c.x=c.x*t+(point?.x||0)*(1-t);
 c.y=c.y*t+(point?.y||0)*(1-t);
 clampCamera(c);cancelHover();applyViewport(surface,entry);
}
function resetCamera(surface,entry){
 if(!entry)return;
 entry.camera={z:1,x:0,y:0};cancelHover();applyViewport(surface,entry);
}
function setZoom(level){
 if(level===1)resetCamera($('viewport'),currentDocument());
 else zoomAt($('viewport'),currentDocument(),level);
}

let hoverTimer, touchDrag=null;
function cancelHover(){++hoverRun;clearTimeout(hoverTimer);hide('hover',true);}
function inspectCell(e,record,area){
 cancelHover();
 if(!record?.data||(!uViews.includes(record.options.view)&&record.options.view!=='spatial')||record.error||record.pending||!area.isConnected)return;
 if(area.id==='viewport'&&finished!==revision)return;
 const user={x:e.clientX,y:e.clientY},data=record.data,run=hoverRun;
 hoverTimer=setTimeout(async()=>{
  if(run!==hoverRun||!area.isConnected)return;
  const rect=area.querySelector('.graph').getBoundingClientRect(),s=Math.min(rect.width/data.width,rect.height/data.height);
  const x=(user.x-rect.left-rect.width/2)/s+data.width/2;
  const y=(user.y-rect.top-rect.height/2)/s+data.height/2;
  if(x<0||x>data.width||y<0||y>data.height)return;
  try{
   const h=await api('hover',{uid:record.info.uid,id:data.id,x,y,radius:Math.max(2,9/s)});
   if(run!==hoverRun||!h)return;
   text('hover',[h.cell,h.label+'  ·  '+h.value,...h.meta.map(pair=>pair.join('  ·  '))].join('\n'));
   const box=$('hover');box.hidden=false;
   box.style.left=Math.max(5,Math.min(innerWidth-box.offsetWidth-10,user.x+14))+'px';
   box.style.top=Math.max(5,Math.min(innerHeight-box.offsetHeight-10,user.y+15))+'px';
  }catch{if(run===hoverRun)hide('hover',true);}
 },65);
}
function bindViewport(surface,recordOf){
 surface.tabIndex=0;
 surface.setAttribute('aria-label','矢量画布。滚轮缩放，拖动平移，双击复位');
 surface.addEventListener('wheel',e=>{
  const entry=recordOf();if(!entry?.url)return;
  e.preventDefault();
  const rect=surface.getBoundingClientRect();
  const point={x:(e.clientX-rect.left)/rect.width-.5,y:(e.clientY-rect.top)/rect.height-.5};
  const delta=e.deltaY*(e.deltaMode===1?18:e.deltaMode===2?240:1);
  zoomAt(surface,entry,entry.camera.z*Math.exp(Math.min(.45,Math.max(-.45,-delta*.002))),point);
 },{passive:false});
 surface.onpointerdown=e=>{
  if(e.button!==0||!recordOf()?.url)return;
  cancelHover();const entry=recordOf();
  touchDrag={entry,area:surface,id:e.pointerId,tx:entry.camera.x,ty:entry.camera.y,x:e.clientX,y:e.clientY,dragged:false};
  surface.setPointerCapture(e.pointerId);
 };
 surface.onpointermove=e=>{
  const d=touchDrag;
  if(!d){inspectCell(e,recordOf(),surface);return;}
  if(d.area!==surface||d.id!==e.pointerId)return;
  const dx=e.clientX-d.x,dy=e.clientY-d.y;
  if(!d.dragged&&Math.hypot(dx,dy)<3)return;
  d.dragged=true;surface.classList.add('dragging');
  const c=d.entry.camera;
  c.x=d.tx+dx/surface.clientWidth;c.y=d.ty+dy/surface.clientHeight;
  clampCamera(c);applyViewport(surface,d.entry);
 };
 surface.onpointerup=e=>{
  const d=touchDrag;
  if(!d||d.id!==e.pointerId)return;
  touchDrag=null;surface.classList.remove('dragging');
  if(!d.dragged&&d.entry!==currentDocument())activateDocument(d.entry.info.uid);
 };
 surface.onpointercancel=surface.onlostpointercapture=()=>{touchDrag=null;surface.classList.remove('dragging');};
 surface.onpointerleave=cancelHover;
 surface.ondblclick=()=>resetCamera(surface,recordOf());
 surface.onkeydown=e=>{
  const entry=recordOf();if(!entry)return;
  const move={ArrowLeft:[.065,0],ArrowRight:[-.065,0],ArrowUp:[0,.065],ArrowDown:[0,-.065]}[e.key];
  if(move){entry.camera.x+=move[0];entry.camera.y+=move[1];clampCamera(entry.camera);applyViewport(surface,entry);}
  else if(e.key==='0')resetCamera(surface,entry);
  else if(['+','=','-'].includes(e.key))zoomAt(surface,entry,entry.camera.z*(e.key==='-'?1/1.3:1.3));
  else return;
  e.preventDefault();
 };
}
bindViewport($('viewport'),currentDocument);
