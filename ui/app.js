'use strict';
const $=id=>document.getElementById(id);
const all=selector=>Array.from(document.querySelectorAll(selector));
const hide=(id,v)=>$(id).hidden=!!v;
const fmt=n=>Number(n).toLocaleString('en-US');
const text=(id,s)=>$(id).textContent=s;
const icons={
 tissue:'M6 3h12l4 9-4 9H6l-4-9zM8 8h.6m6.8 0h.6M11.7 12h.6M8 16h.6m6.8 0h.6',
 window:'M14 3h7v7m0-7L11 13M10 4H4v16h16v-6',
 swap:'M3 8h18l-4-4M21 16H3l4 4',
 compare:'M3 4h7v16H3zM14 4h7v16h-7z',
 folder:'M3 18V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v2M3 19l3-8h16l-3 9H4Z',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4 3c-1 .4-1 1-1 2m0 3h.01',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',
 database:'M3 6a9 3.5 0 0 0 18 0 9 3.5 0 0 0-18 0v12a9 3.5 0 0 0 18 0V6M3 12a9 3.5 0 0 0 18 0',
 sliders:'M3 6h10m5 0h3M3 12h3m5 0h10M3 18h10m5 0h3M18 6a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0M11 12a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0M18 18a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0',
 reset:'M3 3v6h6M4 8a9 9 0 1 1-.5 7',filter:'M3 5h18l-7 8v6l-4 2v-8Z',
 palette:'M12 22a10 10 0 1 1 10-10c0 3-2 4-4 4h-4c-4 0 3 6-2 6ZM7 9h.5m4-3h.5m4.5 3h.5M6 14h.5',
 scatter:'M3 3v18h18M8 15h.8M7 10h.8M11 12h.8M15 14h.8M16 6h.8M19 9h.8M12 7h.8',
 gene:'M5 2c0 12 14 8 14 20M19 2c0 12-14 8-14 20M6 5h12M6 19h12M9 9h6M9 15h6',
 violin:'M7 2c0 6-4 7-4 10s4 3 4 10c0-7 4-7 4-10S7 8 7 2Zm10 0c0 9-4 10-4 13s4 3 4 7c0-4 4-4 4-7s-4-4-4-13Z',
 bar:'M3 10h4v11H3zM10 3h4v18h-4zM17 7h4v14h-4zM3 15h4m3-5h4m3 4h4',
 dot:'M8 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M20 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M10 17a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0M19 17a1.6 1.6 0 1 1-3.2 0 1.6 1.6 0 1 1 3.2 0',
 minus:'M5 12h14',plus:'M5 12h14m-7-7v14',full:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.3',
 table:'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11'
};
function icon(name){
 const i=document.createElement('i');
 i.innerHTML='<svg viewBox="0 0 24 24" fill="none" aria-hidden="true" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[name]+'"/></svg>';
 return i;
}
all('[data-i]').forEach(i=>i.replaceWith(icon(i.dataset.i)));
const token=location.hash.slice(1)||sessionStorage.getItem('studio');
if(token){sessionStorage.setItem('studio',token);history.replaceState(null,'','/');}
let ds=null, o={}, catalog=[], byLower=new Map(), plot=null, revision=0, timer, geneReq=0, toastTimer, zoom=1, asPct=false, geneReady=false;
let loading=false,saving=false,rendering=false,nextRender=null,hoverRun=0,finished=-1;
const geneViews=['feature','violin','dot'];
const uViews=['cluster','feature'];
const palettes={
 studio:['经典','#138d89','#6674d9','#ee8c48','#cf5782','#53a2d5','#82ab4a','#9a68c7','#d5ac37'],
 nature:['柔和','#3c5488','#e64b35','#00a087','#4dbbd5','#f39b7f','#8491b4','#91d1c2','#dc9c40'],
 safe:['色盲友好','#0072b2','#e69f00','#009e73','#cc79a7','#56b4e9','#d55e00','#929021','#505967']
};
const ramps={violet:['紫罗兰','#e3e7ee','#bfc0ef','#9486ea','#6b4bd4','#3c1593'],warm:['暖红','#e5e9ed','#ffd296','#ef8858','#d43843','#891737'],sea:['青绿','#eaedf0','#9bded1','#49b9ad','#008782','#084456'],diverge:['蓝白红','#2d55b9','#9bc6ed','#f1f1f1','#f79a76','#bd263c']};
async function api(endpoint,data={},binary=false){
 let response;
 try{
   response=await fetch('/'+endpoint,{method:'POST',headers:{'X-Studio':token||'','Content-Type':'application/json'},body:JSON.stringify({uid:ds?.uid,...data})});
 }catch{throw Error('连接已断开，请重新启动 UMAP Studio。');}
 if(!response.ok){const msg=await response.json();throw Error(msg.error);}
 return binary?response.blob():response.json();
}
function toast(message,duration=3400){
 clearTimeout(toastTimer);text('toast',message);hide('toast',false);
 toastTimer=setTimeout(()=>hide('toast',true),duration);
}
function options(id,items,value,empty){
 let select=$(id);
 select.replaceChildren();
 if(empty!==undefined)select.add(new Option(empty,''));
 for(const item of items){
  let opt=typeof item==='string'?new Option(item,item):new Option(item.name+'  ·  '+fmt(item.n)+' 类',item.name);
  select.add(opt);
 }
 select.value=value;
}
function node(tag,content,css){
 const n=document.createElement(tag);
 if(content!==undefined)n.textContent=content;
 if(css)n.className=css;
 return n;
}

