const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try{
  const context=await browser.newContext({viewport:{width:1500,height:1100}}),page=await context.newPage(),errors=[],ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT,table=process.env.ERP_TEST_TABLE;
  page.on('pageerror',error=>errors.push(error.message));page.on('dialog',dialog=>dialog.accept());
  page.on('response',async response=>{if(new URL(response.url()).pathname.endsWith('/query/')){try{const body=await response.json();console.log('QUERY',response.request().postData(),body.rows?.map(row=>row.values.code),body.error)}catch{}}});
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.addInitScript(id=>localStorage.setItem('erp.selectedProjectId',id),app);
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})});
  async function choose(scope,label,option){const input=scope.getByRole('combobox',{name:label,exact:true});await input.waitFor();await page.waitForFunction(element=>!element.disabled,await input.elementHandle());await input.locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();await page.locator('[id='+JSON.stringify(await input.getAttribute('aria-controls'))+']').getByRole('option',{name:option,exact:true}).click().catch(async error=>{console.error('CHOICE',label,await page.locator('body').innerText());throw error})}
  async function capture(name){if(process.env.ERP_TEST_SCREENSHOT_DIR){const fs=require('node:fs/promises'),path=require('node:path');await fs.mkdir(process.env.ERP_TEST_SCREENSHOT_DIR,{recursive:true});await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,name+'.png'),animations:'disabled'})}}
  await page.goto(`${ui}/apps/${app}/design?form=${table}&tab=behavior`);
  await page.locator('.design-tabs').waitFor();
  assert.equal(await page.evaluate(()=>{
    const sidebar=document.querySelector('.application-sidebar').getBoundingClientRect();
    return sidebar.top===0 && !document.querySelector('.app-tools-header') && document.querySelector('.design-tabs').getBoundingClientRect().top<50;
  }),true);
  const search=page.getByRole('textbox',{name:'搜索本应用表单',exact:true});
  await search.fill('没有这个表单');
  await page.getByText('未找到匹配的表单',{exact:true}).waitFor();
  await search.fill('验收订单');
  await page.locator('.application-sidebar .form-item').filter({hasText:'验收订单'}).waitFor();
  await search.fill('');
  for(const title of ['新建层级','新建表单']){
    await page.getByRole('button',{name:'新增分组或表单',exact:true}).click();
    await page.locator('.v-menu .v-overlay__content').getByText(title,{exact:true}).click();
    if(title==='新建表单') await page.getByRole('dialog').getByRole('button',{name:/新建.*从空白表单开始/}).click();
    const editor=page.getByRole('dialog');
    await editor.getByRole('textbox',{name:'名称',exact:true}).fill('布局检查');
    await editor.getByRole('combobox',{name:'上级层级',exact:true}).focus();
    await page.waitForTimeout(250);
    for(const field of [editor.getByRole('textbox',{name:'名称',exact:true}),editor.getByRole('combobox',{name:'上级层级',exact:true})]){
      assert.equal(await field.locator('xpath=ancestor::*[contains(@class,"v-field--variant-outlined")]').count(),1);
    }
    assert.equal(await editor.locator('.v-field__outline').first().isVisible(),true);
    await capture(title==='新建层级'?'group-dialog':'form-dialog');
    await editor.getByRole('button',{name:'取消',exact:true}).click();
    await editor.waitFor({state:'hidden'});
  }
  const tools=page.locator('.menu-tools');
  const plus=await tools.getByRole('button',{name:'新增分组或表单',exact:true}).boundingBox();
  const field=await tools.locator('.v-field').boundingBox();
  assert.ok(Math.abs(plus.height-field.height)<2);
  await tools.getByRole('button',{name:'新增分组或表单',exact:true}).click();
  await page.locator('.v-menu .v-overlay__content').getByText('新建层级',{exact:true}).click();
  const groupDialog=page.getByRole('dialog');
  await groupDialog.getByRole('textbox',{name:'名称',exact:true}).fill('采购分组');
  await groupDialog.getByRole('button',{name:'选择图标 cart',exact:true}).click();
  await groupDialog.getByRole('button',{name:'保存',exact:true}).click();
  await groupDialog.waitFor({state:'hidden'});
  const group=page.locator('.application-sidebar summary').filter({hasText:'采购分组'});
  await group.waitFor();
  assert.equal(await group.locator('svg').count(),1);
  const menuGeometry=await page.evaluate(()=>{
    const group=document.querySelector('.application-sidebar summary');
    const ellipsis=group.querySelector('.menu-edit').getBoundingClientRect();
    const chevron=group.querySelector('.menu-chevron').getBoundingClientRect();
    const form=document.querySelector('.application-sidebar .form-item .menu-edit').getBoundingClientRect();
    return ellipsis.right<=chevron.left && ellipsis.width===chevron.width &&
      chevron.height===ellipsis.height && Math.abs(form.right-ellipsis.right)<2;
  });
  assert.equal(menuGeometry,true);
  await page.getByRole('tab',{name:'流程设计',exact:true}).click();
  await page.locator('.flow-canvas').waitFor();
  assert.equal(await page.evaluate(()=>{
    const settings=document.querySelector('.flow-definition-settings');
    const name=settings.querySelector('.v-text-field .v-field').getBoundingClientRect();
    const select=settings.querySelector('.v-select .v-field').getBoundingClientRect();
    const toggle=settings.querySelector('.flow-enabled .v-selection-control').getBoundingClientRect();
    const label=settings.querySelector('.v-select .v-field-label--floating');
    return Math.abs((name.top+name.bottom-select.top-select.bottom)/2)<2 &&
      Math.abs((select.top+select.bottom-toggle.top-toggle.bottom)/2)<2 &&
      label.getBoundingClientRect().top<=select.top &&
      Number(getComputedStyle(label).fontWeight)>=700;
  }),true);
  await page.evaluate(()=>document.addEventListener('dragstart',event=>{
    window.flowDragTypes=Array.from(event.dataTransfer.types);
  }));
  assert.equal(await page.evaluate(()=>{
    const content=document.querySelector('.application-content').getBoundingClientRect();
    const card=document.querySelector('.workflow-center.is-designer').getBoundingClientRect();
    return content.width-card.width<=50;
  }),true);
  await page.locator('.flow-palette').getByRole('button',{name:'抄送节点',exact:true}).dragTo(page.locator('.flow-canvas'));
  assert.equal(await page.locator('.canvas-node').count(),2);
  assert.deepEqual(await page.evaluate(()=>window.flowDragTypes),['application/x-erp-flow-node']);
  await page.getByRole('button',{name:'适应视图',exact:true}).click();
  const view=page.locator('.flow-canvas'), world=page.locator('.flow-world');
  const originalView=await world.getAttribute('style');
  const viewBox=await view.boundingBox();
  await page.mouse.move(viewBox.x+12,viewBox.y+12);
  await page.mouse.down();
  await page.mouse.move(viewBox.x+42,viewBox.y+32,{steps:5});
  await page.mouse.up();
  assert.notEqual(await world.getAttribute('style'),originalView);
  const beforeZoom=await world.getAttribute('style');
  await page.getByRole('button',{name:'放大',exact:true}).click();
  assert.notEqual(await world.getAttribute('style'),beforeZoom);
  await page.getByRole('button',{name:'适应视图',exact:true}).click();
  async function moveNode(selector,dx,dy){
    const node=page.locator(selector),box=await node.boundingBox();
    const old=await page.locator('.flow-edge').first().getAttribute('d');
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(box.x+box.width/2+dx,box.y+box.height/2+dy,{steps:8});
    const next=await page.locator('.flow-edge').first().getAttribute('d');
    await page.mouse.up();
    return {old,next};
  }
  await capture('canvas-before-drag');
  const moved=await moveNode('[data-node="start"]',40,20);
  assert.notEqual(moved.old,moved.next);
  await page.getByRole('button',{name:'撤销',exact:true}).click();
  assert.equal(await page.locator('.flow-edge').first().getAttribute('d'),moved.old);
  await page.getByRole('button',{name:'重做',exact:true}).click();
  assert.equal(await page.locator('.flow-edge').first().getAttribute('d'),moved.next);
  await moveNode('[data-node="end"]',-30,-12);
  await page.locator('.canvas-node').nth(1).click();
  await page.locator('.canvas-tools').getByRole('button',{name:'前移',exact:true}).click();
  assert.ok((await page.locator('.canvas-node').first().innerText()).includes('抄送节点'));
  const savedPosition=await page.locator('[data-node="start"]').getAttribute('style');
  const savedEnd=await page.locator('[data-node="end"]').getAttribute('style');
  await page.getByRole('textbox',{name:'流程名称',exact:true}).fill('拖拽验收');
  for(let index=0;index<2;index++){
    await page.locator('.canvas-node').nth(index).click();
    await choose(page.locator('.flow-properties'),'处理人员','usability_browser');
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button',{name:'发布流程',exact:true}).click();
  await page.waitForTimeout(500);
  await page.reload();
  await page.locator('.flow-canvas').waitFor();
  assert.equal(await page.evaluate(()=>{
    const settings=document.querySelector('.flow-definition-settings');
    const name=settings.querySelector('.v-text-field .v-field').getBoundingClientRect();
    const select=settings.querySelector('.v-select .v-field').getBoundingClientRect();
    const toggle=settings.querySelector('.flow-enabled .v-selection-control').getBoundingClientRect();
    const label=settings.querySelector('.v-select .v-field-label--floating');
    return Math.abs((name.top+name.bottom-select.top-select.bottom)/2)<2 &&
      Math.abs((select.top+select.bottom-toggle.top-toggle.bottom)/2)<2 &&
      label.getBoundingClientRect().top<=select.top &&
      Number(getComputedStyle(label).fontWeight)>=700;
  }),true);
  assert.ok((await page.locator('.canvas-node').first().innerText()).includes('抄送节点'));
  assert.equal(await page.locator('[data-node="start"]').getAttribute('style'),savedPosition);
  assert.equal(await page.locator('[data-node="end"]').getAttribute('style'),savedEnd);
  const cardSizes=[];
  for(const name of ['表单设计','流程设计','视图设计','业务规则','表单设置']){
    if(['业务规则','表单设置'].includes(name)){
      await page.getByRole('tab',{name:'应用功能',exact:true}).click();
      await page.locator('.feature-navigation').getByRole('button',{name,exact:true}).click();
    }else await page.getByRole('tab',{name,exact:true}).click();
    await page.waitForTimeout(150);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1),true, name+'页面不应溢出');
    cardSizes.push(await page.evaluate(()=>{
      const panel=document.querySelector('.application-panel');
      const card=panel.querySelector('.feature-content')||Array.from(panel.querySelectorAll('.v-card')).find(el=>el.getBoundingClientRect().width>panel.clientWidth*.8);
      const rect=card.getBoundingClientRect();return {width:rect.width,height:rect.height,top:rect.top,bottom:rect.bottom};
    }));
  }
  console.log('CARD SIZES',JSON.stringify(cardSizes));
  assert.ok(cardSizes.every(rect=>Math.abs(rect.height-cardSizes[0].height)<2));
  await page.getByRole('tab',{name:'流程设计',exact:true}).click();
  await page.getByRole('button',{name:'适应视图',exact:true}).click();
  await capture('flow-canvas');
  await page.getByRole('tab',{name:'应用功能',exact:true}).click();await page.locator('.feature-navigation').getByRole('button',{name:'业务规则',exact:true}).click();
  await page.getByRole('button',{name:'添加计算字段',exact:true}).click().catch(async error=>{console.error('PAGE:',await page.locator('body').innerText());console.error('ERRORS:',errors);throw error});
  await choose(page,'计算目标 1','合计');await page.getByRole('textbox',{name:'计算表达式 1',exact:true}).fill('quantity * price');
  await page.getByRole('button',{name:'添加校验规则',exact:true}).click();await choose(page,'校验字段 1','数量');
  await page.getByRole('spinbutton',{name:'比较固定值',exact:true}).fill('1');
  await page.getByRole('textbox',{name:'校验失败提示',exact:true}).fill('数量至少为1');
  await page.getByRole('button',{name:'添加业务动作',exact:true}).click();
  await page.getByRole('textbox',{name:'动作标识 1',exact:true}).fill('confirm');await page.getByRole('textbox',{name:'动作名称 1',exact:true}).fill('确认单据');
  await page.getByRole('textbox',{name:'目标状态',exact:true}).fill('confirmed');
  await page.getByRole('button',{name:'添加动作赋值',exact:true}).click();await choose(page,'动作写入字段','状态');
  await page.getByRole('textbox',{name:'动作写入值',exact:true}).fill('confirmed');
  await page.getByRole('combobox',{name:'禁止直接编辑或删除的状态',exact:true}).fill('confirmed');await page.getByRole('combobox',{name:'禁止直接编辑或删除的状态',exact:true}).press('Enter');
  const beforeCancel=page.url();
  await page.locator('.feature-navigation').getByRole('button',{name:'表单设置',exact:true}).click();
  const unsaved=page.getByRole('dialog').filter({hasText:'确定退出编辑？'});
  await unsaved.getByRole('button',{name:'取消',exact:true}).click();
  await unsaved.waitFor({state:'hidden'});
  assert.equal(page.url(),beforeCancel);
  assert.equal(await page.getByRole('textbox',{name:'计算表达式 1',exact:true}).inputValue(),'quantity * price');
  await page.getByRole('button',{name:'保存业务规则',exact:true}).click();await page.getByText(/业务规则已保存/).waitFor();
  await page.goto(`${ui}/apps/${app}?form=${table}`);
  const queryButton=page.getByRole('button',{name:'查询记录',exact:true})
  await queryButton.click()
  await page.getByRole('textbox',{name:'搜索文本字段',exact:true}).fill('ITEM-2');await page.getByRole('button',{name:'查询',exact:true}).click();
  await page.getByRole('row').filter({hasText:'ITEM-1'}).waitFor({state:'detached'});await page.getByRole('row').filter({hasText:'ITEM-2'}).waitFor();
  await queryButton.click()
  await page.getByRole('button',{name:'重置查询',exact:true}).click();
  assert.equal(await page.getByRole('combobox',{name:'个人常用查询',exact:true}).count(),0);
  await queryButton.click();await page.getByRole('button',{name:'添加筛选',exact:true}).click();
  await choose(page,'筛选字段 1','数量');await choose(page,'筛选方式','大于等于');await page.getByRole('spinbutton',{name:'筛选值',exact:true}).fill('2');
  await page.getByRole('button',{name:'添加排序',exact:true}).click();await choose(page,'排序字段 1','数量');await choose(page,'排序方向','降序');
  await page.getByRole('button',{name:'查询',exact:true}).click();await page.getByRole('row').filter({hasText:'ITEM-1'}).waitFor({state:'detached'});
  await page.waitForFunction(()=>document.querySelector('.builder-records tbody tr')?.textContent.includes('ITEM-3')).catch(async error=>{console.error(await page.locator('body').innerText(),errors);throw error});
  await page.getByRole('checkbox',{name:'选择当前页全部记录',exact:true}).check();
  await page.getByRole('button',{name:'批量修改',exact:true}).click();let dialog=page.getByRole('dialog');
  await choose(dialog,'修改字段','数量');await dialog.getByRole('spinbutton',{name:'统一填写值',exact:true}).fill('4');
  await dialog.getByRole('button',{name:'确认批量修改',exact:true}).click();await dialog.waitFor({state:'hidden'});
  await page.getByRole('row').filter({hasText:'ITEM-3'}).getByRole('button',{name:'编辑',exact:true}).click();dialog=page.getByRole('dialog');assert.equal(await dialog.getByRole('spinbutton',{name:'合计',exact:true}).isDisabled(),true);await dialog.getByRole('button',{name:'取消',exact:true}).click();
  await page.getByRole('row').filter({hasText:'ITEM-3'}).getByRole('button',{name:'确认单据',exact:true}).click();
  await page.getByRole('row').filter({hasText:'ITEM-3'}).getByText('confirmed',{exact:true}).first().waitFor();
  await page.getByRole('checkbox',{name:'选择当前页全部记录',exact:true}).check();await page.getByRole('button',{name:'批量删除',exact:true}).click();
  await page.getByRole('alertdialog').getByRole('button',{name:'永久删除',exact:true}).click()
  await page.getByText(/当前业务状态不允许/).waitFor();assert.equal(await page.getByRole('row').filter({hasText:'ITEM-2'}).count(),1);
  await page.goto(`${ui}/pipecloud?project_id=${process.env.ERP_TEST_PIPE_PROJECT}`);await page.getByRole('link',{name:'CMS 表单',exact:true}).waitFor();assert.equal(await page.getByRole('link',{name:'业务表单配置',exact:true}).count(),0);
  assert.equal(await page.locator('.app-tools-header .erp-brand').count(),0);
  assert.equal(await page.evaluate(()=>{const header=document.querySelector('.app-tools-header').getBoundingClientRect(),sidebar=document.querySelector('.pipecloud-shell .sidebar').getBoundingClientRect();return Math.abs(sidebar.top)<1&&Math.abs(header.left-sidebar.right)<2&&sidebar.bottom<=innerHeight+1}),true);
  await page.locator('.business-toolbar').getByRole('button',{name:'操作教程',exact:true}).click();dialog=page.getByRole('dialog');
  const lessonOrigin=page.url();
  await dialog.getByRole('button',{name:'开始 材料匹配与锁定',exact:true}).click();
  const coach=page.locator('.cms-tutorial-popover');
  await coach.waitFor();
  await page.locator('[data-tour="workflow-material-locking"].driver-active-element').waitFor();
  await coach.getByRole('button',{name:'退出教程',exact:true}).click();
  await page.waitForURL(lessonOrigin);await coach.waitFor({state:'hidden'});
  await page.locator('.business-toolbar').getByRole('button',{name:'操作教程',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'关闭教程目录',exact:true}).click();
  assert.equal(await page.getByRole('button',{name:'打开悬浮工具',exact:true}).count(),0);
  await page.locator('.app-tools-header').getByRole('button',{name:'AI 助手',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.locator('.assistant-title').getByRole('heading',{name:'AI 助手',exact:true}).waitFor();assert.equal(await dialog.locator('.assistant-title').getByText('PipeCloud',{exact:true}).count(),0);
  await page.waitForFunction(()=>{const box=document.querySelector('.assistant-drawer .v-overlay__content')?.getBoundingClientRect();return box&&Math.abs(box.right-innerWidth)<2&&box.height>innerHeight*.9});
  await dialog.getByRole('textbox',{name:'你的需求',exact:true}).fill('如何查询表单数据');const chat=page.waitForRequest(request=>request.url().includes('/assistant/chat/'));
  await dialog.getByRole('button',{name:'发送',exact:true}).click();assert.ok((await chat).postDataJSON().context.route.startsWith('/pipecloud'));
  await dialog.getByText(/当前为本地指南模式/).waitFor();await capture('assistant-desktop');await dialog.getByRole('button',{name:'关闭 AI 助手',exact:true}).click();
  await page.locator('.app-tools-header').getByRole('button',{name:'AI 助手',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByText(/当前为本地指南模式/).waitFor();
  await dialog.getByRole('textbox',{name:'你的需求',exact:true}).fill('继续说明查询步骤');const followup=page.waitForRequest(request=>request.url().includes('/assistant/chat/'));await dialog.getByRole('button',{name:'发送',exact:true}).click();assert.deepEqual((await followup).postDataJSON().messages.map(message=>message.role),['user','assistant','user']);
  await dialog.getByRole('button',{name:'新对话',exact:true}).first().click();await dialog.getByRole('heading',{name:'有什么可以帮你？',exact:true}).waitFor();await page.getByRole('button',{name:'关闭 AI 助手',exact:true}).click();
  await page.goto(`${ui}/pipecloud/files/parser?project_id=${process.env.ERP_TEST_PIPE_PROJECT}`);await page.locator('.business-toolbar').getByRole('heading',{name:/文件上传\/解析/}).waitFor();assert.equal(await page.locator('.business-content .page-header').count(),0);
  await page.goto(`${ui}/pipecloud/libraries/weld-library?project_id=${process.env.ERP_TEST_PIPE_PROJECT}`);
  await page.waitForURL(url=>url.pathname===`/apps/${process.env.ERP_TEST_PIPE_PROJECT}`);
  assert.equal(await page.getByRole('link',{name:'表单搭建',exact:true}).count(),0);
  await capture('cms-form-management');
  await page.goto(`${ui}/pipecloud/prefab/arrival?project_id=${process.env.ERP_TEST_PIPE_PROJECT}`);await page.locator('.business-toolbar h1').filter({hasText:'到货'}).waitFor();await page.locator('.business-toolbar').getByRole('button',{name:'刷新状态',exact:true}).waitFor();
  await page.getByRole('link',{name:'CMS 表单',exact:true}).click();await page.locator('.app-tools-header').getByRole('link',{name:'设计',exact:true}).click();await page.getByRole('tab',{name:'业务表单绑定',exact:true}).click();await page.getByRole('heading',{name:'业务表单绑定',exact:true}).waitFor();
  if(process.env.ERP_TEST_VIEW_SESSION){
   await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_VIEW_SESSION,domain:new URL(ui).hostname,path:'/'}]);
   await page.goto(`${ui}/pipecloud?project_id=${process.env.ERP_TEST_PIPE_PROJECT}`);await page.getByRole('link',{name:'CMS 表单',exact:true}).waitFor();assert.equal(await page.getByRole('link',{name:'应用设计',exact:true}).count(),0);
   assert.equal(await page.getByRole('link',{name:'计算预览',exact:true}).count(),0);
   await page.locator('.business-toolbar').getByRole('button',{name:'操作教程',exact:true}).click();assert.equal(await page.getByRole('dialog').getByRole('button',{name:'开始 材料匹配与锁定',exact:true}).isEnabled(),true);await page.getByRole('button',{name:'关闭教程目录',exact:true}).click();
   await page.getByRole('link',{name:'CMS 表单',exact:true}).click();await page.waitForURL(url=>url.pathname.startsWith('/apps/')&&!url.pathname.endsWith('/design'));assert.equal(await page.getByRole('tab',{name:'业务表单绑定',exact:true}).count(),0);
  }
  await page.waitForLoadState('networkidle');
  assert.deepEqual(errors,[]);
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
