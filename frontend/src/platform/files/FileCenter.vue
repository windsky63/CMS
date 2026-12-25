<script setup>
import FileUpload from './FileUpload.vue'
import FileManager from './FileManager.vue'
import FolderPicker from './FolderPicker.vue'
import { useConfirmation } from '../confirmation'
import {language as uiLocale} from '../../i18n'
import { computed, inject, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import { translateUi } from '../../i18n'
import { requestJson, postJson } from '../../api/http'
import { fetchBusinessTables } from '../../api/businessTables'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
import { fetchFiles, fetchFile, uploadFile, deleteFile, restoreFile, downloadUrl, saveFolder, deleteFolder, moveFiles } from './api'

const { apps } = inject('erpApps')
const confirm=useConfirmation()
const treeRefresh=ref(0),selectedFolders=ref([])
const selectionCount=computed(()=>selected.value.length+selectedFolders.value.length)
function setTrash(value){trash.value=value;changeScope()}
async function refreshExplorer(){treeRefresh.value++;await load()}
const folders=ref([]),folderId=ref(null),ancestors=ref([]),search=ref(''),query=ref(''),extension=ref(''),sort=ref('recent'),selected=ref([])
const folderEditor=ref(false),folderName=ref(''),editingFolder=ref(null),folderError=ref('')
const moveOpen=ref(false),moveDestination=ref(null),movingFiles=ref([]),movingFolders=ref([]),moveError=ref('')
const movingFolder=computed(()=>movingFolders.value.length===1&&!movingFiles.value.length?movingFolders.value[0]:null)
const movingCount=computed(()=>movingFolders.value.length+movingFiles.value.length)
const scopePermissions=computed(()=>tableId.value?tables.value.find(item=>item.id===tableId.value)?.permissions||[]:permissions.value)
const canDeleteFolder=computed(()=>canEdit.value&&scopePermissions.value.includes('files.delete'))
const movable=item=>canEdit.value&&item.table_id===(tableId.value||null)&&!trash.value
const selectedFiles=computed(()=>items.value.filter(item=>selected.value.includes(item.id)&&movable(item)))
const selectedFolderRows=computed(()=>folders.value.filter(item=>selectedFolders.value.includes(item.id)))
const canMoveSelection=computed(()=>canEdit.value&&!trash.value&&selectionCount.value>0&&selectedFiles.value.length===selected.value.length&&selectedFolderRows.value.length===selectedFolders.value.length)
function openFolder(id){trash.value=false;folderId.value=id;page.value=1;search.value='';query.value='';selected.value=[];load()}
function editFolder(item=null){editingFolder.value=item;folderName.value=item?.name||'';folderError.value='';folderEditor.value=true}
async function submitFolder(){
 const current=generation;busy.value=true;folderError.value=''
 try{await saveFolder({name:folderName.value,parent_id:editingFolder.value?.parent_id??folderId.value,table_id:tableId.value,revision:editingFolder.value?.revision},editingFolder.value?.id);if(current===generation){folderEditor.value=false;await refreshExplorer()}}
 catch(cause){if(current===generation)folderError.value=cause.message}finally{busy.value=false}
}
async function removeFolder(item){
 if(!await confirm({title:'删除文件夹？',text:'只会删除空文件夹，文件不会被递归删除。'}))return
 const current=generation;busy.value=true;error.value=''
 try{await deleteFolder(item,tableId.value);if(current===generation)await refreshExplorer()}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}
}
function chooseMove(item=null,isFolder=false){
 const group=!item||(selectionCount.value>1&&(isFolder?selectedFolders.value:selected.value).includes(item.id))
 if(group&&!canMoveSelection.value){error.value='所选项目中有无法移动的文件或文件夹';return}
 movingFolders.value=group?[...selectedFolderRows.value]:isFolder?[item]:[]
 movingFiles.value=group?[...selectedFiles.value]:isFolder?[]:[item]
 moveDestination.value=folderId.value;moveError.value='';moveOpen.value=true
}
async function submitMove(){
 const current=generation;busy.value=true;moveError.value=''
 try{
  await moveFiles({table_id:tableId.value,folder_id:moveDestination.value,
   files:movingFiles.value.map(item=>({id:item.id,location_revision:item.location_revision})),
   folders:movingFolders.value.map(item=>({id:item.id,revision:item.revision}))})
  if(current===generation){moveOpen.value=false;selected.value=[];await refreshExplorer()}
 }catch(cause){if(current===generation)moveError.value=cause.message}finally{busy.value=false}
}
const items = ref([]), tables = ref([]), tableId = ref(null), permissions = ref([])
const loading = ref(false), busy = ref(false), error = ref(''), page = ref(1), total = ref(0), trash = ref(false)
const extensions = ref([]), uploadOpen = ref(false), selectedFile = ref(null), target = ref(null), uploadError = ref('')
const versions = ref(null), detailOpen = ref(false)
const uploadProgress=ref(0),uploadResumed=ref(false)
let uploadController
const retention = ref({ days: 30, revision: 1, can_edit: false }), retentionOpen = ref(false), retentionDays = ref(30), retentionBusy = ref(false), retentionError = ref('')
async function loadRetention() {
  try { retention.value = await requestJson('/platform/files/retention/'); retentionDays.value = retention.value.days }
  catch (cause) { error.value = cause.message }
}
async function saveRetention() {
  const days = Number(retentionDays.value)
  if (!Number.isInteger(days) || days < 1 || days > 3650) { retentionError.value = '请输入 1 至 3650 天的整数'; return }
  retentionBusy.value = true; retentionError.value = ''
  try {
    await postJson('/platform/files/retention/', { days, revision: retention.value.revision }, { method: 'PATCH' })
    await loadRetention(); retentionOpen.value = false
  } catch (cause) { retentionError.value = cause.message }
  finally { retentionBusy.value = false }
}
onMounted(loadRetention)
let generation = 0
const table = computed(() => tables.value.find(item => item.id === tableId.value))
const writable = computed(() => !table.value?.shared || table.value.access === 'write')
const canEdit = computed(() => (tableId.value ? tables.value.find(t=>t.id===tableId.value)?.permissions||[] : permissions.value).includes(tableId.value ? 'form.record.edit' : 'project.edit') && writable.value)
const canUpload = computed(() => tableId.value ? writable.value && (tables.value.find(t=>t.id===tableId.value)?.permissions||[]).some(p => ['form.record.create', 'form.record.edit'].includes(p)) : canEdit.value)
const managerFeatures=computed(()=>({upload:canUpload.value,createFolder:canEdit.value,rename:canEdit.value,move:canEdit.value,deleteFolder:canDeleteFolder.value,deleteFile:true,download:true,versions:true,replace:true,trash:true,retention:retention.value.can_edit}))
function managerAction({name,item,kind}){
 if(name==='upload')chooseUpload()
 else if(name==='create-folder')editFolder()
 else if(name==='rename')editFolder(item)
 else if(name==='move')chooseMove(item,kind==='folder')
 else if(name==='delete')removeFolder(item)
 else if(name==='versions')showVersions(item)
 else if(name==='replace')chooseUpload(item)
 else if(name==='state')changeState(item)
 else if(name==='trash')setTrash(!trash.value)
 else if(name==='retention'){retentionDays.value=retention.value.days;retentionError.value='';retentionOpen.value=true}
}
const choices = computed(() => [...(permissions.value.includes('project.view') ? [{ title: translateUi('应用文件'), value: null }] : []), ...tables.value.map(item => ({ title: item.name, value: item.id }))])
const size = value => value >= 1024*1024 ? `${(value/1024/1024).toFixed(1)} MB` : `${Math.ceil(value/1024)} KB`
const date = value => new Date(value).toLocaleString(uiLocale.value)

