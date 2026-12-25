import {createRouter,createWebHistory,START_LOCATION} from 'vue-router'
import {consumePreviewReturnPath} from '../platform/previewNavigation'
import {pluginRoutes,loadPlugins,enabledPlugins} from '../platform/plugins/registry'
import {refreshAuth,authenticated,authReady} from '../services/authState'
const router=createRouter({history:createWebHistory(),routes:[
 {path:'/collect/:token',component:()=>import('../platform/forms/PublicCollection.vue'),meta:{publicForm:true}},
 {path:"/plugin-error",component:()=>import("../platform/plugins/LoadError.vue")},
 {path:"/management/plugins",component:()=>import("../platform/plugins/Management.vue")},
 ...pluginRoutes,
 {path:'/apps/:appId(\\d+)/:mode(design)?',component:()=>import('../views/Application.vue')},
 {path:'/login',component:()=>import('../views/Login.vue')},
 {path:'/connection-error',component:()=>import('../views/ConnectionError.vue')},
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
router.beforeEach((to,from)=>{
 if(to.meta.publicForm)return
 if(from!==START_LOCATION)return
 const path=consumePreviewReturnPath()
 if(path&&path!==to.fullPath){const target=router.resolve(path);return {path:target.path,query:target.query,hash:target.hash,replace:true}}
})
router.beforeEach(async to=>{if(to.meta.publicForm)return true;if(to.path==='/connection-error')return;let ok;try{ok=await refreshAuth()}catch{if(authReady.value&&authenticated.value)ok=true;else return {path:'/connection-error',query:{redirect:to.fullPath}}}if(!ok&&to.path!='/login')return {path:'/login',query:{redirect:to.fullPath}};if(ok&&to.path!='/plugin-error'){try{await loadPlugins()}catch{return {path:'/plugin-error',query:{redirect:to.fullPath}}};if(to.meta.plugin&&!enabledPlugins.value.includes(to.meta.plugin))return '/home'};if(ok&&to.path==='/login')return '/home'})
window.addEventListener('erp:auth-expired',()=>{if(!router.currentRoute.value.meta.publicForm&&!['/login','/connection-error'].includes(router.currentRoute.value.path))router.replace({path:'/login',query:{redirect:router.currentRoute.value.fullPath}})})
router.beforeEach((to, from) => {
  if (to.meta.applicationShell && to.meta.plugin === from.meta.plugin &&
      to.query.project_id === undefined && from.query.project_id !== undefined) {
    return { path: to.path, query: { ...to.query, project_id: from.query.project_id }, hash: to.hash }
  }
})
export default router
