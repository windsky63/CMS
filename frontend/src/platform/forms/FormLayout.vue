<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { completeLayout } from './formLayout'
import { fieldStyle } from './fieldLayout'
const props=defineProps({layout:Array,fields:{type:Array,default:()=>[]},design:Boolean,selected:String,disabled:Boolean})
const emit=defineEmits(['select-layout','drop-field','edit-layout','place-layout','remove-layout'])
const tabs=reactive({}),dropTarget=ref(null)
const nodes=computed(()=>completeLayout(props.layout,props.fields))
watch(nodes,items=>{for(const node of items)if(node.type==='tabs'&&(tabs[node.id]??0)>=node.pages.length)tabs[node.id]=0})
const field=key=>props.fields.find(item=>item.key===key)
function edit(node,patch){if(!props.disabled)emit('edit-layout',{id:node.id,patch})}
function pageTitle(node,index,value){edit(node,{pages:node.pages.map((page,i)=>i===index?{...page,title:value}:page)})}
function addPage(node){edit(node,{pages:[...node.pages,{title:`标签 ${node.pages.length+1}`,fields:[]}]});tabs[node.id]=node.pages.length}
function removePage(node,index){edit(node,{pages:node.pages.filter((_,i)=>i!==index)})}
function start(event,node){
 if(!props.design||props.disabled||event.target.closest('[data-field-key],input,textarea'))return
 event.stopPropagation();event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('application/erp-layout-node',node.id);emit('select-layout',node.id)
}
const layoutDrag=event=>['application/erp-layout-node','application/erp-layout'].some(type=>event.dataTransfer.types.includes(type))
function dragover(event,node){
 if(!props.design||props.disabled||!layoutDrag(event))return
 event.preventDefault();event.stopPropagation()
 const box=event.currentTarget.getBoundingClientRect()
 dropTarget.value={target:node?.id||null,position:node&&event.clientY<box.top+box.height/2?'before':'after'}
}
function dropLayout(event,node){
 if(!props.design||props.disabled||!layoutDrag(event))return
 dragover(event,node);event.preventDefault();event.stopPropagation()
 emit('place-layout',{id:event.dataTransfer.getData('application/erp-layout-node')||null,type:event.dataTransfer.getData('application/erp-layout')||null,...dropTarget.value});dropTarget.value=null
}
function dropField(event,node,page){
 if(!props.design||props.disabled)return
 if(!['columns','tabs'].includes(node.type)){if(event.dataTransfer.types.includes('application/erp-field')){event.preventDefault();event.stopPropagation()}return}
 const key=event.dataTransfer.getData('application/erp-field')
 if(key){event.preventDefault();event.stopPropagation();emit('drop-field',{key,id:node.id,page})}
}
const dropClass=node=>({'layout-drop-before':dropTarget.value?.target===node.id&&dropTarget.value.position==='before','layout-drop-after':dropTarget.value?.target===node.id&&dropTarget.value.position==='after'})
</script>
<template>
 <div class="form-layout form-field-grid" @dragover.self="dragover($event)" @drop.self="dropLayout($event)">
  <template v-for="node in nodes" :key="node.id">
   <div v-if="node.type==='field'" class="form-layout-field" :class="dropClass(node)" :style="fieldStyle(field(node.key))" :data-layout-node="node.id" @dragover.capture="dragover($event,node)" @drop.capture="dropLayout($event,node)"><slot :field="field(node.key)"/></div>
   <section v-else class="form-layout-block" :class="[`layout-${node.type}`,{'is-design':design,'is-layout-selected':selected===node.id},dropClass(node)]" :data-layout-id="node.id" :draggable="design&&!disabled" @dragstart="start($event,node)" @dragend="dropTarget=null" @click="design&&emit('select-layout',node.id)" @dragover.capture="dragover($event,node)" @drop.capture="dropLayout($event,node)" @dragover="design&&!disabled&&['columns','tabs'].includes(node.type)&&$event.preventDefault()" @drop="dropField($event,node)">
    <div v-if="design" class="layout-canvas-tools" @click.stop><v-icon icon="mdi-drag" size="18"/><span class="layout-tool-spacer"/><template v-if="node.type==='columns'"><v-btn icon="mdi-table-column-remove" size="x-small" variant="text" :disabled="disabled||node.columns<=2" :aria-label="$label('减少一列')" v-tooltip:bottom="$label('减少一列')" @click="edit(node,{columns:node.columns-1})"/><v-btn icon="mdi-table-column-plus-after" size="x-small" variant="text" :disabled="disabled||node.columns>=4" :aria-label="$label('增加一列')" v-tooltip:bottom="$label('增加一列')" @click="edit(node,{columns:node.columns+1})"/></template><v-btn icon="mdi-delete-outline" size="x-small" variant="text" color="error" :disabled="disabled" :aria-label="$label('删除布局控件')" v-tooltip:bottom="$label('删除布局控件')" @click="emit('remove-layout',node.id)"/></div>
    <slot v-if="node.type==='detail'" name="detail" :node="node"/>
    <div v-else-if="node.type==='group'"  class="layout-divider"><input v-if="design" :value="node.title" :aria-label="$label('分组标题')" class="layout-inline-title" maxlength="120" :disabled="disabled" @input="edit(node,{title:$event.target.value})"/><h3 v-else>{{ node.title }}</h3><span/></div>
    <template v-else-if="node.type==='description'"><textarea v-if="design" :value="node.text" :aria-label="$label('描述说明')" class="layout-inline-description" maxlength="2000" rows="2" :disabled="disabled" @input="edit(node,{text:$event.target.value})"/><p v-else class="layout-description">{{ node.text }}</p></template>
    <template v-else-if="node.type==='tabs'">
     <div v-if="design" class="layout-canvas-tabs"><div v-for="(page,index) in node.pages" :key="index" class="layout-canvas-tab" :class="{active:(tabs[node.id]??0)===index}" @click="tabs[node.id]=index"><input :value="page.title" :aria-label="$label('标签名称')" maxlength="120" :disabled="disabled" @focus="tabs[node.id]=index" @input="pageTitle(node,index,$event.target.value)"/><v-btn v-if="node.pages.length>1" icon="mdi-close" size="x-small" variant="text" :aria-label="$label('删除标签')" :disabled="disabled" @click.stop="removePage(node,index)"/></div><v-btn icon="mdi-plus" size="small" variant="text" :aria-label="$label('添加标签')" v-tooltip:bottom="$label('添加标签')" :disabled="disabled||node.pages.length>=12" @click.stop="addPage(node)"/></div>
     <v-tabs v-else v-model="tabs[node.id]" color="primary" density="compact" show-arrows><v-tab v-for="(page,index) in node.pages" :key="index" :value="index">{{ page.title }}</v-tab></v-tabs>
     <v-window :model-value="tabs[node.id]??0" :touch="false"><v-window-item v-for="(page,index) in node.pages" :key="index" :value="index" eager><div class="layout-inner form-field-grid" @dragover="design&&!disabled&&$event.preventDefault()" @drop="dropField($event,node,index)"><div v-for="key in page.fields" :key="key" class="form-layout-field" :style="fieldStyle(field(key))"><slot :field="field(key)"/></div><span v-if="design&&!page.fields.length" class="layout-placeholder">{{ $label('拖入字段到此处') }}</span></div></v-window-item></v-window>
    </template>
    <template v-else>
     <input v-if="design&&node.title" :value="node.title" :aria-label="$label('分组标题')" class="layout-inline-title" maxlength="120" :disabled="disabled" @input="edit(node,{title:$event.target.value})"/><h3 v-else-if="node.title" class="layout-group-title">{{ node.title }}</h3>
     <div class="layout-inner form-field-grid layout-columns-grid" :style="{'--layout-columns':node.columns}"><div v-for="key in node.fields" :key="key" class="form-layout-field" :style="fieldStyle(field(key))"><slot :field="field(key)"/></div><span v-if="design&&!node.fields.length" class="layout-placeholder">{{ $label('拖入字段到此处') }}</span></div>
    </template>
   </section>
  </template>
 </div>
