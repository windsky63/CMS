const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 const ui=process.env.ERP_BROWSER_URL,errors=[],offsets=[],sessionRequests=[]
 const context=await browser.newContext({viewport:{width:1440,height:1000}})
 await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}])
 await context.addInitScript(id=>{localStorage.setItem('erp.language','en-US');localStorage.setItem('erp.selectedProjectId',id)},process.env.ERP_TEST_PROJECT)
 const page=await context.newPage();page.setDefaultTimeout(30000)
 page.on('pageerror',error=>errors.push(error.message))
 page.on('console',message=>{if(/Failed to resolve (component|directive)|was accessed during render but is not defined/.test(message.text()))errors.push(message.text())})
 let interrupted=false,first=true,offlineSession=false,expiredSession=false,firstCompletion=true,completionInterrupted=false,uploadSessions=0
 await page.route(`${ui}/api/**`,async route=>{
  const url=new URL(route.request().url()),target=`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`
  if(url.pathname.endsWith('/accounts/session/')&&route.request().method()==='GET'){
   sessionRequests.push(url.href);if(offlineSession)return route.abort('failed')
   if(expiredSession)return route.fulfill({json:{authenticated:false}})
  }
  if(url.pathname.includes('/platform/files/uploads/')&&route.request().method()==='PATCH'){
   offsets.push(Number(route.request().headers()['upload-offset']))
   const response=await route.fetch({url:target})
   assert.equal(response.status(),200,await response.text())
   if(first){first=false;interrupted=true;return route.abort('failed')}
   return route.fulfill({response})
  }
  if(url.pathname.endsWith('/platform/files/uploads/')&&route.request().method()==='POST')uploadSessions++
  if(firstCompletion&&url.pathname.endsWith('/complete/')&&url.pathname.includes('/platform/files/uploads/')){
   const response=await route.fetch({url:target});assert.equal(response.status(),200,await response.text())
   firstCompletion=false;completionInterrupted=true;return route.abort('failed')
  }
  if((interrupted||completionInterrupted)&&url.pathname.includes('/platform/files/uploads/')&&route.request().method()==='GET')return route.abort('failed')
  await route.fulfill({response:await route.fetch({url:target})})
 })
 try{
  await page.goto(`${ui}/management/files`)
  await page.getByRole('heading',{name:/file center/i}).waitFor()
  await page.getByRole('button',{name:'Upload files',exact:true}).click()
  const dialog=page.getByRole('dialog')
  await dialog.locator('input[type=file]').setInputFiles({name:'业务数据.txt',mimeType:'text/plain',buffer:Buffer.alloc(9*1024*1024,97)})
  await dialog.getByRole('button',{name:'Upload',exact:true}).click()
  await dialog.getByRole('alert').filter({hasText:/network|connection/i}).waitFor()
  interrupted=false
  await dialog.getByRole('button',{name:'Upload',exact:true}).click()
  await dialog.getByRole('alert').filter({hasText:/network|connection/i}).waitFor()
  completionInterrupted=false
  await dialog.getByRole('button',{name:'Upload',exact:true}).click()
  await dialog.waitFor({state:'hidden'})
  await page.getByRole('cell',{name:'业务数据.txt',exact:true}).waitFor()
  assert.deepEqual(offsets,[0,8*1024*1024])
  assert.equal(uploadSessions,1,'retrying a lost completion must reuse the same upload')
  const authModule=await page.evaluate(()=>performance.getEntriesByType('resource').find(entry=>new URL(entry.name).pathname==='/src/services/authState.js').name)
  await page.evaluate(async url=>{const auth=await import(url);await auth.refreshAuth(true)},authModule)
  const initial=sessionRequests.length
  for(const path of ['/management/tasks','/management/roles','/management/directory','/settings']){
   await page.locator('#app').evaluate(async(root,path)=>{await root.__vue_app__.config.globalProperties.$router.push(path)},path)
  }
  assert.equal(sessionRequests.length,initial,'route navigation should reuse the initialized session')
  await page.getByRole('heading',{name:'System settings',exact:true}).waitFor().catch(async error=>{console.error('Settings diagnostics:',page.url(),await page.locator('body').innerText(),errors);throw error})
  offlineSession=true
  const loggedIn=await page.evaluate(async url=>{const auth=await import(url);try{await auth.refreshAuth(true)}catch{}return auth.authenticated.value},authModule)
  assert.equal(loggedIn,true)
  assert.ok(!page.url().includes('/login'))
  offlineSession=false
  expiredSession=true
  await page.evaluate(async url=>{const auth=await import(url);await auth.refreshAuth(true)},authModule)
  await page.waitForURL('**/login?**')
  expiredSession=false
  await page.goto(`${ui}/settings`)
  await page.getByRole('heading',{name:'System settings',exact:true}).waitFor()
  await page.evaluate(()=>window.dispatchEvent(new Event('erp:unauthorized')))
  await page.waitForURL('**/login?**')
  await page.getByRole('heading',{name:'Sign in',exact:true}).waitFor()
  assert.deepEqual(errors,[])
  const unknown=await browser.newContext()
  await unknown.addInitScript(()=>localStorage.setItem('erp.language','en-US'))
  const offline=await unknown.newPage()
  await offline.route(`${ui}/api/**`,route=>route.abort('failed'))
  await offline.goto(`${ui}/home`)
  await offline.waitForURL('**/connection-error?**').catch(async error=>{console.error('Offline diagnostics:',offline.url(),await offline.locator('body').innerText());throw error})
  await offline.getByRole('button',{name:'Retry connection',exact:true}).waitFor()
 }finally{for(const ctx of browser.contexts())for(const page of ctx.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
