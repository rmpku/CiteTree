let step = 1,
  mode = 'paper',
  papers = [],
  hits = [],
  exclude = true,
  fullText = true, authorStats=true, authorOnline=true, fieldSearch=true,
  authorSummary = false, reportAuthor = null,
  discipline = '计算机', researchField = '计算机视觉',
  autoFetch = true,
  minYear = '',
  maxYear = '',
  timer, waiting = false
const steps = () => t(['选择论文', '确认并启动分析'], ['Find papers', 'Review and start'])
const selected = () => papers
function start() {
  dlg.close()
  location.hash = 'analysis'
}

function help() {
  const flow = [
    ['search', t('选择论文', 'Select papers'), t('DOI、学术主页或题名', 'DOI, Scholar profile or title')],
    ['file', t('确认范围', 'Check scope'), t('确认检索范围和分析模型', 'Check scope and model')],
    ['spark', t('启动分析', 'Run analysis'), t('报告内附完整他引清单', 'Report includes the inventory')],
    ['download', t('核验与导出', 'Review and export'), t('在「任务与报告」核对原文', 'Check sources in Tasks & reports')]
  ]
  showGuide(flow, button(t('新建分析', 'New analysis') + icon('arrow'), 'start()', 'primary'))
}

function route() {
  if (dlg.open) dlg.close()
  const hash = location.hash
  clearTimeout(timer)
  taskObserver?.disconnect()
  if (hash === '#tasks') return renderTasks()
  if (!['#report','#report-evidence','#analysis'].includes(hash)) {
    if (!$('#home')) {
      render()
      focusPanel(hash)
    }
    return
  }
  if (hash !== '#analysis') return caseStudy(hash === '#report-evidence')
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  document.title = t('新建分析','New analysis') + ' · CiteTree'
  $('#app').innerHTML = `${topBar('analysis')}<div class="desk"><main class="work">
    <h2>${t('新建分析','New analysis')}</h2>
    ${offline?'<p class="hint">'+localHint()+' <a class="link" href="http://127.0.0.1:18763/#analysis">'+t('打开本地服务','Open server')+' →</a></p>':''}
    <div id="stage"></div></main></div>`
  wizard()
  window.scrollTo({top:0,behavior:'instant'})
}

function wizard() {
  $('#stage').innerHTML = `<div class="steps panel">${steps().map((s,j)=>`<button class="${step===j+1?'current':''}" onclick="advance(${j+1})" ${step<j+1?'disabled':''}><b>0${j+1}</b><div>${s}<small>${t(['DOI、学术主页或题名','他引分析默认开启，报告包含清单'],['DOI, Scholar or title','Analyze by default, inventory included'])[j]}</small></div></button>`).join('')}</div>
 <div class="panel block" id="body"></div><p role="alert" class="error" id="warning"></p><div class="row controls">${step>1?button('← '+t('上一步','Back'),'advance(step-1)'):'<small id="total"></small>'}
 ${step<2?button(t('下一步','Next')+icon('arrow'),'advance(step+1)','primary'):button(t('启动分析','Start analysis')+icon('arrow'),'submitJob(this)','primary')}</div>`
  if (step === 1) discovery()
  else review()
}

function warn(msg) {
  if ($('#warning')) $('#warning').textContent = msg
}

let profileName = '',
  terms = {
    paper: '',
    scholar: ''
  }
const titleKey = p => p.scholarId || p.doi?.toLowerCase() || [p.title, p.year, p.authors].join('|').trim().toLowerCase().replace(/\s+/g, ' ')
const hasPaper = p => papers.some(x => titleKey(x) === titleKey(p))

function discovery() {
  const paperSearch = mode === 'paper'
  $('#body').innerHTML = `<div class="switcher">${['paper','scholar','manual'].map((key,j)=>button(icon(j===1?'school':'file')+t(['DOI 或题目','Google 学术主页','手动录入'],['DOI or title','Google Scholar','Manual entry'])[j], "switchMode('"+key+"')",mode===key?'chosen':'')).join('')}</div>
 <form id="lookup"><div class="fields">
 <label>${paperSearch?t('论文 DOI 或题目','Paper DOI or title'):t('个人 Google 学术主页地址','Personal Google Scholar URL')}
 <input required name="term" maxlength="1000" autocomplete="off" value="${esc(terms[mode])}" placeholder="${paperSearch?t('输入论文题目、DOI 或 doi.org 链接','Enter a paper title, DOI or doi.org link'):'https://scholar.google.com/citations?user=…'}"></label>
 <button type="submit" class="primary">${icon('search')}${paperSearch?t('检索论文','Find paper'):t('读取主页论文','Load papers')}</button>
 ${paperSearch?'':button(t('跳转主页','Open profile')+icon('up',16),'openProfile()')}
 </div>
 ${paperSearch?'':`<div class="small scholar-hint">${t('按被引次数降序排列，仅显示前 20 篇。','Only the 20 most cited papers are shown, highest count first.')}</div>`}
 </form>
 <div id="lookupNote" role="status" class="small"></div>
 <div id="hits"></div>`
  if (mode==='manual') {
    $('#lookup').innerHTML = `<div class="fields">
      <label>${t('代表作完整题名','Full title')}<input name="title" required maxlength="1000"></label>
      <label>${t('作者（可选）','Authors (optional)')}<input name="authors" maxlength="2000"></label>
      <label>${t('年份（可选）','Year (optional)')}<input name="year" type="number" min="1000" max="9999"></label>
      <button class="primary">${t('加入列表','Add paper')}</button></div>
      <div class="small scholar-hint">${t('自动检索时按题名匹配 OpenAlex。仅手动登记材料时无需联网查找代表作。','Automatic retrieval matches the title in OpenAlex. Manual registration needs no online lookup.')}</div>`
  }
  $('#lookup').onsubmit = lookup
  $('#lookup input').oninput = e => {
    terms[mode] = e.target.value
    warn('')
    $('#lookupNote').textContent = ''
    hits = []
    profileName = ''
    results()
  }
  $('#body').insertAdjacentHTML('afterend', `<div class="panel block listbox"><div class="row"><h3>${t('待分析论文','Analysis list')} <span id="number"></span></h3></div><div id="basket"></div></div>`)
  results()
  basket()
}

function switchMode(key) {
  if (mode === key) return
  mode = key;
  hits = [];
  profileName = '';
  wizard()
}

function citationCount(p) {
  const n = Number.isInteger(p.citations) ? p.citations.toLocaleString('en-US') : '—'
  const source = p.doi ? 'Crossref' : 'Google Scholar'
  return `<span class="citation-count" title="${source}">${t('被引 ' + n + ' 次', 'Cited by ' + n)}</span>`
}

function basket() {
  $('#basket').innerHTML = papers.map((p, i) => `<div class="entry"><strong>${esc(p.title)}</strong> ${citationCount(p)}<small>${esc([p.year,p.authors,p.venue,p.doi].filter(Boolean).join(' · '))}</small>${button(t('移除','Remove'),'togglePaper('+i+',false)','link')}</div>`).join('') ||
    `<div class="empty"><img src="tree.svg" alt="">${t('唯一匹配的论文会自动加入，多篇匹配时请勾选。','Unique matches are added automatically. Select from multiple matches.')}</div>`
  $('#number').textContent = papers.length
  $('#total').textContent = ''
  $('.controls .primary').disabled = !papers.length
}

