<script setup>
import {computed,onMounted,ref} from 'vue'
import {requestJson,postJson} from '../api/http'
import RoleScopeTree from './RoleScopeTree.vue'
const editorOpen=ref(false),roles=ref([]),catalog=ref([]),applications=ref([]),editor=ref(null),busy=ref(false),error=ref(''),deleteOpen=ref(false)
const defaultRoleId=ref(null),selectedDefault=ref(null)
async function saveDefault(){await postJson('/accounts/roles/default/',{role_id:selectedDefault.value,previous_role_id:defaultRoleId.value});await load()}
const groups=computed(()=>[...new Set(catalog.value.map(p=>p.group))])
async function load(){const d=await requestJson('/accounts/roles/');roles.value=d.roles;catalog.value=d.permissions;applications.value=d.applications;defaultRoleId.value=d.default_role_id;selectedDefault.value=d.default_role_id}
async function run(fn){if(busy.value)return;busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
function edit(role){editor.value=role?JSON.parse(JSON.stringify(role)):{name:'',permissions:[],applications:[],scoped:true,all_applications:false};editorOpen.value=true}
async function submit(method='POST'){
  const body={...editor.value}
  if(!body.scoped&&!body.all_applications){delete body.applications;delete body.all_applications}
  await postJson('/accounts/roles/',body,{method});deleteOpen.value=false;editorOpen.value=false;await load()
}
onMounted(()=>run(load))
</script>
<template>
  <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
  <v-card class="module-panel" :loading="busy">
    <div class="section-head"><h2> {{ $label("角色与权限") }} </h2><v-btn color="primary" prepend-icon="mdi-plus" data-tour="create-role" @click="edit()"> {{ $label("创建角色") }} </v-btn></div>
    <p class="management-description"> {{ $label("先配置角色可访问的应用、层级与表单，再选择可执行的操作。注册用户自动获得默认角色，权限调整对已有用户同时生效。") }} </p>
    <div class="default-role-setting"><v-select v-model="selectedDefault" :items="roles" item-title="name" item-value="id" :label="$label(&quot;新用户默认角色&quot;)" :disabled="busy" hide-details/><v-btn color="primary" variant="tonal" :disabled="busy||selectedDefault===defaultRoleId" @click="run(saveDefault)"> {{ $label("保存默认角色") }} </v-btn></div>
    <p class="management-description"> {{ $label("默认角色不能为空，自动分配给此后注册或新建的账号；切换默认角色不修改已有账号的角色。") }} </p>
    <v-table class="management-table"><thead><tr><th> {{ $label("角色名称") }} </th><th> {{ $label("访问范围") }} </th><th> {{ $label("操作") }} </th></tr></thead><tbody>
      <tr v-for="role in roles" :key="role.id"><td>{{role.name}}<v-chip v-if="role.default" size="x-small" color="primary" class="ml-2"> {{ $label("注册默认") }} </v-chip><span v-if="role.builtin" class="management-muted"> {{ $label("· 内置") }} </span></td><td>{{role.all_applications?$label("全部应用（含新建应用）"):role.scoped?$label("{p0} 个应用",{p0:(role.applications.length)}):$label("保留原有应用分配")}}</td><td><v-btn variant="text" color="primary" :disabled="busy" @click="edit(role)"> {{ $label("配置权限") }} </v-btn></td></tr>
    </tbody></v-table>
  </v-card>
  <v-dialog v-model="editorOpen" :persistent="busy" max-width="920" scrollable>
    <v-card data-tour="role-editor" class="management-ui management-dialog"><div class="management-dialog-head"><h2> {{ $label("角色权限配置") }} </h2><v-btn icon="mdi-close" variant="text" :disabled="busy" :aria-label="$label(&quot;关闭角色配置&quot;)" @click="editorOpen=false"/></div>
      <v-card-text v-if="editor" class="management-dialog-body">
        <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
        <div class="management-control mb-4"><label> {{ $label("角色名称") }} </label><v-text-field data-tour="role-name" v-model="editor.name" hide-details :disabled="busy"/></div>
        <v-alert v-if="editor.default" type="info" variant="tonal" class="mb-4"> {{ $label("此角色自动分配给新注册用户。未勾选应用时，注册用户没有业务访问权限。") }} </v-alert>
        <v-alert v-if="editor.preset" type="info" variant="tonal" class="mb-4"> {{ $label("这是系统初始化时自带的角色，可以修改名称、权限和访问范围；重新初始化不会覆盖已保存的调整。") }} </v-alert>
        <section class="role-group"><h3> {{ $label("可访问范围") }} </h3>
          <v-switch v-model="editor.all_applications" :label="$label(&quot;全部应用（包含以后新建的应用）&quot;)" color="primary" hide-details :disabled="busy" @update:model-value="editor.scoped=true"/>
          <v-alert v-if="!editor.scoped" type="info" variant="tonal" class="my-3"> {{ $label("当前按原有用户与应用的分配关系授权。启用范围配置后，仅保留这里勾选的应用。") }} <v-btn variant="text" color="primary" @click="editor.scoped=true"> {{ $label("设置应用与表单范围") }} </v-btn></v-alert>
          <template v-if="editor.scoped&&!editor.all_applications">
            <p class="management-description"> {{ $label("勾选层级会包含其所有下级表单；也可单独选择表单。应用已勾选但未选择表单时，仅允许应用入口及所授予的应用级操作。") }} </p>
            <RoleScopeTree data-tour="role-scope" v-model="editor.applications" :applications="applications" :disabled="busy"/>
          </template>
        </section>
        <section v-for="group in groups" :key="group" class="role-group"><h3>{{$label(group)}}</h3><div class="role-options" data-tour="role-permissions"><v-checkbox v-for="permission in catalog.filter(p=>p.group===group)" :key="permission.code" v-model="editor.permissions" :value="permission.code" :label="$label(permission.name)" hide-details density="compact" color="primary" :disabled="busy"/></div></section>
      </v-card-text>
      <v-card-actions class="management-dialog-actions"><v-btn v-if="editor?.id&&!editor?.builtin&&!editor?.default" color="error" variant="text" :disabled="busy" @click="deleteOpen=true"> {{ $label("删除角色") }} </v-btn><v-spacer/><v-btn :disabled="busy" @click="editorOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="busy" data-tour="save-role" @click="run(()=>submit())"> {{ $label("保存权限") }} </v-btn></v-card-actions>
    </v-card>
  </v-dialog>
  <v-dialog v-model="deleteOpen" max-width="440" :persistent="busy"><v-card :title="$label(&quot;确认删除角色&quot;)"><v-card-text> {{ $label("将永久删除“") }} {{editor?.name}} {{ $label("”。仍在使用的角色无法删除。") }} </v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="deleteOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="error" :loading="busy" @click="run(()=>submit('DELETE'))"> {{ $label("确认删除") }} </v-btn></v-card-actions></v-card></v-dialog>
</template>
<style scoped>.default-role-setting{display:flex;align-items:center;gap:16px;margin:20px 0 12px}.default-role-setting .v-select{max-width:360px}@media(max-width:600px){.default-role-setting{align-items:stretch;flex-direction:column}}.role-group{border-top:1px solid var(--line);padding:16px 0}.role-group h3{font-size:14px;margin-bottom:8px}.role-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:4px 16px}.role-options :deep(.v-label){font-size:13px;line-height:1.5;white-space:normal}</style>
