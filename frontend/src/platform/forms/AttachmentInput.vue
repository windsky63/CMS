<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import FileUpload from '../files/FileUpload.vue'
import { uploadFile, fetchFile, downloadUrl } from '../files/api'
const props=defineProps({field:Object,table:Object,disabled:Boolean,accept:{type:String,default:''},previews:Boolean})
const model=defineModel()
const emit=defineEmits(['busy'])
const selected=ref(null),attachments=ref([]),uploading=ref(false),error=ref(''),failed=ref(new Set())
let generation=0
onBeforeUnmount(()=>{generation++})
watch(()=>[model.value,props.field.key,props.table?.id],async()=>{
 const current=++generation
 const values=Array.isArray(model.value)?model.value:[]
 const data=await Promise.all(values.map(async id=>{try{return {id,...(await fetchFile(id)).file}}catch{return {id,name:`附件 #${id}`,unavailable:true}}}))
 if(current===generation)attachments.value=data
},{immediate:true,deep:true})
async function upload(){
 if(!selected.value||props.disabled||uploading.value)return
 const current=generation,file=selected.value;uploading.value=true;emit('busy',true);error.value=''
 try{const data=await uploadFile(file,{tableId:props.table?.id});if(current===generation){model.value=[...(model.value||[]),data.file.id];selected.value=null}}
 catch(cause){if(current===generation)error.value=cause.message}
 finally{uploading.value=false;emit('busy',false)}
}
</script>
<template>
 <div class="attachment-input">
  <v-alert v-if="error" type="error" variant="tonal" class="mb-2">{{ $label(error) }}</v-alert>
  <div v-if="attachments.length" class="attachment-list" :class="{'image-list':previews}">
   <div v-for="item in attachments" :key="item.id" class="attachment-item">
    <a v-if="previews && !item.unavailable && !failed.has(item.id)" :href="downloadUrl(item.id)" target="_blank" rel="noopener"><img :src="downloadUrl(item.id)" :alt="item.name" loading="lazy" @error="failed=new Set([...failed,item.id])"/></a>
    <v-icon v-else-if="previews" icon="mdi-image-broken-variant" size="40"/>
    <a v-if="!item.unavailable" class="attachment-name" :href="downloadUrl(item.id)">{{ item.name }}</a><span v-else>{{ item.name }}</span>
    <v-btn icon="mdi-close" size="x-small" variant="text" :aria-label="$label('移除 {p0}',{p0:item.name})" v-tooltip:bottom="$label('移除 {p0}',{p0:item.name})" :disabled="disabled||uploading" @click="model=model.filter(id=>id!==item.id)"/>
   </div>
  </div>
  <div v-if="(model||[]).length<20" class="attachment-picker"><FileUpload v-model="selected" class="attachment-upload" :aria-label="field.label" :label="previews?$label('选择图片'):$label('选择附件')" :accept="accept" :disabled="disabled||uploading"/><v-btn :disabled="!selected||disabled" :loading="uploading" @click="upload">{{ $label('上传') }}</v-btn></div>
  <small>{{ $label('保存记录后关联附件；取消填写时，已上传文件仍可在文件中心管理。') }}</small>
 </div>
</template>
<style scoped>
.attachment-list{display:grid;gap:8px;margin-bottom:12px}.attachment-item{display:flex;align-items:center;gap:8px;min-width:0}.attachment-name{overflow-wrap:anywhere;flex:1}.image-list{display:flex;flex-wrap:wrap}.image-list .attachment-item{display:grid;grid-template-columns:minmax(0,1fr) 24px;width:150px;padding:8px;border:1px solid var(--line);border-radius:8px;font-size:12px}.image-list .attachment-item>a:first-child{grid-column:1/-1}.image-list img{display:block;width:100%;height:100px;object-fit:contain;background:var(--panel-soft)}.attachment-picker{display:flex;gap:8px;align-items:flex-start;flex-wrap:wrap}.attachment-upload{flex:1 1 240px;margin-bottom:0}.attachment-input small{color:var(--muted);font-size:12px}
</style>
