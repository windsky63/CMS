export default {
  id: 'approval', version:'1.5.1',apiVersion: 1,
  routes: [{ path:'/workflows', component:()=>import('./Workflows.vue') }],
  designTabs: [{id:'workflow',title:'流程设计',order:20,load:()=>import('./Workflows.vue')}],
  homePanels: [{id:'workflow-inbox',load:()=>import('./WorkflowInbox.vue')}],
  recordActions: [{id:'approval-submit',permission:'workflow.start',load:()=>import('./RecordAction.vue')}],
}
