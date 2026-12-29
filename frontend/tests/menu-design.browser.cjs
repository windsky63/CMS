const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const {expandApplicationMenu}=require('./expand-application-menu.cjs');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  let page;
  try {
    const context = await browser.newContext({ viewport: { width: 1500, height: 1000 } });
    page = await context.newPage();
    const errors = [], ui = process.env.ERP_BROWSER_URL;
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.accept());
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    await page.goto(`${ui}/management/apps`);
    await page.getByRole('button', { name: '编辑应用 界面验收应用', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('textbox', { name: '应用名称', exact: true }).fill('修改后的应用名称');
    await dialog.getByRole('button', { name: '选择图标 cart', exact: true }).click();
    await dialog.getByRole('button', { name: '保存', exact: true }).click();
    await dialog.waitFor({ state: 'hidden' });
    await page.getByRole('button', { name: '编辑应用 修改后的应用名称', exact: true }).waitFor();
    assert.equal(await page.evaluate(() => {
      const rect = selector => document.querySelector(selector).getBoundingClientRect();
      const brand = rect('.management-brand'), header = rect('.app-tools-header');
      const sidebar = rect('.management-sidebar'), main = rect('.workspace');
      return Math.abs(brand.bottom - header.bottom) < 1 && Math.abs(sidebar.top - main.top) < 1
        && Math.abs(sidebar.bottom - main.bottom) < 1 && Math.abs(sidebar.right - header.left) < 1;
    }), true);
    await page.goto(`${ui}/apps/${process.env.ERP_TEST_PROJECT}/design?form=${process.env.ERP_TEST_TABLE}`);
    await page.locator('.preview-field').first().waitFor();
    await expandApplicationMenu(page);
    for (const selector of ['summary .menu-label', '.form-item .menu-label']) {
      const label = page.locator('.application-sidebar').locator(selector);
      const text = (await label.innerText()).trim();
      await label.hover();
      await page.getByRole('tooltip', { name: text, exact: true }).waitFor();
      await page.mouse.move(1200, 900);
      await page.getByRole('tooltip', { name: text, exact: true }).waitFor({ state: 'hidden' });
    }
    assert.equal(await page.evaluate(() => {
      const buttons = [...document.querySelectorAll('.application-sidebar .menu-edit')].map(el => ({
        ...Object.fromEntries(['width', 'height'].map(key => [key, el.getBoundingClientRect()[key]])),
        icon: getComputedStyle(el.querySelector('.v-icon')).fontSize,
      }));
      return buttons.length === 2 && buttons[0].width === buttons[1].width
        && buttons[0].height === buttons[1].height && buttons[0].icon === buttons[1].icon;
    }), true);
    await page.locator('.preview-field-select').first().click();
    assert.equal(await page.getByRole('button', { name: '删除字段 编号', exact: true }).count(), 0);
    assert.equal(await page.getByRole('checkbox', { name: '字段 1 唯一键', exact: true }).isDisabled(), true);
    await page.locator('.preview-field-select').nth(1).click();
    await page.locator('.preview-field-delete').click();
    assert.equal(await page.locator('.preview-field').count(), 1);
    const saved = page.waitForResponse(response => response.request().method() === 'PATCH'
      && new URL(response.url()).pathname === `/api/pipecloud/business-tables/${process.env.ERP_TEST_TABLE}/`);
    await page.getByRole('button', { name: '保存表结构', exact: true }).click();
    assert.equal((await saved).status(), 200);
    await page.goto(`${ui}/apps/${process.env.ERP_TEST_PROJECT}?form=${process.env.ERP_TEST_TABLE}`);
    await page.getByRole('button', { name: '查询记录', exact:true }).click();
    await page.getByRole('textbox', { name: '搜索文本字段', exact: true }).waitFor();
    assert.equal(await page.getByRole('combobox', { name: '个人常用查询', exact: true }).count(), 0);
    assert.equal(await page.getByRole('button', { name: '保存个人查询', exact: true }).count(), 0);
    assert.deepEqual(errors, []);
    console.log('Menu, application editing, layout, field deletion and query removal passed.');
  } finally { if (page) await page.unrouteAll({behavior:'wait'}); await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