function togglePaper(i, add) {
  const paper = add ? hits[i] : papers[i]
  if (!paper) return
  if (add) addPaper(paper)
  else {
    papers.splice(i, 1)
    if (!hits.length && mode === 'paper') $('#lookupNote').textContent = ''
  }
  basket()
  document.querySelectorAll('#hits input[type=checkbox]').forEach(c => c.checked = hasPaper(hits[c.dataset.index]))
}

function addPaper(paper) {
  if (hasPaper(paper)) return false
  papers.push({...paper, sources: []})
  return true
}

function results() {
  const list = $('#hits')
  if (!hits.length) {
    list.innerHTML = '';
    return
  }
  const source = mode === 'scholar' ? profileName || 'Google Scholar' : 'Crossref'
  list.innerHTML = `<div class="row resultTitle"><b>${esc(source)} · ${hits.length}</b>${mode==='scholar'?'<input type="search" id="filterPapers" placeholder="'+t('筛选已加载论文','Filter loaded papers')+'">':''}</div><div id="choices"></div>`

  function fill() {
    const q = ($('#filterPapers')?.value || '').trim().toLowerCase()
    $('#choices').innerHTML = hits.map((p, i) => {
      if (![p.title, p.authors, p.year].join(' ').toLowerCase().includes(q)) return ''
      return `<label class="choice">
        <input type="checkbox" data-index="${i}" ${hasPaper(p)?'checked':''}>
        <span>${esc(p.title)}<small>${esc([p.year,p.authors,p.venue,p.doi].filter(Boolean).join(' · '))}</small></span>
        ${citationCount(p)}
      </label>`
    }).join('') || t('没有匹配的论文', 'No matches')
  }
  fill()
  if ($('#filterPapers')) $('#filterPapers').oninput = fill
  $('#choices').onchange = e => {
    const i = +e.target.dataset.index
    togglePaper(e.target.checked ? i : papers.findIndex(x => titleKey(x) === titleKey(hits[i])), e.target.checked)
  }
}

function profileId() {
  const term = $('#lookup input').value.trim()
  let u
  try {
    u = new URL(term)
  } catch {}
  const id = u?.searchParams.get('user') || ''
  if (!u || !/^https?:$/.test(u.protocol) || !/^scholar\.google\.(com|com\.hk|co\.uk|de|fr|ca|com\.au|co\.jp|cn|es|it|co\.in)$/.test(u.hostname) || u.pathname !== '/citations' || !/^[-\w]{4,40}$/.test(id)) {
    $('#lookupNote').textContent = t('请粘贴包含 user 参数的 Google 学术个人主页链接。', 'Paste a Google Scholar profile link containing user=.')
    return
  }
  return id
}

function openProfile() {
  const id = profileId()
  if (id) window.open('https://scholar.google.com/citations?user=' + id, '_blank', 'noopener,noreferrer')
}

function lookup(e) {
  e.preventDefault()
  if (mode==='manual') {
    const p = Object.fromEntries(new FormData(e.target))
    p.title = p.title.trim()
    p.authors = p.authors.trim()
    if (!p.title) return warn(t('请输入题名','Enter a title'))
    if (!addPaper(p)) return warn(t('这篇代表作已在列表中','Already in the list'))
    warn('')
    e.target.reset()
    terms.manual=''
    basket()
    return
  }
  if (offline) return warn(localHint())
  const term = mode === 'paper' ? $('#lookup input').value.trim() : profileId()
  if (term) loadPapers(term)
  else if (mode === 'paper') warn(t('请输入论文 DOI 或题目。','Enter a DOI or paper title.'))
}

async function loadPapers(term, file = null) {
  const form = $('#lookup')
  const note = $('#lookupNote')
  const btn = form.querySelector('button[type=submit]')
  if (btn.disabled) return
  warn('')
  hits = []
  profileName = ''
  results()
  note.textContent = t('正在读取论文…', 'Loading papers…')
  btn.disabled = true
  const query = form.elements.term.value
  const current = () => form.isConnected && form.elements.term.value === query
  try {
    const data = await post('search', {
      term,
      mode,
      html: file ? await file.text() : undefined
    })
    if (!current()) return
    if (mode === 'paper' && data.autoAdd && data.rows.length === 1) {
      const added = addPaper(data.rows[0])
      basket()
      note.textContent = added
        ? t('已匹配并加入待分析列表。','Paper matched and added to your list.')
        : t('这篇论文已在待分析列表中。','This paper is already in your list.')
      return
    }
    hits = data.rows
    profileName = data.name || ''
    results()
    if (!hits.length) {
      note.textContent = data.kind === 'doi'
        ? t('未找到该 DOI，请检查编号或改用题目检索。','DOI not found. Check the identifier or try the title.')
        : t('未找到可选论文。', 'No papers found.')
    } else if (data.kind === 'title') {
      note.textContent = data.exact
        ? t('找到多篇同名论文，请核对作者、年份和发表渠道后勾选。','Several papers share this title. Check authors, year and venue before selecting.')
        : t('未找到完全一致的题目，请从相近结果中勾选，或输入更完整的题目。','No exact title match. Select a related result or enter a more complete title.')
    } else {
      note.textContent = t('勾选论文加入分析列表。', 'Select papers to add them to the list.')
    }
  } catch (error) {
    if (!current()) return
    if (mode === 'paper') {
      note.textContent = error.message === 'doi'
        ? t('请输入有效的 DOI、doi.org 链接或论文题目。','Enter a valid DOI, doi.org link or paper title.')
        : error.message === 'title'
          ? t('请输入有效的论文题目。','Enter a valid paper title.')
          : t('Crossref 检索失败，请检查网络后重试，或使用手动录入。','Crossref search failed. Check your connection and retry or use manual entry.')
      return
    }
    note.textContent = t('读取失败。可点击「跳转主页」，按被引次数排序后将主页保存为 HTML，再在此加载。', 'Could not load papers. Open the profile, sort by citation count, save it as HTML and load it here.')
    const upload = document.createElement('input')
    upload.type = 'file'
    upload.accept = '.html,.htm'
    upload.onchange = () => {
      if (upload.files[0]) loadPapers(term, upload.files[0])
    }
    note.append(upload)
  } finally {
    btn.disabled = false
  }
}

function sources(p) {
  return p.sources.filter(s => (!minYear && !maxYear) || (s.year && (!minYear || +s.year >= +minYear) && (!maxYear || +s.year <= +maxYear)))
}

function advance(n) {
  if (n === step || waiting) return
  warn('')
  if (n > 1 && !selected().length) return warn(t('请先选择论文', 'Select a paper first'))
  step = n
  wizard()
  window.scrollTo(0, 0)
}

