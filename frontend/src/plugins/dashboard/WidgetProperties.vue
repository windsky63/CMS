<script setup>
import {computed} from 'vue'
import {chartTypes, textTypes} from './catalog'
const props=defineProps({item:Object,tables:Array,panels:Array,disabled:Boolean,nested:Boolean,projectId:[String,Number]})
const source=computed(()=>props.tables.find(table=>table.id===props.item.table_id))
const fields=computed(()=>source.value?.fields.filter(field=>!['json','attachment'].includes(field.type))||[])
const numeric=computed(()=>fields.value.filter(field=>['number','integer','money'].includes(field.type)))
const relations=computed(()=>fields.value.filter(field=>field.reference?.table?.startsWith('custom:')))
const relatedFields=computed(()=>{
  const relation=relations.value.find(field=>field.key===props.item.query?.related_group?.source)
  return props.tables.find(table=>`custom:${table.id}`===relation?.reference.table)?.fields.filter(field=>!['json','attachment'].includes(field.type))||[]
})
const extension=computed(()=>props.panels.find(panel=>panel.id===props.item.extension))
const groupLimit=computed(()=>props.item.query?.related_group?2:3)
const simpleFilter=computed(()=>!props.item.query?.filter || ('field' in props.item.query.filter && props.item.query.filter.op==='eq'))
function changeSource(){props.item.query={metrics:[{name:'指标值',op:'count'}],group_by:[]}}
function changeFilter(field){if(field)props.item.query.filter={field,op:'eq',value:''};else delete props.item.query.filter}
function changeFilterValue(value){const field=fields.value.find(field=>field.key===props.item.query.filter.field);props.item.query.filter.value=field?.type==='boolean'?value==='true':value}
function changeRelation(source){if(source)props.item.query.related_group={source,field:null,name:'related_dimension'};else delete props.item.query.related_group}
function addMetric(){let i=2;const used=props.item.query.metrics.map(metric=>metric.name);while(used.includes(`指标${i}`))i++;props.item.query.metrics.push({name:`指标${i}`,op:'count'})}
</script>
<template>
  <div class="widget-properties">
    <v-form :disabled="disabled" @submit.prevent>
    <fieldset :disabled="disabled">
      <template v-if="item.kind==='metric'">
        <v-select v-model="item.table_id" :items="tables" item-title="name" item-value="id" :label="$label('来源表单')" @update:model-value="changeSource"/>
        <h4>{{ $label('显示方式') }}</h4>
        <div class="chart-type-grid"><button v-for="type in chartTypes" :key="type.id" type="button" :class="{active:item.chart===type.id}" :aria-label="$label(type.name)" :aria-pressed="item.chart===type.id" v-tooltip:bottom="$label(type.name)" @click="item.chart=type.id"><v-icon :icon="type.icon"/><span>{{ $label(type.name) }}</span></button></div>
        <p v-if="['pie','donut'].includes(item.chart)&&item.query.metrics.length>1" class="text-caption text-medium-emphasis mt-2">{{ $label('饼图和环形图仅展示第一个指标') }}</p>
        <h4>{{ $label('指标') }}</h4>
        <div v-for="(metric,index) in item.query.metrics" :key="index" class="metric-config">
          <v-text-field v-model="metric.name" :label="$label('指标名称')" :hint="$label('支持中文、字母、数字及下划线，不能以数字开头')"/>
          <v-select v-model="metric.op" :items="[{title:$label('记录数'),value:'count'},{title:$label('求和'),value:'sum'},{title:$label('平均'),value:'avg'},{title:$label('最小'),value:'min'},{title:$label('最大'),value:'max'}]" :label="$label('统计方式')" @update:model-value="delete metric.field"/>
          <v-select v-if="metric.op!=='count'" v-model="metric.field" :items="['sum','avg'].includes(metric.op)?numeric:fields" item-title="label" item-value="key" :label="$label('数值字段')"/>
          <v-btn v-if="item.query.metrics.length>1" :disabled="disabled" size="small" variant="text" color="error" @click="item.query.metrics.splice(index,1)">{{ $label('删除指标') }}</v-btn>
        </div>
        <v-btn v-if="item.query.metrics.length<20" :disabled="disabled" size="small" variant="text" prepend-icon="mdi-plus" @click="addMetric">{{ $label('添加指标') }}</v-btn>
        <h4>{{ $label('分组与筛选') }}</h4>
        <v-select v-model="item.query.group_by" :items="fields" item-title="label" item-value="key" :item-props="field=>({disabled:item.query.group_by.length>=groupLimit&&!item.query.group_by.includes(field.key)})" multiple chips clearable :label="$label(item.query.related_group?'本表分组（最多两个）':'分组维度（最多三个）')"/>
        <v-select :model-value="item.query.related_group?.source" :items="relations" item-title="label" item-value="key" clearable :label="$label('关联维度来源（可选）')" @update:model-value="changeRelation"/>
        <v-select v-if="item.query.related_group" v-model="item.query.related_group.field" :items="relatedFields" item-title="label" item-value="key" :label="$label('关联表分组字段')"/>
        <template v-if="simpleFilter">
          <v-select :model-value="item.query.filter?.field" :items="fields" item-title="label" item-value="key" clearable :label="$label('等值筛选字段（可选）')" @update:model-value="changeFilter"/>
          <v-text-field v-if="item.query.filter" :model-value="item.query.filter.value" :label="$label('筛选值（布尔使用 true/false）')" @update:model-value="changeFilterValue"/>
        </template>
        <v-alert v-else type="info" variant="tonal" density="compact">{{ $label('此组件使用组合筛选，修改其他属性会保留原筛选。') }}</v-alert>
      </template>
      <template v-else-if="item.kind==='text'">
        <v-textarea v-model="item.content" :label="$label('文本内容')" rows="6" maxlength="10000"/>
        <v-select v-model="item.style" :items="textTypes.map(type=>({title:$label(type.name),value:type.id}))" :label="$label('文字样式')"/>
      </template>
      <component v-else-if="extension?.editorComponent" :is="extension.editorComponent" v-model="item.options" :project-id="projectId"/>
      <template v-if="!nested">
       <h4>{{ $label('布局') }}</h4>
       <v-select v-model="item.width" :items="[{title:$label('整行'),value:12},{title:$label('四分之三'),value:9},{title:$label('三分之二'),value:8},{title:$label('二分之一'),value:6},{title:$label('三分之一'),value:4},{title:$label('四分之一'),value:3}]" :label="$label('组件宽度')"/>
      </template>
    </fieldset>
    </v-form>
  </div>
</template>
<style scoped>
fieldset{border:0;min-width:0;padding:0}h4{font-size:13px;margin:12px 0;color:var(--muted)}.chart-type-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}.chart-type-grid button{border:1px solid var(--line);border-radius:6px;min-height:64px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px}.chart-type-grid button span{font-size:11px}.chart-type-grid button.active{color:rgb(var(--v-theme-primary));border-color:currentColor;background:rgba(var(--v-theme-primary),.06)}.metric-config{border:1px solid var(--line);border-radius:6px;padding:12px 10px 0;margin-bottom:8px}
</style>
