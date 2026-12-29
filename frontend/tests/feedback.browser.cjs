// Uses actual Vite modules with synthetic browser responses. No calls to a CMS database.
const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.ERP_BROWSER_EXECUTABLE,headless:true})
 try {
  const page=await browser.newPage()
  const ui=process.env.ERP_BROWSER_URL
  await page.route('**/*',route=>{
   const url=new URL(route.request().url())
   if(url.pathname==='/isolated')return route.fulfill({contentType:'text/html',body:'<div id="test"></div>'})
   if(url.origin===ui&&!url.pathname.startsWith('/api/')&&route.request().method()==='GET')return route.continue()
   return route.abort()
  })
  await page.goto(ui+'/isolated')
  const result=await page.evaluate(async()=>{
   localStorage.setItem('erp.selectedProjectId','9')
   const {requestJson,postFormWithUploadProgress}=await import('/src/api/http.js')
   const state=await import('/src/plugins/pipecloud/business/services/pipecloudState.js')
   let successes=0
   window.addEventListener('erp:request-success',()=>successes++)
   let reply
   window.fetch=async path=>path.includes('/csrf/')?Response.json({token:'test'}):reply(path)
   const submit=()=>requestJson('/mock/',{method:'POST',headers:{'X-CSRFToken':'mock'}})
   async function failure(action){
    try{await action();throw Error('Unexpected success')}catch(e){return [e.message,!!e.uncertain,e.status]}
   }
   const failures=[]
   for(const raw of ['<html>login</html>','{"invalid":','']){
    reply=()=>new Response(raw)
    failures.push(await failure(submit))
   }
   reply=()=>Promise.reject(new TypeError('network'))
   failures.push(await failure(submit))
   reply=()=>Response.json({error:'Traceback SQLSTATE private content'},{status:500})
   failures.push(await failure(submit))
   reply=()=>Response.json({error:'denied'},{status:403})
   const denied=await failure(submit)
   window.XMLHttpRequest=class extends EventTarget {
    upload=new EventTarget()
    open(){} setRequestHeader(){} getResponseHeader(){return ''}
    send(){this.status=200;this.responseText='truncated';this.dispatchEvent(new Event('load'))}
   }
   failures.push(await failure(()=>postFormWithUploadProgress('/mock/',new FormData())))
   const falseSuccesses=successes
   reply=()=>new Response(null,{status:204})
   const empty=await submit()
   reply=()=>Response.json({error:'matched failed'},{status:400})
   const submitted=await state.runAction('material-locking')
   reply=()=>Response.json({modules:[]})
   await state.loadSummary()
   const retained=state.errorMessage.value
   reply=()=>Response.json({job:{status:'failed',id:3,error:'rejected by worker'}})
   const failed=await state.runAction('welding-pre-schedule')
   const reason=state.errorMessage.value
   reply=()=>Response.json({job:{status:'cancelled',id:4}})
   const cancelled=await state.runAction('weld-pre-schedule')
   const cancelError=state.errorMessage.value
   reply=path=>path.includes('/jobs/7/')?Response.json({error:'poll failed'},{status:400}):Response.json({job:{id:7,status:'running'}})
   const interrupted=await state.runAction('future-schedule')
   const interruptedMessage=state.errorMessage.value
   reply=()=>Response.json({job:{status:'succeeded',id:5,result:{ok:true}}})
   const done=await state.runAction('material-locking')
   return {interrupted,interruptedMessage,falseSuccesses,empty,failures,denied,submitted,retained,failed,reason,cancelled,cancelError,done}
  })
  assert.equal(result.falseSuccesses,0)
  assert.deepEqual(result.empty,{})
  assert.deepEqual(result.denied,['denied',false,403])
  for(const [msg,uncertain] of result.failures){
   assert.equal(uncertain,true)
   assert.doesNotMatch(msg,/SQLSTATE|Traceback|private content/)
  }
  assert.equal(result.submitted,false)
  assert.match(result.retained,/matched failed/)
  assert.equal(result.failed,false)
  assert.match(result.reason,/rejected by worker/)
  assert.equal(result.cancelled,false)
  assert.equal(result.cancelError,'')
  assert.equal(result.interrupted,false)
  assert.match(result.interruptedMessage,/任务中心/)
  assert.equal(result.done,true)
  console.log('HTTP response, upload, cancellation and task feedback checks passed')
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