</template>
<style scoped>
.form-layout-block{grid-column:1/-1;min-width:0;position:relative}.layout-divider{display:flex;align-items:center;gap:16px;min-height:34px}.layout-divider>h3,.layout-inline-title{font-size:15px;font-weight:600;flex:none}.layout-divider>span{height:1px;background:var(--line);flex:1}.layout-inline-title{width:200px;max-width:70%;padding:5px 0;border:0;border-bottom:1px solid transparent;color:var(--text);background:transparent;outline:none}.layout-inline-title:focus{border-bottom-color:rgb(var(--v-theme-primary))}.layout-inline-description{display:block;width:100%;border:0;resize:vertical;outline:none;padding:6px 0;line-height:1.8;color:var(--muted);background:transparent;font-size:13px}.layout-inline-description:focus{box-shadow:0 1px rgb(var(--v-theme-primary))}.layout-group-title{font-size:15px;margin-bottom:16px}.layout-description{white-space:pre-wrap;overflow-wrap:anywhere;color:var(--muted);font-size:13px;line-height:1.8;margin:0}.layout-inner{padding:12px 0}.layout-columns-grid{grid-template-columns:repeat(var(--layout-columns),minmax(0,1fr))}.layout-columns-grid>.form-layout-field{grid-column:auto!important}.is-design{border:1px dashed var(--line);border-radius:8px;padding:12px;cursor:grab}.is-design:hover,.is-layout-selected{border-color:rgb(var(--v-theme-primary))}.layout-placeholder{grid-column:1/-1;padding:16px;color:var(--muted);font-size:12px;text-align:center}.form-layout-field{min-width:0;position:relative}.layout-canvas-tools{display:flex;align-items:center;gap:4px;margin-bottom:8px;color:var(--muted);height:24px;cursor:grab}.layout-tool-spacer{flex:1}.layout-canvas-tools :deep(.v-btn){width:24px;height:24px}.layout-group.is-design{padding:6px 38px 6px 32px}.layout-group>.layout-canvas-tools{position:absolute;left:5px;right:5px;top:50%;transform:translateY(-50%);margin:0;pointer-events:none}.layout-group>.layout-canvas-tools>.v-icon,.layout-group>.layout-canvas-tools>.v-btn{pointer-events:auto}.layout-group .layout-inline-title{width:140px}.layout-canvas-tabs{display:flex;align-items:center;gap:8px;overflow-x:auto;border-bottom:1px solid var(--line)}.layout-canvas-tab{display:flex;align-items:center;gap:4px;min-width:0;padding:4px 6px;border-bottom:2px solid transparent}.layout-canvas-tab.active{border-bottom-color:rgb(var(--v-theme-primary));color:rgb(var(--v-theme-primary))}.layout-canvas-tab>input{width:120px;min-width:60px;background:transparent;outline:none;font:inherit;font-size:13px;padding:6px 2px;color:inherit;border:0}.layout-drop-before:before,.layout-drop-after:after{content:'';position:absolute;left:0;right:0;height:3px;background:rgb(var(--v-theme-primary));z-index:3;pointer-events:none}.layout-drop-before:before{top:-9px}.layout-drop-after:after{bottom:-9px}@media(max-width:600px){.layout-columns-grid{grid-template-columns:1fr}}
</style>
