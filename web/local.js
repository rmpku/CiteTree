// Hold a single connection per browser profile. When one tab closes another
// takes the lock. A browser crash also closes the socket without a final POST.
if (!offline) {
  let visit
  async function watchWorkspace(signal) {
    const response = await fetch('/tab', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:'{"watch":true}', cache:'no-store', signal
    })
    if (!response.ok) throw Error('Workspace unavailable')
    const reader = response.body.getReader()
    while (!(await reader.read()).done) { /* Drain the local keepalive stream. */ }
  }
  async function joinWorkspace() {
    if (visit) return
    visit = new AbortController()
    const {signal} = visit
    while (!signal.aborted) {
      try {
        if (navigator.locks) {
          await navigator.locks.request('citetree-workspace', {signal}, ()=>watchWorkspace(signal))
        } else await watchWorkspace(signal)
      } catch {
        if (signal.aborted) return
      }
      if (!signal.aborted) await new Promise(resolve=>setTimeout(resolve,1000))
    }
  }
  addEventListener('pagehide', () => {
    visit?.abort()
    visit = null
  })
  addEventListener('pageshow', joinWorkspace)
  joinWorkspace()
}

function renderTasks() {
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  document.title = t('任务与报告','Tasks & reports') + ' · CiteTree'
  $('#app').innerHTML = `${topBar('tasks')}<main><section class="wrap" id="tasks"><div class="row"><div class="title">${icon('file',25)}<h2>${t('任务与报告','Tasks & reports')}</h2></div><a href="#analysis" class="link">${t('新建分析','New analysis')}${icon('arrow',16)}</a></div>
 <div id="taskList" aria-live="polite">${offline?'<div class="panel blank">'+localHint()+' <a class="link" href="http://127.0.0.1:18763/#tasks">'+t('打开本地服务','Open server')+' →</a></div>':'<div class="panel blank">'+t('正在读取任务…','Loading tasks…')+'</div>'}</div></section></main>`
  window.scrollTo({top:0,behavior:'instant'})
  if (!offline) loadTasks()
}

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
  const badge = $('.brand .build-version')
  if (badge && catalog.version) badge.textContent = 'v'+catalog.version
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
// Construct the clipboard text from an explicit list of non-personal values.
function diagnostics(info) {
  const cli = info?.cli
  const version = v => /^\d+\.\d+\.\d+$/.test(v) ? v : 'unknown'
  const code = value => /^[a-zA-Z0-9_]{1,24}$/.test(value || '') ? value : 'unknown'
  return [
    'CiteTree '+version(info?.version),
    'OS '+code(info?.system)+' '+code(info?.arch),
    'CLI '+version(cli?.version)+' / '+code(cli?.state),
    'Source '+(info?.manual ? 'manual' : cli?.source==='desktop' ? 'desktop' : cli?.state==='missing' ? 'none' : 'auto'),
    'Login '+code(cli?.login),
    'Discovery '+code(cli?.reason || (cli?.state==='ready' ? 'ok' : cli?.state)),
    'Selection '+code(info?.selection || 'none')
  ].join('\n')
}

