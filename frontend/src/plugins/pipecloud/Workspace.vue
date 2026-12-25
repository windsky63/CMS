<script setup>
import {translateUi as uiCopy} from "../../i18n"
import { computed, ref, watch } from 'vue'
import DesignPanel from '../../components/DesignPanel.vue'
import { requestJson, postJson } from '../../api/http'
const props=defineProps({projectId:{type:Number,required:true},designOnly:Boolean})

const roles=ref([]),forms=ref([]),bindings=ref({}),revision=ref(0),permissions=ref([])
const busy=ref(false),loading=ref(false),error=ref(''),message=ref(''),search=ref(''),editor=ref(null),target=ref(null),mapping=ref({})
const project=computed(()=>props.projectId)
function compatible(field,target){
  const legacy=editor.value?.metadata[field.key]?.legacy_control
  return target.type===field.type || Boolean(legacy && target.control===legacy)
}
const canConfigure=computed(()=>permissions.value.includes('pipecloud.configure')&&permissions.value.includes('form.design')&&permissions.value.includes('project.edit'))
const filtered=computed(()=>roles.value.filter(r=>(r.name+r.id).toLowerCase().includes(search.value.trim().toLowerCase())))
const targetFields=computed(()=>forms.value.find(f=>f.id===target.value)?.fields||[])
const complete=computed(()=>editor.value&&target.value&&editor.value.fields.every(f=>mapping.value[f.key]))
const boundCount=computed(()=>Object.keys(bindings.value).length)
const endpoint=(path='')=>`/pipecloud/${path}?project_id=${project.value}`
async function load(){
  if(!project.value){roles.value=[];forms.value=[];bindings.value={};permissions.value=[];return}
  const id=project.value
  const [data,account]=await Promise.all([requestJson(endpoint()),requestJson(`/accounts/me/?project_id=${id}`)])
  if(id!==project.value)return
  roles.value=data.roles;forms.value=data.forms;bindings.value=data.configuration.values.bindings;revision.value=data.configuration.revision;permissions.value=account.permissions||[]
}
async function run(fn){busy.value=true;error.value='';message.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function create(role){await postJson(endpoint(`${role.id}/create/`),{revision:revision.value});await load()}
async function createAll(){const id=project.value;for(const role of roles.value){if(project.value!==id)throw new Error(uiCopy('当前应用已切换，已停止创建'));if(!bindings.value[role.id])await create(role)}message.value='标准业务表单已创建并绑定。已有表单与数据均保留。'}
function edit(role){editor.value=role;target.value=bindings.value[role.id]?.table_id||null;mapping.value={...(bindings.value[role.id]?.fields||{})}}
watch(target,()=>{if(!editor.value)return;mapping.value=Object.fromEntries(editor.value.fields.map(f=>[f.key,targetFields.value.find(t=>compatible(f,t)&&(t.key===f.key||t.label===f.label))?.key||null]))})
async function save(){await postJson(endpoint(`${editor.value.id}/bind/`),{revision:revision.value,table_id:target.value,fields:mapping.value});editor.value=null;await load();message.value='表单绑定已保存。'}
watch(project,async()=>{editor.value=null;roles.value=[];bindings.value={};permissions.value=[];loading.value=true;error.value='';try{await load()}catch(e){error.value=e.message}finally{loading.value=false}},{immediate:true})
</script>
<template>
  <DesignPanel class="pipecloud-workspace" :title="$label(&quot;业务表单绑定&quot;)" :description="$label(&quot;将 PipeCloud 业务功能与当前应用的表单连接。&quot;)" icon="mdi-link-variant" :loading="loading">
    <template #actions><v-btn v-if="!designOnly" to="/pipecloud" variant="text">{{ $label("返回业务") }}</v-btn><v-btn v-if="!designOnly" to="/home" variant="text">{{ $label("CMS 首页") }}</v-btn><v-btn icon="mdi-refresh" variant="text" :aria-label="$label(&quot;刷新业务表单绑定&quot;)" v-tooltip:bottom="$label('刷新')" :disabled="busy||loading" @click="run(load)"/></template>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert><v-alert v-if="message" type="success" variant="tonal" class="mb-4">{{$label(message)}}</v-alert>
    <template #toolbar><div class="toolbar"><v-text-field v-model="search" :placeholder="$label(&quot;搜索业务表单&quot;)" :aria-label="$label(&quot;搜索业务表单&quot;)" prepend-inner-icon="mdi-magnify" hide-details variant="outlined" density="compact"/><span class="summary">{{ $label("已绑定") }} {{boundCount}} / {{roles.length}}</span><v-btn v-if="canConfigure" color="primary" :loading="busy" :disabled="loading||boundCount===roles.length" @click="run(createAll)">{{ $label("创建全部标准表单") }}</v-btn></div></template>
    <p v-if="!project" class="intro">{{ $label("请先选择业务应用。") }}</p>
    <div class="role-grid">
      <v-card v-for="role in filtered" :key="role.id" class="role-card" elevation="0">
        <div class="role-heading"><v-icon icon="mdi-table-outline" color="primary"/><v-chip size="small" :color="bindings[role.id]?'success':'default'">{{bindings[role.id]?$label('已绑定'):$label('待配置')}}</v-chip></div>
        <h2>{{role.name}}</h2><p class="role-id">{{role.id}}</p><p>{{role.fields.length}} {{ $label("个业务字段 ·") }} {{Object.keys(role.relations).length}} {{ $label("项业务关联") }}</p>
        <v-chip v-if="bindings[role.id]&&!forms.some(f=>f.id===bindings[role.id].table_id)" size="small" color="warning" variant="tonal">{{ $label("旧绑定不可用，请调整为当前项目表单") }}</v-chip>
        <p class="bound-name">{{forms.find(f=>f.id===bindings[role.id]?.table_id)?.name||(bindings[role.id]?$label('表单不属于当前项目或不可用'):$label('选择现有表单，或创建标准表单'))}}</p>
        <div class="role-actions">
          <v-btn v-if="bindings[role.id]" :disabled="!forms.some(f=>f.id===bindings[role.id].table_id)" :to="`/apps/${project}?form=${bindings[role.id].table_id}`" color="primary" variant="tonal" size="small">{{ $label("打开表单") }}</v-btn>
          <v-btn v-else-if="canConfigure" color="primary" variant="tonal" size="small" :disabled="busy" @click="run(()=>create(role))">{{ $label("创建标准表单") }}</v-btn>
          <v-btn v-if="canConfigure" variant="text" size="small" :disabled="busy" @click="edit(role)">{{ $label("配置绑定") }}</v-btn>
        </div>
      </v-card>
    </div>
    <v-dialog :model-value="!!editor" max-width="800" scrollable :persistent="busy" @update:model-value="value=>{if(!value)editor=null}"><v-card v-if="editor" :title="$label(&quot;{p0} · 表单绑定&quot;,{p0:(editor.name)})"><v-card-text><v-alert type="info" variant="tonal" class="mb-4">{{ $label("字段按业务含义一一映射，类型必须一致。已有数据的绑定不能直接切换；记录标识须映射到必填唯一键。") }}</v-alert><v-alert v-if="error" type="error" class="mb-4">{{$label(error)}}</v-alert><v-select v-model="target" :items="forms" item-title="name" item-value="id" :label="$label(&quot;CMS 表单&quot;)" variant="outlined" :disabled="busy"/><div v-for="field in editor.fields" :key="field.key" class="mapping-row"><div><strong>{{field.label}}</strong><small>{{field.key}} · {{field.type}}</small></div><v-select v-model="mapping[field.key]" :items="targetFields.filter(f=>compatible(field,f))" item-title="label" item-value="key" :placeholder="$label(&quot;选择对应字段&quot;)" density="compact" hide-details variant="outlined" :disabled="busy||!target"/></div></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="editor=null">{{ $label("取消") }}</v-btn><v-btn color="primary" :loading="busy" :disabled="!complete" @click="run(save)">{{ $label("保存绑定") }}</v-btn></v-card-actions></v-card></v-dialog>
  </DesignPanel>
</template>
<style scoped>
.pipecloud-workspace{width:100%;margin:0}.toolbar{display:flex;gap:16px;align-items:center;flex-wrap:wrap}.toolbar>.v-input{min-width:220px;flex:1}.intro{font-size:14px;line-height:1.8;opacity:.7;margin:20px 0}.summary{font-size:12px;color:var(--muted);white-space:nowrap}.role-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}.role-card{padding:18px;border:1px solid var(--line);border-radius:8px}.role-heading{display:flex;justify-content:space-between;align-items:center}.role-card h2{font-size:14px;margin:14px 0 5px}.role-card p{font-size:12px;opacity:.65;margin-top:8px}.role-card .role-id{font-size:11px;overflow-wrap:anywhere}.bound-name{min-height:32px}.role-actions{display:flex;gap:8px;margin-top:14px}.mapping-row{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:center;margin:14px 0}.mapping-row small{display:block;opacity:.6;margin-top:4px}@media(max-width:600px){.role-grid{grid-template-columns:1fr}.mapping-row{grid-template-columns:1fr}.toolbar>.v-btn{width:100%}}
</style>
