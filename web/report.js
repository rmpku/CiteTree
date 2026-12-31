const sampleByline = 'Yan Xiao - kong bu ru si / 2030'
// Fictional case study. The eight annotated excerpts are a subset of the aggregate data.
const demoSelection = new Set()
const topicNames = () => t(['算法效率', '跨域应用', '理论贡献', '数据质量'], ['Efficiency', 'Transfer', 'Theory', 'Data quality'])
const tones = () => t(['正向评价', '中性引用', '批判性引用'], ['Positive', 'Neutral', 'Critical'])

function casebook() {
  const labs = t(['星湾科学院', '云杉大学', '青屿数学研究院', '北辰计算中心', '月桂理工学院', '云汀大学'], ['Starbay Academy', 'Spruce University', 'Azure Isle Institute', 'Polaris Computing Centre', 'Laurel Tech', 'Mistbank University'])
  const people = [
    t('图灵奖得主', 'Turing Award laureate'),
    'IEEE Fellow',
    'ACM Fellow',
    t('美国国家工程院院士', 'NAE member'),
    t('英国皇家学会会士', 'Royal Society Fellow'),
    t('欧洲科学院院士', 'Academia Europaea member')
  ].map((role, i) => ({
    initials: 'ABCDEF'[i],
    name: t('学者 ', 'Scholar ') + 'ABCDEF'[i],
    role,
    lab: labs[i]
  }))
  const entries = [
    [0, 0, 0, 2035, 5, 'Sparse Graph Retrieval at Scale', '4.2  Retrieval latency',
      'We held the hardware and the query set fixed across all trials.',
      'Your Best Paper cut the median search time in half on our sparse graphs without reducing accuracy.',
      'The gain was smaller on densely connected graphs, where most branches had to be visited.',
      t('在相同硬件与查询集上，稀疏图检索耗时中位数减半，准确率保持不变。作者同时指出，稠密图上的收益较小。', 'Median retrieval time halved without accuracy loss on sparse graphs. The benefit was smaller on dense graphs.')
    ],
    [2, 2, 0, 2035, 3, 'Stability Bounds for Layered Networks', '2.1  Stability under perturbation',
      'Our analysis assumes that the degree of each node is bounded.',
      'The argument in Your Best Paper yields a tighter stability bound than the earlier path-counting estimate.',
      'We use this bound in the proof of Theorem 2, with a separate correction for boundary nodes.',
      t('作者将该证明与路径计数法直接比较，并把更紧的稳定性界用于定理 2。结论依赖节点度有界这一假设。', 'The proof improves a path-counting bound and supports Theorem 2, assuming bounded node degree.')
    ],
    [1, 1, 1, 2034, 9, 'Mapping Multilingual Knowledge Networks', '3.3  Graph construction',
      'Entity labels were normalized before the graph was built.',
      'We adapted the branching rule from Your Best Paper to construct a multilingual knowledge network.',
      'Each language was assigned a separate subtree, with aligned entities linked across subtrees.',
      t('作者把分支规则用于跨语种知识网络。该段说明了方法来源，未提供与其他方法的比较。', 'The branching rule was reused across languages. This passage describes adoption without a performance comparison.')
    ],
    [3, 3, 2, 2034, 11, 'Robust Indexing with Incomplete Links', '5.1  Missing edges',
      'We removed edges uniformly at random while keeping the query nodes unchanged.',
      'When more than a fifth of the links were missing, Your Best Paper lost recall faster than the redundant index.',
      'A secondary route through each cluster restored part of the loss at the cost of additional memory.',
      t('随机删除超过五分之一的边后，该方法的召回率下降更快。局限集中在高缺失率场景，不能外推到完整图。', 'Recall declined faster under heavy random edge loss. The finding does not extend to complete graphs.')
    ],
    [4, 0, 0, 2033, 6, 'Memory Budgets for Streaming Graphs', '4.1  Peak memory',
      'All methods processed the same stream of timestamped updates.',
      'The compact index introduced in Your Best Paper reduced peak memory use by 31% relative to our flat index.',
      'This difference persisted across three batch sizes, although rebuilding the tree introduced a short delay.',
      t('与平面索引相比，峰值内存降低 31%，在三种批大小下均有改善。作者也报告了重建时的短暂延迟。', 'Peak memory fell by 31% versus a flat index across three batch sizes, with a short rebuilding delay.')
    ],
    [5, 3, 0, 2033, 8, 'Auditing Duplicate Records in Graph Archives', '3.2  Data audit',
      'We manually verified all pairs flagged during the audit.',
      'The consistency test from Your Best Paper detected duplicate records that our exact-match baseline missed.',
      'Most additional matches involved different spellings of the same institutional name.',
      t('经人工复核，一致性检验找到了精确匹配遗漏的重复记录，主要来自机构名称的不同拼写。', 'Manual review confirmed additional duplicates missed by exact matching, especially institutional name variants.')
    ],
    [1, 1, 0, 2032, 4, 'Tracing Branches in River Networks', '2.4  Transfer across basins',
      'We trained the model on two basins and reserved the third for evaluation.',
      'Your Best Paper preserved upstream connectivity more reliably than the distance heuristic in the unseen basin.',
      'The difference was largest around narrow tributaries.',
      t('作者在未参与训练的流域检验迁移能力，发现该方法更能保留上游连通性，细小支流处差异最明显。', 'The method preserved upstream connectivity in a held-out river basin, especially along small tributaries.')
    ],
    [0, 2, 1, 2031, 2, 'A Taxonomy of Hierarchical Search', '1.2  Background',
      'Hierarchical methods differ in the way they decide when to stop descending.',
      'Your Best Paper belongs to the family of methods that prune a branch using a local certificate.',
      'The next section contrasts this family with algorithms that use a global threshold.',
      t('综述将代表作归入局部证书剪枝方法。该句用于方法分类，没有给出优劣判断。', 'The review classifies the work as local-certificate pruning without rating it.')
    ]
  ].map(([who, topic, tone, year, page, title, section, before, quote, after, reason], id) => ({
    ...people[who],
    who,
    topic,
    tone,
    year,
    page,
    title,
    section,
    before,
    quote,
    after,
    reason,
    id
  }))
  return {
    people,
    entries
  }
}

