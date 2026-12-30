<script setup>
import { useEditGroup } from '../../platform/designHistory'
const editGroup = useEditGroup()
import { uuid } from '../../platform/uuid.js'
import {listViews,configured} from '../../platform/forms/listViews'
import RecordCards from './RecordCards.vue'
import ScheduleView from './ScheduleView.vue'
import {recordExtensions} from '../../platform/plugins/registry'
import SummaryRule from './SummaryRule.vue'
import FieldLimits from './FieldLimits.vue'
import { showNotice } from '../../platform/feedback'
import { useConfirmation } from '../../platform/confirmation'
import { useRecordDeletion } from '../../platform/forms/confirmDeletion'
const confirmDeletion = useRecordDeletion()
const confirmUnsaved = useConfirmation()
import {translateUi as uiCopy} from "../../i18n"
import { nextTick, computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { isDiscardingPreview } from '../../platform/requestTransport'
import { recordActions, fieldControls } from '../../platform/plugins/registry'
import { VDialog } from 'vuetify/components'
import FormTemplatePicker from '../../platform/forms/FormTemplatePicker.vue'
import { saveTemplate, createFromTemplate } from '../../platform/forms/templateApi'
import PageHeader from '../../components/PageHeader.vue'
import { tooltipsEnabled } from '../../services/interfaceSettings'
import RecordArchive from '../../platform/forms/RecordArchive.vue'
import {initialValue} from '../../platform/forms/initialValues'
import {visibleFields as conditionalFields} from '../../platform/forms/conditions'
import ConditionEditor from '../../platform/forms/ConditionEditor.vue'
import InlineDetail from '../../platform/forms/InlineDetail.vue'
import SerialRule from './SerialRule.vue'
import NativeField from '../../platform/forms/NativeField.vue'
import ImportDialog from '../../platform/forms/ImportDialog.vue'
import DetailDialog from '../../platform/forms/DetailDialog.vue'
import SchemaUpgradeDialog from '../../platform/forms/SchemaUpgradeDialog.vue'
import FieldHistory from '../../platform/forms/FieldHistory.vue'
import { designDataChanges, canConvertField } from '../../platform/forms/designDataChanges'
import { postJson } from '../../api/http'
import QueryToolbar from '../../platform/forms/QueryToolbar.vue'
import FieldValue from '../../platform/forms/FieldValue.vue'
import FieldDisplay from '../../platform/forms/FieldDisplay.vue'
import RecordViewDialog from '../../platform/forms/RecordViewDialog.vue'
import RecordPanel from '../../platform/forms/RecordPanel.vue'
import FormLayout from '../../platform/forms/FormLayout.vue'
import { layoutControls, createLayoutControl, assignLayoutFields, placeLayoutControl, cleanLayout, completeLayout, placeLayoutField } from '../../platform/forms/formLayout'
import { fieldStyle, fieldWidths, fieldRows, placeField, swapRowFields } from '../../platform/forms/fieldLayout'
import '../../platform/forms/fieldLayout.css'
import { recordTitle } from '../../platform/forms/fieldDisplay'
import {queryRecords,batchUpdateRecords,batchDeleteRecords,fetchCapabilities,runRecordAction} from '../../platform/forms/dataApi'
import { fetchDictionaries } from '../../platform/directory/api'
import { exportCsv, exportXlsx } from '../../platform/jobs/api'
import { selectedProjectId, selectedProjectParams } from '../../services/projectState'
import { openAssistantWithPrompt } from '../../api/assistant'
import { fetchBusinessTables, fetchTrashSummary, saveBusinessTable, deleteBusinessTable, fetchBusinessRows, saveBusinessRow, deleteBusinessRow, fetchLinkedRecords, fetchReferenceOptions } from '../../api/businessTables'

const props = defineProps({ templateOnly: Boolean, embedded: Boolean, designer: Boolean, tableId: Number, columns: Array, views: Object, description: String, titleField: String, catalog: Object })
const emit = defineEmits(['changed','template-saved','template-cancel'])

const tables = ref([]), targets = ref([]), selectedId = ref(null), rows = ref([])
const dictionaries = ref([])
const loading = ref(false), busy = ref(false), error = ref(''), success = ref('')
const canEdit = ref(false)
const appPermissions=ref([])
const permissions=computed(()=>active.value?.permissions||appPermissions.value)
const querySpec=ref({}),selectedRows=ref([]),capabilities=ref({computed_fields:[],actions:[]}),batchOpen=ref(false),batchField=ref(null),batchValue=ref(null),batchClear=ref(false)
let querySequence=0, runtimeVersion, rowsController
async function refreshRows(){
  const current=generation
  let expected=querySequence+1
  loading.value=true
  error.value=''
  try {
    await loadRows(current)
    if(current===generation && expected===querySequence && !rows.value.length && page.value>1){
      page.value=cursorMode.value?page.value-1:Math.max(1,totalPages.value)
      expected++
      await loadRows(current)
    }
  } catch(cause) {
    if(current===generation && expected===querySequence)error.value=cause.message
  } finally {
    if(current===generation && expected===querySequence)loading.value=false
  }
}
const batchFields=computed(()=>active.value?.fields.filter(field=>!field.unique&&!field.lookup&&!capabilities.value.computed_fields.includes(field.key)&&!['json','attachment','member'].includes(field.type))||[])
const currentSelection=computed(()=>rows.value.filter(row=>selectedRows.value.includes(row.id)))
function toggleAll(value){selectedRows.value=value?rows.value.map(row=>row.id):[]}
function applyQuery(spec){
  querySpec.value=spec
  page.value=1
  cursorPages.value=['start']
  return refreshRows()
}
async function applyBatch(deleting=false){
 if(!currentSelection.value.length)return
 const table = active.value, selection = currentSelection.value
 if(deleting){
  if(!await confirmDeletion(table,selection.length) || table!==active.value || selection!==currentSelection.value)return
 }else if(!window.confirm(`修改当前页选中的 ${selection.length} 条记录？任一记录冲突或校验失败时整批回滚。`))return
 const current=generation;busy.value=true;error.value=''
 try{
  if(deleting)await batchDeleteRecords(active.value,currentSelection.value.map(({id,revision})=>({id,revision})))
  else await batchUpdateRecords(active.value,currentSelection.value.map(({id,revision})=>({id,revision,values:{[batchField.value]:batchClear.value?null:batchValue.value}})))
  if(current===generation){batchOpen.value=false;await refreshRows();success.value='批量操作已完成'}
 }catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}
}
async function executeAction(row,action){if(!window.confirm(`对这条记录执行“${action.label}”？`))return;const current=generation;busy.value=true;error.value='';try{await runRecordAction(active.value,row,action.id);if(current===generation){viewing.value=null;await refreshRows()}}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
const allowed=code=>!(code==='form.delete'&&active.value?.design_policy?.delete_locked)&&permissions.value.includes(code)&&(!active.value?.shared||(!['form.design','form.delete'].includes(code)&&(!code.startsWith('form.record.')||active.value.access==='write')))
const page = ref(1), totalPages = ref(1), total = ref(0)
const cursorMode=ref(false),cursorPages=ref(['start']),cursorMore=ref(false)
const schemaPurpose = ref('form'), templateLibraryOpen = ref(false), templateSelection = ref(null), templateFormName = ref(''), saveTemplateOpen = ref(false), templateName = ref(''), templateDescription = ref(''),includeRules=ref(false)
async function saveCurrentAsTemplate() {
  busy.value = true; dialogError.value = ''
  try {
    await saveTemplate(selectedProjectId.value, { name: templateName.value, description: templateDescription.value, include_rules:includeRules.value, source_table_id: active.value.id, source_revision: active.value.revision })
    saveTemplateOpen.value = false; success.value = '表单已保存为模板，可在其他应用中使用'
  } catch (cause) { dialogError.value = cause.message }
  finally { busy.value = false }
}
async function useTemplate() {
  if (!templateSelection.value?.ready) return
  busy.value = true; dialogError.value = ''
  try {
    const payload = await createFromTemplate(selectedProjectId.value, templateSelection.value, templateFormName.value)
    templateLibraryOpen.value = false; selectedId.value = payload.table.id; await loadCatalog(); emit('changed',payload.table.id)
  } catch (cause) { dialogError.value = cause.message }
  finally { busy.value = false }
}
const schemaOpen = ref(false), recordOpen = ref(false), linksOpen = ref(false), links = ref([])
const archiveOpen = ref(false), archiveRow = ref(null)
const trashOpen = ref(false), trashBusy = ref(false), trashSummary = ref(null)
const checkingTrash = ref(false)
const importOpen = ref(false)
const upgradeOpen = ref(false), historyPlan = ref(null), schemaBase = ref(null)
const fieldHistory = reactive({})
const storedSchema = computed(() => !!schemaBase.value?.hasStoredRows)
const schemaProtected=computed(()=>schemaPurpose.value!=='template'&&schema.id&&tables.value.find(table=>table.id===schema.id)?.design_policy?.schema_locked)
const lockedField = field => schemaProtected.value||storedSchema.value && originalFieldKeys.has(field.key)
const fillingField = field => !!fieldHistory[field.key]?.mode && fieldHistory[field.key].mode !== 'none'
const canEditHistory = computed(() => allowed('form.view') && allowed('form.record.edit'))
const schemaState = computed(() => JSON.stringify({schema, history:fieldHistory}))
const detailOpen = ref(false), detailRow = ref(null)
const viewing = ref(null)
const hasDetails = computed(() => tables.value.some(table => table.id !== active.value?.id && table.owner_project_id === active.value?.owner_project_id && table.fields.some(field => field.reference?.table === `custom:${active.value?.id}`)))
function showArchive(row) { archiveRow.value = row; archiveOpen.value = true }
async function changeRecycleBin(enabled) {
  if (enabled || !schemaBase.value?.recycleBinEnabled) {
    schema.recycleBinEnabled = enabled
    schema.emptyTrashVersion = null
    return
  }
  const base = schemaBase.value
  checkingTrash.value = true
  dialogError.value = ''
  try {
    const summary = await fetchTrashSummary(base.id)
    if (schemaOpen.value && base === schemaBase.value) trashSummary.value = summary
  } catch (cause) { if (base === schemaBase.value) dialogError.value = cause.message }
  finally { checkingTrash.value = false }
}
function disableRecycleBin(empty) {
  schema.emptyTrashVersion = empty ? trashSummary.value.version : null
  schema.recycleBinEnabled = false
  trashSummary.value = null
}
async function submitExport(format = 'csv') {
  const projectId = selectedProjectId.value
  busy.value = true; error.value = ''
  try {
    const key = uuid()
    const exportQuery=Object.fromEntries(Object.entries(querySpec.value).filter(([key])=>['filter','sort','fields'].includes(key)))
    await (format === 'xlsx' ? exportXlsx : exportCsv)(active.value.id, exportQuery, key, `导出 · ${active.value.name}`)
    if (projectId === selectedProjectId.value) success.value = '导出已提交，可在后台管理的任务中心查看进度和下载结果。'
  }
  catch (cause) { if (projectId === selectedProjectId.value) error.value = cause.message }
  finally { busy.value = false }
}
const selectedLayout=ref(null)
function addLayout(type){const node=createLayoutControl(type);schema.layout=[...completeLayout(schema.layout,schema.fields),node];selectedLayout.value=node.id}
function selectLayout(id){selectedLayout.value=id;if(id?.startsWith('field:'))selectedField.value=schema.fields.findIndex(field=>`field:${field.key}`===id)}
function dropLayoutField({key,id,page}){
 if(busy.value)return
 const dragged=fieldDrag.value
 if(!schema.fields.some(field=>field.key===key)&&dragged?.key===key)schema.fields.push({...dragged})
 const node=schema.layout.find(item=>item.id===id)
 if(node&&schema.fields.some(field=>field.key===key)&&['columns','tabs'].includes(node.type)){const keys=node.type==='tabs'?node.pages[page??0].fields:node.fields;schema.layout=assignLayoutFields(schema.layout,schema.fields,id,[...keys.filter(item=>item!==key),key],page??0)}
 endFieldDrag()
}
function editLayout({id,patch}){schema.layout=completeLayout(schema.layout,schema.fields).map(node=>node.id===id?{...node,...patch}:node)}
function removeLayout(id){schema.layout=completeLayout(schema.layout,schema.fields).filter(node=>node.id!==id);selectedLayout.value=null}
function placeLayout(spec){if(busy.value)return;const previous=new Set(completeLayout(schema.layout,schema.fields).map(node=>node.id));schema.layout=placeLayoutControl(schema.layout,schema.fields,spec);selectedLayout.value=spec.id||schema.layout.find(node=>!previous.has(node.id))?.id||null}
function startLayoutDrag(event,type){event.dataTransfer.effectAllowed='copy';event.dataTransfer.setData('application/erp-layout',type)}
function dragoverOnCanvas(event){if(['application/erp-layout','application/erp-layout-node'].some(type=>event.dataTransfer.types.includes(type)))event.preventDefault();else previewFieldDrop(event)}
function dropOnCanvas(event){const id=event.dataTransfer.getData('application/erp-layout-node');if(id){event.preventDefault();placeLayout({id});return}const type=event.dataTransfer.getData('application/erp-layout');if(type){event.preventDefault();if(!busy.value)addLayout(type);return}dropField(event)}
const selectedField=ref(0), fieldDrag=ref(null), fieldDrop=ref(null)
let dragGeometry=[],dragViewport=null
const renderedFields=computed(()=>fieldDrop.value?.fields||schema.fields)
const rowSwaps=computed(()=>new Map(fieldRows(schema.fields).filter(row=>row.length===2).map(([first,second])=>[first.key,second])))
function swapFields(first,second){
  if(busy.value||fieldDrag.value)return
  const selected=schema.fields[selectedField.value]?.key
  schema.fields=swapRowFields(schema.fields,first,second)
  const swap=key=>key===first?second:key===second?first:key
  schema.layout=(schema.layout||[]).map(node=>node.type==='field'?{...node,id:`field:${swap(node.key)}`,key:swap(node.key)}:node.type==='tabs'?{...node,pages:node.pages.map(page=>({...page,fields:page.fields.map(swap)}))}:node.fields?{...node,fields:node.fields.map(swap)}:node)
  selectedField.value=schema.fields.findIndex(field=>field.key===selected)
}
const hasSerial=computed(()=>schema.fields.some(field=>field.serial))
function paletteDefinition(id){
  if(id==='serial')return {type:'text',label:'流水号',required:!storedSchema.value,unique:true,serial:{prefix:'',date:'none',reset:'none',source:'',separator:'-',digits:4,start:1,step:1}}
  const control=fieldControls.value.find(item=>item.id===id)
  if(control)return {type:control.baseType,label:control.title,control:control.id,...JSON.parse(JSON.stringify(control.defaults||{})),...(control.defaultOptions?{control_options:JSON.parse(JSON.stringify(control.defaultOptions))}:{})}
  return {type:id,label:fieldTypes.find(item=>item.value===id)?.title||'新字段'}
}
function paletteField(id){if(schemaProtected.value)return;addField();Object.assign(schema.fields.at(-1),paletteDefinition(id));selectedField.value=schema.fields.length-1}
function setFieldControl(field,id){
  if(!id){delete field.control;delete field.control_options;return}
  const control=fieldControls.value.find(item=>item.id===id)
  field.control=id
  if(control?.defaultOptions)field.control_options=JSON.parse(JSON.stringify(control.defaultOptions));else delete field.control_options
}

function startFieldDrag(event,field){
  if(busy.value)return
  fieldDrag.value=field;fieldDrop.value=null
  const root=event.currentTarget.closest('.visual-builder'),canvas=root?.querySelector('.form-preview')
  dragGeometry=[...(root?.querySelectorAll('.preview-field')||[])].map(element=>({key:element.dataset.fieldKey,box:element.getBoundingClientRect()}))
  dragViewport=canvas?{canvas,top:canvas.getBoundingClientRect().top,left:canvas.getBoundingClientRect().left,scrollTop:canvas.scrollTop,scrollLeft:canvas.scrollLeft}:null
  event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/erp-field',field.key)
}
function startPaletteDrag(event,type){
  if(schemaProtected.value){event.preventDefault();return}
  let index=sequence+1
  while(schema.fields.some(field=>field.key===`field_${index}`))index++
  startFieldDrag(event,{key:`field_${index}`,required:false,unique:false,...paletteDefinition(type)})
  event.dataTransfer.effectAllowed='copy'
}
function endFieldDrag(){fieldDrag.value=null;fieldDrop.value=null;dragGeometry=[];dragViewport=null}
function previewFieldDrop(event,target=null){
  if(!fieldDrag.value||busy.value)return
  event.preventDefault();event.stopPropagation()
  let position='below',key=target?.key||schema.fields.at(-1)?.key
  const viewport=dragViewport,rect=viewport?.canvas.getBoundingClientRect()
  const x=event.clientX-(viewport?rect.left-viewport.left-(viewport.canvas.scrollLeft-viewport.scrollLeft):0)
  const y=event.clientY-(viewport?rect.top-viewport.top-(viewport.canvas.scrollTop-viewport.scrollTop):0)
  const hit=dragGeometry.find(({box})=>x>=box.left&&x<=box.right&&y>=box.top&&y<=box.bottom)
  if(hit)key=hit.key
  if(hit||target){
    const box=hit?.box||event.currentTarget.getBoundingClientRect(),localY=(hit?y:event.clientY)-box.top,edge=Math.min(14,box.height*.22)
    position=localY<edge?'above':localY>box.height-edge?'below':(hit?x:event.clientX)-box.left<box.width/2?'before':'after'
  }
  if(fieldDrag.value.key===key){fieldDrop.value=null;return}
  if(fieldDrop.value?.target===key&&fieldDrop.value.position===position)return
  const fields=placeField(schema.fields,fieldDrag.value,key,position)
  event.dataTransfer.dropEffect=fields?(schema.fields.some(field=>field.key===fieldDrag.value.key)?'move':'copy'):'none'
  fieldDrop.value=fields?{target:key,position,fields}:null
}
function dropField(event,target=null){
  if(!fieldDrag.value)return
  event.preventDefault();event.stopPropagation()
  if(!fieldDrop.value)previewFieldDrop(event,target)
  if(fieldDrop.value){
    const key=fieldDrag.value.key
    schema.layout=placeLayoutField(schema.layout,fieldDrop.value.fields,key,fieldDrop.value.target,fieldDrop.value.position)
    schema.fields=fieldDrop.value.fields
    selectedField.value=schema.fields.findIndex(field=>field.key===key)
  }
  endFieldDrag()
}
const schema = reactive({ id: null, name: '', fields: [], revision: null, layout: [] })
watch(()=>schema.fields.length, length=>{selectedField.value=Math.max(0,Math.min(selectedField.value,length-1))})
const record = reactive({ id: null, revision: null, values: {} })
const dialogError = ref(''), schemaSnapshot = ref(''), recordSnapshot = ref('')
let originalFieldKeys = new Set()
const referenceOptions = reactive({})
let generation = 0, sequence = 0
const referenceControllers = new Map(), searchTimers = new Map()
const active = computed(() => tables.value.find(table => table.id === selectedId.value))
const canUseTrash = computed(() => active.value?.recycleBinEnabled && allowed('form.view') && allowed('form.record.edit'))
watch([selectedId,canUseTrash], () => { trashOpen.value=false; trashBusy.value=false; archiveOpen.value=false })
watch(schemaOpen, open => { if (!open) trashSummary.value=null })
const recordCaption=computed(()=>recordTitle(active.value,{values:record.values},props.titleField))
const originalUniqueKeys = computed(() => new Set((active.value?.fields || []).filter(field => field.unique).map(field => field.key)))
function canRemoveField(field) {
  if(schemaProtected.value)return false
  return (!field.unique || !!field.serial) && !originalUniqueKeys.value.has(field.key)
    && !(originalFieldKeys.has(field.key) && active.value?.hasStoredRows)
    && !schema.fields.some(item => item.lookup?.source === field.key || item.serial?.source === field.key)
}
function removeField(index) {
  if (busy.value || !canRemoveField(schema.fields[index])) return
  schema.fields.splice(index, 1)
  if (index < selectedField.value) selectedField.value--
}
const treeField=computed(()=>active.value?.fields.find(f=>f.reference?.tree))
const ancestry=ref([])
function showChildren(row){
 const f=treeField.value,key=row.values[f.reference.field]
 ancestry.value.push({key,spec:querySpec.value})
 const old=querySpec.value
 applyQuery({...old,filter:{all:[ancestry.value[0].spec.filter||{},{field:f.key,op:'eq',value:key}]}})
}
function upLevel(){
 const saved=ancestry.value.pop()
 if(saved)applyQuery(saved.spec)
}
watch(selectedId,()=>ancestry.value=[])
const personal=ref([]),schedule=ref('list'),compact=ref(false),freeze=ref(false)
const enabledViews=computed(()=>listViews.filter(view=>configured(view,props.views?.[view.id],active.value?.fields||[])))
watch(schedule,()=>{selectedRows.value=[]})
watch(enabledViews,views=>{
 if(!views.some(view=>view.id===schedule.value))schedule.value='list'
},{flush:'sync'})
function saveDisplay(){
 if(!preferences.value)return
 try{localStorage.setItem(preferences.value+'.display',JSON.stringify({compact:compact.value,freeze:freeze.value}))}catch{error.value=uiCopy('浏览器无法保存列表偏好')}
}
// 只清理当前账号已停用的旧版查询缓存，保留列设置及其他账号的数据。
watch(()=>capabilities.value.actor_id,id=>{
 if(!id)return
 try{
  for(const key of Object.keys(localStorage)){
   const match=/^cms\.views\.(\d+)\.\d+\.\d+\.\d+$/.exec(key)
   if(match?.[1]===String(id))localStorage.removeItem(key)
  }
 }catch{/* 浏览器禁用存储时仍可查询 */}
},{immediate:true})
const preferences=computed(()=>capabilities.value.actor_id&&active.value?['cms.columns',capabilities.value.actor_id,selectedProjectId.value,active.value.id,active.value.revision].join('.'):'')
watch(preferences,key=>{
 schedule.value='list';personal.value=[];compact.value=false;freeze.value=false
 if(key)try{
  const options=JSON.parse(localStorage.getItem(key+'.display')||'{}')
  compact.value=options.compact===true;freeze.value=options.freeze===true
 }catch{}
 if(!key)return
 try{const keys=JSON.parse(localStorage.getItem(key)||'[]');if(Array.isArray(keys))personal.value=keys}catch{}
},{immediate:true})
function chooseColumns(keys){
 personal.value=keys||[]
 try{localStorage.setItem(preferences.value,JSON.stringify(personal.value))}catch{error.value=uiCopy('浏览器无法保存列表偏好')}
}
const visibleFields = computed(() => {
  if(!props.designer&&personal.value.length){
   const selected=personal.value.map(k=>active.value?.fields.find(f=>f.key===k)).filter(Boolean)
   if(selected.length)return selected
  }
  if (!props.columns?.length) return active.value?.fields || []
  const fields = props.columns.map(key => active.value?.fields.find(field => field.key === key)).filter(Boolean)
  return fields.length ? fields : active.value?.fields || []
})
const fieldTypes = [{title: '文本', value: 'text'}, {title: '数字', value: 'number'}, {title: '日期', value: 'date'}, {title: '是/否', value: 'boolean'}, ...[['整数','integer'],['金额','money'],['日期时间','datetime'],['枚举','enum'],['JSON','json'],['附件','attachment'],['人员','member'],['字典','dictionary']].map(([title,value]) => ({title,value}))]
const booleanItems = [{title: '是', value: true}, {title: '否', value: false}]
const targetItems = computed(() => targets.value.map(target => ({title: target.name, value: target.key})))
const uniqueFields = key => (targets.value.find(target => target.key === key)?.fields || []).filter(field => field.unique).map(field => ({title: field.label, value: field.key}))
const lookupSources = field => schema.fields.filter(item => item.reference && item.key !== field.key).map(item => ({title:item.label,value:item.key}))
const lookupFields = field => {
  const source = schema.fields.find(item => item.key === field.lookup?.source)
  return (targets.value.find(item => item.key === source?.reference?.table)?.fields || []).filter(item => item.type === field.type && !item.lookup).map(item => ({title:item.label,value:item.key}))
}
const hasLinks = computed(() => active.value?.fields.some(field => field.reference))
const shown = value => value === null || value === undefined ? '' : typeof value === 'boolean' ? value ? '是' : '否' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const undoDesign=ref([]),redoDesign=ref([])
let lastDesign=''
watch(()=>schemaOpen.value?schemaState.value:'',state=>{
 if(!state||state===lastDesign)return
 if(editGroup.begin())undoDesign.value=[...undoDesign.value.slice(-49),lastDesign]
 lastDesign=state;redoDesign.value=[]
})
function restoreDraft(definition){
 const state=JSON.stringify({schema:{...schema,...definition},history:{}})
 travelDesign([state],undoDesign.value);redoDesign.value=[]
}
function travelDesign(from,to){
 if(!from.length||busy.value)return
 editGroup.reset()
 to.push(schemaState.value)
 lastDesign=from.pop()
 const saved=JSON.parse(lastDesign)
 Object.assign(schema,saved.schema)
 for(const key of Object.keys(fieldHistory))delete fieldHistory[key]
 Object.assign(fieldHistory,saved.history)
 selectedLayout.value=null;selectedField.value=Math.max(0,Math.min(selectedField.value,schema.fields.length-1))
}
function designKeys(event){
 if(!schemaOpen.value||!(event.ctrlKey||event.metaKey)||event.key.toLowerCase()!=='z'||event.target.closest('input,textarea,[contenteditable=true]'))return
 event.preventDefault()
 if(event.shiftKey)travelDesign(redoDesign.value,undoDesign.value)
 else travelDesign(undoDesign.value,redoDesign.value)
}
const schemaDirty = () => schemaOpen.value && schemaState.value !== schemaSnapshot.value
const details=ref({}),recordSession=ref(0),formulaError=ref('')
const childRelations=computed(()=>tables.value.filter(t=>t.id!==schema.id&&!t.shared).flatMap(t=>t.fields.filter(f=>f.reference?.table===`custom:${schema.id}`).map(f=>({title:t.name+' · '+f.label,value:t.id+':'+f.key,table_id:t.id,field:f.key}))))
function bindDetail(node,value){
 const item=childRelations.value.find(i=>i.value===value)
 if(item)editLayout({id:node.id,patch:{table_id:item.table_id,field:item.field,summary:undefined}})
}
function updateDetail(id,value){if(value)details.value[id]=value;else delete details.value[id]}
const recordState=computed(()=>JSON.stringify({...record,values:Object.fromEntries(Object.entries(record.values).filter(([key])=>!capabilities.value.computed_fields.includes(key)))}))
const recordDirty = () => recordOpen.value && (recordState.value !== recordSnapshot.value||Object.keys(details.value).length>0)
watch([recordOpen,recordState],(_,__,cleanup)=>{
 if(!recordOpen.value||!capabilities.value.has_formulas)return
 const controller=new AbortController()
 const timer=setTimeout(async()=>{
  try{
   const data=await postJson(`/platform/data/tables/${active.value.id}/formula-preview/?${selectedProjectParams()}`,{values:record.values},{signal:controller.signal})
   if(!controller.signal.aborted){Object.assign(record.values,data.values);formulaError.value=''}
  }catch(e){if(!controller.signal.aborted)formulaError.value=e.message}
 },300)
 cleanup(()=>{clearTimeout(timer);controller.abort()})
})
const discard = async () => isDiscardingPreview() || !(schemaDirty() || recordDirty()) || await confirmUnsaved()

async function loadCatalog(useProvided = false) {
  rowsController?.abort()
  querySequence++
  if(cursorMode.value){cursorPages.value=['start'];page.value=1}
  if (!selectedProjectId.value) { loading.value=false; tables.value = []; targets.value = []; rows.value = []; return }
  const current = ++generation
  runtimeVersion=undefined
  loading.value = true; error.value = ''
  try {
    const [payload, choices] = await Promise.all([useProvided===true&&props.catalog?Promise.resolve(props.catalog):fetchBusinessTables({statistics:false}), fetchDictionaries()])
    if (current !== generation) return
    dictionaries.value = choices.dictionaries || []
    tables.value = payload.tables || []; targets.value = payload.targets || []; canEdit.value = payload.canEdit === true;appPermissions.value=payload.permissions||[]
    if (props.embedded) selectedId.value = props.tableId || null
    else if (!tables.value.some(table => table.id === selectedId.value)) selectedId.value = tables.value[0]?.id || null
    if (props.templateOnly) { if (!schemaOpen.value) editSchema(null,'template'); return }
    if (props.designer && active.value) editSchema(active.value)
    else await loadRows(current)
  } catch (cause) { if (current === generation) { error.value = cause.message; if (props.templateOnly) dialogError.value = cause.message } }
  finally { if (current === generation) loading.value = false }
}

async function loadRows(current = generation) {
  const sequence=++querySequence
  if (!selectedId.value) { rows.value = []; return }
  const tableId = selectedId.value
  const knownCount=active.value?.rowCount||0,useCursor=!props.designer&&knownCount>10000&&!querySpec.value.sort?.length
  const spec={...querySpec.value,page:page.value,...(useCursor?{cursor:cursorPages.value[page.value-1]||'start'}:{})}
  const live=active.value.fields.filter(f=>f.lookup?.live)
  const expand=[...new Set(live.map(f=>f.lookup.source))].map(field=>({field,fields:live.filter(f=>f.lookup.source===field).map(f=>f.lookup.field)}))
  rowsController?.abort()
  const controller=rowsController=new AbortController()
  let payload, runtime
  try {
    payload=await queryRecords(tableId,{...spec,system:true,expand},runtimeVersion,controller.signal)
    if(controller.signal.aborted || current!==generation)return
    runtime=payload.capabilities
    // Tutorial previews and older servers may expose capabilities separately.
    if(!payload.runtimeVersion)runtime=await fetchCapabilities(tableId)
  } catch(cause){
    if(controller.signal.aborted || current!==generation)return
    throw cause
  }
  if (sequence!==querySequence || current !== generation || tableId !== selectedId.value) return
  runtimeVersion=payload.runtimeVersion
  if(runtime)capabilities.value=runtime
  selectedRows.value=[]
  cursorMode.value=useCursor;cursorMore.value=!!payload.has_more
  if(useCursor){cursorPages.value[page.value]=payload.next_cursor;payload.table.rowCount=knownCount}
  rows.value = payload.rows; total.value = payload.total??knownCount; page.value = payload.page; totalPages.value = payload.totalPages??1
  const index = tables.value.findIndex(table => table.id === tableId)
  if (index >= 0) tables.value[index] = payload.table
}

async function selectTable(id) {
  if (busy.value || loading.value || !await discard()) return
  selectedId.value = id; page.value = 1;cursorPages.value=['start'];querySpec.value={};selectedRows.value=[]
  runtimeVersion=undefined
  await refreshRows()
}

async function changePage(next) {
  if (busy.value || loading.value) return
  page.value = next
  await refreshRows()
}

function addField() {
  if(schemaProtected.value)return
  selectedLayout.value=null
  let key
  do { key = `field_${++sequence}` } while (schema.fields.some(field => field.key === key))
  schema.fields.push({ key, label: '', type: 'text', required: false, unique: false })
  selectedField.value = schema.fields.length - 1
}
function canInitialize(field) {
  return !field.serial && !field.unique && !field.reference && !field.lookup && !field.control &&
    ['text','enum','integer','number','money','boolean','date','datetime'].includes(field.type)
}
function changeInitial(field,mode) {
  if(!mode)delete field.initial
  else field.initial=mode==='fixed'?{mode,value:null}:{mode}
}
function changeType(field) {
  delete field.limits
  delete field.initial;delete field.required_if;delete field.visible_if
  if(!['number','integer','money','date','datetime','member'].includes(field.type))delete field.query_index
  delete field.control
  delete field.control_options
  delete field.lookup
  if (['json','attachment'].includes(field.type)) { field.unique = false; delete field.reference }
  if (field.type === 'enum') field.options = []
  else delete field.options
  if (field.type !== 'dictionary') delete field.dictionary
}

function editSchema(table = null, purpose = 'form') {
  schemaPurpose.value = purpose
  schemaBase.value = table ? JSON.parse(JSON.stringify(table)) : null
  Object.keys(fieldHistory).forEach(key => delete fieldHistory[key])
  if(table?.shared){error.value='共享表单的字段与关联由所属应用管理';return}
  originalFieldKeys = new Set((table?.fields || []).map(field => field.key))
  Object.assign(schema, table ? JSON.parse(JSON.stringify(table)) : {id: null, name: '', revision: null, fields: [{key: 'code', label: '编号', type: 'text', required: true, unique: true}]})
  schema.recycleBinEnabled = table?.recycleBinEnabled === true
  schema.emptyTrashVersion = null
  schema.layout=JSON.parse(JSON.stringify(table?.layout||[]));selectedLayout.value=null
  dialogError.value = ''; schemaOpen.value = true; schemaSnapshot.value = schemaState.value;editGroup.reset();lastDesign=schemaSnapshot.value;undoDesign.value=[];redoDesign.value=[]
}

function linkField(field, key) {
  if (!key) { delete field.reference; return }
  const target = targets.value.find(target => target.key === key)
  const unique = target?.fields.find(item => item.unique)
  field.reference = {table: key, field: unique?.key || '',...(key==='custom:'+schema.id?{tree:true}:{})}
  if (unique) field.type = unique.type
}

function candidates(field){
 return targets.value.find(t=>t.key===field.reference?.table)?.fields.filter(f=>!f.control&&['text','enum','boolean','date','money','integer','number'].includes(f.type))||[]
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
    schema.layout=cleanLayout(schema.layout,schema.fields)
    for(const field of schema.fields){
      if(!canInitialize(field)&&field.type!=='member')delete field.initial
      if(field.required||field.reference||field.control||field.lookup||field.serial){delete field.required_if;delete field.visible_if}
    }
    if (schemaPurpose.value === 'template') {
      await saveTemplate(projectId,{name:schema.name,fields:schema.fields,presentation:{layout:schema.layout}})
      schemaOpen.value=false;success.value='模板已创建';emit('template-saved');if(!props.templateOnly)await loadCatalog();return
    }
    const changes = schema.id && schemaBase.value ? designDataChanges(schema, schemaBase.value, fieldHistory) : null
    if (changes) {
      const preview = await postJson(`/platform/data/tables/${schema.id}/upgrades/?${selectedProjectParams()}`, changes)
      if (projectId !== selectedProjectId.value) return
      historyPlan.value = preview.plan; upgradeOpen.value = true
      return
    }
    const payload = await saveBusinessTable(schema, schema.id)
    if (projectId !== selectedProjectId.value) return
    schemaOpen.value = false; selectedId.value = payload.table.id; page.value = 1
    success.value = payload.cleanupJobId ? '' : '表结构已保存'
    if (payload.cleanupJobId) showNotice('warning',uiCopy('清空任务已提交，完成后自动关闭回收站。可在任务中心查看进度。'))
    await loadCatalog()
    emit('changed', payload.table.id)
  } catch (cause) { dialogError.value = cause.message }
  finally { busy.value = false }
}

