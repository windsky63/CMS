const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? { executablePath: process.env.ERP_BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext({ viewport: { width: 1365, height: 900 } });
    const page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL;
    const requests = []
    page.on('request', request => requests.push(new URL(request.url())))
    page.on('pageerror', error => errors.push(error.message));
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.addInitScript(id => localStorage.setItem('erp.selectedProjectId', id), process.env.ERP_TEST_PROJECT);
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      const response = await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` });
      await route.fulfill({ response });
    });
    page.setDefaultTimeout(8000)
    const button = (name,scope=page) => scope.getByRole('button',{name,exact:true})
    const row = code => page.getByRole('row').filter({hasText:code})
    const dialog = page.getByRole('alertdialog')
    const bin = button('回收站')
    const openDesign = async () => {
      await button('设计字段与关联').click()
      await page.getByText('启用回收站',{exact:true}).click()
    }
    const save = async () => {
      const saved = page.waitForResponse(r=>r.request().method()==='PATCH' && r.url().includes('business-tables/'))
      await button('保存表结构').click()
      const response = await saved
      assert.equal(response.status(),200,await response.text())
      await button('保存表结构').waitFor({state:'hidden'})
    }
    await page.goto(ui+'/tables')
    await row('FIRST').waitFor()
    assert.equal(await bin.count(),0)
    await button('删除',row('FIRST')).click()
    await dialog.getByText(/无法恢复/).waitFor()
    await button('取消',dialog).click()
    await button('删除',row('FIRST')).click()
    requests.length = 0
    await button('永久删除',dialog).click()
    await row('FIRST').waitFor({state:'hidden'})
    const reads = requests.filter(url => url.pathname.endsWith('/query/'))
    assert.equal(reads.length, 1)
    assert.ok(reads[0].searchParams.get('runtime')?.length > 10)
    assert.ok(!requests.some(url => /\/(business-tables|capabilities|dictionaries)\/$/.test(url.pathname)))
    await openDesign()
    await save()
    await button('删除',row('SECOND')).click()
    await button('移入回收站',dialog).click()
    await row('SECOND').waitFor({state:'hidden'})
    await bin.click()
    await row('SECOND').waitFor()
    assert.equal(await page.getByRole('dialog').count(),0)
    await button('恢复',row('SECOND')).click()
    await page.getByText('回收站为空').waitFor()
    await button('返回列表').click()
    await row('SECOND').waitFor()
    await page.locator('.builder-panel thead input[type=checkbox]').first().check({force:true})
    await button('批量删除').click()
    await dialog.getByText(/2 条记录/).waitFor()
    await button('移入回收站',dialog).click()
    await row('SECOND').waitFor({state:'hidden'})
    await openDesign()
    await page.getByText(/回收站中有 2 条记录/).waitFor()
    await button('取消',page.getByRole('dialog').last()).click()
    await button('保留记录').waitFor({state:'hidden'})
    assert.equal(await page.locator('.builder-form-section input[type=checkbox]').isChecked(),true)
    await page.getByText('启用回收站',{exact:true}).click()
    await button('保留记录').click()
    await save()
    await bin.waitFor({state:'hidden'})
    await openDesign()
    await save()
    await bin.click()
    await row('SECOND').waitFor()
    await button('返回列表').click()
    await openDesign()
    await button('清空回收站').click()
    await page.getByText(/保存后将清空回收站/).waitFor()
    await save()
    await bin.waitFor({state:'hidden'})
    assert.deepEqual(errors,[])
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
