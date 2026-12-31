const $ = s => document.querySelector(s),
  dlg = $('dialog'),
  t = (a, b) => en ? b : a
let en = localStorage.lang === 'en',
  draftModel = null,
  report = null
const esc = s => String(s ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
const paths = {
  search: 'M19 10a8 8 0 1 0-16 0 8 8 0 1 0 16 0M16 16l6 6',
  globe: 'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
  settings: 'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 0-4 0 2 2 0 1 0 4 0M17 17a2 2 0 1 0-4 0 2 2 0 1 0 4 0',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  up: 'M5 19 19 5M6 5h13v13',
  close: 'M5 5l14 14M19 5 5 19',
  spark: 'M10 3Q9 11 2 12q7 1 8 9 1-8 8-9-7-1-8-9ZM19 2v6m-3-3h6M19 17v4m-2-2h4',
  file: 'M14 2H5v20h15V8l-6-6v6h6M9 12h7m-7 4h5',
  report: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6v5a1 1 0 0 0 1 1h5M8.5 17.5V15m3.5 2.5v-6m3.5 6v-4',
  chart: 'M3 3v18h18M8 16v-5m5 5V5m5 11V8',
  people: 'M15 21v-2q0-5-6.5-5T2 19v2M12 7a3.5 3.5 0 1 0-7 0 3.5 3.5 0 1 0 7 0M16 4q6 3 0 7m1 4q5 0 5 6',
  school: 'M2 9l10-6 10 6H2M5 12v6m5-6v6m4-6v6m5-6v6M2 21h20',
  quote: 'M3 6h7v7q0 5-6 6l-1-3q4-1 4-4H3ZM14 6h7v7q0 5-6 6l-1-3q4-1 4-4h-4Z',
  award: 'M19 9a7 7 0 1 0-14 0 7 7 0 1 0 14 0M8 15l-1 7 5-3 5 3-1-7',
  download: 'M12 3v12m-5-5 5 5 5-5M3 15v6h18v-6'
}

function icon(k, n = 18) {
  return `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`
}
const logo = '<img width="41" height="41" src="tree.svg" alt="">'
const colors = ['#078368', '#639e32', '#368f9e', '#d59637']
const exampleTitle = 'Your Best Paper'

function stats(values) {
  const names = [t('他引候选论文', 'Citing papers'), t('正向评价', 'Positive mentions'), t('排除自引', 'Self-citations'), t('他引机构', 'Institutions')]
  return '<div class="stats">' + names.map((s, i) => `<div class="stat"><h4><span class="tile" style="--color:${colors[i]};--bg:${colors[i]}15">${icon(['file','quote','people','school'][i])}</span>${s}</h4><strong>${values[i]}</strong></div>`).join('') + '</div>'
}

function projectStrip() {
  const points = [
    ['spark', 'CiteTree Harness', t('检索施引论文，用本机 Codex 或模型 API 逐篇分析。', 'Find citing papers and analyze each with Codex CLI or a model API.')],
    ['school', t('学者与机构资料库','Researchers & institutions'), t('依据公开履历与机构别名核对署名和单位。','Match public profiles, affiliations and institution aliases.')],
    ['report', t('原文核验与报告','Evidence & reports'), t('复用本地全文，从分析图表回查原句与页码。','Reuse local papers and trace charts to quotes and pages.')]
  ]
  return `<section class="wrap project-strip" aria-label="${t('项目设计','How CiteTree works')}">${points.map(([symbol,title,detail])=>
    `<div>${icon(symbol,22)}<div><strong>${title}</strong><p>${detail}</p></div></div>`).join('')}</section>`
}

function render() {
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  document.title = 'CiteTree · ' + t('论文引用分析', 'Citation Analysis')
  $('#app').innerHTML = `${topBar()}
 <main><div id="home" class="hero"><div class="wrap"><article><div class="tag">${icon('spark',16)}${t('AI 辅助文献分析','AI-assisted literature review')}</div>
 <h1>${t('论文<b>引用分析</b>','Citation <b>Analysis</b>')}</h1><p>${t('通过 DOI、Google 学术主页或题名选择论文，追溯引用原文，了解同行如何评价你的研究。','Start with a DOI, title or Google Scholar profile. Trace citations to their source and see how peers discuss your work.')}</p>
 <div class="actions"><button class="primary" onclick="start()">${t('开始引用分析','Start analysis')}${icon('arrow')}</button><a href="#report" class="outline">${icon('file')}${t('查看示例报告','View sample')}</a></div>
</article>${cultivation()}</div></div>
 <section class="wrap" id="sample"><div class="row"><div class="title">${icon('chart',25)}<h2>${t('示例报告','Sample report')}</h2><span class="small">${t("虚拟数据","Fictional data")}</span></div><button class="link" onclick="showReport(true)">${t('查看完整报告','Full report')}${icon('up',16)}</button></div>
 <div class="panel">${overview()}<footer class="row"><small>${note()}</small><button class="link" onclick="showReport(true,true)">${t('查看原文证据','View excerpts')}${icon('arrow',16)}</button></footer></div></section>
 ${projectStrip()}
</main>`
  toggleCultivation($('.cult-toggle'),true)
}

function renderTasks() {
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  document.title = t('任务与报告','Tasks & reports') + ' · CiteTree'
  $('#app').innerHTML = `${topBar('tasks')}<main><section class="wrap" id="tasks"><div class="row"><div class="title">${icon('file',25)}<h2>${t('任务与报告','Tasks & reports')}</h2></div><a href="#analysis" class="link">${t('新建分析','New analysis')}${icon('arrow',16)}</a></div>
 <div id="taskList" aria-live="polite">${offline?'<div class="panel blank">'+localHint()+' <a class="link" href="http://127.0.0.1:18763/#tasks">'+t('打开本地服务','Open server')+' →</a></div>':'<div class="panel blank">'+t('正在读取任务…','Loading tasks…')+'</div>'}</div></section></main>`
  window.scrollTo({top:0,behavior:'instant'})
  if (!offline) loadTasks()
}

function note() {
  return t('虚拟示例：论文、人物、机构、引文及统计数据均为虚构。', 'Fictional example. All papers, people, institutions, quotations and statistics are invented.')
}
function topBar(page='home') {
  const isReport = page === 'report'
  const current = isReport ? 'home' : page
  const links = [['home', t('首页','Home')],
    ['tasks', t('任务与报告','Tasks & reports')]]
  const action = isReport ? button(icon('download')+t('导出报告','Export'),'exportMenu()','primary')
    : button(icon('settings')+t('模型设置','Models'),'settings()')
  return `<header class="sitebar ${isReport?'reporthead':''}"><div class="wrap row">
    <a class="brand" href="#home">${logo}CiteTree</a>
    <nav>${links.map(([id,name])=>`<a href="#${id}" ${id===current?'class="active" aria-current="page"':''}>${name}</a>`).join('')}
      <button onclick="help()">${t('使用指南','Guide')}</button></nav>
    <div class="tools"><button onclick="switchLanguage()">${icon('globe')}${t('English','中文')}</button>${action}</div>
  </div></header>`
}

function switchLanguage() {
  localStorage.lang = en ? 'zh' : 'en'
  en = !en
  if (!$('#home')) return route()
  render()
  focusPanel(location.hash)
}

function modal(title, html, wide = false) {
  dlg.className = wide ? 'wide' : ''
  dlg.innerHTML = `<div class="modal"><div class="row"><h2>${title}</h2><button aria-label="${t('关闭','Close')}" onclick="dlg.close()">${icon('close',23)}</button></div>${html}</div>`
  dlg.showModal();
  dlg.scrollTop = 0
}
const localHint = () => t('请双击 Windows 版 start_windows.bat 或 macOS 版 start_mac.command 启动本地服务。', 'Double-click start_windows.bat on Windows or start_mac.command on macOS to start the local server.')
const builtInModel = {model:'Codex',modelId:'gpt-6.3-astra',effort:'medium'}
let catalog = {Codex:[{id:builtInModel.modelId,efforts:[builtInModel.effort]}],API:[]}, providers = null
function defaultModel() {
  try {
    const saved = JSON.parse(localStorage.citeTreeModelDefault || 'null')
    if (['Codex','API'].includes(saved?.model)) return saved
  } catch {}
  return catalog.defaults || builtInModel
}
async function loadModels() {
  if (location.protocol === 'file:') return
  const [available, options] = await Promise.all(['/models','/model-options'].map(url=>fetch(url).then(r=>r.json()).catch(()=>null)))
  providers = available
  if (options) catalog = options
}
const modelsReady = loadModels()

function modelLabel(job) {
  const value = job.runtime
  const fallback = t('服务默认','Provider default')
  const missing = t('未报告','Unreported')
  const choice = [job.model, job.modelId||fallback, t('推理','Effort')+' '+(job.effort||fallback)].join(' · ')
  return value ? choice + '　'+t('最近返回','Last reported')+' '+(value.modelId||missing)+' / '+(value.effort||missing) : choice
}
function modelSelection(box) {
  return {model: box.querySelector('.provider').value, modelId: box.querySelector('.model-id').value, effort: box.querySelector('.effort').value}
}
function modelFields(box, mode='settings', job=null) {
  const initial = job || (mode==='submit' && draftModel) || defaultModel()
  const defaults = catalog.defaults || builtInModel
  if (!box?.isConnected) return
  const option = (id,label)=>new Option(label,id)
  box.innerHTML = `<div class="fields model-fields">
    <label>${t('调用方式','Provider')}<select class="provider"></select></label>
    <label>${t('分析模型','Model')}<select class="model-id"></select></label>
    <label>${t('推理强度','Reasoning effort')}<select class="effort"></select></label>
    </div><small class="model-help"></small>`
  const [provider,name,level] = box.querySelectorAll('select')
  const labels = {minimal:'最低',low:'低',medium:'中',high:'高',xhigh:'很高',max:'最高',ultra:'超高',persistent:'持续',none:'关闭'}
  for (const key of ['Codex','API']) provider.add(option(key,(key==='Codex'?'Codex CLI':t('兼容 API','Compatible API')) + (providers?.[key]?'':t(' · 未检测',' · Unavailable'))))
  provider.value = initial.model
  const persist = ()=>{if(mode==='submit') draftModel = modelSelection(box)}
  function levels(preferred) {
    const cli = provider.value==='Codex'
    const items = catalog[provider.value]||[]
    const efforts = items.find(m=>m.id===name.value)?.efforts || []
    level.replaceChildren(option('',t('服务默认','Provider default')))
    for(const v of efforts) level.add(option(v,!en&&labels[v]?labels[v]+' · '+v:v))
    level.value = preferred==='' || efforts.includes(preferred) ? preferred
      : cli && efforts.includes(defaults.effort) ? defaults.effort : ''
    level.disabled = !efforts.length
    box.querySelector('.model-help').textContent = !providers?.[provider.value]
      ? mode==='resume' ? t('未检测到该服务，请选择可用的调用方式。','Choose an available provider to resume.') : t('未检测到该服务，提交时仅生成清单。','Provider unavailable. Only the list will be generated.')
      : !items.length ? t('未读取到模型列表，将沿用服务默认值。','No models listed. Provider defaults apply.')
      : !efforts.length ? t('未配置可选推理强度，沿用服务默认值。','No reasoning levels configured. Provider default applies.')
      : mode==='resume' ? t('仅调整剩余论文的调用参数，保留已保存的结果。','Changes apply only to remaining papers. Saved results are kept.')
      : mode==='submit' ? t('此处修改只对本次分析生效。','Changes here apply to this analysis only.')
      : t('选择「服务默认」时，由服务决定推理强度。','Provider default lets the service choose the reasoning effort.')
  }
  function names() {
    const key = provider.value
    const items = catalog[key]||[]
    name.replaceChildren()
    if(!items.length) name.add(option('',t('服务默认','Provider default')))
    for(const m of items) name.add(option(m.id,m.id))
    const selected = key===initial.model && initial.modelId ? initial : defaults
    const match = key===selected.model && items.some(m=>m.id===selected.modelId)
    if(match) name.value = selected.modelId
    else if(key===defaults.model && items.some(m=>m.id===defaults.modelId)) name.value = defaults.modelId
    levels(match ? selected.effort : undefined)
  }
  names()
  provider.onchange = ()=>{names();persist()}
  name.onchange = ()=>{levels(level.value);persist()}
  level.onchange = persist
}
async function settings() {
  await modelsReady
  modal(t('模型设置','Model settings'), `<p class="small">${providers?t('这里保存新项目的默认设置。提交或继续分析时可以单独调整。','Save defaults for new projects. Override them when submitting or resuming a task.'):localHint()}</p>
    <div class="model-choice"></div>
    <p class="small">${t('Codex 使用本机登录。兼容 API 需设置 CITE_URL、CITE_KEY 和 CITE_MODEL。可用 CITE_MODELS 和 CITE_REASONING_EFFORTS 添加选项，以英文逗号分隔。','Codex uses the local sign-in. For an API set CITE_URL, CITE_KEY and CITE_MODEL. Add comma-separated CITE_MODELS and CITE_REASONING_EFFORTS for more choices.')}</p>
    <button class="primary" id="save-model">${t('保存设置','Save settings')}</button>`)
  const box = dlg.querySelector('.model-choice')
  modelFields(box)
  $('#save-model').onclick = ()=>{
    localStorage.citeTreeModelDefault = JSON.stringify(modelSelection(box))
    draftModel = null
    dlg.close()
    if($('#reviewForm .model-choice')) modelFields($('#reviewForm .model-choice'),'submit')
  }
}
const encode = file => new Promise((resolve, reject) => {
  let reader = new FileReader();
  reader.onload = () => resolve(reader.result.split(',')[1]);
  reader.onerror = reject;
  reader.readAsDataURL(file)
})
async function post(path, data) {
  const res = await fetch('/' + path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(data)
  })
  if (!res.ok) throw Error((await res.json()).error)
  return ['word','inventory-csv','analysis-csv'].includes(path) ? res.blob() : res.json()
}