let screeningGroups=new Map()
function screenOptions(online,fields){
  return `<label class="check"><input id="authorNet" type="checkbox" ${online?'checked':''}>${t('联网补查公开作者资料与名录','Query public author profiles and directories')}</label>
    <label class="check"><input id="fieldNet" type="checkbox" ${fields?'checked':''}>${t('按方向发现学者 · Wikidata 和 OpenAlex','Discover authors by field · Wikidata and OpenAlex')}</label>
    <small id="queryPreview"></small>`
}
function bindScreenOptions(save){
  const update=()=>{
    const online=$('#authorNet').checked
    $('#fieldNet').disabled=!online
    const fields=online && $('#fieldNet').checked
    if(save){authorOnline=online;fieldSearch=$('#fieldNet').checked}
    $('#queryPreview').textContent=!online?t('仅用本地资料匹配作者','Only local author records'):t('按作者 ID 查询 OpenAlex，按需核对公开名录。','Look up OpenAlex IDs and public directories. ')+(fields?t('方向检索可发送原词、别名及相关代表作题名。可用“原词=英文名!排除词”限定含义。拟查方向　','Field queries can include terms, aliases and relevant paper titles. Use term=alias!exclusion. Fields  ')+[$('#discipline').value,$('#researchField').value].filter(Boolean).join(' / '):'')
  }
  for(const id of ['authorNet','fieldNet','discipline','researchField'])$('#'+id).addEventListener('input',update)
  update()
}
function screenPanel(id){
  const {list,reports}=screeningGroups.get(id), job=reports[0]||{}
  modal(t('仅补查专家','Screen authors'),`<p>${t('使用清单修订','Inventory revision')} ${list.rev} · ${t('不下载论文或重新分析引文','No downloads or reanalysis')}</p>
   <label>${t('专业','Discipline')}<input id="discipline" maxlength="120" value="${esc(job.discipline||'')}"></label>
   <label>${t('方向 · 可用逗号分隔','Fields · comma separated')}<input id="researchField" maxlength="120" value="${esc(job.researchField||'')}"></label>
   ${list.auto?screenOptions(true,true):t('仅本地匹配','Local only')}<div class="actions"><button id="doScreen" class="primary">${t('开始筛查','Start screening')}</button></div>`)
  if(list.auto)bindScreenOptions(false)
  $('#doScreen').onclick=async e=>{
    e.target.disabled=true
    try{
      await post('screen-authors',{id,rev:list.rev,authorOnline:!!$('#authorNet')?.checked,fieldSearch:!!$('#fieldNet')?.checked,discipline:$('#discipline').value,researchField:$('#researchField').value})
      dlg.close();loadTasks()
    }catch(err){alert(err.message);e.target.disabled=false}
  }
}
async function screenSummary(id){
  try{
    const data=id?await post('screen-summary',{id}):null
    const labels={version:'程序版本',rules:'筛查规则',fieldRules:'方向规则',library:'共享库版本',mode:'执行模式',online:'联网补查',discovery:'方向检索',inventory:'清单修订',summary:'署名统计',authors:'作者数',credentials:'履历命中',high:'高影响力待核',works:'论文数',links:'关系数',quotes:'已核引文',pending:'待核',missingOrg:'缺机构',withEvidence:'有原文证据',indexOnly:'仅索引署名',coverage:'筛查范围',missingIds:'缺作者 ID 的署名',identityPending:'身份冲突',profiles:'匹配资料',identified:'候选作者',pendingProfiles:'资料待补',sourceInventory:'资料来源修订',unresolvedBylines:'身份待核署名',fieldConflicts:'方向身份冲突',unqueried:'未查词数',pendingWorks:'方向待确认成果',notAttempted:'未尝试获取',withoutText:'已尝试未取得',restricted:'其中访问受限',pdf:'已取得 PDF',webText:'已有网页正文',unknownText:'获取状态未知',analysisDone:'已有材料分析完成',analysisFailed:'已有材料分析失败',notAnalyzed:'已有材料未分析',batches:'查询批次',cache:'缓存命中',received:'新查成功',unattempted:'未尝试',missing:'缺失原因',partial:'未返回',limited:'限流',timeout:'超时',failed:'失败',directions:'方向',number:'序号',state:'状态',resolution:'解析',queries:'有效查询',overlap:'清单交集'}
    function describe(v){
      if(!v || typeof v!=='object')return v
      if(Array.isArray(v))return v.map(describe)
      return Object.fromEntries(Object.entries(v).map(([k,x])=>[labels[k]||k,describe(x)]))
    }
    const text=t('未执行作者筛查','Author screening not run')
    modal(t('筛查摘要预览','Preview diagnostics'),`<p>${t('仅本地预览，不自动上传。按项目去重，分组可重叠。','Local only. Unique project totals. Groups may overlap.')}</p><label class="check"><input type="checkbox" id="maskCounts">${t('隐藏分组计数','Hide group counts')}</label><textarea id="summaryText" style="height:320px" readonly></textarea><div class="actions"><button id="copyScreen" class="primary">${t('复制摘要','Copy summary')}</button></div>`)
    const area=$('#summaryText')
    function preview(){area.value=!data||data.mode==='not run'?text:JSON.stringify(en?data:describe(data),(k,v)=>$('#maskCounts').checked&&typeof v==='number'?'—':v,2)}
    preview();$('#maskCounts').onchange=preview
    $('#copyScreen').onclick=async e=>{area.select();try{await navigator.clipboard.writeText(area.value);e.target.textContent=t('已复制','Copied')}catch{area.focus();area.select()}}
  }catch(err){alert(err.message)}
}
function review() {
  $('#body').innerHTML = `<form id="reviewForm" onsubmit="return false">
  <h3>${t('确认分析', 'Review analysis')}</h3>
  ${selected().map(p=>`<div class="entry"><strong>${esc(p.title)}</strong> ${citationCount(p)}<small>${esc(p.authors)}</small></div>`).join('')}
  <div class="auto-work">
    <label class="check"><input type="checkbox" id="autoFetch" ${autoFetch?'checked':''}>${t('自动检索他引论文','Find citing papers automatically')}</label>
    <small>${autoFetch?t('逐页检索 OpenAlex，保留没有 PDF 的记录。','Retrieve all available OpenAlex pages, including records without PDFs.'):t('仅登记下方手动添加的材料。','Only register the sources added below.')}</small>
    <div class="fields">
      ${[t('起始年份','From year'),t('结束年份','To year')].map((s,i)=>`<label>${s}<input type="number" min="1000" max="9999" placeholder="${t('不限','Any')}" value="${[minYear,maxYear][i]}" oninput="${i?'maxYear':'minYear'}=this.value;totals()"></label>`).join('')}
    </div>
  </div>
  <div class="auto-work optional-analysis">
    <label>${t('分析范围','Analysis scope')}<select id="taskMode">
      <option value="list" ${!authorStats?'selected':''}>${t('仅生成清单','Inventory only')}</option>
      <option value="authors" ${authorStats&&!fullText?'selected':''}>${t('清单 + 作者统计','Inventory + authors')}</option>
      <option value="full" ${fullText?'selected':''}>${t('清单 + 作者统计 + 正文分析','Inventory + authors + full text')}</option>
    </select></label>
    <small>${fullText?t('下载可公开获取的全文并分析引文。未配置模型时仍生成署名统计。','Analyze available texts. Author screening continues without a model.'):t('不下载论文，不调用模型。','No paper downloads or model calls.')}</small>
    ${authorStats?`<div class="field-design">
      <strong>${t('分析方向','Research context')}</strong>
      <div class="fields">
        <label>${t('专业','Discipline')}<input id="discipline" maxlength="120" value="${esc(discipline)}"></label>
        <label>${t('研究领域','Research field')}<input id="researchField" maxlength="120" value="${esc(researchField)}"></label>
      </div>
      <small>${t('可修改或留空，多个方向用逗号分隔。用于匹配他引论文主题和综合解读，不限制检索范围。','Edit or clear these fields. Separate topics with commas. Used for topic matching and synthesis without limiting retrieval.')}</small>
      ${autoFetch?screenOptions(authorOnline,fieldSearch):t('仅在本地匹配作者。','Local author matching only.')}
    </div><div class="report-mode">
      <strong>${t('报告方式','Report format')}</strong>
      <small>${t('默认每篇论文独立出报告，含对应他引清单、统计和证据。','Each paper gets a separate report with its own inventory, statistics and evidence.')}</small>
      <label class="check"><input type="checkbox" id="authorSummary" ${authorSummary?'checked':''}>${t('另生成作者汇总报告','Also generate an author report')}</label>
      <div id="authorOptions" ${authorSummary?'':'hidden'}>
        <label>${t('汇总作者','Author')}<input id="reportAuthor" maxlength="120" value="${esc(reportAuthor??profileName??'')}" placeholder="${t('填写所选论文的共同作者姓名','Name of the author shared by all selected papers')}" ${authorSummary?'required':'disabled'}></label>
        <small>${t('只汇总本次所选论文。相同他引论文去重，分别保留对每篇代表作的评价。','Only selected papers are included. Shared sources count once, with separate assessments for each target.')}</small>
        <label class="check"><input type="checkbox" id="confirmAuthor" ${authorSummary?'required':'disabled'}>${t('我确认所选论文均为该作者的作品','I confirm the author contributed to all selected papers')}</label>
      </div>
    </div>${fullText?`<div class="model-choice"></div><label class="check"><input type="checkbox" ${exclude?'checked':''} onchange="exclude=this.checked">${t('默认隐藏自引证据','Hide self-citations by default')}</label>`:''}`:''}
  </div>
  <details class="manual-sources" ${!autoFetch||selected().some(p=>p.sources.length)?'open':''}>
  <summary>${t(autoFetch?'手动补充材料（可选）':'添加他引材料',autoFetch?'Add more sources (optional)':'Add citing papers')}</summary>
  <small>${t('设置年份范围后，未填写年份的补充材料会被排除。','A year filter excludes undated supplements.')}</small>
  ${selected().map((p,i)=>`<hr><h3>${i+1}. ${esc(p.title)}</h3>
  <label>${t('他引论文 · PDF 或 TXT，可多选','Citing papers · PDF or TXT')}<input type="file" multiple accept=".pdf,.txt" onchange="attach(${i},this.files);this.value=''"></label>
  <label>${t('或粘贴原文','Or paste an excerpt')}<textarea rows="2" placeholder="${t('作者、机构、引用段落和参考文献','Authors, affiliations, passage and references')}" oninput="paste(${i},this.value)">${esc(p.sources.find(s=>s.text)?.text)}</textarea></label><div id="sources${i}"></div><small id="count${i}"></small>`).join('')}
  </details>
  <small>${!fullText?t('材料只登记文件名、年份和内容指纹，供后续核对。清单不保存正文，不调用模型。','Only file names, years and fingerprints are registered. No text is retained and no model is called.'):t('可读材料的题名、作者、必要的作者标识和机构信息以及正文将发送给所选模型。匹配到至少两条他引原文时，每篇代表作还会调用一次模型做综合解读。耗时和费用随篇数增加。','Titles, authors, relevant identifiers and affiliations, and readable text go to the selected model. One extra synthesis call per target with two or more matched external excerpts. Costs grow with volume.')}</small>
  </form>`
  if (authorStats) {
    if(autoFetch) bindScreenOptions(true)
    $('#discipline').oninput = e => { discipline = e.target.value }
    $('#researchField').oninput = e => { researchField = e.target.value }
    $('#authorSummary').onchange = e => {
      authorSummary = e.target.checked
      $('#authorOptions').hidden = !authorSummary
      for(const input of $('#authorOptions').querySelectorAll('input')){
        input.disabled = !authorSummary
        input.required = authorSummary
      }
      $('#confirmAuthor').checked=false
    }
    $('#reportAuthor').oninput = e => {
      reportAuthor=e.target.value
      $('#confirmAuthor').checked=false
    }
    const box = $('#reviewForm .model-choice')
    if(fullText) modelsReady.then(()=>modelFields(box,'submit'))
  }
  $('#taskMode').onchange = e => { fullText=e.target.value==='full'; authorStats=e.target.value!=='list'; review() }
  $('#autoFetch').onchange = e => { autoFetch = e.target.checked; review() }
  $('.controls .primary').innerHTML = (fullText?t('启动他引分析','Start citation analysis'):authorStats?t('生成署名统计','Screen authors'):t('仅生成他引清单','Create inventory only')) + icon('arrow')
  selected().forEach((_, i) => sourceRows(i))
}

