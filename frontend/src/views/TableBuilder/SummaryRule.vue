<script setup>
import {computed} from 'vue'
import FieldValue from '../../platform/forms/FieldValue.vue'
const props=defineProps({node:Object,fields:Array,disabled:Boolean})
const emit=defineEmits(['change'])
const source=computed(()=>props.fields.find(f=>f.key===props.node.summary?.where))
function change(patch){emit('change',{summary:{...props.node.summary,...patch}})}
</script>
<template>
 <div class="mx-3">
  <v-select clearable :disabled="disabled" :model-value="node.summary?.op" :items="['count','sum','avg','min','max','distinct'].map((value,i)=>({value,title:$label(['记录数','求和','平均','最小','最大','去重计数'][i])}))" :label="$label('详情页子表汇总')" @update:model-value="op=>emit('change',{summary:op?{op}:undefined})"/>
  <template v-if="node.summary">
   <v-select v-if="node.summary.op!=='count'" :disabled="disabled" :model-value="node.summary.field" :items="fields.filter(f=>['number','integer','money'].includes(f.type))" item-title="label" item-value="key" :label="$label('数值字段')" @update:model-value="field=>change({field})"/>
   <v-select clearable :disabled="disabled" :model-value="node.summary.where" :items="fields.filter(f=>!f.control&&['number','integer','money','text','enum','boolean','date'].includes(f.type))" item-title="label" item-value="key" :label="$label('满足条件的字段')" @update:model-value="where=>change({where,value:null})"/>
   <FieldValue v-if="source" :field="source" :model-value="node.summary.value" :label="$label('等于')" :disabled="disabled" @update:model-value="value=>change({value})"/>
  </template>
 </div>
</template>
