const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? { executablePath: process.env.ERP_BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext(), page = await context.newPage(), ui = process.env.ERP_BROWSER_URL, errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await context.addCookies([{ name: 'sessionid', value: process.env.ERP_TEST_SESSION, domain: new URL(ui).hostname, path: '/' }]);
    await page.addInitScript(id => localStorage.setItem('erp.selectedProjectId', id), process.env.ERP_TEST_PROJECT);
    await page.route('**/api/pipecloud/**', async route => {
      const url = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: `${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}` }) });
    });
    const apps = page.waitForResponse(response => new URL(response.url()).pathname === '/api/pipecloud/projects/');
    await page.goto(`${ui}/tables`); assert.equal((await apps).status(), 200);
    await page.getByRole('button', { name: '导入', exact: true }).click();
    const dialog = page.getByRole('dialog');
    const bulk=process.env.ERP_TEST_BULK==='1',errorsOnly=process.env.ERP_TEST_IMPORT_ERRORS==='1';
    assert.equal(await dialog.getByRole('button',{name:/新增或更新数据/}).isDisabled(),true);
    if(!bulk&&!errorsOnly){
      const downloadPromise=page.waitForEvent('download');
      await dialog.getByRole('button',{name:'下载标准模板',exact:true}).click();
      const download=await downloadPromise,ExcelJS=require('exceljs'),workbook=new ExcelJS.Workbook();
      await workbook.xlsx.readFile(await download.path());
      assert.equal(workbook.worksheets[0].getCell('A1').value,'编号');
      const fs=require('node:fs/promises'),path=require('node:path'),screenshots=path.resolve(__dirname,'../../.dev-logs/date-import');
      await fs.mkdir(screenshots,{recursive:true});await dialog.locator('.v-card-text').evaluate(node=>node.scrollTop=0);await dialog.screenshot({path:path.join(screenshots,'import-upload.png')});
    }
    if(bulk)await dialog.getByRole('checkbox',{name:'后台预检与分批导入（最多 10000 行）',exact:true}).check();
    const content=errorsOnly?'编号\nDUPLICATE\nDUPLICATE\n':bulk?'编号\n'+Array.from({length:201},(_,index)=>`BULK-${index}`).join('\n'):'编号\nIMPORTED-001\n';
    await dialog.locator('input[type=file]').setInputFiles({ name: 'import.csv', mimeType: 'text/csv', buffer: Buffer.from(content) });
    await dialog.getByRole('button', { name: '读取文件', exact: true }).click();
    await dialog.locator('.import-preview').waitFor();
    await dialog.getByRole('button', { name: '预检', exact: true }).click();
    if(errorsOnly){
      await dialog.getByText('请修正以下问题后重新校验',{exact:true}).waitFor();
      await dialog.getByRole('link',{name:'下载错误报告',exact:true}).waitFor();
      assert.equal(await dialog.getByRole('button',{name:'确认导入',exact:true}).count(),0);
      await dialog.getByRole('button',{name:'上一步',exact:true}).click();
      await dialog.locator('.import-mapping-row .v-field__clearable').click();
      assert.equal(await dialog.getByRole('button',{name:'预检',exact:true}).isDisabled(),true);
      await dialog.getByRole('button',{name:'上一步',exact:true}).click();
      await dialog.locator('input[type=file]').setInputFiles({name:'fixed.csv',mimeType:'text/csv',buffer:Buffer.from('编号\nFIXED-001\n')});
      await dialog.getByRole('button',{name:'读取文件',exact:true}).click();
      await dialog.getByRole('button',{name:'预检',exact:true}).click();
      await dialog.getByText('数据校验通过',{exact:true}).waitFor();
      assert.deepEqual(errors,[]);return;
    }
    if(!bulk){await dialog.getByRole('button', { name: '确认导入', exact: true }).click();
    await dialog.getByText('导入已提交，请到后台管理的任务中心查看执行结果。', { exact: true }).waitFor();}
    else await dialog.getByText('后台预检已提交，请在任务中心查看结果，通过后点击确认分批导入。',{exact:true}).waitFor();
    await dialog.getByRole('tab',{name:'导入记录',exact:true}).click();
    await dialog.locator('.import-history tbody tr').filter({hasText:bulk?'批量导入预检':'导入 · 浏览器订单'}).waitFor();
    await dialog.getByRole('button', { name: '关闭', exact: true }).click();
    await page.goto(`${ui}/management/tasks`);
    if(bulk){
      const preflight=page.getByRole('row').filter({hasText:'批量导入预检'});
      await preflight.locator('.v-chip').getByText('已完成',{exact:true}).waitFor({timeout:60000});
      await preflight.getByRole('button',{name:'详情',exact:true}).click();
      page.on('dialog',dialog=>dialog.accept());
      await page.getByRole('button',{name:'确认分批导入',exact:true}).click();
    }
    const row = page.getByRole('row').filter({ hasText: bulk?'分批导入记录':'导入 · 浏览器订单' });
    await row.locator('.v-chip').getByText('已完成', { exact: true }).waitFor({ timeout: 30000 });
    await row.getByRole('button', { name: '详情', exact: true }).click();
    await page.getByText(`导入完成：新增 ${bulk?201:1} · 更新 0 · 跳过 0`, { exact: true }).waitFor();
    await page.goto(`${ui}/tables`);
    await page.getByRole('row').filter({ hasText: bulk?'BULK-0':'IMPORTED-001' }).first().waitFor();
    assert.deepEqual(errors, []);
  } finally {
    for (const context of browser.contexts()) for (const page of context.pages()) await page.unrouteAll({ behavior: 'wait' });
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