function attach(i, files) {
  warn('')
  for (let file of files) {
    if (!file.size || file.size > 25000000 || !/[.](pdf|txt)$/i.test(file.name)) {
      warn(t('仅支持 25 MB 以内非空 PDF 或 TXT', 'Use non-empty PDF or TXT up to 25 MB'));
      continue
    }
    const p = selected()[i]
    if (!p.sources.some(s => s.file?.name === file.name && s.file.size === file.size)) p.sources.push({
      file,
      year: ''
    })
  }
  sourceRows(i)
}

function paste(i, text) {
  let p = selected()[i],
    s = p.sources.find(x => x.text)
  if (s && text.trim()) {
    s.text = text;
    return
  }
  if (s) p.sources.splice(p.sources.indexOf(s), 1)
  else if (text.trim()) p.sources.push({
    text,
    year: ''
  })
  sourceRows(i)
}

function totals() {
  selected().forEach((p, i) => $('#count' + i).textContent = t('纳入分析 ', 'Included ') + sources(p).length + ' / ' + p.sources.length)
}

function sourceRows(i) {
  $('#sources' + i).innerHTML = selected()[i].sources.map((s, j) => `<div class="row source"><span>${esc(s.file?.name||t('粘贴文本','Pasted text'))}</span><input aria-label="Year" placeholder="${t('年份','Year')}" min="1000" max="9999" type="number" value="${s.year}" oninput="selected()[${i}].sources[${j}].year=this.value;totals()">${s.file?button(icon('close'),"selected()["+i+"].sources.splice("+j+",1);sourceRows("+i+")",'link'):''}</div>`).join('')
  totals()
}

async function submitJob(btn) {
  if (offline) return warn(localHint())
  if (waiting) return
  if (!$('#reviewForm').reportValidity()) return
  if (fullText && !$('#reviewForm .provider')) return warn(t('正在读取模型设置，请稍候。','Loading model choices. Please wait.'))
  if (minYear && maxYear && +minYear > +maxYear) return warn(t('请检查年份范围', 'Check years'))
  if (!autoFetch && selected().some(p => !sources(p).length)) return warn(t('请开启自动检索，或为每篇论文补充范围内的他引材料。', 'Enable automatic discovery or supply sources for each paper.'))
  waiting = btn.disabled = true
  try {
    const data = {
      ...(fullText?modelSelection($('#reviewForm .model-choice')):{}),
      en,
      fullText, authorStats,authorOnline,fieldSearch, exclude, auto: autoFetch, minYear, maxYear,
      ...(authorStats?{discipline:$('#discipline').value.trim(),researchField:$('#researchField').value.trim()}:{}),
      reportMode:authorStats && authorSummary?'author':'paper',
      reportAuthor:authorStats && authorSummary?$('#reportAuthor').value.trim():'',
      authorConfirmed:authorStats && authorSummary && $('#confirmAuthor').checked,
      papers: []
    }
    let size = 0
    for (const p of selected()) {
      const entries = []
      for (const s of sources(p)) {
        const file = s.file || new File([s.text], t('粘贴文本.txt', 'Excerpt.txt'))
        size += file.size
        if (size > 70000000) throw Error(t('单个任务请控制在 70 MB 内', 'Limit each task to 70 MB'))
        entries.push({
          name: file.name,
          year: s.year,
          data: await encode(file)
        })
      }
      data.papers.push({
        title: p.title, doi: p.doi, year: p.year,
        authors: p.authors,
        sources: entries
      })
    }
    const result = await post('submit', data)
    if (result.fullTextIssue) alert(result.fullTextIssue==='model'
      ?t('模型不可用，继续生成清单与署名统计。','Model unavailable. Inventory and author screening will continue.')
      :t('他引分析未能启动。他引清单仍会保存在项目中。','External citation analysis could not start. The inventory will still be saved locally.'))
    step = 1;
    autoFetch = true;
    fullText = authorStats = true;
    authorSummary = false; reportAuthor = null;
    discipline="计算机"; researchField="计算机视觉";
    draftModel = null;
    papers = [];
    hits = [];
    profileName = "";
    terms = {
      paper: '',
      scholar: ''
    };
    location.hash = 'tasks'
  } catch (e) {
    warn(e.message)
  } finally {
    waiting = btn.disabled = false
  }
}
function taskProgress(list,job,retrieving) {
  const manual = retrieving && !list.auto
  const label = retrieving ? (manual?t('材料登记','Materials'):t('检索进度','Search progress')) : t('分析进度','Analysis progress')
  const known = retrieving && list.scopes.every(s=>Number.isInteger(s.total) && !['mismatch','cycle'].includes(s.status))
  const done = retrieving ? (manual?list.count:list.scopes.reduce((n,s)=>n+s.count,0)) : job.done
  const total = retrieving ? (manual?done:known?list.scopes.reduce((n,s)=>n+s.total,0):null) : job.total
  const pending = retrieving ? !total && list.state!=='done' : !total && (job.incomplete || !['empty','done'].includes(job.state))
  const percent = pending ? '' : (total ? Math.min(100,Math.floor(1000*done/total)/10) : 100)+'%'
  const caption = retrieving ? (manual?t('已登记','Registered'):t('已检索','Found')) : t('已处理','Processed')
  const count = done.toLocaleString()+' / '+(pending?'—':(total||0).toLocaleString())
  return `<div class="task-progress">
    <div class="row"><strong>${label}</strong><span>${caption} ${count} <b>${percent}</b></span></div>
    <progress aria-label="${label}" ${pending?'':`value="${total?done:1}" max="${total||1}"`}></progress>
  </div>`
}