function freshOptions(info){
 const d=info.defaults;
 return {...d,genes:info.kind==='DEMO'?['Tnnt2','Col1a1','Pecam1']:[],view:info.kind!=='DEMO'&&info.sections.length?'spatial':info.embeddings.length?'cluster':'composition',
   section:info.sections[0]?.name||'',rotations:{},spatialMode:info.sources.length?'feature':'group',
   spotScale:1,showImage:true,cropImage:true,imageAlpha:.72,hideZero:false,allSliceScale:false,
   embedding:d.embedding||info.embeddings[0]||'',xDim:1,yDim:2,size:1,alpha:.88,labels:true,axes:true,legend:true,
   filter:'',keep:[],split:'',title:'',palette:'studio',continuous:false,percent:true,barLabels:false,
   colors:{},points:false,shared:false,...colorDefaults()};
}
function setDefaults(info,prior=null){
 ds=info;
 const entry=documentsById.get(ds.uid);
 plot=null;hide('graph',true);hide('legend',true);hide('notice',true);
 text('geneHint','支持逗号、空格或换行分隔');$('geneHint').classList.remove('problem');
 o=prior||freshOptions(ds);
 if(!prior)groupChange(o.group);
 entry.options=o;
 text('filename',ds.name);$('filename').title=ds.name;
 text('kind',ds.kind==='DEMO'?'模拟':ds.kind);
 text('nCells',fmt(ds.n));text('nFields',fmt(ds.fields.length));text('nGenes','—');
 options('embedding',ds.embeddings,o.embedding,ds.embeddings.length?undefined:'无可用坐标');
 options('source',ds.sources,o.source,ds.sources.length?undefined:'无可用矩阵');
 for(const item of $('source').options)if(ds.sourceLabels?.[item.value])item.textContent=ds.sourceLabels[item.value];
 options('group',ds.fields,o.group);
 options('sample',ds.fields,o.sample,o.sample?undefined:'请选择横轴字段');
 options('split',ds.fields.filter(f=>f.n<=2000),o.split,'不分面');
 options('filterField',ds.fields.filter(f=>f.n<=2000),o.sample);
 $('filterButton').disabled=$('filterField').options.length===0;
 $('title').value=o.title;$('columns').value=o.columns||'';$('search').value='';
 $('settings').parentElement.scrollTop=entry.scroll||0;
 for(const key of ['size','alpha']){$(key).value=o[key]; slider(key);}
 loadGenes(true);controls();
 if(!prior)setZoom(1);
 else applyViewport($('viewport'),entry);
 if(prior&&entry.data&&entry.key===JSON.stringify(o)){
   ++revision; clearTimeout(timer);nextRender=null;title();displayPlot(entry);
 }else schedule(0);
}

