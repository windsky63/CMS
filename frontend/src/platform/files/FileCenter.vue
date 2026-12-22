<script setup>
import { computed, inject, ref, watch } from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import { requestJson } from '../../api/http'
import { fetchBusinessTables } from '../../api/businessTables'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
import { fetchFiles, fetchFile, uploadFile, deleteFile, restoreFile, downloadUrl } from './api'

const { apps } = inject('erpApps')
const items = ref([]), tables = ref([]), tableId = ref(null), permissions = ref([])
const loading = ref(false), busy = ref(false), error = ref(''), page = ref(1), total = ref(0), trash = ref(false)
const maxSize = ref(0), extensions = ref([]), uploadOpen = ref(false), selectedFile = ref(null), target = ref(null), uploadError = ref('')
const versions = ref(null), detailOpen = ref(false)
let generation = 0
const table = computed(() => tables.value.find(item => item.id === tableId.value))
const writable = computed(() => !table.value?.shared || table.value.access === 'write')
const canEdit = computed(() => (tableId.value ? tables.value.find(t=>t.id===tableId.value)?.permissions||[] : permissions.value).includes(tableId.value ? 'form.record.edit' : 'project.edit') && writable.value)
const canUpload = computed(() => tableId.value ? writable.value && (tables.value.find(t=>t.id===tableId.value)?.permissions||[]).some(p => ['form.record.create', 'form.record.edit'].includes(p)) : canEdit.value)
const choices = computed(() => [...(permissions.value.includes('project.view') ? [{ title: '应用文件', value: null }] : []), ...tables.value.map(item => ({ title: item.name, value: item.id }))])
const size = value => value >= 1024*1024 ? `${(value/1024/1024).toFixed(1)} MB` : `${Math.ceil(value/1024)} KB`
const date = value => new Date(value).toLocaleString()

