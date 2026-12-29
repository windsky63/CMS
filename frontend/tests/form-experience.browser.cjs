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
  await page.getByRole('tab',{name:'视图设计',exact:true}).waitFor()
  await page.locator('[data-column-key="flag"]').dragTo(page.locator('[data-column-key="code"]'));
  assert.deepEqual(await page.locator('.column-order [data-column-key]').evaluateAll(nodes=>nodes.map(el=>el.dataset.columnKey)),['flag','code','zero','note','payload']);
  await page.getByRole('button',{name:'移除显示字段 附加信息',exact:true}).click();
  assert.deepEqual(await page.locator('.list-preview th').allTextContents(),['是否完成','编号','数量','备注']);
  await page.locator('.view-item').filter({hasText:'分组看板'}).locator('label').first().click()
  assert.equal(await page.getByRole('button',{name:'保存视图设计',exact:true}).isDisabled(),true)
  await page.getByRole('combobox',{name:'分组字段'}).press('ArrowDown')
  await page.getByRole('option',{name:'是否完成'}).click()
  for(const [mode,fields] of [['日历',[['日历日期','计划开工']]],['甘特图',[['开始日期','计划开工'],['结束日期','计划完工']]],['时间轴',[['时间轴日期','计划开工']]]]){
    const item=page.locator('.view-item').filter({hasText:mode})
    await item.locator('label').first().click()
    for(const [label,value] of fields){
      await item.getByRole('combobox',{name:label}).press('ArrowDown')
      await page.getByRole('listbox',{name:label,exact:true}).getByRole('option',{name:value,exact:true}).click()
    }
  }
  const saved=page.waitForResponse(response=>response.request().method()==='PATCH'&&new URL(response.url()).pathname.endsWith('/presentation/'));
  await page.getByRole('button',{name:'保存视图设计',exact:true}).click();assert.equal((await saved).status(),200);
  await page.reload();await page.locator('.list-designer').waitFor();
  assert.deepEqual(await page.locator('.column-order [data-column-key]').evaluateAll(nodes=>nodes.map(el=>el.dataset.columnKey)),['flag','code','zero','note']);
  const viewer=await open(process.env.ERP_TEST_VIEW_SESSION);
  await viewer.goto(`${ui}/apps/${app}?form=${table}`);
  const row=viewer.getByRole('row').filter({hasText:'ROW-1'});await row.waitFor();
  await viewer.getByRole('button',{name:'列表设置'}).click()
  await viewer.getByText('紧凑行高',{exact:true}).waitFor()
  await viewer.keyboard.press('Escape')
  await viewer.getByRole('listbox').waitFor({state:'hidden'})
  await viewer.locator('.view-picker').click()
  assert.equal(await viewer.getByRole('option',{name:'卡片'}).count(),0)
  await viewer.getByRole('option',{name:'分组看板'}).click()
  await viewer.locator('.kanban h4').filter({hasText:'否'}).waitFor()
  await viewer.getByRole('listbox').waitFor({state:'hidden'})
  await viewer.locator('.view-picker').click()
  await viewer.getByRole('option',{name:'日历',exact:true}).click()
  await viewer.locator('.calendar section').nth(11).locator('button').waitFor()
  await viewer.getByRole('listbox').waitFor({state:'hidden'})
  await viewer.locator('.view-picker').click()
  await viewer.getByRole('option',{name:'甘特图',exact:true}).click()
  await viewer.locator('tbody th').filter({hasText:'2026-05-12 / 2026-05-15'}).waitFor()
  assert.equal(await viewer.locator('tbody td.bg-primary').count(),4)
  await viewer.getByRole('listbox').waitFor({state:'hidden'})
  await viewer.locator('.view-picker').click()
  await viewer.getByRole('option',{name:'时间轴',exact:true}).click()
  await viewer.locator('.timeline h4').filter({hasText:'2026-05-12'}).waitFor()
  await viewer.getByRole('listbox').waitFor({state:'hidden'})
  await viewer.locator('.view-picker').click()
  await viewer.getByRole('option',{name:'列表',exact:true}).click()
  await row.waitFor()
  assert.equal(await row.getByRole('button',{name:'编辑',exact:true}).count(),0);
  assert.equal(await row.getByRole('button',{name:'删除',exact:true}).count(),0);
  await row.getByRole('button',{name:'查看',exact:true}).click();
  const view=viewer.getByRole('dialog');
  await view.getByText('查看记录',{exact:true}).waitFor();
  assert.equal((await view.locator('.record-title').innerText()).trim(),'否');
  assert.equal(await view.getByRole('button',{name:'保存记录',exact:true}).count(),0);
  assert.equal(await view.locator('.record-detail-fields input,.record-detail-fields textarea').count(),0);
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
