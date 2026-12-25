const { chromium, request } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const backend = process.env.ERP_TEST_BACKEND;
  const ui = process.env.ERP_BROWSER_URL;
  const outside = await request.newContext({ baseURL: backend });
  try {
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${backend}${url.pathname}${url.search}` }) });
    });
    await page.goto(`${ui}/management/open-api`);
    await page.getByRole('heading', { name: '开放接口', exact: true }).waitFor();
    await page.locator('a[href="/management/open-api"]').waitFor();

    async function select(dialog, label, option) {
      await dialog.getByRole('combobox', { name: label, exact: true }).press('ArrowDown');
      await page.getByRole('option', { name: option, exact: true }).click();
      await dialog.getByText('创建接口密钥', { exact: true }).click();
    }
    async function create(name, temporary) {
      await page.getByRole('button', { name: '创建密钥', exact: true }).click();
      const dialog = page.getByRole('dialog').filter({ hasText: '创建接口密钥' });
      await dialog.getByRole('textbox', { name: '密钥名称', exact: true }).fill(name);
      await select(dialog, '调用账户', 'integration');
      await select(dialog, '密钥类型', temporary ? '临时密钥' : '永久密钥');
      if (temporary) await dialog.getByLabel('到期时间（本地时间）', { exact: true }).fill('2099-01-01T12:00');
      else assert.equal(await dialog.getByLabel('到期时间（本地时间）', { exact: true }).count(), 0);
      await select(dialog, '选择应用', 'Authorized application');
      await select(dialog, '选择表单', 'Authorized table');
      await dialog.getByRole('button', { name: '添加授权表单', exact: true }).click();
      const saved = page.waitForResponse(response => response.url().endsWith('/open-api/keys/') && response.request().method() === 'POST');
      await dialog.getByRole('button', { name: '生成密钥', exact: true }).click();
      assert.equal((await saved).status(), 200);
      const secretDialog = page.getByRole('dialog').filter({ hasText: '密钥已生成，请保存' });
      await secretDialog.waitFor();
      const token = await secretDialog.getByRole('textbox', { name: '完整密钥', exact: true }).inputValue();
      assert.ok(token.startsWith('cms_'));
      await secretDialog.getByRole('button', { name: '验证调用', exact: true }).click();
      await secretDialog.getByText(/验证通过：HTTP 200/).waitFor();
      await secretDialog.getByRole('button', { name: '已保存，关闭', exact: true }).click();
      await secretDialog.waitFor({ state: 'hidden' });
      assert.equal(await page.getByRole('textbox', { name: '完整密钥', exact: true }).count(), 0);
      return token;
    }
    const permanent = await create('Browser permanent', false);
    let response = await outside.get('/api/pipecloud/open-api/v1/applications/', { headers: { Authorization: `Bearer ${permanent}` } });
    assert.equal(response.status(), 200);
    const appId = (await response.json()).applications[0].id;
    response = await outside.get(`/api/pipecloud/open-api/v1/applications/${appId}/tables/`, { headers: { Authorization: `Bearer ${permanent}` } });
    const tableId = (await response.json()).tables[0].id;
    const queryPath = `/api/pipecloud/open-api/v1/applications/${appId}/tables/${tableId}/query/`;
    response = await outside.post(queryPath, { headers: { Authorization: `Bearer ${permanent}` }, data: { page_size: 2 } });
    assert.equal(response.status(), 200);
    assert.equal((await response.json()).rows.length, 2);
    assert.equal((await outside.storageState()).cookies.length, 0);
    assert.equal((await outside.get('/api/pipecloud/projects/', { headers: { Authorization: `Bearer ${permanent}` } })).status(), 401);

    const row = page.locator('[data-key-name="Browser permanent"]');
    async function change(name) {
      await row.getByRole('button', { name, exact: true }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByRole('button', { name: '确认', exact: true }).click();
      await dialog.waitFor({ state: 'hidden' });
    }
    await change('停用');
    assert.equal((await outside.post(queryPath, { headers: { Authorization: `Bearer ${permanent}` }, data: {} })).status(), 401);
    await change('启用');
    assert.equal((await outside.post(queryPath, { headers: { Authorization: `Bearer ${permanent}` }, data: {} })).status(), 200);
    await change('撤销');
    assert.equal((await outside.post(queryPath, { headers: { Authorization: `Bearer ${permanent}` }, data: {} })).status(), 401);
    await create('Browser temporary', true);
    await page.getByRole('tab', { name: '接口文档', exact: true }).click();
    await page.getByRole('button', { name: '下载 OpenAPI 文档', exact: true }).waitFor();
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: '下载 OpenAPI 文档', exact: true }).click();
    assert.equal((await download).suggestedFilename(), 'cms-openapi.json');
    const refreshed = page.waitForResponse(response => response.url().endsWith('/open-api/audit/'));
    await page.getByRole('button', { name: '刷新', exact: true }).click();
    await refreshed;
    await page.getByRole('tab', { name: '调用记录', exact: true }).click();
    await page.locator('tbody tr').filter({ hasText: 'Browser temporary' }).filter({ hasText: '查询记录' }).first().waitFor();
    assert.deepEqual(errors, []);
    console.log('Both key types, admin management, credential isolation, real external HTTP queries, revoke and OpenAPI download passed.');
    await page.unrouteAll({ behavior: 'wait' });
  } finally {
    await outside.dispose();
    await context.close();
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
