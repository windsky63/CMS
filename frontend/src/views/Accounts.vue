<script setup>
import {computed,onMounted,ref} from 'vue'
import PageHeader from '../components/PageHeader.vue'
import RoleManager from '../components/RoleManager.vue'
import {requestJson,postJson} from '../api/http'
import {fetchDashboardSession,changeDashboardSession} from '../services/dataDashboard'
import {useRoute,useRouter} from 'vue-router'
import {refreshAuth} from '../services/authState'
const editorOpen=ref(false)

const router=useRouter()
const route=useRoute()
const section=computed(()=>route.params.section||'account')
const sectionTitle=computed(()=>({account:'账号设置',users:'用户管理',permissions:'应用权限',console:'管理控制台',dashboards:'看板页面管理',roles:'角色与权限'}[section.value]))
const session=ref({}),me=ref({}),users=ref([]),projects=ref([]),roles=ref([]),error=ref(''),busy=ref(false),username=ref(''),password=ref(''),oldPassword=ref(''),newPassword=ref(''),editor=ref(null)
async function write(path,body){const {token}=await requestJson('/assistant/csrf/');return postJson(path,body,{headers:{'X-CSRFToken':token}})}
async function load(){session.value=await fetchDashboardSession();if(session.value.authenticated){me.value=await requestJson('/accounts/me/');if(me.value.admin){const d=await requestJson('/accounts/users/');users.value=d.users;projects.value=d.projects;roles.value=d.roles}}}
async function run(fn){busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function login(out=false){await changeDashboardSession(username.value,password.value,out);password.value='';await refreshAuth();if(out)await router.replace('/login');else await load()}
function edit(u){editor.value=u?JSON.parse(JSON.stringify({...u,password:''})):{username:'',password:'',active:true,assignments:[]};editorOpen.value=true}
function role(id){return editor.value.assignments.filter(m=>m.projectId===id).map(m=>m.roleId)}
function setRole(id,values){editor.value.assignments=editor.value.assignments.filter(m=>m.projectId!==id);for(const value of values)editor.value.assignments.push({projectId:id,roleId:value})}
function clearEditor(){if(!editorOpen.value)editor.value=null}
onMounted(()=>run(load))
</script>
<template>
  <div class="management-ui">
    <PageHeader :title="sectionTitle"><template #actions><v-btn color="secondary" variant="tonal" prepend-icon="mdi-refresh" :disabled="busy" @click="run(load)">刷新</v-btn></template></PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{error}}</v-alert>
    <RoleManager v-if="section==='roles'&&me.admin"/>
    <v-alert v-if="!['account','dashboards'].includes(section) && session.authenticated && !me.admin" type="warning" variant="tonal">该功能需要系统管理员权限。</v-alert>

    <template v-if="section==='account' && session.authenticated">
      <v-card class="module-panel" elevation="0" :loading="busy">
        <div class="section-head"><div class="management-heading"><v-icon icon="mdi-account-circle-outline" color="primary"/><h2>当前账号</h2></div><v-btn color="secondary" variant="tonal" prepend-icon="mdi-logout" :disabled="busy" @click="run(()=>login(true))">退出登录</v-btn></div>
        <div class="management-account-summary"><div class="management-avatar"><v-icon icon="mdi-account-outline" size="28"/></div><div><strong>{{session.username}}</strong><p>{{me.admin?'系统管理员':'应用成员'}}<span class="management-status is-active">已登录</span></p></div></div>
      </v-card>
      <v-card class="module-panel" elevation="0">
        <div class="section-head"><h2>修改密码</h2></div><p class="management-description">更新当前账号的登录密码。</p>
        <form class="management-form" @submit.prevent="run(async()=>{await write('/accounts/me/',{oldPassword,newPassword});oldPassword='';newPassword=''})">
          <div class="management-control"><label for="account-old-password">原密码</label><v-text-field id="account-old-password" v-model="oldPassword" type="password" autocomplete="current-password" placeholder="输入当前密码" aria-label="原密码" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
          <div class="management-control"><label for="account-new-password">新密码</label><v-text-field id="account-new-password" v-model="newPassword" type="password" autocomplete="new-password" placeholder="输入新密码" aria-label="新密码" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
          <div class="management-form-actions"><v-btn type="submit" color="primary" :loading="busy" :disabled="!oldPassword||!newPassword">保存密码</v-btn></div>
        </form>
      </v-card>
    </template>

    <v-card v-if="section==='console' && me.admin" class="module-panel" elevation="0"><div class="section-head"><div class="management-heading"><v-icon icon="mdi-console" color="primary"/><h2>系统管理控制台</h2></div></div><p class="management-description">维护用户组、应用、应用成员和看板版本历史。</p><v-btn href="/admin/" target="_blank" color="primary" variant="tonal" prepend-icon="mdi-open-in-new">打开管理控制台</v-btn></v-card>

    <v-card v-if="session.authenticated && me.admin && ['users','permissions'].includes(section)" class="module-panel" elevation="0" :loading="busy">
      <div class="section-head"><div class="management-heading"><h2>{{section==='users'?'账号列表':'应用授权'}}</h2><span class="management-count">{{users.length}} 个账号</span></div><div class="management-actions"><v-btn v-if="section==='users'" color="primary" prepend-icon="mdi-account-plus-outline" :disabled="busy" @click="edit()">创建用户</v-btn></div></div>
      <p class="management-description">{{section==='users'?'维护账号状态和登录信息，按需分配应用权限。':'按账号分配应用的查看或编辑权限，未授权的应用不可访问。'}}</p>
      <v-table class="management-table" density="compact">
        <thead><tr><th>用户名</th><th>账号状态</th><th>{{section==='permissions'?'已授权应用 / 角色':'应用范围'}}</th><th class="management-action-column">操作</th></tr></thead>
        <tbody><tr v-for="u in users" :key="u.id"><td><span class="management-username"><v-icon :icon="u.admin?'mdi-shield-crown-outline':'mdi-account-outline'" size="16"/>{{u.username}}</span></td><td><span class="management-status" :class="{'is-active':u.active}">{{u.active?'启用':'停用'}}</span></td><td><span v-if="u.admin" class="management-muted">全部应用 · 系统管理员</span><div v-else-if="section==='permissions'" class="management-role-list"><span v-for="m in u.assignments" :key="`${m.projectId}:${m.roleId}`" class="management-role">{{projects.find(p=>p.id===m.projectId)?.project_name||m.projectId}}<small>{{m.roleName}}</small></span><span v-if="!u.assignments.length" class="management-muted">未授权</span></div><span v-else>{{new Set(u.assignments.map(m=>m.projectId)).size}} 个应用</span></td><td><v-btn size="small" color="primary" variant="text" :disabled="u.admin||busy" @click="edit(u)">{{section==='permissions'?'配置权限':'编辑账号'}}</v-btn></td></tr><tr v-if="!users.length"><td colspan="4" class="management-empty">暂无账号记录</td></tr></tbody>
      </v-table>
    </v-card>
  </div>

  <v-dialog v-model="editorOpen" :persistent="busy" @after-leave="clearEditor" max-width="720" scrollable>
    <v-card class="management-ui management-dialog" elevation="0">
      <div class="management-dialog-head"><div><h2>{{editor?.id?'编辑账号与权限':'创建用户'}}</h2><p>设置登录信息，按应用授予访问权限。</p></div><v-btn icon="mdi-close" variant="text" aria-label="关闭用户编辑" :disabled="busy" @click="editorOpen=false"/></div>
      <v-card-text v-if="editor" class="management-dialog-body">
        <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{error}}</v-alert>
        <div class="management-form-grid">
          <div class="management-control"><label for="edit-account-name">用户名</label><v-text-field id="edit-account-name" v-model="editor.username" placeholder="输入用户名" aria-label="用户名" variant="outlined" density="compact" :disabled="!!editor.id||busy" hide-details/></div>
          <div class="management-control"><label for="edit-account-password">{{editor.id?'重置密码':'初始密码'}}</label><v-text-field id="edit-account-password" v-model="editor.password" type="password" autocomplete="new-password" :placeholder="editor.id?'留空保留原密码':'输入初始密码'" aria-label="账号密码" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
        </div>
        <div class="management-check"><v-checkbox-btn id="edit-account-active" v-model="editor.active" color="primary" :disabled="busy" aria-label="启用账号"/><label for="edit-account-active">启用账号</label><span class="management-muted">停用后无法登录系统</span></div>
        <div class="management-subhead"><h3>应用角色分配</h3><span>可多选角色，留空表示不授权</span></div>
        <div class="management-permissions"><div v-for="p in projects" :key="p.id" class="management-permission-row"><label :for="`project-role-${p.id}`">{{p.project_name}}</label><v-select :id="`project-role-${p.id}`" :model-value="role(p.id)" :items="roles.map(r=>({title:r.name,value:r.id}))" multiple chips clearable :aria-label="`${p.project_name}的权限`" variant="outlined" density="compact" hide-details :disabled="busy" @update:model-value="setRole(p.id,$event||[])"/></div><p v-if="!projects.length" class="management-empty">暂无可分配应用</p></div>
      </v-card-text>
      <v-card-actions class="management-dialog-actions"><v-spacer/><v-btn variant="text" :disabled="busy" @click="editorOpen=false">取消</v-btn><v-btn color="primary" variant="flat" :loading="busy" @click="run(async()=>{await write('/accounts/users/',editor);editorOpen=false;await load()})">保存设置</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>
<style src="../styles/management.css"></style>
