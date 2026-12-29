<script setup>
import FileUpload from '../files/FileUpload.vue'
import ImportHistory from './ImportHistory.vue'
import { computed, ref, watch } from 'vue'
import { uploadFile, downloadUrl } from '../files/api'
import { postJson } from '../../api/http'
import { selectedProjectParams, selectedProjectId } from '../../services/projectState'
const props = defineProps({ table: Object })
const open = defineModel()
const file = ref(null), fileId = ref(null), headers = ref([]), sample = ref([]), total = ref(0), mapping = ref({}), key = ref(null), mode = ref('error'), result = ref(null), busy = ref(false), error = ref(''), done = ref(false)
const bulk = ref(false), step = ref(1), tab = ref('import'), job = ref(null), templateBusy = ref(false)
const steps = ['上传文件','预览数据','校验数据','导入数据']
const uniqueFields = computed(() => (props.table?.fields || []).filter(field => field.required && field.unique && !field.serial))
const writableFields = computed(() => (props.table?.fields || []).filter(field => !field.lookup && !field.serial))
const canUpdate = computed(() => props.table?.permissions?.includes('form.record.edit'))
const selectedMapping = computed(() => Object.fromEntries(Object.entries(mapping.value).filter(([,value]) => value)))
const mappingError = computed(() => {
  const values = Object.values(selectedMapping.value)
  if (values.length !== new Set(values).size) return '同一个目标字段不能映射多次'
  if (uniqueFields.value.length && (!key.value || !values.includes(key.value))) return '请选择已映射的必填唯一键'
  return ''
})
const path = suffix => `/platform/jobs/${suffix}?${selectedProjectParams()}`
let generation = 0
function resetFile() { fileId.value=null;headers.value=[];sample.value=[];total.value=0;mapping.value={};result.value=null;step.value=1;error.value='' }
watch(file,resetFile)
watch(bulk,() => {headers.value=[];sample.value=[];result.value=null;step.value=1})
watch(open, value => {
  generation++
  if (value) { file.value=null;resetFile();key.value=uniqueFields.value[0]?.key || null;mode.value='error';bulk.value=false;done.value=false;step.value=1;tab.value='import';job.value=null }
  else busy.value=false
})
watch([selectedProjectId,() => props.table?.id], () => { generation++;open.value=false })
async function run(operation) {
  const current=generation;busy.value=true;error.value=''
  try{await operation(current)}catch(cause){if(current===generation)error.value=cause.message}
  finally{if(current===generation)busy.value=false}
}
function upload() { run(async current => {
  if (!file.value) return
  if (!fileId.value) { const data=await uploadFile(file.value,{tableId:props.table.id});if(current!==generation)return;fileId.value=data.file.id }
  const preview=await postJson(path('imports/inspect/'),{table_id:props.table.id,file_id:fileId.value,bulk:bulk.value})
  if(current!==generation)return
  headers.value=preview.headers;sample.value=preview.sample;total.value=preview.total
  const used=new Set()
  mapping.value=Object.fromEntries(headers.value.map(header=>{const field=writableFields.value.find(field=>(field.label===header || field.key===header)&&!used.has(field.key));if(field)used.add(field.key);return [header,field?.key || null]}))
  result.value=null;step.value=2
}) }
function invalidate() { result.value=null }
function preflight() {
  if(mappingError.value){error.value=mappingError.value;return}
  run(async current=>{
    const data=await postJson(path('imports/inspect/'),{table_id:props.table.id,file_id:fileId.value,bulk:bulk.value,mapping:selectedMapping.value,key:key.value,mode:mode.value})
    if(current!==generation)return
    result.value=data
    if(data.async){done.value=true;step.value=4}else step.value=3
  })
}
function submit() { run(async current=>{
  if(!result.value?.token)return
  const response=await postJson(path(''),{kind:'platform.import_records',payload:{token:result.value.token},key:result.value.token.slice(-80),title:`导入 · ${props.table.name}`})
  if(current===generation){job.value=response.job;done.value=true;step.value=4}
}) }
async function template() {
  const fields=writableFields.value
  templateBusy.value=true;error.value=''
  try{
    const {default:ExcelJS}=await import('exceljs'),workbook=new ExcelJS.Workbook(),sheet=workbook.addWorksheet('Data')
    sheet.addRow(fields.map(field=>field.label))
    fields.forEach((field,index)=>{sheet.getColumn(index+1).width=24;sheet.getCell(1,index+1).font={bold:true};sheet.getColumn(index+1).numFmt='@'})
    const blob=new Blob([await workbook.xlsx.writeBuffer()],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),url=URL.createObjectURL(blob),link=document.createElement('a')
    link.href=url;link.download=`${props.table.name}.xlsx`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }catch(cause){error.value=cause.message}finally{templateBusy.value=false}
}
function setMode(value){mode.value=value;result.value=null}
</script>
<template>
  <v-dialog v-model="open" max-width="1180" scrollable :persistent="busy || templateBusy" class="record-import-dialog">
    <v-card class="import-wizard">
      <header class="import-heading"><div><h2>{{ $label('导入记录') }}</h2><p>{{ table?.name }}</p></div><v-tabs v-model="tab" :disabled="busy"><v-tab value="import" :disabled="busy">{{ $label('导入数据') }}</v-tab><v-tab value="history" :disabled="busy">{{ $label('导入记录') }}</v-tab></v-tabs><v-btn icon="mdi-close" variant="text" :aria-label="$label('关闭导入弹窗')" :disabled="busy || templateBusy" @click="open=false"/></header>
      <div v-if="tab==='import'" class="import-progress"><ol class="import-steps" :aria-label="$label('导入步骤')"><li v-for="(label,index) in steps" :key="label" :class="{active:step===index+1,completed:step>index+1}" :aria-current="step===index+1?'step':undefined"><span>{{ step>index+1?'✓':index+1 }}</span>{{ $label(label) }}</li></ol></div>
      <v-card-text>
        <ImportHistory v-if="tab==='history'"/>
        <template v-else>
          <v-alert v-if="error" type="error" variant="tonal" class="mb-4" role="alert">{{ $label(error) }}</v-alert>
          <template v-if="step===1">
            <section class="import-section"><h3>{{ $label('选择导入方式') }}</h3><div class="import-modes">
              <button type="button" :class="{chosen:mode!=='update'}" :aria-pressed="mode!=='update'" :disabled="busy" @click="setMode('error')"><v-icon icon="mdi-file-plus-outline"/><span>{{ $label('添加新数据') }}<small>{{ $label('按唯一键检查重复记录') }}</small></span><v-icon v-if="mode!=='update'" icon="mdi-check-circle" size="18"/></button>
              <button type="button" :class="{chosen:mode==='update'}" :aria-pressed="mode==='update'" :disabled="busy || !canUpdate || !uniqueFields.length" @click="setMode('update')"><v-icon icon="mdi-sync"/><span>{{ $label('新增或更新数据') }}<small>{{ $label('匹配唯一键后更新，未匹配则新增') }}</small></span><v-icon v-if="mode==='update'" icon="mdi-check-circle" size="18"/></button>
            </div><p v-if="!canUpdate" class="import-note">{{ $label('更新已有数据需要编辑记录权限。') }}</p>
            <v-checkbox density="compact" v-model="bulk" :label="$label('后台预检与分批导入（最多 10000 行）')" :disabled="busy" hide-details/>
            <p class="import-note">{{ bulk ? $label('每 100 行提交一批，失败保留已完成批次，可在任务中心继续处理。') : $label('普通导入最多 500 行；校验通过后确认提交，执行失败时整批回滚。') }}</p></section>
            <section class="import-section"><div class="import-section-heading"><h3>{{ $label('选择文件') }}</h3><v-btn variant="text" color="primary" prepend-icon="mdi-download-outline" :loading="templateBusy" :disabled="busy" @click="template">{{ $label('下载标准模板') }}</v-btn></div>
              <FileUpload data-tour="import-file" v-model="file" class="import-file-picker" :label="$label('选择导入文件')" accept=".csv,.xlsx" :hint="$label('支持 UTF-8 CSV、XLSX 第一张工作表；首行为列名，最多 80 列。')" :disabled="busy"/>
            </section>
            <section class="import-section import-note"><h3>{{ $label('导入规则') }}</h3><p>{{ $label('请保留模板中的列名。日期使用 YYYY-MM-DD，日期时间需包含时区；编号和带前导零的内容请按文本填写，公式先转换为值。') }}</p><p>{{ $label('预览与校验不会保存业务记录。重复处理遵循所选唯一键，回收站中占用的唯一键不能覆盖。') }}</p></section>
          </template>
          <template v-else-if="step===2">
            <section class="import-section"><h3>{{ $label('预览数据与字段映射') }}</h3><p class="import-note">{{ file?.name }} · {{ $label('共 {rows} 行、{columns} 列，预览前 {sample} 行。',{rows:total,columns:headers.length,sample:sample.length}) }}</p>
              <div class="import-preview"><v-table density="compact"><thead><tr><th v-for="header in headers" :key="header">{{ header }}</th></tr></thead><tbody><tr v-for="(row,index) in sample" :key="index"><td v-for="(value,column) in row" :key="column">{{ value }}</td></tr></tbody></v-table></div>
            </section>
            <section class="import-section"><h3>{{ $label('确认字段对应关系') }}</h3><div class="import-mapping"><div v-for="header in headers" :key="header" class="import-mapping-row"><strong>{{ header }}</strong><v-icon icon="mdi-arrow-right" size="18"/><v-select v-model="mapping[header]" :items="writableFields.map(field=>({...field,props:{disabled:Object.entries(mapping).some(([column,value])=>column!==header && value===field.key)}}))" item-title="label" item-value="key" :label="$label('目标字段（留空忽略）')" clearable hide-details density="compact" :disabled="busy" @update:model-value="invalidate"/></div></div>
              <p v-if="!uniqueFields.length" class="import-note">{{ $label('新增时自动生成流水号') }}</p><div v-else class="import-options"><v-select v-model="key" :items="uniqueFields" item-title="label" item-value="key" :label="$label('匹配唯一键')" :disabled="busy" hide-details @update:model-value="invalidate"/><v-select v-if="mode!=='update'" v-model="mode" :items="[{title:$label('重复时报错'),value:'error'},{title:$label('跳过已有记录'),value:'skip'}]" :label="$label('重复处理')" :disabled="busy" hide-details @update:model-value="invalidate"/></div>
              <p v-if="mappingError" class="import-note">{{ $label(mappingError) }}</p><p v-if="mode==='update'" class="import-note">{{ $label('只更新映射字段，未映射的原字段保留。') }}</p>
            </section>
          </template>
          <template v-else-if="step===3">
            <section class="import-section"><h3>{{ result?.token ? $label('数据校验通过') : $label('请修正以下问题后重新校验') }}</h3>
              <div class="import-counts"><div><strong>{{ result?.created || 0 }}</strong><span>{{ $label('新增') }}</span></div><div><strong>{{ result?.updated || 0 }}</strong><span>{{ $label('更新') }}</span></div><div><strong>{{ result?.skipped || 0 }}</strong><span>{{ $label('跳过') }}</span></div><div><strong>{{ result?.errors?.length || 0 }}</strong><span>{{ $label('错误') }}</span></div></div>
              <v-alert v-if="result?.token" type="success" variant="tonal">{{ $label('预检通过，30 分钟内有效。执行前仍会检查权限、表结构与记录版本；任一行失败整批回滚。') }}</v-alert>
              <template v-else><v-btn v-if="result?.error_file" :href="downloadUrl(result.error_file.id,result.error_file.version)" variant="tonal" class="mb-3">{{ $label('下载错误报告') }}</v-btn><v-table><thead><tr><th>{{ $label('原文件行号') }}</th><th>{{ $label('错误说明') }}</th></tr></thead><tbody><tr v-for="entry in result?.errors" :key="entry.row"><td>{{ entry.row }}</td><td>{{ $label(entry.error) }}</td></tr></tbody></v-table></template>
              <p class="import-note">{{ $label('以上为校验结果，尚未写入业务记录。') }}</p>
            </section>
          </template>
          <section v-else class="import-complete"><v-icon icon="mdi-check-circle-outline" color="success" size="56"/><h3>{{ $label('任务已提交') }}</h3><p>{{ result?.async ? $label('后台预检已提交，请在任务中心查看结果，通过后点击确认分批导入。') : $label('导入已提交，请到后台管理的任务中心查看执行结果。') }}</p><p v-if="job">{{ $label('任务') }} #{{ job.id }}</p><v-btn variant="tonal" color="primary" :to="`/management/tasks?project_id=${selectedProjectId}`">{{ $label('前往任务中心') }}</v-btn></section>
        </template>
      </v-card-text>
      <v-card-actions><span v-if="tab==='import' && step<4" class="import-footer-note">{{ $label('校验通过后确认导入，提交结果在任务中心查看。') }}</span><v-spacer/><v-btn :disabled="busy || templateBusy" @click="open=false">{{ $label('关闭') }}</v-btn><template v-if="tab==='import' && !done"><v-btn v-if="step>1" variant="text" :disabled="busy" @click="step--">{{ $label('上一步') }}</v-btn><v-btn v-if="step===1" variant="flat" color="primary" :disabled="!file || templateBusy" :loading="busy" data-tour="read-import" @click="upload">{{ $label('读取文件') }}</v-btn><v-btn v-else-if="step===2" variant="flat" color="primary" :disabled="!!mappingError" :loading="busy" data-tour="preflight-import" @click="preflight">{{ $label('预检') }}</v-btn><v-btn v-else-if="result?.token" variant="flat" color="primary" :loading="busy" data-tour="confirm-import" @click="submit">{{ $label('确认导入') }}</v-btn><v-btn v-else variant="tonal" color="primary" :disabled="busy" @click="step=1">{{ $label('更换文件') }}</v-btn></template></v-card-actions>
    </v-card>
  </v-dialog>
