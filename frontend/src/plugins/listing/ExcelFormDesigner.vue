<script setup>
import FileUpload from '../../platform/files/FileUpload.vue'
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import DesignPanel from '../../components/DesignPanel.vue'
import {postForm,postJson,requestJson} from '../../api/http'
import {waitForJob} from '../../platform/jobs/api'
defineOptions({inheritAttrs:false})
const props=defineProps({projectId:{type:Number,required:true}})
const emit=defineEmits(['created','busy'])
const upload=ref(null),sheet=ref(''),sheets=ref([]),headerRow=ref(1),plan=ref(null),name=ref(''),parent=ref(''),parents=ref([]),importData=ref(true)
const busy=ref(false),error=ref(''),progress=ref(''),created=ref(null)
watch(busy,value=>emit('busy',value))
let generation=0,controller
const file=computed(()=>Array.isArray(upload.value)?upload.value[0]:upload.value)
const endpoint=(suffix='')=>`/projects/${props.projectId}/excel-forms/${suffix}`
const types=[{value:'text',title:'文本 · 文本输入'},{value:'integer',title:'整数 · 数值输入'},{value:'number',title:'数字 · 数值输入'},{value:'money',title:'金额 · 金额输入'},{value:'date',title:'日期 · 日期选择'},{value:'datetime',title:'日期时间 · 日期时间选择'},{value:'boolean',title:'是/否 · 布尔控件'}]
function clearPreview(){plan.value=null;created.value=null;error.value=''}
watch(upload,()=>{clearPreview();sheets.value=[];sheet.value='';name.value='';headerRow.value=1})
watch([sheet,headerRow],clearPreview)
watch(()=>props.projectId,async id=>{
  generation++;controller?.abort();upload.value=null;parents.value=[];parent.value='';busy.value=false
  try{
    const menu=await requestJson(`/projects/${id}/application/`)
    if(id!==props.projectId)return
    function folders(nodes,depth=0){return nodes.flatMap(node=>node.kind==='group'?[{title:`${'　'.repeat(depth)}${node.name}`,value:node.id},...folders(node.children||[],depth+1)]:[])}
    parents.value=folders(menu.nodes)
  }catch(cause){if(id===props.projectId)error.value=cause.message}
},{immediate:true})
onBeforeUnmount(()=>{generation++;controller?.abort()})
async function preview(){
  if(!file.value||busy.value)return
  const current=generation;busy.value=true;error.value='';created.value=null
  try{
    const form=new FormData();form.append('file',file.value);form.append('header_row',String(headerRow.value));if(sheet.value)form.append('sheet',sheet.value)
    const result=await postForm(endpoint(),form)
    if(current!==generation)return
    sheets.value=result.sheets;sheet.value=result.sheet
    // Setting the sheet can invalidate an older draft; publish the new preview afterward.
    await Promise.resolve()
    plan.value=result
    if(!name.value)name.value=file.value.name.replace(/\.xlsx$/i,'')||result.sheet
  }catch(cause){if(current===generation)error.value=cause.message}
  finally{if(current===generation)busy.value=false}
}
async function create(){
  if(!plan.value||busy.value)return
  const current=generation,id=props.projectId;busy.value=true;error.value='';progress.value='提交创建任务';controller=new AbortController()
  try{
    const result=await postJson(endpoint(`${plan.value.id}/confirm/`),{name:name.value,fields:plan.value.fields,import_data:importData.value,parent_id:parent.value})
    if(current!==generation)return
    if(result.completed){created.value={id:result.table_id};return}
    const job=await waitForJob(id,result.job,{signal:controller.signal,onProgress:item=>{if(current===generation)progress.value=item.message||'等待任务中心处理'}})
    if(current!==generation)return
    if(job.status!=='succeeded'){
      const state=await requestJson(endpoint(`${plan.value.id}/`));plan.value={...plan.value,...state}
      throw Error(job.error||'创建任务已停止，可检查后重试')
    }
    created.value={id:job.result.table_id,rows:job.result.rows}
  }catch(cause){if(current===generation&&cause.name!=='AbortError')error.value=cause.message}
  finally{if(current===generation){busy.value=false;progress.value=''}}
}
</script>
<template>
  <DesignPanel :title="$label(&quot;Excel 建表&quot;)" icon="mdi-microsoft-excel" :description="$label(&quot;读取 Excel 表头和数据，预览字段与控件后生成新表单。&quot;)" :loading="busy">
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}<span v-if="plan?.table_id"> {{ $label("已创建的表单会保留，重试不会覆盖已有数据。") }}</span></v-alert>
    <v-alert v-if="created" type="success" variant="tonal" class="mb-4">{{ $label("表单已创建") }}{{created.rows===undefined?'':$label("，已导入 {p0} 行数据",{p0:(created.rows)})}}。<v-btn variant="text" @click="emit('created',created.id)">{{ $label("进入表单设计") }}</v-btn></v-alert>
    <section class="design-section"><h3>{{ $label("1. 选择工作表") }}</h3><p>{{ $label("支持 .xlsx，最多 79 列、5000 行数据；首行默认作为字段名称，可调整表头行。公式请先转换为值。") }}</p>
      <div class="excel-source"><FileUpload v-model="upload" class="excel-upload" :label="$label(&quot;Excel 工作簿&quot;)" accept=".xlsx" :disabled="busy"/>
        <v-select v-model="sheet" :items="sheets" :label="$label(&quot;工作表&quot;)" variant="outlined" :disabled="busy||!sheets.length" hide-details/>
        <v-text-field v-model="headerRow" :label="$label(&quot;表头行&quot;)" type="number" min="1" max="100" variant="outlined" :disabled="busy" hide-details/>
        <v-btn color="primary" variant="tonal" :loading="busy&&!plan" :disabled="!file||busy" @click="preview">{{ $label("读取并预览") }}</v-btn>
      </div>
    </section>
    <template v-if="plan">
      <section class="design-section"><h3>{{ $label("2. 设置表单") }}</h3><div class="excel-settings"><v-text-field v-model="name" :label="$label(&quot;新表单名称&quot;)" maxlength="120" variant="outlined" hide-details :disabled="busy||!!plan.table_id||!!created"/><v-select v-model="parent" :items="[{title:$label('应用根目录'),value:''},...parents]" :label="$label(&quot;放入层级&quot;)" variant="outlined" hide-details :disabled="busy||!!created"/></div>
        <v-switch v-model="importData" :label="$label(&quot;同时导入数据&quot;)" color="primary" hide-details :disabled="busy||!!created"/><p class="excel-count">{{ $label("检测到") }} {{plan.total}} {{ $label("行数据。自动添加必填唯一的记录编号，原有 Excel 列完整保留。") }}</p>
      </section>
      <section class="design-section"><h3>{{ $label("3. 确认字段和控件") }}</h3><p>{{ $label("按整列数据识别类型；编号、电话及带前导零的内容保留为文本。可在创建前修改名称、类型和必填设置。") }}</p>
        <v-table class="excel-fields" density="compact"><thead><tr><th>{{ $label("来源") }}</th><th>{{ $label("字段名称") }}</th><th>{{ $label("字段类型与控件") }}</th><th>{{ $label("必填") }}</th></tr></thead><tbody><tr v-for="(field,index) in plan.fields" :key="field.key"><td>{{index===0?$label('自动编号'):plan.headers[index-1]}}</td><td><v-text-field v-model="field.label" :aria-label="$label(&quot;字段名称 {p0}&quot;,{p0:(index)})" variant="outlined" hide-details :disabled="busy||index===0||!!plan.table_id||!!created"/></td><td><v-select v-model="field.type" :items="$uiOptions(types)" :aria-label="$label(&quot;字段类型 {p0}&quot;,{p0:(index)})" variant="outlined" hide-details :disabled="busy||index===0||!!plan.table_id||!!created"/></td><td><v-checkbox-btn v-model="field.required" :aria-label="$label(&quot;字段必填 {p0}&quot;,{p0:(index)})" :disabled="busy||index===0||!!plan.table_id||!!created" color="primary"/></td></tr></tbody></v-table>
      </section>
      <section v-if="plan.sample.length" class="design-section"><h3>{{ $label("数据预览 · 前") }} {{plan.sample.length}} {{ $label("行") }}</h3><v-table density="compact" class="excel-sample"><thead><tr><th v-for="(header,index) in plan.headers" :key="index">{{header}}</th></tr></thead><tbody><tr v-for="(row,index) in plan.sample" :key="index"><td v-for="(value,column) in row" :key="column">{{value===true?$label('是'):value===false?$label('否'):value??'—'}}</td></tr></tbody></v-table></section>
    </template>
    <template #footer><span class="excel-progress" role="status">{{progress||$label('创建任务可在后台管理的任务中心查看。')}}</span><v-spacer/><v-btn v-if="created" color="primary" @click="emit('created',created.id)">{{ $label("进入表单设计") }}</v-btn><v-btn v-else color="primary" :loading="busy" :disabled="!plan||!name.trim()||busy" @click="create">{{plan?.table_id?$label('重试创建任务'):importData?$label('创建表单并导入数据'):$label('仅创建表单')}}</v-btn></template>
  </DesignPanel>
</template>
<style scoped>
.excel-source .excel-upload{grid-column:1/-1;margin-bottom:0}.excel-source{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr) 90px auto;gap:14px;align-items:center}.excel-source>*{min-width:0;max-width:100%}.excel-settings{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:16px 0}.excel-count{margin:0!important}.excel-fields{border:1px solid var(--line);border-radius:6px}.excel-fields :deep(th){white-space:nowrap;background:var(--panel-soft);font-size:12px}.excel-fields :deep(td){padding:8px 12px!important;min-width:100px}.excel-fields :deep(td:nth-child(2)){min-width:180px}.excel-fields :deep(td:nth-child(3)){min-width:220px}.excel-sample :deep(th),.excel-sample :deep(td){white-space:nowrap}.excel-progress{color:var(--muted);font-size:12px;line-height:1.6}@media(max-width:1000px){.excel-source{grid-template-columns:1fr 1fr}}@media(max-width:650px){.excel-source,.excel-settings{grid-template-columns:1fr}.excel-progress{display:none}}
</style>
