function inventoryState(j) {
  if (!j.auto) return t('仅手动材料', 'Manual only')
  return {
    queued: t('等待检索', 'Queued'), running: t('检索中', 'Retrieving'),
    pausing: t('正在暂停', 'Pausing'), paused: t('已暂停', 'Paused'),
    partial: t('检索不完整', 'Incomplete'), done: t('检索完成', 'Retrieval complete')
  }[j.state]
}

function scopeState(s) {
  const at = s.retryAt ? new Date(s.retryAt*1000).toLocaleTimeString(en?'en':'zh-CN') : ''
  const stage = s.key?t('获取引用列表','Citation retrieval'):t('匹配代表作','Paper matching')
  const message = {
    manual: t('检索不适用','Not applicable'), pending: t('等待检索','Pending'),
    running: t('尚未到末页','More pages pending'), done: t('已核对总数','Count verified'),
    ambiguous: t('无法唯一匹配，请用 DOI 重新提交','No unique match. Submit using a DOI.'),
    missing: t('未找到对应版本','No matching version'),
    depth: t('已达普通分页上限。配置 OPENALEX_API_KEY 并重启服务后点「补查」。','Page limit reached. Configure OPENALEX_API_KEY, restart and retry.'),
    quota: t('OpenAlex 暂时限制访问，请稍后补查','OpenAlex access limited. Retry later.'),
    retrying: t('OpenAlex 限流，'+at+' 自动重试','OpenAlex rate limit. Retrying at '+at),
    rate_limited: t('OpenAlex 限流，请'+(at&&s.retryAt*1000>Date.now()?at+' 后':'稍后')+'点击「补查」','OpenAlex rate limit. Retry '+(at?'after '+at:'later')+'.'),
    auth: t('OpenAlex 身份验证失败，请检查密钥','OpenAlex authentication failed. Check the API key.'),
    forbidden: t('OpenAlex 拒绝访问，请检查访问权限','OpenAlex denied access. Check access permissions.'),
    network: t('来源请求失败，可重试','Request failed. Retry available.'),
    mismatch: t('页数据或总数不一致，需重新核对','Page or count mismatch. Recheck required.'),
    cycle: t('来源返回重复游标','Repeated cursor')
  }[s.status]
  if (s.httpStatus || ['quota','network'].includes(s.status))
    return [stage,s.httpStatus?'HTTP '+s.httpStatus:'',message].filter(Boolean).join(' · ')
  return message
}

function scopeProgress(j) {
  if (!j.auto) return t('检索进度不适用', 'Retrieval not applicable')
  const known = j.scopes.every(s => Number.isInteger(s.total) && !['mismatch','cycle'].includes(s.status))
  const total = known ? j.scopes.reduce((n,s) => n + s.total, 0) : null
  const n = j.scopes.reduce((sum,s)=>sum+s.count,0)
  return `OpenAlex · ${t('已取','Retrieved')} ${n.toLocaleString()} / ${total?.toLocaleString() ?? t('未知','Unknown')}
    · ${j.scopes.filter(s=>s.status==='done').length} / ${j.scopes.length} ${t('项已核对','targets checked')}
    ${total || !known ? `<progress aria-label="OpenAlex" ${total ? `max="${total}" value="${n}"` : j.state==='running' ? '' : 'max="1" value="0"'}></progress>` : ''}`
}

function screeningSummary(j) {
  const counts = j.screening
  if (!counts || !Object.keys(counts).length) return ''
  const total = Object.values(counts).reduce((sum,n)=>sum+n,0)
  return `<small>${t('初判他引','Initially external')} ${total}　ORCID ${counts.orcids||0} · ${t('OpenAlex ID 与姓名','OpenAlex ID and names')} ${counts.openalex_names||0} · ${t('完整姓名','Full names')} ${counts.names||0}</small>`
}

async function inventoryAction(id, action, btn) {
  if (action==='delete' && !confirm(t('删除这份清单及其所有修订？','Delete this list and all revisions?'))) return
  if (action==='rescan' && !confirm(t('重新检索全部代表作？核对完成前保留当前清单。已开启正文分析的任务会重查缺失的公开全文，并分析新增材料。','Rescan all targets? The current list stays available until verified. Full-text analysis will retry missing downloads and process new material.'))) return
  btn.disabled = true
  try {
    await post('inventory-action', {id,action})
  } catch (e) {
    alert(e.message)
  } finally {
    loadTasks()
  }
}

