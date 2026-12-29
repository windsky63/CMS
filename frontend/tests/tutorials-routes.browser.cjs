const {chromium}=require(process.env.ERP_PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.ERP_BROWSER_EXECUTABLE});
 try {
  const context=await browser.newContext({viewport:{width:1500,height:1000}}),page=await context.newPage(),errors=[];
  page.setDefaultTimeout(30000);
  page.on('pageerror',error=>errors.push(error.message));
  const ui=process.env.ERP_BROWSER_URL,app=process.env.ERP_TEST_PROJECT;
  await context.addCookies([{name:'sessionid',value:process.env.ERP_TEST_SESSION,domain:new URL(ui).hostname,path:'/'}]);
  let sample=null;
  await page.route('**/api/pipecloud/**',async route=>{
   const url=new URL(route.request().url()),target=`${process.env.ERP_TEST_BACKEND}${url.pathname}${url.search}`;
   if(url.pathname.endsWith('/uploads/initialization-upload/')||url.pathname.endsWith('/pcf_idf/uploads/')){
    const headers={...route.request().headers()};delete headers['content-type'];delete headers['content-length'];
    await route.fulfill({response:await context.request.post(target,{headers,multipart:{files:sample}})});
   } else await route.fulfill({response:await route.fetch({url:target})});
  });
  await page.goto(`${ui}/pipecloud/home?project_id=${app}`);
  await page.locator('.app-tools-header').getByRole('button',{name:'操作教程',exact:true}).click();
  const catalog=page.getByRole('dialog',{name:'操作教程目录'}),coach=page.locator('.tutorial-coach');
  const next=()=>coach.getByRole('button',{name:'下一步',exact:true}).click();
  async function download(){
   const [file]=await Promise.all([page.waitForEvent('download'),coach.getByRole('button',{name:'下载示例',exact:true}).click()]);
   const chunks=[];for await(const chunk of await file.createReadStream())chunks.push(chunk);
   sample={name:file.suggestedFilename(),mimeType:file.suggestedFilename().endsWith('.idf')?'text/plain':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.concat(chunks)};
  }
  await catalog.getByRole('button',{name:'开始路线一：Excel 初始化焊口',exact:true}).click();
  await page.locator('[data-tour="initial-upload-mode"]').click();await next();
  await download();
  const ExcelJS=require('../node_modules/exceljs');const book=new ExcelJS.Workbook();await book.xlsx.load(sample.buffer);
  assert.equal(book.worksheets[0].rowCount,3);assert.ok(!book.worksheets[0].getRow(1).values.includes('库序号'));
  await page.locator('[data-tour="initial-file"] input[type=file]').first().setInputFiles(sample);await next();
  await page.locator('[data-tour="preview-initial"]').click();await next();
  await page.locator('[data-tour="confirm-initial"]').click();
  await page.getByRole('dialog').getByRole('button',{name:'确认导入',exact:true}).click();await next();
  await page.locator('[data-tour="initialize-prefab-weld-library"]').click();await next();
  await page.locator('[data-tour="confirm-prefab-weld-library"]').click();
  await coach.getByRole('button',{name:'完成练习',exact:true}).click({timeout:90000});
  await catalog.getByText('已完成练习：路线一：Excel 初始化焊口',{exact:true}).waitFor();
  await catalog.getByRole('button',{name:'开始路线二：IDF / PCF 解析模型',exact:true}).click();
  await page.locator('[data-tour="idf-mode"]').click();await next();await download();
  await page.locator('[data-tour="idf-file"] input[type=file]').first().setInputFiles(sample);await next();
  await page.locator('[data-tour="parse-idf"]').click();await next();
  await page.locator('[data-tour="publish-model"]').click();
  await coach.getByRole('button',{name:'完成练习',exact:true}).click();
  await catalog.getByText('已完成练习：路线二：IDF / PCF 解析模型',{exact:true}).waitFor();
  await catalog.getByRole('button',{name:'开始导出业务文件',exact:true}).click();
  await page.locator('[data-tour="select-exports"]').click();await next();
  await page.route('**/files/batch-export/start/**',route=>route.fulfill({status:400,contentType:'application/json',body:JSON.stringify({error:'测试导出失败'})}),{times:1});
  const failed=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/files/batch-export/start/'));
  await page.locator('[data-tour="download-exports"]').click();assert.equal((await failed).status(),400);
  await page.waitForFunction(()=>!document.querySelector('[data-tour="download-exports"]').classList.contains('v-btn--loading'));
  assert.equal(await coach.getByRole('button',{name:'完成练习',exact:true}).isEnabled(),false);
  const [archive]=await Promise.all([page.waitForEvent('download',{timeout:90000}),page.locator('[data-tour="download-exports"]').click()]).catch(async error=>{console.error('EXPORT STATE',await page.locator('body').innerText());throw error});
  assert.ok(archive.suggestedFilename().endsWith('.zip'));
  await coach.getByRole('button',{name:'完成练习',exact:true}).click();
  await catalog.getByText('已完成练习：导出业务文件',{exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('Downloaded examples, generated sequence, both input routes, failed-export guard and real ZIP export passed');
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1});