function metricRow(heading,metrics) {
  return `<div class="task-metrics"><strong>${heading}</strong>${metrics.map(([name,n])=>`<span>${name} <b>${n}</b></span>`).join('')}</div>`
}

function inventorySummary(j) {
  const values = [[t('候选','Candidates'),j.count],[t('他引','External'),j.external],[t('自引','Self'),j.self],[t('待核','Pending'),j.unknown]]
  if(j.excluded) values.push([t('已排除','Excluded'),j.excluded])
  return metricRow(t('他引清单','Inventory'),values) +
    (j.fullTextIssue?`<p class="small">${j.fullTextIssue==='model'?t('所选模型不可用，已跳过他引分析。','Model unavailable. Citation analysis skipped.'):t('他引分析未启动。','Analysis did not start.')}</p>`:'')+
    j.scopes.filter(s=>!['done','manual','pending','running'].includes(s.status)).map(s=>`<p class="small">${j.scopes.length>1?esc(s.paper.title)+' · ':''}${esc(scopeState(s))}</p>`).join('')
}

function reviewLink(job) {
  if (!job?.reading) return ''
  const {count,total} = job.reading
  const label = t('建议人工核查清单','Manual review')
  const detail = t(
    `建议人工核查 ${count} 篇，共 ${total} 篇未取得可读全文`,
    `${count} recommended for manual review out of ${total} papers without readable full text`
  )
  return `<a class="manual-review" href="/reading/${encodeURIComponent(job.id)}" target="_blank" rel="noopener"
    title="${esc(detail)}" aria-label="${label} · ${esc(detail)}">
    ${icon('file',16)}<span>${label}</span><b>${esc(String(count))}</b>
  </a>`
}

function analysisSummary(j) {
  if(j.authorsOnly)return '<small>'+t('仅署名统计 · 未运行正文分析','Authors only · No text analysis')+'</small>'
  const pdf = j.reused==null ? [[t('已获取 PDF','PDFs'),j.downloaded]] :
    [[t('新下载 PDF','New PDFs'),j.downloaded-j.reused],[t('复用 PDF','PDF reuses'),j.reused]]
  const processing = j.streamed ? [...pdf,[t('已分析','Analyzed'),j.analyzed],[t('全文不可用','Unavailable'),j.unavailable]] : []
  return metricRow(t('正文分析','Analysis'),[...processing,[t('分析失败','Failed'),j.failed],[t('已核他引证据','Confirmed external evidence'),j.external],[t('正向','Positive'),j.positive]])
}

let taskObserver
const chartViews = new Map()
const chartCache = new Map()

function taskBoard(job, list) {
  const view = chartViews.get(job.id)
  const options = (job.targets || []).map((p,i)=>[String(i), p.title])
  if(job.reportMode==='author') options.unshift(['author',t('作者汇总','Author')+' · '+job.reportAuthor])
  const selector = options.length > 1 ? `<label class="ct-switch">${t('报告范围','Report scope')}<select>${options.map(([key,name])=>`<option value="${key}" ${view===key?'selected':''}>${esc(name)}</option>`).join('')}</select></label>` : ''
  return `<div class="task-board" data-job="${esc(job.id)}" data-version="${list?.rev || job.inventoryRev || 0}-${job.done}-${job.positive}-${job.external}-${job.screenRevision||""}">${selector}<div class="task-charts"></div></div>`
}

async function fillBoard(box) {
  const {job:id,version} = box.dataset
  const view = box.querySelector('select')?.value
  const key = JSON.stringify([id,version,view,en])
  const out = box.querySelector('.task-charts')
  box.dataset.request = key
  try {
    if (!chartCache.has(key)) {
      out.innerHTML = `<small>${t('正在汇总分析结果…','Preparing charts…')}</small>`
      const data = await post('overview',{id,view,en})
      if (!box.isConnected || box.dataset.request !== key) return
      if(chartCache.size>=24) chartCache.delete(chartCache.keys().next().value)
      chartCache.set(key,data.html || '')
    }
    out.innerHTML = chartCache.get(key) || `<p class="small">${t('暂无有效他引证据，可在清单中核对。','No verified citations yet. Review the inventory.')}</p>`
  } catch {
    out.innerHTML=`<button type="button" class="link" data-retry>${t('图表加载失败，点击重试','Retry chart loading')}</button>`
  }
}

function observeBoards(stage) {
  taskObserver?.disconnect()
  taskObserver = new IntersectionObserver(entries=>{
    for(const entry of entries) if(entry.isIntersecting && entry.target.isConnected){
      taskObserver.unobserve(entry.target)
      fillBoard(entry.target)
    }
  }, {rootMargin:'500px'})
  for(const box of stage.querySelectorAll('.task-board')){
    taskObserver.observe(box)
    box.onchange = e=>{
      chartViews.set(box.dataset.job,e.target.value)
      fillBoard(box)
    }
    box.onclick=e=>{
      if(e.target.closest('[data-retry]')) return fillBoard(box)
      const panel=e.target.closest('[data-section]')
      if(panel) openJob(box.dataset.job,box.querySelector('select')?.value,undefined,panel.dataset.section)
    }
  }
}

