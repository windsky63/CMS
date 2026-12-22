const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try{
  const context=await browser.newContext({viewport:{width:1600,height:1000}})
  const page=await context.newPage(),ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT,table=process.env.ERP_TEST_TABLE,errors=[]
  page.on('pageerror',error=>errors.push(error.message))
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}])
  await page.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:process.env.ERP_TEST_BACKEND+url.pathname+url.search})})})
  await page.goto(`${ui}/apps/${app}/design?form=${table}&tab=workflow`)
  await page.locator('.flow-canvas').waitFor()
  assert.equal(await page.locator('.canvas-tools button').first().innerText(),'')
  await page.locator('.canvas-node').click()
  await page.getByRole('button',{name:'删除节点',exact:true}).click()
  const join=page.locator('.flow-palette').getByRole('button',{name:'汇合点',exact:true})
  await join.hover()
  const tooltip=page.getByRole('tooltip').filter({hasText:'并行派发组内审批'})
  await tooltip.waitFor()
  const tipBox=await tooltip.locator('.v-overlay__content').boundingBox(),buttonBox=await join.boundingBox()
  assert.ok(tipBox.x>=buttonBox.x+buttonBox.width)
  await join.click()
  await page.getByRole('textbox',{name:'流程名称',exact:true}).fill('并行与子流程')
  async function assign(card){
   const field=card.getByRole('combobox',{name:'处理人员',exact:true})
   await field.locator('xpath=ancestor::*[contains(@class,"v-field")][1]').click()
   const popupId=await field.getAttribute('aria-controls')
   const popup=page.locator('[id="'+popupId+'"]')
   await popup.getByRole('option',{name:'canvas_owner',exact:true}).click()
   await field.focus()
   await page.keyboard.press('Escape')
   await popup.waitFor({state:'hidden'})
  }
  const children=page.locator('.composite-editor > .v-card')
  assert.equal(await children.count(),2)
  await assign(children.nth(0));await assign(children.nth(1))
  await page.locator('.flow-palette').getByRole('button',{name:'子流程',exact:true}).click()
  await assign(page.locator('.flow-properties .flow-node:visible .composite-editor > .v-card').first())
  const published=page.waitForResponse(response=>response.request().method()==='POST'&&new URL(response.url()).pathname.endsWith('/workflows/definitions/'))
  await page.getByRole('button',{name:'发布流程',exact:true}).click()
  assert.equal((await published).status(),200)
  await page.reload()
  await page.locator('.canvas-node').filter({hasText:'汇合点'}).waitFor()
  assert.equal(await page.locator('.canvas-node').count(),2)
  const states=await page.evaluate(async({app,table})=>{
   const prefix='/api/pipecloud'
   async function post(path,body){
    const csrf=await (await fetch(prefix+'/accounts/csrf/')).json()
    const response=await fetch(prefix+path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf.token},body:JSON.stringify(body)})
    const result=await response.json()
    if(!response.ok)throw new Error(JSON.stringify(result))
    return result
   }
   const row=(await post(`/business-tables/${table}/rows/?project_id=${app}`,{schemaRevision:1,values:{code:'CANVAS-1'}})).row
   let instance=(await post(`/workflows/instances/?project_id=${app}`,{row_id:row.id,row_revision:row.revision})).instance
   const states=[{status:instance.status,pending:instance.pending_tasks.length,position:instance.node}]
   for(let i=0;i<3;i++){
    instance=(await post(`/workflows/instances/${instance.id}/?project_id=${app}`,{action:'approve',revision:instance.revision,task_id:instance.pending_tasks[0].id})).instance
    states.push({status:instance.status,pending:instance.pending_tasks.length,position:instance.node})
   }
   return states
  },{app,table})
  assert.deepEqual(states.map(state=>state.pending),[2,1,1,0])
  assert.deepEqual(states.map(state=>state.status),['running','running','running','approved'])
  assert.ok(states[2].position.includes('子流程'))
  assert.deepEqual(errors,[])
 }finally{
  for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'})
  await browser.close()
 }
})().catch(error=>{console.error(error);process.exit(1)})
