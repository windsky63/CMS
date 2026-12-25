<script setup>
import { computed, ref, watch } from 'vue'
import FileIcon from '../icons/FileIcon.vue'
const props=defineProps({files:{type:Array,default:()=>[]},disabled:Boolean,editable:Boolean})
const emit=defineEmits(['remove','clear'])
const search=ref(''),page=ref(1)
const rows=computed(()=>props.files.map((file,index)=>({file,index})).filter(({file})=>file.name.toLocaleLowerCase().includes((search.value||'').trim().toLocaleLowerCase())))
const visible=computed(()=>rows.value.slice((page.value-1)*5,page.value*5))
const bytes=computed(()=>props.files.reduce((sum,file)=>sum+(file.size||0),0))
const size=value=>value>=1048576?`${(value/1048576).toFixed(1)} MB`:`${Math.ceil(value/1024)} KB`
watch(search,()=>{page.value=1})
watch(()=>rows.value.length,()=>{page.value=Math.min(page.value,Math.max(1,Math.ceil(rows.value.length/5)))})
</script>
<template>
 <div v-if="files.length" class="selected-files" @click.stop @keydown.stop>
  <div class="selected-files-summary"><span><v-icon icon="mdi-file-check-outline" size="18"/> {{ $label("已选") }} {{files.length}} {{ $label("个文件 ·") }} {{size(bytes)}}</span><v-btn size="small" variant="text" :disabled="disabled" @click="emit('clear')">{{ $label("清空") }}</v-btn></div>
  <v-text-field v-if="files.length>5" v-model="search" :label="$label(&quot;搜索文件名&quot;)" prepend-inner-icon="mdi-magnify" clearable hide-details density="compact" class="my-2"/>
  <div class="selected-files-preview">
   <div v-for="{file,index} in visible" :key="index" class="selected-files-row">
    <FileIcon :name="file.name" :size="32" class="selected-file-icon"/>
    <div class="selected-files-name"><strong>{{file.name}}</strong><small>{{size(file.size||0)}}</small></div>
    <slot name="row" :file="file" :index="index"/>
    <v-btn icon="mdi-close" variant="text" size="small" :aria-label="$label(&quot;移除 {p0}&quot;,{p0:(file.name)})" v-tooltip:bottom="$label(&quot;移除 {p0}&quot;,{p0:(file.name)})" :disabled="disabled" @click="emit('remove',index)"/>
   </div>
  </div>
  <v-pagination v-if="rows.length>5" v-model="page" :length="Math.ceil(rows.length/5)" :total-visible="5"/>
  <p v-if="!rows.length" class="text-caption">{{ $label("没有匹配的文件") }}</p>
 </div>
</template>
<style scoped>
.selected-files{margin:10px 0;min-width:0}.selected-files-summary{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:13px}.selected-files-summary>span{display:flex;align-items:center;gap:6px}.selected-files-preview{display:grid;gap:6px;margin-top:8px;color:var(--text);font-size:13px}.selected-files-preview .selected-files-row{padding:14px;border:1px solid var(--line);border-radius:9px;background:var(--panel-soft);min-height:72px}.selected-file-icon{color:var(--muted);flex:none}.selected-files-preview>span{max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.selected-files-list{max-height:50vh;overflow:auto}.selected-files-row{display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)}.selected-files-name{flex:1;min-width:0}.selected-files-name strong{display:block;overflow-wrap:anywhere;font-weight:500;font-size:13px}.selected-files-name small{color:var(--muted)}.selected-files-row :deep(.v-input){flex:0 1 230px;min-width:140px}@media(max-width:600px){.selected-files-row{flex-wrap:wrap}.selected-files-name{flex-basis:65%}}
</style>