function convertField(field) {
  if (busy.value || !canEditHistory.value || !canConvertField(field)) return
  addField()
  const target = schema.fields.at(-1)
  Object.assign(target, {label: `${field.label}${uiCopy('（转换）')}`, type: field.type})
  for (const key of ['options', 'dictionary']) if (field[key]) target[key] = JSON.parse(JSON.stringify(field[key]))
  fieldHistory[target.key] = {mode:'copy', source:field.key}
  selectedField.value = schema.fields.length - 1
}
async function appliedHistory(result) {
  const id = schema.id
  if (!result.async) { schemaOpen.value = false; upgradeOpen.value = false }
  success.value = result.async ? '历史数据处理已提交，请在任务中心查看进度。' : '表单设计与历史数据已保存'
  await loadCatalog()
  emit('changed', id)
}
function showHistory() { historyPlan.value = null; upgradeOpen.value = true }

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
  details.value={};recordSession.value++;formulaError.value=''
  clearSearches()
  record.id = row?.id || null; record.revision = row?.revision || null
  record.values = Object.fromEntries(active.value.fields.map(field => {
    const value = row ? row.values[field.key] ?? null : initialValue(field,capabilities.value.actor_id)
    return [field.key, field.reference && value !== null ? String(value) : value]
  }))
  dialogError.value = ''; recordOpen.value = true; recordSnapshot.value = recordState.value
  active.value.fields.filter(field => field.reference).forEach(field => searchReference(field))
}

