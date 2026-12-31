// Entry point for the static edition. No task, API, or local model modules.
const releaseURL = 'https://github.com/rmpku/CiteTree/releases/latest'
function demoDownload() {
  return `<a class="primary demo-download" href="${releaseURL}">${icon('download',16)}${t('下载完整版','Download')}</a>`
}

function demoNotice() {
  const setup = en ? '../en.html#start' : '../#start'
  return `<aside class="demo-notice noout">${t('在线体验版仅展示示例报告，无法分析你的论文。','The online demo only shows sample reports.')}<span>${t('如需完整分析，建议','To analyze your own papers, ')}<a href="${setup}">${t('下载本地版','download the desktop app')} →</a></span></aside>`
}

function demoIntro() {
  return `<div class="tag">${icon('spark',16)}${t('在线体验版 · 虚拟数据','Online demo · Fictional data')}</div>
    <h1>${t('论文<b>引用分析</b>', 'Citation <b>Analysis</b>')}</h1>
    ${demoNotice()}
    <div class="actions"><a class="primary" href="#report">${t('体验交互报告','Explore report')}${icon('arrow')}</a>
    <a class="outline" href="#report-evidence">${icon('quote')}${t('查看引文','See excerpts')}</a></div>`
}

function demoFooter() {
  return `<section class="wrap demo-footer"><div><h2>${t('分析自己的论文','Analyze your papers')}</h2>
    <p>${t('本地完整版支持论文检索、学者核验、跨项目全文复用和模型分析。','Use the local edition for paper searches, author checks, PDF reuse, and model analysis.')}</p>
    <a class="link" href="../${en?'en.html':''}#start">${t('安装与使用说明','Setup guide')} ↗</a></div>${demoDownload()}</section>`
}

function help() {
  const flow = [
    ['chart', t('浏览概览','Explore'), t('查看年度趋势和评价分布','Read trends and sentiment')],
    ['people', t('筛选引文','Filter'), t('点击学者卡片或研究主题','Choose a scholar or topic')],
    ['quote', t('核对上下文','Inspect'), t('点开高亮段落查看模拟原文','Open the simulated source')],
    ['download', t('导出示例','Export'), t('勾选证据，导出 HTML 或打印 PDF','Select evidence for HTML or PDF')]
  ]
  const intro = `<p>${t('体验版仅使用虚拟数据，不接收个人论文，不调用模型。真实检索和分析请使用本地完整版。','This demo uses only fictional data. It does not accept papers or call models. Use the local edition for real research.')}</p>`
  const action = $('#case')
    ? button(t('查看原文证据','See excerpts'), 'dlg.close();jumpEvidence()', 'primary')
    : button(t('打开交互报告','Open report'), "location.hash='report'", 'primary')
  showGuide(flow, action + ` <a class="link" href="../${en?'en.html':''}#start">${t('本地版使用说明','Local setup')} ↗</a>`, intro)
}

function route() {
  if (dlg.open) dlg.close()
  const hash = location.hash
  if (hash === '#report' || hash === '#report-evidence') return caseStudy(hash === '#report-evidence')
  if (!$('#home')) render()
  focusPanel(hash)
}
window.addEventListener('hashchange', route)
route()