</template>
<style scoped>
.import-heading{flex-shrink:0;display:flex;align-items:center;gap:24px;padding:14px 24px;border-bottom:1px solid var(--line)}.import-heading>div{min-width:150px}.import-heading h2{font-size:18px;margin:0}.import-heading p{margin:4px 0 0;font-size:12px;color:var(--muted)}.import-heading .v-tabs{margin:auto}.import-heading>.v-btn{flex:none}
.import-progress{flex-shrink:0;padding:18px 24px 0;border-bottom:1px solid var(--line)}.import-steps{display:flex;justify-content:center;gap:32px;list-style:none;padding:0 0 18px;margin:0}.import-steps li{display:flex;align-items:center;gap:9px;color:var(--muted);font-size:14px;white-space:nowrap}.import-steps li>span{display:grid;place-items:center;width:28px;height:28px;border:1px solid var(--line);border-radius:50%}.import-steps .active{color:var(--text);font-weight:600}.import-steps .active>span,.import-steps .completed>span{background:rgb(var(--v-theme-primary));border-color:rgb(var(--v-theme-primary));color:rgb(var(--v-theme-on-primary))}
.import-section{margin:0 0 24px}.import-section h3{border-left:3px solid rgb(var(--v-theme-primary));padding-left:9px;font-size:14px;margin:0 0 16px}.import-section-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:12px}.import-section-heading h3{margin:0}
.import-modes{display:flex;gap:14px;flex-wrap:wrap}.import-modes button{display:flex;align-items:center;gap:12px;text-align:left;min-width:240px;padding:18px;border:1px solid transparent;border-radius:8px;background:var(--panel-soft);color:var(--text);font:inherit;cursor:pointer}.import-modes button.chosen{border-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.06)}.import-modes small{display:block;color:var(--muted);font-size:12px;margin-top:5px}.import-modes button:disabled{opacity:.55;cursor:default}.import-note{font-size:12px;color:var(--muted);line-height:1.8;margin:12px 0}
.import-file-picker :deep(.upload-dropzone){min-height:160px;justify-content:center}.import-file-picker :deep(.upload-copy){flex:0 1 auto;display:block}.import-file-picker :deep(.upload-copy p){margin-top:8px}.import-file-picker{margin-bottom:0}
.import-preview{overflow:auto;border:1px solid var(--line);border-radius:8px;max-height:250px}.import-preview :deep(th),.import-preview :deep(td){white-space:nowrap;max-width:320px;overflow:hidden;text-overflow:ellipsis}.import-mapping{display:grid;gap:12px;max-height:300px;overflow:auto;padding:2px}.import-mapping-row{display:grid;grid-template-columns:minmax(120px,1fr) 20px minmax(180px,2fr);gap:16px;align-items:center}.import-mapping-row strong{font-size:13px;overflow-wrap:anywhere}.import-options{display:flex;gap:16px;flex-wrap:wrap;margin-top:20px}.import-options>*{flex:1;min-width:200px}.import-counts{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:20px 0}.import-counts>div{display:grid;gap:8px;text-align:center;background:var(--panel-soft);padding:20px;border-radius:8px}.import-counts strong{font-size:26px}.import-counts span{font-size:13px;color:var(--muted)}.import-complete{text-align:center;display:grid;justify-items:center;gap:18px;padding:40px 12px;line-height:1.8}.import-footer-note{font-size:12px;color:var(--muted)}
@media(max-height:800px){.import-heading{padding-block:10px}.import-progress{padding-top:10px}.import-steps{padding-bottom:10px}.import-section{margin-bottom:16px}.import-section h3{margin-bottom:10px}.import-modes button{padding:12px}.import-note{margin:6px 0}.import-file-picker :deep(.upload-dropzone){min-height:100px}}
@media(max-width:700px){.import-progress{padding:14px 16px 0}.import-heading{gap:8px;flex-wrap:wrap;padding:12px 16px}.import-heading>div{flex:1}.import-heading .v-tabs{order:3;width:100%}.import-steps{gap:8px;justify-content:space-between}.import-steps li{font-size:11px;gap:5px}.import-steps li>span{width:22px;height:22px}.import-modes button{width:100%;min-width:0;padding:14px}.import-section-heading{align-items:flex-start}.import-mapping-row{grid-template-columns:minmax(70px,1fr) 16px minmax(140px,2fr);gap:8px}.import-counts{grid-template-columns:repeat(2,1fr)}.import-footer-note{display:none}.import-file-picker :deep(.upload-dropzone){min-height:130px}}
</style>
