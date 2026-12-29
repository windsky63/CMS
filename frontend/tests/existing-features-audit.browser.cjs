const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
 const browser = await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try {
  const page = await browser.newPage({viewport:{width:1280,height:900}})
  await page.route('**/audit-probe',route=>route.fulfill({contentType:'text/html',body:'<html><body></body></html>'}))
  await page.goto(`${process.env.ERP_BROWSER_URL || 'http://127.0.0.1:5174'}/audit-probe`)
  const result = await page.evaluate(async () => {
   const {createApp,ref,nextTick,createRouter,createMemoryHistory,vuetify,Upload,Workflows,transport,projects} = await import('/tests/fixtures/auditRuntime.js')
   const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{template:'<div/>'}}]})
   await router.push('/')
   const host = () => {const node=document.createElement('div');document.body.append(node);return node}
   const uploadApp=createApp(Upload,{multiple:true})
   uploadApp.config.globalProperties.$label=value=>value
   const upload=uploadApp.use(vuetify).mount(host()).$.setupState
   const a=new File(['x'],'same.txt',{lastModified:1}),b=new File(['y'],'same.txt',{lastModified:1})
   Object.defineProperty(a,'webkitRelativePath',{value:'first/same.txt'})
   Object.defineProperty(b,'webkitRelativePath',{value:'second/same.txt'})
   upload.receive([a,b])
   const selected=upload.model.length
   uploadApp.unmount()
   const pending=new Map()
   const ready=async id=>{for(let attempt=0;attempt<50&&!pending.has(id);attempt++)await Promise.resolve();if(!pending.has(id))throw Error(`Request ${id} did not start`)}
   const remove=transport.installRequestTransport((path,options)=>{
    if(path.includes('/rows/'))return new Promise(resolve=>pending.set(path.match(/business-tables\/(\d+)/)[1],resolve))
    if(options.method==='POST'&&path.includes('/instances/'))return new Promise(resolve=>pending.set('action',resolve))
    if(/\/instances\/\d+\//.test(path))return new Promise(resolve=>pending.set(`detail:${path.match(/instances\/(\d+)/)[1]}`,resolve))
    if(path.includes('instances/'))return {instances:[],counts:{}}
    if(path.includes('definitions/'))return {definitions:[],members:[],permissions:[]}
    return {tables:[]}
   })
   projects.selectedProjectId.value=1
   const app=createApp(Workflows)
   app.config.globalProperties.$label=value=>value
   app.provide('erpApps',{apps:ref([])})
   const workflow=app.use(vuetify).use(router).mount(host()).$.setupState
   try {
    await workflow.load()
    workflow.chosenTable=11
    const old=workflow.loadRecords()
    await ready('11')
    workflow.chosenTable=22
    const latest=workflow.loadRecords()
    await ready('22')
    pending.get('22')({rows:[{id:22,values:{code:'latest'}}],totalPages:2})
    await latest
    pending.get('11')({rows:[{id:11,values:{code:'old'}}],totalPages:9})
    await old
    const result={selected,record:workflow.records[0]?.id,pages:workflow.totalPages}
    const first=workflow.open(1),second=workflow.open(2)
    await ready('detail:2')
    pending.get('detail:2')({instance:{id:2,title:'Latest',revision:1,status:'running',snapshot:{fields:[],values:{}},nodes:[],tasks:[],events:[]}})
    await second
    pending.get('detail:1')({instance:{id:1}})
    await first
    result.detail=workflow.detail.id
    const action=workflow.perform('approve')
    await ready('action')
    projects.selectedProjectId.value=2
    await nextTick()
    pending.get('action')({instance:{id:2,title:'Old app',status:'approved',snapshot:{fields:[],values:{}},nodes:[],tasks:[],events:[]}})
    await action
    result.closed=workflow.detail===null
    pending.delete('action')
    workflow.records=[{id:44,revision:1,values:{}}];workflow.chosenRow=44
    const start=workflow.start()
    await ready('action')
    pending.get('action')({instance:{id:44,title:'New approval',status:'running',snapshot:{fields:[],values:{}},nodes:[],tasks:[],events:[]}})
    await start
    result.started=workflow.detail?.id
    return result
   } finally {app.unmount();remove()}
  })
  assert.deepEqual(result,{selected:2,record:22,pages:2,detail:2,closed:true,started:44},'Retain different folder paths and only display responses belonging to the current context')
  console.log('Folder selection and out-of-order approval reads passed.')
 } finally {await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