async function loadTasks() {
  clearTimeout(timer)
  const stage = $('#taskList')
  if (!stage) return
  try {
    let tasks = await post('tasks', {})
    if (!stage.isConnected) return
    const active = j => ['running', 'queued','pausing'].includes(j.state)

    const state = t({
      empty: '未获取到全文',
      done: '已完成',
      running: '分析中',
      queued: '等待中',
      interrupted: '已中断'
    }, {
      empty: 'No full text',
      done: 'Finished',
      running: 'Running',
      queued: 'Queued',
      interrupted: 'Interrupted'
    })
    const phase = j => {
      if (j.streamed) {
        if(j.state==='stopped') return t('已停止','Stopped')
        if(j.state==='paused') return t('等待清单继续检索','Inventory paused')
        if(j.state==='empty' && j.incomplete) return t('检索未完成 · 请在清单中补查','Retrieval incomplete · Retry the inventory')
        if(j.state==='empty') return t('没有可分析的候选','No eligible candidates')
        if(j.state==='done' && j.incomplete) return t('已处理当前清单 · 检索不完整','Current list processed · Search incomplete')
        if(j.state==='done' && (j.failed || j.unavailable)) return t('处理完成 · 部分未分析','Finished · Some not analyzed')
        if(active(j) && j.phase==='search') return t('等待他引清单','Waiting for inventory')
      }
      if (j.state !== 'running' || !j.phase) return state[j.state]
      return ({
        search: t('检索他引论文', 'Finding citations'),
        fetch: t('检查本地副本与获取全文', 'Checking local copies and retrieving PDFs') + ' ' + (j.candidate||''),
        publicSearch: t('检索公开全文 · arXiv、GitHub 等','Searching for public copies · arXiv, GitHub and more') + ' ' + (j.candidate||''),
        experts: t('正在核对全部候选作者与公开履历','Checking candidate authors and credentials'),
        insights: t('正在统计学者与机构、综合解读引文','Analyzing authors, institutions and evidence'),
        reading: t('正在整理建议人工核查清单','Preparing suggestions for manual review'),
        analyze: t('模型分析中', 'Analyzing')
      })[j.phase] + (j.phase === 'search' ? ' ' + j.position : '')
    }
    const card = (list, analysis) => {
      const item = list || analysis
      const busy = [list,analysis].some(j=>j && active(j))
      const retrieving = list && (!analysis || active(list) || list.state==='paused')
      const status = retrieving ? inventoryState(list) : phase(analysis)
      const controls = []
      if(list?.folder && !busy && ['partial','done'].includes(list.state)){
        controls.push(button(t('仅补查专家','Screen authors'),`screenPanel('${list.id}')`,'link'))
        controls.push(button(t('复制筛查摘要','Screening summary'),`screenSummary('${analysis?.id||''}')`,'link'))
      }
      if(list) {
        const act = (name,action)=>button(name,`inventoryAction('${list.id}','${action}',this)`,'link')
        if(['queued','running'].includes(list.state)) controls.push(act(t('暂停检索','Pause search'),'pause'))
        if(['partial','paused'].includes(list.state)) controls.push(act(list.state==='partial'?t('补查','Retry search'):t('继续检索','Resume search'),'resume'))
        if(list.auto && !busy && list.state==='done') controls.push(act(t('重新检索','Rescan'),'rescan'))
        if(!item.folder && !busy && !analysis) controls.push(act(t('删除','Delete'),'delete'))
      }
      if(analysis) {
        const id = analysis.id
        if(analysis.authorsOnly && analysis.state==='done' && list?.auto && list.state==='done' && !busy) controls.push(button(t('补做正文分析','Analyze full text'),`resumeAnalysis('${id}',${list.rev})`,'link'))
        if(analysis.authorsOnly && ['stopped','interrupted'].includes(analysis.state)) controls.push(button(t('继续筛查','Resume screening'),`resumeScreen('${id}')`,'link'))
        if(analysis.folder && !analysis.authorsOnly && ['stopped' ,'interrupted'].includes(analysis.state)) controls.push(button(t('继续分析','Resume analysis'),`resumeAnalysis('${id}')`,'link'))
        if(analysis.streamed && active(analysis) && !retrieving) controls.push(button(t('停止分析','Stop analysis'),`stopAnalysis('${id}')`,'link'))
        if(!analysis.folder && !busy) controls.push(button(t('删除','Delete'),`removeJob('${id}')`,'small'))
        if(analysis.streamed && analysis.done) controls.push(button(t('处理明细 CSV','Processing CSV'),`analysisLog('${id}')`,'link'))
      }
      if(list) controls.push(button(t('查看清单','View inventory'),`openInventory('${list.id}')`,analysis?'link':'outline'))
      let reportButton = ''
      if(analysis && (analysis.done || ['done','empty'].includes(analysis.state))) {
        const disc = `<span class="report-disc">${icon('report',30)}<span>${t('查看完整报告','View full report')}</span></span>`
        reportButton = button(disc,`openJob('${analysis.id}')`,'open-report')
        if(!retrieving) controls.push(reviewLink(analysis))
      }
      const metadata = [new Date(item.created*1000).toLocaleString(en?'en':'zh-CN')]
      if(analysis?.targets?.length) {
        if(analysis.discipline || analysis.researchField) metadata.push([analysis.discipline,analysis.researchField].filter(Boolean).join(' / '))
        metadata.push(t('单篇报告 × ','Paper reports × ')+analysis.targets.length)
        if(analysis.reportMode==='author') metadata.push(t('作者汇总 · ','Author · ')+analysis.reportAuthor)
      }
      if(analysis && !analysis.authorsOnly) {
        const actual = analysis.runtime
        const same = actual && actual.modelId===analysis.modelId && actual.effort===analysis.effort
        metadata.push(modelLabel(same?{...analysis,runtime:null}:analysis))
      }
      const showBoard = !retrieving && analysis?.streamed && analysis.state==='done' && (analysis.analyzed || analysis.inventoryId)
      return `<section class="panel block project-group${reportButton ? ' has-report' : ''}">
        <div class="row task-heading"><h3>${esc(item.target)}</h3><span class="tag">${esc(status)}</span></div>
        <small>${esc(metadata.join(' · '))}</small>
        ${showBoard ? taskBoard(analysis,list) : ''}
        ${showBoard ? `<details class="task-audit"><summary>${t('检索与处理明细','Retrieval and processing')}　${analysis.done} / ${analysis.total} · ${t('全文不可用','Unavailable')} ${analysis.unavailable}</summary>` : ''}
        ${taskProgress(list,analysis,retrieving)}
        ${list?inventorySummary(list):''}
        ${analysis && !retrieving ? analysisSummary(analysis):''}
        ${showBoard ? '</details>' : ''}
        ${(analysis?.notices||[]).map(msg=>`<p class="small">${esc(msg)}</p>`).join('')}
        ${item.saveWarning?`<p class="error">${t('部分文件写入失败，请检查项目文件夹与磁盘空间。','Some files could not be saved. Check the project folder and available space.')}</p>`:''}
        <div class="row task-actions">
          <div class="tools" title="${esc(item.folder||'')}">${item.folder?
            button(icon('up',15)+t('打开项目文件夹','Open project folder'),`projectAction('${item.id}','open')`,'link')+
            (busy?'':button(t('归档项目','Archive project'),`projectAction('${item.id}','archive')`,'small')):''}</div>
          <div class="tools">${controls.join('')}</div>
          ${reportButton}
        </div>
      </section>`
    }
    const groups = new Map()
    for (const j of tasks) {
      const key = j.inventoryId || j.id
      if(!groups.has(key)) groups.set(key,{reports:[]})
      const group = groups.get(key)
      if(j.inventory) group.list = j
      else group.reports.push(j)
    }
    screeningGroups=groups
    stage.innerHTML = [...groups.values()].map(({list,reports})=>reports.length
      ? reports.map(job=>card(list,job)).join('') : card(list,null)
    ).join('') || `<div class="panel blank">${t('暂无记录','No records yet')}</div>`
    observeBoards(stage)
    if (tasks.some(active)) timer = setTimeout(loadTasks, 2400)
  } catch (e) {
    stage.textContent = e.message
  }
}
async function projectAction(id, action) {
  if (action==='archive' && !confirm(t('将整个项目移到「已归档项目」并从任务列表隐藏？文件将保留。','Move the entire folder to the archive and hide it from Tasks? Files will be kept.'))) return
  try {
    await post(action+'-project',{id})
    if (action==='archive') loadTasks()
  } catch(e) {alert(e.message)}
}
function analysisCounts(j) {
  const pdf = j.reused==null ? t('已获取 PDF ', 'Readable PDFs ') + j.downloaded :
    t('新下载 PDF ', 'New PDFs ') + (j.downloaded-j.reused) + t('　复用 PDF ', ' · PDF reuses ') + j.reused
  return pdf + t('　已分析 ', ' · Analyzed ') + j.analyzed +
    t('　全文不可用 ', ' · Unavailable ') + j.unavailable + t('　分析失败 ', ' · Analysis failed ') + j.failed +
    (j.appendix ? t('　清单修订 ', ' · Inventory revision ') + 'v' + j.inventoryRev : '')
}

