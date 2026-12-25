<script setup>
import RoleScopeBranch from './RoleScopeBranch.vue'
defineProps({applications:{type:Array,default:()=>[]},modelValue:{type:Array,default:()=>[]},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
function toggleApplication(grants,id,enabled){
  const next=grants.filter(item=>item.projectId!==id)
  if(enabled)next.push({projectId:id,allForms:false,groups:[],tables:[]})
  emit('update:modelValue',next)
}
function update(grants,id,key,value){emit('update:modelValue',grants.map(item=>item.projectId===id?{...item,[key]:value}:item))}
function toggle(grants,grant,key,id,value){update(grants,grant.projectId,key,value?[...new Set([...grant[key],id])]:grant[key].filter(item=>item!==id))}
function nodes(app){
  const used=new Set()
  function collect(items){return items.flatMap(node=>node.kind==='group'?[{...node,children:collect(node.children||[])}]:node.kind==='form'?(used.add(node.table_id),[node]):[])}
  const result=collect(app.nodes||[])
  return [...result,...app.tables.filter(table=>!used.has(table.id)).map(table=>({id:`form-${table.id}`,kind:'form',name:table.name,table_id:table.id}))]
}
</script>
<template>
  <div class="role-scope-tree" :aria-label="$label(&quot;应用与表单访问范围&quot;)">
    <details v-for="app in applications" :key="app.id" class="scope-application" :open="!!modelValue.find(item=>item.projectId===app.id)">
      <summary class="scope-application-row">
        <v-checkbox-btn :id="`scope-app-${app.id}`" :model-value="!!modelValue.find(item=>item.projectId===app.id)" :disabled="disabled" :aria-label="app.name" color="primary" @click.stop @update:model-value="toggleApplication(modelValue,app.id,$event)"/>
        <v-icon icon="mdi-application-outline" size="19" color="primary"/><span class="scope-label">{{app.name}}</span><v-icon class="scope-arrow" icon="mdi-chevron-right" size="18"/>
      </summary>
      <template v-for="grant in modelValue.filter(item=>item.projectId===app.id)" :key="grant.projectId">
        <div class="scope-all"><v-checkbox :model-value="grant.allForms" :label="$label(&quot;全部层级和表单（包含以后新增）&quot;)" hide-details density="compact" color="primary" :disabled="disabled" @update:model-value="update(modelValue,app.id,'allForms',$event)"/></div>
        <RoleScopeBranch :nodes="nodes(app)" :prefix="app.id" :grant="grant" :inherited="grant.allForms" :disabled="disabled" @group="(id,value)=>toggle(modelValue,grant,'groups',id,value)" @table="(id,value)=>toggle(modelValue,grant,'tables',id,value)"/>
        <p v-if="!app.tables.length&&!app.nodes.length" class="scope-empty"> {{ $label("暂无层级或表单") }} </p>
      </template>
      <p v-if="!modelValue.some(item=>item.projectId===app.id)" class="scope-empty"> {{ $label("勾选应用后可设置下级访问范围") }} </p>
    </details>
    <p v-if="!applications.length" class="scope-empty"> {{ $label("暂无可授权的应用") }} </p>
  </div>
</template>
<style scoped>
.role-scope-tree{border:1px solid var(--line);border-radius:8px;overflow:hidden}.scope-application{padding:6px 12px 8px}.scope-application+.scope-application{border-top:1px solid var(--line)}.scope-application-row{display:flex;align-items:center;gap:8px;min-height:42px;cursor:pointer;list-style:none}.scope-application-row::-webkit-details-marker{display:none}.scope-application-row :deep(.v-selection-control){flex:0 0 32px;min-height:32px}.scope-application-row :deep(.v-selection-control__wrapper),.scope-application-row :deep(.v-selection-control__input){width:32px;height:32px}.scope-application-row .scope-label{flex:1;min-width:0;font-weight:600;font-size:13px;cursor:pointer;overflow-wrap:anywhere}.scope-arrow{margin-left:auto;color:var(--muted)}details[open]>.scope-application-row>.scope-arrow{transform:rotate(90deg)}.scope-all{padding-left:22px;margin-left:18px;border-left:1px solid var(--line)}.scope-all :deep(.v-label){font-size:12px}.scope-empty{padding:10px 16px 10px 42px;font-size:12px;color:var(--muted)}
</style>