const inventoryKinds = () => ({
  external:t('他引','External'), self:t('自引','Self'), unknown:t('待核实','Pending'), excluded:t('已排除','Excluded')
})
const inventoryFiles = () => ({
  link:t('有 PDF 链接','PDF linked'), none:t('无 PDF 链接','No PDF link'), manual:t('手动材料','Manual')
})

function inventoryRow(r, j) {
  const basis = {review_conflict:t('书目变更待复核','Metadata changed, review needed'), review:t('人工核验','Reviewed'),orcids:'ORCID',ids:'OpenAlex ID',
    names:t('完整姓名初判','Full names'),openalex_names:t('OpenAlex ID 与姓名','OpenAlex ID and names'),
    name_match:t('疑似同名或缩写','Possible namesake'),context_match:t('姓名与机构或合作者重合','Names and affiliations or coauthors overlap'),
    conflict:t('身份依据冲突','Conflicting evidence'),model:t('模型核对作者','Model author check'),incomplete:t('身份信息不足','Insufficient author IDs'),unverified:t('材料待核','Unverified material')}
  const title = r.pdf==='manual' ? esc(r.title) : `<a href="https://openalex.org/${encodeURIComponent(r.source)}" target="_blank" rel="noopener noreferrer">${esc(r.title)} ↗</a>`
  return `<article class="inv-record">
    <div><strong>${title}</strong><small>${esc([r.year,r.names,r.doi].filter(Boolean).join(' · '))}</small>
    ${j.scopes.length>1?`<small>→ ${esc(j.scopes[r.scope].paper.title)}</small>`:''}</div>
    <div><b>${inventoryKinds()[r.kind]}</b><small>${basis[r.basis]}</small></div>
    <div>${inventoryFiles()[r.pdf]}<small>${r.evidence==='verified'?t('人工已核','Human verified'):r.evidence==='matched'?t('原文已匹配','Quote matched'):t('正文未核','Text unverified')}</small>
    <button class="link inv-check" type="button">${t('核验','Review')}</button></div>
    ${r.note?`<small class="inv-note">${esc(r.note)} · ${new Date(r.checked*1000).toLocaleString()}</small>`:''}</article>`
}

