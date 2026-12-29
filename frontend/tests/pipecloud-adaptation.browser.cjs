const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try{
  const context=await browser.newContext({viewport:{width:1500,height:1000}}),page=await context.newPage();
  const ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT;
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.route('**/api/pipecloud/**',async route=>{
   const url=new URL(route.request().url()),target=`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`;
   if(url.pathname.endsWith('/uploads/initialization-upload/')||url.pathname.endsWith('/uploads/arrival-order/')){
    // CDP omits multipart file bytes. Forward the real fixture explicitly to the
    // test server; parsing, storage, permissions and confirmation remain real.
    const headers={...route.request().headers()};delete headers['content-type'];delete headers['content-length'];
    const arrival=url.pathname.endsWith('/uploads/arrival-order/');
    await route.fulfill({response:await context.request.post(target,{headers,multipart:{files:{name:arrival?'arrival.xlsx':'input.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:require('node:fs').readFileSync(arrival?process.env.ERP_TEST_ARRIVAL:process.env.ERP_TEST_UPLOAD)}}})});
   }else await route.fulfill({response:await route.fetch({url:target})});
  });
  await page.goto(`${ui}/pipecloud/home?project_id=${app}`);
  await page.getByRole('button',{name:'编辑应用',exact:true}).click();
  const edit=page.getByRole('dialog');
  await edit.getByRole('textbox',{name:'应用名称',exact:true}).fill('二期施工');
  await edit.getByRole('textbox',{name:'开始日期（选填）',exact:true}).fill('2026-12-01');
  const patch=page.waitForResponse(response=>response.request().method()==='PATCH'&&new URL(response.url()).pathname.endsWith(`/projects/${app}/`));
  await edit.getByRole('button',{name:'保存',exact:true}).click();
  assert.equal((await patch).status(),200);
  await page.getByText('开始日期 2026-12-01',{exact:true}).waitFor();
  await page.locator('.business-toolbar').getByRole('heading',{name:/二期施工/}).waitFor();
  const select = page.getByRole('combobox',{name:'防腐与焊接工序顺序'});
  await select.locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();
  const sequence = page.waitForResponse(response=>response.request().method()==='POST'&&new URL(response.url()).pathname.endsWith('/pipecloud/constraints/'));
  await page.getByRole('option',{name:'先焊接，后防腐',exact:true}).click();
  const result = await sequence.catch(async error=>{console.error(errors,await page.locator('body').innerText());throw error});
  assert.equal((await result.json()).sequence,'welding_before_coating');
  await page.getByRole('button',{name:'文件上传/解析',exact:true}).click();
  await page.waitForURL(url=>url.pathname==='/pipecloud/files/parser'&&url.searchParams.get('project_id')===app);
  await page.goto(`${ui}/pipecloud?project_id=999999999`);
  await page.getByText('请从 CMS 首页选择有权访问的应用。',{exact:true}).waitFor();
  assert.equal(await page.getByRole('link',{name:'CMS 表单',exact:true}).count(),0);
  await page.goto(`${ui}/pipecloud?project_id=${app}`);
  await page.getByRole('link',{name:'CMS 表单',exact:true}).waitFor();
  assert.equal(await page.locator('.pipecloud-shell').getByText('库管理',{exact:true}).count(),0);
  assert.equal(await page.locator('.pipecloud-shell').getByText('表单搭建',{exact:true}).count(),0);
  assert.equal(await page.getByRole('link',{name:'CMS 表单',exact:true}).getAttribute('href'),`/apps/${app}`);
  assert.equal(await page.getByRole('link',{name:'计算预览',exact:true}).count(),0);
  assert.equal(await page.locator('.app-tools-header .erp-brand').count(),0);
  assert.equal(await page.locator('.pipecloud-shell .brand').getByRole('link',{name:'返回首页',exact:true}).getAttribute('href'),'/home');
  assert.equal(await page.evaluate(()=>{
    const brand=document.querySelector('.pipecloud-shell .brand').getBoundingClientRect();
    const header=document.querySelector('.app-tools-header').getBoundingClientRect();
    return Math.abs(brand.bottom-header.bottom)<2;
  }),true);
  assert.equal(await page.evaluate(()=>{const header=document.querySelector('.app-tools-header').getBoundingClientRect(),sidebar=document.querySelector('.pipecloud-shell .sidebar').getBoundingClientRect();return Math.abs(sidebar.top)<1&&Math.abs(header.left-sidebar.right)<2&&sidebar.bottom<=innerHeight+1}),true);
  await page.locator('.app-tools-header').getByRole('button',{name:'AI 助手',exact:true}).click();
  const dialog=page.getByRole('dialog');await dialog.locator('.assistant-title').getByRole('heading',{name:'AI 助手',exact:true}).waitFor();
  assert.equal(await dialog.locator('.assistant-title').getByText('PipeCloud',{exact:true}).count(),0);
  await dialog.getByRole('button',{name:'关闭 AI 助手',exact:true}).click();
  await page.goto(`${ui}/pipecloud/files/parser?project_id=${app}`);
  await page.getByRole('button',{name:'文件解析',exact:true}).click();
  await page.locator('.design-parser').waitFor();
  assert.ok(await page.locator('.design-parser input[type=file]').count()>0);
  await page.getByRole('button',{name:'文件上传',exact:true}).click();
  await page.locator('input[type=file]').first().setInputFiles(process.env.ERP_TEST_UPLOAD);
  const upload=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/uploads/initialization-upload/'));
  await page.getByRole('button',{name:'上传并预览',exact:true}).click();const uploaded=await upload;assert.equal(uploaded.status(),200,await uploaded.text());
  const tables=(await uploaded.json()).results[0].preview.tables;
  const preview=page.locator('[data-tour="initial-preview"]');
  assert.equal(await preview.getByText('主要字段',{exact:true}).count(),0);
  assert.equal(await preview.getByText('额外字段',{exact:true}).count(),0);
  for(const table of tables){
   const tab=preview.getByRole('tab',{name:new RegExp(table.name)});
   await tab.click();
   assert.equal(await tab.getAttribute('aria-selected'),'true');
   await preview.locator('canvas').first().waitFor();
  }
  assert.equal(tables.find(table=>table.role==='WeldRtInspection').rows[0]['RT检测报告号'],'RT-001');
  assert.deepEqual(tables.find(table=>table.role==='InitializationWeldExtraData').columns,['库序号','现场备注']);
  await page.getByRole('button',{name:'确认首次导入',exact:true}).click();
  const confirmed=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/file-parser/confirm/'));
  await page.getByRole('dialog').getByRole('button',{name:'确认导入',exact:true}).click();assert.equal((await confirmed).status(),200);
  await page.goto(`${ui}/pipecloud/prefab/initialization?project_id=${app}`);
  const run=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/platform/jobs/') && response.request().method()==='POST');
  let jobs=0
  page.on('request',request=>{if(request.method()==='POST'&&request.url().includes('/platform/jobs/'))jobs++})
  const generate=page.locator('.initialization-actions-card .module-actions .v-btn')
  const config=page.locator('.generation-dialog')
  await generate.click()
  const toggle=config.locator('input[type=checkbox]').first()
  const initial=await toggle.isChecked()
  await toggle.click()
  await config.getByRole('button',{name:'取消',exact:true}).click()
  await config.waitFor({state:'hidden'})
  await generate.click()
  assert.equal(await toggle.isChecked(),initial)
  assert.equal(jobs,0)
  await config.getByRole('button',{name:'确认生成',exact:true}).click()
  const queued=await run;assert.equal(queued.status(),200,await queued.text());
  const id=(await queued.json()).job.id;
  const completed=await page.waitForResponse(async response=>new URL(response.url()).pathname.endsWith(`/platform/jobs/${id}/`)&&['succeeded','failed','cancelled'].includes((await response.json()).job.status),{timeout:60000});
  const finished=(await completed.json()).job;assert.equal(finished.status,'succeeded',finished.error);
  assert.equal(finished.result.weld_count,1);assert.equal(jobs,1);
  await page.goto(`${ui}/pipecloud/prefab/arrival?project_id=${app}`);
  await page.getByRole('tab',{name:'导入入库单',exact:true}).click();
  const previewHint=page.locator('.arrival-confirm-group').getByRole('button',{name:'预览只展示前 20 行'});
  await page.locator('.arrival-confirm-group').waitFor();
  assert.equal(await previewHint.count(),0);
  await page.locator('.pipecloud-shell input[type=file]').first().setInputFiles(process.env.ERP_TEST_ARRIVAL);
  await previewHint.hover({timeout:5000});
  assert.ok(await previewHint.evaluate(el=>el.getBoundingClientRect().right<=el.parentElement.querySelector('[data-tour="arrival-confirm"]').getBoundingClientRect().left));
  await page.getByRole('tooltip').filter({hasText:'预览只展示前 20 行'}).waitFor({timeout:5000});
  await page.mouse.move(0,0);
  const arrivalPreview=page.locator('.arrival-import-preview-layout');
  await arrivalPreview.locator('.data-vtable-wrap').waitFor();
  assert.equal(await arrivalPreview.locator('.arrival-import-alert').count(),0);
  for(const height of [1000,680]){
    await page.setViewportSize({width:1500,height});
    await page.waitForFunction(()=>{
      const list=document.querySelector('.arrival-import-file-list').getBoundingClientRect();
      const tabs=document.querySelector('.arrival-import-preview-main .library-toolbar').getBoundingClientRect();
      const table=document.querySelector('.arrival-import-preview-main .data-vtable-wrap').getBoundingClientRect();
      return Math.abs(list.top-tabs.top)<1 && Math.abs(list.bottom-table.bottom)<1 && table.height>180;
    },null,{timeout:5000});
  }
  await page.setViewportSize({width:1500,height:1000});
  await page.route('**/uploads/arrival-order/**',route=>route.fulfill({status:400,json:{error:'入库单校验未通过',errors:['第一行缺少材料','第二行数量无效']}}),{times:1})
  await page.getByRole('button',{name:'确认导入并更新库存',exact:true}).click()
  const issues=page.locator('.arrival-import-alert')
  await issues.getByText(/整批未入库/).waitFor({timeout:5000})
  await issues.locator('summary').click()
  await issues.getByText('第二行数量无效').waitFor()
  assert.ok(await arrivalPreview.isVisible())
  const arrival=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/uploads/arrival-order/'));
  await page.getByRole('button',{name:'确认导入并更新库存',exact:true}).click();
  const posted=await arrival;assert.equal(posted.status(),200,await posted.text());
  await previewHint.waitFor({state:'hidden',timeout:5000});
  const feedback=page.locator('.arrival-import-alert');
  await feedback.filter({hasText:'已导入 1 份入库单，库存已更新'}).waitFor({timeout:5000});
  const picker=page.locator('.pipecloud-shell input[type=file]').first();
  await page.waitForFunction(()=>!document.querySelector('.arrival-import-actions input[type=file]').disabled);
  await picker.setInputFiles(process.env.ERP_TEST_ARRIVAL);
  await arrivalPreview.waitFor();
  await page.getByRole('button',{name:'确认导入并更新库存',exact:true}).click();
  await feedback.filter({hasText:'该到货文件已导入，请勿重复入库'}).waitFor({timeout:5000});
  assert.ok(await arrivalPreview.isVisible());
  await page.locator('.arrival-import-button-row').getByRole('button',{name:'清空',exact:true}).click();
  await feedback.waitFor({state:'hidden',timeout:5000});
  await page.getByRole('tab',{name:'入库单',exact:true}).click();
  await page.getByRole('button',{name:'撤销到货单',exact:true}).click();
  const rejectWithdrawal = route=>route.fulfill({status:400,json:{error:'材料已被占用，请先释放'}})
  await page.route('**/arrival/imports/*/withdraw/**',rejectWithdrawal)
  await page.getByRole('dialog').getByRole('button',{name:'确认撤销',exact:true}).click()
  await page.getByRole('dialog').getByText('材料已被占用，请先释放').waitFor({timeout:5000})
  assert.equal(await page.locator('.cms-notice').count(),0)
  await page.unroute('**/arrival/imports/*/withdraw/**',rejectWithdrawal)
  const reversed=page.waitForResponse(response=>new URL(response.url()).pathname.includes('/arrival/imports/')&&new URL(response.url()).pathname.endsWith('/withdraw/'));
  await page.getByRole('dialog').getByRole('button',{name:'确认撤销',exact:true}).click();
  const reversal=await reversed;assert.equal(reversal.status(),200,await reversal.text());
  await page.getByRole('button',{name:'撤销到货单',exact:true}).waitFor({state:'hidden'});
  for(const [moduleKey,action,pre] of [
    ['antiCorrosion','anti-corrosion-schedule','anti-corrosion-pre-schedule'],
    ['materialLocking','material-locking'],['cutting','cutting-schedule','weld-pre-schedule'],
    ['welding','auto-weld-schedule','welding-pre-schedule'],['schedule','future-schedule']
  ]){
    await page.goto(`${ui}/pipecloud/prefab/${moduleKey}?project_id=${app}`);
    await page.locator('.business-layout').waitFor();await page.waitForLoadState('networkidle');
    const trigger=page.locator('[data-tour="workflow-'+action+'"]')
    if(moduleKey==='materialLocking'){
      const release=page.getByRole('button',{name:'释放材料',exact:true})
      assert.ok(await release.isDisabled())
      assert.equal(await trigger.evaluate(el=>el.nextElementSibling?.innerText.trim()),'释放材料')
      assert.equal(await page.locator('.pre-schedule-result-section .section-head').count(),0)
    }
    if(pre) assert.equal(await trigger.evaluate((el,key)=>el.previousElementSibling?.dataset.tour==='workflow-'+key,pre),true)
    await trigger.click()
    await config.locator('[data-tour="confirm-'+action+'"]').waitFor()
    await config.getByRole('button',{name:'取消',exact:true}).click()
    await config.waitFor({state:'hidden'})
    assert.equal(jobs,1)
    assert.doesNotMatch(await page.locator('.business-content').innerText(),/erp:\/\//);
  }
  // Reject a workflow submission without touching inventory. A failure must not refresh away.
  await page.route('**/material-locking/pre-schedule/**',route=>route.fulfill({status:403,json:{error:'没有读取权限'}}),{times:1})
  await page.goto(`${ui}/pipecloud/prefab/materialLocking?project_id=${app}`)
  const readFailure=page.locator('.load-failure').filter({hasText:'没有读取权限'})
  await readFailure.getByRole('button',{name:'重试'}).click({timeout:10000})
  await readFailure.waitFor({state:'hidden'})
  await page.waitForLoadState('networkidle')
  let refreshes=0
  page.on('request',req=>{if(req.url().includes('/material-locking/pre-schedule/')) refreshes++})
  await page.route('**/platform/jobs/**',route=>route.fulfill({status:400,json:{error:'材料匹配校验未通过'}}),{times:1})
  await page.locator('[data-tour="workflow-material-locking"]').click()
  await config.locator('[data-tour="confirm-material-locking"]').click()
  await page.locator('.cms-notice').filter({hasText:'材料匹配校验未通过'}).waitFor({timeout:5000})
  await page.waitForLoadState('networkidle')
  assert.equal(refreshes,0)
  assert.equal(await page.getByText(/材料匹配校验未通过/).count(),1)
  await page.goto(`${ui}/pipecloud/libraries/weld-library?project_id=${app}`);
  await page.waitForURL(url=>url.pathname===`/apps/${app}`);
  await page.goto(`${ui}/management/apps`);
  await page.getByRole('button',{name:'创建应用',exact:true}).click();
  const create=page.getByRole('dialog');
  await create.getByRole('textbox',{name:'应用名称',exact:true}).fill('三期施工');
  const created=page.waitForResponse(response=>response.request().method()==='POST'&&new URL(response.url()).pathname.endsWith('/projects/'));
  await create.getByRole('button',{name:'创建应用',exact:true}).click();
  const next=await (await created).json();
  assert.notEqual(String(next.id),app);
  await create.waitFor({state:'hidden'});
  await page.goto(`${ui}/apps/${next.id}/design?tab=application-features&feature=pipecloud.enable`);
  await page.getByRole('button',{name:'启用 PipeCloud',exact:true}).click();
  await page.getByText('已启用',{exact:true}).waitFor();
  await page.getByRole('button',{name:'展开顶部工具栏',exact:true}).click();
  await page.locator('.app-tools-header').getByRole('link',{name:'PipeCloud',exact:true}).click();
  await page.waitForURL(url=>url.pathname.startsWith('/pipecloud')&&url.searchParams.get('project_id')===String(next.id));
  await page.goto(`${ui}/pipecloud/prefab/initialization?project_id=${next.id}`);
  await page.locator('.business-toolbar').getByRole('heading',{name:/三期施工/}).waitFor();
  await generate.click()
  await config.locator('.initialization-options-grid').waitFor()
  await config.getByRole('button',{name:'关闭',exact:true}).click()
  await config.waitFor({state:'hidden'})
  assert.equal(await page.getByRole('link',{name:'CMS 表单',exact:true}).getAttribute('href'),`/apps/${next.id}`);
  await page.waitForLoadState('networkidle');
  assert.deepEqual(errors,[]);
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
