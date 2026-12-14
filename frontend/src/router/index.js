import {createRouter,createWebHistory} from 'vue-router'
import {refreshAuth} from '../services/authState'
const router=createRouter({history:createWebHistory(),routes:[
 {path:'/login',component:()=>import('../views/Login.vue')},
 {path:'/',redirect:'/home'},
 {path:'/home',component:()=>import('../views/Home.vue')},
 {path:'/dashboard',component:()=>import('../views/ErpDashboard.vue')},
 {path:'/tables',component:()=>import('../views/TableBuilder/index.vue')},
 {path:'/management/apps',component:()=>import('../views/Home.vue'),props:{management:true}},
 {path:'/management/:section(users|permissions|roles|console)?',component:()=>import('../views/Accounts.vue')},
 {path:'/ai',component:()=>import('../views/ErpAssistant.vue')},
 {path:'/:pathMatch(.*)*',redirect:'/home'}
]})
router.beforeEach(async to=>{const ok=await refreshAuth();if(!ok&&to.path!='/login')return '/login';if(ok&&to.path==='/login')return '/home'})
export default router
