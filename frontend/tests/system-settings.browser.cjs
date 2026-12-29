const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 let page;
 try{
  const context=await browser.newContext({viewport:{width:1440,height:1000}}),ui=process.env.ERP_BROWSER_URL,plugin=process.env.ERP_TEST_SETTINGS_PLUGIN==='1',errors=[];
  page=await context.newPage();
  page.on('pageerror',error=>errors.push(error.message));
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.addInitScript(project=>{
   if(!localStorage.getItem('pipecloud.uiTheme'))localStorage.setItem('pipecloud.uiTheme','pipecloudGray');
   if(project)localStorage.setItem('erp.selectedProjectId',project);
  },process.env.ERP_TEST_PROJECT);
  await page.route('**/api/pipecloud/**',async route=>{
   const url=new URL(route.request().url());
   await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})});
  });
  await page.goto(`${ui}/home`);
  await page.getByRole('button',{name:'搜索应用',exact:true}).click()
  const appSearch=page.getByRole('textbox',{name:'搜索应用',exact:true})
  await appSearch.fill('不存在的应用')
  await appSearch.press('Enter')
  await appSearch.waitFor({state:'hidden'})
  await page.getByRole('button',{name:'搜索应用',exact:true}).click()
  assert.equal(await appSearch.inputValue(),'不存在的应用')
  await appSearch.fill('')
  await appSearch.press('Escape')
  await page.locator('.account-trigger').click();
  await page.locator('.account-menu').getByText('系统设置',{exact:true}).click();
  await page.waitForURL('**/settings');
  await page.getByRole('heading',{name:'系统设置',exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'切换主题',exact:true}).count(),0);
  await page.waitForFunction(()=>document.documentElement.dataset.theme==='gray');
  async function choose(label,name){
   const input=page.getByRole('combobox',{name:label,exact:true});
   await input.locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();
   const menu=await input.getAttribute('aria-controls');
   await page.locator(`[id="${menu}"]`).getByRole('option',{name,exact:true}).click();
  }
  await choose('前台主题','深色');
  await page.waitForFunction(()=>document.documentElement.dataset.theme==='dark');
  await choose('后台主题','灰色');
  await page.goto(`${ui}/management`);
  await page.waitForFunction(()=>document.documentElement.dataset.palette==='workbench'&&document.documentElement.dataset.theme==='gray');
  await page.goto(`${ui}/settings`);
  await choose('后台主题','跟随前台');
  await page.goto(`${ui}/management`);
  await page.waitForFunction(()=>document.documentElement.dataset.palette==='workbench'&&document.documentElement.dataset.theme==='dark');
  await page.goto(`${ui}/settings`);
  await page.getByLabel('启用悬浮提示',{exact:true}).uncheck();
  await page.reload();
  assert.equal(await page.getByLabel('启用悬浮提示',{exact:true}).isChecked(),false);
  assert.equal(await page.evaluate(()=>localStorage.getItem('pipecloud.managementTheme')),'shared');
  if(plugin){
   await page.getByRole('heading',{name:'PipeCloud',exact:true}).waitFor();
   const button=page.getByRole('button',{name:'AI 助手',exact:true});
   await button.waitFor();
   assert.equal(await button.locator('.mdi-robot-outline').count(),1);
   assert.equal((await button.innerText()).trim(),'');
   await button.click();
   await page.getByRole('heading',{name:'AI 助手',exact:true}).waitFor();
   await page.getByRole('button',{name:'关闭 AI 助手',exact:true}).click();
   await page.getByLabel('折叠 PipeCloud 侧栏',{exact:true}).check();
   await page.getByRole('tab',{name:'业务导航',exact:true}).click();
   await page.locator('.navigation-preference').first().waitFor()
   await page.getByRole('tab',{name:'业务看板',exact:true}).click()
   await page.locator('.component-group').first().waitFor()
   await page.getByRole('tab',{name:'首页组件',exact:true}).click()
   const first=page.locator('.pipecloud-preferences .component-tree:visible .component-leaf input').first();
   await first.check();
   await choose('界面语言','English');
   await page.reload();
   assert.equal(await page.getByLabel('Collapse PipeCloud sidebar',{exact:true}).isChecked(),true);
   assert.equal(await page.evaluate(()=>localStorage.getItem('erp.language')),'en-US');
   assert.equal(await page.getByText('运行日志',{exact:true}).count(),0);
   assert.equal(await page.getByText('消息位置',{exact:true}).count(),0);
  }else{
   await choose('界面语言','English');
   await page.getByRole('heading',{name:'System settings',exact:true}).waitFor();
   await page.reload();
   await page.getByRole('heading',{name:'System settings',exact:true}).waitFor();
   await choose('Interface language','简体中文');
   assert.equal(await page.getByRole('heading',{name:'PipeCloud',exact:true}).count(),0);
  }
  if(plugin) await choose('Interface language','简体中文');
  await page.getByRole('button',{name:'恢复默认',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'取消',exact:true}).click();
  assert.equal(await page.evaluate(()=>localStorage.getItem('pipecloud.uiTheme')),'pipecloudDark');
  await page.getByRole('button',{name:'恢复默认',exact:true}).click();
  // Simulate a denied browser preference write. Only the dialog should report it.
  await page.evaluate(()=>{
    const save=Storage.prototype.setItem
    Storage.prototype.setItem=function(key,value){
      if(key==='pipecloud.uiTheme'){Storage.prototype.setItem=save;throw Error('测试设置写入失败')}
      return save.call(this,key,value)
    }
  })
  await page.getByRole('dialog').getByRole('button',{name:'确认恢复',exact:true}).click();
  await page.getByRole('dialog').getByText('测试设置写入失败').waitFor({timeout:4000});
  assert.equal(await page.getByText('测试设置写入失败').count(),1)
  await page.getByRole('dialog').getByRole('button',{name:'确认恢复',exact:true}).click();
  await page.getByRole('dialog').waitFor({state:'hidden'});
  await page.waitForFunction(()=>document.documentElement.dataset.theme==='light');
  assert.equal(await page.evaluate(()=>localStorage.getItem('pipecloud.managementTheme')),'shared');
  assert.equal(await page.getByLabel('启用悬浮提示',{exact:true}).isChecked(),true);
  if(plugin)assert.equal(await page.getByLabel('折叠 PipeCloud 侧栏',{exact:true}).isChecked(),false);
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.deepEqual(errors,[]);
  console.log('Settings entry, theme persistence, plugin migration, reset, mobile layout and assistant icon passed.');
 }finally{if(page)await page.unrouteAll({behavior:'wait'});await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
