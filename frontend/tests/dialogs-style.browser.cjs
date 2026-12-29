const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE})
 try{
  const context=await browser.newContext({viewport:{width:1500,height:1000}}),page=await context.newPage()
  const ui=process.env.ERP_BROWSER_URL,id=process.env.ERP_TEST_PROJECT,errors=[]
  page.on('pageerror',error=>errors.push(error.message))
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:'127.0.0.1',path:'/'}])
  await page.addInitScript(id=>localStorage.setItem('erp.selectedProjectId',id),id)
  await page.route(`${ui}/api/**`,async route=>{const url=new URL(route.request().url());await route.fulfill({response:await route.fetch({url:`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`})})})
  await page.goto(`${ui}/home`)
  await page.getByRole('button',{name:'AI 助手',exact:true}).waitFor()
  await page.evaluate(async()=>{const [{createApp},{vuetify},{default:Probe}]=await Promise.all([import('/node_modules/.vite/deps/vue.js'),import('/src/plugins/vuetify.js'),import('/tests/fixtures/DialogsStyleProbe.vue')]);const host=document.createElement('div');document.body.append(host);window.__probe=createApp(Probe).use(vuetify);window.__probe.mount(host)})
  const screenshots=path.resolve(__dirname,'../../.dev-logs/dialogs')
  fs.mkdirSync(screenshots,{recursive:true})
  const samples=[]
  async function contrastSamples(){return page.locator('[data-probe]').evaluateAll(nodes=>{
   const rgba=value=>{const parts=value.match(/[\d.]+/g)?.map(Number)||[0,0,0,0];return [...parts.slice(0,3),parts[3]??1]}
   const blend=(front,back)=>front.slice(0,3).map((value,index)=>value*front[3]+back[index]*(1-front[3]))
   const luminance=color=>color.map(value=>{value/=255;return value<=.04045?value/12.92:((value+.055)/1.055)**2.4}).reduce((sum,value,index)=>sum+value*[.2126,.7152,.0722][index],0)
   return nodes.map(node=>{
    let background=[255,255,255];const ancestors=[];for(let item=node;item;item=item.parentElement)ancestors.unshift(item)
    for(const item of ancestors)background=blend(rgba(getComputedStyle(item).backgroundColor),background)
    for(const layer of ['.v-btn__underlay','.v-btn__overlay']){const element=node.querySelector(layer);if(element){const style=getComputedStyle(element),color=rgba(style.backgroundColor);color[3]*=Number(style.opacity);background=blend(color,background)}}
    const content=node.querySelector('.v-btn__content'),foreground=blend(rgba(getComputedStyle(content).color),background),a=luminance(foreground),b=luminance(background)
    return {name:node.dataset.probe,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),background,foreground}
   })
  })}
  for(const theme of ['pipecloud','pipecloudGray','pipecloudDark']){
   await page.evaluate(async theme=>{const {setTheme}=await import('/src/services/themeSettings.js');setTheme(theme)},theme)
   await page.waitForFunction(theme=>document.documentElement.dataset.theme===theme,theme==='pipecloud'?'light':theme==='pipecloudGray'?'gray':'dark')
   await page.locator(`.style-probe.v-theme--${theme}`).waitFor()
   await page.evaluate(()=>Promise.all(document.getAnimations().filter(animation=>animation.effect?.getTiming().iterations!==Infinity).map(animation=>animation.finished.catch(()=>{}))))
   const states=await contrastSamples()
   samples.push({theme,states})
   if(states.some(state=>state.ratio<4.5)){console.log(JSON.stringify({theme,states}));await page.locator(".style-probe").screenshot({path:path.join(screenshots,"contrast-failure.png")})}
   for(const state of states)assert.ok(state.ratio>=4.5,`${theme} ${state.name} contrast ${state.ratio.toFixed(2)}`)
   await page.locator('[data-probe="tonal:primary"]').hover()
   await page.evaluate(()=>Promise.all(document.getAnimations().filter(animation=>animation.effect?.getTiming().iterations!==Infinity).map(animation=>animation.finished.catch(()=>{}))))
   for(const state of await contrastSamples())assert.ok(state.ratio>=4.5,`${theme} hover ${state.name} contrast ${state.ratio.toFixed(2)}`)
   await page.locator('[data-probe="outlined:error"]').focus()
   for(const state of await contrastSamples())assert.ok(state.ratio>=4.5,`${theme} focus ${state.name} contrast ${state.ratio.toFixed(2)}`)
   await page.mouse.move(30,70)
   await page.locator('.style-probe').screenshot({path:path.join(screenshots,`buttons-${theme}.png`)})
   await page.locator('#probe-open').click()
   const dialog=page.getByRole('dialog'),body=dialog.locator('.v-card-text')
   await body.waitFor()
   const card=dialog.locator('.v-card').first()
   assert.equal(await card.evaluate(node=>getComputedStyle(node).borderRadius),'8px')
   assert.ok(await body.evaluate(node=>node.scrollHeight>node.clientHeight))
   await body.evaluate(node=>{node.scrollTop=node.scrollHeight})
   assert.ok(await dialog.getByRole('button',{name:'保存',exact:true}).isVisible())
   assert.ok(await dialog.getByText('统一弹窗样式',{exact:true}).isVisible())
   await dialog.screenshot({path:path.join(screenshots,`dialog-${theme}.png`),animations:'disabled'})
   await dialog.getByRole('button',{name:'取消',exact:true}).click()
  }
  await page.evaluate(()=>window.__probe.unmount())
  await page.evaluate(async()=>{const {setTheme}=await import('/src/services/themeSettings.js');setTheme('pipecloud')})
  async function checkDialog(name){
   const dialog=page.getByRole('dialog').last();await dialog.waitFor()
   await page.evaluate(()=>Promise.all(document.getAnimations().filter(animation=>animation.effect?.getTiming().iterations!==Infinity).map(animation=>animation.finished.catch(()=>{}))))
   const card=dialog.locator('.v-card').first()
   assert.equal(await card.evaluate(node=>getComputedStyle(node).borderRadius),'8px',name)
   const box=await card.boundingBox();assert.ok(box.width<=1500&&box.height<=1000,name)
   await dialog.screenshot({path:path.join(screenshots,`${name}.png`)})
   return dialog
  }
  for(const [route,button,name] of [
   ['/management/apps','创建应用','application-create'],
   ['/management/files','回收站设置','file-retention'],
   ['/management/files','上传文件','file-upload'],
   ['/management/directory','新增部门','department'],
   ['/management/roles','创建角色','role'],
  ]){
   await page.goto(`${ui}${route}`)
   await page.getByRole('button',{name:button,exact:true}).click()
   const dialog=await checkDialog(name)
   await dialog.getByRole('button',{name:'取消',exact:true}).click()
  }
  await page.goto(`${ui}/apps/${id}/design?page=pipecloud-dashboard&tab=dashboard`)
  await page.locator('[data-tour="form-menu"]').click()
  await page.locator('[data-tour="new-form-menu-item"]').click()
  await checkDialog('form-choice')
  await page.locator('.form-choice').filter({has:page.locator('strong',{hasText:/^新建$/})}).click()
  const formDialog=await checkDialog('form-create')
  await formDialog.getByRole('button',{name:'取消',exact:true}).click()
  await page.setViewportSize({width:390,height:844})
  await page.goto(`${ui}/management/files`)
  await page.getByRole('button',{name:'目录导航',exact:true}).click()
  await page.getByRole('button',{name:'回收站设置',exact:true}).click()
  const mobile=await checkDialog('file-retention-mobile')
  const box=await mobile.boundingBox();assert.ok(box.width<=390&&box.height<=844)
  await mobile.getByRole('button',{name:'取消',exact:true}).click()
  await page.setViewportSize({width:1500,height:1000})
  console.log(`Verified ${samples.reduce((total,item)=>total+item.states.length,0)} button combinations and 11 dialog presentations.`)
  assert.deepEqual(errors,[])
 }finally{for(const context of browser.contexts())for(const page of context.pages())await page.unrouteAll({behavior:'wait'});await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