// Contour lines and citation nodes form an original tree-ring illustration.
function engraving() {
  const point = (r, a) => [366 + 1.19 * r * Math.cos(a), 134 + r * Math.sin(a)]
  const rings = Array.from({
    length: 34
  }, (_, i) => {
    const curve = Array.from({
      length: 181
    }, (_, j) => {
      const a = j * Math.PI / 90,
        r = (12 + 5.2 * i) * (1 + .045 * Math.cos(6 * a + i * .04) + .047 * Math.sin(3 * a) + .025 * Math.sin(11 * a + i * .13) + .017 * Math.sin(17 * a))
      return point(r, a).map(n => n.toFixed(1)).join(',')
    })
    return '<path d="M' + curve.join('L') + 'Z" stroke="' + (i % 6 ? '#91ccad' : '#ebcf92') + '" opacity="' + (i % 6 ? '.39' : '.8') + '"/>'
  }).join('')
  const nodes = [
    [155, 73],
    [236, 118],
    [300, 57],
    [366, 134],
    [458, 83],
    [537, 124],
    [498, 185],
    [365, 210],
    [190, 201]
  ]
  return `<svg class="engraving" viewBox="0 0 600 260" preserveAspectRatio="xMaxYMid slice" fill="none" aria-hidden="true"><g stroke-width=".8">${rings}</g><g stroke="#f5dc9a" opacity=".76"><path d="M155 73L236 118 300 57 366 134 458 83 537 124 498 185 365 210 366 134 236 118 190 201M366 134L498 185M458 83L498 185"/></g>${nodes.map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="${i===3?10:5}" fill="#f7d895" stroke="#265c51" stroke-width="2"/>`).join('')}</svg>`
}

function cover(preview = false) {
  return `<div class="rcover">${engraving()}<div><div class="kicker">CITETREE　 /　 ${t('论文他引分析报告','CITATION REPORT')}　 ·　 2031 – 2035</div><h1>Your Best Paper</h1><p>${t('层级图检索中的自适应分支与剪枝','Adaptive branching and pruning in hierarchical graph retrieval')}</p><small>${sampleByline}${preview?'':'　 /　 '+t('虚拟示例','Fictional demo')}</small></div></div>`
}

function metrics(preview = false) {
  const labels = t(['他引候选论文', '独立他引论文', '正向评价', '他引学者', '他引机构'], ['Citing papers', 'External papers', 'Positive', 'Citing authors', 'Institutions'])
  const sub = t(['2031–2035 年', '已排除 16 篇自引', '占他引的 35.0%', '按作者去重', '覆盖 12 个国家和地区'], ['2031–2035', '16 self-citations removed', '35.0% of external papers', 'Distinct authors', '12 countries & regions'])
  const short = t(['候选论文','独立他引','正向评价','他引学者','他引机构'],['Papers','External','Positive','Authors','Orgs'])
  if (preview && en) sub.splice(1,4,'Excl. 16 self-cites','35% of external','Distinct authors','12 regions')
  return `<div class="rm">${labels.map((s,i)=>`<div><span>${icon(['file','chart','quote','people','school'][i],17)}${s}</span>${preview?`<span class="metric-short">${short[i]}</span>`:""}<strong>${[256,240,84,173,42][i]}</strong><small>${sub[i]}</small></div>`).join('')}</div>`
}

function trends() {
  const chart = [
    [11, 27, 43, 67, 92],
    [4, 9, 14, 23, 34]
  ]
  const xy = (v, i) => [45 + 119 * i, 170 - v * 1.5]
  return `<div class="trendbox"><svg class="trends" viewBox="0 0 550 202" role="img" aria-label="${t('年度他引和正向评价','External and positive by year')}">${[0,25,50,75,100].map(n=>`<path d="M40 ${170-1.5*n}h492" stroke="#dce7e2" stroke-dasharray="4 4"/><text x="0" y="${174-1.5*n}">${n}</text>`).join('')}
 ${chart.map((arr,k)=>{
   const color=k?'#ba812d':'#107864'
   const line=arr.map((v,i)=>xy(v,i).join(',')).join(' L')
   return `<defs><linearGradient id="fade${k}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".17"/><stop offset="1" stop-color="${color}" stop-opacity=".015"/></linearGradient></defs><path d="M${line}V170H45Z" fill="url(#fade${k})"/><path d="M${line}" stroke="${color}" stroke-width="3" fill="none"/>${arr.map((v,i)=>{
     const [x,y]=xy(v,i)
     return `<circle cx="${x}" cy="${y}" r="4" fill="white" stroke="${color}" stroke-width="2.5"/><text x="${x}" y="${y+(k&&i===0?14:-10)}" text-anchor="middle" style="fill:${color};font-weight:650">${v}</text>${k?'':`<text x="${x}" y="199" text-anchor="middle">${2031+i}</text>`}`
   }).join('')}`
 }).join('')}</svg></div>`
}

function dashboard(extra = '') {
  return `<div class="rgrid"><div class="rbox"><div class="rflex"><h3>${t('他引增长趋势','Yearly growth')}</h3><small class="keys"><i></i>${t('他引','External')} <i></i>${t('正向评价','Positive')}</small></div>${trends()}<p class="rnote">${t('2035 年新增 92 篇他引，比上年增长 37.3%。其中 34 篇明确肯定了研究贡献。','External citations grew 37.3% to 92 in 2035. Of these, 34 explicitly praised the work.')}</p></div>
 <div class="rbox"><h3>${t('评价倾向分布','Citation sentiment')}</h3><div class="mix"><div class="wheel"><div><b>240</b><small>${t('他引论文','External')}</small></div></div><div>${tones().map((s,i)=>`<div class="keyline"><i></i>${s}<b>${[84,132,24][i]}</b><span>${[35,55,10][i]}%</span></div>`).join('')}</div></div><p class="rnote">${t('中性引用以方法复用和背景介绍为主。批判性引用主要涉及缺失数据和稠密图。','Neutral citations mostly describe reuse. Criticism centers on missing data and dense graphs.')}</p></div>${extra}</div>`
}

// The preview and the full example use the same invented totals.
const topicCounts = [[40,41,9],[18,43,3],[19,27,2],[7,21,10]]
const labCounts = [32,26,21,17,14,12]
const regionCounts = [17,12,9,3,1]
const regionNames = () => t(['亚洲','欧洲','北美洲','大洋洲','南美洲'],['Asia','Europe','North America','Oceania','South America'])

function sampleBreakdowns(people) {
  const maxTopic = Math.max(...topicCounts.flat())
  const regions = regionNames()
  const short = t(regions, ['Asia','Europe','N. America','Oceania','S. America'])
  const columnHeads = t(['正向','中性','批判'],tones())
  return `<div class="rgrid breakdowns">
    <div class="rbox">
      <h3>${t('研究主题与评价','Sentiment by topic')}<small>${t('他引篇数','Papers')}</small></h3>
      <table class="sample-heat"><thead><tr><th></th>${columnHeads.map(label=>`<th scope="col">${label}</th>`).join('')}</tr></thead>
      <tbody>${topicNames().map((topic,i)=>`<tr><th scope="row">${topic}</th>${topicCounts[i].map(value=>{
        const ratio = value/maxTopic
        return `<td style="--intensity:${(.06+.87*ratio**1.7).toFixed(3)};color:${ratio>.68?'white':'#123f36'}">${value}</td>`
      }).join('')}</tr>`).join('')}</tbody></table>
    </div>
    <div class="rbox">
      <h3>${t('主要他引机构','Top institutions')}<small>${t('第一作者单位 · 篇','First author · papers')}</small></h3>
      <div class="sample-labs">${bars(people.slice(0,4).map(p=>p.lab),labCounts.slice(0,4))}</div>
    </div>
    <div class="rbox">
      <h3>${t('他引机构地域分布','Geographic reach')}<small>${t('42 家机构','42 institutions')}</small></h3>
      <div class="sample-regions">${regionCounts.map((count,i)=>`<div title="${regions[i]} · ${count}"><b>${count}</b><i style="height:${count/Math.max(...regionCounts)*58}%"></i><span>${short[i]}</span></div>`).join('')}</div>
    </div>
  </div>`
}

function overview() {
  const {people, entries} = casebook()
  const featured = [0, 1].map(who => entries.find(r => r.who === who && r.tone === 0))
  const quotes = `<div class="rbox featured"><h3>${t('精选学者引文','Featured excerpts')}</h3>
    ${featured.map(r => `<button type="button" onclick="zoomExample(${r.id})">
      <span class="byline"><b>${r.name}</b><em>${r.role}</em><small>${r.year} · p. ${r.page}</small></span>
      <span class="citation">“${r.quote}”</span>
    </button>`).join('')}</div>`
  return `<div class="study compact">${cover(true)}${metrics(true)}${dashboard(quotes)}${sampleBreakdowns(people)}</div>`
}

function bars(names, values) {
  return names.map((s, i) => `<div class="rank"><span>${s}</span><div><i style="width:${100*values[i]/values[0]}%"></i></div><b>${values[i]}</b></div>`).join('')
}

function reach() {
  const {
    people,
    entries
  } = casebook()
  return `<div class="rgrid"><div class="rbox"><h3>${t('主要他引机构','Leading institutions')}</h3>${bars(people.map(p=>p.lab),labCounts)}<p class="rnote">${t('按他引论文第一作者的主要单位统计。前六家合计 122 篇，占 50.8%。','Counted by first author’s primary affiliation. The top six account for 122 papers (50.8%).')}</p></div>
 <div class="rbox"><h3>${t('机构类型','Institution types')}</h3><div class="mix"><div class="wheel labs"><div><b>42</b><small>${t('家机构','Institutions')}</small></div></div><div>${t(['高校','科研院所','企业实验室','其他'],['Universities','Institutes','Industry labs','Other']).map((s,i)=>`<div class="keyline"><i></i>${s}<b>${[22,11,6,3][i]}</b><span>${[52,26,14,7][i]}%</span></div>`).join('')}</div></div><p class="rnote">${t('高校与科研院所合计 33 家。百分比取整后之和可能不等于 100%。','Universities and institutes total 33. Percentages are rounded.')}</p></div></div>
 <div class="profiles">${people.map((p,i)=>`<button class="rbox" onclick="jumpEvidence('who',${i})"><span class="portrait">${p.initials}</span><span><b>${p.name}</b><small>${p.role} · ${p.lab}</small><em>${t('查看引文','See excerpts')} (${entries.filter(r=>r.who===i).length}) →</em></span></button>`).join('')}</div>
 <div class="rbox regions"><div class="rflex"><h3>${t('他引机构地域分布','Geographic reach')}</h3><small>${t('12 个国家和地区 · 42 家机构','12 countries and regions · 42 institutions')}</small></div>
 <div class="geoBar">${regionCounts.map((v,i)=>`<i style="flex:${v};background:${['#126b5a','#63a38f','#89acba','#d5a459','#c47a5b'][i]}"></i>`).join('')}</div>
 <div class="geoLabels">${regionNames().map((name,i)=>`<div><small>${name}</small><b>${regionCounts[i]}</b> · ${[40.5,28.6,21.4,7.1,2.4][i]}%</div>`).join('')}</div></div>`
}

function themes() {
  const desc = t(['检索延迟与内存占用是评价重点。稀疏图中的收益最明显，稠密图需要单独检验。', '分支规则从知识图谱迁移到河网建模。方法复用与有对照的性能评价应分开看。', '局部剪枝条件为后续证明提供了工具，部分结论要求节点度有界。', '重复记录识别与缺边鲁棒性呈现不同结果。数据清洗收益不等同于容错能力。'], ['Latency and memory dominate. Evidence is strongest on sparse graphs.', 'Reuse spans knowledge graphs and river networks. Adoption alone is not an endorsement.', 'Local pruning supports later proofs, some requiring bounded node degree.', 'Duplicate detection gains do not imply robustness to missing links.'])
  return `<div class="rbox themes"><p>${t('每篇他引按主要讨论内容归入一个主题。颜色依次表示正向、中性和批判性引用。','Each paper has one primary topic. Bars show positive, neutral and critical citations, in that order.')}</p>${topicNames().map((s,i)=>{
 const counts=topicCounts[i]
 return `<button onclick="jumpEvidence('topic',${i})"><b>${s}<small>${counts.reduce((a,b)=>a+b)} ${t('篇','papers')}</small></b><span class="segments"><span>${counts.map(n=>`<i style="flex:${n}"></i>`).join('')}</span><small>${counts.map((n,k)=>tones()[k]+' '+n).join(' · ')}</small></span><span>${desc[i]}</span>${icon('arrow')}</button>`
 }).join('')}</div>`
}

function evidenceCard(r) {
  return `<article class="rbox excerpt"><div class="rflex"><div class="persona"><span class="portrait">${r.initials}</span><div><b>${r.name}</b><small>${r.role} · ${r.lab}</small></div></div><label class="noout"><input type="checkbox" onchange="choose(${r.id},this.checked)" ${demoSelection.has(r.id)?'checked':''}> ${t('选入材料','Select')}</label></div>
 <div class="evgrid"><div><div class="tone t${r.tone}">${tones()[r.tone]}</div> <small>${topicNames()[r.topic]}　·　${r.year}</small><h4>${r.title}</h4><p>${r.reason}</p><button class="link noout" onclick="copyExample(this,${r.id})">${icon('file',15)}${t('复制评价及出处','Copy with source')}</button></div>
 <div class="facsimile"><small>${t('模拟原文排版','Simulated source')}　 /　 p. ${r.page}</small><b>${r.section}</b><p>${r.before} <mark>${r.quote}</mark> ${r.after}</p><button class="noout" onclick="zoomExample(${r.id})">${icon('search',15)}${t('放大核验','Enlarge')}</button></div></div></article>`
}

function zoomExample(i) {
  const r = casebook().entries[i]
  modal(r.title, `<div class="facsimile larger"><small>${t('模拟原文排版','Simulated source')} · ${r.name} · ${r.year} · p. ${r.page}</small><b>${r.section}</b><p>${r.before} <mark>${r.quote}</mark> ${r.after}</p></div>`, true)
}
async function copyExample(btn, i) {
  const r = casebook().entries[i]
  const text = [note(), r.reason, r.quote, r.name + ' (' + r.year + '). ' + r.title + ', p. ' + r.page].join('\n')
  try {
    await navigator.clipboard.writeText(text);
    btn.textContent = t('已复制', 'Copied')
  } catch {
    modal(t('复制引文', 'Copy excerpt'), '<textarea rows="10" readonly>' + esc(text) + '</textarea>')
  }
}

function choose(i, yes) {
  if (yes) demoSelection.add(i);
  else demoSelection.delete(i)
  if ($('#selectedOnly').checked) filterExamples()
  else updateSelection()
}

function updateSelection() {
  $('#selCount').textContent = t('已选 ', 'Selected ') + demoSelection.size
}

function jumpEvidence(key, val) {
  $('#evtools').reset()
  if (key) $('#evtools [name=' + key + ']').value = val
  filterExamples()
  $('#citations').scrollIntoView()
}

function filterExamples() {
  const f = new FormData($('#evtools')),
    q = f.get('word').trim().toLowerCase()
  const rows = casebook().entries.filter(r => (!f.has('only') || demoSelection.has(r.id)) && ['who', 'tone', 'topic', 'year'].every(k => !f.get(k) || String(r[k]) === f.get(k)) && [r.name, r.role, r.lab, r.title, r.reason, r.quote].join(' ').toLowerCase().includes(q))
  $('#evrows').innerHTML = rows.map(evidenceCard).join('') || '<div class="rbox">' + t('没有匹配的条目，请重置筛选。', 'No matching records. Reset filters.') + '</div>'
  $('#evCount').textContent = rows.length + ' / 8'
  updateSelection()
}

function selector(key, items, label) {
  return `<select name="${key}" aria-label="${label}"><option value="">${label}</option>${items.map((s,i)=>`<option value="${key==='year'?s:i}">${s}</option>`).join('')}</select>`
}

function evidenceTools() {
  return `<form id="evtools" onsubmit="return false" oninput="filterExamples()"><div><input type="search" name="word" placeholder="${t('搜索论文、机构或原句','Search papers, labs or text')}">${selector('who',casebook().people.map(p=>p.name),t('全部学者','All scholars'))}${selector('topic',topicNames(),t('全部主题','All topics'))}${selector('tone',tones(),t('全部评价','All sentiments'))}${selector('year',[2035,2034,2033,2032,2031],t('全部年份','All years'))}</div><div><small id="evCount"></small><button class="link" type="button" onclick="jumpEvidence()">${t('重置筛选','Reset')}</button><label><input type="checkbox" id="selectedOnly" name="only"> ${t('仅看已选','Selected only')}</label><button class="outline" type="button" onclick="exportMenu()"><span id="selCount"></span>${icon('download',16)}</button></div></form>`
}
const reportSections = ['summary', 'reach', 'themes', 'citations', 'method']

function caseStudy(atEvidence = false) {
  document.documentElement.lang = en ? 'en' : 'zh-CN'
  document.title = exampleTitle + ' · CiteTree'
  const names = t(['报告概览', '学者与机构', '研究主题', '原文证据', '统计口径'], ['Overview', 'Scholars & institutions', 'Topics', 'Evidence', 'Method'])
  const heading = i => `<h2 id="${reportSections[i]}"><em>0${i+1}</em>${names[i]}</h2>`
  $('#app').innerHTML = `${topBar('report')}
 <main class="study wrap" id="case">${onlineDemo && !atEvidence ? demoNotice() : ''}${cover()}<div class="legal">${note()}</div>
 <div class="chapters">${names.map((s,i)=>`<button onclick="document.getElementById('${reportSections[i]}').scrollIntoView()">${s}</button>`).join('')}</div>
 ${heading(0)}${metrics()}${dashboard()}
 <div class="spot"><div><small>${t('核心发现　 /　 01','KEY FINDING　 /　 01')}</small><p>${t('算法效率贡献了 84 篇正向评价中的 40 篇。数据质量主题中有 10 篇提出局限，批判性引用占该主题的 26.3%，高于整体的 10%。','Efficiency accounts for 40 of 84 positive citations. Within data quality, 10 papers raise concerns (26.3% versus 10% overall).')}</p></div><button class="link noout" onclick="jumpEvidence('tone',2)">${t('查看批判性引文','Review criticism')} →</button></div>
 ${heading(1)}${reach()}${heading(2)}${themes()}${heading(3)}${onlineDemo && atEvidence ? demoNotice() : ''}
 <p class="legal">${t('以下 8 条为 240 篇他引中的虚构节选。黄色标注引用原句，前后文用于核对判断依据。','Eight fictional excerpts from 240 external papers. Highlighting identifies the citation in context.')}</p>${evidenceTools()}<div id="evrows"></div>
 ${heading(4)}<div class="rbox method">${t('<p><b>范围与去重</b>　模拟收录 2031–2035 年的 256 篇论文。同一篇多处引用仅计一次，作者与代表作重合的 16 篇计为自引。</p><p><b>评价判定</b>　以论文的主要评价为准。明确认可贡献归为正向，仅陈述或使用方法归为中性，明确报告局限归为批判性。</p><p><b>数据说明</b>　汇总统计与 8 条演示材料用于展示报告结构，不可作为真实学术评价或申报依据。</p>','<p><b>Coverage.</b> Counts use unique papers from 2031–2035. Sixteen papers with shared authors are excluded as self-citations.</p><p><b>Classification.</b> Each paper has one primary stance. Explicit praise, descriptive use and stated limitations are coded as positive, neutral and critical.</p><p><b>Data.</b> The totals and eight excerpts are invented for demonstration and cannot substantiate real academic claims.</p>')}</div>
 <div class="rflex noout"><a href="#home">← ${t('返回首页','Home')}</a>${onlineDemo ? demoDownload() : `<button class="primary" onclick="start()">${t('分析我的论文','Analyze my papers')} →</button>`}</div></main>`
  filterExamples()
  window.scrollTo({
    top: 0,
    behavior: 'instant'
  })
  if (atEvidence) $('#citations').scrollIntoView()
  activeChapter()
}

function activeChapter() {
  if (!$('#case')) return
  let current = 0
  reportSections.forEach((id, i) => {
    if ($('#' + id).getBoundingClientRect().top < 170) current = i
  })
  if (scrollY + innerHeight >= document.documentElement.scrollHeight - 4) current = 4
  document.querySelectorAll('.chapters button').forEach((b, i) => b.classList.toggle('active', i === current))
}
window.addEventListener('scroll', activeChapter, {
  passive: true
})

function exportMenu() {
  modal(t('导出虚拟示例', 'Export fictional demo'), `<p>${demoSelection.size?t('保留全篇统计，仅附已选的 '+demoSelection.size+' 条证据。','Includes full statistics and '+demoSelection.size+' selected excerpts.'):t('导出完整统计和全部 8 条精选证据。','Includes all statistics and eight excerpts.')}</p><p class="small">${note()}</p><div class="actions">${(offline ? ['HTML','PDF'] : ['HTML','PDF','Word']).map(x=>button(x==='PDF'?t('打印 / PDF','Print / PDF'):x,"exportCase('"+x+"')")).join('')}</div><small id="caseError"></small>`)
}
async function exportCase(type) {
  const data = casebook().entries.filter(r => !demoSelection.size || demoSelection.has(r.id))
  const out = $('#case').cloneNode(true)
  out.querySelector('#evrows').innerHTML = data.map(evidenceCard).join('')
  out.querySelector('#citations + p').textContent = t('虚拟原文节选 · ', 'Fictional excerpts · ') + data.length
  out.querySelectorAll('.noout,.chapters,#evtools').forEach(e => e.remove())
  out.querySelectorAll('button').forEach(b => {
    const d = document.createElement('div');
    d.className = b.className;
    d.innerHTML = b.innerHTML;
    b.replaceWith(d)
  })
  out.querySelectorAll('.profiles em').forEach(e => e.remove())
  try {
    if (type === 'Word') {
      if (offline) throw Error(localHint())
      const rows = [{
        heading: 'CiteTree  /  ' + exampleTitle,
        body: sampleByline + '\n' + note() + '\n2031–2035'
      }]
      for (const el of out.children) {
        if (el.classList.contains('rcover') || el.classList.contains('legal')) continue
        if (el.id === 'evrows') {
          for (const r of data) rows.push({
            heading: r.name + ' · ' + r.year + ' · ' + tones()[r.tone],
            body: [r.role + " · " + r.lab, r.title + ' · p. ' + r.page, r.reason].join('\n'),
            context: [r.before, r.quote, r.after]
          })
        } else if (el.tagName === 'H2') rows.push({
          heading: el.textContent.replace(/^(0[1-5])/, '$1  '),
          body: ''
        })
        else {
          el.querySelectorAll('small').forEach(n => n.prepend('  '))
          const text = [...el.querySelectorAll('.rm>div,.rank,.profiles>.rbox,.themes>div,.keyline,.rnote,.spot p,.method p,.geoLabels>div')].map(x => Array.from(x.childNodes).map(y => y.textContent).join(' ')).join('\n')
          if (text) rows.push({
            body: text
          })
        }
      }
      rows.splice(3, 0, {
        heading: t('年度他引 / 正向评价', 'Annual external / positive'),
        body: '2031   11 / 4     2032   27 / 9     2033   43 / 14     2034   67 / 23     2035   92 / 34'
      })
      download(await post('word', {
        rows,
        example: true
      }), 'docx')
    } else {
      const style = Array.from(document.styleSheets).map(s => Array.from(s.cssRules).map(r => r.cssText).join('\n')).join('\n')
      const html = '<!doctype html><html lang="' + document.documentElement.lang + '"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CiteTree · ' + exampleTitle + '</title><style>' + style + '</style>' + out.outerHTML + '</html>'
      if (type === 'HTML') download(new Blob([html], {
        type: 'text/html'
      }), 'html')
      else {
        const w = window.open('', '_blank')
        if (!w) throw Error(t('请允许浏览器弹窗', 'Allow pop-ups'))
        w.document.write(html);
        w.document.close();
        w.focus();
        w.print()
      }
    }
    dlg.close()
  } catch (err) {
    $('#caseError').textContent = err.message
  }
}
