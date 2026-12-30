export default {
  id: 'pcf_idf', name: 'PCF/IDF 解析', version: '1.5.3', apiVersion: 1,
  routes: [{ path: '/pcf_idf', component: () => import('./Workspace.vue'), meta: { applicationShell: true } }],
}
