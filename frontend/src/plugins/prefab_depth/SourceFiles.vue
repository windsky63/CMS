<script setup>
import { computed, inject, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { requestJson } from '../../api/http'
import { setSelectedProjectId } from '../../services/projectState'

const props = defineProps({ projectId: { type: [String, Number], required: true }, disabled: Boolean })
const emit = defineEmits(['change'])
const { apps, loading: applicationsLoading } = inject('erpApps')
const router = useRouter()
const sourceId = ref(null), search = ref(''), query = ref(''), page = ref(1), total = ref(0)
const rows = ref([]), selected = ref(new Map()), loading = ref(false), error = ref(''), batchUnit = ref('未指定单元')
const choices = computed(() => apps.value.map(app => ({ id: app.id, name: app.project_name || app.name })))
const canImport = computed(() => {
  const app = apps.value.find(item => item.id === sourceId.value)
  return ['project.edit', 'pcf_idf.view', 'pcf_idf.run'].every(code => app?.permissions?.includes(code))
})
const selectedRows = computed(() => [...selected.value.values()])
const selectedBytes = computed(() => selectedRows.value.reduce((sum, row) => sum + row.size, 0))
const allPage = computed(() => rows.value.length > 0 && rows.value.every(row => selected.value.has(row.id)))
const somePage = computed(() => rows.value.some(row => selected.value.has(row.id)))
const size = bytes => bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MiB` : `${Math.ceil(bytes / 1024)} KiB`

function changed() { emit('change', { sourceProjectId: sourceId.value, files: selectedRows.value }) }
function clear() { selected.value.clear(); changed() }
function toggle(row, checked) {
  error.value = ''
  if (checked) {
    if (selected.value.size >= 100 && !selected.value.has(row.id)) { error.value = '每次最多选择 100 个设计文件。'; return }
    selected.value.set(row.id, { ...row, unit: batchUnit.value || '未指定单元' })
  } else selected.value.delete(row.id)
  changed()
}
function togglePage(checked) { rows.value.forEach(row => toggle(row, checked)) }
function unit(id, value) { selected.value.get(id).unit = value; changed() }
function applyUnit() { selected.value.forEach(row => { row.unit = batchUnit.value }); changed() }
async function openSource(path) {
  setSelectedProjectId(sourceId.value)
  await router.push({ path, query: { project_id: sourceId.value } })
}
watch(search, (value, _, onCleanup) => {
  const timer = setTimeout(() => { query.value = value || ''; page.value = 1 }, 300)
  onCleanup(() => clearTimeout(timer))
})
watch(sourceId, () => { clear(); page.value = 1; search.value = ''; query.value = '' }, { immediate: true })
watch([sourceId, query, page, () => props.projectId], async ([id], _, onCleanup) => {
  rows.value = []; total.value = 0; error.value = ''; loading.value = false
  if (!id) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  try {
    const params = new URLSearchParams({ project_id: props.projectId, source_project_id: id, search: query.value, page: page.value })
    const data = await requestJson(`/prefab_depth/sources/files/?${params}`, { signal: controller.signal })
    if (controller.signal.aborted) return
    rows.value = data.files; total.value = data.total
  } catch (cause) { if (!controller.signal.aborted) error.value = cause.message }
  finally { if (!controller.signal.aborted) loading.value = false }
}, { immediate: true })
</script>

<template>
  <section class="source-files">
    <v-autocomplete v-model="sourceId" :items="choices" item-title="name" item-value="id" label="来源项目应用" placeholder="选择已保存 PCF/IDF 的应用" :loading="applicationsLoading" :disabled="disabled" clearable hide-details />
    <p class="source-hint">直接读取所选应用中有权访问的设计文件，原文件保留在所属应用，无需再次上传。</p>
    <v-alert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</v-alert>
    <template v-if="sourceId">
      <div class="source-toolbar"><v-text-field v-model="search" label="搜索文件名" prepend-inner-icon="mdi-magnify" density="compact" hide-details clearable :disabled="disabled" /><v-btn variant="text" prepend-icon="mdi-folder-outline" @click="openSource('/management/files')">查看来源文件中心</v-btn><v-btn v-if="canImport" variant="text" prepend-icon="mdi-upload" @click="openSource('/pcf_idf')">批量导入设计文件</v-btn></div>
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <div class="file-list" :aria-busy="loading">
        <div class="file-list-heading"><v-checkbox-btn :model-value="allPage" :indeterminate="somePage && !allPage" :disabled="disabled || !rows.length" aria-label="选择本页文件" @update:model-value="togglePage" /><span>文件名</span><span>共 {{ total }} 个设计文件</span></div>
        <div v-for="file in rows" :key="file.id" class="file-row" :class="{ selected: selected.has(file.id) }">
          <v-checkbox-btn :model-value="selected.has(file.id)" :disabled="disabled" :aria-label="`选择文件 ${file.name}`" @update:model-value="checked => toggle(file, checked)" />
          <v-icon :icon="file.name.toLowerCase().endsWith('.pcf') ? 'mdi-file-code-outline' : 'mdi-vector-polyline'" color="primary" size="22" />
          <div class="file-name"><strong>{{ file.name }}</strong><small>{{ file.table_name ? `表单：${file.table_name}` : '应用文件' }} · 版本 {{ file.revision }}</small></div>
          <span class="file-size">{{ size(file.size) }}</span>
        </div>
        <div v-if="!rows.length && !loading" class="source-empty"><v-icon icon="mdi-folder-open-outline" size="36" /><p>{{ query ? '没有匹配的设计文件' : '此应用中暂无可读取的 PCF/IDF 文件' }}</p><small>可在来源应用的文件中心导入设计资料，然后返回此处选择。</small></div>
      </div>
      <v-pagination v-if="total > 50" v-model="page" :length="Math.ceil(total / 50)" :total-visible="5" :disabled="disabled" />
    </template>
    <div v-else class="source-empty"><v-icon icon="mdi-folder-search-outline" size="36" /><p>先选择项目应用，再选择本次计算的设计文件</p></div>
    <div v-if="selectedRows.length" class="selection-summary"><v-chip color="primary" size="small">已选 {{ selectedRows.length }} 个 · {{ size(selectedBytes) }}</v-chip><v-btn size="small" variant="text" :disabled="disabled" @click="clear">清空选择</v-btn></div>
    <v-alert v-if="selectedBytes > 256 * 1024 * 1024" type="warning" density="compact">所选文件总大小超过 256 MiB，请分批计算。</v-alert>
    <v-expansion-panels v-if="selectedRows.length" variant="accordion" class="mb-4"><v-expansion-panel title="核对所选文件与所属单元"><v-expansion-panel-text><div class="batch-unit"><v-text-field v-model="batchUnit" label="统一单元名称" hide-details density="compact" maxlength="120" :disabled="disabled" /><v-btn variant="tonal" :disabled="disabled || !batchUnit" @click="applyUnit">应用到所选文件</v-btn></div><div v-for="file in selectedRows" :key="file.id" class="selected-file"><span>{{ file.name }}</span><v-text-field :model-value="file.unit" label="所属单元" density="compact" hide-details maxlength="120" :disabled="disabled" @update:model-value="value => unit(file.id, value)" /></div></v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
  </section>
</template>

<style scoped>
.source-files{display:grid;gap:14px}.source-hint{font-size:13px;color:var(--muted);line-height:1.7}.source-toolbar,.selection-summary,.batch-unit{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.source-toolbar .v-text-field{flex:1;min-width:180px}.file-list{border:1px solid rgba(var(--v-border-color),var(--v-border-opacity));border-radius:10px;overflow:hidden;max-height:390px;overflow-y:auto}.file-list-heading{display:flex;align-items:center;gap:8px;background:rgba(var(--v-theme-primary),.04);font-size:13px;padding:4px 12px;position:sticky;top:0;z-index:1}.file-list-heading>span:last-child{margin-left:auto;color:var(--muted)}.file-row{display:flex;gap:12px;align-items:center;padding:8px 12px;border-top:1px solid rgba(var(--v-border-color),var(--v-border-opacity))}.file-row.selected{background:rgba(var(--v-theme-primary),.04)}.file-name{min-width:0;flex:1}.file-name strong{display:block;font-weight:500;overflow-wrap:anywhere}.file-name small,.file-size{font-size:12px;color:var(--muted)}.source-empty{display:grid;place-items:center;gap:10px;padding:26px 12px;color:var(--muted);text-align:center}.source-empty p{margin:0}.source-empty small{font-size:12px}.selection-summary{justify-content:space-between}.batch-unit{margin-bottom:16px}.selected-file{display:grid;grid-template-columns:1fr 200px;gap:12px;align-items:center;margin-top:12px}.selected-file>span{overflow-wrap:anywhere;font-size:13px}@media(max-width:600px){.selected-file{grid-template-columns:1fr}.file-row{gap:8px;padding:8px}.file-size{display:none}.source-toolbar>.v-btn{padding-left:0}.file-list-heading>span:last-child{font-size:11px}}
</style>

<style scoped>.file-list :deep(.v-selection-control){flex:0 0 32px;width:32px}</style>
