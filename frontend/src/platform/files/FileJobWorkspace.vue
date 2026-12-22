<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { API_PREFIX, postForm, postJson, requestJson } from '../../api/http'
import { reconcileUnits } from './fileJobState'

const props = defineProps({
  projectId: { type: [Number, String], required: true },
  title: { type: String, required: true }, description: { type: String, default: '' },
  endpoint: { type: String, required: true }, kind: { type: String, required: true },
  runPermission: { type: String, required: true }, options: { type: Object, default: () => ({}) },
  allowExternal: Boolean,
  submitJob: Function, canSubmit: { type: Boolean, default: true },
  inputTitle: { type: String, default: '源文件与运行参数' },
  submitLabel: { type: String, default: '提交后台任务' },
})
const files = ref([]), units = ref([]), external = ref(null), error = ref(''), busy = ref(false)
const permissions = ref([]), history = ref([]), job = ref(null), preview = ref(null), page = ref(1), sheet = ref('')
const workerOnline = ref(true), loadingPreview = ref(false)
const canRun = computed(() => permissions.value.includes(props.runPermission) && permissions.value.includes('project.edit'))
const running = computed(() => job.value && ['queued', 'running'].includes(job.value.status))
const statusText = { queued: '等待执行', running: '正在执行', succeeded: '已完成', failed: '失败', cancelled: '已取消' }
const visibleColumns = computed(() => (preview.value?.columns || []).filter(key => !key.startsWith('_')))
const totalSize = computed(() => [...files.value, ...(external.value ? [external.value] : [])].reduce((sum, file) => sum + file.size, 0))
let generation = 0, timer, previewGeneration = 0, disposed = false
const scoped = (path, extra = {}) => `${path}?${new URLSearchParams({ project_id: props.projectId, ...extra })}`
const display = value => value == null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const fileLabels = { 'result.json': '完整结果 JSON', 'result.xlsx': '解析工作簿', 'result-运行后.xlsx': '预制划分工作簿', 'result-外部补充.xlsx': '外部资料补充工作簿', 'report.json': '计算报告', 'audit.zip': '完整核查资料' }
const downloadUrl = item => `${API_PREFIX}${scoped(`/platform/files/${item.id}/content/`, { version: item.revision })}`

watch(files, (values, previous) => { units.value = reconcileUnits(values, previous, units.value) })

async function loadHistory(expected = generation) {
  const data = await requestJson(scoped('/platform/jobs/'))
  if (disposed || expected !== generation) return
  history.value = data.jobs.filter(item => item.kind === props.kind)
  workerOnline.value = data.worker_online
}

async function loadPreview() {
  if (!job.value || job.value.status !== 'succeeded') return
  const expected = generation, requestId = ++previewGeneration, jobId = job.value.id
  loadingPreview.value = true
  try {
    const data = await requestJson(scoped(`${props.endpoint}/jobs/${jobId}/result/`, { sheet: sheet.value, offset: (page.value - 1) * 100, limit: 100 }))
    if (disposed || expected !== generation || requestId !== previewGeneration || job.value?.id !== jobId) return
    preview.value = data
    sheet.value = data.sheet
  } catch (cause) {
    if (!disposed && expected === generation && requestId === previewGeneration) error.value = cause.message
  } finally {
    if (expected === generation && requestId === previewGeneration) loadingPreview.value = false
  }
}

async function refreshJob(expected = generation) {
  if (!job.value) return
  const jobId = job.value.id
  const data = await requestJson(scoped(`/platform/jobs/${jobId}/`))
  if (disposed || expected !== generation || job.value?.id !== jobId) return
  job.value = data.job
  if (data.job.status === 'succeeded') await loadPreview()
  if (!['queued', 'running'].includes(data.job.status)) await loadHistory(expected)
  else timer = setTimeout(() => refreshJob(expected).catch(cause => { if (expected === generation) error.value = cause.message }), 1500)
}

