<script setup>
import {computed} from 'vue'
import FieldValue from './FieldValue.vue'
const props=defineProps({field:Object,fields:Array,disabled:Boolean})
const sources=computed(()=>props.fields.filter(f=>f!==props.field&&!f.serial&&!f.control&&!f.reference&&!f.lookup&&!f.visible_if&&['enum','text','boolean','date','money','integer','number'].includes(f.type)))
function extra(key){
 const source=sources.value.find(f=>f.key===props.field[key]?.field)
 return ['date','money','number','integer'].includes(source?.type)?[
  {value:'gt',title:'大于'},{value:'gte',title:'大于等于'},{value:'lt',title:'小于'},{value:'lte',title:'小于等于'}]:[]
}
function set(key,source){
  if(source)props.field[key]={field:source,op:'eq',value:null}
  else delete props.field[key]
}
</script>
<template>
 <details class="my-3">
  <summary>{{ $label('条件显示与必填') }} {{field.visible_if||field.required_if?'●':''}}</summary>
  <div v-for="key in ['visible_if','required_if']" :key="key" class="mt-3">
   <v-select :model-value="field[key]?.field" :items="sources" item-title="label" item-value="key" clearable :disabled="disabled" :label="$label(key==='visible_if'?'满足条件时显示':'满足条件时必填')" @update:model-value="set(key,$event)"/>
   <template v-if="field[key]">
    <v-select v-model="field[key].op" :disabled="disabled" :items="[{value:'eq',title:$label('等于')},{value:'ne',title:$label('不等于')},{value:'empty',title:$label('为空')},{value:'filled',title:$label('不为空')},...$uiOptions(extra(key))]" :label="$label('比较方式')"/>
    <FieldValue v-if="!['empty','filled'].includes(field[key].op)" v-model="field[key].value" :disabled="disabled" :field="sources.find(f=>f.key===field[key].field)" :label="$label('比较固定值')"/>
   </template>
  </div>
 </details>
</template>
