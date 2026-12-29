const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')

;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try{
  const page=await browser.newPage()
  page.setDefaultTimeout(8000)
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/metric-editor-probe',r=>r.fulfill({contentType:'text/html',body:'<div id="root" style="width:310px"></div>'}))
  await page.goto((process.env.ERP_BROWSER_URL||'http://127.0.0.1:5174')+'/metric-editor-probe')
  await page.evaluate(async()=>{
   const {createApp,ref,vuetify}=await import('/tests/fixtures/auditRuntime.js')
   const {default:Editor}=await import('/src/plugins/dashboard/WidgetProperties.vue')
   const {i18n,translateUi}=await import('/src/i18n.js')
   const item=ref({kind:'metric',chart:'combo',width:12,table_id:1,query:{group_by:['day'],metrics:[
    {name:'完成',op:'sum',field:'actual'},{name:'计划',op:'sum',field:'plan'},
    {name:'完成率',op:'calculate',operator:'/',left:'完成',right:'计划'}
   ]}})
   const fields=[{key:'day',label:'日期',type:'date'},{key:'actual',label:'完成',type:'integer'},{key:'plan',label:'计划',type:'integer'}]
   const app=createApp(Editor,{item:item.value,tables:[{id:1,name:'进度',fields}],panels:[]})
   app.config.globalProperties.$label=translateUi
   app.config.globalProperties.$uiOptions=items=>items
   app.use(i18n).use(vuetify).mount('#root')
   window.metric=item.value
  })
  const names=page.getByRole('textbox',{name:'指标名称'})
  await names.first().fill('实际完成')
  assert.equal(await page.evaluate(()=>window.metric.query.metrics[2].left),'实际完成')
  assert.ok(await page.getByRole('button',{name:'删除指标'}).first().isDisabled())
  await page.getByRole('combobox',{name:/时间粒度/}).press('ArrowDown')
  await page.getByRole('option',{name:'月',exact:true}).click()
  assert.equal(await page.evaluate(()=>window.metric.periods.day),'month')
  await page.getByRole('button',{name:'明细表',exact:true}).click()
  assert.deepEqual(await page.evaluate(()=>window.metric.columns_data),['day','actual','plan'])
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