async function selectJob(item) {
  if (!item) return
  clearTimeout(timer)
  previewGeneration++
  error.value = ''; preview.value = null; job.value = item; page.value = 1; sheet.value = ''
  if (item.status === 'succeeded') await loadPreview()
  else if (canRun.value) {
    try { await refreshJob() } catch (cause) { error.value = cause.message }
  }
}

async function submit() {
  if (busy.value) return
  const expected = generation
  error.value = ''; busy.value = true
  try {
    let data
    if (props.submitJob) data = await props.submitJob({ external: external.value, options: props.options })
    else {
      if (!files.value.length || files.value.length > 100 || totalSize.value > 256 * 1024 * 1024) throw new Error('请选择 1 至 100 个设计文件，总大小不超过 256 MiB。')
      const body = new FormData()
      files.value.forEach(file => body.append('files', file))
      body.append('units', JSON.stringify(units.value))
      body.append('options', JSON.stringify(props.options))
      if (external.value) body.append('external', external.value)
      data = await postForm(scoped(`${props.endpoint}/uploads/`), body)
    }
    if (disposed || expected !== generation) return
    await loadHistory(expected)
    if (disposed || expected !== generation) return
    await selectJob(data.job)
  } catch (cause) {
    if (!disposed && expected === generation) error.value = cause.message
  } finally {
    if (expected === generation) busy.value = false
  }
}

async function cancel() {
  const expected = generation, jobId = job.value.id
  try {
    await postJson(scoped(`/platform/jobs/${jobId}/cancel/`), {})
    if (expected === generation && job.value?.id === jobId) {
      clearTimeout(timer)
      await refreshJob(expected)
    }
  } catch (cause) { if (expected === generation) error.value = cause.message }
}

watch(() => props.projectId, async id => {
  const expected = ++generation
  clearTimeout(timer); previewGeneration++
  files.value = []; external.value = null; permissions.value = []; history.value = []; job.value = null
  preview.value = null; error.value = ''; busy.value = false; loadingPreview.value = false
  if (!id) return
  try {
    const me = await requestJson(scoped('/accounts/me/'))
    if (disposed || expected !== generation) return
    permissions.value = me.permissions || []
    await loadHistory(expected)
    if (history.value.length && expected === generation) await selectJob(history.value[0])
  } catch (cause) { if (expected === generation) error.value = cause.message }
}, { immediate: true })

onBeforeUnmount(() => { disposed = true; generation++; clearTimeout(timer) })
</script>

