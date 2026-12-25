<script setup>
import MenuIcon from './MenuIcon.vue'
defineProps({nodes:{type:Array,default:()=>[]},grant:{type:Object,required:true},prefix:Number,inherited:Boolean,disabled:Boolean})
const emit=defineEmits(['group','table'])
</script>
<template>
  <div class="scope-branch">
    <template v-for="node in nodes" :key="node.id">
      <details v-if="node.kind==='group'" class="scope-folder">
        <summary class="scope-row">
          <v-checkbox-btn :id="`scope-${prefix}-${node.id}`" :model-value="inherited||grant.groups.includes(node.id)" :disabled="disabled||inherited" :aria-label="$label(&quot;允许访问层级 {p0}&quot;,{p0:(node.name)})" color="primary" @click.stop @update:model-value="emit('group',node.id,$event)"/>
          <MenuIcon name="folder"/><span class="scope-label">{{node.name}}</span>
          <span v-if="inherited" class="scope-inherited"> {{ $label("继承") }} </span><v-icon class="scope-arrow" icon="mdi-chevron-right" size="18"/>
        </summary>
        <RoleScopeBranch :nodes="node.children||[]" :grant="grant" :prefix="prefix" :inherited="inherited||grant.groups.includes(node.id)" :disabled="disabled" @group="(id,value)=>emit('group',id,value)" @table="(id,value)=>emit('table',id,value)"/>
      </details>
      <div v-else-if="node.kind==='form'" class="scope-row scope-form">
        <v-checkbox-btn :id="`scope-${prefix}-table-${node.table_id}`" :model-value="inherited||grant.tables.includes(node.table_id)" :disabled="disabled||inherited" :aria-label="$label(&quot;允许访问表单 {p0}&quot;,{p0:(node.name)})" color="primary" @update:model-value="emit('table',node.table_id,$event)"/>
        <MenuIcon name="document"/><span class="scope-label">{{node.name}}</span><span v-if="inherited" class="scope-inherited"> {{ $label("继承") }} </span>
      </div>
    </template>
  </div>
</template>
<style scoped>
.scope-branch{padding-left:22px;border-left:1px solid var(--line);margin-left:18px}.scope-row{display:flex;align-items:center;gap:8px;min-height:40px;padding:2px 8px 2px 0;border-radius:5px;font-size:13px;color:var(--text)}.scope-row:hover{background:var(--panel-soft)}summary{list-style:none;cursor:pointer}summary::-webkit-details-marker{display:none}.scope-row :deep(.v-selection-control){flex:0 0 32px;min-height:32px}.scope-row :deep(.v-selection-control__wrapper),.scope-row :deep(.v-selection-control__input){width:32px;height:32px}.scope-row .scope-label{flex:1;min-width:0;overflow-wrap:anywhere;cursor:pointer}.scope-row :deep(svg){width:18px;height:18px;flex-shrink:0}.scope-arrow{margin-left:auto;color:var(--muted)}details[open]>summary>.scope-arrow{transform:rotate(90deg)}.scope-inherited{font-size:11px;color:var(--muted);flex-shrink:0}.scope-form{padding-right:34px}
</style>