async function submitRecord() {
  const projectId = selectedProjectId.value
  busy.value = true; dialogError.value = ''
  try {
    const values = {...record.values}
    if (active.value.fields.some(field => field.type === 'json' && values[field.key] === undefined)) throw new Error(uiCopy('请先修正 JSON 字段格式'))
    active.value.fields.forEach(field => {
      if (field.reference && field.type === 'boolean' && ['true', 'false'].includes(values[field.key])) values[field.key] = values[field.key] === 'true'
    })
    const changes=Object.values(details.value)
    if(changes.length){
      if(changes.reduce((sum,g)=>sum+g.records.length,0)>500)throw Error(uiCopy('单次明细最多 500 条'))
      await postJson(`/platform/data/tables/${active.value.id}/master-detail/?${selectedProjectParams()}`,{master:{...record,values,schemaRevision:active.value.revision},details:changes})
    }else await saveBusinessRow(active.value, {...record, values})
    if (projectId !== selectedProjectId.value) return
    recordOpen.value = false; clearSearches(); success.value = '记录已保存'; await refreshRows()
  } catch (cause) {
    dialogError.value=cause.message
    const field=active.value.fields.filter(f=>cause.message.includes(f.label)).sort((a,b)=>b.label.length-a.label.length)[0]
    if(field){
      busy.value=false
      await nextTick()
      const target=document.querySelector('.builder-record-form [data-field-key="'+field.key+'"]')
      target?.scrollIntoView({block:'center'})
      target?.querySelector('input,textarea')?.focus({preventScroll:true})
    }
  }
  finally { busy.value = false }
}

