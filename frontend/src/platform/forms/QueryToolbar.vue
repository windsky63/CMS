<script setup>
import {computed,ref,watch,shallowRef,toRaw} from 'vue'
import {selectedProjectId} from '../../services/projectState'
import FieldValue from './FieldValue.vue'
import {filterOperations} from './filterOperations'
const props=defineProps({table:Object,disabled:Boolean})
const emit=defineEmits(['query'])
const expanded=ref(false)
const keyword=ref(''),conditions=ref([]),match=ref('all'),sorts=ref([])
const textFields=computed(()=>props.table.fields.filter(field=>field.type==='text'))
const sortable=computed(()=>props.table.fields.filter(field=>!['json','attachment'].includes(field.type)))
const fieldFor=key=>props.table.fields.find(field=>field.key===key)
const operations=key=>filterOperations(fieldFor(key)?.type)
const empty=()=>({keyword:'',conditions:[],sorts:[],match:'all'})
const applied=shallowRef(empty())
const count=computed(()=>Number(!!applied.value.keyword)+applied.value.conditions.length+applied.value.sorts.length)
const search=ref(null)

function restore(){
 const saved=structuredClone(applied.value)
 keyword.value=saved.keyword
 conditions.value=saved.conditions
 sorts.value=saved.sorts
 match.value=saved.match
}
watch(expanded,open=>{if(open)restore()})
watch([()=>props.table.id,selectedProjectId],()=>{
 expanded.value=false
 applied.value=empty()
 restore()
})
function apply(){
 if(props.disabled)return
 const term=keyword.value?.trim()||''
 const filters=structuredClone(toRaw(conditions.value))
 const sort=structuredClone(toRaw(sorts.value)).filter(item=>item.field)
 applied.value={keyword:term,conditions:filters,match:match.value,sorts:sort}
 expanded.value=false
 emit('query',{filter:{all:[
  term?{any:textFields.value.map(field=>({field:field.key,op:'contains',value:term}))}:{all:[]},
  filters.length?{[match.value]:filters}:{all:[]}
 ]},sort})
}
function reset(){
 applied.value=empty()
 restore()
 apply()
}
</script>
<template>
 <div class="query-toolbar">
  <slot name="view"/>
  <v-menu v-model="expanded" :close-on-content-click="false" location="bottom end" :offset="8"
    :content-props="{role:'dialog','aria-label':$label('查询记录')}" @after-enter="search?.focus()">
   <template #activator="{props:trigger}">
    <v-btn v-bind="trigger" icon :variant="expanded||count?'tonal':'text'" :color="expanded||count?'primary':undefined"
      :aria-label="$label('查询记录')" aria-haspopup="dialog" :disabled="disabled" v-tooltip:bottom="$label('查询记录')">
     <v-badge :model-value="!!count" :content="count" color="primary" floating>
      <v-icon icon="mdi-magnify" size="22"/>
     </v-badge>
    </v-btn>
   </template>
   <v-sheet class="query-popover" rounded="lg" @keydown.enter.stop>
    <header>
     <strong>{{ $label('查询记录') }}</strong>
     <v-btn variant="text" size="small" icon="mdi-close" :aria-label="$label('关闭')" @click="expanded=false"/>
    </header>
    <div class="query-body">
     <v-text-field v-if="textFields.length" ref="search" v-model="keyword" :label="$label('搜索文本字段')" prepend-inner-icon="mdi-magnify"
       :disabled="disabled" hide-details density="compact" clearable @keydown.enter="!$event.isComposing&&apply()"/>
     <div class="query-heading">
      <strong>{{ $label('筛选与排序') }}</strong>
      <v-select v-if="conditions.length>1" v-model="match" :items="[{title:$label('符合全部条件'),value:'all'},{title:$label('符合任一条件'),value:'any'}]"
        :label="$label('条件组合')" :disabled="disabled" density="compact" hide-details/>
     </div>
   <div v-for="(item,index) in conditions" :key="index" class="query-row mb-2">
    <v-select v-model="item.field" :items="table.fields" item-title="label" item-value="key" :label="$label(&quot;筛选字段 {p0}&quot;,{p0:(index+1)})" :disabled="disabled" hide-details density="compact" @update:model-value="item.op='eq';item.value=null"/>
    <v-select v-model="item.op" :items="operations(item.field)" :label="$label(&quot;筛选方式&quot;)" :disabled="disabled" hide-details density="compact" @update:model-value="item.value=item.op==='isnull'?true:null"/>
    <v-select v-if="item.op==='isnull'" v-model="item.value" :items="[{title:$label(&quot;是&quot;),value:true},{title:$label(&quot;否&quot;),value:false}]" :label="$label(&quot;是否为空&quot;)" hide-details density="compact"/>
    <FieldValue v-else v-model="item.value" :table="table" :field="fieldFor(item.field)" :label="$label(&quot;筛选值&quot;)" :disabled="disabled"/>
    <v-btn icon="mdi-close" size="small" :aria-label="$label(&quot;移除筛选 {p0}&quot;,{p0:(index+1)})" variant="text" :disabled="disabled" @click="conditions.splice(index,1)"/>
   </div>
   <v-btn variant="text" prepend-icon="mdi-plus" color="primary" size="small" :disabled="disabled||conditions.length>=20" @click="conditions.push({field:sortable[0]?.key||table.fields[0]?.key,op:'eq',value:null})"> {{ $label("添加筛选") }} </v-btn>
   <div v-for="(item,index) in sorts" :key="index" class="query-row sort-row my-2">
    <v-select v-model="item.field" :items="sortable" item-title="label" item-value="key" :label="$label(&quot;排序字段 {p0}&quot;,{p0:(index+1)})" hide-details density="compact" :disabled="disabled"/>
    <v-select v-model="item.direction" :items="[{title:$label(&quot;升序&quot;),value:'asc'},{title:$label(&quot;降序&quot;),value:'desc'}]" :label="$label(&quot;排序方向&quot;)" hide-details density="compact" :disabled="disabled"/>
    <v-btn icon="mdi-close" size="small" :aria-label="$label(&quot;移除排序 {p0}&quot;,{p0:(index+1)})" variant="text" :disabled="disabled" @click="sorts.splice(index,1)"/>
   </div>
   <v-btn variant="text" prepend-icon="mdi-plus" color="primary" size="small" :disabled="disabled||sorts.length>=5||!sortable.length" @click="sorts.push({field:sortable[0]?.key,direction:'asc'})"> {{ $label("添加排序") }} </v-btn>
    </div>
    <footer>
     <v-btn variant="text" :disabled="disabled" @click="reset">{{ $label('重置查询') }}</v-btn>
     <v-btn color="primary" :disabled="disabled" @click="apply">{{ $label('查询') }}</v-btn>
    </footer>
   </v-sheet>
  </v-menu>
  <slot/>
 </div>
