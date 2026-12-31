// Browser regression checks. Run after scripts/build_pages.py and scripts/bundle.py.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const {pathToFileURL} = require('node:url')
const fs = require('node:fs/promises')
const base = path.join(__dirname, '..')

async function check() {
  const browser = await chromium.launch(process.env.CHROME_CHANNEL ? {channel:process.env.CHROME_CHANNEL} : {})
  try {
    for (const width of [1360, 390]) {
      const p = await browser.newPage({viewport:{width,height:850}, reducedMotion:'reduce'})
      p.setDefaultTimeout(5000)
      const errors = []
      p.on('pageerror', e=>errors.push(e.message))
      p.on('console', m=>{ if (m.type()==='error') errors.push(m.text()) })
      const demo = 'https://example.test/CiteTree/demo/'
      const local = 'http://127.0.0.1:18763/'
      let checks=0, probes=0, api=false, manual=false
      const providers = () => ({Codex:checks>1,API:api})
      // Serve only files from the requested edition. No live tasks, searches or providers.
      await p.route('**/*', async route => {
        const req = route.request(), url = req.url()
        if (url.startsWith('file:')) return route.continue()
        const isDemo = url.startsWith(demo)
        const name = decodeURIComponent(url.split('?')[0].slice((isDemo?demo:local).length)) || 'index.html'
        if (url===local+'tab') {
          const {tab,event}=req.postDataJSON()
          assert.match(tab,/^[0-9a-f]{32}$/)
          assert.ok(['open','close'].includes(event))
          return route.fulfill({json:{ok:true}})
        }
        if (url===local+'models') return route.fulfill({json:providers()})
        if (url===local+'model-options') return route.fulfill({json:{
          version:'1.3.0',Codex:[{id:'test-cli',efforts:['medium']}], API:api?[{id:'test-api',efforts:[]}]:[]
        }})
        if (url===local+'check-runtime') {
          checks++
          const cli=checks===1?{state:'missing'}:{state:'ready',version:'1.2.3',login:'signed_in',source:'desktop'}
          const action = req.postDataJSON().action
          if (action) manual = action==='choose'
          if (manual) cli.source = 'manual'
          if (checks===1) cli.reason = 'app_missing'
          return route.fulfill({json:{cli,providers:providers(),system:'macOS',arch:'arm64',version:'1.3.0',
            manual, selection:action==='choose'?'selected':action, path:'/Users/private-account'}})
        }
        if (url===local+'test-connection') {
          const payload=req.postDataJSON()
          probes++
          assert.equal(payload.confirm,true)
          if (payload.model==='API') api=payload.key==='test-credential'
          return route.fulfill({json:{status:'ok'}})
        }
        if (req.method() !== 'GET' || (!isDemo && !url.startsWith(local)) || !/^[\w.-]+\.(html|js|css|svg|webp)$/.test(name)) {
          errors.push('Unexpected request: '+url)
          return route.abort()
        }
        await route.fulfill({path:path.join(base, isDemo?'dist/pages/demo':'web',name)})
      })
      async function checkNotice(english=false) {
        const notice = p.locator('.demo-notice')
        await notice.waitFor()
        assert.match(await notice.innerText(), english ? /analyze your own papers/ : /无法分析你的论文/)
        assert.equal(await notice.locator('a').getAttribute('href'), english ? '../en.html#start' : '../#start')
        await p.waitForFunction(() => {
          const box = document.querySelector('.demo-notice').getBoundingClientRect()
          return box.top >= 0 && box.bottom <= innerHeight && box.left >= 0 && box.right <= innerWidth
        })
      }
      await p.goto(demo)
      await checkNotice()
      await p.locator('#home').waitFor()
      assert.equal(await p.locator('html').getAttribute('lang'),'zh-CN')
      assert.equal(await p.locator('.demo-download').first().getAttribute('href'),'https://github.com/rmpku/CiteTree/releases/latest')
      await p.locator('nav button').click()
      await p.locator('dialog .guide-start button').click()
      await p.locator('#case').waitFor()
      await checkNotice()
      assert.equal(await p.locator('#evrows article').count(),8)
      await p.locator('.profiles button').first().click()
      assert.equal(await p.locator('#evCount').textContent(),'2 / 8')
      await p.locator('.themes button').first().click()
      await p.locator('#evrows .facsimile button').first().click()
      await p.locator('dialog .larger mark').waitFor()
      await p.keyboard.press('Escape')
      await p.locator('#evrows input').first().check()
      await p.locator('#selCount').click()
      assert.doesNotMatch(await p.locator('dialog').innerText(), /Word/)
      const download = p.waitForEvent('download')
      await p.getByRole('button',{name:'HTML',exact:true}).click()
      const file = await (await download).path()
      const html = await fs.readFile(file,'utf8')
      assert.equal((html.match(/<article class="rbox excerpt"/g)||[]).length,1)
      assert.doesNotMatch(html, /下载本地版/)
      await p.goto(demo+'?lang=en#report-evidence')
      await checkNotice(true)
      assert.equal(await p.locator('html').getAttribute('lang'),'en')
      await p.goto(demo+'#analysis')
      await p.locator('#home').waitFor()
      assert.equal(await p.locator('input[type=file],#stage,#taskList').count(),0)
      await p.goto(demo+'#tasks')
      assert.equal(await p.locator('#taskList').count(),0)
      await p.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:{
        writeText:async text=>{globalThis.copiedText=text}
      }}))
      await p.goto(local)
      await p.getByText('未找到',{exact:true}).waitFor()
      assert.ok(await p.locator('#probe').isDisabled())
      assert.equal(await p.locator('#server-version').textContent(),'CiteTree v1.3.0')
      assert.match(await p.locator('#cli-tip').innerText(),/未找到客户端/)
      await p.locator('#copy-check').click()
      const copied = await p.evaluate(()=>globalThis.copiedText)
      assert.match(copied,/Discovery app_missing/)
      assert.doesNotMatch(copied,/private-account|test-credential|test-cli/)
      await p.locator('#choose-app').click()
      await p.getByText('已登录',{exact:true}).waitFor()
      assert.match(await p.locator('#cli-state').innerText(),/手动选择/)
      await p.locator('#auto-app').click()
      await p.locator('#auto-app').waitFor({state:'hidden'})
      await p.locator('#rescan').click()
      await p.getByText('已登录',{exact:true}).waitFor()
      assert.match(await p.locator('#cli-state').innerText(), /客户端内置.*1\.2\.3/)
      assert.equal(probes,0)
      await p.locator('#probe').click()
      await p.getByText('连接成功',{exact:true}).waitFor()
      await p.locator('.setup .provider').selectOption('API')
      await p.getByText('连接未测试',{exact:true}).waitFor()
      await p.locator('#api-form input[type=url]').fill('https://example.invalid/v1/chat/completions')
      await p.locator('#api-form input[type=text]').fill('test-api')
      await p.locator('#api-form input[type=password]').fill('test-credential')
      await p.locator('#probe').click()
      await p.getByText('连接成功',{exact:true}).waitFor()
      assert.equal(probes,2)
      assert.equal(await p.locator('#api-form input[type=password]').inputValue(),'')
      assert.equal(await p.locator('.setup .model-id').inputValue(),'test-api')
      await p.locator('#save-model').click()
      await p.locator('#stage input[name=term]').waitFor()
      assert.doesNotMatch(JSON.stringify(await p.context().storageState()), /test-credential/)
      await p.goto(local)
      await p.locator('#home .primary').click()
      assert.equal(checks,4)
      await p.locator('#stage input[name=term]').waitFor()
      await p.goto(local+'#report')
      assert.equal(await p.locator('.demo-notice').count(),0)
      await p.locator('.reporthead .primary').click()
      await p.locator('dialog').getByText('Word',{exact:true}).waitFor()
      await p.goto(pathToFileURL(path.join(base,'dist/CiteTree.html')).href+'#report')
      await p.locator('#case').waitFor()
      assert.deepEqual(errors,[])
      console.log('Passed demo, local and offline views at width',width)
      await p.close()
    }
  } finally { await browser.close() }
}
check().catch(e=>{console.error(e);process.exitCode=1})
