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
    await row.getByRole('button', { name: '详情', exact: true }).click();
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: '下载结果', exact: true }).click()]);
    const chunks = []; for await (const chunk of await download.createReadStream()) chunks.push(chunk);
    assert.match(Buffer.concat(chunks).toString('utf8'), /REAL-EXPORT-001/);
    await page.getByRole('button', { name: '关闭', exact: true }).click();
    await page.getByRole('button', { name: '定时导出', exact: true }).click();
    await page.getByRole('button', { name: '创建', exact: true }).click();
    await page.getByRole('button', { name: '我的定时任务', exact: true }).click();
    const scheduled = page.getByRole('row').filter({ hasText: '定时导出 · 浏览器订单' });
    await scheduled.getByRole('button', { name: '暂停', exact: true }).click();
    await scheduled.getByRole('button', { name: '启用', exact: true }).waitFor();
    await scheduled.getByRole('button', { name: '启用', exact: true }).click();
    await scheduled.getByRole('button', { name: '暂停', exact: true }).waitFor();
    page.on('dialog', dialog => dialog.accept());
    await scheduled.getByRole('button', { name: '删除', exact: true }).click();
    await page.getByText('暂无定时任务。', { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole('heading', { name: '任务中心', exact: true }).waitFor({ state: 'visible' });
    assert.deepEqual(errors, []);
    console.log('Real export job, subprocess worker, result download and schedule controls passed.');
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
