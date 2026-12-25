<script setup>
import {computed,ref,watch} from 'vue'
import {selectedProjectId} from '../../services/projectState'
import FieldValue from './FieldValue.vue'
const props=defineProps({table:Object,disabled:Boolean})
const emit=defineEmits(['query'])
const keyword=ref(''),conditions=ref([]),match=ref('all'),sorts=ref([])
const textFields=computed(()=>props.table.fields.filter(field=>field.type==='text'))
const sortable=computed(()=>props.table.fields.filter(field=>!['json','attachment'].includes(field.type)))
const fieldFor=key=>props.table.fields.find(field=>field.key===key)
const operations=key=>{
 const type=fieldFor(key)?.type
 return [{title:'为空',value:'isnull'},...(!['json','attachment'].includes(type)?[{title:'等于',value:'eq'},{title:'不等于',value:'ne'}]:[]),...(['text'].includes(type)?[{title:'包含',value:'contains'},{title:'开头是',value:'startswith'}]:[]),...(['number','integer','money','date','datetime'].includes(type)?[{title:'大于',value:'gt'},{title:'大于等于',value:'gte'},{title:'小于',value:'lt'},{title:'小于等于',value:'lte'}]:[])]
}
watch([()=>props.table.id,selectedProjectId],()=>{keyword.value='';conditions.value=[];sorts.value=[];match.value='all'})
function spec(){return {filter:{all:[keyword.value.trim()?{any:textFields.value.map(field=>({field:field.key,op:'contains',value:keyword.value.trim()}))}:{all:[]},conditions.value.length?{[match.value]:conditions.value.map(item=>({...item}))}:{all:[]}]},sort:sorts.value.filter(item=>item.field)}}
function apply(){emit('query',spec())}
function reset(){keyword.value='';conditions.value=[];sorts.value=[];match.value='all';apply()}
</script>
<template>
 <div class="query-toolbar mb-4">
  <div class="query-row"><v-text-field v-model="keyword" :label="$label(&quot;搜索文本字段&quot;)" prepend-inner-icon="mdi-magnify" :disabled="disabled||!textFields.length" hide-details density="compact" clearable @click:clear="keyword=''" @keyup.enter="apply"/><v-btn color="primary" :disabled="disabled" @click="apply"> {{ $label("查询") }} </v-btn><v-btn variant="text" :disabled="disabled" @click="reset"> {{ $label("重置查询") }} </v-btn></div>
  <v-expansion-panels variant="accordion" class="mt-2"><v-expansion-panel :title="$label(&quot;筛选与排序&quot;)"><v-expansion-panel-text>
   <v-select v-model="match" :items="[{title:$label(&quot;符合全部条件&quot;),value:'all'},{title:$label(&quot;符合任一条件&quot;),value:'any'}]" :label="$label(&quot;条件组合&quot;)" :disabled="disabled" density="compact"/>
   <div v-for="(item,index) in conditions" :key="index" class="query-row mb-2"><v-select v-model="item.field" :items="table.fields" item-title="label" item-value="key" :label="$label(&quot;筛选字段 {p0}&quot;,{p0:(index+1)})" :disabled="disabled" hide-details density="compact" @update:model-value="item.op='eq';item.value=null"/><v-select v-model="item.op" :items="operations(item.field)" :label="$label(&quot;筛选方式&quot;)" :disabled="disabled" hide-details density="compact" @update:model-value="item.value=item.op==='isnull'?true:null"/><v-select v-if="item.op==='isnull'" v-model="item.value" :items="[{title:$label(&quot;是&quot;),value:true},{title:$label(&quot;否&quot;),value:false}]" :label="$label(&quot;是否为空&quot;)" hide-details density="compact"/><FieldValue v-else v-model="item.value" :table="table" :field="fieldFor(item.field)" :label="$label(&quot;筛选值&quot;)" :disabled="disabled"/><v-btn icon="mdi-close" :aria-label="$label(&quot;移除筛选 {p0}&quot;,{p0:(index+1)})" variant="text" :disabled="disabled" @click="conditions.splice(index,1)"/></div>
   <v-btn variant="text" :disabled="disabled||conditions.length>=20" @click="conditions.push({field:sortable[0]?.key||table.fields[0]?.key,op:'eq',value:null})"> {{ $label("添加筛选") }} </v-btn>
   <div v-for="(item,index) in sorts" :key="index" class="query-row my-2"><v-select v-model="item.field" :items="sortable" item-title="label" item-value="key" :label="$label(&quot;排序字段 {p0}&quot;,{p0:(index+1)})" hide-details density="compact" :disabled="disabled"/><v-select v-model="item.direction" :items="[{title:$label(&quot;升序&quot;),value:'asc'},{title:$label(&quot;降序&quot;),value:'desc'}]" :label="$label(&quot;排序方向&quot;)" hide-details density="compact" :disabled="disabled"/><v-btn icon="mdi-close" :aria-label="$label(&quot;移除排序 {p0}&quot;,{p0:(index+1)})" variant="text" :disabled="disabled" @click="sorts.splice(index,1)"/></div>
   <v-btn variant="text" :disabled="disabled||sorts.length>=5||!sortable.length" @click="sorts.push({field:sortable[0]?.key,direction:'asc'})"> {{ $label("添加排序") }} </v-btn>
  </v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
 </div>
</template>
<style scoped>.query-row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.query-row>.v-input{flex:1;min-width:150px}@media(max-width:600px){.query-row>.v-input{flex-basis:100%}}</style>
