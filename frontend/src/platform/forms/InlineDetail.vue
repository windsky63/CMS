<script setup>
import { useRecordDeletion } from './confirmDeletion'
const confirmDeletion = useRecordDeletion()
import {computed,ref,watch} from 'vue'
import {fetchReferenceOptions} from '../../api/businessTables'
import {requestJson} from '../../api/http'
import {selectedProjectParams} from '../../services/projectState'
import {visibleFields} from './conditions'
import {initialValues} from './initialValues'
import {parseCells,decimalTotal} from './pasteRows'
import FieldValue from './FieldValue.vue'
import NativeField from './NativeField.vue'
const props=defineProps({node:Object,table:Object,master:Object,rowId:Number,actorId:Number,disabled:Boolean})
const emit=defineEmits(['change','busy'])
const rows=ref([]),removed=ref([]),error=ref(''),loading=ref(false),total=ref(0),computedKeys=ref([])
const fields=computed(()=>props.table?.fields.filter(f=>f.key!==props.node.field)||[])
const locked=computed(()=>props.disabled||loading.value||total.value>500||!!error.value||props.table?.access==='read')
const allowed=op=>props.table?.permissions?.includes('form.record.'+op)
const paste=ref(''),pasteError=ref(''),widths=ref({})
let version=0
watch(()=>[props.table?.id,props.rowId,props.node.field],async()=>{
 const current=++version
 paste.value='';pasteError.value='';widths.value={}
 rows.value=[];removed.value=[];error.value='';total.value=0
 if(!props.table)return
 loading.value=true
 try{
  const params=selectedProjectParams({row_id:props.rowId,child_table_id:props.table.id,field:props.node.field})
  const [caps,data]=await Promise.all([requestJson(`/platform/data/tables/${props.table.id}/capabilities/?${selectedProjectParams()}`),props.rowId?requestJson(`/platform/data/tables/${props.master.id}/master-detail/?${params}`):null])
  if(current!==version)return
  computedKeys.value=caps.computed_fields
  total.value=data?.total||0
  rows.value=(data?.rows||[]).map(r=>({...r,before:JSON.stringify(r.values)}))
 }catch(e){if(current===version)error.value=e.message}
 finally{if(current===version)loading.value=false}
},{immediate:true})