async function loadGenes(initial=false){
 const id=++geneReq;
 catalog=[];byLower.clear();geneReady=false;text('nGenes','—');
 if(!o.source){geneReady=true;return;}
 try{
   const list=await api('genes',{source:o.source});
   if(id!==geneReq)return;
   catalog=list;geneReady=true;
   for(const g of list){let k=g.toLowerCase();byLower.set(k,byLower.has(k)?null:g);}
   text('nGenes',fmt(list.length));
   const valid=new Set(list);
   if(document.activeElement===$('search'))suggestions();
   const missing=o.genes.filter(g=>!valid.has(g));

   if(missing.length)toast('当前表达层缺少 '+missing.join('、')+'，请重新选择或更换矩阵。',5500);
   chips();
   if(geneViews.includes(o.view)&&!(initial&&plot&&finished===revision))schedule(0);
 }catch(e){if(id===geneReq){geneReady=true;message(e.message);toast(e.message);}}
}
function slider(key){
 const el=$(key), value=+el.value;
 el.style.background='linear-gradient(to right, #138b82 '+100*(value-el.min)/(el.max-el.min)+'%, #e2e9ed 0)';
 el.nextElementSibling.value=key==='alpha'?Math.round(value*100)+'%':value.toFixed(1)+'×';
}
function toggle(key,label){
 const el=node('label',label), box=node('input');
 box.type='checkbox';box.checked=o[key];box.id='toggle-'+key;
 box.onchange=()=>{o[key]=box.checked;schedule();};el.append(box);$('toggles').append(el);
}
function changes(v,keys){
 for(const el of all('#'+v+' button'))el.classList.toggle('active',el.dataset.mode===keys);
}
function controls(){
 const v=o.view, spatial=v==='spatial',gene=usesGenes(o), umap=uViews.includes(v), isBar=v==='composition',
       cat=(v==='cluster'||(spatial&&!gene))&&!o.continuous;
 for(const el of all('[data-view]'))el.classList.toggle('active',el.dataset.view===v);
 hide('sourceField',!gene);hide('geneField',!gene);hide('embField',!umap);hide('groupField',v==='feature'||(spatial&&gene));
 hide('sampleField',!isBar);hide('barField',!isBar);hide('useSample',isBar||!ds.defaults.sample||ds.defaults.sample===ds.defaults.group);
 hide('splitField',isBar||spatial);hide('colField',isBar||(!o.split&&['cluster','dot'].includes(v)));
 hide('pointField',!umap);hide('scaleMode',(!spatial&&v!=='cluster')||!ds.fields.find(f=>f.name===o.group)?.numeric);
 text('groupLabel',isBar?'堆叠字段':v==='cluster'||spatial?'着色字段':'分组字段');
 text('useSample',o.group===ds.defaults.sample?'按分群着色':'按样本着色');
 changes('scaleMode',o.continuous?'num':'cat');changes('barMode',o.percent?'pct':'count');
 text('matrixNote',o.source.toLowerCase().includes('scale')?'当前层可能含中心化或缩放值。':o.source.match(/counts|raw\.X/i)?'按原矩阵值显示，不进行归一化。':'');
 text('filterText',o.filter?o.filter+' · 已选 '+o.keep.length+' 类':spatial?'筛选空间点':'筛选细胞');
 $('filterButton').classList.toggle('active',!!o.filter);
 $('toggles').replaceChildren();
 if(cat&&!spatial)toggle('labels','显示分群标签');
 if(umap)toggle('axes','显示坐标轴');
 if(isBar)toggle('barLabels','标注数值');
 if(cat||isBar)toggle('legend','导出图例');
 if(v==='violin')toggle('points','叠加细胞散点');
 renderDimensions();
 if(v==='feature'||(spatial&&gene))toggle('shared','多基因共用色阶');
 if(v==='violin'&&o.split)toggle('shared','同基因各分面共用纵轴');
 const grad=!cat&&v!=='violin'&&!isBar;paletteOptions(grad);colorControls(grad);
 spatialControls(spatial);
 chips();hide('menu',true);hide('results',true);hide('paletteMenu',true);
}
function paletteOptions(ramp){
 const list=ramp?ramps:palettes,key=ramp?'ramp':'palette';
 hide('resetColors',ramp||!Object.keys(o.colors).length);
 text('paletteLabel',ramp?'表达色阶':'分类配色');
 $('paletteMenu').replaceChildren();
 function render(el,k){
   const [name,...colors]=list[k], sw=node('span',undefined,'swatches'+(ramp?' ramp':''));
   if(ramp)sw.style.background='linear-gradient(to right,'+colors.join(',')+')';
   else for(const color of colors){const tile=node('em');tile.style.background=color;sw.append(tile);}
   el.replaceChildren(document.createTextNode(name),sw);
 }
 for(const name of Object.keys(list)){
  const b=node('button');render(b,name);
  b.onclick=()=>{o[key]=name;if(!ramp)o.colors={};else o.rampColors=null;controls();schedule();};$('paletteMenu').append(b);
 }
 render($('paletteButton'),o[key]);$('paletteButton').append(icon('down'));
}
function chips(){
 $('chips').replaceChildren();
 for(const g of o.genes){
   const b=node('button',g+' ×');b.title='移除 '+g;
   b.onclick=()=>{o.genes=o.genes.filter(x=>x!==g);chips();schedule();};
   $('chips').append(b);
 }
 hide('clearGenes',!o.genes.length);
 quickGenes();
}
function resolve(g){return catalog.includes(g)?g:byLower.get(g.toLowerCase());}
function addGenes(raw){
 const clean=raw.trim();
 if(!clean)return;
 const genes=resolve(clean)?[clean]:clean.split(/[,，;\s；、]+/).filter(Boolean);
 const bad=[];
 for(const g of genes){
   const match=resolve(g);
   if(!match){bad.push(g);continue;}
   if(!o.genes.includes(match))o.genes.push(match);
 }
 $('search').value='';hide('results',true);
 text('geneHint',bad.length?'当前矩阵中未匹配或名称不唯一：'+bad.slice(0,6).join('、'):'支持逗号、空格或换行分隔');
 $('geneHint').classList.toggle('problem',bad.length>0);chips();schedule(280);
}
function suggestions(){
 const s=$('search').value.trim().toLowerCase();
 const list=$('results');list.replaceChildren();list.hidden=false;
 const found=catalog.filter(g=>g.toLowerCase().includes(s)&&!o.genes.includes(g));
 found.sort((a,b)=>Number(!a.toLowerCase().startsWith(s))-Number(!b.toLowerCase().startsWith(s)));
 if(!found.length)list.append(node('div',geneReady?'未匹配，回车可批量添加':'正在读取基因列表…','cap muted'));
 for(const g of found.slice(0,25)){
   const btn=node('button',g);btn.onmousedown=e=>e.preventDefault();btn.onclick=()=>{addGenes(g);$('search').focus();};list.append(btn);
 }
}
$('search').oninput=suggestions;$('search').onfocus=suggestions;
$('search').onblur=()=>setTimeout(()=>hide('results',true),120);
$('search').onkeydown=e=>{
 if(e.key==='Enter'||e.key===','){e.preventDefault();addGenes(e.target.value);}
 if(e.key==='Escape')hide('results',true);
};
$('search').onpaste=e=>{const raw=e.clipboardData.getData('text');if(/[\s,，;；、]/.test(raw.trim())){e.preventDefault();addGenes(raw);}};
$('clearGenes').onclick=()=>{o.genes=[];$('search').value='';chips();schedule();};
function message(msg){
 if(ds)markError(documentsById.get(ds.uid),msg);
 hide('busy',true);hide('error',false);text('error',msg);hide('graph',true);hide('legend',true);hide('hover',true);plot=null;canSave(false);
}
function canSave(on){
 for(const id of ['save','formats','summary'])$(id).disabled=!on||saving||loading||finished!==revision;
}
function viewName(opts){
 const v=opts.view;
 if(v==='spatial')return (usesGenes(opts)?'空间表达':'空间分组')+'  ·  '+(opts.section||'全部切片');
 const embed=opts.embedding.replace(/^X_/i,'').replace(/^umap$/i,'UMAP');
 const pca=/pca/i.test(embed);
 const coord=(pca?'PC '+opts.xDim+' × PC '+opts.yDim:embed+(opts.xDim!==1||opts.yDim!==2?' '+opts.xDim+' × '+opts.yDim:''));
 return {cluster:coord+'  ·  '+opts.group,feature:coord+'  ·  基因表达',violin:'表达分布  ·  '+opts.group,composition:'细胞组成  ·  '+opts.sample,dot:'基因表达  ·  '+opts.group}[v];
}
function title(){
 const view=o.view;
 const name=viewName(o);
 text('plotName',name);$('plotName').title=name;
 text('plotCount','');hide('plotCount',true);
 text('caption',uViews.includes(view)?'悬停查看细胞详情，点击图例色块可修改颜色':'统计使用筛选后保留的细胞');
}
function schedule(wait=120){
 const entry=documentsById.get(ds.uid);
 if(entry){entry.options=o;entry.error='';entry.sequence++;}
 ++hoverRun;
 ++revision;clearTimeout(timer);hide('hover',true);canSave(false);nextRender=null;
 hide('notice',true);hide('error',true);
 title();
 timer=setTimeout(()=>render(revision),wait);
}
async function render(rev){
 if(rendering){nextRender=rev;return;}
 if(rev!==revision)return;
 if(o.view==='spatial'&&!ds.sections.length)return message('当前对象没有可用空间坐标。请打开带图像坐标的 Seurat RDS 或带 obsm/spatial 的 H5AD。');
 if(uViews.includes(o.view)&&!o.embedding)return message('文件中没有可用的二维坐标。请切换到小提琴图、组成柱状图或气泡图。');
 if(o.view==='composition'&&!o.sample)return message('请在左侧选择代表样本或条件的横轴字段。');
 if(geneViews.includes(o.view)){
   if(!o.source)return message('文件中未发现可用的表达矩阵。仍可查看分群和细胞组成。');
   if(!geneReady)return message('正在读取基因列表…');
   if(!o.genes.length)return message('在左侧搜索基因，或一次粘贴多个基因名后按回车。');
 }

 const entry=documentsById.get(ds.uid), seq=entry.sequence, key=JSON.stringify(o);
 rendering=true;hide('busy',false);hide('error',true);
 try{
   const data=await api('plot',{uid:entry.info.uid,options:o});
   if(entry.sequence!==seq||!documentsById.has(entry.info.uid))return;
   storeFigure(entry,data,key);
   if(rev===revision&&entry.info===ds)displayPlot(entry);
   else updateOtherPane(entry);
 }catch(e){if(rev===revision)message(e.message);}
 finally{rendering=false;if(nextRender!==null){let next=nextRender;nextRender=null;render(next);}}
}
function displayPlot(entry){
 const data=entry.data;plot=data;
 if($('graph').src!==entry.url)$('graph').src=entry.url;
 hide('graph',false);hide('busy',true);hide('error',true);hide('plotCount',false);
 text('plotCount',fmt(data.n)+(data.spatial?' 个空间点':' 个细胞')+(data.legend.length?'  ·  '+data.legend.length+' 群':''));
 const warnings=[...ds.warnings,...data.notes];
 if(!ds.defaults.embedding&&uViews.includes(o.view))warnings.push(ds.embeddings.length?'未找到 UMAP。当前可用其他已存坐标，请核对降维名称。':'未找到二维坐标，仍可使用统计图。');
 hide('notice',!warnings.length);text('notice',warnings.join('  ·  '));
 legend();showScaleReadout();applyViewport($('viewport'),entry);
 const tips={cluster:'悬停查看细胞，滚轮缩放，拖动平移，双击复位',
    feature:'滚轮缩放，拖动平移，双击复位。同一基因的各分面共用色阶',
    violin:'白点表示中位数，黑线表示第 25 至 75 百分位',
    composition:o.percent?'每根柱以当前横轴组内保留的细胞总数为分母':'每根柱表示当前横轴组内保留的细胞数',
    dot:'颜色表示均值，面积表示当前层数值大于零的比例，叉号表示无有效值'};
 text('caption',data.spatial?spatialCaption(data):tips[o.view]);
 finished=revision;canSave(true);
}
function legend(){
 const current=documentsById.get(ds.uid);
 if(!current||!plot)return;
 paintLegend($('legend'),current,true);
}
$('stat').onclick=()=>{asPct=!asPct;legend();};
$('plus').onclick=()=>setZoom(zoom*1.3);$('minus').onclick=()=>setZoom(zoom/1.3);$('zoom').onclick=()=>setZoom(1);
$('full').onclick=()=>document.body.classList.toggle('expanded');

