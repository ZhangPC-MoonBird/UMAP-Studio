// Loaded after app.js. The native shell persists the preference across loopback ports.
(() => {
  'use strict';
  const find = s => document.querySelector(s);
  const welcome = node('section');
  welcome.id = 'tourWelcome';
  welcome.hidden = true;
  welcome.setAttribute('aria-label', '初次使用');
  welcome.setAttribute('aria-live', 'polite');
  welcome.innerHTML = [
    '<div class="tour-heading"><img src="/icon.svg" alt="" width="34" height="34">',
    '<strong>第一次使用？</strong></div>',
    '<p>跟着这张模拟图，试着看分群、比较样本，再找到基因表达和图片导出。</p>',
    '<div class="tour-actions"><button id="tourSkip" class="text">跳过</button>',
    '<button id="tourStart" class="primary">开始引导</button></div>'
  ].join('');
  const tour = node('dialog');
  tour.id = 'tourDialog';
  tour.setAttribute('aria-labelledby', 'tourTitle');
  tour.setAttribute('aria-describedby', 'tourBody');
  tour.innerHTML = [
    '<div id="tourFocus" aria-hidden="true"></div>',
    '<section id="tourCard">',
      '<div class="tour-heading"><span id="tourGlyph"></span><strong id="tourMode"></strong>',
      '<span id="tourCount"></span><button id="tourExit" aria-label="退出引导">退出</button></div>',
      '<div id="tourTrack" aria-hidden="true"></div>',
      '<div aria-live="polite" aria-atomic="true" class="tour-copy">',
        '<h2 id="tourTitle"></h2><p id="tourBody"></p>',
      '</div>',
      '<div class="tour-actions"><button id="tourBack" class="text">上一步</button>',
      '<button id="tourNext" class="primary" autofocus>下一步</button></div>',
    '</section>'
  ].join('');
  document.body.append(welcome, tour);
  const replay = node('button', '新手引导', 'outline');
  replay.id = 'tourReplay';
  replay.prepend(icon('scatter'));
  find('#helpDialog .dialogActions').prepend(replay);
  const card = $('tourCard'), focus = $('tourFocus');
  const groupTab = '#tabs [data-view="cluster"]';
  const steps = [
    {
      target: '#open', icon: 'folder', title: '从已有的降维结果开始',
      body: '在「打开数据」里选择可信的 RDS 或 H5AD 文件。软件会沿用保存的坐标和注释。引导期间不会打开文件。'
    },
    {
      target: '#groupField', fallback: groupTab, icon: 'scatter', title: '按原始字段查看分群',
      body: '选择 celltype 或原始分群列。图例里能看颜色、群名和占比，点击色块即可改色。用鼠标滚轮缩放，拖动平移，双击画布复位。'
    },
    {
      target: '#embField', fallback: groupTab, icon: 'sliders', title: '自由选择投影坐标', preview: 'pca',
      body: '有 PCA 的文件可以自由选择两个主成分。比如横轴选 PC 2，纵轴选 PC 5。分群和基因表达共用这组坐标。'
    },
    {
      target: '#useSample', fallback: groupTab, icon: 'database', title: '换个颜色看样本',
      preview: 'sample',
      demo: '现在每种颜色代表一个样本，细胞的位置没变。点「按分群着色」就能切回去。',
      body: '在「分群与样本」里切换到样本着色。可从原始字段中选择 sample、orig.ident 或自己的样本列，先确认各列含义。'
    },
    {
      target: '#splitField', fallback: groupTab, icon: 'sliders', title: '把不同条件并排比较',
      preview: 'split',
      demo: '示例用 condition 分面。两幅图沿用同一套坐标和细胞类型配色，方便比较各组分布。只想保留某组时，用「筛选细胞」。',
      body: '在「分群与样本」里选分面字段，就能按条件或样本并排比较。要限定参与绘图的细胞，可以用「筛选细胞」。'
    },
    {
      target: '#geneField', fallback: '#tabs [data-view="feature"]', icon: 'gene', title: '一次查看多个基因',
      preview: 'feature',
      body: '在「基因表达」里先选表达矩阵，粘贴 Tnnt2、Col1a1 等基因名后按回车。每个基因各画一幅图，比较颜色前先看色阶。'
    },
    {
      target: '#colorTools', fallback: '#tabs [data-view="feature"]', icon: 'palette', title: '看清低表达区域',
      preview: 'faint',
      body: '试试「突出低表达」，或调整低、中、高三种颜色和中间色位置。可以手动指定色阶上下限，颜色变化不改变表达值。'
    },
    {
      target: '#spatialControls', fallback: '#spatialTab', icon: 'tissue', title: '单独查看每张切片',
      preview:'tissue',
      body: '空间表达按原有点位显示基因。合并对象可以逐张切换，或者用「全部切片」总览。转动单张切片后再切回，角度仍保留。'
    },
    {
      target: '#tabs [data-view="violin"]', icon: 'violin', title: '观察每一群的表达分布',
      preview: 'violin',
      body: '小提琴图越宽，表示该表达值附近的细胞越集中。白点标出中位数，黑线从第 25 百分位延伸到第 75 百分位。'
    },
    {
      target: '#tabs [data-view="composition"]', icon: 'bar', title: '比较样本的细胞组成',
      preview: 'composition',
      body: '横轴选样本，堆叠字段选细胞类型。占比按每个样本筛选后保留的细胞总数计算，也可以切换为细胞数量。'
    },
    {
      target: '#tabs [data-view="dot"]', icon: 'dot', title: '用气泡图比较多个基因',
      preview: 'dot',
      body: '颜色表示组内平均表达，气泡面积表示该层数值大于零的细胞比例。若矩阵已中心化，这个比例不能当作检出率。'
    },
    {
      target: '#compare', fallback: '#open', icon: 'compare', title: '多份数据并排查看',
      body: '多选 RDS 或 H5AD 可以并排看图。点击任一张图切换编辑和导出对象。若想分到另一块屏幕，用「新窗口」单独加载。'
    },
    {
      target: 'header .export', icon: 'download', title: '导出当前图形',
      body: '点击「导出 PDF」保存矢量图。旁边的箭头还提供 SVG、PNG、TIFF 和 CSV 汇总表。引导不会下载文件，可随时在「使用帮助」中重看。'
    }
  ];
  const track = steps.map(() => {
    const mark = node('span');
    $('tourTrack').append(mark);
    return mark;
  });
  let current = -1, target = null, session = null, pending = 0;
  let touched = false, remembered = false;
  const remember = async () => {
    if (remembered) return;
    try {
      await api('tour', {seen: true});
      remembered = true;
    } catch {
      toast('未能保存引导偏好，下次启动时可能再次提示。');
    }
  };
  function dismiss() {
    welcome.hidden = true;
    touched = true;
    remember();
  }

  // During a replay on real data, only point to controls. Never call /open or /export.
  // A temporary copy of the options drives live previews in the untouched demo.
  function preview(mode) {
    if (!session.live || session.uid !== ds?.uid || session.mode === mode) return;
    session.mode = mode;
    const original = session.original;
    o = mode ? {...original} : original;
    if (mode === 'sample') groupChange(ds.defaults.sample);
    else if (mode === 'split') o.split = 'condition';
    else if (mode === 'pca') Object.assign(o,{embedding:'pca',xDim:2,yDim:5});
    else if (mode === 'faint') Object.assign(o,{view:'feature',midpoint:.24,gamma:.55,scaleMode:'quantile',lowQ:0,highQ:98});
    else if (mode === 'tissue') Object.assign(o,{view:'spatial',spatialMode:'feature',section:'',genes:['Tnnt2']});
    else if (mode) o.view = mode;
    $('embedding').value=o.embedding;
    $('group').value = o.group;
    $('split').value = o.split;
    controls();
    schedule(0);
  }

  // Fit the card on a free side of the spotlight, even in a short or narrow window.
  function place() {
    if (!target || !tour.open) return;
    const w = tour.clientWidth, h = tour.clientHeight;
    const inset = 10, gap = 14, pad = 5;
    const r = target.getBoundingClientRect();
    const x = Math.max(3, r.left-pad), y = Math.max(3, r.top-pad);
    const right = Math.min(w-3, r.right+pad), bottom = Math.min(h-3, r.bottom+pad);
    Object.assign(focus.style, {
      left:x+'px', top:y+'px', width:(right-x)+'px', height:(bottom-y)+'px'
    });
    const width = Math.min(336, w-2*inset);
    const before = y-gap-inset, after = h-bottom-gap-inset;
    const leftRoom = x-gap-inset, rightRoom = w-right-gap-inset;
    const sideRoom = Math.max(leftRoom, rightRoom);
    // Beside a sidebar control, prefer the space above or below it when possible.
    const inPanel = !!target.closest('aside');
    const available = Math.max(before, after);
    const beside = sideRoom >= 256 && (available < 235 || (!inPanel && after < 215));
    const cardWidth = beside ? Math.min(width, sideRoom) : width;
    card.style.width = cardWidth+'px';
    card.style.maxHeight = Math.max(1, beside ? h-2*inset : available)+'px';
    const cardHeight = card.offsetHeight;
    const clamp = (v, limit) => Math.min(Math.max(inset, v), limit-inset);
    const cx = (x+right)/2, cy = (y+bottom)/2;
    let a, b;
    if (beside) {
      a = rightRoom >= leftRoom ? right+gap : x-gap-cardWidth;
      b = clamp(cy-cardHeight/2, h-cardHeight);
    } else {
      a = clamp(cx-cardWidth/2, w-cardWidth);
      b = after >= cardHeight || after >= before ? bottom+gap : y-gap-cardHeight;
    }
    card.style.left = a+'px';
    card.style.top = b+'px';
  }
  function reveal() {
    if (!target) return;
    target.scrollIntoView({block: innerHeight < 440 ? 'start' : 'nearest', inline:'nearest', behavior:'instant'});
    place();
  }
  function reposition() {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(reveal);
  }
  function show(index) {
    if (index < 0 || !session) return;
    if (index >= steps.length) return finish();
    current = index;
    const step = steps[index];
    preview(step.preview || '');
    target = find(step.target);
    if (!target?.getClientRects().length) target = find(step.fallback || '#open');
    $('tourGlyph').replaceChildren(icon(step.icon));
    text('tourMode', session.live ? '模拟演示' : '操作说明');
    text('tourCount', (index+1)+' / '+steps.length);
    text('tourTitle', step.title);
    text('tourBody', session.live && step.demo ? step.demo : step.body);
    text('tourNext', index === steps.length-1 ? '完成' : '下一步');
    $('tourBack').disabled = !index;
    track.forEach((mark,i) => mark.classList.toggle('done',i<=index));
    card.scrollTop = 0;
    if (!tour.open) tour.showModal();
    reveal();
    if (document.activeElement === $('tourBack') && !index) $('tourNext').focus({preventScroll:true});
  }
  function start() {
    if (session) return;
    welcome.hidden = true;
    touched = true;
    $('helpDialog').close();
    const live = ds?.kind === 'DEMO' && ds.dimensions?.pca>=5 && !!plot && finished === revision && geneReady &&
      o.view === 'cluster' && o.group === ds.defaults.group && o.source === ds.defaults.source &&
      !o.filter && !o.split && !o.title && zoom === 1 && !saving && !loading &&
      o.genes.join(',') === 'Tnnt2,Col1a1,Pecam1';
    session = {
      uid:ds?.uid, original:o, mode:'', live,
      scroll:[document.scrollingElement, find('aside'), $('tabs'), $('viewport'), $('legendList')]
        .map(el => [el,el.scrollLeft,el.scrollTop])
    };
    hide('hover', true);
    window.addEventListener('resize',reposition);
    show(0);
  }
  function finish() {
    if (!session) return;
    cancelAnimationFrame(pending);
    window.removeEventListener('resize',reposition);
    preview('');
    const state = session;
    session = target = null;
    current = -1;
    tour.close();
    for (const [el,x,y] of state.scroll) el.scrollTo(x,y);
    remember();
  }
  $('tourStart').onclick = start;
  $('tourSkip').onclick = dismiss;
  replay.onclick = start;
  $('tourBack').onclick = () => show(current-1);
  $('tourNext').onclick = () => show(current+1);
  $('tourExit').onclick = finish;
  tour.oncancel = e => { e.preventDefault(); finish(); };
  tour.onkeydown = e => {
    if (e.key === 'Escape' || e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault();
      e.stopPropagation();
      if (e.key === 'Escape') finish();
      else show(current + (e.key === 'ArrowLeft' ? -1 : 1));
    }
  };
  tour.addEventListener('wheel',e => { if (!card.contains(e.target)) e.preventDefault(); }, {passive:false});

  // A small invitation, never a modal on startup. A user already working is left alone.
  const events = new AbortController();
  function interacting(e) {
    if (welcome.contains(e.target) && e.key !== 'Escape') return;
    if (e.type === 'keydown' && e.key === 'Tab') return;
    touched = true;
    events.abort();
    if (!welcome.hidden) dismiss();
  }
  for (const type of ['pointerdown','keydown'])
    document.addEventListener(type, interacting, {capture:true, signal:events.signal});
  function invitation() {
    if (!touched && !remembered && ds?.kind === 'DEMO' && plot && finished === revision &&
        !$('graph').hidden && $('graph').naturalWidth && !find('dialog[open]')) {
      welcome.hidden = false;
    }
  }
  api('tour').then(state => {
    remembered = !!state.seen;
    if (remembered || touched) { events.abort(); return; }
    const graph = $('graph');
    if (graph.complete && graph.naturalWidth) invitation();
    else graph.addEventListener('load',invitation,{once:true,signal:events.signal});
  }).catch(() => events.abort());
})();
