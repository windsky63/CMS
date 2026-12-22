export default {
  id: 'prefab_depth', name: '预制深度', version: '1.1.0', apiVersion: 1, requires: ['pcf_idf'],
  routes: [{ path: '/prefab_depth', component: () => import('./Workspace.vue'), meta: { applicationShell: true } }],
}
