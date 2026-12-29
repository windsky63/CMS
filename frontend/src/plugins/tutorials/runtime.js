import {recordSample} from './samples.js'
import navigation from './navigation-v1.json' with { type: 'json' }
// The tutorial uses the real screens with an in-memory API. No request falls
// through to a business API while this transport is installed.
export const permissions = ['project.view','project.edit','form.view','form.design','form.delete',
 'form.record.create','form.record.edit','form.record.delete','workflow.start','workflow.view',
 'workflow.design','pipecloud.view','pipecloud.configure','pipecloud.run','pcf_idf.view','pcf_idf.run',
 'files.view','files.create','files.edit','tasks.view','applications.manage','accounts.manage','platform.files.view','platform.files.upload','platform.files.edit']
const copy = value => structuredClone(value)
const now = () => new Date().toISOString()
export function createTutorialRuntime(example, lessonId) {
 let sequence = 900000000, initialized = lessonId !== 'pipecloud.initial'
 const id = example.project.id
 const app = {...example.project, permissions, enabled_plugins:['pipecloud'], plugin_entries:{pipecloud:`/pipecloud?project_id=${id}`}}
 if(lessonId==='pipecloud.enable'){app.enabled_plugins=[];app.plugin_entries={}}
 const tables = [{...copy(example.table), permissions, owner_project_id:id, shared:false, access:'write',rowCount:example.rows.length}]
 const records = new Map([[tables[0].id, example.rows.map((values,index)=>({id:index+1,revision:1,values:copy(values)}))]])
 let nodes = [{id:'example-ledger',kind:'form',name:tables[0].name,table_id:tables[0].id}], revision = 1
 const files = [], jobs = [{id:++sequence,kind:'platform.import_records',status:'succeeded',progress:100,title:'示例数据准备',message:'示例数据已准备',created_at:now(),result:{},files:[]}], roles = [], departments = [], instances = []
 const rows = [{库序号:'W-001',单元:'U1',管线号:'LINE-001',管段号:'S1',材料代码:'P-001',数量:2}]
 const components=[{id:'demo-pipe',type:'pipe',componentType:'pipe',start:[0,0,0],end:[100000,0,0],spec:100}]
 const resultRows = () => ({path:'tutorial://example-data',rows:copy(rows),columns:Object.keys(rows[0]),total:rows.length,sheets:['示例数据'],sheet:'示例数据',page:1,totalPages:1})
 const tableResult = table => ({table:copy(table),rows:copy(records.get(table.id)||[]),total:(records.get(table.id)||[]).length,page:1,totalPages:1})
 function job(kind, result={}) {
  const item = {id:++sequence,kind,status:'succeeded',progress:100,title:'教程示例任务',message:'本次练习已完成',created_at:now(),result,files:[]}
  jobs.unshift(item); return {job:copy(item)}
 }
 function tableFor(value) { const table=tables.find(item=>item.id===Number(value)); if(!table)throw new Error('示例表单不存在');return table }
 function saveRecord(table, body, recordId) {
  const values = body.values || {}, list = records.get(table.id) || []
  for(const field of table.fields) {
   if(field.required && (values[field.key]==null || String(values[field.key]).trim()===''))throw new Error(`请填写${field.label}`)
   if(field.unique && list.some(row=>row.id!==Number(recordId)&&row.values[field.key]===values[field.key]))throw new Error(`${field.label}不能重复`)
  }
  const existing = list.find(row=>row.id===Number(recordId))
  const item={id:existing?.id||++sequence,values:copy(values),revision:(existing?.revision||0)+1}
  if(existing)list.splice(list.indexOf(existing),1,item);else list.push(item)
  records.set(table.id,list);table.rowCount=list.length;return {row:copy(item),...copy(item)}
 }
 async function request(path, options={}) {
  if(options.signal?.aborted)throw new DOMException('Aborted','AbortError')
  const url=new URL(path,'https://tutorial.local'), route=url.pathname, method=(options.method||'GET').toUpperCase()
  let body=options.body||{}
  if(typeof body==='string')body=JSON.parse(body)
  const write=method!=='GET'
  if(route==='/accounts/session/') { if(write)throw new Error('请先退出教程');return {authenticated:true} }
  if(route==='/accounts/me/')return {username:'教程用户',admin:true,administrator:true,permissions}
  if(route==='/platform/notifications/inbox/' && method==='GET')return {rows:[],unread:0,total:0,page:1,page_size:20}
  if(route==='/projects/') {
   if(write)return {...app,id:++sequence,name:body.name,project_name:body.name}
   return {rows:[copy(app)],application_types:[]}
  }
  if(/^\/projects\/\d+\/application\/$/.test(route)) {
   if(write){nodes=copy(body.nodes);revision++}
   return {nodes:copy(nodes),revision,presentations:[],permissions}
  }
  if(route==='/business-tables/') {
   if(write){const table={...copy(body),id:++sequence,revision:1,permissions,owner_project_id:id,shared:false,rowCount:0};tables.push(table);records.set(table.id,[]);return {table:copy(table)}}
   return {tables:copy(tables),targets:[],permissions,canEdit:true}
  }
  let match=route.match(/^\/business-tables\/(\d+)\/(?:rows\/(?:(\d+)\/)?(links\/)?)?$/)
  if(match) {
   const table=tableFor(match[1])
   if(match[3])return {links:[]}
   if(route.includes('/rows/'))return write?saveRecord(table,body,match[2]):tableResult(table)
   if(write){Object.assign(table,copy(body),{revision:table.revision+1});return {table:copy(table)}}
   return {table:copy(table)}
  }
  match=route.match(/^\/platform\/data\/tables\/(\d+)\/(.+)/)
  if(match){const table=tableFor(match[1]);if(match[2]==='query/')return tableResult(table);if(match[2]==='capabilities/')return {actions:[],computed_fields:[],batch_update:true,batch_delete:true};if(match[2].endsWith('history/'))return {history:[]}}
  if(route==='/platform/directory/dictionaries/')return {dictionaries:[]}
  if(route==='/platform/directory/')return {departments:copy(departments),members:[],total:0,can_manage:true,can_delete:true}
  if(route==='/platform/directory/departments/' && write){const department={...body,id:++sequence,revision:1};departments.push(department);return {department}}
  if(route==='/accounts/roles/') {
   if(write){if(!body.name?.trim())throw new Error('请填写角色名称');roles.push({...body,id:++sequence})}
   return {roles:copy(roles),permissions:permissions.map(code=>({code,group:'示例权限',name:code})),applications:[{...app,nodes:copy(nodes),tables:copy(tables)}],default_role_id:null}
  }
  if(route==='/platform/form-collections/'&&!write)return {links:[]}
  if(route==='/platform/files/folders/'&&!write)return {folders:[]}
  if(route==='/platform/files/') {
   if(write){const file=body.get?.('file');if(!file)throw new Error('请选择文件');const item={id:++sequence,name:file.name,size:file.size,revision:1,created_at:now(),versions:[{revision:1,size:file.size,created_at:now()}]};files.unshift(item);return {file:copy(item),...copy(item)}}
   return {files:copy(files),rows:copy(files),total:files.length,page:1,totalPages:1,extensions:[],permissions,can_upload:true}
  }
  if(/^\/platform\/files\/\d+\/$/.test(route)){const file=files.find(item=>item.id===Number(route.split('/')[3]));return {file:copy(file),versions:copy(file?.versions||[])}}
  if(route.endsWith('/imports/inspect/'))return {headers:['编号','名称','备注'],columns:['编号','名称','备注'],suggestions:{编号:'code',名称:'name',备注:'note'},mapping:{编号:'code',名称:'name',备注:'note'},sample:copy(recordSample),created:recordSample.length,skipped:0,rows:[],errors:[],token:'tutorial-import-token',inserted:2,updated:0,total:2,valid:true,can_import:true}
  if(route==='/platform/jobs/') {
   if(write)return job(body.kind,{ok:true,stageToken:'tutorial-stage',stagedFiles:[{path:'demo:plan',name:'教程计划.xlsx',sourceKey:'example',planKey:'welding',planDate:now().slice(0,10),size:100,updatedAt:Date.now()/1000}],files:[],rows:copy(rows),...resultRows()})
   return {jobs:copy(jobs),total:jobs.length,page:1,totalPages:1,worker_online:true}
  }
  if(route==='/platform/jobs/schedules/')return {schedules:[]}
  if(/^\/platform\/jobs\/\d+\/$/.test(route))return {job:copy(jobs.find(item=>item.id===Number(route.split('/')[3]))),attempts:[],files:[]}
  if(route==='/workflows/definitions/')return {definitions:[{id:1,name:'示例审批流程',table_id:tables[0].id,enabled:true}],members:[],departments:[],permissions}
  if(route==='/workflows/instances/') {
   if(write){const instance={id:++sequence,title:body.title||'示例记录审批',status:'running',revision:1,pending_tasks:[],starter:'教程用户',definition_version:1,
    snapshot:{table:tables[0].name,fields:[{key:'name',label:'名称'}],values:{name:body.title||'示例记录审批'}},
    nodes:[{name:'审批',users:[]}],tasks:[{id:1,position:0,status:'pending',user__username:'示例审批人'}],
    events:[{actor__username:'教程用户',action:'start',created_at:now()}],table_name:tables[0].name};instances.unshift(instance);return {instance:copy(instance)}}
   return {instances:copy(instances),counts:{todo:0,started:instances.length,done:0,cc:0}}
  }
  if(route===`/projects/${id}/plugins/pipecloud/enable/`) { app.enabled_plugins=['pipecloud'];app.plugin_entries={pipecloud:`/pipecloud?project_id=${id}`};lessonId='enabled';return {application:copy(app),message:'已临时启用'} }
  if(route===`/projects/${id}/plugins/`)return {features:[{id:'pipecloud',name:'PipeCloud',enabled:lessonId!=='pipecloud.enable',permissions,can_enable:true}]}
  if(route==='/pipecloud/models/publish/')return {message:'示例模型已发布，仅在本次教程有效'}
  if(route==='/pcf_idf/uploads/')return job('pcf_idf.parse')
  if(/^\/pcf_idf\/jobs\/\d+\/result\/$/.test(route))return {...resultRows(),model:{components:copy(components),welds:[],total:1}}
  const business=route.replace(/^\/pipecloud\/business/,'')
  if(business==='/summary/')return {...copy(navigation),configured:true,hasInitializationData:initialized,initializationHint:initialized?'示例焊口已准备':'选择示例初始化文件',constraints:{},project:{id,name:app.name}}
  if(business==='/libraries/')return {libraries:['initialization-weld-library','weld-library','pipe-library','fitting-library'].map(key=>({key,name:key,exists:true,rowCount:2}))}
  if(business.startsWith('/libraries/'))return {...resultRows(),records:copy(rows),fields:Object.keys(rows[0]),exists:true}
  if(business==='/uploads/initialization-upload/')return {results:[{artifactId:'tutorial-artifact',filename:'教程初始化.xlsx',source:'upload',confirmed:false,preview:resultRows(),normalization:{canImport:true}}]}
  if(business==='/file-parser/confirm/'){initialized=true;return {message:'示例焊口已临时导入'}}
  if(business==='/file-parser/preview/')return {preview:resultRows()}
  if(business==='/uploads/arrival-order/')return {results:[{filename:'示例入库单.xlsx',preview:resultRows()}],message:'示例库存已更新'}
  if(business.endsWith('/pre-schedule/'))return {...resultRows(),records:copy(rows),filters:{},options:{},summary:{total:1}}
  if(business==='/schedule/stage/commit/')return {message:'示例计划已保存',ok:true}
  if(business==='/schedule/stage/discard/')return {ok:true}
  if(business==='/schedule/stage/file/')return resultRows()
  if(business==='/cutting/visualization/'||business==='/anti-corrosion/cutting-visualization/')return {rows:[],pipes:[],groups:[],summary:{}}
  if(business==='/arrival/today/')return {...resultRows(),files:[]}
  if(business==='/spools/')return {spools:[{id:'demo-spool',unit:'U1',pipeline:'LINE-001',spool:'S1',spoolNo:'LINE-001-S1',lineNo:'LINE-001',unitNo:'U1',componentTotal:1,segmentNo:'S1',components:copy(components),welds:[]}],total:1,hasMore:false}
  if(business.endsWith('/dashboard/')||business==='/initialization/stats/')return {total:2,rows:[],groups:[],units:['U1'],summary:{},stats:{}}
  if(business==='/arrival/files/')return {files:[],rows:[],sheets:[]}
  if(business==='/files/export-tree/')return {tree:[{id:'example',name:'教程示例.xlsx',type:'file',children:[]}],files:[{id:'example',name:'教程示例.xlsx'}]}
  if(business==='/files/batch-export/start/'||business==='/files/batch-export/status/')return {jobId:'tutorial-export',status:'completed',progress:100,message:'示例导出完成'}
  if(business==='/files/batch-export/download/'&&options.responseType==='blob'){
   const JSZip=(await import('jszip')).default,zip=new JSZip()
   zip.file('教程示例.csv','\uFEFF库序号,管线号\nW-001,LINE-001\n')
   return zip.generateAsync({type:'blob'})
  }
  // An unsupported operation must never silently write real data or claim success.
  throw new Error(`此练习尚不支持该操作：${method} ${route}`)
 }
 return {app,request,inspect:()=>({tables:copy(tables),records:copy([...records]),jobs:copy(jobs)})}
}
