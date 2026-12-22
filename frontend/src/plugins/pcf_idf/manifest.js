export default {
  id: 'pcf_idf', name: 'PCF/IDF 解析', version: '1.1.0', apiVersion: 1,
  routes: [{ path: '/pcf_idf', component: () => import('./Workspace.vue') }],
  designTabs: [{ id: 'pcf_idf.parse', title: 'PCF/IDF 解析', order: 85, scope: 'application', permissions: ['pcf_idf.view'], load: () => import('./Workspace.vue') }],
}
