<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from '../../routing.js'
import { useApplication } from '../../../../../platform/applications'
import { postForm, postJson, requestJson } from '../../../../../api/http'
import { waitForJob, cancelJob } from '../../../../../platform/jobs/api'
import FileUploadDropzone from '../../components/FileUploadDropzone.vue'
import DataVTable from '../../components/DataVTable.vue'
import UnsavedChangesDialog from '../../components/UnsavedChangesDialog.vue'
import SpoolStructureViewer from '../SpoolCheck/SpoolStructureViewer.vue'

const { app } = useApplication()
const selectedFiles = ref([]), busy = ref(false), error = ref(''), message = ref(''), job = ref(null)
const result = ref(null), sheet = ref(''), offset = ref(0), dialog = ref(null), previewBusy = ref(false)
const columns = computed(() => (result.value?.columns || []).map(field => ({ field, title: field, width: 160 })))
const pageSize = 200
const params = extra => new URLSearchParams({ project_id: app.value.id, ...extra })
let controller = null, active = true
async function preview(nextSheet = sheet.value, nextOffset = 0) {
  previewBusy.value = true; error.value = ''
  try {
    const data = await requestJson(`/pcf_idf/jobs/${result.value.jobId}/result/?${params({ sheet: nextSheet, offset: nextOffset, limit: pageSize })}`)
    if (!active) return
    result.value = { ...result.value, ...data }; sheet.value = data.sheet; offset.value = nextOffset
  } catch (cause) { if (active) error.value = cause.message }
  finally { if (active) previewBusy.value = false }
}
async function leave() {
  if (!busy.value && (!result.value || result.value.confirmed)) return true
  return await dialog.value.open({ title: '离开文件解析', text: busy.value ? '解析任务仍会在任务中心继续。是否离开？' : '解析结果尚未确认。是否离开？', confirmText: '离开' })
}
async function parse() {
  if (!selectedFiles.value.length || busy.value) return
  if (result.value && !result.value.confirmed && !(await leave())) return
  busy.value = true; error.value = ''; message.value = ''; result.value = null; controller = new AbortController()
  try {
    const body = new FormData()
    selectedFiles.value.forEach(file => body.append('files', file))
    const data = await postForm(`/pcf_idf/uploads/?${params()}`, body)
    job.value = data.job
    const finished = await waitForJob(app.value.id, data.job, { signal: controller.signal, onProgress: item => { if (active) job.value = item } })
    if (!active) return
    job.value = finished
    if (finished.status !== 'succeeded') throw new Error(finished.error || '解析任务已取消')
    result.value = { jobId: finished.id, confirmed: false }
    await preview('', 0)
    message.value = '解析完成。请核对工作表和空间预览，再确认保存。'
  } catch (cause) { if (active && cause.name !== 'AbortError') error.value = cause.message }
  finally { if (active) busy.value = false }
}
async function confirm() {
  if (!result.value || busy.value) return
  busy.value = true; error.value = ''
  try {
    const data = await postJson(`/pipecloud/models/publish/?${params()}`, { job_id: result.value.jobId })
    if (!active) return
    result.value.confirmed = true; message.value = data.message
  } catch (cause) { if (active) error.value = cause.message }
  finally { if (active) busy.value = false }
}
async function cancel() {
  error.value = ''
  try { await cancelJob(job.value.id, app.value.id) }
  catch (cause) { error.value = cause.message }
}
onBeforeRouteLeave(leave)
onBeforeRouteUpdate(leave)
onBeforeUnmount(() => { active = false; controller?.abort() })
</script>

<template>
  <section class="design-parser">
    <v-alert v-if="error" type="error" variant="tonal" role="alert" class="mb-3">{{$label(error)}}</v-alert>
    <v-alert v-if="message" type="success" variant="tonal" class="mb-3">{{$label(message)}}</v-alert>
    <FileUploadDropzone data-tour="idf-file" :files="selectedFiles" accept=".idf,.pcf" multiple :disabled="busy || previewBusy" @files-selected="files => selectedFiles = Array.from(files || [])" />
    <div class="design-actions">
      <v-btn color="primary" :loading="busy" :disabled="!selectedFiles.length || previewBusy" data-tour="parse-idf" @click="parse">{{ $label("上传并解析") }}</v-btn>
      <v-btn v-if="busy && job && ['queued', 'running'].includes(job.status)" variant="text" @click="cancel">{{ $label("取消任务") }}</v-btn>
      <v-btn v-if="result?.model && !result.confirmed" color="success" :disabled="busy || previewBusy" data-tour="publish-model" @click="confirm">{{ $label("确认发布模型") }}</v-btn>
    </div>
    <p v-if="busy && job" role="status">{{ job.message || $label('等待任务工作进程') }}（{{ job.progress || 0 }}%）</p>
    <template v-if="result?.rows">
      <v-select :model-value="sheet" :items="result.sheets" :label="$label(&quot;解析工作表&quot;)" density="compact" :disabled="busy || previewBusy" @update:model-value="value => preview(value, 0)" />
      <DataVTable data-tour="idf-preview" :records="result.rows" :columns="columns" height="380" />
      <div class="design-actions">
        <span>{{ $label("第") }} {{ result.total ? offset + 1 : 0 }}～{{ Math.min(offset + pageSize, result.total) }} {{ $label("条，共") }} {{ result.total }} {{ $label("条") }}</span>
        <v-btn variant="text" :disabled="!offset || previewBusy" @click="preview(sheet, Math.max(0, offset - pageSize))">{{ $label("上一页") }}</v-btn>
        <v-btn variant="text" :disabled="offset + pageSize >= result.total || previewBusy" @click="preview(sheet, offset + pageSize)">{{ $label("下一页") }}</v-btn>
      </div>
      <template v-if="result.model">
        <h3>{{ $label("空间预览") }}</h3>
        <p class="parser-description">{{ $label("本页显示") }} {{ result.model.components.length }} {{ $label("个元件，模型共") }} {{ result.model.total }} {{ $label("个元件。完整模型将在确认后供管段查询使用。") }}</p>
        <div class="design-model"><SpoolStructureViewer :spool="result.model" /></div>
      </template>
    </template>
    <UnsavedChangesDialog ref="dialog" />
  </section>
</template>

<style scoped>
.design-actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 16px 0; }
.parser-description { color: var(--muted); font-size: 13px; line-height: 1.8; margin-bottom: 16px; }
.design-model { height: 460px; margin-top: 12px; }
</style>
