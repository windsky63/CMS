<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { recordActions, fieldControls } from '../../platform/plugins/registry'
import { VDialog } from 'vuetify/components'
import PageHeader from '../../components/PageHeader.vue'
import RecordArchive from '../../platform/forms/RecordArchive.vue'
import NativeField from '../../platform/forms/NativeField.vue'
import ImportDialog from '../../platform/forms/ImportDialog.vue'
import DetailDialog from '../../platform/forms/DetailDialog.vue'
import SchemaUpgradeDialog from '../../platform/forms/SchemaUpgradeDialog.vue'
import QueryToolbar from '../../platform/forms/QueryToolbar.vue'
import FieldValue from '../../platform/forms/FieldValue.vue'
import FieldDisplay from '../../platform/forms/FieldDisplay.vue'
import RecordViewDialog from '../../platform/forms/RecordViewDialog.vue'
import { recordTitle } from '../../platform/forms/fieldDisplay'
import {queryRecords,batchUpdateRecords,batchDeleteRecords,fetchCapabilities,runRecordAction} from '../../platform/forms/dataApi'
import { fetchDictionaries } from '../../platform/directory/api'
import { exportCsv, exportXlsx } from '../../platform/jobs/api'
import { selectedProjectId } from '../../services/projectState'
import { openAssistantWithPrompt } from '../../api/assistant'
import { fetchBusinessTables, saveBusinessTable, deleteBusinessTable, fetchBusinessRows, saveBusinessRow, deleteBusinessRow, fetchLinkedRecords, fetchReferenceOptions } from '../../api/businessTables'

const props = defineProps({ embedded: Boolean, designer: Boolean, tableId: Number, columns: Array, description: String, titleField: String })
const emit = defineEmits(['changed'])