async function removeRow(row) {
  const table = active.value
  if (!await confirmDeletion(table) || table !== active.value) return
  busy.value = true; error.value = ''
  try { await deleteBusinessRow(active.value, row); if(table===active.value)await refreshRows() }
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

async function closeDialog(kind) {
  if (kind==='schema' && props.templateOnly) { if(!await discard())return;schemaOpen.value=false;emit('template-cancel');return }
  if (busy.value || !await discard()) return
  if (kind === 'schema') schemaOpen.value = false
  else { recordOpen.value = false; clearSearches() }
}

watch(selectedProjectId, () => {
  querySpec.value={};selectedRows.value=[];batchOpen.value=false;capabilities.value={computed_fields:[],actions:[]}
  generation++; clearSearches(); upgradeOpen.value = false; historyPlan.value = null; schemaOpen.value = false; recordOpen.value = false; linksOpen.value = false
  selectedId.value = null; page.value = 1; rows.value = []; tables.value = []; targets.value = []; success.value = ''
  loadCatalog()
})
onBeforeRouteLeave(() => props.embedded ? true : discard())
function beforeUnload(event) { if (schemaDirty() || recordDirty()) { event.preventDefault(); event.returnValue = '' } }
onMounted(() => { if (props.templateOnly) editSchema(null,'template'); window.addEventListener('beforeunload', beforeUnload); window.addEventListener('pipecloud:tables-change', loadCatalog); loadCatalog(true) })
onBeforeUnmount(() => { generation++; rowsController?.abort(); clearSearches(); window.removeEventListener('beforeunload', beforeUnload); window.removeEventListener('pipecloud:tables-change', loadCatalog) })
defineExpose({ createForm: () => editSchema(), discard })
</script>

<template>
  <div v-show="!designer && !templateOnly" class="table-builder-page">
    <PageHeader v-if="!embedded" :title="$label(&quot;业务表单&quot;)" :description="$label(&quot;查询、填写和维护当前应用的数据。&quot;)">
      <template v-if="!trashOpen" #actions>
        <v-btn variant="tonal" color="secondary" prepend-icon="mdi-refresh" :disabled="busy || loading" @click="loadCatalog"> {{ $label("刷新") }} </v-btn>
        <v-btn v-if="canEdit&&allowed('form.ai')" variant="tonal" color="primary" prepend-icon="mdi-auto-fix" :disabled="busy || loading" @click="openAssistantWithPrompt('请帮我搭建一张独立业务表，先读取可关联的表和唯一键，再询问我的业务需求，生成建表草稿供我确认。')"> {{ $label("AI 辅助建表") }} </v-btn>
        <v-btn v-if="canEdit" variant="tonal" color="primary" @click="dialogError='';templateLibraryOpen=true"> {{ $label("模板库") }} </v-btn><v-btn v-if="canEdit" variant="tonal" @click="editSchema(null,'template')"> {{ $label("新建模板") }} </v-btn><v-btn v-if="canEdit" color="primary" prepend-icon="mdi-table-plus" :disabled="busy || loading" @click="editSchema()"> {{ $label("创建表") }} </v-btn>
      </template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}<v-btn variant="text" @click="loadCatalog"> {{ $label("重试") }} </v-btn></v-alert>
    <v-alert v-if="success" type="success" variant="tonal" closable class="mb-3" @click:close="success = ''">{{$label(success)}}</v-alert>
    <v-alert v-if="!selectedProjectId" type="info" variant="tonal"> {{ $label("请先选择项目，再创建或维护业务表。") }} </v-alert>
    <v-card v-else class="module-panel builder-panel" :loading="loading" elevation="0">
      <div class="section-head builder-section-head">
        <div class="builder-section-title"><h2>{{ trashOpen ? active?.name + ' · ' + $label('回收站') : embedded ? active?.name : $label("业务表") }}</h2><span v-if="!embedded" class="builder-count">{{ tables.length }} {{ $label("张表") }} </span></div>
        <v-btn v-if="trashOpen" variant="tonal" color="primary" prepend-icon="mdi-arrow-left" :disabled="trashBusy" @click="trashOpen=false">{{ $label('返回列表') }}</v-btn>
        <div v-if="active" v-show="!trashOpen" class="builder-actions">
          <QueryToolbar v-if="active&&!designer" :key="active.id" :table="active" :disabled="busy||loading" @query="value=>{ancestry=[];applyQuery(value)}">
            <template #view>
             <v-select v-if="enabledViews.length" v-model="schedule" class="view-picker" density="compact" hide-details
              :aria-label="$label('切换视图')" prepend-inner-icon="mdi-view-grid-outline"
              :items="[{title:$label('列表'),value:'list'},...enabledViews.map(v=>({title:$label(v.label),value:v.id}))]"/>
            </template>
            <template #default>
            <v-menu v-if="preferences" :close-on-content-click="false" location="bottom end">
             <template #activator="{props:menu}"><v-btn v-bind="menu" variant="text" icon="mdi-table-cog" :aria-label="$label('列表设置')" v-tooltip:top="$label('列表设置')"/></template>
             <v-sheet class="pa-4" width="360" max-width="92vw" rounded="lg">
              <h3 class="mb-4 text-subtitle-2">{{ $label('列表设置') }}</h3>
              <v-autocomplete :model-value="personal" @update:model-value="chooseColumns" multiple clearable :items="active.fields" item-title="label" item-value="key" chips closable-chips density="compact" hide-details :label="$label('个人显示列（清空恢复默认）')"/>
              <v-checkbox v-model="compact" class="mt-2" density="compact" hide-details :label="$label('紧凑行高')" @update:model-value="saveDisplay"/>
              <v-checkbox v-model="freeze" density="compact" hide-details :label="$label('冻结首个数据列')" @update:model-value="saveDisplay"/>
             </v-sheet>
            </v-menu>
            </template>
          </QueryToolbar>
          <v-btn v-if="allowed('form.record.create') && allowed('form.view')" variant="text" prepend-icon="mdi-upload-outline" :disabled="busy || loading" data-tour="import-records" @click="importOpen = true"> {{ $label("导入") }} </v-btn>
          <v-menu v-if="allowed('form.view')"><template #activator="{props:menuProps}"><v-btn v-bind="menuProps" variant="text" prepend-icon="mdi-download-outline" :disabled="busy || loading"> {{ $label("导出") }} </v-btn></template><v-list density="compact"><v-list-item :title="$label(&quot;导出 CSV&quot;)" @click="submitExport('csv')" /><v-list-item :title="$label(&quot;导出 XLSX&quot;)" @click="submitExport('xlsx')" /></v-list></v-menu>
          <v-btn v-if="canUseTrash" variant="text" prepend-icon="mdi-delete-restore" :disabled="busy || loading" @click="selectedRows=[];trashOpen=true"> {{ $label("回收站") }} </v-btn>
          <v-btn v-if="!embedded&&allowed('form.design')" variant="tonal" color="secondary" prepend-icon="mdi-table-edit" :disabled="busy || loading" @click="editSchema(active)"> {{ $label("设计字段与关联") }} </v-btn>
          <v-btn color="primary" prepend-icon="mdi-plus" :disabled="!allowed('form.record.create') || busy || loading" data-tour="create-record" @click="editRecord()"> {{ $label("新增记录") }} </v-btn>
          <v-btn v-if="!embedded&&allowed('form.delete')" icon="mdi-delete-outline" variant="text" color="error" :aria-label="$label(&quot;删除当前表&quot;)" :disabled="busy || loading" @click="removeTable" />
        </div>
      </div>
      <RecordArchive v-if="trashOpen && canUseTrash" mode="trash" :table="active" :can-delete="allowed('form.record.delete')" @busy="trashBusy=$event" @changed="refreshRows" />
      <template v-else>
      <p v-if="embedded && description" class="mb-4">{{ description }}</p>
      <div v-if="tables.length && !embedded" class="builder-table-picker">
        <div class="builder-control">
          <label for="builder-current-table"> {{ $label("当前业务表") }} </label>
          <v-select id="builder-current-table" :model-value="selectedId" :items="tables.map(table => ({title: table.name, value: table.id}))" :placeholder="$label(&quot;选择业务表&quot;)" :aria-label="$label(&quot;当前业务表&quot;)" variant="outlined" hide-details density="compact" :disabled="busy || loading" @update:model-value="selectTable" />
        </div>
        <div v-if="active" class="builder-table-summary">
          <span><v-icon size="16" icon="mdi-table-column" />{{ active.fields.length }} {{ $label("个字段") }} </span>
          <span><v-icon size="16" icon="mdi-format-list-numbered" />{{ total }} {{ $label("条记录") }} </span>
          <span><v-icon size="16" icon="mdi-key-outline" />{{ active.fields.filter(field => field.unique).map(field => field.label).join('、') }}</span>
        </div>
      </div>
      <v-btn v-if="ancestry.length" variant="text" @click="upLevel">{{ $label('返回上级') }} · {{ancestry.map(a=>a.key).join(' / ')}}</v-btn>
      <div v-if="active&&!designer&&selectedRows.length&&(allowed('form.record.edit')||allowed('form.record.delete'))" class="d-flex align-center ga-2 mb-3 flex-wrap"><span> {{ $label("当前页已选") }} {{selectedRows.length}} {{ $label("条") }} </span><v-btn v-if="allowed('form.record.edit')" variant="tonal" :disabled="busy||loading||!selectedRows.length||!batchFields.length" @click="batchField=null;batchValue=null;batchClear=false;batchOpen=true"> {{ $label("批量修改") }} </v-btn><v-btn v-if="allowed('form.record.delete')" variant="text" color="error" :disabled="busy||loading||!selectedRows.length" @click="applyBatch(true)"> {{ $label("批量删除") }} </v-btn></div>
      <RecordCards v-if="active&&!designer&&['cards','kanban','timeline'].includes(schedule)" :key="schedule" :options="views[schedule]" :mode="schedule" :table="active" :rows="rows" :fields="visibleFields" :title-field="titleField" @open="viewing=$event"/>
      <ScheduleView v-else-if="active&&schedule!=='list'&&!designer" :key="schedule" :options="views[schedule]" :mode="schedule" :rows="rows" :table="active" :title-field="titleField" @open="viewing=$event"/>
      <v-table v-else-if="active" fixed-header height="480" class="builder-records" :density="compact?'compact':'default'">
        <thead><tr>
          <th v-if="!designer&&(allowed('form.record.edit')||allowed('form.record.delete'))"><v-checkbox-btn :model-value="!!rows.length&&selectedRows.length===rows.length" :indeterminate="!!selectedRows.length&&selectedRows.length<rows.length" :aria-label="$label(&quot;选择当前页全部记录&quot;)" :disabled="busy||loading||!rows.length" @update:model-value="toggleAll"/></th>
          <th v-for="(field,col) in visibleFields" :key="field.key" :class="{pinned:freeze&&col===0}"><span class="builder-column-title">{{ field.label }}<v-icon v-if="field.unique" size="14" icon="mdi-key-outline" /><v-icon v-if="field.reference" size="14" icon="mdi-link-variant" /></span></th>
          <th v-if="capabilities.actions.length"> {{ $label("业务状态") }} </th>
          <th> {{ $label("操作") }} </th>
        </tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td v-if="!designer&&(allowed('form.record.edit')||allowed('form.record.delete'))"><v-checkbox-btn v-model="selectedRows" :value="row.id" :aria-label="$label(&quot;选择记录 {p0}&quot;,{p0:(row.id)})" :disabled="busy||loading"/></td>
            <td v-for="(field,col) in visibleFields" :key="field.key" :class="{pinned:freeze&&col===0}"><FieldDisplay :field="field" :row="row"/></td>
            <td v-if="capabilities.actions.length"><v-chip size="small">{{row.state}}</v-chip><v-btn v-for="action in capabilities.actions.filter(item=>item.from.includes(row.state)&&allowed('form.record.edit'))" :key="action.id" size="small" variant="text" :disabled="busy||loading" @click="executeAction(row,action)">{{action.label}}</v-btn></td>
            <td class="builder-row-actions"><v-btn v-if="treeField" variant="text" size="small" @click="showChildren(row)">{{ $label('查看下级') }}</v-btn><v-btn size="small" variant="text" color="primary" :disabled="busy||loading" data-tour="record-view" @click="viewing=row"> {{ $label("查看") }} </v-btn><v-btn v-if="hasDetails" size="small" variant="text" :disabled="busy || loading" @click="detailRow = row; detailOpen = true"> {{ $label("明细") }} </v-btn><component v-for="action in recordActions.filter(a=>!a.permission||allowed(a.permission))" :key="action.id" :is="action.component" :record="row" :table="active" :project-id="selectedProjectId" @changed="refreshRows"/><v-btn v-if="allowed('form.record.edit')" size="small" variant="text" color="primary" :disabled="busy || loading" @click="editRecord(row)"> {{ $label("编辑") }} </v-btn><v-btn v-if="hasLinks" size="small" variant="text" :disabled="busy || loading" @click="showLinks(row)"> {{ $label("查看关联") }} </v-btn><v-btn size="small" variant="text" :disabled="busy || loading" @click="showArchive(row)"> {{ $label("历史") }} </v-btn><v-btn v-if="allowed('form.record.delete')" size="small" variant="text" color="error" :disabled="busy || loading" @click="removeRow(row)"> {{ $label("删除") }} </v-btn></td>
          </tr>
          <tr v-if="!rows.length"><td :colspan="visibleFields.length+1+((!designer&&(allowed('form.record.edit')||allowed('form.record.delete')))?1:0)+(capabilities.actions.length?1:0)" class="builder-empty-row">{{allowed('form.record.create')?$label("暂无记录，点击“新增记录”开始填写。"):$label("暂无记录。")}}</td></tr>
        </tbody>
      </v-table>
      <div v-else class="builder-empty"><v-icon size="40" icon="mdi-table-plus" /><h3> {{ $label("创建第一张业务表") }} </h3><p> {{ $label("定义字段与唯一键，按需要关联现有表或其他自建表。") }} </p><v-btn variant="tonal" color="primary" :disabled="!canEdit || busy || loading" @click="editSchema()"> {{ $label("创建表") }} </v-btn></div>
      <div v-if="active" class="builder-pages"><template v-if="cursorMode"><span> {{ $label("连续浏览 · 第") }} {{page}} {{ $label("批 · 本批") }} {{rows.length}} {{ $label("条") }} </span><div><v-btn variant="text" :disabled="busy||loading||page===1" @click="changePage(page-1)"> {{ $label("上一批") }} </v-btn><v-btn variant="text" :disabled="busy||loading||!cursorMore" @click="changePage(page+1)"> {{ $label("下一批") }} </v-btn></div></template><template v-else><span> {{ $label("共") }} {{ total }} {{ $label("条记录") }} </span><v-pagination :model-value="page" :length="totalPages" :total-visible="5" :disabled="busy || loading" density="compact" @update:model-value="changePage" /></template></div>
      </template>
    </v-card>
  </div>

  <v-dialog v-model="templateLibraryOpen" max-width="720" scrollable :persistent="busy"><v-card class="form-template-dialog" :title="$label(&quot;表单模板库&quot;)"><v-card-text><v-alert v-if="dialogError" type="error" class="mb-3">{{ dialogError }}</v-alert><FormTemplatePicker v-if="templateLibraryOpen" v-model="templateSelection" :project-id="selectedProjectId" :disabled="busy" manage/><v-text-field v-model="templateFormName" :label="$label(&quot;新表单名称&quot;)" class="mt-4" :disabled="busy"/></v-card-text><v-card-actions><v-btn :disabled="busy" @click="templateLibraryOpen=false;editSchema(null,'template')"> {{ $label("新建模板") }} </v-btn><v-spacer/><v-btn :disabled="busy" @click="templateLibraryOpen=false"> {{ $label("关闭") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="!templateSelection?.ready || !templateFormName.trim()" @click="useTemplate"> {{ $label("从模板创建") }} </v-btn></v-card-actions></v-card></v-dialog>
  <v-dialog v-model="saveTemplateOpen" max-width="560" :persistent="busy"><v-card class="form-template-dialog" :title="$label(&quot;保存为表单模板&quot;)"><v-card-text><v-alert v-if="dialogError" type="error" class="mb-3">{{ dialogError }}</v-alert><div class="template-source-summary"><v-icon icon="mdi-file-document-outline" size="24"/><div><strong>{{active?.name}}</strong><span>{{active?.fields?.length || 0}} {{ $label("个字段 · 保存结构与显示设置") }} </span></div></div><v-text-field v-model="templateName" :label="$label(&quot;模板名称&quot;)" maxlength="120" :disabled="busy"/><v-checkbox v-model="includeRules" :label="$label('包含计算公式与校验规则')" :disabled="busy"/><v-textarea v-model="templateDescription"  :label="$label(&quot;模板说明&quot;)" maxlength="2000" :disabled="busy"/><p> {{ $label("保存已提交的字段和显示设置，供其他应用建表使用，不包含业务数据、审批流程和授权。请先保存当前设计的修改。") }} </p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="saveTemplateOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="!templateName.trim()" @click="saveCurrentAsTemplate"> {{ $label("保存模板") }} </v-btn></v-card-actions></v-card></v-dialog>
  <v-dialog v-model="archiveOpen" max-width="960" scrollable>
    <v-card><v-card-title class="d-flex align-center">{{ $label('修改历史') }} · {{ active?.name }}
      <v-spacer /><v-btn icon="mdi-close" variant="text" :aria-label="$label('关闭')" @click="archiveOpen=false" />
    </v-card-title><v-card-text><RecordArchive v-if="archiveOpen" :table="active" :row="archiveRow" mode="history" /></v-card-text></v-card>
  </v-dialog>
  <v-dialog :model-value="!!trashSummary" max-width="480" @update:model-value="value=>{if(!value)trashSummary=null}">
    <v-card v-if="trashSummary" :title="$label('关闭回收站？')">
      <v-card-text>
        {{ $label('回收站中有 {count} 条记录。保留后，重新启用回收站即可查看。',{count:trashSummary.count}) }}
        <p class="mt-2 text-medium-emphasis">{{ $label(trashSummary.canEmpty ? '选择清空后，保存设计时将永久删除这些记录，无法恢复。' : '没有删除记录权限，只能保留现有记录。') }}</p>
      </v-card-text>
      <v-card-actions class="flex-wrap">
        <v-btn @click="trashSummary=null">{{ $label('取消') }}</v-btn><v-spacer />
        <v-btn v-if="trashSummary.canEmpty" color="error" @click="disableRecycleBin(true)">{{ $label('清空回收站') }}</v-btn>
        <v-btn color="primary" variant="flat" @click="disableRecycleBin(false)">{{ $label('保留记录') }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
  <RecordViewDialog :actor-id="capabilities.actor_id" v-model="viewing" :table="active" :title-field="titleField">
   <template #actions="{row}"><v-btn v-for="action in capabilities.actions.filter(a=>a.from.includes(row.state)&&allowed('form.record.edit'))" :key="action.id" :disabled="busy" @click="executeAction(row,action)">{{action.label}}</v-btn></template>
  </RecordViewDialog>
  <v-dialog v-model="batchOpen" max-width="560" :persistent="busy"><v-card :title="$label(&quot;批量修改&quot;)"><v-card-text><v-alert v-if="error" type="error" class="mb-3">{{$label(error)}}</v-alert><p class="mb-3"> {{ $label("修改当前页选中的") }} {{selectedRows.length}} {{ $label("条记录，同一字段填写相同值。操作在一个事务中执行。") }} </p><v-select v-model="batchField" :items="batchFields" item-title="label" item-value="key" :label="$label(&quot;修改字段&quot;)" :disabled="busy" @update:model-value="batchValue=null"/><v-checkbox v-model="batchClear" :label="$label(&quot;清空该字段&quot;)" :disabled="busy"/><FieldValue v-if="batchField&&!batchClear" v-model="batchValue" :field="batchFields.find(field=>field.key===batchField)" :table="active" :label="$label(&quot;统一填写值&quot;)" :disabled="busy"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="batchOpen=false"> {{ $label("取消") }} </v-btn><v-btn :loading="busy" :disabled="!batchField" color="primary" @click="applyBatch(false)"> {{ $label("确认批量修改") }} </v-btn></v-card-actions></v-card></v-dialog>
  <ImportDialog v-model="importOpen" :table="active" />
  <SchemaUpgradeDialog v-model="upgradeOpen" :table="schemaBase" :plan="historyPlan" @applied="appliedHistory" />
  <DetailDialog v-model="detailOpen" :actor-id="capabilities.actor_id" :table="active" :row="detailRow" :tables="tables" :permissions="permissions" @changed="refreshRows" />
  <component :is="embedded && designer ? 'div' : VDialog" :model-value="schemaOpen" :persistent="busy" max-width="1080" scrollable @update:model-value="value => { if (!value) closeDialog('schema') }">
    <v-card v-if="schemaOpen" class="builder-dialog" @keydown="designKeys" :class="{'visual-builder':designer,'template-designer':schemaPurpose==='template'}" elevation="0">
      <div class="builder-dialog-head"><div><h2>{{ schemaPurpose === 'template' ? $label("设计表单模板") : schema.id ? $label("设计表结构") : $label("创建业务表") }}</h2><p> {{ $label("设置字段和键，让独立的业务表彼此关联。") }} </p></div><v-btn v-if="!designer || schemaPurpose==='template'" icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭表结构设计&quot;)" :disabled="busy" @click="closeDialog('schema')" /></div>
      <div v-if="designer" class="visual-workspace">
<aside class="control-palette"><h3 class="palette-heading">{{ $label('基础控件') }}<v-tooltip v-if="schemaProtected&&tooltipsEnabled" location="right" max-width="320" content-class="bg-amber-lighten-4 text-amber-darken-4"><template #activator="{props:tooltipProps}"><v-btn v-bind="tooltipProps" icon="mdi-alert-circle-outline" color="amber-darken-2" variant="text" size="x-small" :aria-label="$label('插件业务字段受保护，可调整显示名称和布局。')"/></template>{{ $label('插件业务字段受保护，可调整显示名称和布局。') }}</v-tooltip></h3><p class="palette-layout-hint">{{ $label('拖到字段左右侧并排，上下边缘换行') }}</p><div class="palette-grid"><button type="button" draggable="true" :disabled="busy||schemaProtected||hasSerial" @dragstart="startPaletteDrag($event,'serial')" @dragend="endFieldDrag" @click="paletteField('serial')"><v-icon size="18" icon="mdi-counter"/>{{ $label('流水号') }}</button><button v-for="type in fieldTypes" :key="type.value" type="button" draggable="true" :disabled="busy||schemaProtected" @dragstart="startPaletteDrag($event,type.value)" @dragend="endFieldDrag" @click="paletteField(type.value)"><v-icon size="18" :icon="type.value==='date'?'mdi-calendar':type.value==='boolean'?'mdi-toggle-switch-outline':'mdi-form-textbox'"/>{{ $label(type.title) }}</button></div><h3 class="mt-6">{{ $label('扩展控件') }}</h3><div class="palette-grid"><button v-for="control in fieldControls.filter(item=>!item.legacy)" :key="control.id" type="button" draggable="true" :disabled="busy||schemaProtected" @dragstart="startPaletteDrag($event,control.id)" @dragend="endFieldDrag" @click="paletteField(control.id)"><v-icon size="18" :icon="control.icon||'mdi-form-select'"/>{{ $label(control.title) }}</button></div><h3 class="mt-6">{{ $label('布局控件') }}</h3><div class="palette-grid"><button v-for="control in layoutControls.filter(c=>c.type!=='detail'||(schema.id&&schemaPurpose!=='template'&&!schemaProtected))" :key="control.type" type="button" draggable="true" @dragstart="startLayoutDrag($event,control.type)" :disabled="busy" @click="addLayout(control.type)"><v-icon size="18" :icon="control.icon"/>{{ $label(control.title) }}</button></div></aside>
<main class="form-preview" @dragover="dragoverOnCanvas($event)" @drop="dropOnCanvas($event)">
  <div class="preview-sheet"><h2>{{schema.name||$label("未命名表单")}}</h2>
    <FormLayout class="preview-fields" :layout="schema.layout" :fields="renderedFields" :selected="selectedLayout" :disabled="busy" design @edit-layout="editLayout" @place-layout="placeLayout" @remove-layout="removeLayout" @select-layout="selectLayout" @drop-field="dropLayoutField"><template #default="{field}">
      <div :key="field.key" :data-field-key="field.key" class="preview-field form-layout-field" :style="fieldStyle(field)" :class="{selected:!fieldDrag&&selectedField===schema.fields.findIndex(item=>item.key===field.key),'is-dragged':fieldDrag?.key===field.key,['drop-'+fieldDrop?.position]:fieldDrop?.target===field.key}" :draggable="!busy" @dragstart="startFieldDrag($event,field)" @dragend="endFieldDrag" @dragover="previewFieldDrop($event,field)" @drop="dropField($event,field)">
        <button type="button" class="preview-field-select" :disabled="busy" @click.stop="!fieldDrag&&(selectedField=schema.fields.findIndex(item=>item.key===field.key),selectedLayout=null)">
          <span class="preview-field-label">{{field.label||$label("未命名字段")}}<span v-if="field.required"> *</span></span>
          <div class="preview-input"><v-icon v-if="field.type==='boolean'" icon="mdi-checkbox-blank-outline" size="18"/><span>{{field.serial?$label('新增时自动生成流水号'):field.type==='boolean'?$label("是 / 否"):$label("请输入")}}</span><v-icon v-if="['enum','dictionary','date'].includes(field.type)" icon="mdi-chevron-down" size="18"/></div>
        </button>
        <v-btn v-if="!fieldDrag&&selectedField===schema.fields.findIndex(item=>item.key===field.key) && canRemoveField(field)" class="preview-field-delete" icon="mdi-delete-outline" size="x-small" variant="text" color="error" :aria-label="$label(&quot;删除字段 {p0}&quot;,{p0:(field.label || schema.fields.findIndex(item=>item.key===field.key) + 1)})" :disabled="busy" @click.stop="removeField(schema.fields.findIndex(item=>item.key===field.key))"/>
        <v-btn v-if="!fieldDrag&&rowSwaps.has(field.key)" class="field-swap" :ripple="false" icon="mdi-swap-horizontal" size="x-small" variant="text" color="primary" :aria-label="$label(&quot;交换字段 {p0} 和 {p1}&quot;,{p0:(field.label),p1:(rowSwaps.get(field.key).label)})" v-tooltip:bottom="$label(&quot;交换 {p0} 与 {p1}&quot;,{p0:(field.label),p1:(rowSwaps.get(field.key).label)})" :disabled="busy" draggable="false" @mousedown.stop @dragstart.stop.prevent @click.stop="swapFields(field.key,rowSwaps.get(field.key).key)"/>
      </div>
    </template>
    <template #detail="{node}">
     <v-select class="ma-3" :model-value="node.table_id+':'+node.field" :items="childRelations" :label="$label('内嵌子表')" :no-data-text="$label('请先在子表添加指向当前表单的关联字段')" :disabled="busy" @update:model-value="bindDetail(node,$event)"/>
     <SummaryRule v-if="node.table_id" :node="node" :fields="tables.find(t=>t.id===node.table_id)?.fields||[]" :disabled="busy" @change="patch=>editLayout({id:node.id,patch})"/>
    </template></FormLayout><p v-if="!schema.fields.length"> {{ $label("从左侧拖入控件开始设计") }} </p>
  </div>
</main>
</div>
<v-card-text class="builder-dialog-body" :class="{'visual-properties':designer}">
        <v-alert v-if="dialogError" type="error" variant="tonal" class="mb-3">{{ dialogError }}</v-alert>
        <v-alert v-if="success" type="success" variant="tonal" class="mb-3">{{ $label(success) }}</v-alert>
        <section class="builder-form-section">
          <div class="builder-control"><label for="builder-table-name">{{schemaPurpose==='template'?$label("模板名称"):$label("表名称")}} <span class="builder-required">*</span></label><v-text-field id="builder-table-name" v-model="schema.name" :placeholder="$label(&quot;例如：检测委托表&quot;)" :aria-label="schemaPurpose==='template'?$label(&quot;模板名称&quot;):$label(&quot;表名称&quot;)" variant="outlined" hide-details density="compact" :disabled="busy" /></div>
          <div v-if="schemaPurpose==='form'" class="mt-3">
            <v-switch :key="checkingTrash" :model-value="schema.recycleBinEnabled" :loading="checkingTrash" :disabled="busy || checkingTrash" hide-details color="primary" density="compact" inset :label="$label('启用回收站')" @update:model-value="changeRecycleBin" />
            <p class="text-caption" :class="schema.emptyTrashVersion?'text-error':'text-medium-emphasis'">{{ $label(schema.recycleBinEnabled ? '删除的记录可以从回收站恢复。' : schema.emptyTrashVersion ? '保存后将清空回收站，后续删除也无法恢复。' : '删除记录前需要确认，删除后无法恢复。') }}</p>
          </div>
        </section>
        <div class="builder-fields-head"><h3> {{ $label("字段设置") }} <span class="builder-count">{{ schema.fields.length }}</span></h3><v-btn size="small" variant="tonal" color="primary" prepend-icon="mdi-plus" :disabled="busy||schemaProtected" data-tour="add-field" @click="addField"> {{ $label("添加字段") }} </v-btn></div>
        <div class="builder-help"><v-icon size="18" icon="mdi-information-outline" /><span> {{ $label("至少设置一个必填的唯一键。已有记录的字段可修改显示名称，也可新增非必填字段。") }} </span></div>
        <section v-for="(field, index) in schema.fields" v-show="!designer || ((!selectedLayout || selectedLayout.startsWith('field:')) && index===selectedField)" :key="index" class="builder-field-card">
          <div class="builder-field-head">
            <div class="builder-field-heading"><span class="builder-field-number">{{ index + 1 }}</span><strong>{{ field.label || $label("未命名字段") }}</strong><span v-if="field.unique" class="builder-badge"><v-icon size="13" icon="mdi-key-outline" /> {{ $label("唯一键") }} </span><span v-if="field.reference" class="builder-badge"><v-icon size="13" icon="mdi-link-variant" /> {{ $label("关联字段") }} </span></div>
            <v-btn v-if="canRemoveField(field)" icon="mdi-delete-outline" size="small" variant="text" color="error" :aria-label="$label(&quot;删除字段 {p0}&quot;,{p0:(field.label || index + 1)})" :disabled="busy" @click="removeField(index)" />
          </div>
          <div class="builder-field-basics">
            <div class="builder-control"><label :for="`builder-label-${index}`"> {{ $label("字段名称") }} </label><v-text-field :id="`builder-label-${index}`" v-model="field.label" :placeholder="$label(&quot;例如：委托单号&quot;)" :aria-label="$label(&quot;字段 {p0} 名称&quot;,{p0:(index + 1)})" variant="outlined" hide-details density="compact" :disabled="busy" /></div>
            <div class="builder-control"><label :for="`builder-key-${index}`"> {{ $label("字段标识") }} </label><v-text-field :id="`builder-key-${index}`" v-model="field.key" :placeholder="$label(&quot;例如：order_code&quot;)" :aria-label="$label(&quot;字段 {p0} 标识&quot;,{p0:(index + 1)})" variant="outlined" hide-details density="compact" :disabled="busy || originalFieldKeys.has(field.key)" /></div>
            <div class="builder-control"><label :for="`builder-type-${index}`"> {{ $label("数据类型") }} </label><v-select :id="`builder-type-${index}`" v-model="field.type" :items="$uiOptions(fieldTypes)" :aria-label="$label(&quot;字段 {p0} 类型&quot;,{p0:(index + 1)})" variant="outlined" hide-details density="compact" :disabled="busy || !!field.serial || !!field.reference || lockedField(field)" @update:model-value="changeType(field)" /></div>
          </div>
          <div class="builder-field-rules">
            <v-checkbox v-if="['number','integer','money','date','datetime','member'].includes(field.type)" v-model="field.query_index" :label="$label(&quot;加速筛选与排序&quot;)" hide-details :disabled="busy||schemaProtected"/>
            <v-select :model-value="field.layout?.span||6" :items="$uiOptions(fieldWidths)" :label="$label(&quot;字段 {p0} 宽度&quot;,{p0:(index+1)})" density="compact" variant="outlined" hide-details :disabled="busy" @update:model-value="field.layout={...field.layout,span:$event}"/>
            <template v-if="!field.unique && !field.reference && !['attachment','member','json','dictionary'].includes(field.type)"><v-checkbox :model-value="!!field.lookup" :label="$label(&quot;从关联记录带入&quot;)" hide-details :disabled="busy || lockedField(field) || fillingField(field)" @update:model-value="value => value ? field.lookup = {source:'',field:''} : delete field.lookup" /><template v-if="field.lookup"><v-select v-model="field.lookup.source" :items="lookupSources(field)" :label="$label(&quot;来源关联字段&quot;)" :disabled="busy || lockedField(field)" @update:model-value="field.lookup.field = ''" /><v-select v-model="field.lookup.field" :items="lookupFields(field)" :label="$label(&quot;带入字段&quot;)" :disabled="busy || lockedField(field)" /><v-checkbox v-model="field.lookup.live" :disabled="busy||schemaProtected" :label="$label('列表和详情实时展示，统计仍使用保存值')"/><small> {{ $label("保存时按关联记录重新带入，手动填写不会覆盖联动结果。") }} </small></template></template>
            <v-combobox v-if="field.type === 'enum'" v-model="field.options" :label="$label(&quot;枚举选项&quot;)" multiple chips closable-chips variant="outlined" :disabled="busy||schemaProtected" />
            <v-select v-if="field.type === 'dictionary'" v-model="field.dictionary" :items="dictionaries.map(item => ({title:item.name,value:{scope:item.scope,code:item.code}}))" :label="$label(&quot;使用字典&quot;)" :disabled="busy || lockedField(field)" variant="outlined" />
            <v-select v-if="!field.serial" v-model="field.control" :items="fieldControls.filter(control=>control.baseType===field.type && (!control.legacy || control.id===field.control))" item-title="title" item-value="id" :label="$label(&quot;扩展控件&quot;)" clearable :disabled="busy||schemaProtected" @update:model-value="setFieldControl(field,$event)"/>
            <component v-if="fieldControls.find(control=>control.id===field.control)?.editorComponent" :is="fieldControls.find(control=>control.id===field.control).editorComponent" v-model="field.control_options" :field="field" :disabled="busy||schemaProtected"/>
            <div class="builder-check"><v-checkbox-btn :id="`builder-required-${index}`" v-model="field.required" :disabled="busy || !!field.serial || schemaProtected || storedSchema || fillingField(field)" :aria-label="$label(&quot;字段 {p0} 必填&quot;,{p0:(index + 1)})" color="primary" /><label :for="`builder-required-${index}`"> {{ $label("必填") }} </label></div>
            <div class="builder-check"><v-checkbox-btn :id="`builder-unique-${index}`" v-model="field.unique" :disabled="busy || !!field.serial || lockedField(field) || fillingField(field) || originalUniqueKeys.has(field.key)" :aria-label="$label(&quot;字段 {p0} 唯一键&quot;,{p0:(index + 1)})" color="primary" /><label :for="`builder-unique-${index}`"> {{ $label("唯一键") }} </label></div>
            <span class="builder-rule-hint"> {{ $label("唯一键用于定位记录，其他表可通过此键挂接。") }} </span>
          </div>
          <v-checkbox v-if="!schemaProtected && !storedSchema && field.type==='text' && !field.reference && !field.control && !field.lookup && !schemaBase?.fields.some(f=>f.key===field.key&&f.serial) && (!hasSerial||field.serial)" :model-value="!!field.serial" :disabled="busy" :label="$label('流水号')" hide-details @update:model-value="value=>value?Object.assign(field,{limits:undefined},paletteDefinition('serial'),{label:field.label}):delete field.serial"/>
          <ConditionEditor v-if="!schemaProtected&&!field.required&&!field.serial&&!field.control&&!field.lookup&&!field.reference&&!['member','attachment','json','dictionary'].includes(field.type)" :field="field" :fields="schema.fields" :disabled="busy"/>
          <v-checkbox v-if="field.type==='member'&&!field.lookup&&!field.reference&&!schemaProtected" :model-value="field.initial?.mode==='actor'" :label="$label('默认当前用户')" @update:model-value="changeInitial(field,$event?'actor':'')"/>
          <div v-if="canInitialize(field)&&!schemaProtected" class="my-3">
            <v-select :model-value="field.initial?.mode||''" :label="$label('新建默认值')" :disabled="busy" :items="[{title:$label('无'),value:''},{title:$label('固定值'),value:'fixed'},...(field.type==='date'?[{title:$label('当天日期'),value:'today'}]:field.type==='datetime'?[{title:$label('当前时间'),value:'now'}]:[])]" @update:model-value="changeInitial(field,$event)"/>
            <FieldValue v-if="field.initial?.mode==='fixed'" v-model="field.initial.value" :field="field" :label="$label('默认值')" :disabled="busy"/>
          </div>
          <FieldLimits v-if="!field.serial&&!field.control&&['text','number','integer','money'].includes(field.type)" :field="field" :disabled="busy||schemaProtected"/>
          <SerialRule v-if="field.serial" :field="field" :fields="schema.fields" :saved="!!schemaBase?.fields.some(f=>f.key===field.key&&f.serial)" :disabled="busy||schemaProtected"/>
          <FieldHistory v-if="!field.serial&&!schemaProtected&&schemaPurpose!=='template'" v-model="fieldHistory[field.key]" :field="field" :table="schemaBase" :original="originalFieldKeys.has(field.key)" :stored="storedSchema" :disabled="busy||schemaProtected" :can-edit-records="canEditHistory" @convert="convertField(field)"/>
          <template v-if="field.reference?.table.startsWith('custom:')">
           <v-select clearable :model-value="field.reference.candidate?.field" :items="candidates(field)" item-title="label" item-value="key" :label="$label('候选项筛选字段（仅限制建议）')" :disabled="busy||schemaProtected" @update:model-value="key=>key?field.reference.candidate={field:key,value:null}:delete field.reference.candidate"/>
           <FieldValue v-if="field.reference.candidate" v-model="field.reference.candidate.value" :field="candidates(field).find(f=>f.key===field.reference.candidate.field)" :disabled="busy||schemaProtected" :label="$label('等于')"/>
          </template>
          <div v-if="!field.serial" class="builder-field-relations">
            <div class="builder-control"><label :for="`builder-target-${index}`"> {{ $label("关联目标表") }} <span class="builder-optional"> {{ $label("可选") }} </span></label><v-select :id="`builder-target-${index}`" :model-value="field.reference?.table || null" :items="targetItems" :placeholder="$label(&quot;不关联其他表&quot;)" clearable :aria-label="$label(&quot;字段 {p0} 关联目标表&quot;,{p0:(index + 1)})" variant="outlined" hide-details density="compact" :disabled="busy || lockedField(field) || fillingField(field)" @update:model-value="linkField(field, $event)" /></div>
            <div class="builder-control"><label :for="`builder-target-key-${index}`"> {{ $label("目标唯一键") }} </label><v-select :id="`builder-target-key-${index}`" :model-value="field.reference?.field || null" :items="field.reference ? uniqueFields(field.reference.table) : []" :placeholder="$label(&quot;先选择目标表&quot;)" :aria-label="$label(&quot;字段 {p0} 目标唯一键&quot;,{p0:(index + 1)})" variant="outlined" hide-details density="compact" :disabled="busy || lockedField(field) || !field.reference" @update:model-value="chooseKey(field, $event)" /></div>
          </div>
        </section>
        <v-btn variant="text" color="primary" prepend-icon="mdi-plus" :disabled="busy||schemaProtected" @click="addField"> {{ $label("继续添加字段") }} </v-btn>
      </v-card-text>
      <v-card-actions class="builder-dialog-actions">
       <template v-if="schema.id&&!schemaProtected&&schemaPurpose==='form'"><component v-for="tool in recordExtensions" :key="tool.id+schema.id" :is="tool.component" design :table="schema" :disabled="busy" @restore="restoreDraft"/></template>
       <v-btn icon="mdi-undo"  size="small" variant="text" :disabled="busy||!undoDesign.length" :aria-label="$label('撤销')" v-tooltip:top="$label('撤销')" @click="travelDesign(undoDesign,redoDesign)"/>
       <v-btn icon="mdi-redo" size="small" variant="text" :disabled="busy||!redoDesign.length" :aria-label="$label('重做')" v-tooltip:top="$label('重做')" @click="travelDesign(redoDesign,undoDesign)"/>
       <v-btn v-if="schema.id && schemaPurpose!=='template'" variant="text" :disabled="busy || schemaDirty()" @click="showHistory">{{ $label("历史数据处理记录") }}</v-btn><v-btn v-if="canEdit" variant="text" :disabled="busy" @click="dialogError=''; templateLibraryOpen=true"> {{ $label("模板库") }} </v-btn><v-btn v-if="canEdit && schemaPurpose!=='template'" variant="text" :disabled="busy" @click="editSchema(null,'template')"> {{ $label("新建模板") }} </v-btn><v-btn v-if="schemaPurpose!=='template' && active && !active.shared && allowed('form.design')" variant="text" :disabled="busy" @click="templateName=active.name+'模板';templateDescription='';dialogError='';saveTemplateOpen=true"> {{ $label("保存为模板") }} </v-btn><span>{{ schema.fields.length }} {{ $label("个字段") }} </span><v-spacer /><v-btn v-if="!designer" variant="text" :disabled="busy" @click="closeDialog('schema')"> {{ $label("取消") }} </v-btn><v-btn color="primary" variant="flat" :loading="busy" data-tour="save-schema" :disabled="checkingTrash" @click="submitSchema">{{ schemaPurpose === 'template' ? $label("保存模板") : $label("保存表结构") }}</v-btn></v-card-actions>
    </v-card>
  </component>

  <RecordPanel :model-value="recordOpen" :persistent="busy" @update:model-value="value => { if (!value) closeDialog('record') }">
    <v-card class="builder-dialog record-editor-card" elevation="0">
      <div data-tour="record-editor" class="builder-dialog-head"><div><h2>{{ active?.name }} · {{ record.id ? $label("编辑记录") : $label("新增记录") }}</h2><p>{{ recordCaption || $label("按表单设计填写业务资料") }}</p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭记录填写&quot;)" :disabled="busy" @click="closeDialog('record')" /></div>
      <v-card-text class="builder-dialog-body">
        <v-alert v-if="dialogError" type="error" variant="tonal" class="mb-3">{{ dialogError }}</v-alert>
        <v-alert v-if="formulaError" type="warning">{{formulaError}}</v-alert>
        <FormLayout class="builder-record-form" :layout="active?.layout" :fields="conditionalFields(active?.fields||[],record.values)">
          <template #detail="{node}"><InlineDetail v-if="recordOpen" :key="recordSession+':'+node.id" :node="node" :table="tables.find(t=>t.id===node.table_id)" :master="active" :row-id="record.id" :actor-id="capabilities.actor_id" :disabled="busy" @change="updateDetail(node.id,$event)" @busy="busy=$event"/></template>
          <template #default="{field}">
          <div :key="field.key" class="builder-control form-layout-field" :data-field-key="field.key" :style="fieldStyle(field)">
            <label :for="`builder-value-${field.key}`">{{ field.label }} <span v-if="field.required" class="builder-required">*</span><v-icon v-if="field.unique" size="14" icon="mdi-key-outline" /></label>
            <v-text-field v-if="field.serial" :model-value="record.values[field.key]" :placeholder="record.id?'—':$label('新增时自动生成流水号')" :aria-label="field.label" readonly variant="outlined" density="compact" hide-details/>
            <v-combobox v-else-if="field.reference" :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :items="referenceOptions[field.key] || []" :return-object="false" :placeholder="$label(&quot;搜索或输入目标键值&quot;)" :aria-label="field.label" variant="outlined" density="compact" hide-details clearable :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" @update:search="searchReference(field, $event)" />
            <component v-else-if="field.control && fieldControls.some(c=>c.id===field.control)" :is="fieldControls.find(c=>c.id===field.control).component" v-model="record.values[field.key]" :field="field" :table="active" :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" @busy="busy=$event"/>
            <NativeField v-else-if="['date','integer','money','datetime','enum','json','attachment','member','dictionary'].includes(field.type)" v-model="record.values[field.key]" :field="field" :table="active" :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" @busy="busy = $event" />
            <v-select v-else-if="field.type === 'boolean'" :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :items="$uiOptions(booleanItems)" :placeholder="$label(&quot;请选择&quot;)" :aria-label="field.label" variant="outlined" density="compact" hide-details clearable :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" />
            <v-text-field v-else :id="`builder-value-${field.key}`" v-model="record.values[field.key]" :type="field.type === 'number' ? 'number' : 'text'" :placeholder="$label(&quot;填写{p0}&quot;,{p0:(field.label)})" :aria-label="field.label" variant="outlined" density="compact" hide-details :disabled="busy || !!field.lookup || capabilities.computed_fields.includes(field.key)" />
            <small v-if="field.reference" class="builder-input-hint"><v-icon size="13" icon="mdi-link-variant" /> {{ $label("关联至") }} {{ targets.find(target => target.key === field.reference.table)?.name || $label("目标表") }}</small>
          </div>
        </template></FormLayout>
      </v-card-text>
      <v-card-actions class="builder-dialog-actions"><v-spacer /><v-btn variant="text" :disabled="busy" @click="closeDialog('record')"> {{ $label("取消") }} </v-btn><v-btn color="primary" variant="flat" :loading="busy" data-tour="save-record" @click="submitRecord"> {{ $label("保存记录") }} </v-btn></v-card-actions>
    </v-card>
  </RecordPanel>

  <v-dialog v-model="linksOpen" max-width="900" scrollable>
    <v-card class="builder-dialog" elevation="0">
      <div class="builder-dialog-head"><div><h2> {{ $label("挂接的记录") }} </h2><p> {{ $label("按关联键查看目标表中的当前数据。") }} </p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭关联记录&quot;)" @click="linksOpen = false" /></div>
      <v-card-text class="builder-dialog-body"><div v-if="!links.length" class="builder-empty"><v-icon size="32" icon="mdi-link-variant-off" /><p> {{ $label("此记录尚未填写关联键。") }} </p></div>
        <section v-for="(link, index) in links" :key="index" class="builder-link-card"><div class="builder-link-heading"><strong>{{ link.field }} → {{ link.table || $label("目标表") }}</strong><span class="builder-badge">{{ link.key }}</span></div><v-alert v-if="link.error" type="warning" variant="tonal">{{ link.error }}</v-alert><dl v-else class="builder-linked"><template v-for="(value, label) in link.values" :key="label"><dt>{{ label }}</dt><dd>{{ shown(value) || '—' }}</dd></template></dl></section>
      </v-card-text><v-card-actions class="builder-dialog-actions"><v-spacer /><v-btn variant="tonal" color="secondary" @click="linksOpen = false"> {{ $label("关闭") }} </v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.form-preview{position:relative}.palette-layout-hint{font-size:11px;line-height:1.6;color:var(--muted);margin:0 0 12px}.preview-field.is-dragged{border:1.5px dashed rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.06);opacity:.65}.preview-field.drop-before:after,.preview-field.drop-after:after{content:'';position:absolute;top:4px;bottom:4px;width:3px;border-radius:3px;background:rgb(var(--v-theme-primary));pointer-events:none}.preview-field.drop-before:after{left:-9px}.preview-field.drop-after:after{right:-9px}.preview-field.drop-above:after,.preview-field.drop-below:after{content:'';position:absolute;left:0;right:0;height:3px;border-radius:3px;background:rgb(var(--v-theme-primary));pointer-events:none}.preview-field.drop-above:after{top:-8px}.preview-field.drop-below:after{bottom:-8px}
