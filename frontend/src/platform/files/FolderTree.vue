<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { fetchFolders } from './api'
import FileIcon from '../icons/FileIcon.vue'
const props=defineProps({parentId:{default:null},tableId:Number,currentId:Number,refresh:Number,depth:{type:Number,default:0},disabled:Boolean,folderLoader:Function})
const emit=defineEmits(['open'])
const rows=ref([]),expanded=ref([]),loading=ref(false),page=ref(1),total=ref(0),error=ref('')
let generation=0
async function load(append=false){
 const current=++generation;loading.value=true;error.value=''
 try{const data=await (props.folderLoader||fetchFolders)({table_id:props.tableId||'',parent_id:props.parentId||'root',page:page.value});if(current!==generation)return;rows.value=append?[...rows.value,...data.folders]:data.folders;total.value=data.total}
 catch(cause){if(current===generation)error.value=cause.message}
 finally{if(current===generation)loading.value=false}
}
function expand(id){expanded.value=expanded.value.includes(id)?expanded.value.filter(item=>item!==id):[...expanded.value,id]}
watch([()=>props.parentId,()=>props.tableId,()=>props.refresh],()=>{page.value=1;load()},{immediate:true})
onBeforeUnmount(()=>generation++)
</script>
<template><div class="folder-tree" role="group"><div v-for="item in rows" :key="item.id"><div class="tree-row" :class="{active:item.id===currentId}" :style="{paddingLeft:(depth*14+8)+'px'}"><button type="button" class="tree-toggle" :disabled="disabled" :aria-label="$label('展开或收起文件夹 {name}',{name:item.name})" :aria-expanded="expanded.includes(item.id)" @click="expand(item.id)"><v-icon :icon="expanded.includes(item.id)?'mdi-chevron-down':'mdi-chevron-right'" size="16"/></button><button type="button" class="tree-folder" :disabled="disabled" @click="emit('open',item.id)"><FileIcon folder :size="20"/><span>{{item.name}}</span></button></div><FolderTree v-if="expanded.includes(item.id)" :parent-id="item.id" :table-id="tableId" :current-id="currentId" :refresh="refresh" :depth="depth+1" :disabled="disabled" :folder-loader="folderLoader" @open="emit('open',$event)"/></div><v-progress-linear v-if="loading" indeterminate height="2"/><button v-if="!loading&&rows.length<total" type="button" class="tree-more" :disabled="disabled" @click="page++;load(true)">{{ $label('加载更多文件夹') }}</button><p v-if="error" class="tree-error">{{ $label(error) }}</p></div></template>
<style scoped>.tree-row{display:flex;align-items:center;min-height:34px;border-radius:5px;margin:1px 6px;color:var(--text)}.tree-row:hover{background:var(--panel-soft)}.tree-row.active{background:rgba(var(--v-theme-primary),.1);color:rgb(var(--v-theme-primary))}.tree-toggle{display:grid;place-items:center;width:22px;height:30px;flex:none;color:var(--muted)}.tree-folder{display:flex;align-items:center;gap:8px;flex:1;min-width:0;text-align:left;font-size:12px;padding:6px 8px 6px 0}.tree-folder span{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.tree-more{padding:10px 24px;color:rgb(var(--v-theme-primary));font-size:12px}.tree-error{font-size:12px;color:rgb(var(--v-theme-error));padding:10px}</style>