async function resumeScreen(id){
  try{await post('resume-analysis',{id}); loadTasks()}catch(e){alert(e.message)}
}
async function resumeAnalysis(id,rev) {
  try {
    await modelsReady
    const job = (await post('tasks',{})).find(j=>j.id===id)
    if(!job || (!rev && !['stopped','interrupted'].includes(job.state))) return loadTasks()
    modal(rev?t('补做正文分析','Analyze full text'):t('继续分析','Resume analysis'),`<h3>${esc(job.target)}</h3>
      ${rev?t('将检索公开全文并向模型发送书目与正文，可能产生费用。清单未保存的手动原件无法恢复。','Public copies will be retrieved and sent with metadata to your model. Charges may apply. Unsaved manual files cannot be restored.'):''
      }<p class="small">${t('已处理','Processed')} ${job.done} / ${job.total} · ${t('仅继续未保存结果的记录。中断时的在途调用可能重复计费，未保存的手动原件需重新提供。','Resume unfinished items. Interrupted calls may incur duplicate charges. Unsaved manual originals need to be supplied again.')}</p>
      <div class="model-choice"></div>
      <p class="error" role="alert"></p>
      <button class="primary" id="resume-model">${t('继续分析','Resume analysis')}</button>`)
    const box = dlg.querySelector('.model-choice')
    modelFields(box,'resume',rev?null:job)
    const btn = $('#resume-model')
    btn.onclick = async ()=>{
      btn.disabled=true
      try {
        await post(rev?'start-text':'resume-analysis',{id,rev,...modelSelection(box)})
        if(box.isConnected) dlg.close()
        loadTasks()
      } catch(e) {
        if(box.isConnected) dlg.querySelector('.error').textContent=e.message
        btn.disabled=false
      }
    }
  } catch(e) {alert(e.message)}
}
async function stopAnalysis(id) {
  if (!confirm(t('停止后续下载和模型调用？当前请求可能仍会完成，已保存的结果将保留。','Stop future downloads and model calls? Current requests may finish. Saved results are kept.'))) return
  try {
    await post('stop-analysis',{id})
    loadTasks()
  } catch(e) {alert(e.message)}
}
async function analysisLog(id) {
  try {
    download(await post('analysis-csv',{id}), (en?'Analysis':'他引分析明细')+'-'+id.slice(0,8)+'.csv')
  } catch(e) {alert(e.message)}
}
async function removeJob(id) {
  if (!confirm(t('永久删除该任务及本地报告？', 'Permanently delete this task and report?'))) return
  try {
    await post('remove', {
      id
    });
    report = null
    $('#lastReport')?.remove()
    loadTasks()
  } catch (e) {
    alert(e.message)
  }
}
async function openJob(id, view=chartViews.get(id), rev, section,screen) {
  try {
    const result = await post('report', {id,en,view,rev,screen})
    if (!$('#taskList')) return
    report = result
    showReport()
    if(section) dlg.querySelector('#'+section)?.scrollIntoView({block:'start',behavior:'instant'})
  } catch (e) {
    alert(e.message)
  }
}

