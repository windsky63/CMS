const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')

;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE })
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url())
      const response = await route.fetch({ url: process.env.ERP_TEST_BACKEND + url.pathname + url.search })
      if (!response.ok()) errors.push([url.pathname, response.status()])
      await route.fulfill({ response })
    })
    await page.goto(process.env.ERP_BROWSER_URL + '/management/apps')
    await page.locator('#login-user').fill(process.env.ERP_TEST_USERNAME)
    await page.locator('#login-password').fill(process.env.ERP_TEST_PASSWORD)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL(url => url.pathname === '/management/apps')
    await page.goto(process.env.ERP_BROWSER_URL + '/management/apps')
    await page.getByRole('button', { name: '创建应用', exact: true }).click().catch(async error=>{console.error('STATE',page.url(),await page.locator('body').innerText(),errors);throw error})
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('textbox', { name: '应用名称', exact: true }).fill('纯基座应用')
    await dialog.getByRole('button', { name: '创建应用', exact: true }).click()
    await page.locator('.application-tile').filter({ hasText: '纯基座应用' }).waitFor()
    await page.locator('.account-trigger').click()
    await page.locator('.account-menu').getByText('退出登录', { exact: true }).click()
    await page.waitForURL('**/login')
    await page.reload()
    await page.locator('#login-user').waitFor()
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
})().catch(error => { console.error(error); process.exit(1) })
