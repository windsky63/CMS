<script setup>
import { useConfirmation } from '../../platform/confirmation'
const confirmUnsaved = useConfirmation()
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {requestJson,postJson} from '../../api/http'
import FieldValue from '../../platform/forms/FieldValue.vue'
import DesignPanel from '../../components/DesignPanel.vue'
const props=defineProps({active:Object,projectId:Number,canDesign:Boolean})
const revision=ref(0),rules=ref([]),formulas=ref([]),actions=ref([]),locked=ref([]),permissions=ref([]),busy=ref(false),error=ref(''),success=ref(''),baseline=ref('')
let generation=0
const numeric=computed(()=>props.active.fields.filter(field=>['number','integer','money'].includes(field.type)&&!field.lookup))
const comparable=computed(()=>props.active.fields.filter(field=>!['json','attachment','member'].includes(field.type)))
const fieldFor=key=>props.active.fields.find(field=>field.key===key)
const path=()=>`/platform/data/tables/${props.active.id}/behavior/?project_id=${props.projectId}`
const draft=()=>({revision:revision.value,rules:rules.value.map(({mode,...item})=>Object.fromEntries(Object.entries(item).filter(([key])=>key!==(mode==='field'?'value':'other_field')))),formulas:Object.fromEntries(formulas.value.map(item=>[item.field,item.expression])),transitions:Object.fromEntries(actions.value.map(({id,assignments,...item})=>[id,{...item,set:Object.fromEntries(assignments.map(({field,value})=>[field,value]))}])),locked_states:locked.value})
const snapshot=()=>JSON.stringify({rules:rules.value,formulas:formulas.value,actions:actions.value,locked:locked.value})
async function discard(){return snapshot()===baseline.value || await confirmUnsaved()}
async function reload(){if(await discard())await load()}
defineExpose({discard})
function beforeUnload(event){if(snapshot()!==baseline.value){event.preventDefault();event.returnValue=''}}
window.addEventListener('beforeunload',beforeUnload);onBeforeUnmount(()=>{generation++;window.removeEventListener('beforeunload',beforeUnload)})
async function load(){const current=++generation;error.value='';success.value='';if(props.active.shared||props.active.design_policy?.behavior_locked){baseline.value=snapshot();return}busy.value=true;try{
 const data=await requestJson(path());if(current!==generation)return
 revision.value=data.revision;rules.value=data.rules.map(item=>({...item,mode:'other_field'in item?'field':'value'}));formulas.value=Object.entries(data.formulas).map(([field,expression])=>({field,expression}));actions.value=Object.entries(data.transitions).map(([id,item])=>({id,...item,label:item.label||id,assignments:Object.entries(item.set||{}).map(([field,value])=>({field,value}))}));actions.value.forEach(item=>delete item.set);locked.value=data.locked_states;permissions.value=data.permission_options;baseline.value=snapshot()
}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
watch([()=>props.active.id,()=>props.projectId],load,{immediate:true})
async function save(){const current=generation;busy.value=true;error.value='';success.value='';try{
 if(formulas.value.some(item=>!item.field)||new Set(formulas.value.map(item=>item.field)).size!==formulas.value.length)throw Error('计算目标字段不能为空或重复')
 if(actions.value.some(item=>!item.id)||new Set(actions.value.map(item=>item.id)).size!==actions.value.length)throw Error('动作标识不能为空或重复')
 if(actions.value.some(item=>new Set(item.assignments.map(value=>value.field)).size!==item.assignments.length))throw Error('动作赋值字段不能重复')
 const data=await postJson(path(),draft(),{method:'PUT'});if(current===generation){revision.value=data.revision;baseline.value=snapshot();success.value='业务规则已保存，仅在后续写入或执行动作时生效，未回填已有记录。'}
}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
</script>
<template>
 <v-alert v-if="active.design_policy?.behavior_locked" type="info" variant="tonal">{{ $label('插件业务表单的规则由插件维护，不能通过通用设计修改。') }}</v-alert>
 <v-alert v-else-if="active.shared" type="info" variant="tonal">{{ $label("共享表单的业务规则由所属应用管理。") }}</v-alert>
 <DesignPanel v-else :title="$label(&quot;业务规则&quot;)" :description="$label(&quot;配置计算、校验和状态动作，统一应用于记录写入。&quot;)" icon="mdi-function-variant" :loading="busy">
  <template #actions><v-btn icon="mdi-refresh" variant="text" :aria-label="$label(&quot;重新加载业务规则&quot;)" v-tooltip:bottom="$label('重新加载')" :disabled="busy" @click="reload"/></template>
  <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert><v-alert v-if="success" type="success" variant="tonal" class="mb-3">{{$label(success)}}</v-alert>
  <p class="designer-note">{{ $label("计算表达式使用字段标识，支持四则运算、min/max/round。记录的初始状态为 draft。") }}</p>
  <v-expansion-panels multiple :model-value="[0,1,2]" :disabled="busy||!canDesign">
   <v-expansion-panel :title="$label(&quot;计算字段&quot;)"><v-expansion-panel-text><div v-for="(item,index) in formulas" :key="index" class="rule-row"><v-select v-model="item.field" :items="numeric" item-title="label" item-value="key" :label="$label(&quot;计算目标 {p0}&quot;,{p0:(index+1)})"/><v-text-field v-model="item.expression" :label="$label(&quot;计算表达式 {p0}&quot;,{p0:(index+1)})" placeholder="quantity * price"/><v-btn icon="mdi-close" :aria-label="$label(&quot;删除计算 {p0}&quot;,{p0:(index+1)})" variant="text" @click="formulas.splice(index,1)"/></div><p class="text-caption">{{active.fields.map(field=>`${field.label}：${field.key}`).join('；')}}</p><v-btn variant="text" :disabled="formulas.length>=30" @click="formulas.push({field:null,expression:''})">{{ $label("添加计算字段") }}</v-btn></v-expansion-panel-text></v-expansion-panel>
   <v-expansion-panel :title="$label(&quot;校验规则&quot;)"><v-expansion-panel-text><v-card v-for="(item,index) in rules" :key="index" variant="outlined" class="pa-3 mb-3"><div class="rule-row"><v-select v-model="item.field" :items="comparable" item-title="label" item-value="key" :label="$label(&quot;校验字段 {p0}&quot;,{p0:(index+1)})" @update:model-value="item.other_field=null;item.value=null"/><v-select v-model="item.op" :items="[{title:$label('等于'),value:'eq'},{title:$label('不等于'),value:'ne'},{title:$label('大于'),value:'gt'},{title:$label('大于等于'),value:'gte'},{title:$label('小于'),value:'lt'},{title:$label('小于等于'),value:'lte'}]" :label="$label(&quot;比较方式&quot;)"/><v-select v-model="item.mode" :items="[{title:$label('固定值'),value:'value'},{title:$label('另一个字段'),value:'field'}]" :label="$label(&quot;比较对象&quot;)"/><v-btn icon="mdi-close" :aria-label="$label(&quot;删除校验 {p0}&quot;,{p0:(index+1)})" variant="text" @click="rules.splice(index,1)"/></div><v-select v-if="item.mode==='field'" v-model="item.other_field" :items="comparable.filter(field=>field.type===fieldFor(item.field)?.type&&field.key!==item.field)" item-title="label" item-value="key" :label="$label(&quot;比较字段&quot;)"/><FieldValue v-else v-model="item.value" :field="fieldFor(item.field)" :table="active" :label="$label(&quot;比较固定值&quot;)"/><v-text-field v-model="item.message" :label="$label(&quot;校验失败提示&quot;)" maxlength="300" class="mt-3"/></v-card><v-btn variant="text" :disabled="rules.length>=100" @click="rules.push({field:comparable[0]?.key,op:'gte',mode:'value',value:null,message:''})">{{ $label("添加校验规则") }}</v-btn><p class="text-caption">{{ $label("任一比较值为空时跳过该规则；必填由字段定义控制。") }}</p></v-expansion-panel-text></v-expansion-panel>
   <v-expansion-panel :title="$label(&quot;状态与业务动作&quot;)"><v-expansion-panel-text><v-card v-for="(item,index) in actions" :key="index" variant="outlined" class="pa-3 mb-3"><div class="rule-row"><v-text-field v-model="item.id" :label="$label(&quot;动作标识 {p0}&quot;,{p0:(index+1)})" placeholder="submit"/><v-text-field v-model="item.label" :label="$label(&quot;动作名称 {p0}&quot;,{p0:(index+1)})" :placeholder="$label(&quot;提交&quot;)"/><v-btn icon="mdi-close" :aria-label="$label(&quot;删除动作 {p0}&quot;,{p0:(index+1)})" variant="text" @click="actions.splice(index,1)"/></div><div class="rule-row"><v-combobox v-model="item.from" multiple chips :label="$label(&quot;允许的来源状态&quot;)"/><v-text-field v-model="item.to" :label="$label(&quot;目标状态&quot;)" maxlength="40"/><v-select v-model="item.permission" :items="permissions" item-title="name" item-value="code" :label="$label(&quot;执行所需应用权限&quot;)"/></div><div v-for="(assignment,pos) in item.assignments" :key="pos" class="rule-row"><v-select v-model="assignment.field" :items="comparable.filter(field=>!field.lookup&&!field.reference)" item-title="label" item-value="key" :label="$label(&quot;动作写入字段&quot;)" @update:model-value="assignment.value=null"/><FieldValue v-model="assignment.value" :field="fieldFor(assignment.field)" :table="active" :label="$label(&quot;动作写入值&quot;)"/><v-btn icon="mdi-close" :aria-label="$label(&quot;删除动作赋值&quot;)" variant="text" @click="item.assignments.splice(pos,1)"/></div><v-btn variant="text" @click="item.assignments.push({field:null,value:null})">{{ $label("添加动作赋值") }}</v-btn></v-card><v-btn variant="text" :disabled="actions.length>=50" @click="actions.push({id:'',label:'',from:['draft'],to:'',permission:'form.record.edit',assignments:[]})">{{ $label("添加业务动作") }}</v-btn><v-combobox v-model="locked" multiple chips :label="$label(&quot;禁止直接编辑或删除的状态&quot;)" class="mt-3"/><p class="text-caption">{{ $label("动作使用现有应用权限；执行时检查记录版本、来源状态及审批锁，写入失败整体回滚。") }}</p></v-expansion-panel-text></v-expansion-panel>
  </v-expansion-panels>
  <template #footer><v-spacer/><v-btn color="primary" :loading="busy" :disabled="!canDesign" @click="save">{{ $label("保存业务规则") }}</v-btn></template>
 </DesignPanel>
</template>
<style scoped>.rule-row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.rule-row>.v-input{flex:1;min-width:170px}</style>
