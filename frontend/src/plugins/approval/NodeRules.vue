<script setup>
const props=defineProps({node:Object,fields:Array})
function chooseWriteback(key){props.node.writeback=key?{[key]:null}:undefined}
</script>
<template>
  <v-checkbox :model-value="!!node.when" label="仅符合条件时进入此节点" hide-details @update:model-value="value => value ? node.when={field:'',op:'eq',value:null} : delete node.when" />
  <div v-if="node.when" class="d-flex ga-2 flex-wrap"><v-select v-model="node.when.field" :items="fields.filter(field=>!['json','attachment'].includes(field.type))" item-title="label" item-value="key" label="条件字段" /><v-select v-model="node.when.op" :items="[{title:'等于',value:'eq'},{title:'不等于',value:'ne'},{title:'大于',value:'gt'},{title:'大于等于',value:'gte'},{title:'小于',value:'lt'},{title:'小于等于',value:'lte'}]" label="比较" /><v-select v-if="fields.find(field=>field.key===node.when.field)?.type==='boolean'" v-model="node.when.value" :items="[{title:'是',value:true},{title:'否',value:false}]" label="条件值" /><v-text-field v-else v-model="node.when.value" label="条件值" /></div>
  <v-text-field :model-value="node.timeout_hours" type="number" label="超时提醒（小时，留空不提醒）" min="1" max="8760" @update:model-value="value => value ? node.timeout_hours=Number(value) : delete node.timeout_hours" />
  <template v-if="node.kind==='approval'"><v-select :model-value="Object.keys(node.writeback || {})[0]" :items="fields.filter(field=>!field.reference&&!field.lookup&&!['attachment','member','json','boolean'].includes(field.type))" item-title="label" item-value="key" label="节点通过后写回字段（可选）" clearable @update:model-value="chooseWriteback" /><v-text-field v-if="Object.keys(node.writeback || {}).length" v-model="node.writeback[Object.keys(node.writeback)[0]]" label="写回固定值" /><p class="text-caption">写回由发布流程的用户授权，执行时再次校验其权限；失败时本次审批动作一起回滚。</p></template>
</template>
