const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try{
  const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage(),ui=process.env.ERP_BROWSER_URL,errors=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('dialog',dialog=>dialog.accept());
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  await page.addInitScript(id=>localStorage.setItem('erp.selectedProjectId',id),process.env.ERP_TEST_PROJECT);
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})});
  async function choose(scope,label,text){await scope.getByRole('combobox',{name:label,exact:true}).locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();await page.getByRole('option',{name:text,exact:true}).click()}
  await page.goto(`${ui}/tables`);
  await page.getByRole('button',{name:'导入',exact:true}).click();
  let dialog=page.getByRole('dialog');
  await dialog.locator('input[type=file]').setInputFiles({name:'orders.csv',mimeType:'text/csv',buffer:Buffer.from('编号,金额,状态\nCHAIN-001,20.00,draft\n')});
  await dialog.getByRole('button',{name:'读取文件',exact:true}).click();
  await dialog.getByRole('button',{name:'预检',exact:true}).click();
  await dialog.getByRole('button',{name:'确认导入',exact:true}).click();
  await dialog.getByText('导入已提交，请到后台管理的任务中心查看执行结果。',{exact:true}).waitFor();
  await dialog.getByRole('button',{name:'关闭',exact:true}).click();
  await page.goto(`${ui}/management/tasks`);
  await page.getByRole('row').filter({hasText:'导入 · 链路订单'}).getByText('已完成',{exact:true}).waitFor({timeout:30000});
  await page.goto(`${ui}/tables`);await page.getByRole('row').filter({hasText:'CHAIN-001'}).waitFor();
  await page.goto(`${ui}/workflows`);
  await page.getByRole('button',{name:'配置流程',exact:true}).click();dialog=page.getByRole('dialog');
  assert.equal(await dialog.getByRole('checkbox',{name:'仅符合条件时进入此节点',exact:true}).first().isChecked(),true);
  await dialog.locator('.canvas-node').nth(1).click();
  await dialog.locator('.flow-properties').getByRole('spinbutton',{name:'超时提醒（小时，留空不提醒）',exact:true}).fill('2');
  assert.equal(await dialog.getByRole('textbox',{name:'写回固定值',exact:true}).inputValue(),'approved');
  await dialog.getByRole('button',{name:'发布流程',exact:true}).click();await dialog.waitFor({state:'hidden'});
  await page.getByRole('button',{name:'发起审批',exact:true}).click();dialog=page.getByRole('dialog');
  await choose(dialog,'选择审批流程','链路审批');
  await dialog.getByRole('combobox',{name:'选择业务记录',exact:true}).locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click();await page.getByRole('option').filter({hasText:'CHAIN-001'}).click();
  await dialog.getByRole('textbox',{name:'审批标题（可选）',exact:true}).fill('链路订单审核');
  const created = page.waitForResponse(response => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith('/workflows/instances/'));
  await dialog.getByRole('button',{name:'提交审批',exact:true}).click();
  assert.ok((await created).ok());
  // The worker advances the deadline asynchronously. The home inbox loads once on entry.
  await page.waitForFunction(async id=>{
    const response=await fetch(`/api/pipecloud/notifications/?project_id=${id}`);
    return response.ok && (await response.json()).rows.some(item=>item.title==='审批超时待处理 · 链路订单审核');
  },process.env.ERP_TEST_PROJECT,{polling:250,timeout:30000});
  await page.goto(`${ui}/`);
  await page.getByRole('listitem').filter({hasText:'审批超时待处理 · 链路订单审核'}).getByRole('link',{name:'查看',exact:true}).click({timeout:30000});
  dialog=page.getByRole('dialog');await dialog.getByRole('button',{name:'同意',exact:true}).click();
  await dialog.getByText('已通过',{exact:true}).waitFor();
  await page.goto(`${ui}/tables`);await page.getByRole('row').filter({hasText:'CHAIN-001'}).getByText('approved',{exact:true}).waitFor();
  await page.goto(`${ui}/ai`);await page.getByRole('textbox',{name:'你的需求',exact:true}).fill('统计审批通过的订单');
  await page.getByRole('button',{name:'发送',exact:true}).click();
  await page.getByRole('heading',{name:'待确认操作 · dashboard_plan_metrics',exact:true}).waitFor();
  await page.getByRole('button',{name:'确认执行',exact:true}).click();await page.getByText(/操作计划已执行/).waitFor();
  await page.goto(`${ui}/dashboard`);await page.getByRole('heading',{name:'审批通过金额',exact:true}).waitFor();
  await page.getByRole('button',{name:'查看记录',exact:true}).click();await page.getByRole('dialog').getByText('CHAIN-001',{exact:true}).waitFor();
  assert.deepEqual(errors,[]);
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
