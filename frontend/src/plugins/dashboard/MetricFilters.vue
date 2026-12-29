<script setup>
import {computed} from 'vue'
import FieldValue from '../../platform/forms/FieldValue.vue'
import {filterOperations} from '../../platform/forms/filterOperations'
const props=defineProps({query:Object,table:Object,fields:Array,disabled:Boolean})
const filter=computed(()=>props.query.filter||{})
const match=computed(()=>filter.value.any?'any':'all')
const conditions=computed(()=>filter.value[match.value]||('field' in filter.value||filter.value.not?[filter.value]:[]))
const field=key=>props.fields.find(f=>f.key===key)
const operations=item=>filterOperations(field(item.field)?.type)
const editable=computed(()=>!filter.value.not && conditions.value.every(item=>field(item.field)&&operations(item).some(op=>op.value===item.op)))
function replace(items, group=match.value){
  if(items.length)props.query.filter={[group]:items}
  else delete props.query.filter
}
function add(){
  replace([...conditions.value,{field:props.fields[0].key,op:'eq',value:null}])
}
</script>
<template>
  <h4>{{ $label('筛选') }}</h4>
  <template v-if="editable">
    <v-select v-if="conditions.length" :model-value="match" :items="[{title:$label('符合全部条件'),value:'all'},{title:$label('符合任一条件'),value:'any'}]" :label="$label('条件组合')" @update:model-value="replace(conditions,$event)"/>
    <div v-for="(item,index) in conditions" :key="index" class="metric-filter">
      <v-select v-model="item.field" :items="fields" item-title="label" item-value="key" :label="$label('筛选字段 {p0}',{p0:index+1})" @update:model-value="item.op='eq';item.value=null"/>
      <v-select v-model="item.op" :items="$uiOptions(operations(item))" :label="$label('筛选方式')" @update:model-value="item.value=$event==='isnull'?true:null"/>
      <v-select v-if="item.op==='isnull'" v-model="item.value" :items="[{title:$label('是'),value:true},{title:$label('否'),value:false}]" :label="$label('是否为空')"/>
      <FieldValue v-else v-model="item.value" :field="field(item.field)" :table="table" :disabled="disabled" :label="$label('筛选值')"/>
      <v-btn variant="text" size="small" color="error" :disabled="disabled" @click="replace(conditions.filter((_,i)=>i!==index))">{{ $label('移除筛选 {p0}',{p0:index+1}) }}</v-btn>
    </div>
    <v-btn variant="text" size="small" prepend-icon="mdi-plus" :disabled="disabled||!fields.length||conditions.length>=20" @click="add">{{ $label('添加筛选') }}</v-btn>
  </template>
  <v-alert v-else type="info" variant="tonal" density="compact">{{ $label('此组件使用组合筛选，修改其他属性会保留原筛选。') }}</v-alert>
</template>
<style scoped>.metric-filter{padding:12px 10px 4px;border:1px solid var(--line);border-radius:6px;margin-bottom:8px}</style>