function groupChange(value){
 o.group=value;$('group').value=value;o.colors={};
 const field=ds.fields.find(f=>f.name===value);
 o.continuous=!!field?.numeric&&field.n>40;
 o.labels=!!field&&field.n<=20&&value!==ds.defaults.sample&&!/sample|orig[_.]?ident|group|condition|donor|batch|timepoint|treatment|样本|分组/i.test(value);
}
$('useSample').onclick=()=>{groupChange(o.group===ds.defaults.sample?ds.defaults.group:ds.defaults.sample);controls();schedule();};
for(const id of ['embedding','group','sample','source','split','columns']){
 $(id).onchange=()=>{
  const value=$(id).value;
  if(id==='group')groupChange(value);
  else if(id==='columns'&&!value)delete o.columns;
  else o[id]=value;
  if(id==='embedding'){o.xDim=1;o.yDim=2;}
  if(id==='source')loadGenes();
  controls();setZoom(1);schedule();
 };
}
$('title').oninput=e=>{o.title=e.target.value;schedule(350);};
for(const key of ['size','alpha'])$(key).oninput=()=>{o[key]=+$(key).value;slider(key);schedule(220);};
for(const b of all('[data-mode]'))b.onclick=()=>{
 if(b.parentElement.id==='scaleMode')o.continuous=b.dataset.mode==='num';
 else o.percent=b.dataset.mode==='pct';
 controls();schedule();
};
for(const b of all('[data-view]'))b.onclick=()=>{
 if(!ds||o.view===b.dataset.view)return;
 if(o.continuous&&!uViews.includes(b.dataset.view)&&b.dataset.view!=='spatial')groupChange(ds.defaults.group);
 if(b.dataset.view==='composition'&&o.group===o.sample&&ds.defaults.group!==o.sample)groupChange(ds.defaults.group);
 o.view=b.dataset.view;setZoom(1);controls();schedule(0);
};
$('reset').onclick=()=>{if(ds){documentsById.get(ds.uid).scroll=0;setDefaults(ds);}};
$('resetColors').onclick=()=>{o.colors={};controls();schedule();};
$('paletteButton').onclick=()=>{
 const el=$('paletteMenu');el.hidden=!el.hidden;
 if(!el.hidden)el.scrollIntoView({block:'nearest'});
};
$('formats').onclick=()=>hide('menu',!$('menu').hidden);
document.addEventListener('click',e=>{
 if(!e.target.closest('.export'))hide('menu',true);
 if(!e.target.closest('#paletteField'))hide('paletteMenu',true);
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){hide('menu',true);hide('paletteMenu',true);document.body.classList.remove('expanded');}
});