function enableFilters(job) {
  const cards = [...dlg.querySelectorAll('.paper')],
    selected = new Set()
  let subset = null
  const tabs = job.insights ? t(['全部证据','正向评价','图表概览','主题分析','机构合作','来源分析','知名学者','高校与研究机构','知名大厂','发表渠道与时间','引用分析'],['Evidence','Positive','Charts','Topics','Collaboration','Sources','Scholars','Institutes','Companies','Venues and dates','Analysis']) : t(['全部证据', '正向评价', '代表论文', '他引作者', '评价主题', '统计分析'], ['Evidence', 'Positive', 'Targets', 'Authors', 'Topics', 'Statistics'])
  $('#result').insertAdjacentHTML('beforebegin', `<div id="views" class="tabs">${tabs.map((x,i)=>`<button class="${i===0?'chosen':''}">${x}</button>`).join('')}</div><div id="summary"></div>`)
  const buttons = [...$('#views').children]
  buttons.forEach((b, index) => b.onclick = () => {
    buttons.forEach(x => x.classList.toggle('chosen', x === b))
    if(job.insights && index>=2){
      const section = $(['#ct-overview','#ct-topics','#ct-reach','#ct-dimensions','#ct-scholars','#ct-orgs','#ct-companies','#ct-publications','#ct-analysis'][index-2]) || $('#ct-analysis')
      section?.scrollIntoView()
      return
    }
    subset = null
    $('#chartFilter').hidden=true
    $('#sent').value = index === 1 ? 'positive' : ''
    $('#find').value = $('#target').value = $('#theme').value = ''
    const key = ['', '', 'target', 'authors', 'theme', 'relation'][index]
    const groups = new Map()
    const names = t({
      external: '他引',
      self: '自引',
      unknown: '待核验', excluded: '已排除',
      unrelated: '未找到引用'
    }, {
      external: 'External',
      self: 'Self',
      unknown: 'Unverified', excluded: 'Excluded',
      unrelated: 'Unrelated'
    })
    if (key)
      for (const r of job.items) {
        if (r.error) continue
        const v = key === 'target' ? r.target || job.target : r[key]
        if (v) groups.set(v, (groups.get(v) || 0) + 1)
      }
    $('#summary').innerHTML = index < 2 ? '' : groups.size ? [...groups].map(([name, n]) => `<div class="row entry"><span>${esc(key==='relation'?names[name]:name)}</span><b>× ${n}</b></div>`).join('') : '<p class="small">' + t('暂无数据', 'No data') + '</p>'
    filter()
    $('#evidence').scrollIntoView()
  })
  const options = (key, label) => '<select id="' + key + '"><option value="">' + label + '</option>' + [...new Set(job.items.map(i => i[key]).filter(Boolean))].map(v => '<option>' + esc(v) + '</option>').join('') + '</select>'
  $('#evidence').insertAdjacentHTML('afterend', `<div id="filters"><button type="button" hidden class="link" id="chartFilter"></button><div class="fields"><input id="find" type="search" placeholder="${t('作者、机构或关键词','Author, institution or keyword')}">
 <select id="sent"><option value="">${t('全部评价','All sentiments')}</option>${['positive','neutral','critical','unclear'].map((s,j)=>'<option value="'+s+'">'+t(['正向评价','中性引用','批判性引用','评价不明'],['Positive','Neutral','Critical','Unclear'])[j]+'</option>').join('')}</select>
 ${options('target',t('全部代表作','All targets'))}${options('theme',t('全部主题','All topics'))}</div>
 <div class="row"><label class="check"><input id="hideSelf" type="checkbox" ${job.exclude?'checked':''}>${t('隐藏自引','Hide self-citations')}</label><label class="check"><input type="checkbox" id="only">${t('仅看已选','Selected only')}</label><small id="shown"></small></div></div>`)

  function filter() {
    let n = 0
    cards.forEach((c, k) => {
      const i = job.items[k]
      c.hidden = !!((subset && !subset.has(k+1)) || ($('#only').checked && !selected.has(k)) || ($('#hideSelf').checked && i.relation === 'self') || ($('#sent').value && $('#sent').value !== i.sentiment && !(i.extraExcerpts||[]).some(x=>x.sentiment===$('#sent').value)) || ['theme', 'target'].some(key => $('#' + key).value && $('#' + key).value !== i[key]) || !c.textContent.toLowerCase().includes($('#find').value.trim().toLowerCase()))
      if (!c.hidden) n++
    })
    $('#shown').textContent = t('显示 ', 'Showing ') + n + ' / ' + cards.length + t(' · 已选 ', ' · Selected ') + selected.size
    $('#exportMsg').textContent = (selected.size ? t('导出全部已选条目（含被筛选隐藏的条目）', 'Export all checked items including hidden ones') : t('导出当前显示的有效证据', 'Export visible eligible evidence')) + (job.appendix?t('，报告附完整他引清单。','. The full inventory is included.'):t('，概览保留全量统计。', '. Overview includes all records.'))
  }
  cards.forEach((c, k) => {
    const i = job.items[k]
    if (i.eligible === false) c.dataset.preview = 'true'
    if (i.error || i.eligible === false) return
    c.insertAdjacentHTML('afterbegin', `<label class="check pick"><input type="checkbox">${t('选入材料','Select')}</label><small>${esc([i.target,i.theme,i.year].filter(Boolean).join(' · '))}</small>`)
    c.querySelector('input').onchange = e => {
      if (e.target.checked) selected.add(k);
      else selected.delete(k);
      filter()
    }
    if (i.quote) {
      const copy = document.createElement('button')
      copy.className = 'link';
      copy.textContent = t('复制引文与评述', 'Copy evidence')
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText([i.authors, i.title, i.textSource || 'p. ' + i.page, i.displayQuote || i.quote, i.reason,...(i.extraExcerpts||[]).flatMap(x=>[i.textSource||'p. '+x.page,x.quote,x.reason])].join('\n'));
          copy.textContent = t('已复制', 'Copied')
        } catch {
          copy.textContent = t('请手动复制', 'Copy manually')
        }
      }
      c.append(copy)
    }
    const image = c.querySelector('img')
    if (image) image.onclick = () => {
      const zoom = document.createElement('dialog');
      zoom.className = 'zoom';
      zoom.append(image.cloneNode());
      document.body.append(zoom);
      zoom.onclick = () => zoom.close();
      zoom.onclose = () => zoom.remove();
      zoom.showModal()
    }
  })
  const reset = $('#chartFilter')
  reset.onclick = () => {subset=null; reset.hidden=true; filter()}
  for(const entry of dlg.querySelectorAll('.cv-board [data-cites]')){
    entry.tabIndex=0
    entry.setAttribute('role','button')
    entry.setAttribute('aria-label',entry.dataset.caption+t(' · 查看原文',' · View evidence'))
    entry.title=entry.getAttribute('aria-label')
    entry.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();entry.click()}}
    entry.onclick=()=>{
      subset=new Set(entry.dataset.cites.split(' ').map(Number))
      for(const id of ['find','target','sent','theme']) $('#'+id).value=''
      $('#only').checked=false
      reset.hidden=false
      reset.textContent=entry.dataset.caption+' · '+t('清除图表筛选','Clear chart filter')+' ×'
      buttons.forEach((b,i)=>b.classList.toggle('chosen',i===0))
      filter()
      $('#evidence').scrollIntoView()
      reset.focus({preventScroll:true})
    }
  }
  const graph=dlg.querySelector('.cv-map')
  if(graph){
    graph.onpointerover=e=>{
      const key=e.target.closest('[data-node]')?.dataset.node
      for(const pair of graph.querySelectorAll('[data-pair]')) pair.style.opacity=!key||pair.dataset.pair.split(' ').includes(key)?1:.08
      for(const node of graph.querySelectorAll('[data-node]')) node.classList.toggle('cv-on',node.dataset.node===key)
    }
    graph.onpointerleave=()=>graph.onpointerover({target:graph})
    for(const node of graph.querySelectorAll('svg [data-node]')) node.onclick=()=>graph.querySelector('.cv-rank [data-node="'+node.dataset.node+'"]').click()
  }
  $('#result').onclick = e => {
    const link=e.target.closest('.ct-review a[href^="#paper-"]')
    if(!link) return
    e.preventDefault()
    const target=document.getElementById(link.hash.slice(1))
    if(!target) return
    if(target.hidden){
      $('#only').checked=false
      buttons[0].click()
    }
    target.scrollIntoView({block:'start'})
  }
  $('#filters').oninput = filter
  filter()
}

function exportContent() {
  const out = $('#result').cloneNode(true)
  out.querySelector('#filters').remove()
  for(const element of out.querySelectorAll('[data-cites]')){
    for(const attr of ['data-cites','data-caption','tabindex','role','title','aria-label'])element.removeAttribute(attr)
  }
  for(const path of out.querySelectorAll('[data-pair]'))path.style.opacity=1
  const picked = !!out.querySelector('.pick input:checked')
  for (const card of out.querySelectorAll('.paper')) {
    if (card.dataset.preview || (picked ? !card.querySelector('input:checked') : card.hidden)) card.remove()
    else {
      card.hidden = false;
      card.querySelectorAll('.pick,button').forEach(x => x.remove())
    }
  }
  for(const item of out.querySelectorAll('[data-excerpt]')){
    if(!out.querySelector('#paper-'+item.dataset.excerpt)) item.remove()
  }
  for(const el of out.querySelectorAll('.ct-byline details'))el.open=true
  for(const el of out.querySelectorAll('.ct-byline .byline-scroll')){el.style.maxHeight='none';el.style.overflow='visible'}
  for(const list of out.querySelectorAll('.cv-quotes')){
    if(!list.childElementCount) (list.closest('.cv-excerpts') || list.closest('figure')).remove()
  }
  for(const a of out.querySelectorAll('.ct-review a[href^="#paper-"]')){
    if(!out.querySelector(a.hash)) a.replaceWith(document.createTextNode(a.textContent+' ('+a.title+')'))
  }
  const inventory = out.querySelector('.report-inventory')
  if (inventory) {
    const appendix = document.createElement('section')
    appendix.className = inventory.className
    const heading = document.createElement('h3')
    heading.textContent = inventory.querySelector('summary').textContent
    appendix.append(heading, ...inventory.querySelectorAll('p'))
    inventory.remove()
    out.append(appendix)
  }
  if (!inventory && !out.querySelector('.paper')) {
    alert(t('没有可导出的条目', 'No items to export'));
    return
  }
  out.querySelector('#evidence').textContent = t('导出证据', 'Exported records') + ' · ' + out.querySelectorAll('.paper').length
  return out
}
window.addEventListener('hashchange', route)
route()

// Only the local homepage shows setup automatically. Reports and previews stay unobstructed.
if (!offline && $('#home') && !location.hash) {
  try { if (!localStorage.citeTreeSetupSeen) settings(true) } catch {}
}