.builder-panel { min-width: 0; }
.builder-section-head, .builder-actions, .builder-section-title, .builder-field-heading, .builder-link-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.builder-section-head { justify-content: space-between; }
.builder-count, .builder-table-summary, .builder-optional, .builder-rule-hint, .builder-input-hint { color: var(--muted); font-size: 12px; }
.builder-count { font-weight: 400; }
.view-picker{width:148px;min-width:120px}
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
.builder-records .pinned{position:sticky;left:0;background:var(--panel);z-index:1;box-shadow:1px 0 var(--line)}
.builder-records th.pinned{z-index:4}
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
.builder-record-form { display: grid; grid-template-columns:repeat(12,minmax(0,1fr)); gap:24px 20px; }.record-editor-card .builder-dialog-body{padding:28px!important}.record-editor-card .builder-control>label{font-weight:500}.builder-field-rules>.v-select{flex:1 1 100%;min-width:0}.builder-input-hint { line-height: 1.6; }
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
.control-palette{padding:18px 12px;border-right:1px solid var(--line);overflow:auto}.control-palette h3{font-size:14px;margin-bottom:18px}.palette-heading{display:flex;align-items:center;justify-content:space-between;gap:4px}
.palette-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.palette-grid button{display:flex;align-items:center;gap:5px;border:1px solid var(--line);border-radius:6px;padding:10px 5px;font-size:12px;text-align:left;background:var(--panel)}
.form-preview{padding:22px;background:var(--panel-soft);overflow:auto;min-width:0}.preview-sheet{background:var(--panel);min-height:100%;padding:26px;border-radius:8px;box-shadow:0 3px 18px #1328420c}.preview-sheet h2{font-size:18px;margin-bottom:24px}
.preview-fields{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:20px 14px}.preview-field{position:relative;padding:10px;text-align:left;border:1px solid transparent;border-radius:5px;cursor:grab;min-width:0}.preview-field.selected{border-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.04)}.preview-field-label{display:block;padding-right:26px;font-size:13px;font-weight:700}.preview-field-label>span{color:rgb(var(--v-theme-error))}.preview-input{display:flex;justify-content:space-between;gap:6px;margin-top:9px;border:1px solid var(--line);border-radius:4px;padding:9px;color:var(--muted);font-size:12px}
.visual-builder .visual-properties{position:absolute;right:0;top:64px;bottom:65px;width:320px;border-left:1px solid var(--line);padding:16px!important;overflow:auto}.visual-properties .builder-field-basics,.visual-properties .builder-field-relations{display:grid;grid-template-columns:1fr}.visual-properties .builder-field-card{padding:10px}.visual-properties .builder-help{display:none}.visual-properties .builder-fields-head{margin:12px 0}.visual-properties .builder-field-rules{gap:8px}
@media(max-width:1100px){.visual-workspace{grid-template-columns:150px minmax(0,1fr);margin-right:270px}.visual-builder .visual-properties{width:270px}.palette-grid{grid-template-columns:1fr}.form-preview{padding:12px}.preview-sheet{padding:14px}}
</style>

