const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? { executablePath: process.env.ERP_BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext({ viewport: { width: 1365, height: 900 } });
    const page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL;
    page.on('pageerror', error => errors.push(error.message));
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.addInitScript(id => localStorage.setItem('erp.selectedProjectId', id), process.env.ERP_TEST_PROJECT);
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      const response = await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` });
      await route.fulfill({ response });
    });
    const applicationList = page.waitForResponse(response => new URL(response.url()).pathname === '/api/pipecloud/projects/');
    await page.goto(`${ui}/tables`);
    const appResponse = await applicationList; assert.equal(appResponse.status(), 200); await appResponse.finished();
    await page.getByRole('button', { name: '导出', exact: true }).click();
    await page.getByText('导出 CSV', { exact: true }).click();
    await page.getByText('导出已提交，可在后台管理的任务中心查看进度和下载结果。', { exact: true }).waitFor();
    await page.getByRole('button', { name: /个人菜单/ }).click();
    await page.getByText('后台管理', { exact: true }).click();
    await page.getByRole('link', { name: '任务中心', exact: true }).click();
    await page.waitForURL('**/management/tasks');
    const row = page.getByRole('row').filter({ hasText: '导出 · 浏览器订单' });
    await row.locator('.v-chip').getByText('已完成', { exact: true }).waitFor({ timeout: 30000 });
    // Simulate a running task and reject its next poll, then retry against the real server.
    let calls=0
    const taskRoute='**/platform/jobs/*/?**'
    const interrupt=async route=>{
      const url=new URL(route.request().url())
      if(!/\/jobs\/\d+\/$/.test(url.pathname))return route.fallback()
      if(++calls===2)return route.fulfill({status:400,json:{error:'任务刷新测试'}})
      const response=await route.fetch({url:process.env.ERP_TEST_BACKEND+url.pathname+url.search})
      const body=await response.json()
      body.job.status='running'
      return route.fulfill({json:body})
    }
    await page.route(taskRoute,interrupt)
    await row.getByRole('button', { name: '详情', exact: true }).click();
    const details=page.getByRole('dialog')
    await details.getByText(/任务刷新测试/).waitFor({timeout:12000})
    await page.unroute(taskRoute,interrupt)
    await details.getByRole('button',{name:'重试'}).click()
    await details.getByText(/任务刷新测试/).waitFor({state:'hidden'})
    await details.getByText(/已完成.*已尝试/).waitFor({timeout:6000})
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: '下载结果', exact: true }).click()]);
    const chunks = []; for await (const chunk of await download.createReadStream()) chunks.push(chunk);
    assert.match(Buffer.concat(chunks).toString('utf8'), /REAL-EXPORT-001/);
    await page.getByRole('button', { name: '关闭', exact: true }).click();
    await page.getByRole('button', { name: '定时导出', exact: true }).click();
    let failRefresh = true
    await page.route('**/platform/jobs/schedules/?**', async route => {
      if (route.request().method() !== 'GET' || !failRefresh) return route.fallback()
      failRefresh = false
      await route.fulfill({status:400,json:{error:'刷新失败测试'}})
    })
    await page.getByRole('button', { name: '创建', exact: true }).click();
    const warning = page.getByText(/保存已完成，数据刷新失败/)
    await warning.waitFor()
    assert.ok(await page.getByRole('button',{name:'定时导出',exact:true}).isDisabled())
    await page.locator('[data-tour="refresh-tasks"]').click()
    await warning.waitFor({state:'hidden'})
    await page.getByRole('button', { name: '我的定时任务', exact: true }).click();
    await page.waitForFunction(()=>{
      const rect=document.querySelector('.action-sheet')?.getBoundingClientRect()
      return rect&&Math.abs(rect.right-innerWidth)<2&&Math.abs(rect.height-innerHeight)<2
    },null,{timeout:4000})
    const scheduled = page.getByRole('row').filter({ hasText: '定时导出 · 浏览器订单' });
    await scheduled.getByRole('button', { name: '暂停', exact: true }).click();
    await scheduled.getByRole('button', { name: '启用', exact: true }).waitFor();
    await scheduled.getByRole('button', { name: '启用', exact: true }).click();
    await scheduled.getByRole('button', { name: '暂停', exact: true }).waitFor();
    page.on('dialog', dialog => dialog.accept());
    await scheduled.getByRole('button', { name: '删除', exact: true }).click();
    await page.getByText('暂无定时任务。', { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForFunction(()=>{
      const rect=document.querySelector('.action-sheet')?.getBoundingClientRect()
      return rect&&Math.abs(rect.width-innerWidth)<2&&Math.abs(rect.height-innerHeight)<2
    },null,{timeout:4000})
    await page.locator('.action-sheet').getByRole('button',{name:'关闭'}).click()
    await page.getByRole('heading', { name: '任务中心', exact: true }).waitFor({ state: 'visible' });
    assert.deepEqual(errors, []);
    console.log('Real export job, subprocess worker, result download and schedule controls passed.');
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
