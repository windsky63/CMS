const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE })
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } })
    const page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL, id = process.env.ERP_TEST_PROJECT
    page.setDefaultTimeout(30000)
    page.on('pageerror', error => errors.push(error.message))
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }])
    await page.route(`${ui}/api/**`, async route => {
      const url = new URL(route.request().url())
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) })
    })
    await page.goto(`${ui}/apps/${id}/design?form=${process.env.ERP_TEST_TABLE}&tab=application-features`)
    await page.getByText('配置升级', { exact: true }).waitFor()
    await page.getByRole('button', { name: '校验并备份', exact: true }).click()
    await page.getByText(/已保存原值备份，共 1 条/).waitFor()
    await page.getByRole('button', { name: '确认原地升级', exact: true }).click()
    await page.getByText('配置升级', { exact: true }).waitFor({ state: 'hidden' })
    await page.getByText('已启用', { exact: true }).waitFor()
    await page.reload()
    await page.getByText('已启用', { exact: true }).waitFor()
    assert.equal(await page.getByText('配置升级', { exact: true }).count(), 0)
    assert.equal(await page.locator('details[data-node-id="pipecloud"] .form-item').count(), 45)
    assert.deepEqual(errors, [])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' })
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
