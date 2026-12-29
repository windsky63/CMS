const mark = name => `[data-tour="${name}"]`
const jobDone = {request:{path:'^/platform/jobs/$'}, expect:mark('workflow-success'), idle:true}
const step = (title, text, target, extra = {}) => ({ title, text, target: mark(target), ...extra })
export const lessons = [
 { id:'platform.application', title:'创建练习应用', group:'基础平台', admin:true, route:'/management/apps', steps:[
  step('创建应用','点击“创建应用”。','create-app'),
  step('填写名称','输入应用名称“教程练习”。','app-name', {event:'input'}),
  step('保存应用','点击“创建应用”，等待弹窗关闭。','save-app', {gone:mark('app-editor'), request:{path:'^/projects/$'}}),
 ]},
 { id:'platform.form', title:'创建表单与字段', group:'基础平台', application:true, permission:'form.design', route:'/apps/{appId}/design', steps:[
  step('添加表单','点击左侧加号，再选择“新建表单”。','form-menu'),
  step('新建表单','点击“新建表单”。','new-form-menu-item'),
  step('使用空白表单','点击“新建”，创建空白表单。','blank-form'),
  step('命名表单','输入“练习台账”。','form-name',{event:'input'}),
  step('进入设计','点击“创建并设计”。','save-form', {expect:mark('save-schema')}),
  step('保存字段','点击“保存表结构”，完成表单创建。','save-schema',{request:{path:'^/business-tables/(?:[0-9]+/)?$',method:['POST','PATCH']}}),
 ]},
 { id:'platform.record', title:'新增和查看记录', group:'基础平台', application:true, permission:'form.record.create', route:'/apps/{appId}', steps:[
  step('选择表单','在左侧选择已创建的练习表单。','form-tree'),
  step('新增记录','点击“新增记录”。','create-record'),
  step('填写编号','输入 DEMO-003，填写后按 Enter。','record-code',{target:'.record-editor-card [data-field-key="code"]',event:'input'}),
  step('填写并保存','填写记录信息，然后点击“保存记录”。','save-record',{target:'.record-editor-card',interactionTargets:['.record-editor-card [data-field-key]',mark('save-record')],gone:mark('record-editor'), request:{path:'^/business-tables/[0-9]+/rows/$'}}),
  step('查看记录','在列表点击“查看”，核对编号、名称等字段。','record-view',{expect:'.record-view'}),
  step('核对并关闭','查看记录各字段，然后关闭详情。','close-record-view',{target:'.record-view .record-view-heading button'}),
 ]},
 { id:'platform.import', title:'导入表单数据', group:'基础平台', application:true, permission:'form.record.create', sample:'records', route:'/apps/{appId}', steps:[
  step('打开导入','点击“导入”，打开数据导入窗口。','import-records'),
  step('选择文件','选择需要导入的 CSV 或 Excel 文件。','import-file',{event:'change'}),
  step('读取列名','点击“读取文件”，按列映射字段并选择必填唯一键。','read-import'),
  step('预检数据','点击“预检”，查看数据检查结果。','preflight-import',{expect:mark('confirm-import')}),
  step('提交导入','核对新增数量后点击“确认导入”，在任务中心查看结果。','confirm-import',{request:{path:'^/platform/jobs/$'}}),
 ]},
 { id:'platform.files', title:'上传与查看文件版本', group:'基础平台', application:true, sample:'records', route:'/management/files', steps:[
  step('打开上传','点击“上传文件”。','upload-file'),
  step('选择练习文件','选择一份可上传的文件。','file-input',{event:'change'}),
  step('保存文件','点击“上传”，等待弹窗关闭。','submit-file',{gone:mark('file-editor')}),
  {title:'打开文件菜单',text:'点击文件上的“更多操作”。',target:'[data-file-id] .entry-menu-cell button, [data-file-id] .tile-menu',expect:mark('file-versions')},
  step('查看版本','点击菜单中的“版本”，可在同一文件上上传新版。','file-versions',{expect:mark('file-version-details')}),
  step('核对版本','查看文件版本后，点击关闭。','close-file-versions'),
 ]},
 { id:'platform.roles', title:'配置角色权限与应用范围', group:'基础平台', admin:true, route:'/management/roles', steps:[
  step('创建练习角色','点击“创建角色”。','create-role'),
  step('填写名称','输入“教程练习角色”。','role-name',{event:'input'}),
  step('勾选行为权限','勾选一项行为权限，例如查看应用。','role-permissions',{event:'change'}),
  step('选择访问范围','在资源范围中勾选教程示例应用。','role-scope',{event:'change'}),
  step('保存角色','点击“保存权限”。账号分配此角色后才获得对应访问能力。','save-role',{gone:mark('role-editor'), request:{path:'^/accounts/roles/$'}}),
 ]},
 { id:'platform.tasks', title:'查看任务和执行结果', group:'基础平台', route:'/management/tasks', steps:[
  step('刷新任务','点击“刷新”，更新任务状态。','refresh-tasks'),
  step('打开任务','点击任务的“详情”。','task-detail',{expect:mark('task-details')}),
  step('核对执行结果','查看状态、运行次数和结果后，点击关闭。','close-task-details'),
 ]},
 { id:'pipecloud.initial', title:'路线一：Excel 初始化焊口', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', sample:'initial', route:'/pipecloud/files/parser', steps:[
  step('选择初始化路线','点击“文件上传”。','initial-upload-mode'),
  step('选择焊口文件','选择焊口初始化 Excel 文件。','initial-file',{event:'change'}),
  step('上传并预览','点击“上传并预览”，等待数据预览。','preview-initial',{expect:mark('confirm-initial')}),
  step('确认首次导入','点击“确认首次导入”，查看导入信息。','confirm-initial',{expect:mark('confirm-operation')}),
  step('确认导入','核对文件、目标应用和数据条数，点击“确认导入”。','confirm-operation',{request:{path:'/file-parser/confirm/$'},gone:mark('confirm-operation')}),
  step('生成预制库','点击生成按钮，打开参数配置。','initialize-prefab-weld-library',{route:'/pipecloud/prefab/initialization',expect:mark('confirm-prefab-weld-library')}),
  step('确认生成','核对参数后点击确认生成。','confirm-prefab-weld-library',jobDone),
 ]},
 { id:'pipecloud.idf', title:'路线二：IDF / PCF 解析模型', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', sample:'idf', route:'/pipecloud/files/parser?tab=parse', steps:[
  step('选择解析路线','点击“文件解析”。','idf-mode'),
  step('选择设计文件','选择需要解析的 IDF 或 PCF 文件。','idf-file',{event:'change'}),
  step('提交解析','点击“上传并解析”，等待解析任务结束。','parse-idf',{expect:mark('publish-model')}),
  step('确认发布','核对材料、焊口和三维预览后点击“确认发布模型”。','publish-model',{gone:mark('publish-model')}),
 ]},
 { id:'pipecloud.arrival', title:'到货入库与库存查询', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', sample:'arrival', route:'/pipecloud/prefab/arrival', steps:[
  step('打开到货导入','点击“导入入库单”页签。','arrival-import-tab'),
  step('选择入库单','在到货导入区域选择入库 Excel。','arrival-file',{event:'change'}),
  step('预览入库单','点击预览，核对材料代码、数量和单位。','arrival-preview',{expect:mark('arrival-confirm')}),
  step('确认入库','点击确认导入，查看入库结果。','arrival-confirm',{request:{path:'/uploads/arrival-order/$'}}),
 ]},
 { id:'pipecloud.enable', title:'在普通应用中启用 PipeCloud', group:'PipeCloud', plugin:'pipecloud', application:true, permission:'form.design', route:'/apps/{appId}/design', steps:[
  step('打开应用功能','点击“应用功能”页签。','application-features'),
  step('选择 PipeCloud','在应用功能菜单中点击“PipeCloud”。','feature-pipecloud.enable'),
  step('启用施工能力','点击“启用 PipeCloud”，添加施工业务功能。','enable-pipecloud',{request:{path:'/projects/[0-9]+/plugins/pipecloud/enable/$'},gone:mark('enable-pipecloud')}),
 ]},
 { id:'pipecloud.material', title:'材料匹配与锁定', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', route:'/pipecloud/prefab/materialLocking', steps:[
  step('匹配材料','点击材料匹配与锁定，打开参数配置。','workflow-material-locking',{expect:mark('confirm-material-locking')}),
  step('确认匹配与锁定','核对参数后点击确认匹配与锁定。','confirm-material-locking',jobDone),
 ]},
 ...[
  ['coating','防腐委托排产','antiCorrosion','anti-corrosion-pre-schedule','anti-corrosion-schedule'],
  ['cutting','下料排产','cutting','weld-pre-schedule','cutting-schedule'],
  ['welding','焊接排产','welding','welding-pre-schedule','auto-weld-schedule'],
 ].map(([id,title,module,pre,action]) => ({id:`pipecloud.${id}`, title, group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', route:`/pipecloud/prefab/${module}`, steps:[
  step('生成预排产','点击生成预排产，查看候选记录。',`workflow-${pre}`,jobDone),
  step('生成待确认计划','点击生成按钮，打开参数配置。',`workflow-${action}`,{expect:mark(`confirm-${action}`)}),
  step('确认生成','核对参数后点击确认生成。',`confirm-${action}`,{expect:mark('commit-plan'),idle:true}),
  step('核对并保存','核对计划预览后点击保存。','commit-plan',{request:{path:'/schedule/stage/commit/$'},gone:mark('commit-plan')}),
 ]})),
 { id:'pipecloud.schedule', title:'生成总排产计划', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', permission:'pipecloud.run', route:'/pipecloud/prefab/schedule', steps:[
  step('生成计划','点击生成按钮，打开参数配置。','workflow-future-schedule',{expect:mark('confirm-future-schedule')}),
  step('确认生成','核对参数后点击确认生成。','confirm-future-schedule',{expect:mark('commit-plan'),idle:true}),
  step('保存总计划','核对日期和工作量后确认保存。','commit-plan',{request:{path:'/schedule/stage/commit/$'},gone:mark('commit-plan')}),
 ]},
 { id:'pipecloud.spool', title:'管段和三维模型检查', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', route:'/pipecloud/spool-check', steps:[
  step('查找管段','在搜索框中输入需要查找的管线号。','search-spool',{event:'input'}),
  step('选择管段','点击左侧管段，查看焊口和模型匹配结果。','select-spool'),
  step('定位模型','点击定位按钮，在三维视图中查看选中的管段。','locate-spool'),
 ]},
 { id:'pipecloud.export', title:'导出业务文件', group:'PipeCloud', plugin:'pipecloud', application:'pipecloud', route:'/pipecloud/files/export', steps:[
  step('选择文件','点击“全选”，选择要导出的文件。','select-exports'),
  step('导出文件','点击“导出选中文件”，等待任务完成并下载。','download-exports',{request:{path:'/files/batch-export/start/$'},expect:mark('export-success'),idle:true}),
 ]},

 { id:'platform.directory', title:'创建组织部门', group:'基础平台', admin:true, route:'/management/directory', steps:[
  step('新增部门','在组织与人员页签点击“新增部门”。','add-department'),
  step('输入编码','输入部门编码 tutorial_team。','department-code',{event:'input'}),
  step('输入名称','输入部门名称“教程练习组”。','department-name',{event:'input'}),
  step('保存部门','点击“保存部门”，在部门树中查看新部门。','save-department',{request:{path:'/directory/departments/'}}),
 ]},
 { id:'platform.settings', title:'调整主题与悬停提示', group:'基础平台', route:'/settings', steps:[
  step('选择界面主题','打开前台主题下拉框，选择喜欢的主题，设置会立即生效。','workbench-theme'),
  step('切换提示','点击悬停提示开关，开启或关闭提示；只影响当前浏览器。','toggle-tooltips'),
 ]},
 { id:'platform.approval', title:'发起审批并查看进度', group:'基础平台', plugin:'approval', application:true, permission:'workflow.start', route:'/workflows', steps:[
  step('发起审批','点击“发起审批”。','start-approval'),
  step('选择流程','在下拉框中选择练习表单对应的审批流程。','approval-definition'),
  step('选择业务记录','选择需要发起审批的业务记录。','approval-record'),
  step('提交审批','点击“提交审批”。','submit-approval',{request:{path:'/workflows/instances/$'}}),
  step('查看进度','查看当前节点和审批记录，点击“关闭”。','close-approval-detail'),
 ]},

]
export function lessonRoute(lesson, appId, override) {
 const value = (override || lesson.route).replaceAll('{appId}', String(appId || ''))
 const url = new URL(value, 'https://cms.local')
 if (lesson.plugin && appId) url.searchParams.set('project_id', String(appId))
 return url.pathname + url.search
}
export function visibleLessons(plugins) { return lessons.filter(lesson => !lesson.plugin || plugins.includes(lesson.plugin)) }
