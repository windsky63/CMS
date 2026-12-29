<script setup>
import { computed, ref } from 'vue'
import {listViews,choices,configured} from '../../platform/forms/listViews'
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
const incomplete=computed(()=>listViews.some(view=>props.draft.views[view.id]&&!configured(view,props.draft.views[view.id],props.active.fields)))
function toggle(view,on){
 if(on)props.draft.views[view.id]={}
 else delete props.draft.views[view.id]
}
</script>
<template>
 <v-card class="list-designer" :title="$label(&quot;视图设计&quot;)" elevation="0"><v-card-text>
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
  <section class="view-settings">
   <h3>{{ $label('数据视图') }}</h3>
   <p>{{ $label('默认显示列表。启用其他视图后，成员可在表单中切换。') }}</p>
   <div v-for="view in listViews" :key="view.id" class="view-item">
    <v-icon :icon="view.icon" size="19"/>
    <v-switch :label="$label(view.label)" color="primary" hide-details density="compact"
      :disabled="disabled||(!draft.views[view.id]&&choices(view,active.fields).length<view.fields.length)"
      :model-value="!!draft.views[view.id]" @update:model-value="toggle(view,$event)"/>
    <span v-if="choices(view,active.fields).length<view.fields.length">{{ $label(view.id==='kanban'?'需要选项、字典、是非或人员字段':view.id==='gantt'?'需要两个日期或日期时间字段':'需要日期或日期时间字段') }}</span>
    <template v-else-if="draft.views[view.id]">
     <v-select v-for="[key,label] in view.fields" :key="key" v-model="draft.views[view.id][key]"
       :items="choices(view,active.fields).filter(f=>key!=='end'||f.key!==draft.views[view.id].start)"
       @update:model-value="value=>{if(key==='start'&&draft.views[view.id].end===value)delete draft.views[view.id].end}"
       item-title="label" item-value="key" :disabled="disabled" :label="$label(label)" density="compact" hide-details/>
    </template>
   </div>
   <p v-if="incomplete" class="text-error">{{ $label('请为已启用的视图选择字段') }}</p>
  </section>
  <v-btn color="primary" :loading="busy" :disabled="disabled||incomplete||!draft.columns.length"  @click="emit('save')">{{ $label("保存视图设计") }}</v-btn>
 </v-card-text></v-card>
</template>
<style scoped>
.view-settings{margin:24px 0}.view-settings p,.view-item span{color:var(--muted);font-size:13px}
.view-settings p{margin:6px 0 14px}.view-item{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:10px 0;border-top:1px solid var(--line)}
.view-item .v-switch{flex:0 0 145px}.view-item .v-select{flex:1 1 170px;max-width:320px}

.designer-description{color:var(--muted);margin-bottom:20px}.columns-heading{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0 8px}.columns-heading strong{font-size:14px;margin-right:auto}
.column-order{background:transparent;margin-bottom:20px}.column-order :deep(.v-list-item){margin:4px 0;border:1px solid var(--line);border-radius:7px;min-width:0}.column-order :deep(.v-list-item[draggable=true]){cursor:grab}.column-order :deep(.is-dragging){opacity:.45}.column-number{font-size:12px;color:var(--muted);width:24px;text-align:center}
.list-preview{margin:0 0 24px;border:1px solid var(--line);border-radius:8px;overflow:hidden}.list-preview h3{font-size:13px;padding:12px;background:var(--panel-soft)}.list-preview :deep(th){white-space:nowrap;color:var(--strong)}
</style>
