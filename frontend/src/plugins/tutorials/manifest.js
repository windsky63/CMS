export default { id:'tutorials', name:'操作教程', version:'1.3.4', apiVersion:1, requires:[],
 routes:[{path:'/tutorials',component:()=>import('./Transition.vue')}],
 toolbarPanels:[{id:'tutorials.guide',load:()=>import('./Guide.vue')}] }