async function load() {
  selectedFolders.value=[]
  const current = ++generation
  if (!selectedProjectId.value) { items.value = []; return }
  loading.value = true; error.value = '';items.value=[];folders.value=[];selected.value=[];
  try {
    const data = await fetchFiles({ page: page.value, ...(tableId.value ? { table_id: tableId.value } : {}), deleted: trash.value, ...(!trash.value?{folder_id:folderId.value||'root'}:{}),search:query.value,extension:extension.value,order:sort.value })
    if (current !== generation) return
    items.value = data.files; total.value = data.total; extensions.value = data.extensions
    folders.value=data.folders||[];ancestors.value=data.breadcrumbs||[];selected.value=[]
    const pages = Math.max(1, Math.ceil(total.value/50))
    if (page.value > pages) { page.value = pages; await load() }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}

async function initialize() {
  selectedFolders.value=[]
  uploadController?.abort()
  const current = ++generation
  tables.value = []; tableId.value = null; permissions.value = []; page.value = 1; items.value = []
  uploadOpen.value = false; detailOpen.value = false
  folderId.value=null;folders.value=[];ancestors.value=[];search.value='';query.value='';selected.value=[];folderEditor.value=false;moveOpen.value=false
  if (!selectedProjectId.value) { loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const me = await requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)
    if (current !== generation) return
    permissions.value = me.permissions || []
    if (permissions.value.includes('form.view')) {
      const data = await fetchBusinessTables({summary:true})
      if (current !== generation) return
      tables.value = data.tables || []
      if (!permissions.value.includes('project.view')) tableId.value = tables.value[0]?.id || null
    }
    await load()
  } catch (cause) { if (current === generation) { error.value = cause.message; loading.value = false } }
}

