const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const {expandApplicationMenu}=require('./expand-application-menu.cjs');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  let page;
  try {
    const context = await browser.newContext({ viewport: { width: 1400, height: 1000 } });
    page = await context.newPage();
    const ui = process.env.ERP_BROWSER_URL, errors = [];
    let rejectNext = false;
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.accept());
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.route('**/api/pipecloud/**', async route => {
      const request = route.request(), url = new URL(request.url());
      if (rejectNext && request.method() === 'PATCH' && url.pathname.endsWith('/application/')) {
        rejectNext = false;
        return route.fulfill({ status: 400, json: { error: '菜单已更新，请刷新后重试' } });
      }
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    const app = process.env.ERP_TEST_PROJECT, form = process.env.ERP_TEST_TABLE;
    await page.goto(`${ui}/apps/${app}/design?form=${form}`);
    const row = id => page.locator(`details[data-node-id="${id}"] > summary, .form-item[data-node-id="${id}"]`);
    await row('one').waitFor();
    await expandApplicationMenu(page);
    await row('form').waitFor();
    const geometry = await page.evaluate(() => {
      const rect = id => {
        const node = document.querySelector(`[data-node-id="${id}"]`);
        const row = node.matches('details') ? node.querySelector(':scope > summary') : node;
        return { left: row.getBoundingClientRect().left, icon: row.querySelector('svg').getBoundingClientRect().left,
          action: row.querySelector('.menu-edit').getBoundingClientRect().right };
      };
      return Object.fromEntries(['one','form','sub','three','four','other'].map(id => [id, rect(id)]));
    });
    assert.equal(geometry.form.icon, geometry.sub.icon);
    assert.equal(geometry.form.icon, geometry.four.icon);
    assert.equal(geometry.form.left, geometry.four.left);
    assert.equal(geometry.form.icon - geometry.one.icon, 20);
    assert.equal(geometry.three.icon - geometry.sub.icon, 20);
    assert.equal(geometry.form.action, geometry.sub.action);
    await page.getByRole('button', { name: '设置表单 测试', exact: true }).click();
    const dialog = page.getByRole('dialog');
    assert.equal(await dialog.getByText('此处修改菜单名称和所在分组；表单名称在表单设计中修改。', { exact: true }).count(), 0);
    await dialog.getByRole('button', { name: '取消', exact: true }).click();
    async function move(source, target, position, status = 200) {
      const targetBox = await row(target).boundingBox();
      const saved = page.waitForResponse(response => response.request().method() === 'PATCH'
        && new URL(response.url()).pathname === `/api/pipecloud/projects/${app}/application/`);
      await row(source).dragTo(row(target), { targetPosition: { x: targetBox.width / 2,
        y: position === 'before' ? 2 : position === 'after' ? targetBox.height - 2 : targetBox.height / 2 } });
      const response = await saved;
      assert.equal(response.status(), status);
      await page.waitForFunction(() => !document.querySelector('.application-sidebar [draggable="false"].menu-row'));
      return response.json();
    }
    let result = await move('form', 'sub', 'after');
    assert.deepEqual(result.nodes[0].children.map(node => node.id), ['sub', 'form', 'four']);
    result = await move('four', 'sub', 'inside');
    assert.deepEqual(result.nodes[0].children[0].children.map(node => node.id), ['three','four']);
    result = await move('sub', 'other', 'inside');
    assert.equal(result.nodes[1].children[0].id, 'sub');
    assert.deepEqual(result.nodes[0].children.map(node => node.id), ['form']);
    const before = await row('form').getAttribute('data-node-id');
    rejectNext = true;
    await move('form', 'other', 'after', 400);
    await page.getByRole('alert').filter({hasText:'菜单已更新，请刷新后重试'}).waitFor();
    assert.equal(await page.locator('[data-node-id="one"] > .menu-tree > .form-item').getAttribute('data-node-id'), before);
    await page.reload();
    await row('other').waitFor();
    await expandApplicationMenu(page);
    await page.locator('[data-node-id="other"] [data-node-id="sub"] [data-node-id="four"]').waitFor();
    await page.goto(`${ui}/apps/${app}?form=${form}`);
    await row('one').waitFor();
    await expandApplicationMenu(page);
    await row('form').waitFor();
    assert.equal(await row('form').getAttribute('draggable'), 'false');
    assert.deepEqual(errors, []);
    console.log('Hierarchy indentation, drag order, nesting, persistence and conflict handling passed.');
  } finally { if (page) await page.unrouteAll({behavior:'wait'}); await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
