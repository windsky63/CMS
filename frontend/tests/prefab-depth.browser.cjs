const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')

;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE })
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
    const page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL
    page.setDefaultTimeout(45000)
    page.on('pageerror', error => errors.push(error.message))
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }])
    await page.route(`${ui}/api/**`, async route => {
      const url = new URL(route.request().url())
      const target = `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`
      if (url.pathname.endsWith('/uploads/')) {
        // Preserve browser-selected metadata while forwarding multipart binary
        // through the test-only backend route, as the existing business tests do.
        const headers = { ...route.request().headers() }
        delete headers['content-type']; delete headers['content-length']
        const body = route.request().postDataBuffer().toString('utf8')
        const field = name => body.match(new RegExp(`name="${name}"\\r\\n\\r\\n([\\s\\S]*?)\\r\\n--`))?.[1]
        await route.fulfill({ response: await context.request.post(target, { headers, multipart: {
          files: { name: 'L.pcf', mimeType: 'text/plain', buffer: require('node:fs').readFileSync(process.env.ERP_TEST_SOURCE) },
          units: field('units'), options: field('options'),
        } }) })
      } else await route.fulfill({ response: await route.fetch({ url: target }) })
    })
    for (const [plugin, title, download] of [['prefab_depth', '预制深度', '预制划分工作簿'], ['pcf_idf', 'PCF / IDF 解析', '解析工作簿']]) {
      await page.goto(`${ui}/${plugin}?project_id=${plugin === 'pcf_idf' ? process.env.ERP_PARSER_PROJECT : process.env.ERP_TEST_PROJECT}`)
      await page.getByRole('heading', { name: title, exact: true }).waitFor()
      await page.getByRole('button', { name: '本地上传', exact: true }).click()
      if (plugin === 'prefab_depth') {
        await page.getByRole('button',{name:'计算策略与可选外部表参数'}).click()
        const sheet=page.locator('.action-sheet')
        await sheet.getByRole('textbox',{name:'外部表工作表名称'}).fill('示例')
        await sheet.evaluate(async el=>{
          await Promise.all(el.parentElement.getAnimations().map(animation=>animation.finished.catch(()=>{})))
        })
        await sheet.getByRole('textbox',{name:'外部表工作表名称'}).press('Escape')
        await sheet.waitFor({state:'hidden',timeout:5000})
        await page.getByRole('button',{name:'计算策略与可选外部表参数'}).click()
        const field=sheet.getByRole('textbox',{name:'外部表工作表名称'})
        assert.equal(await field.inputValue(),'示例')
        await field.fill('')
        await sheet.getByRole('button',{name:'关闭'}).click()
      }
      if (plugin === 'pcf_idf') {
        await page.waitForFunction(() => {
          const cards = document.querySelectorAll('.file-job-workspace > .v-card')
          if (cards.length !== 2) return false
          const first = cards[0].getBoundingClientRect(), second = cards[1].getBoundingClientRect()
          return second.top >= first.bottom - 1
        })
        const cards = page.locator('.file-job-workspace > .v-card')
        const first = await cards.nth(0).boundingBox(), second = await cards.nth(1).boundingBox()
        assert.ok(second.y >= first.y + first.height - 1, `upload card precedes results vertically: ${JSON.stringify({first,second})}`)
      }
      const upload = page.locator('.design-upload').first()
      await upload.locator('input[type=file]').evaluate(input => {
        const data = new DataTransfer()
        for (let index = 0; index < 101; index++) data.items.add(new File(['PCF'], `line-${index}.pcf`))
        input.files = data.files
        input.dispatchEvent(new Event('change', { bubbles: true }))
      })
      await upload.locator('.selected-files-preview .selected-files-row').nth(4).waitFor()
      assert.equal(await upload.locator('.selected-files-preview .selected-files-row').count(), 5)
      await upload.locator('.v-pagination__item button').filter({hasText:/^2$/}).click()
      await upload.locator('.selected-files-preview').getByText('line-5.pcf', {exact:true}).waitFor()
      await upload.getByRole('button', { name: '清空', exact: true }).click()
      await upload.locator('input[type=file]').evaluate(input => {
        const data = new DataTransfer(), file = new File(['PCF'], 'large.pcf')
        Object.defineProperty(file, 'size', { value: 1024 ** 3 + 1 })
        data.items.add(file); input.files = data.files
        // Keep the synthetic size when the browser obtains the File object.
        Object.defineProperty(input, 'files', { configurable: true, value: [file] })
        input.dispatchEvent(new Event('change', { bubbles: true }))
        delete input.files
      })
      await upload.getByRole('alert').filter({ hasText: '单个文件不能超过 1 GiB' }).waitFor()
      const choose = page.waitForEvent('filechooser')
      await upload.getByRole('button', { name: '选择文件', exact: true }).click()
      await (await choose).setFiles(process.env.ERP_TEST_SOURCE)
      assert.ok(await upload.locator('.mdi-plus').count())
      assert.ok((await upload.locator('.upload-dropzone').boundingBox()).height < 100)
      await page.getByLabel('所属单元', {exact:true}).fill('U')
      const accepted = page.waitForResponse(response => new URL(response.url()).pathname.endsWith(`/${plugin}/uploads/`))
      await page.getByRole('button', { name: plugin === 'prefab_depth' ? '开始计算' : '开始解析', exact: true }).click()
      const response = await accepted
      assert.equal(response.status(), 200, await response.text())
      const link = page.getByRole('link', { name: download, exact: true })
      await link.waitFor()
      const saved = page.waitForEvent('download')
      await link.click()
      assert.equal(await (await saved).failure(), null)
      await page.reload()
      await page.getByRole('link', { name: download, exact: true }).waitFor()
      await page.getByRole('button', { name: '本地上传', exact: true }).click()
      await page.getByRole('link', { name: download, exact: true }).waitFor()
      await page.setViewportSize({ width: 390, height: 844 })
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1), true)
      assert.ok((await page.locator('.design-upload').first().locator('.upload-dropzone').boundingBox()).height < 120)
      if (process.env.ERP_TEST_SCREENSHOT) await page.screenshot({ path: `${process.env.ERP_TEST_SCREENSHOT}-${plugin}.png`, fullPage: true })
      await page.setViewportSize({ width: 1440, height: 1000 })
    }
    assert.deepEqual(errors, [])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' })
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