async function openInventory(id) {
  modal(t('他引清单','Citation inventory'), '<div id="inventory"></div>', true)
  const root = $('#inventory')
  let request = {id, offset:0}, seq=0, debounce
  const options = (name, label, entries) => `<select name="${name}" aria-label="${label}"><option value="">${label}</option>${Object.entries(entries).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('')}</select>`
  async function show(refresh=false) {
    const n = ++seq
    if (refresh) {
      delete request.rev
      request.offset=0
    }
    try {
      const {job:j, matches, rows, latest} = await post('inventory',request)
      if (!root.isConnected || n!==seq) return
      if (!j.historyCount && request.history) {
        delete request.history
        return show()
      }
      if (!request.rev || !root.children.length) {
        request.rev = j.rev
        root.innerHTML = `<div class="row"><b>${inventoryState(j)} · v${j.rev} · ${!j.start&&!j.end?t('不限年份','All years'):(j.start||'…')+' – '+(j.end||'…')}</b>
          <div class="tools"><label>${t('修订','Revision')} <input id="revno" type="number" min="1" max="${latest}" value="${j.rev}"></label><button class="link" id="latest">${t('刷新到最新修订','Refresh to latest')}</button></div></div>
          <div class="inv-metrics">${[[t('候选记录','Candidates'),j.count],[t('他引','External'),j.external],[t('自引','Self'),j.self],[t('待核实','Pending'),j.unknown],[t('已排除','Excluded'),j.excluded||0],[t('有 PDF 链接','PDF linked'),j.links]].map(([k,v])=>`<div><small>${k}</small><strong>${v.toLocaleString()}</strong></div>`).join('')}</div>
          ${screeningSummary(j)}
          ${j.scopes.some(s=>(s.scan||1)>(s.published||1))?`<p class="small">${t('本轮重扫未完成，清单保留上次结果。','Rescan incomplete. Previous results remain available.')}</p>`:''}
          <details class="inv-scopes" ${j.state==='partial'?'open':''}><summary>${scopeProgress(j)}</summary>
          ${j.scopes.map(s=>`<div><strong>${esc(s.paper.title)}</strong><small>${s.matchedBy==='crossref'?'Crossref → ':''}${esc(s.resolvedDoi||'')} ${esc(s.key)} ${j.auto?`${t('轮次','Scan')} ${s.scan||1} · ${s.pages} ${t('页','pages')} · ${s.count} / ${s.total??'?'} · `:''}${scopeState(s)}</small></div>`).join('')}</details>
          <p class="small">${t('按代表作与他引论文的对应关系计数。先查 ORCID，再核对 OpenAlex ID 和姓名。标识缺失时参考完整姓名、机构与合作者。同名或证据不足时保留待核。模型判断须匹配正文后才回写，人工核验优先。','Counts are per target–source pair. Checks use ORCIDs, OpenAlex IDs, names, institutions and coauthors. Uncertain matches stay pending. Model updates require matching text. Manual reviews take precedence.')}</p>
          ${['running','pausing','queued'].includes(j.state)?`<small>${t('检索结束或暂停后，可在最新修订中逐条核验。','Review the latest revision after pausing or finishing retrieval.')}</small>`:''}
          <form id="invfilters">
          ${j.historyCount?`<select name="history" aria-label="${t('命中范围','Scan results')}"><option value="">${t('当前清单','Current inventory')}</option><option value="1">${t('本轮未再命中','No longer found')} · ${j.historyCount}</option></select>`:''}
          <input type="search" name="q" aria-label="${t('搜索清单','Search list')}" placeholder="${t('题名、作者、年份或 DOI','Title, author, year or DOI')}">
          ${options('scope',t('全部代表作','All targets'),j.scopes.map(s=>s.paper.title))}
          ${options('kind',t('全部分类','All classes'),inventoryKinds())}
          ${options('pdf',t('全部材料','All sources'),inventoryFiles())}
          </form>
          <div class="row"><small id="invcount" aria-live="polite"></small><button id="invcsv" class="primary">${icon('download',16)}${t('导出筛选结果 CSV','Export filtered CSV')}</button></div>
          <div id="invrows"></div><div class="row" id="invpages"></div>`
        const form = $('#invfilters')
        for (const field of form.elements) field.value=request[field.name]??''
        form.onsubmit = e=>e.preventDefault()
        form.oninput = () => {
          clearTimeout(debounce)
          seq++
          $('#invcsv').disabled=true
          Object.assign(request,Object.fromEntries(new FormData(form)),{offset:0})
          debounce=setTimeout(()=>show(),180)
        }
        $('#revno').onchange=e=>{
          if (!e.target.value || !e.target.reportValidity()) return
          clearTimeout(debounce)
          request.rev=+e.target.value
          request.offset=0
          root.replaceChildren()
          show()
        }
        $('#latest').onclick=()=>{clearTimeout(debounce);show(true)}
        $('#invcsv').onclick=async e=>{
          const btn=e.currentTarget
          btn.disabled=true
          try {
            download(await post('inventory-csv',request),`v${j.rev}.csv`)
          } catch(err) { alert(err.message) }
          finally {btn.disabled=false}
        }
      }
      $('#invcsv').disabled=false
      $('#invcount').textContent=t('符合条件 ','Matching ')+matches+' / '+(request.history?j.historyCount:j.count)
      $('#invrows').innerHTML=rows.map(r=>inventoryRow(r,j)).join('')||`<p class="blank">${t('暂无匹配记录，可导出检索范围。','No matches. Scope details are still exportable.')}</p>`
      root.querySelectorAll('.inv-check').forEach((btn,i)=>{
        if (request.history || j.rev!==latest || !['done','partial','paused'].includes(j.state)) btn.remove()
        else btn.onclick=()=>reviewCitation(j,rows[i],()=>show(true))
      })
      $('#invpages').innerHTML=`<button class="link" ${request.offset?'':'disabled'}>${t('上一页','Previous')}</button><small>${1+request.offset/25} / ${Math.max(1,Math.ceil(matches/25))}</small><button class="link" ${request.offset+25>=matches?'disabled':''}>${t('下一页','Next')}</button>`
      $('#invpages').querySelectorAll('button').forEach((btn,k)=>btn.onclick=()=>{
        request.offset+=k?25:-25
        show()
        $('#invfilters').scrollIntoView({block:'nearest'})
      })
    } catch(e) {
      if (n===seq && root.isConnected) root.textContent=e.message
    }
  }
  await show()
}

