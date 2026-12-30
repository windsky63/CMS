const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE, args: ['--enable-unsafe-swiftshader'] })
  try {
    const context = await browser.newContext({ viewport: { width: 1500, height: 1100 } })
    const page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL, id = process.env.ERP_TEST_PROJECT
    page.setDefaultTimeout(45000)
    page.on('pageerror', error => errors.push(error.message))
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }])
    await page.route(`${ui}/api/**`, async route => {
      const url = new URL(route.request().url()), target = `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`
      if (url.pathname.endsWith('/pcf_idf/uploads/')) {
        const headers = { ...route.request().headers() }; delete headers['content-type']; delete headers['content-length']
        await route.fulfill({ response: await context.request.post(target, { headers, multipart: {
          files: { name: 'LINE-100.idf', mimeType: 'text/plain', buffer: require('node:fs').readFileSync(process.env.ERP_TEST_IDF) },
        } }) })
      } else await route.fulfill({ response: await route.fetch({ url: target }) })
    })
    await page.goto(`${ui}/pipecloud/prefab/cutting?project_id=${id}`)
    await page.locator('[data-tour="workflow-cutting-schedule"]').click()
    const queued = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/platform/jobs/') && response.request().method() === 'POST')
    const preview = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/schedule/stage/file/'))
    await page.getByRole('dialog').getByRole('button',{name:'确认生成',exact:true}).click()
    const accepted = await queued
    assert.equal(accepted.status(), 200, await accepted.text())
    const staged = await preview
    assert.equal(staged.status(), 200, await staged.text())
    assert.ok((await staged.json()).rows.length)
    const committed = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/schedule/stage/commit/'))
    await page.locator('.staged-plan-preview').getByRole('button', { name: '保存到排产单', exact: true }).click()
    const published = await committed
    assert.equal(published.status(), 200, await published.text())
    await page.goto(`${ui}/pipecloud/plans/cutting?project_id=${id}`)
    const save = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/plans/cutting/file/save/'))
    await page.getByRole('button', { name: '今日计划一键完成', exact: true }).click()
    const saved = await save
    assert.equal(saved.status(), 200, await saved.text())
    const patch = page.waitForEvent('download')
    const patchResponse = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/plans/cutting/file/export/'))
    await page.locator('.plan-edit-toolbar').getByRole('button', { name: '导出', exact: true }).click()
    const patchResult = await patchResponse
    assert.equal(patchResult.status(), 200, await patchResult.text())
    assert.equal(await (await patch).failure(), null)
    await page.goto(`${ui}/pipecloud/files/parser?project_id=${id}`)
    await page.getByRole('button', { name: '文件解析', exact: true }).click()
    await page.locator('.design-parser input[type=file]').first().setInputFiles(process.env.ERP_TEST_IDF)
    await page.getByRole('button', { name: '上传并解析', exact: true }).click()
    await page.getByRole('button', { name: '确认发布模型', exact: true }).waitFor()
    const confirmation = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/pipecloud/models/publish/'))
    await page.getByRole('button', { name: '确认发布模型', exact: true }).click()
    const confirmed = await confirmation
    assert.equal(confirmed.status(), 200, await confirmed.text())
    await page.goto(`${ui}/pipecloud/spool-check?project_id=${id}`)
    const pipeline = page.locator('.spool-list-item').filter({ hasText: 'LINE-100' })
    await pipeline.click()
    await page.locator('.spool-detail-panel canvas').waitFor()
    await page.goto(`${ui}/pipecloud/files/export?project_id=${id}`)
    await page.getByRole('button', { name: '全选', exact: true }).click()
    const exportStatuses = []
    page.on('response', async response => {
      if (new URL(response.url()).pathname.endsWith('/files/batch-export/status/')) {
        try { exportStatuses.push(await response.json()) } catch { /* Request ended while leaving. */ }
      }
    })
    const exported = page.waitForEvent('download', { timeout: 300000 }).catch(async cause => {
      throw new Error(`${cause.message}\nExport status: ${JSON.stringify(exportStatuses.slice(-3))}\nUI: ${await page.locator('.file-export-alert').allTextContents()}`)
    })
    const exportFinished = page.waitForResponse(async response => {
      if (!new URL(response.url()).pathname.endsWith('/files/batch-export/status/')) return false
      return ['completed', 'failed'].includes((await response.json()).status)
    }, { timeout: 300000 })
    await page.getByRole('button', { name: '导出所选文件', exact: true }).click()
    const exportResult = await exportFinished
    assert.equal((await exportResult.json()).status, 'completed', await exportResult.text())
    assert.equal(await (await exported).failure(), null)
    assert.deepEqual(errors, [])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' })
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
