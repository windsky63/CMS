import helpTopics from './helpTopics.js'
export default {
  id: 'pipecloud', name: 'PipeCloud 管道施工', version: '3.4.10', apiVersion: 1, requires: ['listing', 'pcf_idf', 'dashboard'],
  applicationFeatures:[{id:'pipecloud.enable',title:'PipeCloud',icon:'mdi-pipe',load:()=>import('./EnablePanel.vue')}],
  settingsPanels:[{id:'pipecloud.preferences',applicationPlugin:'pipecloud',load:()=>import('./SettingsPanel.vue'),reset:async()=>{const state=await import('./business/services/pipecloudState');state.resetPreferences()}}],
  designTabs:[{id:'pipecloud-bindings',title:'业务表单绑定',order:80,scope:'application',applicationPlugin:'pipecloud',permissions:['pipecloud.configure','form.design','project.edit','pipecloud.view','project.view','form.view'],load:()=>import('./Workspace.vue')}],
  helpTopics,
  dashboardPanels:[
    {id:'pipecloud.analytics',title:'施工指标分析',panel:'analytics',defaultOptions:{query:{source:'welds',metric:'diameter_completion_rate',groupBy:'unit',filters:{}},chart:'metric'},load:()=>import('./AnalyticsPanel.vue'),editorLoad:()=>import('./AnalyticsEditor.vue')},
    {id:'pipecloud.initialization',title:'初始化与焊口统计',panel:'initialization',load:()=>import('./DashboardPanel.vue')},
    {id:'pipecloud.welding',title:'焊接进度与计划',panel:'welding',load:()=>import('./DashboardPanel.vue')},
    {id:'pipecloud.anti-corrosion',title:'防腐进度与计划',panel:'anti-corrosion',load:()=>import('./DashboardPanel.vue')},
    {id:'pipecloud.cutting',title:'下料进度与计划',panel:'cutting',load:()=>import('./DashboardPanel.vue')},
    {id:'pipecloud.arrival',title:'到货与库存统计',panel:'arrival',load:()=>import('./DashboardPanel.vue')},
  ],
  routes: [{ path: '/pipecloud', component: () => import('./Shell.vue'), meta: { applicationShell: true }, children: [
    { path: '', redirect: '/pipecloud/prefab/initialization' },
    { path: 'prefab/:moduleKey', name: 'pipecloud-prefab-module', component: () => import('./business/views/PrefabWorkspace/index.vue') },
    { path: 'home', name: 'pipecloud-prefab-home', component: () => import('./business/views/PrefabHome/index.vue') },
    { path: 'plans/:planKey', name: 'pipecloud-plan-viewer', component: () => import('./business/views/PlanViewer/index.vue') },
    { path: 'libraries/:libraryKey?', name: 'pipecloud-weld-library', redirect: to => {const id=Number(to.query.project_id||globalThis.localStorage?.getItem('erp.selectedProjectId'));return Number.isSafeInteger(id)&&id>0?`/apps/${id}`:'/home'} },
    { path: 'files/parser', name: 'pipecloud-file-parser', component: () => import('./business/views/FileParser/index.vue') },
    { path: 'files/export', name: 'pipecloud-file-export', component: () => import('./business/views/FileExport/index.vue') },
    { path: 'spool-check', name: 'pipecloud-spool-check', component: () => import('./business/views/SpoolCheckRoute.vue') },
    { path: 'factory', name: 'pipecloud-prefab-factory', component: () => import('./business/views/PrefabFactoryRoute.vue') },
  ] }],
  fieldControls: [
    { id: 'pipecloud.json', legacy: true, title: 'PipeCloud JSON', baseType: 'text', load: () => import('./FieldControl.vue') },
    { id: 'pipecloud.datetime', legacy: true, title: 'PipeCloud 日期时间', baseType: 'text', load: () => import('./FieldControl.vue') },
    { id: 'pipecloud.integer', legacy: true, title: 'PipeCloud 整数', baseType: 'number', load: () => import('./FieldControl.vue') },
    { id: 'pipecloud.positive_integer', legacy: true, title: 'PipeCloud 非负整数', baseType: 'number', load: () => import('./FieldControl.vue') },
  ],
}
