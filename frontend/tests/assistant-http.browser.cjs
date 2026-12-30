// Serve the Vite modules at a non-loopback HTTP origin. No traffic goes to the example IP.
const { chromium } = require(process.env.ERP_PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
  const browser = await chromium.launch({executablePath:process.env.ERP_BROWSER_EXECUTABLE})
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(10000)
    const ui = process.env.ERP_BROWSER_URL
    const saved = [], diagnostics = []
    let history = []
    page.on('console', msg => { if (msg.type()==='error') diagnostics.push(msg.text()) })
    await page.route('**/*', async route => {
      const {pathname,search} = new URL(route.request().url())
      if (pathname==='/') return route.fulfill({contentType:'text/html',body:'<div id="app"></div>'})
      if (pathname.endsWith('/assistant/status/')) return route.fulfill({json:{configured:false}})
      if (pathname.endsWith('/accounts/csrf/')) return route.fulfill({json:{token:'test'}})
      if (pathname.endsWith('/assistant/conversations/')) {
        if (route.request().method()==='PUT') {
          saved.push(route.request().postDataJSON().changes)
          return route.fulfill({json:{saved:true,revision:saved.length}})
        }
        return history ? route.fulfill({json:{conversations:history,storageScope:'test',revision:saved.length}})
          : route.fulfill({status:400,json:{error:'历史读取失败'}})
      }
      if (pathname.startsWith('/api/')) return route.abort()
      return route.fulfill({response:await route.fetch({url:ui+pathname+search})})
    })
    await page.goto('http://192.0.2.1/')
    const main = await (await page.request.get(ui+'/src/main.js')).text()
    const vue = main.match(/import .*createApp.* from "([^"]+)"/)[1]
    const initialSave=page.waitForResponse(r=>r.request().method()==='PUT')
    const environment = await page.evaluate(async vue => {
      const {createApp,h,ref} = await import(vue)
      const {vuetify} = await import('/src/plugins/vuetify.js')
      const {i18n,translateUi,translateOptions} = await import('/src/i18n.js')
      const {default:Boundary} = await import('/src/platform/plugins/Boundary.vue')
      const {default:Assistant} = await import('/src/plugins/assistant/Assistant.vue')
      const key=ref(0)
      let fail=false
      window.testError=()=>{fail=true;key.value++}
      const Fault={setup(){fail=false;throw Error('diagnostic probe')}}
      window.remount=()=>key.value++
      const app=createApp({render:()=>h(Boundary,{pluginId:'assistant',key:key.value},()=>h(fail?Fault:Assistant,{embedded:true}))})
      Object.assign(app.config.globalProperties,{$label:translateUi,$uiOptions:translateOptions})
      app.use(i18n).use(vuetify).mount('#app')
      return [window.isSecureContext,typeof crypto.randomUUID]
    },vue)
    assert.deepEqual(environment,[false,'undefined'])
    const editor=page.locator('textarea:enabled')
    await page.locator('textarea:enabled,.v-alert').first().waitFor()
    assert.equal(await page.getByText(/功能显示失败/).count(),0)
    await editor.waitFor()
    await page.getByText('本地指南',{exact:true}).waitFor()
    const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/
    await initialSave
    assert.match(saved[0][0].id,uuid)
    history=[{id:saved[0][0].id,title:'历史会话',messages:[{role:'user',content:'你好'}]}]
    await page.evaluate(()=>window.remount())
    await page.locator('.chat-session-title').filter({hasText:'历史会话'}).waitFor()
    const written=page.waitForResponse(r=>r.request().method()==='PUT')
    await page.locator('.chat-session-title ~ button').last().click()
    await written
    assert.match(saved[1][0].id,uuid)
    assert.notEqual(saved[1][0].id,saved[0][0].id)
    history=[...history,{id:saved[1][0].id,title:'第二个对话',messages:[{role:'user',content:'另一个问题'}]}]
    await page.evaluate(()=>window.remount())
    await page.locator('.conversation-select').filter({hasText:'第二个对话'}).click()
    await page.locator('.chat-session-title').filter({hasText:'第二个对话'}).waitFor()
    await page.locator('.conversation-select').filter({hasText:'历史会话'}).click()
    await page.locator('.chat-session-title').filter({hasText:'历史会话'}).waitFor()
    assert.equal(saved.length,2)
    history=null
    await page.evaluate(()=>window.remount())
    await page.getByText('历史读取失败').waitFor({state:'attached'})
    await editor.waitFor()
    assert.equal(saved.length,2)
    assert.equal(await page.getByText(/功能显示失败/).count(),0)
    assert.deepEqual(diagnostics.filter(s=>s.includes('[CMS plugin')),[])
    await page.evaluate(()=>window.testError())
    await page.getByText(/assistant 功能显示失败/).waitFor()
    assert.ok(diagnostics.some(s=>s.includes('[CMS plugin: assistant]')&&s.includes('diagnostic probe')))
    await page.getByRole('button',{name:'重试'}).click()
    await editor.waitFor()
    console.log('HTTP assistant: first session, new conversation and history fallback passed')
  } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1})