async function load() {
  const current = ++generation
  if (!selectedProjectId.value) { items.value = []; return }
  loading.value = true; error.value = ''
  try {
    const data = await fetchFiles({ page: page.value, ...(tableId.value ? { table_id: tableId.value } : {}), deleted: trash.value })
    if (current !== generation) return
    items.value = data.files; total.value = data.total; maxSize.value = data.max_size; extensions.value = data.extensions
    const pages = Math.max(1, Math.ceil(total.value/50))
    if (page.value > pages) { page.value = pages; await load() }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}

async function initialize() {
  const current = ++generation
  tables.value = []; tableId.value = null; permissions.value = []; page.value = 1; items.value = []
  uploadOpen.value = false; detailOpen.value = false
  if (!selectedProjectId.value) { loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const me = await requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)
    if (current !== generation) return
    permissions.value = me.permissions || []
    if (permissions.value.includes('form.view')) {
      const data = await fetchBusinessTables()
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
  if (file.size > maxSize.value) { uploadError.value = '文件超过大小限制'; return }
  const current = generation
  busy.value = true; uploadError.value = ''
  try {
    await uploadFile(file, { tableId: tableId.value, target: target.value })
    if (current !== generation) return
    uploadOpen.value = false; detailOpen.value = false; await load()
  } catch (cause) { if (current === generation) uploadError.value = cause.message }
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
function changeScope() { page.value = 1; items.value = []; total.value = 0; detailOpen.value = false; uploadOpen.value = false; load() }
watch(selectedProjectId, initialize, { immediate: true })
</script>

<template>
  <div>
    <PageHeader title="文件中心" description="按应用与表单管理文件，保留上传版本。">
      <template #actions><v-btn prepend-icon="mdi-refresh" variant="tonal" :disabled="busy || loading" @click="load">刷新</v-btn><v-btn color="primary" prepend-icon="mdi-upload" :disabled="!selectedProjectId || !canUpload || busy || loading || trash" @click="chooseUpload()">上传文件</v-btn></template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{ error }}</v-alert>
    <v-card elevation="0" class="pa-4" :loading="loading">
      <div class="file-toolbar">
        <v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" label="应用" variant="outlined" hide-details density="compact" :disabled="busy" @update:model-value="setSelectedProjectId" />
        <v-select v-model="tableId" :items="choices" label="文件范围" variant="outlined" hide-details density="compact" :disabled="busy || loading" @update:model-value="changeScope" />
        <v-switch v-model="trash" label="回收站" hide-details density="compact" :disabled="busy || loading" @update:model-value="changeScope" />
      </div>
      <p v-if="!selectedProjectId" class="py-6">请先选择应用。</p>
      <v-table v-else>
        <thead><tr><th>文件名</th><th>大小</th><th>版本</th><th>引用</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in items" :key="item.id">
            <td class="file-name">{{ item.name }}</td><td>{{ size(item.size) }}</td><td>{{ item.version }}</td><td>{{ item.references }}</td>
            <td class="file-actions">
              <template v-if="!trash"><v-btn :href="downloadUrl(item.id)" size="small" variant="text">下载</v-btn><v-btn size="small" variant="text" :disabled="busy" @click="showVersions(item)">版本</v-btn><v-btn v-if="item.capabilities?.can_replace" size="small" variant="text" :disabled="busy" @click="chooseUpload(item)">上传新版</v-btn></template>
              <v-btn v-if="trash ? item.capabilities?.can_restore : item.capabilities?.can_delete" size="small" variant="text" :color="trash ? 'primary' : 'error'" :disabled="busy" @click="changeState(item)">{{ trash ? '恢复' : '删除' }}</v-btn>
            </td>
          </tr>
          <tr v-if="!items.length && !loading"><td colspan="5" class="py-8 text-center text-medium-emphasis">{{ trash ? '回收站为空' : '暂无文件' }}</td></tr>
        </tbody>
      </v-table>
      <v-pagination v-if="total > 50" v-model="page" :length="Math.ceil(total/50)" :disabled="busy || loading" @update:model-value="load" />
      <p v-if="trash" class="text-caption mt-3">文件可以恢复，过期且无引用的文件由管理员统一清理。</p>
    </v-card>
    <v-dialog v-model="uploadOpen" max-width="560" :persistent="busy">
      <v-card :title="target ? '上传新版文件' : '上传文件'">
        <v-card-text>
          <p v-if="target" class="mb-3">{{ target.name }} · 当前第 {{ target.version }} 版，上传后仍可下载旧版。</p>
          <v-alert v-if="uploadError" type="error" variant="tonal" class="mb-3">{{ uploadError }}</v-alert>
          <v-file-input v-model="selectedFile" label="选择文件" :accept="extensions.join(',')" :disabled="busy" variant="outlined" show-size />
          <p class="text-caption">单个文件最多 {{ size(maxSize) }}。支持：{{ extensions.join('、') }}</p>
        </v-card-text>
        <v-card-actions><v-spacer /><v-btn :disabled="busy" @click="uploadOpen = false">取消</v-btn><v-btn color="primary" :loading="busy" :disabled="!selectedFile" @click="submit">上传</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
    <v-dialog v-model="detailOpen" max-width="760" scrollable>
      <v-card v-if="versions" :title="versions.file.name">
        <v-card-text><v-table><thead><tr><th>版本</th><th>文件名</th><th>大小</th><th>上传时间</th><th /></tr></thead><tbody><tr v-for="version in versions.versions" :key="version.number"><td>{{ version.number }}</td><td>{{ version.name }}</td><td>{{ size(version.size) }}</td><td>{{ date(version.created_at) }}</td><td><v-btn size="small" variant="text" :href="downloadUrl(versions.file.id, version.number)">下载</v-btn></td></tr></tbody></v-table></v-card-text>
        <v-card-actions><v-spacer /><v-btn @click="detailOpen = false">关闭</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.file-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; margin-bottom: 20px; }
.file-toolbar > .v-select { min-width: 200px; flex: 1; }
.file-toolbar > .v-switch { flex: 0 0 auto; }
.file-name { min-width: 180px; max-width: 400px; overflow-wrap: anywhere; }
.file-actions { white-space: nowrap; }
</style>