</template>
<style scoped>
.query-toolbar,.query-heading,header,footer{display:flex;align-items:center;gap:8px}
.query-toolbar{gap:3px;max-width:100%}
.query-popover{display:flex;flex-direction:column;width:min(560px,calc(100vw - 32px));max-height:min(74dvh,620px);border:1px solid var(--line);font-size:14px}
header,footer{flex:none;padding:10px 16px}
header,.query-heading{justify-content:space-between}
header{padding-bottom:0}
footer{justify-content:flex-end;border-top:1px solid var(--line)}
.query-body{padding:12px 18px 16px;min-height:0;overflow:auto;overscroll-behavior:contain}
.query-heading{font-size:13px;margin-bottom:8px}
.query-heading .v-select{flex:0 1 175px}
.query-body>.v-text-field{margin-bottom:18px}
.query-row{display:grid;grid-template-columns:1fr 1fr 1.2fr auto;align-items:center;gap:8px;padding:6px 0}
.query-row>*{min-width:0}
.sort-row{grid-template-columns:1fr 1fr auto}
@media(max-width:560px){
 .query-row{grid-template-columns:1fr 1fr auto;row-gap:14px}
 .query-row:not(.sort-row)>:nth-child(3){grid-row:2;grid-column:1/-1}
 .query-row>.v-btn{grid-column:3;grid-row:1}
 .query-body{padding-inline:12px}
}
</style>
