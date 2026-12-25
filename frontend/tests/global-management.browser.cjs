const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  const ui = process.env.ERP_BROWSER_URL;
  async function open(session) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await context.addCookies([{ name: 'sessionid', value: session, domain: new URL(ui).hostname, path: '/' }]);
    const page = await context.newPage();
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    return { context, page };
  }
  try {
    const { context, page } = await open(process.env.ERP_TEST_SESSION);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(`${ui}/management/directory`);
    await page.getByRole('button', { name: '新增部门', exact: true }).waitFor();
    assert.equal(await page.locator('#directory-application').count(), 0);
    await page.getByRole('tab', { name: '字典', exact: true }).click();
    await page.getByRole('button', { name: '新增字典', exact: true }).click();
    assert.equal(await page.locator('#dictionary-scope').count(), 0);
    await page.getByRole('dialog').getByRole('button', { name: '取消', exact: true }).click();
    await page.goto(`${ui}/management/files`);
    await page.getByRole('button', { name: '回收站设置', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('spinbutton', { name: '保留天数', exact: true }).fill('45');
    const saved = page.waitForResponse(response => response.url().includes('/files/retention/') && response.request().method() === 'PATCH');
    await dialog.getByRole('button', { name: '保存设置', exact: true }).click();
    assert.equal((await saved).status(), 200);
    await dialog.waitFor({ state: 'hidden' });
    await page.goto(`${ui}/management/plugins`);
    const card = page.locator('.plugin-card.selected').first();
    await card.waitFor();
    const active = await card.locator('.plugin-activation .v-switch__track').evaluate(element => getComputedStyle(element).backgroundColor);
    const channels = active.match(/[\d.]+/g).slice(0, 3).map(Number);
    assert.ok(Math.max(...channels) - Math.min(...channels) > 40, `Active switch needs a distinct color: ${active}`);
    assert.equal(await card.locator('.plugin-activation .v-switch__track').evaluate(element => getComputedStyle(element).opacity), '1');
    await page.goto(`${ui}/management/roles`);
    await page.getByRole('cell', { name: '全部应用（含新建应用）', exact: true }).waitFor();
    await page.unrouteAll({ behavior: 'wait' });
    await context.close();
    const daily = await open(process.env.ERP_DAILY_SESSION);
    await daily.page.goto(`${ui}/management/directory`);
    await daily.page.getByRole('button', { name: '新增部门', exact: true }).waitFor();
    assert.equal(await daily.page.locator('#directory-application').count(), 0);
    await daily.page.goto(`${ui}/management/files`);
    await daily.page.getByRole('heading', { name: '文件中心', exact: true }).waitFor();
    assert.equal(await daily.page.getByRole('button', { name: '回收站设置', exact: true }).count(), 0);
    assert.deepEqual(errors, []);
    await daily.page.unrouteAll({ behavior: 'wait' });
    await daily.context.close();
    console.log('Global management UI, retention settings, preset access and activation color passed.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
