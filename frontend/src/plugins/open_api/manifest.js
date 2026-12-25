export default {
  id:'open_api', version:'1.0.1', apiVersion:1, requires:[],
  routes:[{path:'/management/open-api',component:()=>import('./KeyManagement.vue')}],
  managementLinks:[{id:'open_api.keys',title:'开放接口',to:'/management/open-api',icon:'mdi-key-chain-variant',adminOnly:true}],
}