async function settings(first = false) {
  await modelsReady
  if (first && (dlg.open || !$('#home'))) return
  if (offline || !providers) return modal(t('模型设置','Model settings'), localHint())
  const title = first ? t('首次使用 · 运行环境检测','Welcome · System check') : t('模型设置','Model settings')
  modal(title, `<div class="setup">
    <div class="setup-card">
      <div><strong>${t('本地服务','Local server')}</strong><span data-ok="true" id="server-version">${t('已启动','Running')}</span></div>
      <div><strong>Codex CLI</strong><span id="cli-state"></span></div>
      <div><strong>${t('Codex 登录','Codex sign-in')}</strong><span id="login-state"></span></div>
      <div><strong>${t('兼容 API','Compatible API')}</strong><span id="api-state"></span></div>
    </div>
    <div class="setup-links"><a class="link" href="https://developers.openai.com/codex/cli/" target="_blank" rel="noopener noreferrer">${t('安装与登录指南','Installation and sign-in')} ↗</a>
    ${first ? `<button class="link" id="setup-lang">${t('English','中文')}</button>` : ''}
    <button class="link" id="rescan">${t('重新检测','Check again')}</button></div>
    <div class="setup-tools">
      <button class="link" id="choose-app" hidden>${t('选择 Codex 客户端…','Choose Codex app…')}</button>
      <button class="link" id="auto-app" hidden>${t('恢复自动检测','Use automatic detection')}</button>
      <button class="link" id="copy-check" title="${t('只复制版本、系统与检测状态','Only versions, system and check status')}"></button>
    </div>
    <textarea id="manual-copy" readonly hidden aria-label="${t('诊断结果','Diagnostics')}"></textarea>
    <p class="small" id="cli-tip" role="status"></p>
    <div class="model-choice"></div>
    <div id="api-form" hidden>
      <label>${t('接口完整地址','Chat Completions endpoint')}<input type="url" placeholder="https://…/v1/chat/completions" autocomplete="off"></label>
      <label>${t('模型 ID','Model ID')}<input type="text" autocomplete="off" spellcheck="false"></label>
      <label>API Key<input type="password" autocomplete="off" spellcheck="false"></label>
      <small>${t('请确认服务商和地址可信。仅支持 HTTPS 或本机地址。测试成功后供本次运行使用，退出本地服务即清除。','Use a trusted HTTPS or loopback endpoint. A successful test enables this API until the local server exits.')}</small>
    </div>
    <div class="setup-test"><button class="outline" id="probe">${t('测试连接','Test connection')}</button><strong role="status" id="connection"></strong></div>
    <p class="small">${t('点击测试会向所选模型发送一条固定请求，可能消耗额度。不会发送论文。仅生成引用清单无需模型。','Testing sends a fixed prompt to the selected model and may use credits. No papers are sent. Citation lists need no model.')}</p>
    <div class="setup-actions"><a class="link setup-releases" href="https://github.com/rmpku/CiteTree/releases/latest" target="_blank" rel="noopener noreferrer">${t('查看更新','Check releases')} ↗</a>${first ? button(t('稍后设置','Set up later'),'dlg.close()','link') : ''}
    <button class="primary" id="save-model">${first ? t('开始引用分析','Start analysis') : t('保存设置','Save settings')}</button></div>
  </div>`)
  const panel = dlg.querySelector('.setup')
  const el = selector => panel.querySelector(selector)
  const box = el('.model-choice'), form = el('#api-form'), probe = el('#probe'), scan = el('#rescan')
  const save = el('#save-model'), connection = el('#connection')
  const inputs = [...form.querySelectorAll('input')]
  const wipe = () => inputs.forEach(input=>{input.value=''})
  dlg.addEventListener('close', wipe, {once:true})
  let cli, busy = false
  function show(node, text, ok) {
    node.textContent = text
    node.dataset.ok = ok == null ? '' : String(ok)
  }
  function update() {
    const api = el('.provider').value === 'API'
    form.hidden = !api || !!providers?.API
    box.classList.toggle('enter-api', !form.hidden)
    probe.disabled = busy || (!api && (!providers?.Codex || ['missing','incompatible'].includes(cli?.state) || cli?.login==='signed_out'))
    save.disabled = busy || !form.hidden
    show(connection,t('连接未测试','Connection not tested'))
  }
  function lock(value) {
    busy = value
    if (first) el('#setup-lang').disabled = value
    scan.disabled = save.disabled = probe.disabled = choose.disabled = reset.disabled = copy.disabled = value
    for (const field of panel.querySelectorAll('select,input')) {
      if (value) {
        field.dataset.locked = String(field.disabled)
        field.disabled = true
      } else field.disabled = field.dataset.locked === 'true'
    }
  }
  function fields(choice) {
    modelFields(box,'settings',choice)
    update()
  }
  fields(!providers.Codex && providers.API ? {model:'API'} : null)
  if(first) el('#setup-lang').onclick = () => {
    dlg.close()
    switchLanguage()
    settings(true)
  }
  box.onchange = update
  form.oninput = update
  const choose = el('#choose-app'), reset = el('#auto-app'), copy = el('#copy-check')
  const copyLabel = t('复制诊断结果','Copy diagnostics')
  let diagnosticText = ''
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(diagnosticText)
      copy.textContent = t('已复制','Copied')
      setTimeout(()=>{copy.textContent = copyLabel}, 1800)
    } catch {
      const area = el('#manual-copy')
      area.hidden = false
      area.value = diagnosticText
      area.select()
      copy.textContent = t('请手动复制','Copy selected text')
    }
  }
  choose.onclick = () => check('choose')
  reset.onclick = () => check('auto')
  scan.onclick = () => check()
  async function check(action) {
    const choice = modelSelection(box)
    lock(true)
    copy.textContent = copyLabel
    el('#manual-copy').hidden = true
    show(el('#cli-state'), action==='choose' ? t('请在系统窗口选择应用','Choose an app in the system dialog') : t('检测中…','Checking…'))
    show(connection,t('连接未测试','Connection not tested'))
    for(const id of ['#login-state','#api-state','#cli-tip']) show(el(id),'')
    const [info] = await Promise.all([post('check-runtime',{action}).catch(()=>null),loadModels()])
    if (!panel.isConnected || !dlg.open) return
    cli = info?.cli
    if (info) providers = info.providers
    choose.hidden = info?.system !== 'macOS'
    reset.hidden = !info?.manual
    el('#server-version').textContent = info?.version ? 'CiteTree v'+info.version : t('版本未知','Unknown version')
    const state = {
      ready:t('已检测','Detected'), missing:t('未找到','Not found'),
      incompatible:t('请更新版本','Update required'), timeout:t('检测超时','Timed out')
    }
    const login = {signed_in:t('已登录','Signed in'),signed_out:t('未登录','Signed out')}
    const source = {desktop:t('客户端内置','Bundled with app'), manual:t('手动选择','Selected app')}
    const reasons = {
      app_missing:t('未找到客户端。请选择 Codex.app 或 ChatGPT.app，或安装独立 CLI。','No app found. Choose Codex.app or ChatGPT.app, or install the standalone CLI.'),
      cli_missing:t('应用内未找到受支持的 CLI。请更新客户端，或安装独立 CLI。','No supported CLI found in this app. Update it or install a standalone CLI.'),
      access:t('无法读取或执行内置 CLI。请检查应用的安装位置和权限。','Cannot read or run the bundled CLI. Check the installation location and permissions.'),
      unverified:t('内置 CLI 未通过 OpenAI 签名校验，已阻止运行。请从官方渠道重新安装。','The bundled CLI failed OpenAI signature verification. Reinstall from the official source.'),
      signature_error:t('无法执行签名校验，请检查系统权限。','Could not verify the signature. Check system permissions.'),
      signature_timeout:t('签名校验超时，请重新检测。','Signature verification timed out. Check again.'),
      busy:t('请等待正在运行的任务或选择操作结束。','Wait for active tasks or the current selection to finish.'),
      picker_error:t('应用选择窗口未能完成操作，请重试。','The app picker did not complete. Try again.'),
      cancelled:t('已取消选择，保留原设置。','Selection cancelled. Current settings retained.'),
      selected:t('本次运行使用所选应用，退出本地服务后恢复自动检测。','Using this app until the local service exits.'),
      auto:t('已恢复自动检测。','Automatic detection restored.')
    }
    const reason = cli?.reason
    show(el('#cli-state'), [source[cli?.source], state[cli?.state] || t('检测失败','Check failed'),cli?.version].filter(Boolean).join(' · '),cli?.state==='ready')
    show(el('#login-state'), login[cli?.login] || t('未确认','Unknown'), login[cli?.login] ? cli.login==='signed_in' : null)
    show(el('#api-state'), providers?.API?t('已配置','Configured'):t('未配置','Not configured'),providers?.API || null)
    const tip = !info?.version ? t('无法确认本地服务版本。请退出旧版 CiteTree 后重新启动。','Could not verify the server version. Quit any older version and reopen CiteTree.')
      : reasons[reason] || (cli?.state !== 'ready'
        ? t('请安装或更新 Codex CLI，再重新检测。也可使用兼容 API。','Install or update Codex CLI and check again, or use a compatible API.')
        : cli.login !== 'signed_in' ? t('已找到 CLI，但未确认登录。请按指南登录 CLI 后重新检测。','The CLI was found. Sign in to the CLI and check again.') : '')
    const actionTip = reasons[info?.selection]
    el('#cli-tip').textContent = actionTip && !['selected','auto'].includes(info.selection)
      ? actionTip : [actionTip,tip].filter(Boolean).join(' ')
    diagnosticText = diagnostics(info)
    lock(false)
    fields(choice)
  }
  probe.onclick = async () => {
    const choice = modelSelection(box)
    const payload = {...choice, confirm:true}
    const adding = !form.hidden
    if (adding) {
      const [url,modelId,key] = inputs.map(input=>input.value.trim())
      if (!url || !modelId || !key) return show(connection,t('请填写全部 API 信息','Complete all API fields'),false)
      Object.assign(payload,{url,modelId,key,effort:''})
    }
    lock(true)
    show(connection,t('正在测试…','Testing…'))
    const result = await post('test-connection',payload).catch(()=>({status:'failed'}))
    if (adding && result.status==='ok') {
      wipe()
      await loadModels()
    }
    if (!panel.isConnected || !dlg.open) return
    lock(false)
    if (adding && result.status==='ok') fields({model:'API',modelId:payload.modelId,effort:''})
    else update()
    const message = {
      ok:t('连接成功','Connected'), busy:t('已有测试在进行','Another test is running'),
      timeout:t('测试超时，请稍后重试','Timed out. Try again later.'),
      auth:t('认证失败，请核对权限和密钥','Check your API key and permissions.'),
      invalid:t('请核对地址和模型设置','Check the endpoint and model settings.'),
      configured:t('配置已变更，请重新检测','Configuration changed. Check again.'),
      unexpected:t('模型返回格式不符','Unexpected model response')
    }
    show(connection,message[result.status] || t('测试失败，请核对网络、登录和模型权限','Check network, sign-in and model access.'),result.status==='ok')
  }
  save.onclick = ()=>{
    try { localStorage.citeTreeModelDefault = JSON.stringify(modelSelection(box)) } catch {}
    draftModel = null
    dlg.close()
    if(first) start()
    else if($('#reviewForm .model-choice')) modelFields($('#reviewForm .model-choice'),'submit')
  }
  if (first) {
    try { localStorage.citeTreeSetupSeen = '1' } catch {}
  }
  scan.onclick()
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
function showReport() {
  const job = report,
    ok = job.items.filter(i => !i.error),
    other = ok.filter(i => i.relation === 'external'),
    counts = [ok.length, other.filter(i => i.sentiment === 'positive').length, ok.filter(i => i.relation === 'self').length, new Set(other.flatMap(i=>i.institutions||[])).size]
  const choices = job.views || {}
  const selector=Object.keys(choices).length>1?`<label class="ct-switch">${t('切换报告','View report')}<select id="reportView">${Object.entries(choices).map(([v,label])=>`<option value="${esc(v)}" ${v===job.view?'selected':''}>${v==='author'?t('作者汇总','Author'):t('单篇 ','Paper ')+(+v+1)} · ${esc(label)}</option>`).join('')}</select></label>`:''
  const details = [
    job.authorsOnly?t("署名统计 · 未执行正文分析","Bylines · No text analysis"):job.streamed ? analysisCounts(job) + (job.incomplete?t(' · 检索不完整',' · Incomplete search'):'') : '',
    job.limit?t('自动检索仅覆盖成功获取的开放全文。','Automatic discovery covers retrieved open PDFs only.'):'',
    ...(job.notices||[]),
    [job.authors,job.authorsOnly?"":modelLabel(job)].filter(Boolean).join(' · '),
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
  const past=job.insights?.screenHistory||[]
  const screenPicker=past.length?`<label class="ct-switch">${t('署名筛查','Screening')}<select id="screenHistory"><option value="">${t('当前','Current')}</option>${past.map((v,i)=>`<option value="${esc(v)}" ${job.screenHistory===v?'selected':''}>${t('历史','Prior')} ${past.length-i} · ${esc(v.slice(0,8))}</option>`).join('')}</select></label>`:''
  const revision = job.appendix ? `<label class="ct-switch">${t('清单修订','Inventory revision')}<input id="reportRevision" aria-label="${t('清单修订','Inventory revision')}" type="number" min="1" value="${job.inventoryRev}" style="width:6em"></label><button class="link" id="latestReport">${t('查看最新版','Latest revision')}</button>` : ''
  modal(esc(title), `<div class="report-settings">${selector}${revision}${screenPicker}</div><div class="actions"><button class="outline" onclick="save('HTML')">HTML</button><button class="outline" onclick="save('PDF')">${t('打印 / 保存 PDF','Print / PDF')}</button>${job.insights?.authorCSV?`<button class="outline" onclick="download(new Blob(['\\ufeff'+report.insights.authorCSV],{type:'text/csv'}),'csv')">${t('署名明细 CSV','Author CSV')}</button>`:''}<button class="outline" onclick="save('Word')">Word</button><button class="link" onclick="$('#evidence').scrollIntoView()">${t('原文证据','Evidence')} ↓</button>${reviewLink(job)}</div><small id="exportMsg"></small>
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
  if(past.length)$('#screenHistory').onchange=e=>openJob(job.id,job.view,job.inventoryRev,null,e.target.value)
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
  const html = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(title) + '</title><style>@font-face{font-family:CiteTreeHan;src:local("FangSong"),local("仿宋"),local("STFangsong"),local("华文仿宋"),local("FangSong_GB2312"),local("仿宋_GB2312");unicode-range:U+3000-303F,U+3400-4DBF,U+4E00-9FFF,U+F900-FAFF,U+FF01-FF60,U+20000-2FA1F}body{max-width:980px;margin:4% auto;padding:16px;font:15px/1.7 CiteTreeHan, system-ui;color:#182849}h1{font-size:24px}.stats,.charts{display:flex;flex-wrap:wrap;gap:22px}.stat,article{flex:1;min-width:155px}svg:not(.cv-board svg),.avatar{display:none}.row,.person,.annual,.topic{display:flex;gap:8px}.annual{align-items:end}.annual i{display:block;background:#66bc99}.topic i{height:6px;margin:auto 0}.person small{display:block}.paper{padding:16px;border-top:1px solid #ddd;break-inside:avoid}img{max-width:100%}mark{background:#fff1ac}.report-inventory{break-before:page;margin-top:28px}.report-inventory p{border-top:1px solid #ddd;padding-top:10px;break-inside:avoid}.report-inventory small{color:#476159}*{overflow-wrap:anywhere}</style><h1>' + esc(title) + '</h1>' + out.innerHTML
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
