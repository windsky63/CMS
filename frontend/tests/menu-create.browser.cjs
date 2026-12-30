const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const {expandApplicationMenu}=require('./expand-application-menu.cjs');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  let page;
  try {
    const context = await browser.newContext({ viewport: { width: 1400, height: 1000 } });
    page = await context.newPage();
    // Reproduce the API surface of an HTTP intranet origin on the localhost test server.
    await page.addInitScript(() => Object.defineProperty(crypto,'randomUUID',{value:undefined}));
    const ui = process.env.ERP_BROWSER_URL, app = process.env.ERP_TEST_PROJECT;
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    page.on('dialog', dialog => dialog.accept());
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    await page.goto(`${ui}/apps/${app}/design?form=${process.env.ERP_TEST_TABLE}`);
    await page.locator('.preview-field').waitFor();
    await expandApplicationMenu(page);
    await page.evaluate(() => {
      window.misplacedCreatedNode = false;
      const observer = new MutationObserver(() => {
        for (const row of document.querySelectorAll('.application-sidebar .form-item')) {
          if (row.querySelector('.menu-label')?.textContent.trim() === '新建子表单'
              && !row.closest('details[data-node-id="one"]')) window.misplacedCreatedNode = true;
        }
      });
      observer.observe(document.querySelector('.application-sidebar'), { childList: true, subtree: true });
    });
    for (const [action, name] of [['新建层级','新建子分组'],['新增看板','新建子看板'],['新建表单','新建子表单']]) {
      await page.getByRole('button', { name: '新增分组或表单', exact: true }).click();
      await page.getByRole('listitem').filter({ hasText: action }).click();
      if (action === '新建表单') await page.locator('.form-choice').filter({ has: page.locator('strong', { hasText: /^新建$/ }) }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByRole('textbox', { name: '名称', exact: true }).fill(name);
      await dialog.getByRole('combobox', { name: '上级层级', exact: true }).locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();
      await page.getByRole('option', { name: '测试1', exact: true }).click();
      const saved = page.waitForResponse(response => response.request().method() === 'PATCH'
        && new URL(response.url()).pathname === `/api/pipecloud/projects/${app}/application/`);
      await dialog.getByRole('button', { name: action === '新建表单' ? '创建并设计' : '保存', exact: true }).click();
      const response = await saved;
      assert.equal(response.status(), 200);
      const menu = await response.json();
      assert.equal(menu.nodes.length, 2);
      const children = menu.nodes[0].children;
      if (action === '新建层级') assert.equal(children.at(-1).name, name);
      else assert.equal(children.findIndex(item=>item.name===name), children.findIndex(item=>item.kind==='group')-1);
      await dialog.waitFor({ state: 'hidden' });
      if (action === '新增看板') await page.waitForURL(url => url.searchParams.get('tab') === 'dashboard');
      await page.locator('[data-node-id="one"]').getByText(name, { exact: true }).waitFor();
      if (action !== '新建层级') {
        const leaf = await page.locator('[data-node-id="one"] .form-item').filter({hasText:name}).boundingBox();
        const group = await page.locator('[data-node-id="one"] details > summary').filter({hasText:'新建子分组'}).boundingBox();
        assert.ok(leaf.y + leaf.height <= group.y, 'new leaves must appear before sibling groups');
      }
    }
    assert.equal(await page.evaluate(() => window.misplacedCreatedNode), false, 'new forms must appear under the selected parent immediately');
    await page.reload();
    await page.locator('[data-node-id="one"] > summary').waitFor();
    await expandApplicationMenu(page);
    await page.locator('[data-node-id="one"]').getByText('新建子表单', { exact: true }).waitFor();
    assert.deepEqual(await page.locator('.menu-tree-root > details').evaluateAll(nodes => nodes.map(node => node.dataset.nodeId)), ['one','other']);
    console.log('New dashboards and forms appear after sibling leaves and before child groups.');
  } finally { if (page) await page.unrouteAll({behavior:'wait'}); await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
