const $ = s => document.querySelector(s),
  dlg = $('dialog'),
  t = (a, b) => en ? b : a
const onlineDemo = document.documentElement.dataset.edition === 'demo'
const offline = onlineDemo || location.protocol === 'file:'
const languageKey = onlineDemo ? 'citetree.demo.lang' : 'lang'
function initialLanguage() {
  if (onlineDemo && new URLSearchParams(location.search).has('lang')) {
    return new URLSearchParams(location.search).get('lang') === 'en'
  }
  try { return localStorage.getItem(languageKey) === 'en' } catch { return false }
}
let en = initialLanguage(),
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
  if (onlineDemo) return demoFooter()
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
 <main><div id="home" class="hero"><div class="wrap"><article>${onlineDemo ? demoIntro() : `<div class="tag">${icon('spark',16)}${t('AI 辅助文献分析','AI-assisted literature review')}</div>
 <h1>${t('论文<b>引用分析</b>','Citation <b>Analysis</b>')}</h1><p>${t('通过 DOI、Google 学术主页或题名选择论文，追溯引用原文，了解同行如何评价你的研究。','Start with a DOI, title or Google Scholar profile. Trace citations to their source and see how peers discuss your work.')}</p>
 <div class="actions"><button class="primary" onclick="start()">${t('开始引用分析','Start analysis')}${icon('arrow')}</button><a href="#report" class="outline">${icon('file')}${t('查看示例报告','View sample')}</a></div>`}
</article>${cultivation()}</div></div>
 <section class="wrap" id="sample"><div class="row"><div class="title">${icon('chart',25)}<h2>${t('示例报告','Sample report')}</h2><span class="small">${t("虚拟数据","Fictional data")}</span></div><button class="link" onclick="location.hash='report'">${t('查看完整报告','Full report')}${icon('up',16)}</button></div>
 <div class="panel">${overview()}<footer class="row"><small>${note()}</small><button class="link" onclick="location.hash='report-evidence'">${t('查看原文证据','View excerpts')}${icon('arrow',16)}</button></footer></div></section>
 ${projectStrip()}
</main>`
  toggleCultivation($('.cult-toggle'),true)
}

function note() {
  return t('虚拟示例：论文、人物、机构、引文及统计数据均为虚构。', 'Fictional example. All papers, people, institutions, quotations and statistics are invented.')
}
function topBar(page='home') {
  const isReport = page === 'report'
  const current = isReport && !onlineDemo ? 'home' : page
  const links = [['home', t('首页','Home')],
    onlineDemo ? ['report',t('交互报告','Sample report')] : ['tasks', t('任务与报告','Tasks & reports')]]
  const action = isReport ? button(icon('download')+t('导出报告','Export'),'exportMenu()','primary')
    : onlineDemo ? demoDownload() : button(icon('settings')+t('模型设置','Models'),'settings()')
  return `<header class="sitebar ${isReport?'reporthead':''}"><div class="wrap row">
    <a class="brand" href="#home">${logo}CiteTree${offline ? '' : `<small class="build-version">${catalog.version?'v'+esc(catalog.version):''}</small>`}</a>
    <nav>${links.map(([id,name])=>`<a href="#${id}" ${id===current?'class="active" aria-current="page"':''}>${name}</a>`).join('')}
      <button onclick="help()">${t('使用指南','Guide')}</button></nav>
    <div class="tools"><button onclick="switchLanguage()">${icon('globe')}${t('English','中文')}</button>${action}</div>
  </div></header>`
}

function switchLanguage() {
  en = !en
  const lang = en ? 'en' : 'zh'
  try { localStorage.setItem(languageKey, lang) } catch {}
  if (onlineDemo) history.replaceState(null, '', '?lang=' + lang + location.hash)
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
function download(blob, ext) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  const label=report && $('#result') && dlg.open ? String(report.target).replace(/[\\/:*?"<>|]/g,' ').slice(0,55).trim() : ''
  a.download = (label?'CiteTree-'+label:'CiteTree') + '.' + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}

const button = (label, call, cls = 'outline') => `<button type="button" class="${cls}" onclick="${call}">${label}</button>`

// A press that starts inside the guide and ends outside should not dismiss it.
function onGuideBackdrop(event) {
  if (event.target !== dlg || !dlg.classList.contains('guide')) return false
  const {left, right, top, bottom} = dlg.getBoundingClientRect()
  return event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom
}
let guidePressOutside = false
dlg.addEventListener('pointerdown', event => { guidePressOutside = onGuideBackdrop(event) })
dlg.addEventListener('click', event => {
  if (guidePressOutside && onGuideBackdrop(event)) dlg.close()
  guidePressOutside = false
})

function showGuide(flow, action, intro = '') {
  const chart = flow.map(([symbol, title, hint], i) => `
    <li><span aria-hidden="true">${icon(symbol, 24)}</span>
      <div><strong>${title}</strong><small>${hint}</small></div>
      ${i < flow.length - 1 ? icon('arrow', 22) : ''}
    </li>`).join('')
  modal(t('使用指南', 'Guide'), `
    ${intro}<ol class="guide-flow">${chart}</ol>
    <div class="guide-start">${action}</div>`, true)
  dlg.classList.add('guide')
}

function focusPanel(hash) {
  const target = hash === '#sample' ? hash : '#home'
  $(target).scrollIntoView({behavior:'instant'})
}