function appendixMarkup(appendix) {
  if (!appendix) return ''
  return `<details class="report-inventory"><summary>${esc(appendix.title)}　${esc(appendix.summary)}</summary>
    ${appendix.entries.map(r=>`<p><b>${esc(r.title)}</b><br><small>${esc(r.detail)}</small></p>`).join('')}</details>`
}

function excerpt(i) {
  if (!i.quote && !i.displayQuote) return '<small>'+t('没有匹配到原句，请核对原文。','No exact excerpt matched. Check the source.')+'</small>'
  const [before,selected,after] = i.quoteParts || ['', i.quote, '']
  return `<blockquote class="ct-excerpt">${esc(before)}${selected?'<mark>'+esc(selected)+'</mark>':''}${esc(after)}</blockquote>`
}
function showReport(demo = false, scroll = false) {
  if(demo){location.hash=scroll?'report-evidence':'report';return}
  const job = report,
    ok = job.items.filter(i => !i.error),
    other = ok.filter(i => i.relation === 'external'),
    counts = [ok.length, other.filter(i => i.sentiment === 'positive').length, ok.filter(i => i.relation === 'self').length, new Set(other.flatMap(i=>i.institutions||[])).size]
  const choices = job.views || {}
  const selector=Object.keys(choices).length>1?`<label class="ct-switch">${t('切换报告','View report')}<select id="reportView">${Object.entries(choices).map(([v,label])=>`<option value="${esc(v)}" ${v===job.view?'selected':''}>${v==='author'?t('作者汇总','Author'):t('单篇 ','Paper ')+(+v+1)} · ${esc(label)}</option>`).join('')}</select></label>`:''
  const details = [
    job.streamed ? analysisCounts(job) + (job.incomplete?t(' · 检索不完整',' · Incomplete search'):'') : '',
    job.limit?t('自动检索仅覆盖成功获取的开放全文。','Automatic discovery covers retrieved open PDFs only.'):'',
    ...(job.notices||[]),
    [job.authors,modelLabel(job)].filter(Boolean).join(' · '),
    job.insights?'':t('他引关系 ', 'External links ') + other.length + ' · ' + t('待核验 ', 'Unverified ') + ok.filter(i => i.relation === 'unknown').length + ' · ' + t('处理失败 ', 'Failed ') + (job.items.length - ok.length)
  ].filter(Boolean).join('\n')
  const title = t('他引分析报告', 'Citation report') + ' · ' + job.target
  const labels = t({
    external: '他引',
    self: '自引',
    unknown: '待核验', excluded: '已排除',
    unrelated: '未找到引用',
    positive: '正向评价',
    neutral: '中性引用',
    critical: '批判性引用',
    unclear: '评价不明'
  }, {
    external: 'External',
    self: 'Self',
    unknown: 'Unverified', excluded: 'Excluded',
    unrelated: 'Unrelated',
    positive: 'Positive',
    neutral: 'Neutral',
    critical: 'Critical',
    unclear: 'Unclear'
  })
  const cards = job.items.map((i,n) => i.error ? `<div class="paper error" id="paper-${n+1}">${i.metaHtml||''}${esc(i.name)} · ${esc(i.error)}</div>` : `<div class="paper" id="paper-${n+1}"><h3>#${n+1}　${esc(i.title||i.name)}</h3>${i.metaHtml||''}<b>${labels[i.relation]} · ${labels[i.sentiment]}</b>
 <p class="small">${esc([i.authors,...(i.metaHtml?[]:i.institutions||[]),i.credentials,i.pdfSource,i.url?null:i.name,i.textSource || (i.page?'p. '+i.page:'')].filter(Boolean).join(' · '))}</p>
 ${i.url?.startsWith('https://')?`<p><a class="link" href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">${t('查看他引原文','Open citing article')} ↗</a></p>`:''}
 ${excerpt(i)}
 ${(i.extraExcerpts||[]).map(x=>`<div class="ct-additional"><b>${t('同篇另引','Additional citation')} · ${esc(labels[x.sentiment]||labels.unclear)} · ${esc(i.textSource || 'p. '+x.page)}</b>${excerpt(x)}<p>${esc(x.reason||'')}</p></div>`).join('')}
 ${i.image?'<img src="data:image/png;base64,'+i.image+'">':''}<p>${esc(String(i.reason||'').replaceAll('施引','他引'))}</p></div>`).join('')
  const revision = job.appendix ? `<label class="ct-switch">${t('清单修订','Inventory revision')}<input id="reportRevision" aria-label="${t('清单修订','Inventory revision')}" type="number" min="1" value="${job.inventoryRev}" style="width:6em"></label><button class="link" id="latestReport">${t('查看最新版','Latest revision')}</button>` : ''
  modal(esc(title), `<div class="report-settings">${selector}${revision}</div><div class="actions"><button class="outline" onclick="save('HTML')">HTML</button><button class="outline" onclick="save('PDF')">${t('打印 / 保存 PDF','Print / PDF')}</button><button class="outline" onclick="save('Word')">Word</button><button class="link" onclick="$('#evidence').scrollIntoView()">${t('原文证据','Evidence')} ↓</button>${reviewLink(job)}</div><small id="exportMsg"></small>
 <div id="result"><p id="reportDetails" class="small" style="white-space:pre-line">${esc(details)}</p>${job.insights?.html||`<div class="panel">${stats(counts)}</div>`}
 ${appendixMarkup(job.appendix)}
 <h3 id="evidence" style="margin-top:22px">${t('原文证据','Evidence')}</h3>${cards}</div>`, true)
  dlg.classList.add('report-dialog')
  // Keep the expandable inventory above the comparison and its source evidence.
  const comparison = dlg.querySelector('#result .cv-excerpts')
  if (comparison) $('#evidence').before(comparison)
  dlg.querySelector('h2').title = title
  if(selector) $('#reportView').onchange = e => openJob(job.id,e.target.value,job.appendix?job.inventoryRev:undefined)
  if(revision) {
    $('#reportRevision').onchange = e => {
      if (e.target.value && e.target.reportValidity()) openJob(job.id,job.view,+e.target.value)
    }
    $('#latestReport').onclick = () => openJob(job.id,job.view)
  }
  enableFilters(job)
  if (scroll) $('#evidence').scrollIntoView()
}
async function save(type) {
  const out = exportContent();
  if (!out) return
  const title = $('dialog h2').textContent
  if (type === 'Word') {
    if (location.protocol === 'file:') return $('#exportMsg').textContent = localHint()
    const rows = [{
      heading: title,
      body: $('#reportDetails').innerText + '\n' + [...document.querySelectorAll('#result .stat')].map(e => e.innerText.replaceAll('\n', ' ')).join(' · ')
    }]
    rows.push(...(report.insights?.word||[]))
    for (const el of out.querySelectorAll('.paper')) {
      const quoteParts = report.items[Number(el.id.slice(6))-1]?.quoteParts
      const body = [...el.children].filter(x=>!quoteParts || !x.classList.contains('ct-excerpt')).map(x=>{
        if (x.classList.contains('ct-additional')) return [...x.children].map(c=>c.textContent).join('\n')
        if (x.classList.contains('ct-meta')) return [...x.children].filter(c=>c.tagName!=='DETAILS').map(c=>c.textContent).join('\n')
        return x.querySelector('a')?.href || x.textContent
      }).join('\n')
      rows.push({body:el.classList.contains('error')?el.textContent:body, quoteParts,
                 image:el.querySelector('img')?.src.split(',')[1]})
    }
    if(report.appendix) {
      const {title,summary,entries} = report.appendix
      rows.push({heading:title,body:summary})
      for(const entry of entries) rows.push({body:entry.title+'\n'+entry.detail})
    }
    try {
      download(await post('word', {
        rows
      }), 'docx')
    } catch (e) {
      $('#exportMsg').textContent = e.message
    }
    return
  }
  const html = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(title) + '</title><style>body{max-width:980px;margin:4% auto;padding:16px;font:15px/1.7 system-ui;color:#182849}h1{font-size:24px}.stats,.charts{display:flex;flex-wrap:wrap;gap:22px}.stat,article{flex:1;min-width:155px}svg:not(.cv-board svg),.avatar{display:none}.row,.person,.annual,.topic{display:flex;gap:8px}.annual{align-items:end}.annual i{display:block;background:#66bc99}.topic i{height:6px;margin:auto 0}.person small{display:block}.paper{padding:16px;border-top:1px solid #ddd;break-inside:avoid}img{max-width:100%}mark{background:#fff1ac}.report-inventory{break-before:page;margin-top:28px}.report-inventory p{border-top:1px solid #ddd;padding-top:10px;break-inside:avoid}.report-inventory small{color:#476159}*{overflow-wrap:anywhere}</style><h1>' + esc(title) + '</h1>' + out.innerHTML
  if (type === 'HTML') return download(new Blob([html], {
    type: 'text/html'
  }), 'html')
  const w = window.open('', '_blank')
  if (!w) return $('#exportMsg').textContent = t('请允许打开打印窗口', 'Allow pop-ups to print')
  w.document.write(html);
  w.document.close();
  await Promise.all([...w.document.images].map(img => img.decode().catch(() => {})));
  w.print()
}

function download(blob, ext) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  const label=report && $('#result') && dlg.open ? String(report.target).replace(/[\\/:*?"<>|]/g,' ').slice(0,55).trim() : ''
  a.download = (label?'CiteTree-'+label:'CiteTree') + '.' + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}
