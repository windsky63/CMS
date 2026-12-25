<script setup>
import {translateUi as uiCopy} from "../../i18n"
import {language as uiLocale} from '../../i18n'
import { translateUi } from '../../i18n'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { API_PREFIX, postForm, postJson, requestJson } from '../../api/http'
import { reconcileUnits } from './fileJobState'
import DesignFileUpload from './DesignFileUpload.vue'
import SourceFiles from './SourceFiles.vue'

const props = defineProps({
  projectId: { type: [Number, String], required: true },
  title: { type: String, required: true }, description: { type: String, default: '' },
  endpoint: { type: String, required: true }, kind: { type: String, required: true },
  runPermission: { type: String, required: true }, options: { type: Object, default: () => ({}) },
  allowExternal: Boolean,
  submitJob: Function, canSubmit: { type: Boolean, default: true },
  inputTitle: { type: String, default: '源文件与运行参数' },
  submitLabel: { type: String, default: '提交后台任务' },
  applicationName: {type:String,default:''},
  icon: {type:String,default:'mdi-file-code-outline'},
})
const batchUnit = ref('')
const sourceSelecting=ref(false),notice=ref('')
const hasSourceSelection=computed(()=>selection.value.files.length>0||(selection.value.selection?.folders.length||0)>0)
const inputMode=ref('existing'),selection=ref({sourceProjectId:null,files:[]})
watch(inputMode,()=>{files.value=[];units.value=[];selection.value={sourceProjectId:null,files:[]}})
const files = ref([]), units = ref([]), external = ref(null), error = ref(''), busy = ref(false)
const permissions = ref([]), history = ref([]), job = ref(null), preview = ref(null), page = ref(1), sheet = ref('')
const workerOnline = ref(true), loadingPreview = ref(false)
const canRun = computed(() => permissions.value.includes(props.runPermission) && permissions.value.includes('project.edit'))
const running = computed(() => job.value && ['queued', 'running'].includes(job.value.status))
const statusText = { queued: '等待执行', running: '正在执行', succeeded: '已完成', failed: '失败', cancelled: '已取消' }
const visibleColumns = computed(() => (preview.value?.columns || []).filter(key => !key.startsWith('_')))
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
  if (busy.value||sourceSelecting.value) return
  const expected = generation
  error.value = ''; notice.value=''; busy.value = true
  try {
    let data
    if(inputMode.value==='existing') {
      if(!selection.value.sourceProjectId||!hasSourceSelection.value)throw new Error(uiCopy('请选择来源应用和设计文件'))
      const body=new FormData()
      body.append('source_project_id',selection.value.sourceProjectId)
      body.append('files',JSON.stringify(selection.value.files.map(({id,revision,unit})=>({id,revision,unit}))))
      body.append('selection',JSON.stringify(selection.value.selection||{folders:[]}))
      body.append('options',JSON.stringify(props.options))
      if(external.value)body.append('external',external.value)
      data=await postForm(scoped(`${props.endpoint}/runs/`),body)
    }
    else if (props.submitJob) data = await props.submitJob({ external: external.value, options: props.options })
    else {
      if (!files.value.length) throw new Error(uiCopy('请选择至少一个设计文件。'))
      if ([...files.value, ...(external.value ? [external.value] : [])].some(file => file.size > 1024 * 1024 * 1024)) throw new Error(uiCopy('单个文件不能超过 1 GiB。'))
      const body = new FormData()
      files.value.forEach(file => body.append('files', file))
      body.append('units', JSON.stringify(units.value))
      body.append('options', JSON.stringify(props.options))
      if (external.value) body.append('external', external.value)
      data = await postForm(scoped(`${props.endpoint}/uploads/`), body)
    }
    if (disposed || expected !== generation) return
    if(data.skipped){notice.value='没有匹配的设计文件，本次未创建任务';return}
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
  selection.value={sourceProjectId:null,files:[]};files.value = []; external.value = null; permissions.value = []; history.value = []; job.value = null
  preview.value = null; error.value = ''; notice.value=''; busy.value = false; loadingPreview.value = false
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
    <slot name="heading" :busy="busy" :canRun="canRun"><header class="workspace-heading"><span class="workspace-icon"><v-icon :icon="icon" size="27"/></span><div><h1>{{ title }}</h1><p v-if="applicationName">{{applicationName}}</p><p v-if="description">{{ description }}</p></div><v-spacer/><v-btn to="/home" variant="text" prepend-icon="mdi-arrow-left">{{ $label("返回应用") }}</v-btn></header></slot>
    <v-alert v-if="error" type="error" closable @click:close="error = ''">{{$label(error)}}</v-alert>
    <v-alert v-if="notice" type="info" closable @click:close="notice=''">{{ $label(notice) }}</v-alert>
    <v-card variant="outlined" :title="inputTitle">
      <v-card-text>
        <v-btn-toggle v-model="inputMode" mandatory color="primary" class="input-mode mb-4" :disabled="!canRun||busy"><v-btn value="existing" prepend-icon="mdi-cloud-outline">{{ $label("云端上传") }}</v-btn><v-btn value="upload" prepend-icon="mdi-upload">{{ $label("本地上传") }}</v-btn></v-btn-toggle>
        <slot name="source" :disabled="!canRun || busy">
        <SourceFiles v-if="inputMode==='existing'" :key="projectId" :project-id="projectId" :endpoint="endpoint" :disabled="!canRun||busy" @change="selection=$event" @busy="sourceSelecting=$event"/>
        <template v-else>
        <DesignFileUpload v-model="files" accept=".pcf,.idf" multiple editable :disabled="!canRun || busy">
          <template #file="{index}"><v-text-field v-model="units[index]" :label="$label(&quot;所属单元&quot;)" density="compact" hide-details maxlength="120" :disabled="busy || !canRun"/></template>
        </DesignFileUpload>
        <div v-if="files.length" class="task-controls mb-4"><v-text-field v-model="batchUnit" :label="$label(&quot;统一设置所属单元&quot;)" density="compact" hide-details maxlength="120" :disabled="busy || !canRun"/><v-btn variant="tonal" :disabled="busy || !canRun || !batchUnit.trim()" @click="units = files.map(() => batchUnit.trim())">{{ $label("应用到全部文件") }}</v-btn></div>
        <p class="text-medium-emphasis mb-4"> {{ $label("同一单元内文件名不能重复。") }} </p>
        </template>
        </slot>
        <slot name="options" :disabled="!canRun || busy" />
        <DesignFileUpload v-if="allowExternal" v-model="external" :label="$label(&quot;可选：外部焊口表（XLSX）&quot;)" accept=".xlsx" :hint="$label(&quot;可选资料 · 一个 XLSX 文件，最大 1 GiB&quot;)" :disabled="!canRun || busy"/>
        <v-btn class="file-job-submit" color="primary" :disabled="!canRun || sourceSelecting || (inputMode==='existing'? !selection.sourceProjectId||!hasSourceSelection : submitJob ? !canSubmit : !files.length)" :loading="busy" @click="submit">{{ submitLabel }}</v-btn>
        <p v-if="!canRun" class="text-medium-emphasis mt-3"> {{ $label("运行需要计算权限和应用编辑权限，可联系管理员授权。") }} </p>
      </v-card-text>
    </v-card>
    <v-card variant="outlined" :title="$label(&quot;任务与结果&quot;)">
      <v-card-text>
        <div class="task-controls">
          <v-select :model-value="job?.id" :items="history" :item-title="item => `#${item.id} · ${translateUi(statusText[item.status])} · ${new Date(item.created_at).toLocaleString(uiLocale)}`" item-value="id" :label="$label(&quot;最近任务&quot;)" hide-details @update:model-value="id => selectJob(history.find(item => item.id === id))" />
          <v-btn variant="text" @click="loadHistory().catch(cause => error = cause.message)"> {{ $label("刷新任务") }} </v-btn>
        </div>
        <v-alert v-if="!workerOnline && running" type="info" class="mt-3"> {{ $label("后台工作进程尚未在线，任务会在工作进程启动后执行。") }} </v-alert>
        <div v-if="job" class="mt-4">
          <div class="task-controls"><strong>{{ $label(statusText[job.status]) }} · {{ job.progress }}%</strong><span>{{ job.message }}</span><v-btn v-if="running && canRun" variant="text" color="error" :disabled="job.cancel_requested" @click="cancel">{{ job.cancel_requested ? $label("正在取消") : $label("取消任务") }}</v-btn></div>
          <v-progress-linear v-if="running" :model-value="job.progress" :indeterminate="job.status === 'queued'" class="my-3" />
          <v-alert v-if="job.error" type="error" class="mt-3">{{ job.error }}</v-alert>
        </div>
        <p v-else class="text-medium-emphasis mt-4"> {{ $label("暂无任务。选择设计文件后提交，结果会保存在文件中心。") }} </p>
        <v-progress-linear v-if="loadingPreview" indeterminate class="mt-3" />
        <template v-if="preview">
          <slot name="summary" :summary="preview.summary" />
          <div class="download-links my-4"><v-btn v-for="item in preview.files" :key="item.id" :href="downloadUrl(item)" variant="tonal" size="small" prepend-icon="mdi-download">{{ $label(fileLabels[item.name] || item.name) }}</v-btn></div>
          <v-select :model-value="sheet" :items="preview.sheets" :label="$label(&quot;结果工作表&quot;)" hide-details class="mb-3" @update:model-value="value => { sheet = value; page = 1; loadPreview() }" />
          <v-table fixed-header height="480" density="compact" class="result-table"><thead><tr><th v-for="column in visibleColumns" :key="column">{{ column }}</th></tr></thead><tbody><tr v-for="(row, index) in preview.rows" :key="index"><td v-for="column in visibleColumns" :key="column">{{ display(row[column]) }}</td></tr><tr v-if="!preview.rows.length"><td :colspan="visibleColumns.length || 1"> {{ $label("本工作表没有记录") }} </td></tr></tbody></v-table>
          <div class="task-controls mt-3"><span> {{ $label("共") }} {{ preview.total }} {{ $label("条，每页 100 条") }} </span><v-pagination v-model="page" :length="Math.max(1, Math.ceil(preview.total / 100))" :total-visible="5" @update:model-value="loadPreview" /></div>
        </template>
      </v-card-text>
    </v-card>
  </section>
</template>

<style scoped>
.file-job-submit{margin-top:20px}

.file-job-workspace{display:grid;gap:20px;max-width:1600px;margin:0 auto}.workspace-heading h1{font-size:24px;font-weight:600}.workspace-heading p{margin-top:8px;color:inherit;opacity:.72;line-height:1.7}.source-list{display:grid;gap:12px;margin-bottom:20px}.source-row{display:flex;gap:16px;align-items:center}.source-name{flex:1;overflow-wrap:anywhere}.source-row .v-text-field{max-width:280px;min-width:160px}.task-controls{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.task-controls .v-select{min-width:260px;flex:1}.download-links{display:flex;flex-wrap:wrap;gap:8px}.result-table :deep(th),.result-table :deep(td){white-space:nowrap;max-width:440px;overflow:hidden;text-overflow:ellipsis}.result-table :deep(td){font-size:13px}@media(max-width:600px){.source-row{align-items:flex-start;flex-direction:column;gap:8px}.source-row .v-text-field{width:100%;max-width:none}.task-controls .v-select{min-width:100%}}
</style>

<style scoped>.workspace-heading{display:flex;align-items:center;gap:14px;padding-bottom:14px;border-bottom:1px solid var(--line)}.workspace-icon{display:grid;place-items:center;width:48px;height:48px;flex:none;border-radius:12px;background:rgba(var(--v-theme-primary),.07);color:rgb(var(--v-theme-primary))}.workspace-heading h1{font-size:24px}.workspace-heading p{margin-top:3px;font-size:13px;color:var(--muted)}.file-job-workspace>.v-card{border:1px solid var(--line);border-radius:12px;background:var(--panel);box-shadow:none}.file-job-workspace :deep(.v-card-title){font-size:17px;font-weight:600;padding:18px 20px;border-bottom:1px solid var(--line)}.file-job-workspace :deep(.v-card-text){padding:20px}.input-mode{border:1px solid var(--line);border-radius:9px}.input-mode :deep(.v-btn){font-size:13px;padding:0 16px}@media(max-width:600px){.workspace-heading{flex-wrap:wrap}.file-job-workspace :deep(.v-card-text){padding:16px}.workspace-heading h1{font-size:21px}}</style>
