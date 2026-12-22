<script setup>
import { ref,watch } from 'vue'
import { requestJson,postJson } from '../../api/http'
import { selectedProjectParams,selectedProjectId } from '../../services/projectState'
const props=defineProps({table:Object})
const open=defineModel()
const emit=defineEmits(['changed'])
const plans=ref([]),busy=ref(false),error=ref(''),field=ref({key:'',label:'',type:'text'}),fallback=ref(''),selected=ref(null),copyFrom=ref(null),jobId=ref(null)
let generation=0
const path=(suffix='')=>`/platform/data/tables/${props.table.id}/upgrades/${suffix}?${selectedProjectParams()}`
async function load(){plans.value=(await requestJson(path())).plans}
async function run(operation){const current=generation;busy.value=true;error.value='';try{await operation(current)}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
watch(open,value=>{generation++;if(value){selected.value=null;field.value={key:'',label:'',type:'text'};fallback.value='';copyFrom.value=null;jobId.value=null;plans.value=[];run(load)}})
watch(selectedProjectId,()=>{generation++;open.value=false})
function preview(){run(async current=>{const result=await postJson(path(),{revision:props.table.revision,fields:[field.value],defaults:!copyFrom.value&&fallback.value!==''?{[field.value.key]:fallback.value}:{},copy_from:copyFrom.value?{[field.value.key]:copyFrom.value}:{}});if(current===generation){selected.value=result.plan;await load()}})}
function apply(plan){if(!window.confirm('确认执行此升级计划？新增字段和原字段均会保留；超过 500 条记录分批提交，失败可续跑。'))return;run(async current=>{const result=await postJson(path(`${plan.id}/apply/`),{});if(current===generation){jobId.value=result.job_id||null;emit('changed');await load();selected.value=null}})}
</script>
<template>
  <v-dialog v-model="open" max-width="840" scrollable :persistent="busy"><v-card title="结构升级计划"><v-card-text>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{error}}</v-alert>
    <p class="mb-4">安全追加非必填字段。类型转换复制到新字段，保留原字段。最多回填 10000 条有效记录：500 条以内原子提交，更多记录在任务中心按 100 条分批提交，失败后续跑。回收站数据保留原状。</p>
    <v-alert v-if="jobId" type="info" variant="tonal" class="mb-3">回填任务 #{{jobId}} 已提交。<router-link :to="`/management/tasks?project_id=${selectedProjectId}`">前往任务中心</router-link></v-alert>
    <v-text-field v-model="field.key" label="新增字段标识" :disabled="busy" /><v-text-field v-model="field.label" label="字段名称" :disabled="busy" />
    <v-select v-model="field.type" :items="[{title:'文本',value:'text'},{title:'整数',value:'integer'},{title:'数字',value:'number'},{title:'金额',value:'money'},{title:'日期',value:'date'},{title:'日期时间',value:'datetime'}]" label="字段类型" :disabled="busy" />
    <v-select v-model="copyFrom" :items="(table.fields||[]).filter(item=>!['json','attachment','member'].includes(item.type)).map(item=>({title:item.label,value:item.key}))" label="转换复制来源（可选）" clearable :disabled="busy" />
    <v-text-field v-model="fallback" label="空值回填（留空不回填）" :disabled="busy || !!copyFrom" />
    <v-btn variant="tonal" :loading="busy" @click="preview">生成预览</v-btn>
    <v-alert v-if="selected" type="info" variant="tonal" class="my-3">计划 #{{selected.id}}：从结构版本 {{selected.before.revision}} 新增 {{selected.fields.length-selected.before.fields.length}} 个字段，当前 {{selected.before.rows}} 条有效记录。回填值：{{selected.defaults}}；转换来源：{{selected.copy_from}}</v-alert>
    <v-btn variant="text" :disabled="busy" @click="run(load)">刷新进度</v-btn>
    <v-list class="mt-4"><v-list-item v-for="plan in plans" :key="plan.id" :title="`计划 #${plan.id} · ${ {proposed:'待执行',schema:'结构处理中',backfill:'分批回填中',failed:'失败可重试',completed:'已完成'}[plan.status] || plan.status}`" :subtitle="plan.error || `基于结构版本 ${plan.before.revision}，已检查 ${plan.processed||0} 条`"><template #append><v-btn v-if="plan.status!=='completed'" variant="text" :disabled="busy" @click="apply(plan)">{{plan.status==='failed'?'重试':'执行'}}</v-btn></template></v-list-item></v-list>
  </v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="open=false">关闭</v-btn></v-card-actions></v-card></v-dialog>
</template>
