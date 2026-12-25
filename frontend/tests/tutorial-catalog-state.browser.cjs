const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
 const browser = await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try {
  const ui=process.env.ERP_BROWSER_URL;
  const context=await browser.newContext({viewport:{width:1400,height:1000}});
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  const page=await context.newPage(),errors=[];
  let failNext=false;
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/api/pipecloud/**',async route=>{
   const url=new URL(route.request().url());
   if(failNext&&url.pathname.endsWith('/tutorials/example/')){
    failNext=false;await route.fulfill({status:400,contentType:'application/json',body:JSON.stringify({error:'本次教程启动失败'})});return;
   }
   await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})});
  });
  await page.goto(`${ui}/home`);
  const catalog=page.getByRole('dialog',{name:'操作教程目录'}),popover=page.locator('.cms-tutorial-popover');
  const open=async()=>{
   await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
   await catalog.waitFor();
   assert.equal(await catalog.locator('.v-alert').count(),0,'new opening has no previous feedback');
   assert.equal(await catalog.getByRole('textbox',{name:'搜索想学习的操作'}).inputValue(),'');
  };
  const close=()=>catalog.getByRole('button',{name:'关闭教程目录'}).click();
  const start=()=>catalog.getByRole('button',{name:'开始 创建练习应用',exact:true}).click();
  const title=text=>popover.locator('.driver-popover-title').filter({hasText:text}).waitFor();
  const returned=async()=>{await page.waitForURL(`${ui}/home`);await popover.waitFor({state:'hidden'});};
  await open();failNext=true;await start();
  await catalog.locator('.v-alert').waitFor();
  await catalog.getByRole('textbox',{name:'搜索想学习的操作'}).fill('上次搜索');
  await close();await open();
  await start();await title('创建应用');
  await popover.getByRole('button',{name:'退出教程',exact:true}).click();await returned();
  await open();await start();await title('创建应用');
  await page.locator('[data-tour="create-app"]').click();await title('填写名称');
  await page.locator('[data-tour="app-name"] input').fill('临时教程应用');
  await page.locator('[data-tour="app-name"] input').press('Enter');await title('保存应用');
  await page.locator('[data-tour="save-app"]').click();await returned();
  await open();await close();
  assert.deepEqual(errors,[]);
  await page.unrouteAll({behavior:'wait'});await context.close();
  console.log('Tutorial catalog resets previous error, exit, completion and search state; current errors remain visible.');
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
