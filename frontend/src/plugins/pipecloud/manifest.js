import helpTopics from './helpTopics.js'
export default {
  id: 'pipecloud', name: 'PipeCloud 管道施工', version: '3.0.0', apiVersion: 1, requires: ['listing', 'pcf_idf'],
  applicationFeatures:[{id:'pipecloud.enable',title:'PipeCloud',icon:'mdi-pipe',load:()=>import('./EnablePanel.vue')}],
  settingsPanels:[{id:'pipecloud.preferences',applicationPlugin:'pipecloud',load:()=>import('./SettingsPanel.vue'),reset:async()=>{const state=await import('./business/services/pipecloudState');state.resetPreferences()}}],
  designTabs:[{id:'pipecloud-bindings',title:'业务表单绑定',order:80,scope:'application',applicationPlugin:'pipecloud',permissions:['pipecloud.configure','form.design','project.edit','pipecloud.view','project.view','form.view'],load:()=>import('./Workspace.vue')}],
  helpTopics,
  routes: [{ path: '/pipecloud', component: () => import('./Shell.vue'), meta: { applicationShell: true }, children: [
    { path: '', redirect: '/pipecloud/prefab/initialization' },
    { path: 'prefab/:moduleKey', name: 'pipecloud-prefab-module', component: () => import('./business/views/PrefabWorkspace/index.vue') },
    { path: 'home', name: 'pipecloud-prefab-home', component: () => import('./business/views/PrefabHome/index.vue') },
    { path: 'plans/:planKey', name: 'pipecloud-plan-viewer', component: () => import('./business/views/PlanViewer/index.vue') },
    { path: 'libraries/:libraryKey', name: 'pipecloud-weld-library', component: () => import('./business/views/WeldLibraryViewer/index.vue') },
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
