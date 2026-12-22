const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? { executablePath: process.env.ERP_BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext(), page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL;
    page.on('pageerror', error => errors.push(error.message));
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.addInitScript(id => localStorage.setItem('erp.selectedProjectId', id), process.env.ERP_TEST_PROJECT);
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    const appList = page.waitForResponse(response => new URL(response.url()).pathname === '/api/pipecloud/projects/');
    await page.goto(`${ui}/tables`); assert.equal((await appList).status(), 200);
    await page.getByRole('button', { name: '新增记录', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('textbox', { name: '编号', exact: true }).fill('NATIVE-001');
    await dialog.getByRole('spinbutton', { name: 'integer', exact: true }).fill('9223372036854775807');
    await dialog.getByRole('spinbutton', { name: 'money', exact: true }).fill('12.30');
    await dialog.getByLabel('datetime', { exact: true }).fill('2026-12-17T15:30');
    await dialog.getByRole('combobox', { name: 'enum', exact: true }).press('ArrowDown');
    await page.getByRole('option', { name: '新建', exact: true }).click();
    await dialog.getByRole('textbox', { name: 'json', exact: true }).fill('{bad');
    await dialog.getByRole('button', { name: '保存记录', exact: true }).click();
    await dialog.getByText('请先修正 JSON 字段格式', { exact: true }).waitFor();
    await dialog.getByRole('textbox', { name: 'json', exact: true }).fill('{"ready":true}');
    await dialog.locator('input[type=file]').setInputFiles({ name: 'native.txt', mimeType: 'text/plain', buffer: Buffer.from('native attachment') });
    await dialog.getByRole('button', { name: '上传', exact: true }).click();
    await dialog.getByRole('link', { name: 'native.txt', exact: true }).waitFor();
    await dialog.getByRole('button', { name: '保存记录', exact: true }).click();
    const row = page.getByRole('row').filter({ hasText: 'NATIVE-001' });
    await row.getByRole('button', { name: '编辑', exact: true }).click();
    assert.equal(await dialog.getByRole('spinbutton', { name: 'integer', exact: true }).inputValue(), '9223372036854775807');
    assert.equal(JSON.parse(await dialog.getByRole('textbox', { name: 'json', exact: true }).inputValue()).ready, true);
    const [download] = await Promise.all([page.waitForEvent('download'), dialog.getByRole('link', { name: 'native.txt', exact: true }).click()]);
    const chunks = []; for await (const chunk of await download.createReadStream()) chunks.push(chunk);
    assert.equal(Buffer.concat(chunks).toString(), 'native attachment');
    assert.deepEqual(errors, []);
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
