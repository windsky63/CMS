const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright')
const assert=require('node:assert/strict')
;(async()=>{
  const browser=await chromium.launch({headless:true,...(process.env.ERP_BROWSER_EXECUTABLE?{executablePath:process.env.ERP_BROWSER_EXECUTABLE}:{})})
  const ui=process.env.ERP_BROWSER_URL,backend=process.env.ERP_TEST_BACKEND,errors=[]
  async function context(admin=false){
    const ctx=await browser.newContext({viewport:{width:1365,height:1000}})
    if(admin)await ctx.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}])
    await ctx.route('**/api/pipecloud/**',async route=>{const url=new URL(route.request().url());const response=await route.fetch({url:`${backend}${url.pathname}${url.search}`});await route.fulfill({response})})
    const page=await ctx.newPage();page.on('pageerror',error=>errors.push(error.message));return {ctx,page}
  }
  try{
    const admin=await context(true),page=admin.page
    await page.goto(`${ui}/management/roles`)
    await page.getByRole('row').filter({hasText:'注册默认'}).getByRole('button',{name:'配置权限'}).click()
    await page.getByRole('checkbox',{name:'浏览器权限应用',exact:true}).check()
    await page.getByRole('checkbox',{name:'允许访问层级 业务层级',exact:true}).check()
    await page.getByRole('button',{name:'保存权限',exact:true}).click()
    await page.getByRole('dialog').waitFor({state:'hidden'})
    await page.goto(`${ui}/management/apps`)
    await page.getByRole('button',{name:'删除应用 浏览器待删除应用',exact:true}).click()
    const dialog=page.getByRole('dialog')
    await dialog.getByText('业务表单',{exact:true}).waitFor()
    assert.equal(await dialog.getByRole('button',{name:'永久删除',exact:true}).isDisabled(),true)
    await dialog.getByLabel('输入完整应用名称以确认').fill('浏览器待删除应用')
    await dialog.getByRole('button',{name:'永久删除',exact:true}).click()
    await dialog.waitFor({state:'hidden'})
    assert.equal(await page.getByRole('button',{name:'删除应用 浏览器待删除应用',exact:true}).count(),0)
    const member=await context(),userPage=member.page
    await userPage.goto(`${ui}/login`)
    await userPage.getByRole('button',{name:'没有账号？注册账号'}).click()
    await userPage.getByLabel('用户名',{exact:true}).fill('registered_browser_member')
    await userPage.getByLabel('密码',{exact:true}).fill('Browser-test-password-1029')
    await userPage.getByLabel('确认密码',{exact:true}).fill('Browser-test-password-1029')
    await userPage.getByRole('button',{name:'注册并登录',exact:true}).click()
    await userPage.waitForURL('**/home')
    await userPage.getByRole('button',{name:'浏览器权限应用',exact:true}).first().click()
    await userPage.locator('.application-sidebar details > summary').first().click({position:{x:10,y:18}})
    await userPage.getByText('授权表单',{exact:true}).first().waitFor()
    assert.equal(await userPage.getByText('隐藏表单',{exact:true}).count(),0)
    assert.deepEqual(errors,[])
    console.log('Registration, default group access and permanent deletion passed')
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)})
