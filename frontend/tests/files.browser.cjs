const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? { executablePath: process.env.ERP_BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext({ viewport: { width: 1365, height: 900 } });
    const ui = process.env.ERP_BROWSER_URL, backend = process.env.ERP_TEST_BACKEND;
    const page = await context.newPage(), errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.addInitScript(id => localStorage.setItem('erp.selectedProjectId', id), process.env.ERP_TEST_PROJECT);
    // Forward to the live test server. No API response or file content is mocked.
    await page.route('**/api/pipecloud/**', async route => {
      const source = new URL(route.request().url());
      const response = await route.fetch({ url: `${backend}${source.pathname}${source.search}` });
      await route.fulfill({ response });
    });
    const applicationList = page.waitForResponse(response => new URL(response.url()).pathname === '/api/pipecloud/projects/' && response.request().method() === 'GET');
    await page.goto(`${ui}/files`);
    await page.waitForURL('**/management/files');
    const applicationResponse = await applicationList;
    assert.equal(applicationResponse.status(), 200); await applicationResponse.finished();
    await page.getByRole('button', { name: '上传文件', exact: true }).click();
    await page.locator('input[type=file]').setInputFiles({ name: 'browser-check.txt', mimeType: 'text/plain', buffer: Buffer.from('first real upload') });
    await page.getByRole('button', { name: '上传', exact: true }).click();
    const row = page.getByRole('row').filter({ hasText: 'browser-check.txt' });
    await row.waitFor();
    await row.getByRole('button', { name: '上传新版', exact: true }).click();
    await page.locator('input[type=file]').setInputFiles({ name: 'browser-check-v2.txt', mimeType: 'text/plain', buffer: Buffer.from('second real upload') });
    await page.getByRole('button', { name: '上传', exact: true }).click();
    const updated = page.getByRole('row').filter({ hasText: 'browser-check-v2.txt' });
    await updated.waitFor();
    async function downloadText(link) {
      const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
      const chunks = [];
      for await (const chunk of await download.createReadStream()) chunks.push(chunk);
      return Buffer.concat(chunks).toString();
    }
    assert.equal(await downloadText(updated.getByRole('link', { name: '下载', exact: true })), 'second real upload');
    await updated.getByRole('button', { name: '版本', exact: true }).click();
    const old = page.getByRole('dialog').getByRole('row').filter({ hasText: 'browser-check.txt' });
    assert.equal(await downloadText(old.getByRole('link', { name: '下载' })), 'first real upload');
    await page.getByRole('button', { name: '关闭', exact: true }).click();
    page.on('dialog', dialog => dialog.accept());
    await updated.getByRole('button', { name: '删除', exact: true }).click();
    await page.getByText('暂无文件', { exact: true }).waitFor();
    await page.getByLabel('回收站', { exact: true }).check();
    await page.getByRole('button', { name: '恢复', exact: true }).click();
    await page.getByText('回收站为空', { exact: true }).waitFor();
    await page.getByLabel('回收站', { exact: true }).uncheck();
    await page.getByRole('row').filter({ hasText: 'browser-check-v2.txt' }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.getByRole('button', { name: '上传文件', exact: true }).isVisible(), true);
    assert.deepEqual(errors, []);
    console.log('Real file upload, versions, downloads, trash and restoration passed.');
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
