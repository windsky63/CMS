const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 const errors=[],writes=[],dialogs=[];
 let dismissNextDialog=false;
 try{
  const context=await browser.newContext({viewport:{width:1500,height:1000},hasTouch:true}),page=await context.newPage();
  page.on('pageerror',e=>errors.push(e.stack));
  page.on('console',message=>{if(message.type()==='debug')console.log('DEBUG',message.text())});
  page.on('request',request=>{if(request.isNavigationRequest())console.log('NAV',request.url())});
  page.on('request',request=>{if(request.url().includes('/api/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))writes.push(`${request.method()} ${new URL(request.url()).pathname}`)});
  page.on('dialog',dialog=>{dialogs.push(dialog.message());if(dismissNextDialog){dismissNextDialog=false;dialog.dismiss()}else dialog.accept()});
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:'127.0.0.1',path:'/'}]);
  await page.goto(`${process.env.ERP_BROWSER_URL}/home`);
  assert.equal(await page.getByText('教程示例应用',{exact:true}).count(),0,'tutorial example is absent from the real application list');
  const catalog=page.getByRole('dialog',{name:'操作教程目录'}),popover=page.locator('.driver-popover');
  const title=name=>popover.locator('.driver-popover-title').filter({hasText:name}).waitFor();
  let lessonOrigin
  const start=async name=>{
   lessonOrigin=page.url();
   if(!await catalog.isVisible())await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
   await catalog.waitFor();
   assert.equal(await catalog.getByLabel('练习应用',{exact:true}).count(),0);
   await catalog.getByRole('button',{name:`开始 ${name}`,exact:true}).click();
   await popover.waitFor({timeout:20000});
   assert.equal(await page.locator('.tutorial-session-bar').count(),0,'lesson controls stay in the step popover');
   const exit=popover.getByRole('button',{name:'退出教程',exact:true});
   assert.equal(await exit.locator('.mdi-logout').count(),1,'exit uses an icon in the step popover');
  };
  async function returned(){
   await page.waitForURL(lessonOrigin);
   await popover.waitFor({state:'hidden'});
   assert.equal(await catalog.isVisible(),false,'return to the original page without reopening the catalogue');
  }
  async function completed(name){
   await returned();
   await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
   assert.equal(await catalog.locator('.v-alert').count(),0,'reopening starts without previous completion or exit messages');
  }
  await fs.mkdir(process.env.ERP_TEST_SCREENSHOT_DIR,{recursive:true});
  await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
  await catalog.waitFor();
  const categories=catalog.getByRole('tablist',{name:'教程分类'});
  await categories.getByRole('tab',{name:'基础平台',exact:true}).click();
  assert.ok((await catalog.locator('.tutorial-course-group').allTextContents()).every(value=>value==='基础平台'));
  await categories.getByRole('tab',{name:'PipeCloud',exact:true}).click();
  assert.ok((await catalog.locator('.tutorial-course-group').allTextContents()).every(value=>value==='PipeCloud'));
  await categories.getByRole('tab',{name:'全部',exact:true}).click();
  assert.equal(await categories.getByRole('tab',{selected:true}).count(),1);
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'tutorial-catalog.png'),animations:'disabled'});
  await page.setViewportSize({width:390,height:844});
  await page.mouse.move(15,15);
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'tutorial-catalog-mobile.png'),animations:'disabled'});
  const tabsBox=await categories.boundingBox();assert.ok(tabsBox.x>=0&&tabsBox.x+tabsBox.width<=390,'category tabs fit mobile width');
  await page.setViewportSize({width:1500,height:1000});
  const origin=await page.evaluate(()=>performance.timeOrigin);
  await start('创建练习应用');await title('创建应用');
  await page.locator('[data-tour="create-app"]').click();await title('填写名称');
  const appInput=page.locator('[data-tour="app-name"] input');
  const cancel=page.locator('[data-tour="app-editor"]').getByRole('button',{name:'取消',exact:true});
  const cancelBox=await cancel.boundingBox();await page.mouse.click(cancelBox.x+cancelBox.width/2,cancelBox.y+cancelBox.height/2);
  await title('填写名称');assert.equal(await page.locator('[data-tour="app-editor"]').isVisible(),true,'cancel cannot dismiss the active tutorial input');
  await page.locator('[data-tour="app-editor"]').getByRole('button',{name:'关闭应用编辑'}).evaluate(node=>node.click());
  assert.equal(await page.locator('[data-tour="app-editor"]').isVisible(),true,'capture guard also blocks an off-target click');
  await appInput.press('Escape');assert.equal(await page.locator('[data-tour="app-editor"]').isVisible(),true,'Escape cannot cancel an input step');
  await appInput.press('Enter');await title('填写名称');
  await page.locator('[data-tour="app-name"] input').fill('临时应用');
  await page.waitForTimeout(350);await title('填写名称');
  await page.locator('[data-tour="app-editor"] form').evaluate(node=>node.requestSubmit());
  await title('填写名称');assert.equal(await page.locator('[data-tour="app-editor"]').isVisible(),true,'implicit form submission is blocked during input');
  await cancel.evaluate(node=>node.focus());
  assert.equal(await cancel.evaluate(node=>document.activeElement===node),false,'focus cannot move to Cancel');
  await appInput.press('Enter');await title('保存应用');
  assert.equal(await page.locator('[data-tour="app-editor"]').isVisible(),true,'Enter advances the lesson without creating the application');
  await page.locator('[data-tour="save-app"]').click();await completed('创建练习应用');
  assert.equal(await page.evaluate(()=>performance.timeOrigin),origin);
  await start('创建表单与字段');await title('添加表单');
  await page.locator('[data-tour="form-menu"]').click();await title('新建表单');
  await page.locator('[data-tour="new-form-menu-item"]').click();await title('使用空白表单');
  await page.locator('[data-tour="blank-form"]').click();await title('命名表单');
  await page.locator('[data-tour="form-name"] input').fill('临时台账');await popover.getByRole('button',{name:'填写完成',exact:true}).click();await title('进入设计');
  await page.locator('[data-tour="save-form"]').click();await title('保存字段');
  await page.locator('[data-tour="save-schema"]').click();await completed('创建表单与字段');
  await start('新增和查看记录');await title('选择表单');
  await page.locator('[data-tour="form-tree"]').getByText('示例台账',{exact:true}).click();await title('新增记录');
  await page.locator('[data-tour="create-record"]').click();await title('填写编号');
  await page.locator('.record-editor-card [data-field-key="code"] input').fill('EXAMPLE-001');await page.locator('.record-editor-card [data-field-key="code"] input').press('Tab');await title('填写并保存');
  await page.locator('[data-tour="save-record"]').click();await page.getByText('编号不能重复',{exact:true}).waitFor();await title('填写并保存');
  await page.locator('.record-editor-card [data-field-key="code"] input').fill('DEMO-003');
  await page.locator('[data-tour="save-record"]').click();await title('查看记录');
  await fs.mkdir(process.env.ERP_TEST_SCREENSHOT_DIR,{recursive:true});
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'anchored-record.png'),animations:'disabled'});
  const bounds=await page.evaluate(()=>({target:document.querySelector('.driver-active-element')?.getBoundingClientRect().toJSON(),popover:document.querySelector('.driver-popover')?.getBoundingClientRect().toJSON()}));
  assert.ok(bounds.target&&bounds.popover);
  assert.ok(Math.min(Math.abs(bounds.target.bottom-bounds.popover.top),Math.abs(bounds.target.top-bounds.popover.bottom),Math.abs(bounds.target.right-bounds.popover.left),Math.abs(bounds.target.left-bounds.popover.right))<80,'popover follows its target');
  await page.locator('[data-tour="record-view"]').first().click();await title('核对并关闭');await page.locator('.record-view .record-view-heading button').click();await completed('新增和查看记录');
  const {lessons}=await import('../src/plugins/tutorials/lessons.js');
  for(const lesson of lessons.filter(item=>!['platform.application','platform.form','platform.record'].includes(item.id))){
   await start(lesson.title);console.log('LOCATED',lesson.title);
   for(const [index,step] of lesson.steps.entries()){
    await title(step.title);console.log('ACTION',lesson.id,index,step.title);
    if(lesson.id==='platform.roles'&&index===2){
     await page.setViewportSize({width:1500,height:600});
     const pane=page.locator('[data-tour="role-editor"] .v-card-text');
     await page.waitForFunction(()=>{const node=document.querySelector('[data-tour="role-editor"] .v-card-text');return node.scrollHeight>node.clientHeight});
     await pane.evaluate(node=>{node.scrollTop=0});
     const box=await pane.boundingBox(),x=box.x+box.width-10,y=box.y+box.height*.65;
     await page.mouse.move(x,y);await page.mouse.wheel(0,350);
     await page.waitForFunction(()=>document.querySelector('[data-tour="role-editor"] .v-card-text').scrollTop>0);
     await title('勾选行为权限');
     await pane.evaluate(node=>{node.scrollTop=0});
     const touch=await context.newCDPSession(page);
     await touch.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});
     for(let move=1;move<=8;move++){await touch.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x,y:y-move*25}]});await page.waitForTimeout(16)}
     await touch.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
     await page.waitForFunction(()=>document.querySelector('[data-tour="role-editor"] .v-card-text').scrollTop>0);
     await touch.detach();await page.waitForTimeout(300);
     await pane.evaluate(node=>{node.scrollTop=0});
     const gutter=await pane.evaluate(node=>node.offsetWidth-node.clientWidth);
     if(gutter>2){
      await page.mouse.move(box.x+box.width-3,box.y+35);await page.mouse.down();
      await page.mouse.move(box.x+box.width-3,box.y+box.height-35,{steps:10});await page.mouse.up();
      await page.waitForFunction(()=>document.querySelector('[data-tour="role-editor"] .v-card-text').scrollTop>0);
     }
     await page.locator('[data-tour="role-editor"]').getByRole('button',{name:'取消',exact:true}).evaluate(node=>node.click());
     assert.equal(await page.locator('[data-tour="role-editor"]').isVisible(),true,'scrolling does not unlock unrelated controls');
     await pane.evaluate(node=>{node.scrollTop=0});
     await page.setViewportSize({width:1500,height:1000});
     console.log('PASS: wheel, touch pan and scrollbar scrolling keep the tutorial click boundary');
    }
    if(lesson.id==='pipecloud.initial'&&index===4){
     const confirmation=page.locator('[data-tour="initial-import-dialog"]');
     await confirmation.waitFor();
     assert.equal(await confirmation.locator('dd').count(),4);
     await confirmation.getByText('教程示例应用',{exact:true}).waitFor();
     assert.notEqual((await confirmation.locator('.initial-import-count').innerText()).trim(),'—');
     await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'initial-import-confirmation.png'),animations:'disabled'});
    }
    const target=page.locator(step.target).filter({visible:true}).first();
    const box=await target.boundingBox();assert.ok(box&&box.y<1000&&box.y+box.height>0,`automatically scrolled to ${lesson.id}/${index}`);
    if(step.event==='input'){
     const input=target.locator('input,textarea').first();await input.fill(lesson.id==='pipecloud.spool'?'LINE':'tutorial_example');await input.press('Tab');
    }else if(step.event==='change'&&await target.locator('input[type="file"]').count()){
     await popover.getByRole('button',{name:'使用示例文件'}).click();
    }else if(await target.evaluate(node=>node.matches('.v-select,.v-autocomplete')||!!node.querySelector('.v-select,.v-autocomplete'))){
     await target.click();await page.locator('.v-overlay--active [role="option"]').first().click();
    }else if(step.event==='change'){
     await target.locator('input[type="checkbox"]').first().check();
    }else await target.click();
   }
   await completed(lesson.title);console.log('COMPLETED',lesson.id);
  }
  assert.equal(await page.evaluate(()=>performance.timeOrigin),origin,'all tutorial routes remain in the same SPA document');
  await start('创建练习应用');await page.locator('[data-tour="create-app"]').click();await title('填写名称');
  await page.locator('[data-tour="app-name"] input').fill('退出后应丢弃的草稿');
  await popover.getByRole('button',{name:'退出教程',exact:true}).click();await returned();
  await page.locator('[data-tour="app-editor"]').waitFor({state:'hidden'});
  assert.deepEqual(dialogs,[],'exiting a practice discards drafts without a second confirmation');
  const preference=await page.evaluate(()=>({stored:localStorage.getItem('pipecloud.uiTheme'),mode:document.documentElement.dataset.theme}));
  await start('调整主题与悬停提示');await page.locator('[data-tour="workbench-theme"]').click();await page.getByRole('option',{name:'深色',exact:true}).click();await title('切换提示');
  assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),'dark');
  await page.reload();await page.waitForURL(lessonOrigin);
  assert.deepEqual(await page.evaluate(()=>({stored:localStorage.getItem('pipecloud.uiTheme'),mode:document.documentElement.dataset.theme})),preference,'refresh discards preferences and returns to the original page');
  if(!await catalog.isVisible())await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
  await catalog.waitFor();
  assert.deepEqual(writes,[],'tutorial writes must stay entirely in memory');
  await catalog.getByRole('button',{name:'关闭教程目录'}).click();
  const apps=await page.evaluate(async()=>{const response=await fetch('/api/pipecloud/projects/');return response.json()});
  const parser=apps.rows.find(app=>app.plugin_id==='pcf_idf');assert.ok(parser);
  await page.goto(`${process.env.ERP_BROWSER_URL}/pcf_idf?project_id=${parser.id}`);
  await page.getByRole('button',{name:'开始解析',exact:true}).waitFor();
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'parser-workspace-desktop.png'),animations:'disabled'});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'parser-workspace-mobile.png'),animations:'disabled'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'parser workspace fits mobile width');
  await page.setViewportSize({width:1500,height:1000});
  await page.getByRole('button',{name:'本地上传',exact:true}).click();
  await page.locator('.design-upload input[type="file"]').first().setInputFiles(Array.from({length:1000},(_,i)=>({name:`design-${String(i).padStart(4,'0')}.idf`,mimeType:'text/plain',buffer:Buffer.from('IDF')})));
  const selected=page.locator('.design-upload .selected-files').first();await selected.getByText('已选 1000 个文件',{exact:false}).waitFor();
  assert.equal(await selected.locator('.selected-files-row').count(),5,'file selection renders at most five rows');
  const manager=selected;
  await manager.getByRole('textbox',{name:'搜索文件名',exact:true}).fill('design-0015');
  await manager.getByLabel('所属单元',{exact:true}).fill('U-special');
  await manager.getByRole('textbox',{name:'搜索文件名',exact:true}).fill('design-0000');await manager.getByRole('button',{name:'移除 design-0000.idf'}).click();
  await manager.getByRole('textbox',{name:'搜索文件名',exact:true}).fill('design-0015');assert.equal(await manager.getByLabel('所属单元',{exact:true}).inputValue(),'U-special');
  await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'compact-file-manager.png'),animations:'disabled'});
  await page.goto(`${process.env.ERP_BROWSER_URL}/apps/${process.env.ERP_TEST_REAL_APP}?view=tutorial-return#records`);
  await page.locator('[data-tour="create-record"]').click();
  await page.locator('.record-editor-card [data-field-key="code"] input').fill('REAL-UNSAVED');
  await page.evaluate(()=>window.dispatchEvent(new CustomEvent('erp:tutorial-open')));await catalog.waitFor();
  await catalog.getByRole('button',{name:'开始 创建练习应用',exact:true}).click();
  await page.locator('.platform-confirm-dialog').getByRole('button',{name:'取消',exact:true}).click();
  await catalog.getByText('页面切换未完成，请先关闭未保存内容',{exact:true}).waitFor();
  assert.equal(await page.locator('.record-editor-card [data-field-key="code"] input').inputValue(),'REAL-UNSAVED');
  assert.equal(await page.locator('.tutorial-session-bar').count(),0);
  const pendingStart=start('创建练习应用');
  await page.locator('.platform-confirm-dialog').getByRole('button',{name:'确定',exact:true}).click();
  await pendingStart;await title('创建应用');
  await popover.getByRole('button',{name:'退出教程',exact:true}).click();await returned();
  assert.ok(page.url().endsWith('?view=tutorial-return#records'),'return preserves query and fragment');
  await page.goto(`${process.env.ERP_BROWSER_URL}/settings`);
  const originalTheme=await page.evaluate(()=>document.documentElement.dataset.theme);
  await start('调整主题与悬停提示');await title('选择界面主题');
  await page.locator('[data-tour="workbench-theme"]').click();await page.getByRole('option',{name:'深色',exact:true}).click();await title('切换提示');
  await popover.getByRole('button',{name:'退出教程',exact:true}).click();await returned();
  assert.equal(await page.evaluate(()=>document.documentElement.dataset.theme),originalTheme,'same-route exit restores real settings');
  await page.goto(`${process.env.ERP_BROWSER_URL}/tutorials`);await page.waitForURL('**/home');
  assert.equal(await catalog.isVisible(),false,'internal transition cannot become a resting page');
  assert.deepEqual(errors,[]);
  console.log('PASS: one-click SPA start, anchored popovers, automatic advancement, failed-save guard, temporary data');
 }catch(error){console.error(error);for(const page of browser.contexts().flatMap(context=>context.pages())){console.error('BODY',await page.locator('body').innerText());console.error('ERRORS',errors);await fs.mkdir(process.env.ERP_TEST_SCREENSHOT_DIR,{recursive:true});await page.screenshot({path:path.join(process.env.ERP_TEST_SCREENSHOT_DIR,'failure.png')});}throw error}finally{await browser.close()}
})().catch(()=>process.exitCode=1);