const tables = ref([]), targets = ref([]), selectedId = ref(null), rows = ref([])
const dictionaries = ref([])
const loading = ref(false), busy = ref(false), error = ref(''), success = ref('')
const canEdit = ref(false)
const appPermissions=ref([])
const permissions=computed(()=>active.value?.permissions||appPermissions.value)
const querySpec=ref({}),selectedRows=ref([]),capabilities=ref({computed_fields:[],actions:[]}),batchOpen=ref(false),batchField=ref(null),batchValue=ref(null),batchClear=ref(false)
let querySequence=0
const batchFields=computed(()=>active.value?.fields.filter(field=>!field.unique&&!field.lookup&&!capabilities.value.computed_fields.includes(field.key)&&!['json','attachment','member'].includes(field.type))||[])
const currentSelection=computed(()=>rows.value.filter(row=>selectedRows.value.includes(row.id)))
function toggleAll(value){selectedRows.value=value?rows.value.map(row=>row.id):[]}
async function applyQuery(spec){querySpec.value=spec;page.value=1;loading.value=true;error.value='';try{await loadRows()}catch(cause){error.value=cause.message}finally{loading.value=false}}
async function applyBatch(deleting=false){
 if(!currentSelection.value.length)return
 if(!window.confirm(`${deleting?'删除':'修改'}当前页选中的 ${currentSelection.value.length} 条记录？任一记录冲突或校验失败时整批回滚。`))return
 const current=generation;busy.value=true;error.value=''
 try{
  if(deleting)await batchDeleteRecords(active.value,currentSelection.value.map(({id,revision})=>({id,revision})))
  else await batchUpdateRecords(active.value,currentSelection.value.map(({id,revision})=>({id,revision,values:{[batchField.value]:batchClear.value?null:batchValue.value}})))
  if(current===generation){batchOpen.value=false;await loadRows();success.value='批量操作已完成'}
 }catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}
}
async function executeAction(row,action){if(!window.confirm(`对这条记录执行“${action.label}”？`))return;const current=generation;busy.value=true;error.value='';try{await runRecordAction(active.value,row,action.id);if(current===generation)await loadRows()}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
const allowed=code=>permissions.value.includes(code)&&(!active.value?.shared||(!['form.design','form.delete'].includes(code)&&(!code.startsWith('form.record.')||active.value.access==='write')))
const page = ref(1), totalPages = ref(1), total = ref(0)
const schemaOpen = ref(false), recordOpen = ref(false), linksOpen = ref(false), links = ref([])
const archiveOpen = ref(false), archiveMode = ref('history'), archiveRow = ref(null)
const importOpen = ref(false)
const upgradeOpen = ref(false)
const detailOpen = ref(false), detailRow = ref(null)
const viewing = ref(null)
const hasDetails = computed(() => tables.value.some(table => table.id !== active.value?.id && table.owner_project_id === active.value?.owner_project_id && table.fields.some(field => field.reference?.table === `custom:${active.value?.id}`)))
function showArchive(row = null) { archiveRow.value = row; archiveMode.value = row ? 'history' : 'trash'; archiveOpen.value = true }
async function submitExport(format = 'csv') {
  const projectId = selectedProjectId.value
  busy.value = true; error.value = ''
  try {
    const key = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`
    const exportQuery=Object.fromEntries(Object.entries(querySpec.value).filter(([key])=>['filter','sort','fields'].includes(key)))
    await (format === 'xlsx' ? exportXlsx : exportCsv)(active.value.id, exportQuery, key, `导出 · ${active.value.name}`)
    if (projectId === selectedProjectId.value) success.value = '导出已提交，可在后台管理的任务中心查看进度和下载结果。'
  }
  catch (cause) { if (projectId === selectedProjectId.value) error.value = cause.message }
  finally { busy.value = false }
}
const selectedField=ref(0), draggedField=ref(null)
function paletteField(type){addField();const field=schema.fields.at(-1);field.type=type;field.label=fieldTypes.find(item=>item.value===type)?.title||'新字段';selectedField.value=schema.fields.length-1}
function dropField(event,index){event.preventDefault();const type=event.dataTransfer.getData('application/erp-field-type');if(type){paletteField(type);return}if(draggedField.value===null)return;const [field]=schema.fields.splice(draggedField.value,1);schema.fields.splice(index,0,field);selectedField.value=index;draggedField.value=null}
const schema = reactive({ id: null, name: '', fields: [], revision: null })
watch(()=>schema.fields.length, length=>{selectedField.value=Math.max(0,Math.min(selectedField.value,length-1))})
const record = reactive({ id: null, revision: null, values: {} })
const dialogError = ref(''), schemaSnapshot = ref(''), recordSnapshot = ref('')
let originalFieldKeys = new Set()
const referenceOptions = reactive({})
let generation = 0, sequence = 0
const referenceControllers = new Map(), searchTimers = new Map()
const active = computed(() => tables.value.find(table => table.id === selectedId.value))
const recordCaption=computed(()=>recordTitle(active.value,{values:record.values},props.titleField))
const originalUniqueKeys = computed(() => new Set((active.value?.fields || []).filter(field => field.unique).map(field => field.key)))
function canRemoveField(field) {
  return !field.unique && !originalUniqueKeys.value.has(field.key)
    && !(originalFieldKeys.has(field.key) && active.value?.hasStoredRows)
    && !schema.fields.some(item => item.lookup?.source === field.key)
}
function removeField(index) {
  if (busy.value || !canRemoveField(schema.fields[index])) return
  schema.fields.splice(index, 1)
  if (index < selectedField.value) selectedField.value--
}
const visibleFields = computed(() => {
  if (!props.columns?.length) return active.value?.fields || []
  const fields = props.columns.map(key => active.value?.fields.find(field => field.key === key)).filter(Boolean)
  return fields.length ? fields : active.value?.fields || []
})
const fieldTypes = [{title: '文本', value: 'text'}, {title: '数字', value: 'number'}, {title: '日期', value: 'date'}, {title: '是/否', value: 'boolean'}, ...[['整数','integer'],['金额','money'],['日期时间','datetime'],['枚举','enum'],['JSON','json'],['附件','attachment'],['人员','member'],['字典','dictionary']].map(([title,value]) => ({title,value}))]
const booleanItems = [{title: '是', value: true}, {title: '否', value: false}]
const targetItems = computed(() => targets.value.filter(target => target.key !== `custom:${schema.id}`).map(target => ({title: target.name, value: target.key})))
const uniqueFields = key => (targets.value.find(target => target.key === key)?.fields || []).filter(field => field.unique).map(field => ({title: field.label, value: field.key}))
const lookupSources = field => schema.fields.filter(item => item.reference && item.key !== field.key).map(item => ({title:item.label,value:item.key}))
const lookupFields = field => {
  const source = schema.fields.find(item => item.key === field.lookup?.source)
  return (targets.value.find(item => item.key === source?.reference?.table)?.fields || []).filter(item => item.type === field.type && !item.lookup).map(item => ({title:item.label,value:item.key}))
}
const hasLinks = computed(() => active.value?.fields.some(field => field.reference))
const shown = value => value === null || value === undefined ? '' : typeof value === 'boolean' ? value ? '是' : '否' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const schemaDirty = () => schemaOpen.value && JSON.stringify(schema) !== schemaSnapshot.value
const recordDirty = () => recordOpen.value && JSON.stringify(record) !== recordSnapshot.value
const discard = () => !(schemaDirty() || recordDirty()) || window.confirm('尚有未保存内容，确认放弃吗？')

async function loadCatalog() {
  if (!selectedProjectId.value) { tables.value = []; targets.value = []; rows.value = []; return }
  const current = ++generation
  loading.value = true; error.value = ''
  try {
    const [payload, choices] = await Promise.all([fetchBusinessTables(), fetchDictionaries()])
    if (current !== generation) return
    dictionaries.value = choices.dictionaries || []
    tables.value = payload.tables || []; targets.value = payload.targets || []; canEdit.value = payload.canEdit === true;appPermissions.value=payload.permissions||[]
    if (props.embedded) selectedId.value = props.tableId || null
    else if (!tables.value.some(table => table.id === selectedId.value)) selectedId.value = tables.value[0]?.id || null
    await loadRows(current)
    if (props.designer && active.value) editSchema(active.value)
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}

async function loadRows(current = generation) {
  if (!selectedId.value) { rows.value = []; return }
  const tableId = selectedId.value
  const sequence=++querySequence
  const [payload,runtime] = await Promise.all([queryRecords(tableId,{...querySpec.value,page:page.value}),fetchCapabilities(tableId)])
  if (sequence!==querySequence || current !== generation || tableId !== selectedId.value) return
  capabilities.value=runtime;selectedRows.value=[]
  rows.value = payload.rows; total.value = payload.total; page.value = payload.page; totalPages.value = payload.totalPages
  const index = tables.value.findIndex(table => table.id === tableId)
  if (index >= 0) tables.value[index] = payload.table
}

async function selectTable(id) {
  if (busy.value || loading.value || !discard()) return
  selectedId.value = id; page.value = 1;querySpec.value={};selectedRows.value=[]
  loading.value = true; error.value = ''
  try { await loadRows() } catch (cause) { error.value = cause.message }
  finally { loading.value = false }
}

async function changePage(next) {
  if (busy.value || loading.value) return
  page.value = next; loading.value = true
  try { await loadRows() } catch (cause) { error.value = cause.message }
  finally { loading.value = false }
}

function addField() {
  let key
  do { key = `field_${++sequence}` } while (schema.fields.some(field => field.key === key))
  schema.fields.push({ key, label: '', type: 'text', required: false, unique: false })
}
function changeType(field) {
  delete field.control
  delete field.lookup
  if (['json','attachment'].includes(field.type)) { field.unique = false; delete field.reference }
  if (field.type === 'enum') field.options = []
  else delete field.options
  if (field.type !== 'dictionary') delete field.dictionary
}

function editSchema(table = null) {
  if(table?.shared){error.value='共享表单的字段与关联由所属应用管理';return}
  originalFieldKeys = new Set((table?.fields || []).map(field => field.key))
  Object.assign(schema, table ? JSON.parse(JSON.stringify(table)) : {id: null, name: '', revision: null, fields: [{key: 'code', label: '编号', type: 'text', required: true, unique: true}]})
  dialogError.value = ''; schemaOpen.value = true; schemaSnapshot.value = JSON.stringify(schema)
}

function linkField(field, key) {
  if (!key) { delete field.reference; return }
  const target = targets.value.find(target => target.key === key)
  const unique = target?.fields.find(item => item.unique)
  field.reference = {table: key, field: unique?.key || ''}
  if (unique) field.type = unique.type
}

function chooseKey(field, key) {
  field.reference.field = key
  const target = targets.value.find(target => target.key === field.reference.table)
  field.type = target?.fields.find(item => item.key === key)?.type || 'text'
}

async function submitSchema() {
  const projectId = selectedProjectId.value
  busy.value = true; dialogError.value = ''
  try {
    const payload = await saveBusinessTable(schema, schema.id)
    if (projectId !== selectedProjectId.value) return
    schemaOpen.value = false; selectedId.value = payload.table.id; page.value = 1
    success.value = '表结构已保存'; await loadCatalog()
    emit('changed', payload.table.id)
  } catch (cause) { dialogError.value = cause.message }
  finally { busy.value = false }
}

function clearSearches() {
  searchTimers.forEach(timer => clearTimeout(timer)); searchTimers.clear()
  referenceControllers.forEach(controller => controller.abort()); referenceControllers.clear()
}

function searchReference(field, search = '') {
  clearTimeout(searchTimers.get(field.key))
  searchTimers.set(field.key, setTimeout(async () => {
    referenceControllers.get(field.key)?.abort()
    const controller = new AbortController(); referenceControllers.set(field.key, controller)
    try {
      const payload = await fetchReferenceOptions(field.reference, search || '', controller.signal)
      if (!controller.signal.aborted && recordOpen.value) referenceOptions[field.key] = payload.options
    } catch (cause) { if (!controller.signal.aborted) dialogError.value = cause.message }
  }, 200))
}

function editRecord(row = null) {
  clearSearches()
  record.id = row?.id || null; record.revision = row?.revision || null
  record.values = Object.fromEntries(active.value.fields.map(field => {
    const value = row?.values[field.key] ?? null
    return [field.key, field.reference && value !== null ? String(value) : value]
  }))
  dialogError.value = ''; recordOpen.value = true; recordSnapshot.value = JSON.stringify(record)
  active.value.fields.filter(field => field.reference).forEach(field => searchReference(field))
}

async function submitRecord() {
  const projectId = selectedProjectId.value
  busy.value = true; dialogError.value = ''
  try {
    const values = {...record.values}
    if (active.value.fields.some(field => field.type === 'json' && values[field.key] === undefined)) throw new Error('请先修正 JSON 字段格式')
    active.value.fields.forEach(field => {
      if (field.reference && field.type === 'boolean' && ['true', 'false'].includes(values[field.key])) values[field.key] = values[field.key] === 'true'
    })
    await saveBusinessRow(active.value, {...record, values})
    if (projectId !== selectedProjectId.value) return
    recordOpen.value = false; clearSearches(); success.value = '记录已保存'; await loadCatalog()
  } catch (cause) { dialogError.value = cause.message }
  finally { busy.value = false }
}

async function removeRow(row) {
  if (!window.confirm('确认删除这条记录吗？已被其他表关联的记录不能删除。')) return
  busy.value = true; error.value = ''
  try { await deleteBusinessRow(active.value, row); await loadCatalog() }
  catch (cause) { error.value = cause.message }
  finally { busy.value = false }
}

async function removeTable() {
  if (!window.confirm(`确认删除“${active.value.name}”及其 ${active.value.rowCount} 条记录吗？`)) return
  busy.value = true; error.value = ''
  try { await deleteBusinessTable(active.value); selectedId.value = null; page.value = 1; await loadCatalog() }
  catch (cause) { error.value = cause.message }
  finally { busy.value = false }
}

async function showLinks(row) {
  busy.value = true; error.value = ''
  try { links.value = (await fetchLinkedRecords(active.value, row)).links; linksOpen.value = true }
  catch (cause) { error.value = cause.message }
  finally { busy.value = false }
}

function closeDialog(kind) {
  if (busy.value || !discard()) return
  if (kind === 'schema') schemaOpen.value = false
  else { recordOpen.value = false; clearSearches() }
}

watch(selectedProjectId, () => {
  querySpec.value={};selectedRows.value=[];batchOpen.value=false;capabilities.value={computed_fields:[],actions:[]}
  generation++; clearSearches(); schemaOpen.value = false; recordOpen.value = false; linksOpen.value = false
  selectedId.value = null; page.value = 1; rows.value = []; tables.value = []; targets.value = []; success.value = ''
  loadCatalog()
})
onBeforeRouteLeave(() => props.embedded ? true : discard())
function beforeUnload(event) { if (schemaDirty() || recordDirty()) { event.preventDefault(); event.returnValue = '' } }
onMounted(() => { window.addEventListener('beforeunload', beforeUnload); window.addEventListener('pipecloud:tables-change', loadCatalog); loadCatalog() })
onBeforeUnmount(() => { generation++; clearSearches(); window.removeEventListener('beforeunload', beforeUnload); window.removeEventListener('pipecloud:tables-change', loadCatalog) })
defineExpose({ createForm: () => editSchema(), discard })
</script>

<template>
  <div v-show="!designer" class="table-builder-page">
    <PageHeader v-if="!embedded" title="业务表单" description="查询、填写和维护当前应用的数据。">
      <template #actions>
        <v-btn variant="tonal" color="secondary" prepend-icon="mdi-refresh" :disabled="busy || loading" @click="loadCatalog">刷新</v-btn>
        <v-btn v-if="canEdit&&allowed('form.ai')" variant="tonal" color="primary" prepend-icon="mdi-auto-fix" :disabled="busy || loading" @click="openAssistantWithPrompt('请帮我搭建一张独立业务表，先读取可关联的表和唯一键，再询问我的业务需求，生成建表草稿供我确认。')">AI 辅助建表</v-btn>
        <v-btn v-if="canEdit" color="primary" prepend-icon="mdi-table-plus" :disabled="busy || loading" @click="editSchema()">创建表</v-btn>
      </template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ error }}<v-btn variant="text" @click="loadCatalog">重试</v-btn></v-alert>
    <v-alert v-if="success" type="success" variant="tonal" closable class="mb-3" @click:close="success = ''">{{ success }}</v-alert>
    <v-alert v-if="!selectedProjectId" type="info" variant="tonal">请先选择项目，再创建或维护业务表。</v-alert>
    <v-card v-else class="module-panel builder-panel" :loading="loading" elevation="0">
      <div class="section-head builder-section-head">
        <div class="builder-section-title"><h2>{{ embedded ? active?.name : '业务表' }}</h2><span v-if="!embedded" class="builder-count">{{ tables.length }} 张表</span></div>
        <div v-if="active" class="builder-actions">
          <v-btn v-if="allowed('form.design') && !active.shared" variant="text" :disabled="busy || loading" @click="upgradeOpen = true">结构升级</v-btn>
          <v-btn v-if="allowed('form.record.create') && allowed('form.view')" variant="text" prepend-icon="mdi-upload-outline" :disabled="busy || loading" @click="importOpen = true">导入</v-btn>
          <v-menu v-if="allowed('form.view')"><template #activator="{props:menuProps}"><v-btn v-bind="menuProps" variant="text" prepend-icon="mdi-download-outline" :disabled="busy || loading">导出</v-btn></template><v-list density="compact"><v-list-item title="导出 CSV" @click="submitExport('csv')" /><v-list-item title="导出 XLSX" @click="submitExport('xlsx')" /></v-list></v-menu>
          <v-btn v-if="allowed('form.view') && allowed('form.record.edit')" variant="text" prepend-icon="mdi-delete-restore" :disabled="busy || loading" @click="showArchive()">回收站</v-btn>
          <v-btn v-if="!embedded&&allowed('form.design')" variant="tonal" color="secondary" prepend-icon="mdi-table-edit" :disabled="busy || loading" @click="editSchema(active)">设计字段与关联</v-btn>
          <v-btn color="primary" prepend-icon="mdi-plus" :disabled="!allowed('form.record.create') || busy || loading" @click="editRecord()">新增记录</v-btn>
          <v-btn v-if="!embedded&&allowed('form.delete')" icon="mdi-delete-outline" variant="text" color="error" aria-label="删除当前表" :disabled="busy || loading" @click="removeTable" />
        </div>
      </div>
      <p v-if="embedded && description" class="mb-4">{{ description }}</p>
      <div v-if="tables.length && !embedded" class="builder-table-picker">
        <div class="builder-control">
          <label for="builder-current-table">当前业务表</label>
          <v-select id="builder-current-table" :model-value="selectedId" :items="tables.map(table => ({title: table.name, value: table.id}))" placeholder="选择业务表" aria-label="当前业务表" variant="outlined" hide-details density="compact" :disabled="busy || loading" @update:model-value="selectTable" />
        </div>
        <div v-if="active" class="builder-table-summary">
          <span><v-icon size="16" icon="mdi-table-column" />{{ active.fields.length }} 个字段</span>
          <span><v-icon size="16" icon="mdi-format-list-numbered" />{{ total }} 条记录</span>
          <span><v-icon size="16" icon="mdi-key-outline" />{{ active.fields.filter(field => field.unique).map(field => field.label).join('、') }}</span>
        </div>
      </div>
      <QueryToolbar v-if="active&&!designer" :key="active.id" :table="active" :disabled="busy||loading" @query="applyQuery"/>
      <div v-if="active&&!designer&&(allowed('form.record.edit')||allowed('form.record.delete'))" class="d-flex align-center ga-2 mb-3 flex-wrap"><span>当前页已选 {{selectedRows.length}} 条</span><v-btn v-if="allowed('form.record.edit')" variant="tonal" :disabled="busy||loading||!selectedRows.length||!batchFields.length" @click="batchField=null;batchValue=null;batchClear=false;batchOpen=true">批量修改</v-btn><v-btn v-if="allowed('form.record.delete')" variant="text" color="error" :disabled="busy||loading||!selectedRows.length" @click="applyBatch(true)">批量删除</v-btn></div>
      <v-table v-if="active" fixed-header height="480" class="builder-records">
        <thead><tr>
          <th v-if="!designer&&(allowed('form.record.edit')||allowed('form.record.delete'))"><v-checkbox-btn :model-value="!!rows.length&&selectedRows.length===rows.length" :indeterminate="!!selectedRows.length&&selectedRows.length<rows.length" aria-label="选择当前页全部记录" :disabled="busy||loading||!rows.length" @update:model-value="toggleAll"/></th>
          <th v-for="field in visibleFields" :key="field.key"><span class="builder-column-title">{{ field.label }}<v-icon v-if="field.unique" size="14" icon="mdi-key-outline" /><v-icon v-if="field.reference" size="14" icon="mdi-link-variant" /></span></th>
          <th v-if="capabilities.actions.length">业务状态</th>
          <th>操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td v-if="!designer&&(allowed('form.record.edit')||allowed('form.record.delete'))"><v-checkbox-btn v-model="selectedRows" :value="row.id" :aria-label="`选择记录 ${row.id}`" :disabled="busy||loading"/></td>
            <td v-for="field in visibleFields" :key="field.key"><FieldDisplay :field="field" :row="row"/></td>
            <td v-if="capabilities.actions.length"><v-chip size="small">{{row.state}}</v-chip><v-btn v-for="action in capabilities.actions.filter(item=>item.from.includes(row.state)&&allowed('form.record.edit'))" :key="action.id" size="small" variant="text" :disabled="busy||loading" @click="executeAction(row,action)">{{action.label}}</v-btn></td>
            <td class="builder-row-actions"><v-btn size="small" variant="text" color="primary" :disabled="busy||loading" @click="viewing=row">查看</v-btn><v-btn v-if="hasDetails" size="small" variant="text" :disabled="busy || loading" @click="detailRow = row; detailOpen = true">明细</v-btn><component v-for="action in recordActions.filter(a=>!a.permission||allowed(a.permission))" :key="action.id" :is="action.component" :record="row" :table="active" :project-id="selectedProjectId" @changed="loadCatalog"/><v-btn v-if="allowed('form.record.edit')" size="small" variant="text" color="primary" :disabled="busy || loading" @click="editRecord(row)">编辑</v-btn><v-btn v-if="hasLinks" size="small" variant="text" :disabled="busy || loading" @click="showLinks(row)">查看关联</v-btn><v-btn size="small" variant="text" :disabled="busy || loading" @click="showArchive(row)">历史</v-btn><v-btn v-if="allowed('form.record.delete')" size="small" variant="text" color="error" :disabled="busy || loading" @click="removeRow(row)">删除</v-btn></td>
          </tr>
          <tr v-if="!rows.length"><td :colspan="visibleFields.length+1+((!designer&&(allowed('form.record.edit')||allowed('form.record.delete')))?1:0)+(capabilities.actions.length?1:0)" class="builder-empty-row">{{allowed('form.record.create')?'暂无记录，点击“新增记录”开始填写。':'暂无记录。'}}</td></tr>
        </tbody>
      </v-table>
      <div v-else class="builder-empty"><v-icon size="40" icon="mdi-table-plus" /><h3>创建第一张业务表</h3><p>定义字段与唯一键，按需要关联现有表或其他自建表。</p><v-btn variant="tonal" color="primary" :disabled="!canEdit || busy || loading" @click="editSchema()">创建表</v-btn></div>
      <div v-if="active" class="builder-pages"><span>共 {{ total }} 条记录</span><v-pagination :model-value="page" :length="totalPages" :total-visible="5" :disabled="busy || loading" density="compact" @update:model-value="changePage" /></div>
    </v-card>
  </div>

  <RecordArchive v-model="archiveOpen" :table="active" :row="archiveRow" :mode="archiveMode" :can-delete="allowed('form.record.delete')" @changed="loadCatalog" />
  <RecordViewDialog v-model="viewing" :table="active" :title-field="titleField"/>
  <v-dialog v-model="batchOpen" max-width="560" :persistent="busy"><v-card title="批量修改"><v-card-text><v-alert v-if="error" type="error" class="mb-3">{{error}}</v-alert><p class="mb-3">修改当前页选中的 {{selectedRows.length}} 条记录，同一字段填写相同值。操作在一个事务中执行。</p><v-select v-model="batchField" :items="batchFields" item-title="label" item-value="key" label="修改字段" :disabled="busy" @update:model-value="batchValue=null"/><v-checkbox v-model="batchClear" label="清空该字段" :disabled="busy"/><FieldValue v-if="batchField&&!batchClear" v-model="batchValue" :field="batchFields.find(field=>field.key===batchField)" :table="active" label="统一填写值" :disabled="busy"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="batchOpen=false">取消</v-btn><v-btn :loading="busy" :disabled="!batchField" color="primary" @click="applyBatch(false)">确认批量修改</v-btn></v-card-actions></v-card></v-dialog>
  <ImportDialog v-model="importOpen" :table="active" />
  <SchemaUpgradeDialog v-model="upgradeOpen" :table="active" @changed="loadCatalog" />
  <DetailDialog v-model="detailOpen" :table="active" :row="detailRow" :tables="tables" :permissions="permissions" @changed="loadCatalog" />
  <component :is="embedded && designer ? 'div' : VDialog" :model-value="schemaOpen" :persistent="busy" max-width="1080" scrollable @update:model-value="value => { if (!value) closeDialog('schema') }">
    <v-card v-if="schemaOpen" class="builder-dialog" :class="{'visual-builder':designer}" elevation="0">
      <div class="builder-dialog-head"><div><h2>{{ schema.id ? '设计表结构' : '创建业务表' }}</h2><p>设置字段和键，让独立的业务表彼此关联。</p></div><v-btn v-if="!designer" icon="mdi-close" variant="text" aria-label="关闭表结构设计" :disabled="busy" @click="closeDialog('schema')" /></div>
      <div v-if="designer" class="visual-workspace">
<aside class="control-palette"><h3>基础控件</h3><div class="palette-grid"><button v-for="type in fieldTypes" :key="type.value" draggable="true" :disabled="busy" @dragstart="$event.dataTransfer.setData('application/erp-field-type',type.value)" @click="paletteField(type.value)"><v-icon size="18" :icon="type.value==='date'?'mdi-calendar':type.value==='boolean'?'mdi-toggle-switch-outline':'mdi-form-textbox'"/>{{type.title}}</button></div></aside>
<main class="form-preview" @dragover.prevent @drop.stop="dropField($event,schema.fields.length)">
  <div class="preview-sheet"><h2>{{schema.name||'未命名表单'}}</h2>
    <div class="preview-fields">
      <div v-for="(field,index) in schema.fields" :key="field.key" class="preview-field" :class="{selected:selectedField===index}" :draggable="!busy" @dragstart="draggedField=index" @dragend="draggedField=null" @dragover.prevent @drop.stop="dropField($event,index)">
        <button type="button" class="preview-field-select" :disabled="busy" @click="selectedField=index">
          <span class="preview-field-label">{{field.label||'未命名字段'}}<span v-if="field.required"> *</span></span>
          <div class="preview-input"><v-icon v-if="field.type==='boolean'" icon="mdi-checkbox-blank-outline" size="18"/><span>{{field.type==='boolean'?'是 / 否':'请输入'}}</span><v-icon v-if="['enum','dictionary','date'].includes(field.type)" icon="mdi-chevron-down" size="18"/></div>
        </button>
        <v-btn v-if="selectedField===index && canRemoveField(field)" class="preview-field-delete" icon="mdi-delete-outline" size="x-small" variant="text" color="error" :aria-label="`删除字段 ${field.label || index + 1}`" :disabled="busy" @click.stop="removeField(index)"/>
      </div>
    </div><p v-if="!schema.fields.length">从左侧拖入控件开始设计</p>
  </div>
</main>
</div>
<v-card-text class="builder-dialog-body" :class="{'visual-properties':designer}">
        <v-alert v-if="dialogError" type="error" variant="tonal" class="mb-3">{{ dialogError }}</v-alert>
        <section class="builder-form-section">
          <div class="builder-control"><label for="builder-table-name">表名称 <span class="builder-required">*</span></label><v-text-field id="builder-table-name" v-model="schema.name" placeholder="例如：检测委托表" aria-label="表名称" variant="outlined" hide-details density="compact" :disabled="busy" /></div>
        </section>
        <div class="builder-fields-head"><h3>字段设置 <span class="builder-count">{{ schema.fields.length }}</span></h3><v-btn size="small" variant="tonal" color="primary" prepend-icon="mdi-plus" :disabled="busy" @click="addField">添加字段</v-btn></div>
        <div class="builder-help"><v-icon size="18" icon="mdi-information-outline" /><span>至少设置一个必填的唯一键。已有记录的字段可修改显示名称，也可新增非必填字段。</span></div>
        <section v-for="(field, index) in schema.fields" v-show="!designer || index===selectedField" :key="index" class="builder-field-card">
          <div class="builder-field-head">
            <div class="builder-field-heading"><span class="builder-field-number">{{ index + 1 }}</span><strong>{{ field.label || '未命名字段' }}</strong><span v-if="field.unique" class="builder-badge"><v-icon size="13" icon="mdi-key-outline" />唯一键</span><span v-if="field.reference" class="builder-badge"><v-icon size="13" icon="mdi-link-variant" />关联字段</span></div>
            <v-btn v-if="canRemoveField(field)" icon="mdi-delete-outline" size="small" variant="text" color="error" :aria-label="`删除字段 ${field.label || index + 1}`" :disabled="busy" @click="removeField(index)" />
          </div>
          <div class="builder-field-basics">
            <div class="builder-control"><label :for="`builder-label-${index}`">字段名称</label><v-text-field :id="`builder-label-${index}`" v-model="field.label" placeholder="例如：委托单号" :aria-label="`字段 ${index + 1} 名称`" variant="outlined" hide-details density="compact" :disabled="busy" /></div>
            <div class="builder-control"><label :for="`builder-key-${index}`">字段标识</label><v-text-field :id="`builder-key-${index}`" v-model="field.key" placeholder="例如：order_code" :aria-label="`字段 ${index + 1} 标识`" variant="outlined" hide-details density="compact" :disabled="busy || originalFieldKeys.has(field.key)" /></div>
            <div class="builder-control"><label :for="`builder-type-${index}`">数据类型</label><v-select :id="`builder-type-${index}`" v-model="field.type" :items="fieldTypes" :aria-label="`字段 ${index + 1} 类型`" variant="outlined" hide-details density="compact" :disabled="busy || !!field.reference" @update:model-value="changeType(field)" /></div>
          </div>
          <div class="builder-field-rules">
            <template v-if="!field.unique && !field.reference && !['attachment','member','json','dictionary'].includes(field.type)"><v-checkbox :model-value="!!field.lookup" label="从关联记录带入" hide-details :disabled="busy" @update:model-value="value => value ? field.lookup = {source:'',field:''} : delete field.lookup" /><template v-if="field.lookup"><v-select v-model="field.lookup.source" :items="lookupSources(field)" label="来源关联字段" :disabled="busy" @update:model-value="field.lookup.field = ''" /><v-select v-model="field.lookup.field" :items="lookupFields(field)" label="带入字段" :disabled="busy" /><small>保存时按关联记录重新带入，手动填写不会覆盖联动结果。</small></template></template>
            <v-combobox v-if="field.type === 'enum'" v-model="field.options" label="枚举选项" multiple chips closable-chips variant="outlined" :disabled="busy" />
            <v-select v-if="field.type === 'dictionary'" v-model="field.dictionary" :items="dictionaries.map(item => ({title:`${item.name}（${item.scope === 'global' ? '公共' : '应用'}）`,value:{scope:item.scope,code:item.code}}))" label="使用字典" :disabled="busy" variant="outlined" />
            <v-select v-model="field.control" :items="fieldControls.filter(control=>control.baseType===field.type && (!control.legacy || control.id===field.control))" item-title="title" item-value="id" label="扩展控件" clearable :disabled="busy" @update:model-value="!$event&&delete field.control"/>
            <div class="builder-check"><v-checkbox-btn :id="`builder-required-${index}`" v-model="field.required" :disabled="busy" :aria-label="`字段 ${index + 1} 必填`" color="primary" /><label :for="`builder-required-${index}`">必填</label></div>
            <div class="builder-check"><v-checkbox-btn :id="`builder-unique-${index}`" v-model="field.unique" :disabled="busy || originalUniqueKeys.has(field.key)" :aria-label="`字段 ${index + 1} 唯一键`" color="primary" /><label :for="`builder-unique-${index}`">唯一键</label></div>
            <span class="builder-rule-hint">唯一键用于定位记录，其他表可通过此键挂接。</span>
          </div>
          <div class="builder-field-relations">
            <div class="builder-control"><label :for="`builder-target-${index}`">关联目标表 <span class="builder-optional">可选</span></label><v-select :id="`builder-target-${index}`" :model-value="field.reference?.table || null" :items="targetItems" placeholder="不关联其他表" clearable :aria-label="`字段 ${index + 1} 关联目标表`" variant="outlined" hide-details density="compact" :disabled="busy" @update:model-value="linkField(field, $event)" /></div>
            <div class="builder-control"><label :for="`builder-target-key-${index}`">目标唯一键</label><v-select :id="`builder-target-key-${index}`" :model-value="field.reference?.field || null" :items="field.reference ? uniqueFields(field.reference.table) : []" placeholder="先选择目标表" :aria-label="`字段 ${index + 1} 目标唯一键`" variant="outlined" hide-details density="compact" :disabled="busy || !field.reference" @update:model-value="chooseKey(field, $event)" /></div>
          </div>
        </section>
        <v-btn variant="text" color="primary" prepend-icon="mdi-plus" :disabled="busy" @click="addField">继续添加字段</v-btn>
      </v-card-text>
      <v-card-actions class="builder-dialog-actions"><span>{{ schema.fields.length }} 个字段</span><v-spacer /><v-btn v-if="!designer" variant="text" :disabled="busy" @click="closeDialog('schema')">取消</v-btn><v-btn color="primary" variant="flat" :loading="busy" @click="submitSchema">保存表结构</v-btn></v-card-actions>
    </v-card>
  </component>

  <v-dialog :model-value="recordOpen" :persistent="busy" max-width="720" scrollable @update:model-value="value => { if (!value) closeDialog('record') }">
    <v-card class="builder-dialog" elevation="0">
      <div class="builder-dialog-head"><div><h2>{{ record.id ? '编辑记录' : '新增记录' }}</h2><p>{{ recordCaption }}</p></div><v-btn icon="mdi-close" variant="text" aria-label="关闭记录填写" :disabled="busy" @click="closeDialog('record')" /></div>
      <v-card-text class="builder-dialog-body">
        <v-alert v-if="dialogError" type="error" variant="tonal" class="mb-3">{{ dialogError }}</v-alert>
        <div class="builder-record-form">
          <div v-for="field in active?.fields || []" :key="field.key" class="builder-control">
            <label :for="`builder-value-${field.key}`">{{ field.label }} <span v-if="field.required" class="builder-required">*</span><v-icon v-if="field.unique" size="14" icon="mdi-key-outline" /></label>
            <v-combobox v-if="field.reference" :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :items="referenceOptions[field.key] || []" :return-object="false" placeholder="搜索或输入目标键值" :aria-label="field.label" variant="outlined" density="compact" hide-details clearable :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" @update:search="searchReference(field, $event)" />
            <component v-else-if="field.control && fieldControls.some(c=>c.id===field.control)" :is="fieldControls.find(c=>c.id===field.control).component" v-model="record.values[field.key]" :field="field" :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)"/>
            <NativeField v-else-if="['integer','money','datetime','enum','json','attachment','member','dictionary'].includes(field.type)" v-model="record.values[field.key]" :field="field" :table="active" :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" @busy="busy = $event" />
            <v-select v-else-if="field.type === 'boolean'" :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :items="booleanItems" placeholder="请选择" :aria-label="field.label" variant="outlined" density="compact" hide-details clearable :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" />
            <v-text-field v-else :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :type="field.type === 'date' ? 'date' : field.type === 'number' ? 'number' : 'text'" :placeholder="`填写${field.label}`" :aria-label="field.label" variant="outlined" density="compact" hide-details :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" />
            <small v-if="field.reference" class="builder-input-hint"><v-icon size="13" icon="mdi-link-variant" />关联至 {{ targets.find(target => target.key === field.reference.table)?.name || '目标表' }}</small>
          </div>
        </div>
      </v-card-text>
      <v-card-actions class="builder-dialog-actions"><v-spacer /><v-btn variant="text" :disabled="busy" @click="closeDialog('record')">取消</v-btn><v-btn color="primary" variant="flat" :loading="busy" @click="submitRecord">保存记录</v-btn></v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog v-model="linksOpen" max-width="900" scrollable>
    <v-card class="builder-dialog" elevation="0">
      <div class="builder-dialog-head"><div><h2>挂接的记录</h2><p>按关联键查看目标表中的当前数据。</p></div><v-btn icon="mdi-close" variant="text" aria-label="关闭关联记录" @click="linksOpen = false" /></div>
      <v-card-text class="builder-dialog-body"><div v-if="!links.length" class="builder-empty"><v-icon size="32" icon="mdi-link-variant-off" /><p>此记录尚未填写关联键。</p></div>
        <section v-for="(link, index) in links" :key="index" class="builder-link-card"><div class="builder-link-heading"><strong>{{ link.field }} → {{ link.table || '目标表' }}</strong><span class="builder-badge">{{ link.key }}</span></div><v-alert v-if="link.error" type="warning" variant="tonal">{{ link.error }}</v-alert><dl v-else class="builder-linked"><template v-for="(value, label) in link.values" :key="label"><dt>{{ label }}</dt><dd>{{ shown(value) || '—' }}</dd></template></dl></section>
      </v-card-text><v-card-actions class="builder-dialog-actions"><v-spacer /><v-btn variant="tonal" color="secondary" @click="linksOpen = false">关闭</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.builder-panel { min-width: 0; }
.builder-section-head, .builder-actions, .builder-section-title, .builder-field-heading, .builder-link-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.builder-section-head { justify-content: space-between; }
.builder-count, .builder-table-summary, .builder-optional, .builder-rule-hint, .builder-input-hint { color: var(--muted); font-size: 12px; }
.builder-count { font-weight: 400; }
.builder-table-picker { display: grid; grid-template-columns: minmax(240px, 360px) minmax(0, 1fr); align-items: end; gap: 20px; margin-bottom: 18px; }
.builder-table-summary { display: flex; flex-wrap: wrap; gap: 12px 20px; padding-bottom: 9px; }
.builder-table-summary > span, .builder-column-title, .builder-input-hint { display: inline-flex; align-items: center; gap: 6px; }
.builder-control { display: flex; flex-direction: column; gap: 7px; min-width: 0; }
.builder-control > label { display: flex; align-items: center; gap: 5px; font-size: 13px; line-height: 20px; font-weight: 500; color: var(--text); overflow-wrap: anywhere; }
.builder-control :deep(.v-input), .builder-control :deep(.v-field), .builder-control :deep(.v-field__field), .builder-control :deep(.v-select__selection), .builder-control :deep(.v-combobox__selection) { min-width: 0; }
.builder-control :deep(.v-field__input) { min-height: 36px; padding: 7px 10px; line-height: 20px; }
.builder-control :deep(.v-field__append-inner), .builder-control :deep(.v-field__clearable) { min-height: 36px; padding-top: 6px; }
.builder-control :deep(.v-select__selection-text), .builder-control :deep(.v-combobox__selection-text) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.builder-control :deep(input) { min-width: 0; }
.builder-required { color: rgb(var(--v-theme-error)); }
.builder-records { border: 1px solid var(--line); border-radius: 6px; background: var(--panel); }
.builder-records th { background: var(--panel-soft) !important; color: var(--strong) !important; font-size: 12px; font-weight: 600 !important; }
.builder-records th, .builder-records td { white-space: nowrap; min-width: 120px; max-width: 360px; overflow: hidden; text-overflow: ellipsis; border-color: var(--line) !important; }
.builder-records td { color: var(--text); font-size: 13px; }
.builder-records tbody tr:hover { background: var(--panel-soft); }
.builder-row-actions { min-width: 260px !important; }
.builder-empty-row { text-align: center; height: 140px !important; color: var(--muted) !important; }
.builder-empty { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 52px 20px; color: var(--muted); text-align: center; }
.builder-empty h3 { color: var(--strong); font-size: 16px; margin: 0; }.builder-empty p { margin: 0; font-size: 13px; line-height: 1.7; }
.builder-pages { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding-top: 14px; color: var(--muted); font-size: 12px; }
.builder-dialog { border: 1px solid var(--line); border-radius: 8px !important; background: var(--panel); max-height: calc(100dvh - 48px); }
.builder-dialog-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; padding: 20px 24px 16px; border-bottom: 1px solid var(--line); flex: 0 0 auto; }
.builder-dialog-head > div { min-width: 0; }.builder-dialog-head h2 { margin: 0; font-size: 18px; line-height: 1.5; color: var(--strong); overflow-wrap: anywhere; }
.builder-dialog-head p { margin: 4px 0 0; color: var(--muted); font-size: 12px; line-height: 1.7; overflow-wrap: anywhere; }
.builder-dialog-body { padding: 20px 24px !important; overflow-y: auto; min-height: 0; }
.builder-form-section { max-width: 480px; margin-bottom: 24px; }
.builder-fields-head, .builder-field-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
.builder-fields-head h3 { margin: 0; font-size: 15px; color: var(--strong); display: flex; align-items: center; gap: 8px; }
.builder-help { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; margin-bottom: 16px; border: 1px solid var(--line); border-radius: 5px; background: var(--panel-soft); color: var(--muted); font-size: 12px; line-height: 1.7; }
.builder-help > .v-icon { margin-top: 1px; flex-shrink: 0; }
.builder-field-card, .builder-link-card { border: 1px solid var(--line); border-radius: 6px; padding: 16px; margin-bottom: 14px; background: var(--panel); }
.builder-field-heading { min-width: 0; gap: 8px; }.builder-field-heading strong { color: var(--strong); font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
.builder-field-number { display: inline-grid; place-items: center; min-width: 24px; height: 24px; border-radius: 4px; background: var(--panel-soft); color: var(--muted); font-size: 12px; }
.builder-badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: 4px; background: color-mix(in srgb, var(--primary) 8%, var(--panel)); color: var(--primary); font-size: 11px; line-height: 18px; overflow-wrap: anywhere; }
.builder-field-basics { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(140px, .65fr); gap: 16px; }
.builder-field-rules { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 24px; margin: 12px 0; }
.builder-check { display: inline-flex; align-items: center; gap: 2px; flex: 0 0 auto; }.builder-check > label { font-size: 13px; line-height: 20px; color: var(--text); white-space: nowrap; cursor: pointer; }
.builder-check :deep(.v-selection-control) { flex: 0 0 auto; min-height: 32px; }.builder-check :deep(.v-selection-control__wrapper), .builder-check :deep(.v-selection-control__input) { width: 32px; height: 32px; }
.builder-rule-hint { line-height: 1.6; }
.builder-field-relations { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; padding-top: 14px; border-top: 1px solid var(--line); }
.builder-dialog-actions { display: flex; flex: 0 0 auto; flex-wrap: wrap; gap: 8px; padding: 14px 24px !important; border-top: 1px solid var(--line); background: var(--panel-soft); }.builder-dialog-actions > span { font-size: 12px; color: var(--muted); }
.builder-record-form { display: grid; gap: 20px; }.builder-input-hint { line-height: 1.6; }
.builder-link-heading { justify-content: space-between; margin-bottom: 12px; }.builder-link-heading strong { font-size: 13px; color: var(--strong); overflow-wrap: anywhere; }
.builder-linked { display: grid; grid-template-columns: minmax(120px, 1fr) minmax(0, 2fr); gap: 0 16px; font-size: 13px; }
.builder-linked dt, .builder-linked dd { margin: 0; padding: 8px 0; border-bottom: 1px solid var(--line); line-height: 1.6; overflow-wrap: anywhere; }.builder-linked dt { color: var(--muted); }.builder-linked dd { color: var(--text); }
@media (max-width: 760px) {
  .builder-table-picker { grid-template-columns: minmax(0, 1fr); gap: 12px; }.builder-section-head { align-items: flex-start; }
  .builder-actions { gap: 6px; }.builder-actions :deep(.v-btn) { font-size: 12px; }
  .builder-field-basics, .builder-field-relations { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .builder-dialog-head { padding: 16px; }.builder-dialog-body { padding: 16px !important; }.builder-dialog-actions { padding: 12px 16px !important; }
  .builder-field-card { padding: 12px; }.builder-field-rules { gap: 8px 16px; }.builder-rule-hint { flex-basis: 100%; }
  .builder-pages { justify-content: center; }.builder-linked { grid-template-columns: minmax(90px, .8fr) minmax(0, 1.2fr); gap: 0 10px; }
}
</style>


<style scoped>
.visual-builder{position:relative;display:flex;flex-direction:column;height:100%;min-height:0;overflow:hidden}
.visual-builder .builder-dialog-head{padding:12px 18px}.visual-builder .builder-dialog-head p{display:none}
.visual-workspace{flex:1;display:grid;grid-template-columns:210px minmax(0,1fr);min-height:0;margin-right:320px;overflow:hidden}
.control-palette{padding:18px 12px;border-right:1px solid var(--line);overflow:auto}.control-palette h3{font-size:14px;margin-bottom:18px}
.palette-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.palette-grid button{display:flex;align-items:center;gap:5px;border:1px solid var(--line);border-radius:6px;padding:10px 5px;font-size:12px;text-align:left;background:var(--panel)}
.form-preview{padding:22px;background:var(--panel-soft);overflow:auto;min-width:0}.preview-sheet{background:var(--panel);min-height:100%;padding:26px;border-radius:8px;box-shadow:0 3px 18px #1328420c}.preview-sheet h2{font-size:18px;margin-bottom:24px}
.preview-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px 14px}.preview-field{position:relative;padding:10px;text-align:left;border:1px solid transparent;border-radius:5px;cursor:grab;min-width:0}.preview-field.selected{border-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.04)}.preview-field-label{display:block;padding-right:26px;font-size:13px;font-weight:700}.preview-field-label>span{color:#e46565}.preview-input{display:flex;justify-content:space-between;gap:6px;margin-top:9px;border:1px solid var(--line);border-radius:4px;padding:9px;color:var(--muted);font-size:12px}
.visual-builder .visual-properties{position:absolute;right:0;top:64px;bottom:65px;width:320px;border-left:1px solid var(--line);padding:16px!important;overflow:auto}.visual-properties .builder-field-basics,.visual-properties .builder-field-relations{display:grid;grid-template-columns:1fr}.visual-properties .builder-field-card{padding:10px}.visual-properties .builder-help{display:none}.visual-properties .builder-fields-head{margin:12px 0}.visual-properties .builder-field-rules{gap:8px}
@media(max-width:1100px){.visual-workspace{grid-template-columns:150px minmax(0,1fr);margin-right:270px}.visual-builder .visual-properties{width:270px}.palette-grid,.preview-fields{grid-template-columns:1fr}.form-preview{padding:12px}.preview-sheet{padding:14px}}
</style>

<style scoped>
.preview-field-select{display:block;width:100%;text-align:left;cursor:grab}.preview-field-delete{position:absolute;right:4px;top:4px}
</style>
