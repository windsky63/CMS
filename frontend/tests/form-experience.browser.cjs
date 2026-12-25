const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 const pages=[];
 try{
  const ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT,table=process.env.ERP_TEST_TABLE,errors=[];
  async function open(session){
   const context=await browser.newContext({viewport:{width:1500,height:1100}});
   await context.addCookies([{name:'sessionid',value:session,domain:new URL(ui).hostname,path:'/'}]);
   await context.addInitScript(id=>localStorage.setItem('erp.selectedProjectId',id),app);
   const page=await context.newPage();pages.push(page);page.on('pageerror',error=>errors.push(error.message));
   await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})});
   return page;
  }
  const page=await open(process.env.ERP_TEST_SESSION);
  await page.goto(`${ui}/management/apps`);
  await page.getByRole('button',{name:'编辑应用 应用完善验收',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await dialog.getByRole('button',{name:'预设底色 浅绿',exact:true}).click();
  assert.equal(await dialog.locator('.app-icon-preview-badge').evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(232, 245, 233)');
  await dialog.getByRole('button',{name:'自定义 RGB',exact:true}).click();
  const inputs=dialog.locator('.v-color-picker-edit__input input');
  await inputs.first().waitFor();
  assert.equal(await inputs.count(),3);
  for(const [index,value] of ['18','52','86'].entries()){await inputs.nth(index).fill(value);await inputs.nth(index).press('Tab')}
  await dialog.getByText('#123456',{exact:true}).waitFor();
  await dialog.getByRole('button',{name:'保存',exact:true}).click();
  await dialog.waitFor({state:'hidden'});
  const icon=page.locator('.application-tile').filter({hasText:'应用完善验收'}).locator('.application-icon');
  assert.equal(await icon.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(18, 52, 86)');
  await page.reload();await icon.waitFor();
  assert.equal(await icon.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(18, 52, 86)');
  await page.goto(`${ui}/apps/${app}/design?form=${table}&tab=list`);
  await page.locator('.list-designer').waitFor();
  await page.locator('[data-column-key="flag"]').dragTo(page.locator('[data-column-key="code"]'));
  assert.deepEqual(await page.locator('.column-order [data-column-key]').evaluateAll(nodes=>nodes.map(el=>el.dataset.columnKey)),['flag','code','zero','note','payload']);
  await page.getByRole('button',{name:'移除显示字段 附加信息',exact:true}).click();
  assert.deepEqual(await page.locator('.list-preview th').allTextContents(),['是否完成','编号','数量','备注']);
  const saved=page.waitForResponse(response=>response.request().method()==='PATCH'&&new URL(response.url()).pathname.endsWith('/presentation/'));
  await page.getByRole('button',{name:'保存列表设计',exact:true}).click();assert.equal((await saved).status(),200);
  await page.reload();await page.locator('.list-designer').waitFor();
  assert.deepEqual(await page.locator('.column-order [data-column-key]').evaluateAll(nodes=>nodes.map(el=>el.dataset.columnKey)),['flag','code','zero','note']);
  const viewer=await open(process.env.ERP_TEST_VIEW_SESSION);
  await viewer.goto(`${ui}/apps/${app}?form=${table}`);
  const row=viewer.getByRole('row').filter({hasText:'ROW-1'});await row.waitFor();
  assert.equal(await row.getByRole('button',{name:'编辑',exact:true}).count(),0);
  assert.equal(await row.getByRole('button',{name:'删除',exact:true}).count(),0);
  await row.getByRole('button',{name:'查看',exact:true}).click();
  const view=viewer.getByRole('dialog');
  await view.getByText('查看记录',{exact:true}).waitFor();
  assert.equal((await view.locator('.record-title').innerText()).trim(),'否');
  assert.equal(await view.getByRole('button',{name:'保存记录',exact:true}).count(),0);
  assert.equal(await view.locator('input,textarea').count(),0);
  await view.getByText('0',{exact:true}).waitFor();
  await view.getByText('完整备注内容'.repeat(40),{exact:true}).waitFor();
  await view.getByText(/"count": 0/).waitFor();
  await view.getByRole('button',{name:'关闭',exact:true}).click();
  await viewer.setViewportSize({width:390,height:844});
  await row.getByRole('button',{name:'查看',exact:true}).click();
  await viewer.waitForFunction(()=>document.querySelector('.record-side-panel .v-overlay__content')?.getBoundingClientRect().right<=innerWidth+1);
  assert.equal(await viewer.getByRole('dialog').evaluate(el=>el.scrollWidth<=innerWidth+1),true);
  assert.deepEqual(errors,[]);
  console.log('Preset/custom RGB colors, persisted column drag order and read-only record details passed.');
 }finally{for(const page of pages)await page.unrouteAll({behavior:'wait'});await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
