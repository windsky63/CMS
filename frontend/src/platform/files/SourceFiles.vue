<script setup>
import FileManager from './FileManager.vue'
import { translateUi } from '../../i18n'
import { computed, inject, ref, watch } from 'vue'
import { postJson, requestJson } from '../../api/http'
import { coveringFolder, folderKey, ruleContains, selectionPayload } from './sourceSelection'

const props=defineProps({endpoint:{type:String,required:true},projectId:{type:[String,Number],required:true},disabled:Boolean})
const emit=defineEmits(['change','busy'])
const {apps,loading:applicationsLoading}=inject('erpApps')
const sourceId=ref(null),tableId=ref(null),folderId=ref(null),search=ref(''),query=ref(''),page=ref(1),total=ref(0)
const rows=ref([]),folders=ref([]),ancestors=ref([]),scopes=ref([]),loading=ref(false),error=ref(''),batchUnit=ref('未指定单元')
const onlySelected=ref(false),refresh=ref(0),selectionRevision=ref(0)
const selected=ref(new Map()),roots=ref(new Map()),excludedFolders=ref(new Map()),excludedFiles=ref(new Map()),units=ref(new Map())
const pickerFeatures={folderContents:true,clear:true,sort:false,marquee:false}
const choices=computed(()=>apps.value.map(app=>({id:app.id,name:app.project_name||app.name})))
const hasSelection=computed(()=>selected.value.size+roots.value.size>0)
const summary=computed(()=>hasSelection.value?translateUi('已选 {folders} 个文件夹、{files} 个单独文件',{folders:roots.value.size,files:selected.value.size}):'')
const path=file=>file.folder_path||ancestors.value.map(item=>item.id)
const scope=file=>file.table_id??null
const cover=file=>coveringFolder(roots.value,excludedFolders.value,scope(file),path(file))
const isSelected=file=>selected.value.has(file.id)||!!cover(file)&&!excludedFiles.value.has(file.id)
const wireFiles=()=>[...selected.value.values()].map(({id,revision,unit})=>({id,revision,unit}))
const wireSelection=()=>selectionPayload(roots.value,excludedFolders.value,excludedFiles.value,units.value)
function changed(preview=true){if(preview)selectionRevision.value++;emit('change',{sourceProjectId:sourceId.value,files:wireFiles(),selection:wireSelection()})}
function clear(){onlySelected.value=false;for(const map of [selected,roots,excludedFolders,excludedFiles,units])map.value.clear();changed()}
function unitValue(file){return units.value.get(file.id)?.unit??selected.value.get(file.id)?.unit??cover(file)?.unit??file.unit??batchUnit.value}
function unit(file,value){if(isSelected(file)){units.value.set(file.id,{...file,unit:value});if(selected.value.has(file.id))selected.value.get(file.id).unit=value;changed(false)}}
function applyUnit(){for(const map of [selected,roots])map.value.forEach(row=>{row.unit=batchUnit.value});units.value.clear();changed(false)}
function openFolder(id){if(props.disabled)return;onlySelected.value=false;folderId.value=id;page.value=1;search.value='';query.value=''}
function checkFile(file,checked){
 if(checked){excludedFiles.value.delete(file.id);if(!cover(file))selected.value.set(file.id,{...file,unit:unitValue(file)})}
 else{selected.value.delete(file.id);units.value.delete(file.id);if(cover(file))excludedFiles.value.set(file.id,file)}
}
const selectedIds=computed({get:()=>rows.value.filter(isSelected).map(file=>file.id),set:ids=>{const next=new Set(ids);for(const file of rows.value)if(next.has(file.id)!==isSelected(file))checkFile(file,next.has(file.id));changed()}})
function folderRule(folder){return {folder_id:folder.id,table_id:tableId.value,revision:folder.revision,unit:batchUnit.value,path:folder.id==null?[]:[...ancestors.value.map(item=>item.id),folder.id]}}
function isFolderSelected(folder){const rule=folderRule(folder);return !!coveringFolder(roots.value,excludedFolders.value,rule.table_id,rule.path)}
const folderChecks=computed(()=>[...folders.value,{id:null}].filter(isFolderSelected).map(folder=>folder.id))
const partialFolders=computed(()=>[...folders.value,{id:null}].filter(folder=>{
 const rule=folderRule(folder)
 const candidates=isFolderSelected(folder)?[...excludedFolders.value.values(),...excludedFiles.value.values()]:[...roots.value.values(),...selected.value.values()]
 return candidates.some(item=>ruleContains(rule,item.table_id,item.path||item.folder_path||[]))
}).map(folder=>folder.id))
function setFolder(folder,checked){
 const rule=folderRule(folder),key=folderKey(rule.table_id,rule.folder_id)
 // Keep exceptions as rules; no descendant file listing is requested here.
 for(const map of [roots,excludedFolders])for(const [id,item] of map.value)if(ruleContains(rule,item.table_id,item.path))map.value.delete(id)
 for(const [id,file] of selected.value)if(ruleContains(rule,scope(file),path(file))){if(checked)units.value.set(id,file);selected.value.delete(id)}
 for(const [id,file] of excludedFiles.value)if(ruleContains(rule,scope(file),path(file)))excludedFiles.value.delete(id)
 if(checked){if(!coveringFolder(roots.value,excludedFolders.value,rule.table_id,rule.path))roots.value.set(key,rule)}
 else{
  for(const [id,file] of units.value)if(ruleContains(rule,scope(file),path(file)))units.value.delete(id)
  if(coveringFolder(roots.value,excludedFolders.value,rule.table_id,rule.path))excludedFolders.value.set(key,rule)
 }
}
function folderCheck({folder,checked}){setFolder(folder,checked);changed()}
function pageCheck({checked,files,folders}){for(const folder of folders)setFolder(folder,checked);for(const file of files)checkFile(file,checked);changed()}
function managerAction({name}){if(name==='clear')clear()}
function reload(){refresh.value++}
async function folderLoader({parent_id,page:folderPage}){
 const params=new URLSearchParams({project_id:props.projectId,source_project_id:sourceId.value,table_id:tableId.value||'',folder_id:parent_id||'root',page:folderPage})
 const data=await requestJson(`${props.endpoint}/sources/files/?${params}`)
 return {folders:data.folders,total:data.folder_total,breadcrumbs:data.breadcrumbs}
}
watch(onlySelected,()=>{page.value=1;search.value='';query.value=''})
watch(search,(value,_,onCleanup)=>{const timer=setTimeout(()=>{query.value=(value||'').trim();page.value=1},300);onCleanup(()=>clearTimeout(timer))})
watch(sourceId,()=>{clear();tableId.value=null;folderId.value=null;scopes.value=[];page.value=1;search.value='';query.value=''},{immediate:true})
watch(tableId,()=>{onlySelected.value=false;folderId.value=null;page.value=1;search.value='';query.value=''})
// Rule edits trigger a request only while the user is viewing the selected preview.
const previewRevision=computed(()=>onlySelected.value?selectionRevision.value:0)
watch([sourceId,tableId,folderId,query,page,refresh,onlySelected,previewRevision,()=>props.projectId],async([id],_,onCleanup)=>{
 rows.value=[];folders.value=[];ancestors.value=[];total.value=0;error.value='';loading.value=false
 if(!id)return
 const controller=new AbortController();onCleanup(()=>controller.abort());loading.value=true
 try{
  let data
  if(onlySelected.value)data=await postJson(`${props.endpoint}/sources/selection/?project_id=${props.projectId}`,{source_project_id:id,files:wireFiles(),selection:wireSelection(),search:query.value,page:page.value},{signal:controller.signal})
  else{
   const params=new URLSearchParams({project_id:props.projectId,source_project_id:id,table_id:tableId.value||'',folder_id:folderId.value||'root',search:query.value,page:page.value})
   data=await requestJson(`${props.endpoint}/sources/files/?${params}`,{signal:controller.signal})
  }
  if(controller.signal.aborted)return
  rows.value=data.files;folders.value=data.folders||[];ancestors.value=data.breadcrumbs||[];if(data.scopes)scopes.value=data.scopes;total.value=data.total
  if(page.value>Math.max(1,Math.ceil(total.value/50)))page.value=Math.max(1,Math.ceil(total.value/50))
 }catch(cause){if(!controller.signal.aborted)error.value=cause.message}
 finally{if(!controller.signal.aborted)loading.value=false}
},{immediate:true})
</script>
<template>
 <section class="source-files">
  <FileManager v-model:selected-files="selectedIds" :selected-folders="onlySelected?[]:folderChecks" :folder-indeterminate="partialFolders" :selection-summary="summary" :selection-present="hasSelection" v-model:page="page" v-model:search="search" :items="rows" :folders="folders" :ancestors="ancestors" :folder-id="onlySelected?null:folderId" :table-id="tableId" :scope-key="`${sourceId}-${tableId}`" :total="total" :active="!!sourceId" :loading="loading" :disabled="disabled" :features="pickerFeatures" :columns="['type','size']" :folder-loader="folderLoader" :refresh="refresh" :heading="onlySelected?$label('已选文件'):''" :extra-label="$label('所属单元')" content-selection embedded @open="openFolder" @folder-check="folderCheck" @page-check="pageCheck" @action="managerAction" @reload="reload">
   <template #scope><v-autocomplete v-model="sourceId" :items="choices" item-title="name" item-value="id" :label="$label('来源项目应用')" :placeholder="$label('选择已保存 PCF/IDF 的应用')" :loading="applicationsLoading" :disabled="disabled" clearable hide-details variant="outlined" density="compact"/><v-select v-if="sourceId&&scopes.length>1" v-model="tableId" :items="scopes.map(scope=>({title:scope.id?scope.name:$label('应用文件'),value:scope.id}))" :label="$label('文件范围')" :disabled="disabled||loading" hide-details density="compact" variant="outlined"/></template>
   <template #commands><v-btn :variant="onlySelected?'tonal':'text'" prepend-icon="mdi-checkbox-marked-outline" :disabled="disabled||(!hasSelection&&!onlySelected)" @click="onlySelected=!onlySelected">{{ $label('仅看已选') }}</v-btn></template>
   <template #options><v-text-field v-model="batchUnit" :aria-label="$label('统一单元名称')" :placeholder="$label('统一单元名称')" hide-details density="compact" variant="outlined" maxlength="120" :disabled="disabled" class="source-unit"/><v-btn variant="text" :disabled="disabled||!batchUnit||!hasSelection" @click="applyUnit">{{ $label('应用到所选文件') }}</v-btn></template>
   <template #progress><v-alert v-if="error" type="error" variant="tonal" density="compact" class="source-status">{{ $label(error) }}</v-alert></template>
   <template #file-caption="{item}"><small>{{item.table_name?item.table_name+' / ':''}}{{item.folder_name||$label('根目录')}}</small></template>
   <template #file-extra="{item}"><v-text-field v-if="isSelected(item)" :model-value="unitValue(item)" :aria-label="$label('所属单元 {name}',{name:item.name})" :placeholder="$label('所属单元')" variant="outlined" hide-details density="compact" maxlength="120" :disabled="disabled" @update:model-value="value=>unit(item,value)"/><span v-else class="source-unselected">—</span></template>
  </FileManager>
 </section>
</template>
<style scoped>
.source-files{min-width:0}.source-unit{max-width:220px;flex:1}.source-status{margin:0 12px 10px}.source-unselected{color:var(--muted)}
</style>
