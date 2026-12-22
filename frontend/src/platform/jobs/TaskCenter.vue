<script setup>
import { computed, inject, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import PageHeader from '../../components/PageHeader.vue'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
import { requestJson } from '../../api/http'
import { fetchBusinessTables } from '../../api/businessTables'
import { downloadUrl } from '../files/api'
import { fetchJobs, fetchJob, cancelJob, retryJob, fetchSchedules, scheduleExport, toggleSchedule, deleteSchedule } from './api'

const { apps } = inject('erpApps')
const route = useRoute()
const rows = ref([]), schedules = ref([]), page = ref(1), total = ref(0), loading = ref(false), busy = ref(false), error = ref('')
const workerOnline = ref(true), canSchedule = ref(false), tables = ref([]), scheduleOpen = ref(false), tableId = ref(null), interval = ref(86400)
const detail = ref(null), detailOpen = ref(false)
const statuses = { queued: '排队中', running: '执行中', succeeded: '已完成', failed: '失败', cancelled: '已取消' }
const colors = { queued: 'secondary', running: 'primary', succeeded: 'success', failed: 'error', cancelled: 'secondary' }
const active = item => ['queued', 'running'].includes(item.status)
const hasActive = computed(() => rows.value.some(active))
const date = value => value ? new Date(value).toLocaleString() : '—'
let generation = 0, timer

async function load(silent = false) {
  clearTimeout(timer)
  const current = ++generation
  if (!selectedProjectId.value) { rows.value = []; return }
  if (!silent) loading.value = true
  error.value = ''
  try {
    const data = await fetchJobs(page.value)
    if (current !== generation) return
    rows.value = data.jobs; total.value = data.total; workerOnline.value = data.worker_online
    if (detailOpen.value && detail.value && active(detail.value.job)) {
      const updated = await fetchJob(detail.value.job.id)
      if (current === generation) detail.value = updated
    }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally {
    if (current === generation) {
      loading.value = false
      if (hasActive.value) timer = setTimeout(() => load(true), 5000)
    }
  }
}

async function initialize() {
  clearTimeout(timer); const current = ++generation
  rows.value = []; schedules.value = []; detailOpen.value = false; scheduleOpen.value = false; canSchedule.value = false; tables.value = []; page.value = 1
  if (!selectedProjectId.value) { loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const me = await requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)
    if (current !== generation) return
    canSchedule.value = me.permissions?.includes('project.edit') === true
    if (canSchedule.value) {
      const data = await fetchSchedules()
      if (current !== generation) return
      schedules.value = data.schedules
      if (me.permissions?.includes('form.view')) {
        const catalog = await fetchBusinessTables()
        if (current !== generation) return
        tables.value = catalog.tables || []
      }
    }
    await load()
    if (route.query.job && selectedProjectId.value && /^\d+$/.test(String(route.query.job))) await showDetail({ id: Number(route.query.job) })
  } catch (cause) { if (current === generation) { error.value = cause.message; loading.value = false } }
}

async function act(operation) {
  clearTimeout(timer)
  const current = generation
  busy.value = true; error.value = ''
  try { await operation(); if (current === generation) await load() }
  catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
async function showDetail(item) {
  const current = generation
  busy.value = true; error.value = ''
  try { const data = await fetchJob(item.id); if (current === generation) { detail.value = data; detailOpen.value = true } }
  catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
async function changeSchedule(item, remove = false) {
  if (remove && !window.confirm('删除这项定时任务？已生成的任务与文件会保留。')) return
  const projectId = selectedProjectId.value
  await act(async () => {
    if (remove) await deleteSchedule(item); else await toggleSchedule(item)
    if (projectId !== selectedProjectId.value) return
    const data = await fetchSchedules()
    if (projectId === selectedProjectId.value) schedules.value = data.schedules
  })
}
async function createSchedule() {
  const projectId = selectedProjectId.value
  await act(async () => {
    await scheduleExport(tableId.value, interval.value, `定时导出 · ${tables.value.find(item => item.id === tableId.value)?.name || ''}`)
    if (projectId !== selectedProjectId.value) return
    const data = await fetchSchedules()
    if (projectId === selectedProjectId.value) { schedules.value = data.schedules; scheduleOpen.value = false }
  })
}
async function startBulk() {
  if (!window.confirm('确认按每 100 行分批提交？失败或取消后已提交部分会保留，可续跑。')) return
  const id=detail.value.job.bulk_run.id, projectId=selectedProjectId.value
  await act(async()=>{
    const {postJson}=await import('../../api/http')
    await postJson(`/platform/jobs/imports/${id}/start/?project_id=${projectId}`,{})
    if(projectId===selectedProjectId.value) detailOpen.value=false
  })
}
watch(selectedProjectId, initialize, { immediate: true })
watch(() => route.query.project_id, id => { if (id && /^\d+$/.test(String(id))) setSelectedProjectId(Number(id)) }, { immediate: true })
onBeforeUnmount(() => { generation++; clearTimeout(timer) })
</script>

<template>
  <div>
    <PageHeader title="任务中心" description="查看我的后台任务、执行进度和结果。">
      <template #actions><v-btn variant="tonal" prepend-icon="mdi-refresh" :disabled="busy || loading" @click="load()">刷新</v-btn><v-btn v-if="canSchedule && tables.length" color="primary" prepend-icon="mdi-clock-plus-outline" :disabled="busy || loading" @click="tableId = tables[0]?.id; scheduleOpen = true">定时导出</v-btn></template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{ error }}</v-alert>
    <v-alert v-if="!workerOnline && hasActive" type="info" variant="tonal" class="mb-4">任务已保存，正在等待后台工作进程处理。</v-alert>
    <v-card class="pa-4" elevation="0" :loading="loading">
      <v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" label="应用" variant="outlined" hide-details density="compact" class="mb-4" :disabled="busy" @update:model-value="setSelectedProjectId" />
      <v-table><thead><tr><th>任务</th><th>状态</th><th>进度</th><th>提交时间</th><th>操作</th></tr></thead><tbody>
        <tr v-for="item in rows" :key="item.id"><td>{{ item.title }}</td><td><v-chip size="small" :color="colors[item.status]">{{ statuses[item.status] || item.status }}</v-chip><span v-if="item.cancel_requested && item.status === 'running'" class="text-caption ml-2">正在取消</span></td><td style="min-width:140px"><v-progress-linear :model-value="item.progress" :color="colors[item.status]" height="6" rounded /><small>{{ item.status === 'succeeded' ? '100%' : item.message || `${item.progress}%` }}</small></td><td>{{ date(item.created_at) }}</td><td class="task-actions"><v-btn size="small" variant="text" :disabled="busy" @click="showDetail(item)">详情</v-btn><v-btn v-if="active(item)" size="small" variant="text" :disabled="busy || item.cancel_requested" @click="act(() => cancelJob(item.id))">取消</v-btn><v-btn v-if="['failed','cancelled'].includes(item.status)" size="small" variant="text" :disabled="busy" @click="act(() => retryJob(item.id))">重试</v-btn></td></tr>
        <tr v-if="!rows.length && !loading"><td colspan="5" class="text-center py-8 text-medium-emphasis">暂无任务。可从表单列表提交导出。</td></tr>
      </tbody></v-table>
      <v-pagination v-if="total > 50" v-model="page" :length="Math.ceil(total/50)" :disabled="busy || loading" @update:model-value="load()" />
    </v-card>
    <v-expansion-panels v-if="canSchedule" class="mt-4" variant="accordion"><v-expansion-panel title="我的定时任务"><v-expansion-panel-text>
      <v-table v-if="schedules.length"><thead><tr><th>任务</th><th>间隔</th><th>下次执行</th><th>状态</th><th>操作</th></tr></thead><tbody><tr v-for="item in schedules" :key="item.id"><td>{{ item.title }}<small v-if="item.error" class="d-block text-error">{{ item.error }}</small></td><td>{{ Math.round(item.interval/3600) }} 小时</td><td>{{ date(item.next_run) }}</td><td>{{ item.enabled ? '启用' : '暂停' }}</td><td class="task-actions"><v-btn size="small" variant="text" :disabled="busy" @click="changeSchedule(item)">{{ item.enabled ? '暂停' : '启用' }}</v-btn><v-btn size="small" variant="text" color="error" :disabled="busy" @click="changeSchedule(item, true)">删除</v-btn></td></tr></tbody></v-table><p v-else>暂无定时任务。</p>
    </v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
    <v-dialog v-model="detailOpen" max-width="760" scrollable><v-card v-if="detail" :title="detail.job.title"><v-card-text>
      <p class="mb-3">{{ statuses[detail.job.status] }} · 已尝试 {{ detail.job.attempts }} 次</p>
      <v-alert v-if="detail.job.error" type="error" variant="tonal" class="mb-3">{{ detail.job.error }}</v-alert>
      <v-btn v-if="detail.job.result?.file_id" :href="downloadUrl(detail.job.result.file_id, detail.job.result.file_version)" color="primary" prepend-icon="mdi-download">下载结果</v-btn>
      <p v-if="detail.job.result?.rows != null" class="mt-2">导出 {{ detail.job.result.rows }} 条记录。</p>
      <p v-if="detail.job.result?.import" class="mt-2">导入完成：新增 {{ detail.job.result.import.created }} · 更新 {{ detail.job.result.import.updated }} · 跳过 {{ detail.job.result.import.skipped }}</p>
      <p v-if="detail.job.result?.preflight" class="mt-2">后台预检：共 {{detail.job.result.preflight.total}} 行，预计新增 {{detail.job.result.preflight.created}} · 更新 {{detail.job.result.preflight.updated}} · 跳过 {{detail.job.result.preflight.skipped}}</p>
      <div v-if="detail.job.bulk_run"><p class="my-3">分批提交：已保存 {{detail.job.bulk_run.completed}} / {{detail.job.bulk_run.total}} 行。已保存部分不会因后续失败或取消撤销。</p><v-btn v-if="detail.job.bulk_run.status==='ready'" color="primary" :disabled="busy" @click="startBulk">确认分批导入</v-btn><v-btn v-if="detail.job.bulk_run.status==='running' && ['failed','cancelled'].includes(detail.job.status)" :disabled="busy" @click="startBulk">从已提交位置续跑</v-btn><v-alert v-if="detail.job.result?.valid===false" type="error" variant="tonal">预检失败，请下载错误报告修正源文件后重新提交。</v-alert></div>
      <v-list v-if="detail.attempts.length" density="compact"><v-list-item v-for="attempt in detail.attempts" :key="attempt.number" :title="`第 ${attempt.number} 次 · ${statuses[attempt.status] || attempt.status}`" :subtitle="attempt.error || date(attempt.started_at)" /></v-list>
    </v-card-text><v-card-actions><v-spacer /><v-btn @click="detailOpen = false">关闭</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="scheduleOpen" max-width="520" :persistent="busy"><v-card title="定时导出表单"><v-card-text>
      <p class="mb-4 text-body-2">按固定间隔生成 CSV。已有任务未结束时会跳过本次，停机期间不补发重复任务。</p>
      <v-select v-model="tableId" :items="tables" item-title="name" item-value="id" label="表单" variant="outlined" :disabled="busy" />
      <v-select v-model="interval" :items="[{title:'每小时',value:3600},{title:'每天',value:86400},{title:'每周',value:604800}]" label="执行间隔" variant="outlined" :disabled="busy" />
      <v-alert v-if="error" type="error" variant="tonal">{{ error }}</v-alert>
    </v-card-text><v-card-actions><v-spacer /><v-btn :disabled="busy" @click="scheduleOpen = false">取消</v-btn><v-btn color="primary" :loading="busy" :disabled="!tableId" @click="createSchedule">创建</v-btn></v-card-actions></v-card></v-dialog>
  </div>
</template>

<style scoped>
.task-actions { white-space: nowrap; }
</style>