function chooseUpload(item = null) { target.value = item; selectedFile.value = null; uploadError.value = ''; uploadOpen.value = true }
async function submit() {
  const file = Array.isArray(selectedFile.value) ? selectedFile.value[0] : selectedFile.value
  if (!file) return
  const current = generation
  busy.value = true; uploadError.value = '';uploadProgress.value=0;uploadResumed.value=false;uploadController=new AbortController()
  try {
    await uploadFile(file, { tableId: tableId.value, folderId:folderId.value, target: target.value,signal:uploadController.signal,onProgress:progress=>{uploadProgress.value=Math.floor(progress.loaded/progress.total*100);uploadResumed.value=progress.resumed} })
    if (current !== generation) return
    uploadOpen.value = false; detailOpen.value = false; await load()
  } catch (cause) { if (current === generation) uploadError.value = cause.name==='AbortError'?'上传已暂停，重新上传同一文件可继续。':cause.message }
  finally { busy.value = false }
}

async function changeState(item) {
  if (!trash.value && !window.confirm(`将“${item.name}”移入回收站？`)) return
  const current = generation
  busy.value = true; error.value = ''
  try {
    if (trash.value) await restoreFile(item)
    else await deleteFile(item)
    if (current === generation) await load()
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}

async function showVersions(item) {
  const current = generation
  busy.value = true; error.value = ''
  try {
    const data = await fetchFile(item.id)
    if (current !== generation) return
    versions.value = data; detailOpen.value = true
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
function changeScope() { folderId.value=null;ancestors.value=[];folders.value=[];selected.value=[];treeRefresh.value++;page.value = 1; items.value = []; total.value = 0; detailOpen.value = false; uploadOpen.value = false;folderEditor.value=false;moveOpen.value=false; load() }
watch(search,(value,_,onCleanup)=>{const timer=setTimeout(()=>{const next=(value||'').trim();if(next!==query.value){query.value=next;page.value=1;load()}},300);onCleanup(()=>clearTimeout(timer))})
watch(selectedProjectId, initialize, { immediate: true })
onBeforeUnmount(()=>{generation++;uploadController?.abort()})
</script>

<template>
  <div class="file-manager-page">
    <PageHeader :title="$label('文件中心')" :description="$label('按应用与表单管理文件，保留上传版本。')"/>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
    <FileManager v-model:selected-files="selected" v-model:selected-folders="selectedFolders" v-model:page="page" v-model:search="search" v-model:sort="sort" v-model:extension="extension" :items="items" :folders="folders" :ancestors="ancestors" :total="total" :folder-id="folderId" :table-id="tableId" :scope-key="`${selectedProjectId}-${tableId}`" :loading="loading" :disabled="busy" :active="!!selectedProjectId" :trash="trash" :refresh="treeRefresh" :features="managerFeatures" :move-allowed="canMoveSelection" :extensions="extensions" @action="managerAction" @open="openFolder" @reload="refreshExplorer">
     <template #scope><v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" :label="$label('应用')" variant="outlined" hide-details density="compact" :disabled="busy" @update:model-value="setSelectedProjectId"/><v-select v-model="tableId" :items="choices" :label="$label('文件范围')" variant="outlined" hide-details density="compact" :disabled="busy||loading" @update:model-value="changeScope"/></template>
    </FileManager>
    <v-dialog v-model="folderEditor" max-width="480" :persistent="busy"><v-card :title="editingFolder?$label('重命名文件夹'):$label('新建文件夹')"><v-card-text class="folder-editor-content"><v-alert v-if="folderError" type="error" variant="tonal" class="mb-3">{{ $label(folderError) }}</v-alert><label class="folder-name-label" for="file-folder-name">{{ $label('文件夹名称') }}</label><v-text-field id="file-folder-name" v-model="folderName" :aria-label="$label('文件夹名称')" variant="outlined" hide-details maxlength="120" autofocus :disabled="busy" @keyup.enter="folderName.trim()&&submitFolder()"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="folderEditor=false">{{ $label('取消') }}</v-btn><v-btn color="primary" :disabled="!folderName.trim()" :loading="busy" @click="submitFolder">{{ $label('保存') }}</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="moveOpen" max-width="640" :persistent="busy"><v-card :title="movingCount>1?$label('移动所选项目'):movingFolder?$label('移动文件夹'):$label('移动文件')"><v-card-text><v-alert v-if="moveError" type="error" variant="tonal" class="mb-3">{{ $label(moveError) }}</v-alert><p class="mb-3">{{ $label('移动 {count} 个所选项目，文件引用与内容版本保持不变。',{count:movingCount}) }}</p><FolderPicker v-if="moveOpen" v-model="moveDestination" :table-id="tableId" :disabled="busy" :excluded-ids="movingFolders.map(item=>item.id)"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="moveOpen=false">{{ $label('取消') }}</v-btn><v-btn color="primary" :loading="busy" @click="submitMove">{{ $label('移动到此处') }}</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="retentionOpen" max-width="460" :persistent="retentionBusy">
      <v-card :title="$label(&quot;回收站设置&quot;)">
        <v-card-text>
          <v-alert v-if="retentionError" type="error" variant="tonal" class="mb-3">{{ retentionError }}</v-alert>
          <v-text-field v-model="retentionDays" :label="$label(&quot;保留天数&quot;)" type="number" min="1" max="3650" step="1" :disabled="retentionBusy" />
          <p> {{ $label("适用于所有应用。文件自删除之日起计算保留时间，默认 30 天。缩短时间可能使已有回收站文件到期；后台每小时检查一次，清理后无法恢复。") }} </p>
        </v-card-text>
        <v-card-actions><v-spacer /><v-btn :disabled="retentionBusy" @click="retentionOpen = false"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="retentionBusy" @click="saveRetention"> {{ $label("保存设置") }} </v-btn></v-card-actions>
      </v-card>
    </v-dialog>
    <v-dialog data-tour="file-editor" v-model="uploadOpen" max-width="560" :persistent="busy">
      <v-card data-tour="file-editor" :title="target ? $label(&quot;上传新版文件&quot;) : $label(&quot;上传文件&quot;)">
        <v-card-text>
          <p v-if="target" class="mb-3">{{ target.name }} {{ $label("· 当前第") }} {{ target.version }} {{ $label("版，上传后仍可下载旧版。") }} </p>
          <v-alert v-if="uploadError" type="error" variant="tonal" class="mb-3">{{ uploadError }}</v-alert>
          <v-progress-linear v-if="busy" :model-value="uploadProgress" color="primary" height="6" rounded class="mb-2"/><p v-if="busy" class="text-caption">{{uploadProgress}}% {{uploadResumed?$label("· 继续上传"):''}}</p>
          <FileUpload data-tour="file-input" v-model="selectedFile" :label="$label(&quot;选择文件&quot;)" :accept="extensions.join(',')" :disabled="busy" />
          <p class="text-caption"> {{ $label("文件大小不限。支持：") }} {{ extensions.join('、') }}</p>
        </v-card-text>
        <v-card-actions><v-btn v-if="busy" @click="uploadController?.abort()"> {{ $label("暂停上传") }} </v-btn><v-spacer /><v-btn :disabled="busy" @click="uploadOpen = false"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="!selectedFile" data-tour="submit-file" @click="submit"> {{ $label("上传") }} </v-btn></v-card-actions>
      </v-card>
    </v-dialog>
    <v-dialog v-model="detailOpen" max-width="760" scrollable>
      <v-card data-tour="file-version-details" v-if="versions" :title="versions.file.name">
        <v-card-text><v-table><thead><tr><th> {{ $label("版本") }} </th><th> {{ $label("文件名") }} </th><th> {{ $label("大小") }} </th><th> {{ $label("上传时间") }} </th><th /></tr></thead><tbody><tr v-for="version in versions.versions" :key="version.number"><td>{{ version.number }}</td><td>{{ version.name }}</td><td>{{ size(version.size) }}</td><td>{{ date(version.created_at) }}</td><td><v-btn size="small" variant="text" :href="downloadUrl(versions.file.id, version.number)"> {{ $label("下载") }} </v-btn></td></tr></tbody></v-table></v-card-text>
        <v-card-actions><v-spacer /><v-btn data-tour="close-file-versions" @click="detailOpen = false"> {{ $label("关闭") }} </v-btn></v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.folder-editor-content{padding:20px 24px!important}.folder-name-label{display:block;margin-bottom:8px;font-size:13px;font-weight:500;color:var(--text);line-height:20px}
</style>
