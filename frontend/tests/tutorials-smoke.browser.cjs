const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
(async()=>{
 const {lessons}=await import(pathToFileURL(path.resolve(__dirname,'../src/plugins/tutorials/lessons.js')));
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try {
  const context=await browser.newContext({viewport:{width:1500,height:1000}}),page=await context.newPage(),errors=[];
  page.setDefaultTimeout(12000);
  page.on('pageerror',error=>errors.push(error.message));
  const ui=process.env.ERP_BROWSER_URL;
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})});});
  for(const lesson of lessons){
   const app=lesson.application==='pipecloud'?process.env.ERP_TEST_PIPE_PROJECT:process.env.ERP_TEST_PROJECT;
   await page.goto(`${ui}/apps/${app}`);
   await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
   const catalog=page.getByRole('dialog',{name:'操作教程目录'});
   await catalog.getByRole('button',{name:`开始${lesson.title}`,exact:true}).click();
   const coach=page.locator('.tutorial-coach');
   try {
    await page.locator(`${lesson.steps[0].target}.tutorial-target`).first().waitFor({state:'visible'});
   } catch(error){console.error('FAILED COURSE',lesson.id,await page.locator('body').innerText());throw error;}
   assert.equal(await coach.getByRole('button',{name:lesson.steps.length===1?'完成练习':'下一步',exact:true}).isEnabled(),false);
   await coach.getByRole('button',{name:'暂停练习',exact:true}).click();
   assert.equal(await page.locator('.tutorial-target').count(),0);
   console.log('Located',lesson.id);
  }
  assert.deepEqual(errors,[]);
  console.log(`All ${lessons.length} guided courses locate their first operation`);
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1});
