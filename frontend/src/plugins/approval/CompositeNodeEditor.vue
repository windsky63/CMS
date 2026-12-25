<script setup>
import AssigneePicker from './AssigneePicker.vue'
import NodeRules from './NodeRules.vue'
defineProps({node:Object,members:Array,departments:Array,fields:Array,depth:{type:Number,default:0}})
function add(node,kind){
 const child={name:kind==='cc'?'抄送节点':kind==='subprocess'?'子流程':'审批节点',kind,mode:'all',users:[]}
 if(kind==='subprocess')child.children=[{name:'内部审批',kind:'approval',mode:'all',users:[]}]
 node.children ||= []
 node.children.push(child)
}
</script>
<template>
 <div class="composite-editor">
  <p>{{node.kind==='join'?$label('组内审批同时开始，全部通过后继续。任一驳回则结束流程。'):$label('按内部节点顺序执行，全部完成后返回父流程。')}}</p>
  <v-card v-for="(child,index) in node.children" :key="index" variant="outlined" class="pa-3 my-3">
   <v-text-field v-model="child.name" :label="'内部节点 '+(index+1)"/>
   <div class="d-flex"><v-btn icon="mdi-arrow-up" size="x-small" variant="text" :aria-label="$label(&quot;上移内部节点&quot;)" :disabled="index===0" @click="node.children.splice(index-1,0,node.children.splice(index,1)[0])"/><v-btn icon="mdi-delete-outline" size="x-small" variant="text" :aria-label="$label(&quot;删除内部节点&quot;)" @click="node.children.splice(index,1)"/></div>
   <CompositeNodeEditor v-if="child.kind==='subprocess'" :node="child" :members="members" :departments="departments" :fields="fields" :depth="depth+1"/>
   <template v-else>
    <AssigneePicker :node="child" :members="members" :departments="departments"/>
    <NodeRules :node="child" :fields="fields"/>
    <v-select v-if="child.kind==='approval'" v-model="child.mode" :items="[{title:$label('全部人员通过'),value:'all'},{title:$label('任一人员通过'),value:'any'}]" :label="$label(&quot;内部节点通过规则&quot;)"/>
   </template>
  </v-card>
  <v-btn size="small" prepend-icon="mdi-plus" @click="add(node,'approval')">{{ $label("添加审批节点") }}</v-btn>
  <v-btn v-if="node.kind==='subprocess'" size="small" @click="add(node,'cc')">{{ $label("添加抄送") }}</v-btn>
  <v-btn v-if="node.kind==='subprocess' && depth<2" size="small" @click="add(node,'subprocess')">{{ $label("添加子流程") }}</v-btn>
 </div>
</template>
<style scoped>.composite-editor>p{font-size:12px;line-height:1.7;color:var(--muted)}</style>
