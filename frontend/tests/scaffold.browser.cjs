const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try{
  const context=await browser.newContext(),page=await context.newPage(),ui=process.env.ERP_BROWSER_URL,errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})});
  await page.goto(`${ui}/`);
  await page.locator('.application-tile').filter({hasText:'Second workspace'}).click();
  await page.waitForURL(new RegExp(`/apps/${process.env.ERP_TEST_PROJECT}$`));
  await page.getByRole('button',{name:'新增记录',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await dialog.getByRole('textbox',{name:'Code',exact:true}).fill('GENERATED-001');
  await dialog.getByRole('button',{name:'保存记录',exact:true}).click();
  await page.getByRole('row').filter({hasText:'GENERATED-001'}).waitFor();
  const response=await page.evaluate(async id=>{const result=await fetch(`/api/pipecloud/browser_starter/?project_id=${id}`);return {status:result.status,body:await result.json()}},process.env.ERP_TEST_PROJECT);
  assert.equal(response.status,200);assert.equal(response.body.project_id,Number(process.env.ERP_TEST_PROJECT));
  assert.deepEqual(errors,[]);
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