function reviewCitation(j, r, saved) {
  const box = document.createElement('dialog')
  const s = j.scopes[r.scope]
  const kinds = inventoryKinds()
  const snippet=r.excerpt
  const attributed=snippet?.quoteLocation==='matched'
  box.innerHTML = `<form class="modal">
    <div class="row"><h2>${t('人工核验','Review citation')}</h2><button type="button" aria-label="${t('关闭','Close')}">${icon('close')}</button></div>
    <strong>${esc(s.paper.title)}</strong><p class="small">${esc(s.people?.names.join(', ')||s.paper.authors)}</p>
    <hr><strong>${esc(r.title)}</strong><p class="small">${esc(r.names||r.source)}</p>
    <label>${t('判定结果','Classification')}<select name="kind">${Object.entries(kinds).map(([key,label])=>`<option value="${key}" ${r.kind===key?'selected':''}>${label}</option>`).join('')}</select></label>
    <small>${t('完整作者名单无重合才可认定他引。有共同作者记自引，引用误配选已排除，信息不足保留待核实。','External requires complete, disjoint author lists. Use self for shared authors, excluded for a false match, pending if uncertain.')}</small>
    ${j.fullText?`<small>${t('核验将更新报告。有效证据达到两条时，可能调用所选模型重新解读。','Review updates the report. Two or more eligible quotes may trigger a new model synthesis.')}</small>`:''}
    <label class="check"><input type="checkbox" name="verified" ${r.evidence==='verified'?'checked':''}>${t('已核实正文标记、参考条目和代表作版本','Verified the in-text marker, reference and target version')}</label>
    ${r.pdf==='manual'?`<label>${t('核实后的年份（可选）','Verified year (optional)')}<input type="number" name="yearOverride" min="1000" max="9999" placeholder="${esc(r.year||'')}" value="${esc(r.yearOverride||'')}"></label>`:''}
    ${snippet?`<small>${snippet.textSource?esc(snippet.textSource):snippet.page?'p. '+esc(snippet.page):''}</small>${excerpt(snippet)}`:''}
    ${attributed?`<label>${t('这条引句评价哪篇论文？','Which work does this excerpt address?')}<select name="quoteDecision">
      <option value="">${t('保留模型原判','Keep original assessment')}</option>
      <option value="target" ${r.quoteDecision==='target'?'selected':''}>${t('已核实指向本篇代表作','Verified target paper')}</option>
      <option value="other" ${r.quoteDecision==='other'?'selected':''}>${t('已核实指向其他论文','Verified different paper')}</option>
    </select></label><small>${t('仅确认作者身份不会改变引句归属。','Checking authors alone does not establish attribution.')}</small>`:snippet?`<small>${t('引句位置待核，无法确认归属。','Location unresolved. Attribution cannot be confirmed.')}</small>`:''}
    <label>${t('核验依据（必填）','Review notes (required)')}<textarea name="note" maxlength="1500" rows="3" required placeholder="${t('记录作者核对依据、来源、页码及参考编号','Author evidence, source, page and reference number')}">${esc(r.note)}</textarea></label>
    <div role="alert" class="error"></div><button type="submit" class="primary">${t('保存为新修订','Save new revision')}</button></form>`
  document.body.append(box)
  box.onclose=()=>box.remove()
  box.querySelector('button').onclick=()=>box.close()
  box.querySelector('form').onsubmit=async e=>{
    e.preventDefault()
    const form=e.currentTarget
    const fields=form.elements
    const btn=form.querySelector('[type=submit]')
    btn.disabled=true
    try {
      await post('inventory-action',{action:'check',id:j.id,rev:j.rev,source:r.source,scope:r.scope,
        kind:fields.kind.value,verified:fields.verified.checked,note:fields.note.value,
        yearOverride:fields.yearOverride?.value, quoteDecision:fields.quoteDecision?.value,quoteKey:snippet?.excerptKey})
      box.close()
      saved()
      loadTasks()
    } catch(err) {
      form.querySelector('.error').textContent=err.message
      btn.disabled=false
    }
  }
  box.showModal()
}
