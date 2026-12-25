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
  await page.locator('.initialization-actions-card .module-actions .v-btn').click();
  const queued=await run;assert.equal(queued.status(),200,await queued.text());
  const id=(await queued.json()).job.id;
  const completed=await page.waitForResponse(async response=>new URL(response.url()).pathname.endsWith(`/platform/jobs/${id}/`)&&['succeeded','failed','cancelled'].includes((await response.json()).job.status),{timeout:60000});
  const finished=(await completed.json()).job;assert.equal(finished.status,'succeeded',finished.error);
  assert.equal(finished.result.weld_count,1);
  await page.goto(`${ui}/pipecloud/prefab/arrival?project_id=${app}`);
  await page.getByRole('tab',{name:'导入入库单',exact:true}).click();
  await page.locator('.pipecloud-shell input[type=file]').first().setInputFiles(process.env.ERP_TEST_ARRIVAL);
  const arrival=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/uploads/arrival-order/'));
  await page.getByRole('button',{name:'确认导入并更新库存',exact:true}).click();
  const posted=await arrival;assert.equal(posted.status(),200,await posted.text());
  await page.getByRole('tab',{name:'入库单',exact:true}).click();
  await page.getByRole('button',{name:'撤销到货单',exact:true}).click();
  const reversed=page.waitForResponse(response=>new URL(response.url()).pathname.includes('/arrival/imports/')&&new URL(response.url()).pathname.endsWith('/withdraw/'));
  await page.getByRole('dialog').getByRole('button',{name:'确认撤销',exact:true}).click();
  const reversal=await reversed;assert.equal(reversal.status(),200,await reversal.text());
  await page.getByRole('button',{name:'撤销到货单',exact:true}).waitFor({state:'hidden'});
  for(const moduleKey of ['antiCorrosion','materialLocking','cutting','welding']){
    await page.goto(`${ui}/pipecloud/prefab/${moduleKey}?project_id=${app}`);
    await page.locator('.business-layout').waitFor();await page.waitForLoadState('networkidle');
    assert.doesNotMatch(await page.locator('.business-content').innerText(),/erp:\/\//);
  }
  await page.goto(`${ui}/pipecloud/libraries/weld-library?project_id=${app}`);
  await page.waitForURL(url=>url.pathname===`/apps/${app}`);
  await page.goto(`${ui}/pipecloud/home?project_id=${app}`);
  await page.getByRole('button',{name:'新建项目应用',exact:true}).click();
  const create=page.getByRole('dialog');
  await create.getByRole('textbox',{name:'应用名称',exact:true}).fill('三期施工');
  const created=page.waitForResponse(response=>response.request().method()==='POST'&&new URL(response.url()).pathname.endsWith('/projects/'));
  await create.getByRole('button',{name:'创建应用',exact:true}).click();
  const next=await (await created).json();
  assert.ok(next.enabled_plugins.includes('pipecloud'));
  assert.ok(next.plugin_entries.pipecloud.endsWith(`project_id=${next.id}`));
  assert.notEqual(String(next.id),app);
  await page.waitForURL(url=>url.pathname==='/pipecloud/prefab/initialization'&&url.searchParams.get('project_id')===String(next.id));
  await page.locator('.business-toolbar').getByRole('heading',{name:/三期施工/}).waitFor();
  assert.equal(await page.getByRole('link',{name:'CMS 表单',exact:true}).getAttribute('href'),`/apps/${next.id}`);
  await page.waitForLoadState('networkidle');
  assert.deepEqual(errors,[]);
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
