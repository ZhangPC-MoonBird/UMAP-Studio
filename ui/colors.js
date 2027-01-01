'use strict';
function renderDimensions(){
 const count=ds.dimensions?.[o.embedding]||2;
 const isPCA=/pca/i.test(o.embedding);
 const show=count>2||isPCA;
 hide('dimensionPair',!show);
 if(!show)return;
 if(o.xDim===o.yDim||Math.max(o.xDim,o.yDim)>count){o.xDim=1;o.yDim=2;}
 for(const id of ['xDim','yDim']){
  const el=$(id);
  if(el.options.length!==count||el.dataset.axis!==o.embedding){
   el.dataset.axis=o.embedding;
   const frag=document.createDocumentFragment();
   for(let i=1;i<=count;i++)frag.append(new Option((isPCA?'PC ':'维度 ')+i,i));
   el.replaceChildren(frag);
  }
  el.value=o[id];
 }
}
for(const id of ['xDim','yDim'])$(id).onchange=()=>{
 const alt=id==='xDim'?'yDim':'xDim', v=+$(id).value;
 if(o[alt]===v)o[alt]=o[id];
 o[id]=v;renderDimensions();setZoom(1);schedule(0);
};
$('swapAxes').onclick=()=>{[o.xDim,o.yDim]=[o.yDim,o.xDim];renderDimensions();setZoom(1);schedule(0);};
function colorDefaults(){
 return {ramp:'violet',rampColors:null,reverse:false,midpoint:.5,gamma:1,scaleMode:'auto',lowQ:0,highQ:99,vmin:'',vmax:''};
}
function rampStops(){
 const colors=o.rampColors?[...o.rampColors]:ramps[o.ramp].slice(1);
 if(o.reverse)colors.reverse();
 return colors;
}
function colorPreview(){
 const stops=rampStops();
 const pivot=o.midpoint**o.gamma;
 const anchors=stops.length===3?[0,pivot,1]:[0,pivot/2,pivot,(1+pivot)/2,1];
 const values=stops.map(hex=>[1,3,5].map(k=>parseInt(hex.slice(k,k+2),16)));
 const progression=[];
 for(let i=0;i<=50;i++){
   const x=(i/50)**o.gamma;
   const n=Math.max(1,anchors.findIndex(t=>t>=x));
   const f=(x-anchors[n-1])/(anchors[n]-anchors[n-1]);
   const color=values[n].map((v,c)=>Math.round(v*f+values[n-1][c]*(1-f)));
   progression.push('rgb('+color.join(',')+') '+(i*2)+'%');
 }
 const background='linear-gradient(90deg,'+progression.join(',')+')';
 $('colorBar').style.background=background;
 const strip=$('paletteButton').querySelector('.ramp');
 if(strip)strip.style.background=background;
 if(strip&&o.rampColors)$('paletteButton').firstChild.textContent='自定义';
 $('colorLow').value=stops[0];$('colorMid').value=stops[(stops.length-1)/2];
 $('colorHigh').value=stops.at(-1);
 $('colorMid').style.left='clamp(24px,'+o.midpoint*100+'%,calc(100% - 24px))';
 for(const id of ['midpoint','gamma']){
    $(id).value=o[id];slider(id);
    $(id).nextElementSibling.value=id==='midpoint'?Math.round(o[id]*100)+'%':o[id].toFixed(2);
 }
 $('reverse').classList.toggle('selected',o.reverse);
}
function colorControls(show){
 hide('colorTools',!show);if(!show)return;
 colorPreview();
 $('colorRange').value=o.scaleMode;
 const q=o.scaleMode==='quantile';
 hide('rangeValues',o.scaleMode==='auto');
 text('lowLabel',q?'下百分位 (%)':'数值下限');text('highLabel',q?'上百分位 (%)':'数值上限');
 $('rangeLow').value=q?o.lowQ:o.vmin;$('rangeHigh').value=q?o.highQ:o.vmax;
 for(const id of ['rangeLow','rangeHigh']){
   const input=$(id);
   if(q){input.min=0;input.max=100;}else{input.removeAttribute('min');input.removeAttribute('max');}
 }
 showScaleReadout();
}
function showScaleReadout(){
 const rounded=x=>Number(x.toPrecision(4));
 const values=(plot?.scales||[]).map(r=>r.label+'   '+rounded(r.low)+' – '+rounded(r.high));
 text('rangeNote',values.length?'当前色阶\n'+values.join('\n'):'调整色阶不影响原始数据。');
}
for(const id of ['midpoint','gamma'])$(id).oninput=()=>{
 o[id]=+$(id).value;colorPreview();schedule(200);
};
for(const id of ['colorLow','colorMid','colorHigh'])$(id).oninput=()=>{
 const stops=['colorLow','colorMid','colorHigh'].map(k=>$(k).value);
 o.rampColors=o.reverse?stops.reverse():stops;colorPreview();schedule(200);
};
$('colorRange').onchange=()=>{
 o.scaleMode=$('colorRange').value;colorControls(true);schedule(0);
};
for(const id of ['rangeLow','rangeHigh'])$(id).oninput=()=>{
 const q=o.scaleMode==='quantile',lower=id==='rangeLow';
 const key=q?(lower?'lowQ':'highQ'):(lower?'vmin':'vmax');
 o[key]=$(id).value===''?'':Number($(id).value);
 schedule(360);
};
$('reverse').onclick=()=>{o.reverse=!o.reverse;colorPreview();schedule(0);};
$('resetRamp').onclick=()=>{Object.assign(o,colorDefaults());controls();schedule(0);};
$('faint').onclick=()=>{
 Object.assign(o,{midpoint:.24,gamma:.55,scaleMode:'quantile',lowQ:0,highQ:98});
 colorControls(true);schedule(0);
};
$('strong').onclick=()=>{
 Object.assign(o,{midpoint:.72,gamma:1.8,scaleMode:'auto'});
 colorControls(true);schedule(0);
};