<style scoped>
.field-swap :deep(.v-btn__overlay){opacity:0!important}.field-swap{position:absolute;right:-20px;top:calc(50% - 12px);width:24px!important;height:24px!important;z-index:1;border:0;background:transparent!important;border-radius:7px!important}@media(max-width:600px){.field-swap{display:none}}.preview-field-select{display:block;width:100%;text-align:left;cursor:grab}.preview-field-delete{position:absolute;right:4px;top:4px}
</style>

<style scoped>
.form-template-dialog{border:1px solid var(--line);background:var(--panel)}.form-template-dialog :deep(.v-card-text){}.form-template-dialog p{font-size:12px;line-height:1.8;color:var(--muted)}.template-source-summary{display:flex;align-items:center;gap:12px;padding:16px;margin-bottom:24px;border:1px solid rgba(var(--v-theme-primary),.15);background:rgba(var(--v-theme-primary),.035);border-radius:12px;color:rgb(var(--v-theme-primary))}.template-source-summary div{display:grid;gap:5px}.template-source-summary strong{font-size:14px;font-weight:600}.template-source-summary span{font-size:12px;color:var(--muted)}.template-designer{border:1px solid var(--line)}.template-designer .builder-dialog-head{border-top:4px solid rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.025);padding:22px 24px}.template-designer .builder-dialog-head h2{font-size:20px}.template-designer .builder-field-card{border-radius:12px}.builder-dialog-actions{flex-wrap:wrap;row-gap:8px}@media(max-width:600px){.template-source-summary{padding:12px}}
</style>
