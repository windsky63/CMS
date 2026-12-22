const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
(async () => {
 const browser = await chromium.launch({ headless: true, ...(process.env.ERP_BROWSER_EXECUTABLE ? {executablePath:process.env.ERP_BROWSER_EXECUTABLE} : {}) });
 try {
  const context = await browser.newContext(), page = await context.newPage(), errors = [], ui = process.env.ERP_BROWSER_URL;
  page.on('pageerror',error=>errors.push(error.message));
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.addInitScript(id=>localStorage.setItem('erp.selectedProjectId',id),process.env.ERP_TEST_PROJECT);
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})});
  const apps=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/pipecloud/projects/');
  await page.goto(`${ui}/dashboard`);assert.equal((await apps).status(),200);
  await page.getByRole('button',{name:'添加指标',exact:true}).click();
  let dialog=page.getByRole('dialog');
  await dialog.getByRole('textbox',{name:'指标名称',exact:true}).fill('订单总数');
  if(process.env.ERP_TEST_RELATED==='1'){
   for(const [label,option] of [['来源表单','订单金额'],['关联维度来源（可选）','客户'],['关联表分组字段','区域']]){
    await dialog.getByRole('combobox',{name:label,exact:true}).press('ArrowDown');await page.getByRole('option',{name:option,exact:true}).click();
   }
  }
  await dialog.getByRole('button',{name:'保存指标',exact:true}).click();
  await page.getByRole('heading',{name:'订单总数',exact:true}).waitFor();
  if(process.env.ERP_TEST_RELATED==='1')await page.getByRole('cell',{name:'华东',exact:true}).waitFor();
  await page.getByRole('button',{name:'查看记录',exact:true}).click();
  await page.getByRole('dialog').getByText('BOARD-001',{exact:true}).waitFor();
  await page.getByRole('button',{name:'关闭',exact:true}).click();
  page.on('dialog',dialog=>dialog.accept());
  await page.getByRole('button',{name:'删除',exact:true}).click();
  await page.getByText('暂无已配置指标。',{exact:true}).waitFor();
  await page.getByRole('button',{name:'版本历史',exact:true}).click();
  dialog=page.getByRole('dialog');
  await dialog.getByRole('listitem').filter({hasText:'版本 1'}).getByRole('button',{name:'恢复',exact:true}).click();
  await page.getByRole('heading',{name:'订单总数',exact:true}).waitFor();
  assert.deepEqual(errors,[]);
 } finally {
  for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});
  await browser.close();
 }
})().catch(error=>{console.error(error);process.exit(1)});
