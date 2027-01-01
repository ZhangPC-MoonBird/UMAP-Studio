'use strict';
function usesGenes(options){
 return geneViews.includes(options.view)||(options.view==='spatial'&&options.spatialMode!=='group');
}
function quickGenes(){
 const box=$('quickGenes');
 box.replaceChildren();
 if(o.view!=='spatial'||!usesGenes(o)||!geneReady){box.hidden=true;return;}
 const hits=['Clu','Acta2','Tnnt2','Nppa','Pecam1','Col1a1'].map(k=>byLower.get(k.toLowerCase())).filter(k=>k&&!o.genes.includes(k));
 for(const name of hits.slice(0,4)){
  const button=node('button','+ '+name);button.onclick=()=>addGenes(name);box.append(button);
 }
 box.hidden=!box.childElementCount;
}
function spatialCaption(data){
 const details=[];
 if(data.overview)details.push('采样位置 · 选择基因查看表达');
 else details.push(usesGenes(o)?(ds.sourceLabels?.[o.source]??o.source)+' · 按保存值着色':o.group);
 if(data.scales.length&&ds.sections.length>1&&(data.slices.length>1||o.allSliceScale))details.push('同一特征跨切片共用色阶');
 if(data.slices.some(s=>s.estimated))details.push('点径按间距估算');
 if(data.images)details.push('底图为位图，空间点为矢量');
 else details.push('空间点为矢量');
 return details.join('  ·  ');
}
function namedSlides(){
 return o.section?[o.section]:ds.sections.map(s=>s.name);
}
function angleOf(name){
 return Object.hasOwn(o.rotations,name)?o.rotations[name]:0;
}
function rotateControls(){
 const parts=namedSlides();
 const a=angleOf(parts[0]);
 const same=parts.every(s=>angleOf(s)===a);
 $('angle').value=same?a:'';
 $('angle').placeholder='不同';
 $('rotate').value=same?a:0;
 $('rotate').style.background='linear-gradient(to right,#138b82 '+((+$('rotate').value+180)/3.6)+'%,#dce6ec 0)';
 text('angleHint',o.section?'正值顺时针，当前角度仅用于本张切片。':same?'当前操作会应用到全部切片。':'角度各不相同。左右键分别转动，滑块统一角度。');
}
function updateAngle(value,delta=false,wait=100){
 if(!Number.isFinite(value))return;
 const changes=namedSlides().map(name=>{
  let deg=delta?angleOf(name)+value:value;
  deg=Number((((deg%360)+360)%360).toFixed(2));
  if(deg>180)deg-=360;
  return [name,Number(deg.toFixed(2))];
 });
 o.rotations={...o.rotations,...Object.fromEntries(changes)};
 rotateControls();setZoom(1);schedule(wait);
}
function spotSlider(id){
 const el=$(id);
 el.style.background='linear-gradient(to right,#138b82 '+(100*(+el.value-el.min)/(el.max-el.min))+'%,#dce6ec 0)';
 el.nextElementSibling.value=id==='spotScale'?Number(el.value).toFixed(2)+'×':Math.round(el.value*100)+'%';
}
function spatialControls(active){
 const has=ds.sections?.length>0;
 $('spatialTab').disabled=!has;
 $('spatialTab').title=has?'SpatialFeaturePlot · 切片与表达':'文件中未检测到空间坐标';
 hide('spatialControls',!active||!has);hide('tissueControls',!active||!has);
 text('unit',active?'空间点':'细胞');
 if(!active||!has)return;
 const many=ds.sections.length>1;
 const index=ds.sections.findIndex(s=>s.name===o.section);
 const selected=ds.sections[index];
 const gene=usesGenes(o);
 const menu=$('section');
 menu.replaceChildren();
 for(const s of ds.sections)menu.add(new Option(s.name+'  ·  '+fmt(s.n)+' 点',s.name));
 if(many)menu.add(new Option('全部切片  ·  '+ds.sections.length+' 张',''));
 menu.value=o.section;
 hide('sliceNav',!many);
 text('sectionCount',selected?(index+1)+' / '+ds.sections.length:ds.sections.length+' 张');
 $('allSections').classList.toggle('active',!o.section);
 $('prevSection').disabled=index===0;
 $('nextSection').disabled=index===ds.sections.length-1;
 $('spatialGenes').classList.toggle('active',gene);
 $('spatialGenes').disabled=!ds.sources.length;
 $('spatialGroups').classList.toggle('active',!gene);
 const withImage=selected?selected.hasImage:ds.sections.some(s=>s.hasImage);
 hide('imageTools',!withImage);hide('noImage',withImage);
 if(gene)text('matrixNote',o.source==='Spatial / data'?'按保存值显示，data 层不一定已归一化。':'按原矩阵值显示。');
 if(ds.kind==='DEMO')text('noImage','模拟切片 · 仅用于试用空间绘图。');
 else text('noImage','仅有空间坐标，无匹配的组织底图。');
 hide('linkScale',!many||!selected||(!gene&&!o.continuous));
 for(const key of ['hideZero','showImage','cropImage','allSliceScale'])$(key).checked=!!o[key];
 hide('imageStrength',!o.showImage);hide('zeros',!gene);
 for(const id of ['imageAlpha','spotScale','spotAlpha']){
  $(id).value=id==='spotAlpha'?o.alpha:o[id];spotSlider(id);
 }
 rotateControls();
}
function setSection(name){
 o.section=name;spatialControls(true);setZoom(1);schedule(0);
}
$('section').onchange=e=>setSection(e.target.value);
$('prevSection').onclick=()=>{
 const i=ds.sections.findIndex(s=>s.name===o.section);
 setSection(ds.sections[i<0?ds.sections.length-1:Math.max(i-1,0)].name);
};
$('nextSection').onclick=()=>{
 const i=ds.sections.findIndex(s=>s.name===o.section);
 setSection(ds.sections[Math.min(ds.sections.length-1,i+1)].name);
};
$('allSections').onclick=()=>setSection('');
$('turnLeft').onclick=()=>updateAngle(-90,true,0);
$('turnRight').onclick=()=>updateAngle(90,true,0);
$('angleReset').onclick=()=>updateAngle(0,false,0);
$('angle').onchange=e=>updateAngle(Number(e.target.value));
$('angle').onkeydown=e=>{if(e.key==='Enter')e.target.blur();};
$('rotate').oninput=e=>updateAngle(+e.target.value,false,200);
for(const id of ['imageAlpha','spotScale','spotAlpha'])$(id).oninput=()=>{
 o[id==='spotAlpha'?'alpha':id]=Number($(id).value);spotSlider(id);schedule(180);
 if(id==='spotAlpha'){$('alpha').value=o.alpha;slider('alpha');}
};
for(const id of ['hideZero','showImage','cropImage','allSliceScale'])$(id).onchange=e=>{
 o[id]=e.target.checked;hide('imageStrength',!o.showImage);schedule(0);
};
$('spatialGenes').onclick=()=>{o.spatialMode='feature';controls();schedule(0);};
$('spatialGroups').onclick=()=>{o.spatialMode='group';controls();schedule(0);};
