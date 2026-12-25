<script setup>
import {ref,nextTick,watch} from 'vue'
const props=defineProps({item:Object,editable:Boolean,disabled:Boolean})
const emit=defineEmits(['rename','activate'])
const editing=ref(false),draft=ref(''),input=ref(null)
let original=''
async function begin(){
 if(!props.editable||props.disabled)return
 emit('activate');original=props.item.title;draft.value=original;editing.value=true
 await nextTick();input.value?.focus();input.value?.select()
}
function change(event){draft.value=event.target.value;emit('rename',props.item.id,draft.value)}
function commit(){if(!editing.value)return;editing.value=false;emit('rename',props.item.id,draft.value.trim()||original)}
function cancel(){if(!editing.value)return;editing.value=false;emit('rename',props.item.id,original)}
function keydown(event){
 if(event.isComposing)return
 if(event.key==='Enter'||event.key==='Escape'){event.preventDefault();event.stopPropagation();event.key==='Enter'?commit():cancel()}
}
watch(()=>props.disabled,value=>{if(value)editing.value=false})
</script>
<template>
 <div v-if="item.kind!=='text'||editable" class="widget-title">
  <input v-if="editing" ref="input" class="widget-title-input" :value="draft" maxlength="120" :disabled="disabled" :aria-label="$label('组件名称')" @input="change" @blur="commit" @keydown="keydown" @pointerdown.stop @click.stop @dblclick.stop/>
  <component v-else :is="item.kind==='text'?'span':'h3'" class="widget-title-display" :class="{'text-caption text-medium-emphasis':item.kind==='text'}" :tabindex="editable&&!disabled?0:undefined" v-tooltip:bottom="{text:$label('双击修改标题'),disabled:!editable||disabled}" @dblclick.stop="begin" @keydown.enter.prevent.stop="begin" @keydown.f2.prevent.stop="begin">{{item.title}}</component>
 </div>
</template>
<style scoped>
.widget-title{min-width:0;flex:0 1 auto}.widget-title-display{font-size:15px;overflow-wrap:anywhere;outline-offset:3px}.widget-title-input{width:100%;min-width:80px;max-width:280px;box-sizing:border-box;padding:2px 5px;border:1px solid rgb(var(--v-theme-primary));border-radius:4px;background:var(--panel);color:var(--text);font:inherit;font-size:15px;outline:none}
</style>
