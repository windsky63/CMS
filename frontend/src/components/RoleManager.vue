<script setup>
import {computed,onMounted,ref} from 'vue'
import {requestJson,postJson} from '../api/http'
import RoleScopeTree from './RoleScopeTree.vue'
const editorOpen=ref(false),roles=ref([]),catalog=ref([]),applications=ref([]),editor=ref(null),busy=ref(false),error=ref(''),deleteOpen=ref(false)
const groups=computed(()=>[...new Set(catalog.value.map(p=>p.group))])
async function load(){const d=await requestJson('/accounts/roles/');roles.value=d.roles;catalog.value=d.permissions;applications.value=d.applications}
async function run(fn){if(busy.value)return;busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
function edit(role){editor.value=role?JSON.parse(JSON.stringify(role)):{name:'',permissions:[],applications:[],scoped:true};editorOpen.value=true}
async function submit(method='POST'){
  const body={...editor.value}
  if(!body.scoped)delete body.applications
  await postJson('/accounts/roles/',body,{method});deleteOpen.value=false;editorOpen.value=false;await load()
}
onMounted(()=>run(load))
</script>
<template>
  <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{error}}</v-alert>
  <v-card class="module-panel" :loading="busy">
    <div class="section-head"><h2>角色与权限</h2><v-btn color="primary" prepend-icon="mdi-plus" @click="edit()">创建角色</v-btn></div>
    <p class="management-description">先配置角色可访问的应用、层级与表单，再选择可执行的操作。注册用户自动获得默认角色，权限调整对已有用户同时生效。</p>
    <v-table class="management-table"><thead><tr><th>角色名称</th><th>访问范围</th><th>操作</th></tr></thead><tbody>
      <tr v-for="role in roles" :key="role.id"><td>{{role.name}}<v-chip v-if="role.default" size="x-small" color="primary" class="ml-2">注册默认</v-chip><span v-if="role.builtin" class="management-muted"> · 内置</span></td><td>{{role.scoped?`${role.applications.length} 个应用`:'保留原有应用分配'}}</td><td><v-btn variant="text" color="primary" :disabled="busy" @click="edit(role)">配置权限</v-btn></td></tr>
    </tbody></v-table>
  </v-card>
  <v-dialog v-model="editorOpen" :persistent="busy" max-width="920" scrollable>
    <v-card class="management-ui management-dialog"><div class="management-dialog-head"><h2>角色权限配置</h2><v-btn icon="mdi-close" variant="text" :disabled="busy" aria-label="关闭角色配置" @click="editorOpen=false"/></div>
      <v-card-text v-if="editor" class="management-dialog-body">
        <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{error}}</v-alert>
        <div class="management-control mb-4"><label>角色名称</label><v-text-field v-model="editor.name" hide-details :disabled="busy"/></div>
        <v-alert v-if="editor.default" type="info" variant="tonal" class="mb-4">此角色自动分配给新注册用户。未勾选应用时，注册用户没有业务访问权限。</v-alert>
        <section class="role-group"><h3>可访问范围</h3>
          <v-alert v-if="!editor.scoped" type="info" variant="tonal" class="my-3">当前按原有用户与应用的分配关系授权。启用范围配置后，仅保留这里勾选的应用。<v-btn variant="text" color="primary" @click="editor.scoped=true">设置应用与表单范围</v-btn></v-alert>
          <template v-if="editor.scoped">
            <p class="management-description">勾选层级会包含其所有下级表单；也可单独选择表单。应用已勾选但未选择表单时，仅允许应用入口及所授予的应用级操作。</p>
            <RoleScopeTree v-model="editor.applications" :applications="applications" :disabled="busy"/>
          </template>
        </section>
        <section v-for="group in groups" :key="group" class="role-group"><h3>{{group}}</h3><div class="role-options"><v-checkbox v-for="permission in catalog.filter(p=>p.group===group)" :key="permission.code" v-model="editor.permissions" :value="permission.code" :label="permission.name" hide-details density="compact" color="primary" :disabled="busy"/></div></section>
      </v-card-text>
      <v-card-actions class="management-dialog-actions"><v-btn v-if="editor?.id&&!editor?.builtin&&!editor?.default" color="error" variant="text" :disabled="busy" @click="deleteOpen=true">删除角色</v-btn><v-spacer/><v-btn :disabled="busy" @click="editorOpen=false">取消</v-btn><v-btn color="primary" :loading="busy" @click="run(()=>submit())">保存权限</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
  <v-dialog v-model="deleteOpen" max-width="440" :persistent="busy"><v-card title="确认删除角色"><v-card-text>将永久删除“{{editor?.name}}”。仍在使用的角色无法删除。</v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="deleteOpen=false">取消</v-btn><v-btn color="error" :loading="busy" @click="run(()=>submit('DELETE'))">确认删除</v-btn></v-card-actions></v-card></v-dialog>
</template>
<style scoped>.role-group{border-top:1px solid var(--line);padding:16px 0}.role-group h3{font-size:14px;margin-bottom:8px}.role-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:4px 16px}.role-options :deep(.v-label){font-size:13px;line-height:1.5;white-space:normal}</style>
