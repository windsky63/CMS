<script setup>
import { computed, reactive } from 'vue'
import MenuIcon from './MenuIcon.vue'
import MenuLabel from './MenuLabel.vue'

const props = defineProps({ nodes: Array, selected: [Number, String], editable: Boolean,
  disabled: Boolean, expanded: Boolean, expandedGroups: Object, depth: { type: Number, default: 0 }, dragState: Object })
const emit = defineEmits(['select', 'edit', 'move', 'toggle-group'])
function toggleGroup(event,node){if(!props.expanded)emit('toggle-group',{id:node.id,open:event.currentTarget.open})}
const localDrag = reactive({ source: null, target: null, position: null })
const drag = computed(() => props.dragState || localDrag)
function startDrag(event, node) {
  if (!props.editable || props.disabled || event.target.closest('.menu-edit')) {
    event.preventDefault()
    return
  }
  event.stopPropagation()
  drag.value.source = node.id
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('application/x-erp-menu-node', node.id)
}
function endDrag() {
  Object.assign(drag.value, { source: null, target: null, position: null })
}
function dragOver(event, node) {
  if (!props.editable || props.disabled || !drag.value.source || drag.value.source === node.id) return
  event.preventDefault()
  event.stopPropagation()
  const rect = event.currentTarget.getBoundingClientRect()
  const ratio = (event.clientY - rect.top) / rect.height
  drag.value.target = node.id
  drag.value.position = node.kind === 'group' && ratio >= .25 && ratio <= .75
    ? 'inside' : ratio < .5 ? 'before' : 'after'
  event.dataTransfer.dropEffect = 'move'
}
function drop(event, node) {
  event.preventDefault()
  event.stopPropagation()
  if (props.editable && !props.disabled && drag.value.source && drag.value.target === node.id) {
    emit('move', { sourceId: drag.value.source, targetId: node.id, position: drag.value.position })
    if (drag.value.position === 'inside') event.currentTarget.parentElement.open = true
  }
  endDrag()
}
function rowClass(node) {
  return { 'is-dragging': drag.value.source === node.id,
    ['drop-' + drag.value.position]: drag.value.target === node.id }
}
</script>
<template>
  <div class="menu-tree" :class="{'menu-tree-root':depth===0}" :style="{'--menu-depth':depth}">
    <template v-for="node in nodes" :key="node.id">
      <details v-if="node.kind === 'group'" :data-node-id="node.id" :open="expanded||expandedGroups?.[node.id]===true" @toggle="toggleGroup($event,node)">
        <summary class="menu-row" :class="rowClass(node)" :draggable="editable && !disabled"
          @dragstart="startDrag($event,node)" @dragend="endDrag" @dragover="dragOver($event,node)"
          @dragleave="drag.target===node.id&&(drag.target=null)" @drop="drop($event,node)">
          <MenuIcon :name="node.icon || 'folder'" :color="node.color"/>
          <MenuLabel :text="node.name"/>
          <v-btn v-if="editable" class="menu-edit" icon="mdi-dots-horizontal" size="x-small" variant="text"
            :disabled="disabled" :aria-label="$label(&quot;设置分组 {p0}&quot;,{p0:(node.name)})" @click.prevent="emit('edit',node)"/>
          <span class="menu-chevron" aria-hidden="true"><v-icon icon="mdi-chevron-down" size="18"/></span>
        </summary>
        <ApplicationTree :nodes="node.children" :selected="selected" :editable="editable" :disabled="disabled"
          :depth="depth+1" :drag-state="drag" :expanded="expanded" :expanded-groups="expandedGroups" @toggle-group="emit('toggle-group',$event)" @select="emit('select',$event)" @edit="emit('edit',$event)" @move="emit('move',$event)"/>
      </details>
      <div v-else class="form-item menu-row" :data-node-id="node.id"
        :class="{...rowClass(node),active:selected === (node.kind==='dashboard'?node.id:node.table_id)}"
        :draggable="editable && !disabled" @dragstart="startDrag($event,node)" @dragend="endDrag"
        @dragover="dragOver($event,node)" @dragleave="drag.target===node.id&&(drag.target=null)" @drop="drop($event,node)">
        <button class="menu-select" :disabled="disabled" @click="emit('select',node.kind==='dashboard'?node.id:node.table_id)">
          <MenuIcon :name="node.icon || (node.kind==='dashboard'?'chart':'document')" :color="node.color"/>
          <MenuLabel :text="node.name"/>
        </button>
        <v-btn v-if="editable" class="menu-edit" icon="mdi-dots-horizontal" size="x-small" variant="text"
          :disabled="disabled" :aria-label="`${node.kind==='dashboard'?$label('设置看板'):$label('设置表单')} ${node.name}`" @click="emit('edit',node)"/>
        <span class="menu-chevron menu-chevron-placeholder" aria-hidden="true"/>
      </div>
    </template>
  </div>
</template>
<style scoped>
.menu-tree{position:relative;min-width:0}.menu-tree-root{padding:4px 0}
.menu-row{position:relative;display:flex;align-items:center;gap:8px;height:42px;min-width:0;margin:3px 0 3px calc(var(--menu-depth)*20px);padding:0 6px 0 10px;border-radius:8px;color:var(--sidebar-text);font-size:13px;font-weight:600}
summary{cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
.menu-select{display:flex;align-items:center;gap:8px;flex:1;min-width:0;height:42px;text-align:left;padding:0}
.menu-edit,.menu-chevron{flex:0 0 28px;width:28px;min-width:28px;height:28px;display:inline-flex;align-items:center;justify-content:center}
.menu-edit{padding:0;font-size:12px}.menu-edit :deep(.v-icon){font-size:18px}
.menu-chevron{pointer-events:none}.menu-chevron-placeholder{visibility:hidden}
details:not([open])>summary .menu-chevron{transform:rotate(-90deg)}
.menu-row:hover{background:var(--sidebar-hover)}.form-item.active{background:var(--sidebar-active);color:var(--sidebar-active-text)}
.menu-row[draggable=true]{cursor:grab}.menu-row.is-dragging{opacity:.45}
.menu-row.drop-before::before,.menu-row.drop-after::after{content:'';position:absolute;left:10px;right:6px;height:2px;background:rgb(var(--v-theme-primary));pointer-events:none;z-index:1}
.menu-row.drop-before::before{top:-2px}.menu-row.drop-after::after{bottom:-2px}
.menu-row.drop-inside{outline:2px solid rgb(var(--v-theme-primary));outline-offset:-2px;background:var(--sidebar-active)}
button:focus-visible,summary:focus-visible{outline:2px solid var(--sidebar-active-text);outline-offset:2px}
</style>
