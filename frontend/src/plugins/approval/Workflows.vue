<script setup>
import { useConfirmation } from '../../platform/confirmation'
const confirmUnsaved = useConfirmation()
import {language as uiLocale} from '../../i18n'
import CompositeNodeEditor from './CompositeNodeEditor.vue'
import FlowCanvas from './FlowCanvas.vue'
import AssigneePicker from './AssigneePicker.vue'
import NodeRules from './NodeRules.vue'
import { computed, inject, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, onBeforeRouteLeave } from 'vue-router'
import { VDialog } from 'vuetify/components'
import { requestJson, postJson } from '../../api/http'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
const { apps } = inject('erpApps')
const route = useRoute()
watch(() => route.query.project_id, id => { if (id && /^\d+$/.test(String(id))) setSelectedProjectId(Number(id)) }, { immediate: true })
const props = defineProps({ designOnly: Boolean, tableId: Number })
const editorSnapshot = ref('')
const box = ref('todo'), rows = ref([]), counts = ref({}), definitions = ref([]), members = ref([]), tables = ref([]), permissions = ref([])
const departments = ref([])
const error = ref(''), busy = ref(false), detail = ref(null), comment = ref(''), editor = ref(null), startOpen = ref(false)
const selectedTask=ref(null),target=ref(null),supplement=ref('')
const taskNode=computed(()=>detail.value?.nodes?.[detail.value?.tasks?.find(t=>t.id===selectedTask.value)?.position])
const substitutes=computed(()=>members.value.filter(m=>taskNode.value?.substitutes?.includes(m.id)))
watch([selectedTask,()=>detail.value?.revision],()=>{target.value=null;supplement.value=''})
watch(()=>detail.value?.pending_tasks, tasks=>{selectedTask.value=tasks?.[0]?.id||null})
const chosenTable = ref(null), records = ref([]), chosenRow = ref(null), recordPage = ref(1), totalPages = ref(1), title = ref('')
const canDesign = computed(() => permissions.value.includes('workflow.design'))
const canStart = computed(() => permissions.value.includes('workflow.start'))
const inboxes = computed(() => [
  { value: 'todo', label: '我的待办', icon: 'mdi-clipboard-check-outline', count: counts.value.todo || 0 },
  { value: 'read', label: '我的待阅', icon: 'mdi-email-open-outline', count: counts.value.read || 0 },
  { value: 'started', label: '我发起的', icon: 'mdi-send-outline', count: counts.value.started || 0 },
  { value: 'done', label: '我已处理', icon: 'mdi-check-circle-outline' },
  ...(permissions.value.includes('workflow.manage') ? [{ value: 'all', label: '全部流程', icon: 'mdi-inbox-outline' }] : []),
])
const labels = { transfer:'转交',transferred:'已转交', running:'审批中', approved:'已通过', rejected:'已驳回', withdrawn:'已撤回', pending:'待处理', cancelled:'已取消', read:'已阅', start:'发起', approve:'同意', reject:'驳回', withdraw:'撤回' }
const url = path => `/workflows/${path}?project_id=${selectedProjectId.value}`
let generation = 0, detailGeneration = 0, recordsGeneration = 0
onBeforeUnmount(() => { generation++; detailGeneration++; recordsGeneration++ })
async function load() {
  const id = selectedProjectId.value, version = ++generation
  error.value = ''
  if (!id) return
  try {
    const [list, config] = await Promise.all([requestJson(url(`instances/`) + `&box=${box.value}`), requestJson(url('definitions/'))])
    if (version !== generation) return
    rows.value = list.instances; counts.value = list.counts; definitions.value = props.tableId ? config.definitions.filter(d => d.table_id === props.tableId) : config.definitions; members.value = config.members; permissions.value = config.permissions
    departments.value = config.departments || []
    const catalog = await requestJson(`/business-tables/?project_id=${id}`)
    if (version === generation) { tables.value = catalog.tables; if (props.designOnly) edit(definitions.value[0] || null) }
  } catch (e) { if (version === generation) error.value = e.message }
}
watch([selectedProjectId, box], () => {
  detailGeneration++; recordsGeneration++
  rows.value=[]; counts.value={}; definitions.value=[]; members.value=[]; tables.value=[]; permissions.value=[]; departments.value=[]
  detail.value=null; editor.value=null; startOpen.value=false; records.value=[]; chosenRow.value=null; totalPages.value=1
  load()
}, { immediate:true })
async function open(id) {
  const version=++detailGeneration, context=generation
  error.value=''
  try {
    const result=await requestJson(url(`instances/${id}/`))
    if(version===detailGeneration && context===generation){detail.value=result.instance;comment.value=''}
  } catch(e){if(version===detailGeneration && context===generation)error.value=e.message}
}
async function perform(action) {
  if (busy.value || !detail.value) return
  const context=generation, projectId=selectedProjectId.value, version=detailGeneration
  busy.value=true; error.value=''
  try {
    const result=await postJson(url(`instances/${detail.value.id}/`), {action,target:target.value,supplement:supplement.value,row_revision:detail.value.row_revision,schema_revision:detail.value.schema_revision, revision:detail.value.revision, comment:comment.value,...selectedTask.value?{task_id:selectedTask.value}:{}})
    if(context!==generation || projectId!==selectedProjectId.value || version!==detailGeneration || !detail.value)return
    detail.value=result.instance; comment.value=''; await load()
  }
  catch(e){if(context===generation && projectId===selectedProjectId.value)error.value=e.message} finally{busy.value=false}
}
function edit(definition) { editor.value = definition ? JSON.parse(JSON.stringify(definition)) : {name:'',table_id:props.tableId||null,nodes:[{name:'主管审批',kind:'approval',mode:'all',users:[]}],enabled:true} ; editorSnapshot.value = JSON.stringify(editor.value) }
async function publish() {
  if(busy.value || !editor.value)return
  const projectId=selectedProjectId.value, draft=editor.value
  busy.value=true;error.value=''
  try { await postJson(url('definitions/'),draft); if(projectId===selectedProjectId.value && editor.value===draft){editor.value=null;await load()} } catch(e){if(projectId===selectedProjectId.value)error.value=e.message}finally{busy.value=false}
}
async function loadRecords(page=1) {
  const version=++recordsGeneration, context=generation, tableId=chosenTable.value
  chosenRow.value=null;records.value=[];recordPage.value=page;totalPages.value=1;error.value=''
  if(!tableId)return
  try{
    const data=await requestJson(`/business-tables/${tableId}/rows/?project_id=${selectedProjectId.value}&page=${page}`)
    if(version!==recordsGeneration || context!==generation || tableId!==chosenTable.value)return
    records.value=data.rows.map(r=>({...r,label:`#${r.id} · ${Object.values(r.values).slice(0,3).join(' / ')}`}));totalPages.value=data.totalPages
  }catch(e){if(version===recordsGeneration && context===generation)error.value=e.message}
}
async function start() {
  if(busy.value)return
  const context=generation, projectId=selectedProjectId.value
  const row=records.value.find(r=>r.id===chosenRow.value)
  if(!row)return
  busy.value=true;error.value=''
  try{
    const result=await postJson(url('instances/'),{row_id:row.id,row_revision:row.revision,title:title.value})
    if(context!==generation || projectId!==selectedProjectId.value)return
    startOpen.value=false;box.value='started'
    await nextTick()
    if(projectId!==selectedProjectId.value)return
    const refresh=load(), version=generation
    await refresh
    if(version===generation && projectId===selectedProjectId.value)detail.value=result.instance
  }catch(e){if(context===generation && projectId===selectedProjectId.value)error.value=e.message}finally{busy.value=false}
}
function newStart(){recordsGeneration++;chosenTable.value=null;chosenRow.value=null;records.value=[];totalPages.value=1;recordPage.value=1;title.value='';startOpen.value=true}
watch(() => route.query.instance, id => { if(id && selectedProjectId.value) open(id) }, {immediate:true})
const nameOf = id => members.value.find(m=>m.id===id)?.username || `用户 #${id}`
async function discard() { return !editor.value || JSON.stringify(editor.value) === editorSnapshot.value || await confirmUnsaved() }
defineExpose({ discard })
async function resetEditor(){ if(!await discard())return; if(props.designOnly) edit(definitions.value[0] || null); else editor.value=null }
onBeforeRouteLeave(() => props.designOnly ? true : discard())
</script>
<template>
 <div class="workflow-center" :class="{'is-designer':designOnly}">
  <header v-if="!designOnly" class="workflow-heading"><v-btn icon="mdi-arrow-left" variant="text" to="/home" :aria-label="$label('返回首页')"/><h1>{{ $label('流程中心') }}</h1></header>
  <section v-if="!designOnly" class="workflow-body">
   <div class="workflow-workspace">
    <nav class="workflow-categories" :aria-label="$label('流程中心')">
     <button v-for="inbox in inboxes" :key="inbox.value" type="button" :class="{active:box===inbox.value}" :aria-current="box===inbox.value?'page':undefined" :data-tour="inbox.value==='started'?'my-approvals':undefined" @click="box=inbox.value"><v-icon :icon="inbox.icon" size="20"/><span>{{ $label(inbox.label) }}</span><span v-if="inbox.count!==undefined" class="workflow-count">{{ inbox.count }}</span></button>
    </nav>
    <main class="workflow-main">
     <div class="workflow-toolbar">
      <v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" :label="$label('当前应用')" hide-details density="compact" @update:model-value="setSelectedProjectId"/>
      <v-btn :loading="busy" variant="text" @click="load">{{ $label('刷新') }}</v-btn>
      <v-btn v-if="canStart" color="primary" prepend-icon="mdi-plus" data-tour="start-approval" @click="newStart">{{ $label('发起审批') }}</v-btn>
     </div>
     <div v-if="selectedProjectId" class="workflow-summary">{{ $label('显示最近 100 条流程') }}</div>
     <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{ $label(error) }}</v-alert>
     <v-alert v-if="!selectedProjectId" type="info" variant="tonal">{{ $label('请先选择应用') }}</v-alert>
     <template v-else>
      <div v-if="rows.length" class="workflow-cards">
       <v-card v-for="row in rows" :key="row.id" class="workflow-card" :class="{'is-pending':box==='todo'||box==='read'}" elevation="0">
        <div class="workflow-icon"><v-icon :icon="inboxes.find(inbox=>inbox.value===box)?.icon||'mdi-clipboard-check-outline'" size="23"/></div>
        <div class="workflow-content">
         <div class="workflow-title"><h3>{{ row.title }}</h3><v-chip size="x-small" :color="row.status==='running'?'primary':row.status==='approved'?'success':'default'" variant="tonal">{{ $label(labels[row.status]) }}</v-chip></div>
         <div class="workflow-meta"><span>{{ $label('发起人') }} · {{ row.starter }}</span><span>{{ $label('当前节点') }} · {{ row.node||'—' }}</span><time :datetime="row.created_at">{{ $label('发起时间') }} · {{ new Date(row.created_at).toLocaleString(uiLocale) }}</time></div>
        </div>
        <div class="workflow-actions"><v-btn variant="tonal" color="primary" size="small" @click="open(row.id)">{{ $label('查看') }}</v-btn></div>
       </v-card>
      </div>
      <div v-else-if="!error" class="workflow-empty"><v-icon icon="mdi-clipboard-check-outline" size="48"/><p>{{ $label('暂无流程') }}</p></div>
     </template>
    </main>
   </div>
  </section>
  <template v-else><v-alert v-if="error" type="error" variant="tonal" class="my-4">{{ $label(error) }}</v-alert><v-alert v-if="!selectedProjectId" type="info">{{ $label('请先选择应用') }}</v-alert></template>
  <component :is="designOnly ? 'div' : VDialog" :model-value="!!editor" max-width="1400" :persistent="busy" @update:model-value="!$event&&resetEditor()"><v-card v-if="editor" :title="$label(&quot;流程设计&quot;)" elevation="0" class="flow-design-card"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{$label(error)}}</v-alert><div class="flow-definition-settings"><v-text-field id="workflow-name" data-tour="approval-name" v-model="editor.name" :label="$label(&quot;流程名称&quot;)" maxlength="120" hide-details/><v-select v-model="editor.table_id" :items="tables" item-title="name" item-value="id" :label="$label(&quot;关联业务表&quot;)" hide-details :disabled="!!editor.id || !!tableId"/><v-switch v-model="editor.enabled" :label="$label(&quot;启用流程&quot;)" color="primary" density="compact" hide-details class="flow-enabled"/></div><FlowCanvas :nodes="editor.nodes" v-slot="{selected: selectedNode}"><div v-for="(node,index) in editor.nodes" v-show="index===selectedNode" :key="index" class="flow-node"><div class="d-flex ga-2"><v-text-field v-model="node.name" :label="$label(&quot;节点 {p0}&quot;,{p0:(index+1)})"/></div><CompositeNodeEditor v-if="['subprocess','join'].includes(node.kind)" :node="node" :members="members" :departments="departments" :fields="tables.find(table=>table.id===editor.table_id)?.fields || []"/><template v-else><v-select v-model="node.kind" :items="[{title:$label('审批'),value:'approval'},{title:$label('抄送'),value:'cc'}]" :label="$label(&quot;节点类型&quot;)"/><AssigneePicker :node="node" :members="members" :departments="departments"/><NodeRules :node="node" :fields="tables.find(table=>table.id===editor.table_id)?.fields || []"/><v-select v-if="node.kind==='approval'" v-model="node.mode" :items="[{title:$label('会签：所有人同意'),value:'all'},{title:$label('或签：任意一人同意'),value:'any'}]" :label="$label(&quot;通过规则&quot;)"/></template></div></FlowCanvas></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="resetEditor">{{ $label("取消") }}</v-btn><v-btn color="primary" :loading="busy" :disabled="!canDesign" data-tour="publish-approval" @click="publish">{{ $label("发布流程") }}</v-btn></v-card-actions></v-card></component>
  <v-dialog v-model="startOpen" max-width="600" :persistent="busy"><v-card :title="$label(&quot;发起审批&quot;)"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{$label(error)}}</v-alert><v-select data-tour="approval-definition" v-model="chosenTable" :items="definitions.filter(d=>d.enabled).map(d=>({title:d.name,value:d.table_id}))" :label="$label(&quot;选择审批流程&quot;)" @update:model-value="loadRecords()"/><v-select data-tour="approval-record" v-model="chosenRow" :items="records" item-title="label" item-value="id" :label="$label(&quot;选择业务记录&quot;)"/><v-pagination v-if="chosenTable&&totalPages>1" :model-value="recordPage" :length="totalPages" @update:model-value="loadRecords"/><v-text-field v-model="title" :label="$label(&quot;审批标题（可选）&quot;)" maxlength="200"/><p class="text-caption">{{ $label("提交后保存数据快照。驳回或撤回的记录可重新发起，审批中或已通过的记录不可重复发起。") }}</p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="startOpen=false">{{ $label("取消") }}</v-btn><v-btn color="primary" :disabled="!chosenRow" :loading="busy" data-tour="submit-approval" @click="start">{{ $label("提交审批") }}</v-btn></v-card-actions></v-card></v-dialog>
  <v-dialog :model-value="!!detail" max-width="850" :persistent="busy" @update:model-value="!$event&&(detail=null)"><v-card v-if="detail" :title="detail.title"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{$label(error)}}</v-alert><div class="d-flex ga-3 mb-5"><v-chip color="primary">{{$label(labels[detail.status])}}</v-chip><span>{{detail.starter}} {{ $label("发起 · 流程版本") }} {{detail.definition_version}}</span></div><h3>{{ $label("提交的业务数据 ·") }} {{detail.snapshot.table}}</h3><v-table class="my-3"><tbody><tr v-for="field in detail.snapshot.fields" :key="field.key"><th>{{field.label}}</th><td>{{detail.snapshot.values[field.key]??'—'}}</td></tr></tbody></v-table><h3>{{ $label("流程进度") }}</h3><div v-for="(node,index) in detail.nodes" :key="index" class="flow-node"><strong>{{index+1}}. {{node.name}}</strong><p>{{node.kind==='cc'?$label('抄送'):node.mode==='all'?$label('会签'):$label('或签')}} · {{node.users.map(nameOf).join('、')}}</p><v-chip v-for="task in detail.tasks.filter(t=>t.position===index)" :key="task.id" size="small" class="ma-1">{{task.user__username}} · {{$label(labels[task.status]||task.status)}}</v-chip></div><h3 class="my-3">{{ $label("流转记录") }}</h3><div v-for="(event,index) in detail.events" :key="index" class="mb-3"><strong>{{event.actor__username}} · {{$label(labels[event.action]||event.action)}}</strong> {{event.node_name}}<small class="d-block">{{new Date(event.created_at).toLocaleString(uiLocale)}}</small><p>{{event.comment}}</p></div><v-select v-if="detail.canApprove && detail.pending_tasks?.length>1" v-model="selectedTask" :items="detail.pending_tasks" item-title="name" item-value="id" :label="$label(&quot;待处理节点&quot;)"/><v-select v-if="substitutes.length" v-model="target" :items="substitutes" item-value="id" item-title="username" :label="$label('转交给')"/><v-textarea v-if="taskNode?.supplement" v-model="supplement" :label="detail.snapshot.fields.find(f=>f.key===taskNode.supplement)?.label" rows="2"/><v-textarea v-if="detail.canApprove||detail.canWithdraw"   v-model="comment" :label="$label(&quot;处理意见（驳回必填）&quot;)" maxlength="2000" rows="2"/></v-card-text><v-card-actions class="flex-wrap"><v-btn data-tour="close-approval-detail" :disabled="busy" @click="detail=null">{{ $label("关闭") }}</v-btn><v-spacer/><v-btn v-if="detail.canRead" :loading="busy" @click="perform('read')">{{ $label("标记已阅") }}</v-btn><v-btn v-if="detail.canWithdraw" :loading="busy" @click="perform('withdraw')">{{ $label("撤回") }}</v-btn><v-btn v-if="substitutes.length" :disabled="busy||!target||!comment.trim()" @click="perform('transfer')">{{$label('转交')}}</v-btn><v-btn v-if="detail.canApprove" color="error"  :disabled="busy||!comment.trim()" @click="perform('reject')">{{ $label("驳回") }}</v-btn><v-btn v-if="detail.canApprove" color="primary" :loading="busy" @click="perform('approve')">{{ $label("同意") }}</v-btn></v-card-actions></v-card></v-dialog>
 </div>
