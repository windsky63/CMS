const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try{
  const page=await browser.newPage()
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.setDefaultTimeout(8000)
  await page.route('**/controls-probe',r=>r.fulfill({contentType:'text/html',body:'<main id="root"></main>'}))
  await page.goto((process.env.ERP_BROWSER_URL||'http://127.0.0.1:5174')+'/controls-probe')
  await page.evaluate(async()=>{
   const {createApp,vuetify}=await import('/tests/fixtures/auditRuntime.js')
   const {i18n,translateUi}=await import('/src/i18n.js')
   window.mountControl=async(path,props)=>{
    const {default:component}=await import(/* @vite-ignore */path)
    window.control?.unmount()
    const app=createApp(component,props)
    app.config.globalProperties.$label=translateUi
    app.use(i18n).use(vuetify).mount('#root')
    window.control=app
   }
   await window.mountControl('/src/plugins/listing/SignaturePad.vue',{'onUpdate:modelValue':v=>window.ink=v})
  })
  const box=await page.locator('svg.editable').boundingBox()
  await page.mouse.move(box.x+8,box.y+8)
  await page.mouse.down()
  await page.mouse.move(box.x+100,box.y+70,{steps:8})
  await page.mouse.up()
  await page.waitForFunction(()=>window.ink?.[0]?.length>1)
  await page.getByRole('button',{name:'清除签名'}).click()
  assert.equal(await page.evaluate(()=>window.ink),null)
  await page.evaluate(async()=>{
   const fields=[{key:'code',type:'text',label:'编号'}]
   await window.mountControl('/src/plugins/listing/RecordTools.vue',{actorId:7,table:{name:'单据',id:2,revision:1,fields},row:{id:4,revision:1,values:{code:'ABC-001'}}})
  })
  await page.getByText('单据打印').click()
  await page.getByRole('button',{name:'保存个人打印模板'}).click()
  await page.getByText('已暂存').waitFor()
  await page.evaluate(async()=>{
   const query={group_by:['day'],metrics:[{name:'数量',op:'count'}]}
   await window.mountControl('/src/plugins/dashboard/WidgetContent.vue',{panels:[],tables:[],item:{kind:'metric',table_id:1,chart:'calendar',query},result:{groups:[{day:'2026-01-01',数量:3}]}})
  })
  await page.getByRole('button',{name:/数量 3/}).waitFor()
  assert.deepEqual(errors,[])
  console.log('Signature, print settings and calendar passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