$('help').onclick=()=>$('helpDialog').showModal();
for(const b of all('.close'))b.onclick=()=>b.closest('dialog').close();
$('quit').onclick=async()=>{
 await api('quit');document.body.replaceChildren();document.body.append(node('p','UMAP Studio 已退出，可以关闭此页面。'));
};

let levelRequest=0;
function countKeep(){
 const n=all('#levels input:checked').length;
 text('keepCount','已选 '+n+' / '+all('#levels input').length);
 $('applyFilter').disabled=!n;
}
async function filterOptions(){
 const value=$('filterField').value,id=++levelRequest;
 text('levels','正在读取…');countKeep();
 try{
  const levels=await api('levels',{field:value});
  if(levelRequest!==id)return;
  $('levels').replaceChildren();
  for(const item of levels){
   const label=node('label'),box=node('input');
   box.type='checkbox';box.value=item.value;box.checked=value!==o.filter||o.keep.includes(item.value);
   box.onchange=countKeep;
   label.append(box,document.createTextNode((item.label??item.value)||'(空字符串)'),node('span',fmt(item.count)));
   $('levels').append(label);
  }
  countKeep();
 }catch(e){text('levels',e.message);}
}
$('filterButton').onclick=()=>{
 $('filterField').value=o.filter||o.sample;
 if($('filterField').selectedIndex<0)$('filterField').selectedIndex=0;
 $('filterDialog').showModal();filterOptions();
};
$('filterField').onchange=filterOptions;
for(const id of ['selectAll','selectNone'])$(id).onclick=()=>{
 for(const el of all('#levels input'))el.checked=id==='selectAll';countKeep();
};
function filter(field,values){o.filter=field;o.keep=values;$('filterDialog').close();controls();schedule(0);}
$('applyFilter').onclick=()=>filter($('filterField').value,all('#levels input:checked').map(n=>n.value));
$('unfilter').onclick=()=>filter('',[]);
async function save(format){
 hide('menu',true);
 if(!plot||saving||loading)return;
 const base=(ds.kind==='DEMO'?'模拟_':'')+ds.name.replace(/\.(h5ad|rds)$/i,'');
 const suffix=usesGenes(o)?o.genes.slice(0,5).join('_')||'spots':o.group;
 const part=o.view==='spatial'?[o.section||'all_sections']:uViews.includes(o.view)?[o.embedding,o.xDim+'-'+o.yDim]:[];
 const filename=[base,o.view,...part,suffix].join('_').replace(/[\\/:*?"<>|]/g,'_').slice(0,150)+'.'+format;
 saving=true;canSave(false);$('save').replaceChildren(node('span',undefined,'spin'),'生成中…');
 try{
   const file=await api('export',{options:{...o,transparent:$('transparent').checked,dpi:+$('dpi').value},format},true);
   const url=URL.createObjectURL(file),link=node('a');link.href=url;link.download=filename;
   document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
   toast(format.toUpperCase()+' 已生成，请查看浏览器下载。',2200);
 }catch(e){toast(e.message,6000);}
 finally{saving=false;$('save').replaceChildren(icon('download'),'导出 PDF');canSave(!!plot&&!rendering);}
}
$('save').onclick=()=>save('pdf');$('summary').onclick=()=>save('csv');
for(const el of all('[data-fmt]'))el.onclick=()=>save(el.dataset.fmt);
canSave(false);

setInterval(()=>api('alive').catch(()=>{}),30000);
