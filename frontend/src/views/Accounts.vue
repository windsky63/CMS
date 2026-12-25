<script setup>
import {computed,onMounted,ref} from 'vue'
import PageHeader from '../components/PageHeader.vue'
import RoleManager from '../components/RoleManager.vue'
import {requestJson,postJson} from '../api/http'
import {useRoute,useRouter} from 'vue-router'
import {authenticated,signOut} from '../services/authState'
const editorOpen=ref(false)

const router=useRouter()
const route=useRoute()
const section=computed(()=>route.params.section||'account')
const sectionTitle=computed(()=>({account:'账号设置',users:'用户管理',permissions:'应用权限',dashboards:'看板页面管理',roles:'角色与权限'}[section.value]))
const me=ref({}),users=ref([]),projects=ref([]),roles=ref([]),error=ref(''),busy=ref(false),oldPassword=ref(''),newPassword=ref(''),editor=ref(null)
async function load(){
  me.value=await requestJson('/accounts/me/')
  if(me.value.admin){
    const data=await requestJson('/accounts/users/')
    users.value=data.users
    projects.value=data.projects
    roles.value=data.roles
  }
}
async function run(fn){busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function logout(){await signOut();await router.replace('/login')}
function edit(u){editor.value=u?JSON.parse(JSON.stringify({...u,password:''})):{username:'',password:'',active:true,assignments:[],roleIds:[]};editorOpen.value=true}
function role(id){return editor.value.assignments.filter(m=>m.projectId===id).map(m=>m.roleId)}
function setRole(id,values){editor.value.assignments=editor.value.assignments.filter(m=>m.projectId!==id);for(const value of values)editor.value.assignments.push({projectId:id,roleId:value})}
function clearEditor(){if(!editorOpen.value)editor.value=null}
onMounted(()=>run(load))
</script>
<template>
  <div class="management-ui">
    <PageHeader :title="sectionTitle"><template #actions><v-btn color="secondary" variant="tonal" prepend-icon="mdi-refresh" :disabled="busy" @click="run(load)"> {{ $label("刷新") }} </v-btn></template></PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
    <RoleManager v-if="section==='roles'&&me.admin"/>
    <v-alert v-if="!['account','dashboards'].includes(section) && authenticated && !me.admin" type="warning" variant="tonal"> {{ $label("该功能需要系统管理员权限。") }} </v-alert>

    <template v-if="section==='account' && authenticated">
      <v-card class="module-panel" elevation="0" :loading="busy">
        <div class="section-head"><div class="management-heading"><v-icon icon="mdi-account-circle-outline" color="primary"/><h2> {{ $label("当前账号") }} </h2></div><v-btn color="secondary" variant="tonal" prepend-icon="mdi-logout" :disabled="busy" @click="run(logout)"> {{ $label("退出登录") }} </v-btn></div>
        <div class="management-account-summary"><div class="management-avatar"><v-icon icon="mdi-account-outline" size="28"/></div><div><strong>{{me.username}}</strong><p>{{me.admin?$label("系统管理员"):$label("应用成员")}}<span class="management-status is-active"> {{ $label("已登录") }} </span></p></div></div>
      </v-card>
      <v-card class="module-panel" elevation="0">
        <div class="section-head"><h2> {{ $label("修改密码") }} </h2></div><p class="management-description"> {{ $label("更新当前账号的登录密码。") }} </p>
        <form class="management-form" @submit.prevent="run(async()=>{await postJson('/accounts/me/',{oldPassword,newPassword});oldPassword='';newPassword=''})">
          <div class="management-control"><label for="account-old-password"> {{ $label("原密码") }} </label><v-text-field id="account-old-password" v-model="oldPassword" type="password" autocomplete="current-password" :placeholder="$label(&quot;输入当前密码&quot;)" :aria-label="$label(&quot;原密码&quot;)" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
          <div class="management-control"><label for="account-new-password"> {{ $label("新密码") }} </label><v-text-field id="account-new-password" v-model="newPassword" type="password" autocomplete="new-password" :placeholder="$label(&quot;输入新密码&quot;)" :aria-label="$label(&quot;新密码&quot;)" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
          <div class="management-form-actions"><v-btn type="submit" color="primary" :loading="busy" :disabled="!oldPassword||!newPassword"> {{ $label("保存密码") }} </v-btn></div>
        </form>
      </v-card>
    </template>



    <v-card v-if="authenticated && me.admin && ['users','permissions'].includes(section)" class="module-panel" elevation="0" :loading="busy">
      <div class="section-head"><div class="management-heading"><h2>{{section==='users'?$label("账号列表"):$label("应用授权")}}</h2><span class="management-count">{{users.length}} {{ $label("个账号") }} </span></div><div class="management-actions"><v-btn v-if="section==='users'" color="primary" prepend-icon="mdi-account-plus-outline" :disabled="busy" @click="edit()"> {{ $label("创建用户") }} </v-btn></div></div>
      <p class="management-description">{{section==='users'?$label("维护账号状态和登录信息，按需分配应用权限。"):$label("按账号分配应用的查看或编辑权限，未授权的应用不可访问。")}}</p>
      <v-table class="management-table" density="compact">
        <thead><tr><th> {{ $label("用户名") }} </th><th> {{ $label("账号状态") }} </th><th>{{section==='permissions'?$label("已授权应用 / 角色"):$label("应用范围")}}</th><th class="management-action-column"> {{ $label("操作") }} </th></tr></thead>
        <tbody><tr v-for="u in users" :key="u.id">
          <td><span class="management-username"><v-icon :icon="u.admin?'mdi-shield-crown-outline':'mdi-account-outline'" size="16"/>{{u.username}}</span></td>
          <td><span class="management-status" :class="{'is-active':u.active}">{{u.active?$label("启用"):$label("停用")}}</span></td>
          <td><span v-if="u.admin" class="management-muted"> {{ $label("全部应用 · 系统管理员") }} </span><div v-else class="management-role-list">
            <span v-for="r in u.roles" :key="`role-${r.id}`" class="management-role">{{r.name}}<small> {{ $label("继承角色访问范围") }} </small></span>
            <span v-for="m in u.assignments" :key="`${m.projectId}:${m.roleId}`" class="management-role">{{projects.find(p=>p.id===m.projectId)?.project_name||m.projectId}}<small>{{m.roleName}}</small></span>
            <span v-if="!u.assignments.length&&!u.roles?.length" class="management-muted"> {{ $label("未分配角色") }} </span>
          </div></td>
          <td><v-btn size="small" color="primary" variant="text" :disabled="u.admin||busy" @click="edit(u)">{{section==='permissions'?$label("配置权限"):$label("编辑账号")}}</v-btn></td>
        </tr><tr v-if="!users.length"><td colspan="4" class="management-empty"> {{ $label("暂无账号记录") }} </td></tr></tbody>
      </v-table>
    </v-card>
  </div>

  <v-dialog v-model="editorOpen" :persistent="busy" @after-leave="clearEditor" max-width="720" scrollable>
    <v-card class="management-ui management-dialog" elevation="0">
      <div class="management-dialog-head"><div><h2>{{editor?.id?$label("编辑账号与权限"):$label("创建用户")}}</h2><p> {{ $label("设置登录信息，按应用授予访问权限。") }} </p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭用户编辑&quot;)" :disabled="busy" @click="editorOpen=false"/></div>
      <v-card-text v-if="editor" class="management-dialog-body">
        <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
        <div class="management-form-grid">
          <div class="management-control"><label for="edit-account-name"> {{ $label("用户名") }} </label><v-text-field id="edit-account-name" v-model="editor.username" :placeholder="$label(&quot;输入用户名&quot;)" :aria-label="$label(&quot;用户名&quot;)" variant="outlined" density="compact" :disabled="!!editor.id||busy" hide-details/></div>
          <div class="management-control"><label for="edit-account-password">{{editor.id?$label("重置密码"):$label("初始密码")}}</label><v-text-field id="edit-account-password" v-model="editor.password" type="password" autocomplete="new-password" :placeholder="editor.id?$label(&quot;留空保留原密码&quot;):$label(&quot;输入初始密码&quot;)" :aria-label="$label(&quot;账号密码&quot;)" variant="outlined" density="compact" hide-details :disabled="busy"/></div>
        </div>
        <div class="management-check"><v-checkbox-btn id="edit-account-active" v-model="editor.active" color="primary" :disabled="busy" :aria-label="$label(&quot;启用账号&quot;)"/><label for="edit-account-active"> {{ $label("启用账号") }} </label><span class="management-muted"> {{ $label("停用后无法登录系统") }} </span></div>
        <div class="management-subhead"><h3> {{ $label("账号角色") }} </h3><span> {{ $label("继承角色中配置的应用、层级与表单范围") }} </span></div>
        <v-select v-model="editor.roleIds" :items="roles" item-title="name" item-value="id" :label="$label(&quot;账号角色&quot;)" multiple chips clearable hide-details :disabled="busy"/>
        <p class="management-description"> {{ $label("注册用户会自动分配默认角色；在这里可以调整该用户的角色。") }} </p>
        <div class="management-subhead"><h3> {{ $label("单独分配应用角色") }} </h3><span> {{ $label("兼容已有授权，角色已配置范围时仍受范围限制") }} </span></div>
        <div class="management-permissions"><div v-for="p in projects" :key="p.id" class="management-permission-row"><label :for="`project-role-${p.id}`">{{p.project_name}}</label><v-select :id="`project-role-${p.id}`" :model-value="role(p.id)" :items="roles.map(r=>({title:r.name,value:r.id}))" multiple chips clearable :aria-label="$label(&quot;{p0}的权限&quot;,{p0:(p.project_name)})" variant="outlined" density="compact" hide-details :disabled="busy" @update:model-value="setRole(p.id,$event||[])"/></div><p v-if="!projects.length" class="management-empty"> {{ $label("暂无可分配应用") }} </p></div>
      </v-card-text>
      <v-card-actions class="management-dialog-actions"><v-spacer/><v-btn variant="text" :disabled="busy" @click="editorOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="primary" variant="flat" :loading="busy" @click="run(async()=>{await postJson('/accounts/users/',editor);editorOpen=false;await load()})"> {{ $label("保存设置") }} </v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>
<style src="../styles/management.css"></style>
