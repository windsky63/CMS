<script setup>
import CompositeNodeEditor from './CompositeNodeEditor.vue'
import FlowCanvas from './FlowCanvas.vue'
import AssigneePicker from './AssigneePicker.vue'
import NodeRules from './NodeRules.vue'
import { computed, inject, ref, watch } from 'vue'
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
const selectedTask=ref(null)
watch(()=>detail.value?.pending_tasks, tasks=>{selectedTask.value=tasks?.[0]?.id||null})
const chosenTable = ref(null), records = ref([]), chosenRow = ref(null), recordPage = ref(1), totalPages = ref(1), title = ref('')
const canDesign = computed(() => permissions.value.includes('workflow.design'))
const canStart = computed(() => permissions.value.includes('workflow.start'))
const labels = { running:'审批中', approved:'已通过', rejected:'已驳回', withdrawn:'已撤回', pending:'待处理', cancelled:'已取消', read:'已阅', start:'发起', approve:'同意', reject:'驳回', withdraw:'撤回' }
const url = path => `/workflows/${path}?project_id=${selectedProjectId.value}`
let generation = 0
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
watch([selectedProjectId, box], () => { detail.value = null; editor.value = null; startOpen.value = false; load() }, { immediate:true })
async function open(id) { error.value=''; try { detail.value=(await requestJson(url(`instances/${id}/`))).instance; comment.value='' } catch(e){error.value=e.message} }
async function perform(action) {
  if (busy.value) return
  busy.value=true; error.value=''
  try { detail.value=(await postJson(url(`instances/${detail.value.id}/`), {action, revision:detail.value.revision, comment:comment.value,...selectedTask.value?{task_id:selectedTask.value}:{}})).instance; comment.value=''; await load() }
  catch(e){error.value=e.message} finally{busy.value=false}
}
function edit(definition) { editor.value = definition ? JSON.parse(JSON.stringify(definition)) : {name:'',table_id:props.tableId||null,nodes:[{name:'主管审批',kind:'approval',mode:'all',users:[]}],enabled:true} ; editorSnapshot.value = JSON.stringify(editor.value) }
async function publish() {
  busy.value=true;error.value=''
  try { await postJson(url('definitions/'),editor.value); editor.value=null;await load() } catch(e){error.value=e.message}finally{busy.value=false}
}
async function loadRecords(page=1) {
  chosenRow.value=null;records.value=[];recordPage.value=page;error.value=''
  if(!chosenTable.value)return
  try{const data=await requestJson(`/business-tables/${chosenTable.value}/rows/?project_id=${selectedProjectId.value}&page=${page}`);records.value=data.rows.map(r=>({...r,label:`#${r.id} · ${Object.values(r.values).slice(0,3).join(' / ')}`}));totalPages.value=data.totalPages}catch(e){error.value=e.message}
}
async function start() {
  busy.value=true;error.value=''
  try{const row=records.value.find(r=>r.id===chosenRow.value);detail.value=(await postJson(url('instances/'),{row_id:row.id,row_revision:row.revision,title:title.value})).instance;startOpen.value=false;box.value='started';await load()}catch(e){error.value=e.message}finally{busy.value=false}
}
function newStart(){chosenTable.value=null;chosenRow.value=null;records.value=[];title.value='';startOpen.value=true}
watch(() => route.query.instance, id => { if(id && selectedProjectId.value) open(id) }, {immediate:true})
const nameOf = id => members.value.find(m=>m.id===id)?.username || `用户 #${id}`
function discard() { return !editor.value || JSON.stringify(editor.value) === editorSnapshot.value || window.confirm('\u6d41\u7a0b\u8bbe\u8ba1\u5c1a\u672a\u4fdd\u5b58\uff0c\u786e\u8ba4\u653e\u5f03\u5417\uff1f') }
defineExpose({ discard })
function resetEditor(){ if(props.designOnly) edit(definitions.value[0] || null); else editor.value=null }
onBeforeRouteLeave(() => props.designOnly ? true : discard())
</script>
<template>
 <div class="workflow-center" :class="{'is-designer':designOnly}">
  <div v-if="!designOnly" class="workflow-heading"><div><h1>流程中心</h1><p>让每一笔业务的审批进度清晰可见</p></div><v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" label="当前应用" hide-details variant="outlined" @update:model-value="setSelectedProjectId"/><v-btn :loading="busy" variant="text" @click="load">刷新</v-btn><v-btn v-if="canStart" color="primary" prepend-icon="mdi-plus" @click="newStart">发起审批</v-btn></div>
  <v-alert v-if="error" type="error" variant="tonal" class="my-4">{{error}}</v-alert>
  <v-alert v-if="!selectedProjectId" type="info">请先选择应用</v-alert>
  <template v-else>
   <v-tabs v-if="!designOnly" v-model="box" color="primary"><v-tab value="todo">我的待办 {{counts.todo||0}}</v-tab><v-tab value="read">我的待阅 {{counts.read||0}}</v-tab><v-tab value="started">我发起的 {{counts.started||0}}</v-tab><v-tab value="done">我已处理</v-tab><v-tab v-if="permissions.includes('workflow.manage')" value="all">全部流程</v-tab></v-tabs>
   <v-card v-if="!designOnly" class="mt-4" elevation="0"><v-table><thead><tr><th>流程标题</th><th>发起人</th><th>当前节点</th><th>状态</th><th>发起时间</th><th></th></tr></thead><tbody><tr v-for="row in rows" :key="row.id"><td>{{row.title}}</td><td>{{row.starter}}</td><td>{{row.node||'—'}}</td><td><v-chip size="small" :color="row.status==='running'?'primary':row.status==='approved'?'success':'default'">{{labels[row.status]}}</v-chip></td><td>{{new Date(row.created_at).toLocaleString()}}</td><td><v-btn variant="text" color="primary" @click="open(row.id)">查看</v-btn></td></tr><tr v-if="!rows.length"><td colspan="6" class="text-center pa-8">暂无流程</td></tr></tbody></v-table><p class="text-caption pa-3">显示最近 100 条流程</p></v-card>
   <v-card v-if="!designOnly" class="mt-6" elevation="0" title="应用审批流程"><v-card-text><p class="mb-4">每张业务表可发布一个流程。新版本仅用于之后发起的审批。</p><v-list><v-list-item v-for="d in definitions" :key="d.id" :title="d.name" :subtitle="`${tables.find(t=>t.id===d.table_id)?.name||''} · 版本 ${d.version} · ${d.enabled?'已启用':'已停用'}`"><template #append><v-btn v-if="canDesign" variant="text" @click="edit(d)">配置流程</v-btn></template></v-list-item></v-list><v-btn v-if="canDesign && !definitions.length" variant="outlined" prepend-icon="mdi-source-branch" @click="edit(null)">创建流程</v-btn></v-card-text></v-card>
  </template>
  <component :is="designOnly ? 'div' : VDialog" :model-value="!!editor" max-width="1400" :persistent="busy" @update:model-value="!$event&&(editor=null)"><v-card v-if="editor" title="流程设计" elevation="0" class="flow-design-card"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert><div class="flow-definition-settings"><v-text-field id="workflow-name" v-model="editor.name" label="流程名称" maxlength="120" hide-details/><v-select v-model="editor.table_id" :items="tables" item-title="name" item-value="id" label="关联业务表" hide-details :disabled="!!editor.id || !!tableId"/><v-switch v-model="editor.enabled" label="启用流程" color="primary" density="compact" hide-details class="flow-enabled"/></div><FlowCanvas :nodes="editor.nodes" v-slot="{selected: selectedNode}"><div v-for="(node,index) in editor.nodes" v-show="index===selectedNode" :key="index" class="flow-node"><div class="d-flex ga-2"><v-text-field v-model="node.name" :label="`节点 ${index+1}`"/></div><CompositeNodeEditor v-if="['subprocess','join'].includes(node.kind)" :node="node" :members="members" :departments="departments" :fields="tables.find(table=>table.id===editor.table_id)?.fields || []"/><template v-else><v-select v-model="node.kind" :items="[{title:'审批',value:'approval'},{title:'抄送',value:'cc'}]" label="节点类型"/><AssigneePicker :node="node" :members="members" :departments="departments"/><NodeRules :node="node" :fields="tables.find(table=>table.id===editor.table_id)?.fields || []"/><v-select v-if="node.kind==='approval'" v-model="node.mode" :items="[{title:'会签：所有人同意',value:'all'},{title:'或签：任意一人同意',value:'any'}]" label="通过规则"/></template></div></FlowCanvas></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="resetEditor">取消</v-btn><v-btn color="primary" :loading="busy" :disabled="!canDesign" @click="publish">发布流程</v-btn></v-card-actions></v-card></component>
  <v-dialog v-model="startOpen" max-width="600" :persistent="busy"><v-card title="发起审批"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert><v-select v-model="chosenTable" :items="definitions.filter(d=>d.enabled).map(d=>({title:d.name,value:d.table_id}))" label="选择审批流程" @update:model-value="loadRecords()"/><v-select v-model="chosenRow" :items="records" item-title="label" item-value="id" label="选择业务记录"/><v-pagination v-if="chosenTable&&totalPages>1" :model-value="recordPage" :length="totalPages" @update:model-value="loadRecords"/><v-text-field v-model="title" label="审批标题（可选）" maxlength="200"/><p class="text-caption">提交后保存数据快照。驳回或撤回的记录可重新发起，审批中或已通过的记录不可重复发起。</p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="startOpen=false">取消</v-btn><v-btn color="primary" :disabled="!chosenRow" :loading="busy" @click="start">提交审批</v-btn></v-card-actions></v-card></v-dialog>
  <v-dialog :model-value="!!detail" max-width="850" :persistent="busy" @update:model-value="!$event&&(detail=null)"><v-card v-if="detail" :title="detail.title"><v-card-text><v-alert v-if="error" type="error" class="mb-4">{{error}}</v-alert><div class="d-flex ga-3 mb-5"><v-chip color="primary">{{labels[detail.status]}}</v-chip><span>{{detail.starter}} 发起 · 流程版本 {{detail.definition_version}}</span></div><h3>提交的业务数据 · {{detail.snapshot.table}}</h3><v-table class="my-3"><tbody><tr v-for="field in detail.snapshot.fields" :key="field.key"><th>{{field.label}}</th><td>{{detail.snapshot.values[field.key]??'—'}}</td></tr></tbody></v-table><h3>流程进度</h3><div v-for="(node,index) in detail.nodes" :key="index" class="flow-node"><strong>{{index+1}}. {{node.name}}</strong><p>{{node.kind==='cc'?'抄送':node.mode==='all'?'会签':'或签'}} · {{node.users.map(nameOf).join('、')}}</p><v-chip v-for="task in detail.tasks.filter(t=>t.position===index)" :key="task.id" size="small" class="ma-1">{{task.user__username}} · {{labels[task.status]||task.status}}</v-chip></div><h3 class="my-3">流转记录</h3><div v-for="(event,index) in detail.events" :key="index" class="mb-3"><strong>{{event.actor__username}} · {{labels[event.action]||event.action}}</strong> {{event.node_name}}<small class="d-block">{{new Date(event.created_at).toLocaleString()}}</small><p>{{event.comment}}</p></div><v-select v-if="detail.canApprove && detail.pending_tasks?.length>1" v-model="selectedTask" :items="detail.pending_tasks" item-title="name" item-value="id" label="待处理节点"/><v-textarea v-if="detail.canApprove||detail.canWithdraw"  v-model="comment" label="处理意见（驳回必填）" maxlength="2000" rows="2"/></v-card-text><v-card-actions class="flex-wrap"><v-btn :disabled="busy" @click="detail=null">关闭</v-btn><v-spacer/><v-btn v-if="detail.canRead" :loading="busy" @click="perform('read')">标记已阅</v-btn><v-btn v-if="detail.canWithdraw" :loading="busy" @click="perform('withdraw')">撤回</v-btn><v-btn v-if="detail.canApprove" color="error" :disabled="busy||!comment.trim()" @click="perform('reject')">驳回</v-btn><v-btn v-if="detail.canApprove" color="primary" :loading="busy" @click="perform('approve')">同意</v-btn></v-card-actions></v-card></v-dialog>
 </div>
</template>
<style scoped>
.workflow-heading{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.workflow-heading h1{font-size:24px}.workflow-heading p{color:var(--muted);margin-top:6px}.workflow-heading .v-select{max-width:240px;margin-left:auto}.flow-node{border:1px solid var(--line);border-left:3px solid var(--primary);border-radius:8px;padding:16px;margin:16px 0;background:var(--panel-soft)}.flow-marker{text-align:center;padding:16px;color:var(--muted)}h3{font-size:16px}.workflow-center{max-width:1400px;margin:auto}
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
