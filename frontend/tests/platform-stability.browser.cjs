const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises'),path=require('node:path')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try{
  const context=await browser.newContext({viewport:{width:1920,height:1080}}),page=await context.newPage()
  const ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT,other=process.env.ERP_TEST_OTHER_PROJECT,form=process.env.ERP_TEST_TABLE,errors=[],requests=[]
  page.setDefaultTimeout(25000);page.on('pageerror',error=>errors.push(error.message))
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}])
  let releasePermission,permissionStarted,holdPermission=false,holdDesignPermission=false,releaseDesignPermission,designPermissionStarted
  await page.route(`${ui}/api/**`,async route=>{
   const url=new URL(route.request().url());requests.push({path:url.pathname,search:url.search,method:route.request().method()})
   if(holdDesignPermission&&url.pathname.endsWith('/accounts/me/')&&url.searchParams.get('project_id')===app&&url.searchParams.get('permission_probe')==='concurrent'){
    holdDesignPermission=false;designPermissionStarted?.();await new Promise(resolve=>{releaseDesignPermission=resolve})
   }
   if(holdPermission&&url.pathname.endsWith('/accounts/me/')&&url.searchParams.get('project_id')===other){
    holdPermission=false;permissionStarted?.();await new Promise(resolve=>{releasePermission=resolve})
   }
   await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})
  })
  await page.goto(`${ui}/pipecloud/home?project_id=${app}`)
  const settings=page.locator('.project-settings-panel'),select=settings.locator('.v-select')
  await select.waitFor();await page.locator('.initialization-dashboard-panel').waitFor()
  assert.equal(await settings.getByRole('button',{name:'新建项目应用',exact:true}).count(),0)
  assert.equal(await settings.getByRole('link',{name:'切换应用',exact:true}).count(),0)
  assert.equal(await page.locator('v-card').count(),0,'dynamic cards must be real Vuetify components')
  assert.equal(await page.locator('.initialization-dashboard-panel').evaluate(el=>el.classList.contains('v-card')),true)
  for(const width of [1920,3840]){
   await page.setViewportSize({width,height:1080})
   await page.goto(`${ui}/pipecloud/home?project_id=${app}`)
   await page.waitForLoadState('networkidle')
   try{await page.waitForFunction(()=>{const input=document.querySelector('.project-settings-panel .v-select');return input&&input.getBoundingClientRect().height<100})}
   catch(error){console.error('HOME LAYOUT',width,await page.locator('body').innerText(),errors);throw error}
   const dimensions=await select.boundingBox();assert.ok(dimensions.height<100,`select height at ${width}: ${dimensions.height}`)
   const alert=page.locator('.project-init-alert')
   if(await alert.count())assert.equal(await alert.evaluate(el=>el.scrollHeight<=el.clientHeight+2),true,'initialization message must not be clipped')
   assert.ok((await settings.boundingBox()).height<500,'project settings should fit its content')
  }
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('heading',{name:'请使用电脑访问 PipeCloud',exact:true}).waitFor()
  await page.setViewportSize({width:1920,height:1080})
  await page.goto(`${ui}/pipecloud/home?project_id=${app}`)
  await page.waitForLoadState('networkidle')
  const artifacts=path.resolve(__dirname,'../../.dev-logs/platform-stability');await fs.mkdir(artifacts,{recursive:true})
  await page.screenshot({path:path.join(artifacts,'scheduling-home.png'),fullPage:true})
  requests.length=0
  await page.goto(`${ui}/apps/${app}/design?form=${form}`)
  await page.locator('.control-palette').waitFor()
  await page.waitForLoadState('networkidle')
  const designStarted=new Promise(resolve=>{designPermissionStarted=resolve});holdDesignPermission=true
  await page.evaluate(app=>{
   import('/src/api/http.js').then(({requestJson})=>{
    window.permissionReadProbe=Promise.all([requestJson(`/accounts/me/?project_id=${app}&permission_probe=concurrent`),requestJson(`/accounts/me/?permission_probe=concurrent&project_id=${app}`)]).then(result=>{window.permissionReadResults=result})
    window.permissionReadersJoined=true
   })
  },app)
  await designStarted
  await page.waitForFunction(()=>window.permissionReadersJoined)
  const permissionReads=()=>requests.filter(item=>item.path.endsWith('/accounts/me/')&&new URLSearchParams(item.search).get('permission_probe')==='concurrent')
  assert.equal(permissionReads().length,1,'concurrent application permission readers share one account lookup')
  releaseDesignPermission()
  await page.waitForFunction(()=>window.permissionReadResults?.length===2)
  await page.waitForLoadState('networkidle')
  const completedReads=permissionReads().length
  await page.evaluate(app=>import('/src/api/http.js').then(({requestJson})=>requestJson(`/accounts/me/?project_id=${app}&permission_probe=concurrent`)),app)
  assert.equal(permissionReads().length,completedReads+1,'a later permission check fetches again instead of using a cached result')
  assert.equal(requests.filter(item=>item.path.endsWith('/business-tables/')).length,1,'reuse the application catalog in the form designer')
  assert.equal(requests.filter(item=>item.path.includes(`/tables/${form}/query/`)).length,0,'designer does not query records')
  assert.equal(requests.filter(item=>item.path.includes(`/tables/${form}/capabilities/`)).length,0,'designer does not fetch runtime actions')
  await page.goto(`${ui}/workflows?project_id=${app}`)
  const assistant=page.locator('.app-tools-header').getByRole('button',{name:'AI 助手',exact:true})
  await assistant.waitFor();await page.waitForFunction(()=>!document.querySelector('.app-tools-header button[aria-label="AI 助手"]').hasAttribute('aria-disabled'))
  const appearance=await assistant.evaluate(el=>({color:getComputedStyle(el).color,opacity:getComputedStyle(el).opacity}))
  await assistant.evaluate(el=>{window.reviewAssistant=el})
  const started=new Promise(resolve=>{permissionStarted=resolve});holdPermission=true
  await page.getByRole('combobox',{name:'当前应用',exact:true}).press('ArrowDown')
  await page.getByRole('option',{name:'Header switch target',exact:true}).click()
  await started
  await page.waitForFunction(()=>document.querySelector('.app-tools-header button[aria-label="AI 助手"]').getAttribute('aria-disabled')==='true')
  assert.equal(await assistant.evaluate(el=>el===window.reviewAssistant),true,'button stays mounted during permission refresh')
  assert.deepEqual(await assistant.evaluate(el=>({color:getComputedStyle(el).color,opacity:getComputedStyle(el).opacity})),appearance)
  await assistant.dispatchEvent('click')
  assert.equal(await page.getByRole('dialog',{name:'AI 助手侧栏',exact:true}).isVisible(),false,'permission refresh blocks opening the assistant')
  releasePermission()
  await page.waitForFunction(()=>!document.querySelector('.app-tools-header button[aria-label="AI 助手"]').hasAttribute('aria-disabled'))
  assert.equal(await assistant.evaluate(el=>el===window.reviewAssistant),true)
  await assistant.click();await page.getByRole('dialog',{name:'AI 助手侧栏',exact:true}).waitFor()
  assert.deepEqual(errors,[])
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'ignoreErrors'});await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