<template>
  <section class="file-job-workspace">
    <slot name="heading" :busy="busy" :canRun="canRun"><div class="workspace-heading"><div><h1>{{ title }}</h1><p>{{ description }}</p></div></div></slot>
    <v-alert v-if="error" type="error" closable @click:close="error = ''">{{ error }}</v-alert>
    <v-card variant="outlined" :title="inputTitle">
      <v-card-text>
        <slot name="source" :disabled="!canRun || busy">
        <v-file-input v-model="files" label="PCF / IDF 设计文件" accept=".pcf,.idf" multiple chips show-size :disabled="!canRun || busy" />
        <div v-if="files.length" class="source-list">
          <div v-for="(file, index) in files" :key="`${file.name}-${index}`" class="source-row">
            <span class="source-name">{{ file.name }}</span>
            <v-text-field v-model="units[index]" label="所属单元" density="compact" hide-details maxlength="120" :disabled="busy || !canRun" />
          </div>
        </div>
        <p class="text-medium-emphasis mb-4">最多 100 个设计文件，总大小不超过 256 MiB，单个文件不超过文件中心限制。同一单元内文件名不能重复。</p>
        </slot>
        <slot name="options" :disabled="!canRun || busy" />
        <v-file-input v-if="allowExternal" v-model="external" label="可选：外部焊口表（XLSX）" accept=".xlsx" :disabled="!canRun || busy" show-size />
        <v-btn color="primary" :disabled="!canRun || (submitJob ? !canSubmit : !files.length)" :loading="busy" @click="submit">{{ submitLabel }}</v-btn>
        <p v-if="!canRun" class="text-medium-emphasis mt-3">运行需要计算权限和应用编辑权限，可联系管理员授权。</p>
      </v-card-text>
    </v-card>
    <v-card variant="outlined" title="任务与结果">
      <v-card-text>
        <div class="task-controls">
          <v-select :model-value="job?.id" :items="history" :item-title="item => `#${item.id} · ${statusText[item.status]} · ${new Date(item.created_at).toLocaleString()}`" item-value="id" label="最近任务" hide-details @update:model-value="id => selectJob(history.find(item => item.id === id))" />
          <v-btn variant="text" @click="loadHistory().catch(cause => error = cause.message)">刷新任务</v-btn>
        </div>
        <v-alert v-if="!workerOnline && running" type="info" class="mt-3">后台工作进程尚未在线，任务会在工作进程启动后执行。</v-alert>
        <div v-if="job" class="mt-4">
          <div class="task-controls"><strong>{{ statusText[job.status] }} · {{ job.progress }}%</strong><span>{{ job.message }}</span><v-btn v-if="running && canRun" variant="text" color="error" :disabled="job.cancel_requested" @click="cancel">{{ job.cancel_requested ? '正在取消' : '取消任务' }}</v-btn></div>
          <v-progress-linear v-if="running" :model-value="job.progress" :indeterminate="job.status === 'queued'" class="my-3" />
          <v-alert v-if="job.error" type="error" class="mt-3">{{ job.error }}</v-alert>
        </div>
        <p v-else class="text-medium-emphasis mt-4">暂无任务。选择设计文件后提交，结果会保存在文件中心。</p>
        <v-progress-linear v-if="loadingPreview" indeterminate class="mt-3" />
        <template v-if="preview">
          <slot name="summary" :summary="preview.summary" />
          <div class="download-links my-4"><v-btn v-for="item in preview.files" :key="item.id" :href="downloadUrl(item)" variant="tonal" size="small" prepend-icon="mdi-download">{{ fileLabels[item.name] || item.name }}</v-btn></div>
          <v-select :model-value="sheet" :items="preview.sheets" label="结果工作表" hide-details class="mb-3" @update:model-value="value => { sheet = value; page = 1; loadPreview() }" />
          <v-table fixed-header height="480" density="compact" class="result-table"><thead><tr><th v-for="column in visibleColumns" :key="column">{{ column }}</th></tr></thead><tbody><tr v-for="(row, index) in preview.rows" :key="index"><td v-for="column in visibleColumns" :key="column">{{ display(row[column]) }}</td></tr><tr v-if="!preview.rows.length"><td :colspan="visibleColumns.length || 1">本工作表没有记录</td></tr></tbody></v-table>
          <div class="task-controls mt-3"><span>共 {{ preview.total }} 条，每页 100 条</span><v-pagination v-model="page" :length="Math.max(1, Math.ceil(preview.total / 100))" :total-visible="5" @update:model-value="loadPreview" /></div>
        </template>
      </v-card-text>
    </v-card>
  </section>
</template>

<style scoped>
.file-job-workspace{display:grid;gap:20px;max-width:1600px;margin:0 auto}.workspace-heading h1{font-size:24px;font-weight:600}.workspace-heading p{margin-top:8px;color:inherit;opacity:.72;line-height:1.7}.source-list{display:grid;gap:12px;margin-bottom:20px}.source-row{display:flex;gap:16px;align-items:center}.source-name{flex:1;overflow-wrap:anywhere}.source-row .v-text-field{max-width:280px;min-width:160px}.task-controls{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.task-controls .v-select{min-width:260px;flex:1}.download-links{display:flex;flex-wrap:wrap;gap:8px}.result-table :deep(th),.result-table :deep(td){white-space:nowrap;max-width:440px;overflow:hidden;text-overflow:ellipsis}.result-table :deep(td){font-size:13px}@media(max-width:600px){.source-row{align-items:flex-start;flex-direction:column;gap:8px}.source-row .v-text-field{width:100%;max-width:none}.task-controls .v-select{min-width:100%}}
</style>
