const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')

;(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE })
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
    const page = await context.newPage(), errors = [], uploads = [], ui = process.env.ERP_BROWSER_URL
    const plugin = process.env.ERP_SOURCE_PLUGIN || 'prefab_depth'
    const parser = plugin === 'pcf_idf'
    const title = parser ? 'PCF / IDF \u89e3\u6790' : '\u9884\u5236\u6df1\u5ea6'
    const runLabel = parser ? '\u5f00\u59cb\u89e3\u6790' : '\u5f00\u59cb\u8ba1\u7b97'
    const download = parser ? '\u89e3\u6790\u5de5\u4f5c\u7c3f' : '\u9884\u5236\u5212\u5206\u5de5\u4f5c\u7c3f'
    const selectionRequests=[],cursorRequests=[]
    page.setDefaultTimeout(45000)
    page.on('pageerror', error => errors.push(error.message))
    page.on('request', request => { if(request.url().includes('/sources/selection/'))selectionRequests.push(request);if(new URL(request.url()).searchParams.has('cursor'))cursorRequests.push(request);  if (request.method() === 'POST' && request.url().includes('/uploads/')) uploads.push(request.url()) })
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }])
    await page.route(`${ui}/api/**`, async route => {
      const url = new URL(route.request().url())
      const response=await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})
      await route.fulfill({response})
    })
    await page.goto(`${ui}/management/apps`)
    const handle = page.getByRole('button', { name: '拖动应用 工程项目资料', exact: true })
    await handle.waitFor()
    const before = await page.locator('.application-entry').evaluateAll(nodes => nodes.map(node => Number(node.dataset.applicationId)))
    const saved = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/projects/order/'))
    await handle.dragTo(page.locator(`[data-application-id="${process.env.ERP_TEST_TARGET}"]`))
    const response = await saved
    assert.equal(response.status(), 200, await response.text())
    const expected = (await response.json()).rows.map(item => item.id)
    assert.notDeepEqual(expected, before)
    await page.reload()
    await page.getByRole('button', { name: '拖动应用 工程项目资料', exact: true }).waitFor()
    assert.deepEqual(await page.locator('.application-entry').evaluateAll(nodes => nodes.map(node => Number(node.dataset.applicationId))), expected)

    await page.goto(`${ui}/${plugin}?project_id=${process.env.ERP_TEST_TARGET}`)
    await page.getByRole('heading', { name: title, exact: true }).waitFor()
    const submitGap=await page.locator('.file-job-submit').evaluate(node=>node.getBoundingClientRect().top-node.previousElementSibling.getBoundingClientRect().bottom)
    assert.ok(submitGap>=16,'Submit must keep space even before selecting files')
    assert.equal(await page.locator('.source-files .file-manager').count(),1)
    assert.equal(await page.locator('.source-files').getByRole('button',{name:'上传文件',exact:true}).count(),0)
    await page.getByLabel('来源项目应用', { exact: true }).click()
    await page.getByRole('option', { name: '工程项目资料', exact: true }).click()
    const sourcePanel=page.locator('.source-files')
    assert.equal(await sourcePanel.getByRole('checkbox',{name:'选择根目录',exact:true}).count(),0)
    assert.equal(await sourcePanel.getByRole('button',{name:'选择此文件夹全部设计文件',exact:true}).count(),0)
    assert.equal(await sourcePanel.getByRole('checkbox',{name:'包含子文件夹',exact:true}).count(),0)
    await sourcePanel.getByRole('checkbox',{name:'选择文件夹 设计图纸',exact:true}).check()
    assert.match(await sourcePanel.locator('.manager-status').innerText(),/已选 1 个文件夹、0 个单独文件/)
    assert.equal(selectionRequests.length,0,'Checking a folder must not enumerate its files')
    assert.equal(cursorRequests.length,0,'Checking a folder must not request cursor pages')
    assert.equal(await page.getByRole('button',{name:runLabel,exact:true}).isEnabled(),true)
    await sourcePanel.locator('.folder-open').filter({hasText:'设计图纸'}).dblclick()
    await sourcePanel.getByRole('checkbox',{name:'选择文件 L.pcf',exact:true}).waitFor()
    assert.equal(await sourcePanel.getByRole('checkbox',{name:'选择文件 L.pcf',exact:true}).isChecked(),true)
    await sourcePanel.getByRole('textbox',{name:'所属单元 L.pcf',exact:true}).fill('U')
    await sourcePanel.getByRole('button',{name:'仅看已选',exact:true}).click()
    await sourcePanel.getByRole('checkbox',{name:'选择文件 Child.pcf',exact:true}).waitFor()
    assert.equal(selectionRequests.length,1)
    assert.equal(await sourcePanel.locator('.selected-files').count(),0)
    assert.equal(await sourcePanel.getByRole('textbox',{name:'所属单元 L.pcf',exact:true}).inputValue(),'U')
    await sourcePanel.getByRole('checkbox',{name:'选择文件 Child.pcf',exact:true}).click()
    await sourcePanel.getByRole('checkbox',{name:'选择文件 Child.pcf',exact:true}).waitFor({state:'hidden'})
    const fs=require('node:fs/promises'),path=require('node:path'),screenshots=path.resolve(__dirname,'../../.dev-logs/source-folders')
    await fs.mkdir(screenshots,{recursive:true});await sourcePanel.screenshot({path:path.join(screenshots,plugin+'-desktop.png')})
    assert.equal(cursorRequests.length,0)
    page.on('request',request=>{
      if(new URL(request.url()).pathname.endsWith(`/${plugin}/runs/`)){
        const body=request.postData()
        assert.match(body,/excluded_files/)
        assert.match(body,/folder_id/)
      }
    })

    const queued = page.waitForResponse(response => new URL(response.url()).pathname.endsWith(`/${plugin}/runs/`))
    await page.getByRole('button', { name: runLabel, exact: true }).click()
    const accepted = await queued
    assert.equal(accepted.status(), 200, await accepted.text())
    await page.getByRole('link', { name: download, exact: true }).waitFor()
    if (!parser) await page.getByText('资料来源：工程项目资料', { exact: true }).waitFor()
    const downloaded = page.waitForEvent('download')
    await page.getByRole('link', { name: download, exact: true }).click()
    assert.equal(await (await downloaded).failure(), null)
    assert.deepEqual(uploads, [])
    await page.setViewportSize({ width: 390, height: 844 })
    await page.locator('.workspace-heading').getByText(process.env.ERP_TEST_TARGET_NAME,{exact:true}).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1), true)
    await page.evaluate(()=>window.scrollTo(0,0))
    await page.screenshot({path:path.join(screenshots,plugin+'-mobile.png'),fullPage:true})
    if (process.env.ERP_TEST_SCREENSHOT) await page.screenshot({ path: process.env.ERP_TEST_SCREENSHOT, fullPage: true })
    assert.deepEqual(errors, [])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' })
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