const linkFields=computed(()=>fields.value.filter(f=>f.reference&&!computedKeys.value.includes(f.key)))
const picker=ref(null),choices=ref([]),selection=ref([])
let searchSeq=0
async function search(text){
 const field=linkFields.value.find(f=>f.key===picker.value)
 const seq=++searchSeq
 if(!field)return
 try{
  const data=await fetchReferenceOptions(field.reference,text||'')
  if(seq===searchSeq)choices.value=data.options
 }catch(e){if(seq===searchSeq)pasteError.value=e.message}
}
function fill(){
 const field=linkFields.value.find(f=>f.key===picker.value)
 const existing=new Set(rows.value.map(r=>String(r.values[field.key])))
 const next=selection.value.filter(v=>!existing.has(String(v)))
 if(next.length+rows.value.length+removed.value.length>500){pasteError.value='明细超过 500 行';return}
 rows.value.push(...next.map(v=>({values:{...initialValues(fields.value,props.actorId),[field.key]:field.type==='boolean'?v==='true':v}})))
 selection.value=[];pasteError.value=''
}
const writable=computed(()=>fields.value.filter(f=>!f.serial&&!f.lookup&&!computedKeys.value.includes(f.key)&&!f.control&&!['member','json','attachment'].includes(f.type)))
const sums=computed(()=>fields.value.filter(f=>['number','integer','money'].includes(f.type)))
function append(){
 try{
  const data=parseCells(paste.value,writable.value,500-rows.value.length-removed.value.length)
  rows.value.push(...data.map(cells=>({values:{...initialValues(fields.value,props.actorId),...cells}})))
  paste.value='';pasteError.value=''
 }catch(e){pasteError.value=e.message}
}
async function remove(index){
 const original = rows.value[index]
 if(original.id && (!await confirmDeletion(props.table,1,true) || original !== rows.value[index])) return
 const [row]=rows.value.splice(index,1)
 if(row.id)removed.value.push({id:row.id,revision:row.revision,delete:true})
}
watch([rows,removed],()=>{
 const records=rows.value.filter(r=>!r.id||JSON.stringify(r.values)!==r.before).map(({id,revision,values})=>({id,revision,values}))
 records.push(...removed.value)
 emit('change',records.length?{table_id:props.table.id,field:props.node.field,schemaRevision:props.table.revision,records}:null)
},{deep:true})
</script>
<template>
 <div class="inline-detail">
  <h4>{{table?.name||$label('子表不可用')}} · {{rows.length}}</h4>
  <v-progress-linear v-if="loading" indeterminate/>
  <v-alert v-if="error" type="error">{{error}}</v-alert>
  <v-alert v-if="total>500" type="warning">{{ $label('此主记录超过 500 条明细，请进入子表筛选维护。本窗口只读显示前 500 条。') }}</v-alert>
  <details v-if="allowed('create')&&linkFields.length&&!locked">
   <summary>{{ $label('关联多选填充明细') }}</summary>
   <v-select v-model="picker" :items="linkFields" item-title="label" item-value="key" :label="$label('关联字段')" @update:model-value="selection=[];choices=[];search('')"/>
   <v-autocomplete v-if="picker" v-model="selection" multiple chips :items="choices" :label="$label('选择关联记录')" @update:search="search"/>
   <v-btn :disabled="!selection.length" @click="fill">{{ $label('追加明细') }}</v-btn>
   <v-alert v-if="pasteError" type="error">{{pasteError}}</v-alert>
  </details>
  <details v-if="allowed('create')&&writable.length&&!locked">
   <summary>{{ $label('粘贴多行') }}</summary>
   <p>{{writable.map(f=>f.label).join(' → ')}}</p>
   <v-textarea v-model="paste" rows="3" :label="$label('从表格粘贴，不含表头')" :error-messages="pasteError"/>
   <v-btn :disabled="!paste.trim()" variant="tonal" @click="append">{{ $label('追加明细') }}</v-btn>
  </details>
  <details v-if="fields.length"><summary>{{ $label('列宽') }}</summary>
   <v-slider v-for="field in fields" :key="field.key" v-model="widths[field.key]" :label="field.label" min="120" max="480" step="10" thumb-label/>
  </details>
  <div v-for="(row,index) in rows" :key="row.id||'new'+index" class="detail-line">
   <span>{{index+1}}</span>
   <div v-for="field in visibleFields(fields,row.values)" :key="field.key" :style="{flexBasis:(widths[field.key]||150)+'px'}">
    <small>{{field.label}}{{field.required?' *':''}}</small>
    <NativeField v-if="['json','attachment'].includes(field.type)" v-model="row.values[field.key]" :table="table" :field="field" :disabled="locked||!allowed(row.id?'edit':'create')" @busy="emit('busy',$event)"/>
    <FieldValue v-else v-model="row.values[field.key]" :table="table" :field="field" :disabled="locked||!allowed(row.id?'edit':'create')||!!field.serial||!!field.lookup||computedKeys.includes(field.key)"/>
   </div>
   <v-btn v-if="!row.id||allowed('delete')" :disabled="locked" icon="mdi-delete-outline" variant="text" size="small" :aria-label="$label('删除此明细')" @click="remove(index)"/>
  </div>
  <div v-if="rows.length&&sums.length&&total<=500" class="d-flex flex-wrap ga-4 py-2"><b>{{$label('合计')}}</b><span v-for="field in sums" :key="field.key">{{field.label}} · {{decimalTotal(rows,field.key)}}</span></div>
  <v-btn v-if="allowed('create')" :disabled="locked||rows.length+removed.length>=500" variant="text" prepend-icon="mdi-plus" @click="rows.push({values:initialValues(fields,actorId)})">{{ $label('添加明细') }}</v-btn>
 </div>
</template>
<style scoped>
.inline-detail{min-width:0;overflow:auto}.detail-line{display:flex;gap:10px;align-items:center;border-bottom:1px solid var(--line);padding:8px 0}.detail-line>div{flex:1 0 150px}.detail-line :deep(.v-field-label){display:none}
@media(max-width:700px){.detail-line{display:grid;grid-template-columns:1fr}}
</style>
