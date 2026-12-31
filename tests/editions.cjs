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
      // Serve only files from the requested edition. No live tasks, searches or providers.
      await p.route('**/*', async route => {
        const req = route.request(), url = req.url()
        if (url.startsWith('file:')) return route.continue()
        const isDemo = url.startsWith(demo)
        const name = decodeURIComponent(url.split('?')[0].slice((isDemo?demo:local).length)) || 'index.html'
        if (url.startsWith(local) && ['models','model-options'].includes(name)) return route.fulfill({json:{}})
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
      await p.goto(local)
      await p.locator('#home .primary').click()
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
