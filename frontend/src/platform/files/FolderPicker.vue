<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { fetchFolders } from './api'
import FileIcon from '../icons/FileIcon.vue'
const props=defineProps({tableId:Number,disabled:Boolean,excludedId:Number,excludedIds:{type:Array,default:()=>[]}})
const folder=defineModel({default:null})
const rows=ref([]),ancestors=ref([]),page=ref(1),total=ref(0),loading=ref(false),error=ref('')
let generation=0
async function load(){
 const current=++generation;loading.value=true;error.value=''
 try{const data=await fetchFolders({table_id:props.tableId||'',parent_id:folder.value||'root',page:page.value});if(current!==generation)return;rows.value=data.folders;ancestors.value=data.breadcrumbs;total.value=data.total}
 catch(cause){if(current===generation)error.value=cause.message}
 finally{if(current===generation)loading.value=false}
}
function open(id){folder.value=id;page.value=1}
watch([folder,()=>props.tableId],()=>{page.value=1;load()},{immediate:true})
onBeforeUnmount(()=>generation++)
</script>
<template><div class="folder-picker"><nav :aria-label="$label('目标文件夹路径')"><v-btn size="small" variant="text" :disabled="disabled||loading" @click="open(null)">{{ $label('根目录') }}</v-btn><template v-for="item in ancestors" :key="item.id"><v-icon icon="mdi-chevron-right" size="16"/><v-btn size="small" variant="text" :disabled="disabled||loading" @click="open(item.id)">{{ item.name }}</v-btn></template></nav><v-alert v-if="error" type="error" variant="tonal">{{ $label(error) }}</v-alert><v-progress-linear v-if="loading" indeterminate/><div class="folder-picker-list"><button v-for="item in rows" :key="item.id" type="button" :disabled="disabled||loading||item.id===excludedId||excludedIds.includes(item.id)" @click="open(item.id)"><FileIcon folder/>{{ item.name }}<v-icon icon="mdi-chevron-right" size="18"/></button><p v-if="!loading&&!rows.length">{{ $label('此处没有子文件夹，可直接选择当前位置') }}</p></div><v-pagination v-if="total>50" v-model="page" :length="Math.ceil(total/50)" :total-visible="4" :disabled="disabled||loading" @update:model-value="load"/></div></template>
<style scoped>.folder-picker nav{display:flex;align-items:center;flex-wrap:wrap;margin-bottom:12px}.folder-picker-list{height:300px;overflow:auto;border:1px solid var(--line);border-radius:8px}.folder-picker-list button{display:flex;align-items:center;gap:12px;padding:12px;width:100%;text-align:left}.folder-picker-list button:hover{background:var(--panel-soft)}.folder-picker-list button:disabled{opacity:.4}.folder-picker-list button>.v-icon:last-child{margin-left:auto}.folder-picker-list p{font-size:13px;color:var(--muted);padding:20px}</style>
