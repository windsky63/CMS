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
      await page.goto(`${ui}/${plugin}?project_id=${process.env.ERP_TEST_PROJECT}`)
      await page.getByRole('heading', { name: title, exact: true }).waitFor()
      if (plugin === 'prefab_depth') await page.getByRole('button', { name: '本地上传', exact: true }).click()
      await page.locator('.file-job-workspace input[type=file]').first().setInputFiles(process.env.ERP_TEST_SOURCE)
      await page.getByLabel('所属单元').fill('U')
      const accepted = page.waitForResponse(response => new URL(response.url()).pathname.endsWith(`/${plugin}/uploads/`))
      await page.getByRole('button', { name: plugin === 'prefab_depth' ? '开始计算' : '提交后台任务', exact: true }).click()
      const response = await accepted
      assert.equal(response.status(), 200, await response.text())
      const link = page.getByRole('link', { name: download, exact: true })
      await link.waitFor()
      const saved = page.waitForEvent('download')
      await link.click()
      assert.equal(await (await saved).failure(), null)
      await page.reload()
      await page.getByRole('link', { name: download, exact: true }).waitFor()
      await page.setViewportSize({ width: 390, height: 844 })
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1), true)
      if (process.env.ERP_TEST_SCREENSHOT) await page.screenshot({ path: `${process.env.ERP_TEST_SCREENSHOT}-${plugin}.png`, fullPage: true })
      await page.setViewportSize({ width: 1440, height: 1000 })
    }
    assert.deepEqual(errors, [])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' })
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
