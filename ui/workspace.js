'use strict';
const documentsById=new Map();
let comparing=false, separateWindow=false, opening=false, initialDemo=null, docOrder=0;
const browserLabel=entry=>entry.info.kind==='DEMO'?'模拟数据':entry.info.kind;
function makeEntry(info){
 if(documentsById.has(info.uid))return documentsById.get(info.uid);
 const opt=freshOptions(info), field=info.fields.find(f=>f.name===opt.group);
 opt.continuous=!!field?.numeric&&field.n>40;
 opt.labels=!!field&&field.n<=20&&opt.group!==info.defaults.sample;
 const record={info,order:++docOrder,options:opt,sequence:0,camera:{z:1,x:0,y:0},key:null,data:null,url:null,
               error:'',pending:0,scroll:0,other:null,sorted:false};
 documentsById.set(info.uid,record);return record;
}
function storeFigure(record,data,key){
 const raw=data.image;
 if(!data.mime?.startsWith('image/svg+xml'))throw Error('请重新启动软件以使用矢量预览。');
 const bytes=Uint8Array.fromBase64?Uint8Array.fromBase64(raw):Uint8Array.from(atob(raw),ch=>ch.charCodeAt(0));
 const url=URL.createObjectURL(new Blob([bytes],{type:'image/svg+xml'}));
 delete data.image;
 if(record.url)URL.revokeObjectURL(record.url);
 Object.assign(record,{data,key,url,error:''});
}
function markError(record,message){
 if(!record)return;
 record.error=message;record.key=null;
}
function fileLabel(record){
 const repeated=[...documentsById.values()].filter(d=>d.info.name===record.info.name);
 return record.info.name+(repeated.length>1?'  ('+(repeated.indexOf(record)+1)+')':'');
}
function paintLegend(box,record,primary){
 const entries=record.data.legend;
 box.hidden=!entries.length;
 if(!entries.length){box.querySelector('.legendList').replaceChildren();return;}
 const list=box.querySelector('.legendList'),scroll=list.scrollTop;
 const sort=box.querySelector('button'),rows=[...entries];
 if(primary)record.sorted=asPct;
 box.querySelector('strong').textContent=record.options.group;
 sort.textContent=record.sorted?'原顺序':'占比 ↓';
 sort.title=record.sorted?'还原原始顺序':'按细胞占比从高到低排列';
 if(record.sorted)rows.sort((a,b)=>b.count-a.count);
 const fragment=document.createDocumentFragment();
 for(const item of rows){
   const row=node('div',undefined,'legendRow'), pct=100*item.count/record.data.n;
   const input=node('input');input.type='color';input.value=item.color;
   input.title='更改 '+(item.label??item.value)+' 的颜色';
   input.setAttribute('aria-label',input.title);
   input.onchange=()=>{
     record.options.colors={...record.options.colors,[item.value]:input.value};
     if(record===currentDocument()){hide('resetColors',false);schedule();}
     else requestOther(record);
   };
   const name=node('span',(item.label??item.value)||'(空字符串)','categoryName');
   const count=node('b',fmt(item.count),'categoryCount');
   const share=node('b',(pct<.1&&pct>0?'<0.1':pct.toFixed(1))+'%','categoryShare');
   const bar=node('div',undefined,'categoryBar'), ink=node('div');
   ink.style.background=item.color;ink.style.width=pct+'%';bar.append(ink);
   row.title=name.textContent+' · '+fmt(item.count)+(record.data.spatial?' 个空间点 · ':' 个细胞 · ')+pct.toFixed(2)+'%';
   row.append(input,name,count,share,bar);fragment.append(row);
 }
 list.replaceChildren(fragment);list.scrollTop=scroll;
}
function paneLabel(el,record,primary){
 const number=node('b',record.order.toString().padStart(2,'0'));
 const name=node('span',fileLabel(record),'docName');
 name.title=record.info.name;
 const edit=node('button',primary?'正在编辑':'编辑此图');
 edit.disabled=primary;
 if(!primary)edit.onclick=()=>activateDocument(record.info.uid);
 el.replaceChildren(number,name,edit);
}
function tool(glyph,title,fn){
 const b=node('button');b.title=title;b.setAttribute('aria-label',title);b.append(icon(glyph));b.onclick=fn;return b;
}
function makeOtherPane(record){
 const art=node('article',undefined,'secondary');
 art.dataset.uid=record.info.uid;
 const header=node('div',undefined,'docTitle'),tools=node('div',undefined,'tools');
 const heading=node('h1'),count=node('span',undefined,'tag'),area=node('div',undefined,'content');
 const surface=node('div',undefined,'viewport'), canvas=node('div',undefined,'canvas');
 const image=node('img',undefined,'graph');image.hidden=true;image.alt='矢量预览';
 canvas.append(image);surface.append(canvas);
 const lg=node('div',undefined,'legend'),line=node('div',undefined,'line');
 lg.hidden=true;
 const sort=node('button','占比 ↓');
 sort.onclick=()=>{record.sorted=!record.sorted;paintLegend(lg,record,false);};
 line.append(node('strong'),sort);lg.append(line,node('div',undefined,'legendList'));
 const busy=node('div',undefined,'busy');busy.append(node('span',undefined,'spin'),' 正在绘制…');
 const problem=node('div',undefined,'panelError');problem.hidden=true;
 const reset=node('button','100%','magnification');reset.title='还原大小';
 reset.onclick=()=>resetCamera(surface,record);
 tools.append(heading,count,node('div',undefined,'spacer'),
   tool('minus','缩小',()=>zoomAt(surface,record,record.camera.z/1.3)),
   reset,tool('plus','放大',()=>zoomAt(surface,record,record.camera.z*1.3)),
   tool('window','在独立窗口重新打开此数据',()=>popOut(record)));
 const foot=node('footer');area.append(surface,lg,problem,busy);
 art.append(header,tools,area,foot);
 bindViewport(surface,()=>record);
 header.onclick=e=>{if(!e.target.closest('button'))activateDocument(record.info.uid);};
 tools.onclick=e=>{if(!e.target.closest('button'))activateDocument(record.info.uid);};
 problem.onclick=()=>activateDocument(record.info.uid);
 record.other=art;
 return art;
}
function updateOtherPane(record){
 const art=record.other;if(!art||record===currentDocument())return;
 const data=record.data;
 paneLabel(art.querySelector('.docTitle'),record,false);
 const header=art.querySelector('h1');
 header.textContent=viewName(record.options);header.title=header.textContent;
 art.querySelector('.tag').textContent=data?fmt(data.n)+(data.spatial?' 个空间点':' 个细胞'):'';
 const img=art.querySelector('.graph'),problem=art.querySelector('.panelError');
 problem.textContent=record.error?record.error+'\n点击此处编辑设置。':'';
 problem.hidden=!record.error;
 art.querySelector('.busy').hidden=(!record.pending&&!!(record.error||data));
 img.hidden=!data||!!record.error;
 if(data){
   if(img.src!==record.url)img.src=record.url;
   paintLegend(art.querySelector('.legend'),record,false);
 }
 const opt=record.options;
 let msg=usesGenes(opt)?(record.info.sourceLabels?.[opt.source]??opt.source)+' · '+(opt.genes.join('、')||'采样位置'):opt.group;
 if(opt.split&&!['composition','spatial'].includes(opt.view))msg+=' · 分面 '+opt.split;
 if(opt.filter)msg+=' · 筛选 '+opt.filter;
 if(data?.notes?.length)msg+=' · '+data.notes.join(' ');
 const foot=art.querySelector('footer');foot.replaceChildren(icon('info'),node('span',msg));foot.title=msg;
 applyViewport(art.querySelector('.viewport'),record);
}
async function requestOther(record){
 if(record===currentDocument()){schedule(0);return;}
 const key=JSON.stringify(record.options);
 if(record.pending&&record.pendingKey===key)return;
 const seq=++record.sequence;
 record.error='';record.pending=seq;record.pendingKey=key;
 updateOtherPane(record);
 try{
  const data=await api('plot',{uid:record.info.uid,options:record.options});
  if(seq!==record.sequence||!documentsById.has(record.info.uid))return;
  storeFigure(record,data,key);
  if(currentDocument()===record)displayPlot(record);
 }catch(e){
   if(seq!==record.sequence)return;
   markError(record,e.message);
   if(currentDocument()===record)message(e.message);
 }finally{
   if(record.pending===seq)record.pending=0;
   updateOtherPane(record);
 }
}
function renderWorkspace(){
 const entry=currentDocument();
 if(!entry)return;
 const entries=[...documentsById.values()];
 if(entries.length<2)comparing=false;
 document.body.classList.toggle('comparing',comparing);
 const workspace=$('boards');
 hide('documents',entries.length===1&&entry.info.kind==='DEMO');
 hide('syncOptions',!comparing);hide('activeTitle',!comparing);
 $('compare').classList.toggle('selected',comparing);
 $('compare').replaceChildren(icon('compare'),comparing?'单图查看':'并排比较');
 $('compare').title=comparing?'仅查看当前图':entries.length<2?'打开另一个文件进行比较':'同时查看已打开的所有文件';
 const tabs=$('docTabs');tabs.replaceChildren();
 for(const doc of entries){
   const current=doc===entry;
   const tab=node('div',undefined,'documentTab'+(current?' selected':''));
   const open=node('button');open.append(node('b',String(doc.order).padStart(2,'0')),node('span',fileLabel(doc)));
   open.setAttribute('role','tab');open.setAttribute('aria-selected',current);
   open.title=doc.info.name+'  ·  '+browserLabel(doc)+'  ·  '+fmt(doc.info.n)+(doc.options.view==='spatial'?' 个空间点':' 个细胞');
   open.onclick=()=>activateDocument(doc.info.uid);
   const close=node('button','×','closeTab');
   close.title='关闭 '+fileLabel(doc);close.setAttribute('aria-label',close.title);
   close.onclick=()=>closeDocument(doc);
   tab.append(open,close);tabs.append(tab);
   if(current){
      doc.other?.remove();doc.other=null;
      $('figure').style.order=doc.order;
      $('figure').dataset.uid=doc.info.uid;
      if(comparing)paneLabel($('activeTitle'),doc,true);
   }else if(comparing){
      if(!doc.other)workspace.append(makeOtherPane(doc));
      doc.other.style.order=doc.order;
      if(doc.key!==JSON.stringify(doc.options)&&!doc.error)requestOther(doc);
      updateOtherPane(doc);
   }else{doc.other?.remove();doc.other=null;}
 }
 const selected=tabs.querySelector('.selected');
 if(selected){
  const t=selected.getBoundingClientRect(),r=tabs.getBoundingClientRect();
  if(t.left<r.left)tabs.scrollLeft+=t.left-r.left;
  if(t.right>r.right)tabs.scrollLeft+=t.right-r.right;
 }
 document.title=entry.info.name+' · UMAP Studio';
}
function activateDocument(uid,init=false){
 const record=documentsById.get(uid);if(!record)return;
 if(record===currentDocument()&&!init){
    renderWorkspace();$('figure').scrollIntoView({block:'nearest'});return;
 }
 const previous=currentDocument();
 if(previous){
   previous.options=o;previous.scroll=document.querySelector('aside').scrollTop;previous.sorted=asPct;
 }
 cancelHover();asPct=record.sorted;
 record.sequence++;record.pending=0;record.other?.remove();record.other=null;
 setDefaults(record.info,record.options);
 renderWorkspace();
 if(comparing)$('figure').scrollIntoView({block:'nearest'});
 api('activate',{uid}).catch(e=>toast(e.message));
}
function discard(record){
 record.sequence++;record.other?.remove();
 if(record.url)URL.revokeObjectURL(record.url);
 documentsById.delete(record.info.uid);
 docOrder=0;
 for(const live of documentsById.values())live.order=++docOrder;
}
async function closeDocument(record){
 if(record.closing)return;
 record.closing=true;
 try{
   const result=await api('close',{uid:record.info.uid});
   const wasCurrent=currentDocument()===record;
   discard(record);
   for(const info of result.datasets)makeEntry(info);
   if(wasCurrent)activateDocument(result.active,true);else renderWorkspace();
 }catch(e){record.closing=false;toast(e.message);}
}
async function popOut(entry){
 if(!entry||entry.launching)return;
 entry.launching=true;
 try{
  await api('new-window',{uid:entry.info.uid});
  toast('正在独立窗口中重新读取 '+fileLabel(entry));
 }catch(e){toast(e.message);}finally{entry.launching=false;}
}
$('popout').onclick=()=>popOut(currentDocument());
$('compare').onclick=()=>{
 if(documentsById.size<2){showOpen(false,true);return;}
 comparing=!comparing;renderWorkspace();$('figure').scrollIntoView({block:'nearest'});
};
$('syncOptions').onclick=async()=>{
 const selected=currentDocument();if(!selected||!comparing||!plot||finished!==revision)return toast('请等当前图绘制完成。');
 const opts=structuredClone(o);$('syncOptions').disabled=true;
 const messages=[];
 try{
   for(const doc of [...documentsById.values()]){
    if(doc===selected)continue;
    const next=structuredClone(doc.options);
    if(uViews.includes(opts.view)&&!next.embedding){messages.push(fileLabel(doc)+' 缺少坐标');continue;}
    if(opts.view==='spatial'&&!doc.info.sections.length){messages.push(fileLabel(doc)+' 缺少空间坐标');continue;}
    if(usesGenes(opts)){
     if(!next.source){messages.push(fileLabel(doc)+' 缺少表达层');continue;}
     const names=new Set(await api('genes',{source:next.source,uid:doc.info.uid}));
     const missing=opts.genes.filter(g=>!names.has(g));
     if(missing.length){messages.push(fileLabel(doc)+' 缺少 '+missing.slice(0,4).join('、')+'，已保留原图');continue;}
     next.genes=opts.genes;
    }
    if(next.continuous&&!uViews.includes(opts.view)&&opts.view!=='spatial'){next.group=doc.info.defaults.group;next.continuous=false;}
    if(opts.view==='spatial'){
      for(const key of ['spatialMode','spotScale','imageAlpha','showImage','hideZero','cropImage'])next[key]=opts[key];
    }
    for(const k of ['view','palette','size','alpha','axes','labels','legend','points','shared','percent','barLabels',...Object.keys(colorDefaults())]){
      next[k]=opts[k];
    }
    const metaPlot=opts.view==='cluster'||(opts.view==='spatial'&&!usesGenes(opts));
    if(metaPlot&&opts.continuous!==next.continuous){
      messages.push(fileLabel(doc)+' 着色字段类型不同，请分别设置');continue;
    }
    if(metaPlot&&!opts.continuous&&plot?.legend?.length){
      next.colors=Object.fromEntries(selected.data.legend.map(v=>[v.value,v.color]));
    }
    if(currentDocument()!==selected)break;
    doc.options=structuredClone(next);doc.camera={z:1,x:0,y:0};
    requestOther(doc);
   }
   toast(messages.length?messages.join('\n'):'已同步图形与配色。各文件保留自己的坐标和分组。',4100);
 }catch(e){toast(e.message);}finally{$('syncOptions').disabled=false;}
};
let addForComparison=false;
function changeTarget(newWindow){
 separateWindow=newWindow;
 $('inPlace').classList.toggle('active',!newWindow);$('inWindow').classList.toggle('active',newWindow);
 text('load',newWindow?'在新窗口打开':'打开文件');
}
function showOpen(newWindow=false,compare=false){
 addForComparison=compare;
 changeTarget(newWindow);text('loadError','');text('loadStatus','');
 $('path').value='';$('fileDialog').showModal();
}
$('open').onclick=$('addFile').onclick=()=>showOpen();
$('newWindow').onclick=()=>showOpen(true);
$('inPlace').onclick=()=>changeTarget(false);$('inWindow').onclick=()=>changeTarget(true);
function lockDialog(value){
 for(const b of all('#fileDialog button,#path'))b.disabled=value;
 loading=value;canSave(!!plot);
}
$('fileDialog').oncancel=e=>{if(loading)e.preventDefault();};
$('browse').onclick=async()=>{
 lockDialog(true);text('loadError','');
 try{
  const files=await api('choose');
  if(files.paths?.length){$('path').value=files.paths.join('\n');await loadFile(false);}
 }catch(e){text('loadError',e.message);}finally{lockDialog(false);}
};
async function loadFile(demo){
 const paths=demo?[null]:$('path').value.split(/\r?\n/).map(p=>p.trim()).filter(Boolean);
 if(!paths.length){text('loadError','请先选择本地文件。');return;}
 if(opening)return;
 opening=true;lockDialog(true);text('loadError','');text('load','读取中…');
 const added=[],issues=[],failed=[];
 try{
   for(const [i,path] of paths.entries()){
    const name=path?path.split(/[\\/]/).at(-1).replace(/["']/g,''):'模拟数据';
    text('loadStatus',(separateWindow?'正在启动':'正在读取')+' '+(i+1)+' / '+paths.length+'  ·  '+name);
    try{
     const info=await api(separateWindow?'new-window':'open',{demo,path});
     if(!separateWindow)added.push(makeEntry(info));
    }catch(e){issues.push(name+'  ·  '+e.message);failed.push(path);}
   }
   if(added.length){
    const oldDemo=documentsById.get(initialDemo);
    if(oldDemo&&!demo&&!addForComparison&&documentsById.size===added.length+1){
     await api('close',{uid:initialDemo});discard(oldDemo);
    }
    if(!documentsById.has(initialDemo))initialDemo=null;
    comparing=documentsById.size>1;
    activateDocument(added[0].info.uid,true);
   }
   if(!issues.length){
     $('fileDialog').close();
     toast(separateWindow?'正在启动独立窗口':comparing?'点击图形切换编辑对象，拖动可平移查看。':'已打开 '+added[0].info.name,2300);
   }else{
     text('loadError',issues.join('\n'));$('path').value=failed.filter(Boolean).join('\n');
     text('loadStatus',paths.length>issues.length?'其余文件已打开。请重试失败文件或关闭此对话框。':'');
   }
 }catch(e){text('loadError',e.message);}
 finally{opening=false;lockDialog(false);changeTarget(separateWindow);}
}
$('load').onclick=()=>loadFile(false);$('demo').onclick=()=>loadFile(true);
$('path').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();loadFile(false);}};
async function startWorkspace(){
 const state=await api('list');
 const previous=state.resume;
 for(const info of state.datasets){
   const entry=makeEntry(info);
   const saved=previous?.records?.[info.uid];
   if(saved)Object.assign(entry,saved);
 }
 if(state.datasets.length===1&&state.datasets[0].kind==='DEMO')initialDemo=state.active;
 comparing=previous?.comparing??(state.datasets.length>1);
 if(previous){$('dpi').value=previous.dpi;$('transparent').checked=previous.transparent;}
 activateDocument(previous?.uid&&documentsById.has(previous.uid)?previous.uid:state.active,true);
 $('language').disabled=false;
}
$('language').disabled=true;
$('language').onclick=async()=>{
 if(loading||saving||opening)return;
 const language=document.documentElement.lang.startsWith('zh')?'en':'zh';
 const records={};
 for(const [uid,doc] of documentsById){
  records[uid]={options:doc===currentDocument()?o:doc.options,camera:doc.camera,sorted:doc.sorted,
    scroll:doc===currentDocument()?document.querySelector('aside').scrollTop:doc.scroll};
 }
 $('language').disabled=true;
 try{
   await api('language',{language,workspace:{uid:ds.uid,comparing,records,dpi:$('dpi').value,transparent:$('transparent').checked}});
   location.reload();
 }catch(e){toast(e.message);$('language').disabled=false;}
};
startWorkspace().catch(e=>message(e.message));
