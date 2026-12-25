<script setup>
import { computed, ref } from 'vue'
import MenuLabel from '../../components/MenuLabel.vue'
const props=defineProps({active:Object,draft:Object,busy:Boolean,canDesign:Boolean})
const emit=defineEmits(['save'])
const dragging=ref(null)
const disabled=computed(()=>props.busy||!props.canDesign)
const fieldName=key=>props.active.fields.find(field=>field.key===key)?.label||key
function move(index,delta){
 if(disabled.value||index+delta<0||index+delta>=props.draft.columns.length)return
 const next=[...props.draft.columns];[next[index],next[index+delta]]=[next[index+delta],next[index]];props.draft.columns=next
}
function start(event,key){if(disabled.value){event.preventDefault();return}dragging.value=key;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/x-erp-list-column',key)}
function drop(event,key){
 event.preventDefault()
 if(disabled.value||!dragging.value||dragging.value===key)return
 const next=[...props.draft.columns],from=next.indexOf(dragging.value),to=next.indexOf(key)
 if(from<0||to<0)return
 next.splice(from,1);next.splice(to,0,dragging.value);props.draft.columns=next;dragging.value=null
}
function remove(index){if(!disabled.value&&props.draft.columns.length>1)props.draft.columns.splice(index,1)}
function all(){if(!disabled.value)props.draft.columns=props.active.fields.map(field=>field.key)}
function resetOrder(){if(!disabled.value){const selected=new Set(props.draft.columns);props.draft.columns=props.active.fields.filter(field=>selected.has(field.key)).map(field=>field.key)}}
</script>
<template>
 <v-card class="list-designer" :title="$label(&quot;列表设计&quot;)" elevation="0"><v-card-text>
  <p class="designer-description">{{ $label("选择显示字段，拖动调整顺序。") }}</p>
  <v-autocomplete v-model="draft.columns" :items="active.fields" item-title="label" item-value="key" multiple chips closable-chips :label="$label(&quot;显示字段&quot;)" :disabled="disabled"/>
  <div class="columns-heading"><strong>{{ $label("已选") }} {{draft.columns.length}} {{ $label("个字段") }}</strong><v-btn variant="text" size="small" :disabled="disabled" @click="all">{{ $label("全部显示") }}</v-btn><v-btn variant="text" size="small" :disabled="disabled" @click="resetOrder">{{ $label("恢复字段顺序") }}</v-btn></div>
  <v-alert v-if="!draft.columns.length" type="info" variant="tonal" class="mb-3">{{ $label("至少选择一个显示字段。") }}</v-alert>
  <v-list class="column-order" :aria-label="$label(&quot;列表字段顺序&quot;)">
   <v-list-item v-for="(key,index) in draft.columns" :key="key" :data-column-key="key" :draggable="!disabled" :class="{'is-dragging':dragging===key}" @dragstart="start($event,key)" @dragend="dragging=null" @dragover.prevent @drop.stop="drop($event,key)">
    <template #prepend><v-icon icon="mdi-drag" size="20"/><span class="column-number">{{index+1}}</span></template>
    <template #title><MenuLabel :text="fieldName(key)"/></template>
    <template #append><v-btn icon="mdi-arrow-up" :aria-label="$label(&quot;上移列 {p0}&quot;,{p0:(fieldName(key))})" variant="text" size="small" :disabled="disabled||index===0" @click="move(index,-1)"/><v-btn icon="mdi-arrow-down" :aria-label="$label(&quot;下移列 {p0}&quot;,{p0:(fieldName(key))})" variant="text" size="small" :disabled="disabled||index===draft.columns.length-1" @click="move(index,1)"/><v-btn icon="mdi-close" :aria-label="$label(&quot;移除显示字段 {p0}&quot;,{p0:(fieldName(key))})" variant="text" size="small" :disabled="disabled||draft.columns.length===1" @click="remove(index)"/></template>
   </v-list-item>
  </v-list>
  <div v-if="draft.columns.length" class="list-preview"><h3>{{ $label("列顺序预览") }}</h3><v-table density="compact"><thead><tr><th v-for="key in draft.columns" :key="key">{{fieldName(key)}}</th></tr></thead><tbody><tr><td v-for="key in draft.columns" :key="key">—</td></tr></tbody></v-table></div>
  <v-btn color="primary" :loading="busy" :disabled="disabled||!draft.columns.length" @click="emit('save')">{{ $label("保存列表设计") }}</v-btn>
 </v-card-text></v-card>
</template>
<style scoped>
.designer-description{color:var(--muted);margin-bottom:20px}.columns-heading{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0 8px}.columns-heading strong{font-size:14px;margin-right:auto}
.column-order{background:transparent;margin-bottom:20px}.column-order :deep(.v-list-item){margin:4px 0;border:1px solid var(--line);border-radius:7px;min-width:0}.column-order :deep(.v-list-item[draggable=true]){cursor:grab}.column-order :deep(.is-dragging){opacity:.45}.column-number{font-size:12px;color:var(--muted);width:24px;text-align:center}
.list-preview{margin:0 0 24px;border:1px solid var(--line);border-radius:8px;overflow:hidden}.list-preview h3{font-size:13px;padding:12px;background:var(--panel-soft)}.list-preview :deep(th){white-space:nowrap;color:var(--strong)}
</style>