</template>
<style scoped>
.workflow-center{max-width:1440px;margin:0 auto}.workflow-heading{display:flex;align-items:center;gap:12px;margin-bottom:24px}.workflow-heading h1{font-size:22px;font-weight:600}.workflow-body{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:28px;min-height:65vh}.workflow-workspace{display:flex;gap:28px}.workflow-categories{width:190px;flex:none;display:flex;flex-direction:column;gap:6px;border-right:1px solid var(--line);padding-right:20px}.workflow-categories button{display:flex;align-items:center;gap:12px;text-align:left;padding:13px 16px;border-radius:8px;color:var(--muted)}.workflow-categories button.active{background:rgba(var(--v-theme-primary),.09);color:rgb(var(--v-theme-primary));font-weight:600}.workflow-categories button:focus-visible{outline:2px solid rgb(var(--v-theme-primary));outline-offset:2px}.workflow-count{margin-left:auto;font-size:12px;font-variant-numeric:tabular-nums}.workflow-main{min-width:0;flex:1}.workflow-toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:12px}.workflow-toolbar>.v-input{flex:1 1 160px;min-width:130px;max-width:260px}.workflow-summary{display:flex;align-items:center;min-height:28px;margin-bottom:12px;font-size:12px;color:var(--muted)}.workflow-cards{display:grid;gap:12px}.workflow-card{display:flex;align-items:flex-start;gap:14px;padding:18px;border:1px solid var(--line);border-radius:9px;background:var(--panel)}.workflow-card.is-pending{border-left:3px solid rgb(var(--v-theme-primary));background:color-mix(in srgb,var(--panel) 97%,rgb(var(--v-theme-primary)))}.workflow-icon{display:grid;place-items:center;width:40px;height:40px;flex:none;border-radius:9px;color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.07)}.workflow-content{min-width:0;flex:1}.workflow-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.workflow-title h3{font-size:14px;font-weight:600;margin:0;overflow-wrap:anywhere}.workflow-meta{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:10px}.workflow-meta span,.workflow-meta time{overflow-wrap:anywhere}.workflow-actions{display:flex;flex:none}.workflow-empty{display:grid;justify-items:center;gap:14px;padding:48px 16px;color:var(--muted)}.workflow-empty p{margin:0;font-size:13px}
.flow-node{border:1px solid var(--line);border-left:3px solid var(--primary);border-radius:8px;padding:16px;margin:16px 0;background:var(--panel-soft)}.flow-marker{text-align:center;padding:16px;color:var(--muted)}h3{font-size:16px}
@media(max-width:700px){.workflow-body{padding:16px}.workflow-heading{margin-bottom:16px}.workflow-workspace{flex-direction:column;gap:18px}.workflow-categories{width:100%;flex-direction:row;overflow:auto;border-right:0;border-bottom:1px solid var(--line);padding:0 0 12px}.workflow-categories button{white-space:nowrap;flex:none}}
@media(max-width:600px){.workflow-toolbar>.v-input{max-width:none;flex-basis:100%}.workflow-card{padding:14px;gap:10px;flex-wrap:wrap}.workflow-actions{width:100%;justify-content:flex-end}.workflow-icon{width:32px;height:32px}}
</style>

<style scoped>.workflow-center.is-designer{max-width:none;width:100%;margin:0}.is-designer :deep(.flow-designer){width:100%}</style>

<style scoped>
.workflow-center.is-designer{height:100%;min-height:0}
.is-designer>div{height:100%;min-height:0}
.is-designer .flow-design-card{height:100%;display:flex;flex-direction:column;min-height:0}
.is-designer .flow-design-card>.v-card-text{display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden}
.flow-definition-settings{display:grid;grid-template-columns:1fr 1fr auto;gap:16px;flex-shrink:0;align-items:center}
.is-designer :deep(.flow-designer){flex:1;min-height:0;height:auto}
.flow-design-card :deep(.flow-properties .flow-node){margin:12px 0;padding:12px}
@media(max-width:800px){.flow-definition-settings{grid-template-columns:1fr 1fr}.flow-definition-settings .v-switch{grid-column:1/-1}}
</style>

<style scoped>.flow-definition-settings{margin-bottom:16px}</style>
