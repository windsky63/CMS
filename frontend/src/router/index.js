import {createRouter,createWebHistory} from 'vue-router'
import {pluginRoutes,loadPlugins,enabledPlugins} from '../platform/plugins/registry'
import {refreshAuth} from '../services/authState'
const router=createRouter({history:createWebHistory(),routes:[
 {path:"/plugin-error",component:()=>import("../platform/plugins/LoadError.vue")},
 {path:"/management/plugins",component:()=>import("../platform/plugins/Management.vue")},
 ...pluginRoutes,
 {path:'/apps/:appId(\\d+)/:mode(design)?',component:()=>import('../views/Application.vue')},
 {path:'/login',component:()=>import('../views/Login.vue')},
 {path:'/',redirect:'/home'},
 {path:'/home',component:()=>import('../views/Home.vue')},
 {path:'/settings',component:()=>import('../views/SystemSettings.vue')},
 {path:'/tables',component:()=>import('../views/TableBuilder/index.vue')},
 {path:'/management/files',component:()=>import('../platform/files/FileCenter.vue')},
 {path:'/management/tasks',component:()=>import('../platform/jobs/TaskCenter.vue')},
 {path:'/management/directory',component:()=>import('../platform/directory/DirectoryCenter.vue')},
 {path:'/files',redirect:to=>({path:'/management/files',query:to.query,hash:to.hash})},
 {path:'/tasks',redirect:to=>({path:'/management/tasks',query:to.query,hash:to.hash})},
 {path:'/directory',redirect:to=>({path:'/management/directory',query:to.query,hash:to.hash})},
 {path:'/management/apps',component:()=>import('../views/Home.vue'),props:{management:true}},
 {path:'/management/console',redirect:'/management'},
 {path:'/management/:section(users|permissions|roles)?',component:()=>import('../views/Accounts.vue')},
 {path:'/:pathMatch(.*)*',redirect:'/home'}
]})
router.beforeEach(async to=>{const ok=await refreshAuth();if(!ok&&to.path!='/login')return '/login';if(ok&&to.path!='/plugin-error'){try{await loadPlugins()}catch{return '/plugin-error'};if(to.meta.plugin&&!enabledPlugins.value.includes(to.meta.plugin))return '/home'};if(ok&&to.path==='/login')return '/home'})
router.beforeEach((to, from) => {
  if (to.meta.applicationShell && to.meta.plugin === from.meta.plugin &&
      to.query.project_id === undefined && from.query.project_id !== undefined) {
    return { path: to.path, query: { ...to.query, project_id: from.query.project_id }, hash: to.hash }
  }
})
export default router
