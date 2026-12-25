const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ERP_BROWSER_EXECUTABLE });
  const ui = process.env.ERP_BROWSER_URL;
  try {
    const context = await browser.newContext({ viewport: { width: 1200, height: 1000 } });
    await context.addCookies([{ name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/' }]);
    const page = await context.newPage(), errors = [];
    let saves = 0;
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith('/projects/order/') && route.request().method() === 'POST') saves++;
      await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})});
    });
    await page.goto(`${ui}/management/apps`);
    const entries = page.locator('.application-entry');
    await entries.nth(11).waitFor();
    const order = () => entries.evaluateAll(nodes => nodes.map(node => Number(node.dataset.applicationId)));
    const initial = await order();
    const start = async () => {
      const transfer = await page.evaluateHandle(() => new DataTransfer());
      await entries.first().locator('.application-drag-handle').dispatchEvent('dragstart',{dataTransfer:transfer});
      return transfer;
    };
    let transfer = await start();
    await entries.nth(7).dispatchEvent('dragover',{dataTransfer:transfer});
    assert.deepEqual(await order(),[...initial.slice(1,8),initial[0],...initial.slice(8)]);
    assert.equal(await entries.nth(7).evaluate(node => node.classList.contains('is-dragging')),true);
    assert.equal(saves,0,'Preview must not save');
    // Repeated hover stays at the same physical slot, including across grid rows.
    await entries.nth(7).dispatchEvent('dragover',{dataTransfer:transfer});
    assert.equal((await order())[7],initial[0]);
    await entries.nth(7).locator('.application-drag-handle').dispatchEvent('dragend',{dataTransfer:transfer});
    assert.deepEqual(await order(),initial);
    assert.equal(saves,0,'Cancellation must not save');
    transfer = await start();
    await entries.nth(7).dispatchEvent('dragover',{dataTransfer:transfer});
    const saved = page.waitForResponse(r => r.url().includes('/projects/order/') && r.request().method() === 'POST');
    await entries.nth(7).dispatchEvent('drop',{dataTransfer:transfer});
    assert.equal((await saved).status(),200);
    assert.equal(saves,1);
    const expected = [...initial.slice(1,8),initial[0],...initial.slice(8)];
    await page.reload();
    await entries.nth(11).waitFor();
    assert.deepEqual(await order(),expected);
    await entries.nth(7).getByRole('button',{name:'编辑应用 Preview 00',exact:true}).click();
    const picker = page.locator('.app-icon-grid');
    await picker.waitFor();
    const svgs = await picker.locator('svg').evaluateAll(nodes => nodes.map(node => node.innerHTML));
    assert.equal(new Set(svgs).size,svgs.length);
    assert.equal(await picker.locator('button.chosen').count(),1,'Saved alias keeps selected state');
    assert.deepEqual(errors,[]);
    await page.unrouteAll({behavior:'wait'});
    await context.close();
    console.log('Application drag preview, stable hover, cancel, persistence and icon aliases passed.');
  } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1;});
