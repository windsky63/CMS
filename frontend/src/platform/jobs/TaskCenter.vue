<script setup>
import ActionDrawer from '../../components/ActionDrawer.vue'
import {language as uiLocale,t} from '../../i18n'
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
const hasActive = computed(() => rows.value.some(active) || (detailOpen.value && detail.value && active(detail.value.job)))
const refreshError = ref('')
const dialogError = ref('')
const scheduleError = ref('')
const scheduleStale = ref(false)
const initializationFailed = ref(false)
watch([detailOpen, scheduleOpen], () => { dialogError.value = '' })
const date = value => value ? new Date(value).toLocaleString(uiLocale.value) : '—'
let generation = 0, timer

async function load(silent = false) {
  clearTimeout(timer)
  const current = ++generation
  if (!selectedProjectId.value) { rows.value = []; return }
  if (!silent) loading.value = true
  if (!silent) error.value = ''
  try {
    const data = await fetchJobs(page.value)
    if (current !== generation) return
    rows.value = data.jobs; total.value = data.total; workerOnline.value = data.worker_online
    if (detailOpen.value && detail.value && active(detail.value.job)) {
      const updated = await fetchJob(detail.value.job.id)
      if (current === generation) detail.value = updated
    }
    if (current === generation) refreshError.value = ''
  } catch (cause) {
    if (current === generation) refreshError.value = cause.message
  } finally {
    if (current === generation) {
      loading.value = false
      if (hasActive.value) timer = setTimeout(() => load(true), 5000)
    }
  }
}

async function initialize() {
  clearTimeout(timer); const current = ++generation
  refreshError.value = ''
  scheduleError.value = ''; scheduleStale.value = false; initializationFailed.value = false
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
        const catalog = await fetchBusinessTables({summary:true})
        if (current !== generation) return
        tables.value = catalog.tables || []
      }
    }
    await load()
    if (route.query.job && selectedProjectId.value && /^\d+$/.test(String(route.query.job))) await showDetail({ id: Number(route.query.job) })
  } catch (cause) { if (current === generation) { initializationFailed.value = true; error.value = cause.message; loading.value = false } }
}

async function act(operation, inDrawer = false) {
  clearTimeout(timer)
  const current = generation
  busy.value = true; error.value = ''
  dialogError.value = ''
  if (inDrawer) scheduleError.value = ''
  try { await operation(); if (current === generation) await load(true) }
  catch (cause) {
    if (current === generation) {
      if (inDrawer) scheduleError.value = cause.message
      else if (detailOpen.value || scheduleOpen.value) dialogError.value = cause.message
      else error.value = cause.message
      if (hasActive.value) timer = setTimeout(() => load(true), 5000)
    }
  }
  finally { busy.value = false }
}
async function showDetail(item) {
  const current = generation
  busy.value = true; error.value = ''
  try {
    const data = await fetchJob(item.id)
    if (current === generation) {
      detail.value = data; detailOpen.value = true
      if (active(data.job)) {
        clearTimeout(timer)
        timer = setTimeout(() => load(true), 5000)
      }
    }
  }
  catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
async function reloadSchedules(projectId, inDrawer = false, saved = true) {
  try {
    const data = await fetchSchedules()
    if (projectId !== selectedProjectId.value) return
    schedules.value = data.schedules
    scheduleStale.value = false
    scheduleError.value = ''
  } catch (cause) {
    if (projectId !== selectedProjectId.value) return
    scheduleStale.value = true
    scheduleError.value = inDrawer ? (saved ? t('refreshAfterSave') : cause.message) : ''
  }
}
async function changeSchedule(item, remove = false) {
  if (remove && !window.confirm('删除这项定时任务？已生成的任务与文件会保留。')) return
  const projectId = selectedProjectId.value
  await act(async () => {
    if (remove) await deleteSchedule(item); else await toggleSchedule(item)
    if (projectId !== selectedProjectId.value) return
    await reloadSchedules(projectId, true)
  }, true)
}
async function createSchedule() {
  const projectId = selectedProjectId.value
  await act(async () => {
    await scheduleExport(tableId.value, interval.value, `定时导出 · ${tables.value.find(item => item.id === tableId.value)?.name || ''}`)
    if (projectId !== selectedProjectId.value) return
    scheduleOpen.value = false
    await reloadSchedules(projectId)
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
    <PageHeader :title="$label(&quot;任务中心&quot;)" :description="$label(&quot;查看我的后台任务、执行进度和结果。&quot;)">
      <template #actions>
      <ActionDrawer v-if="canSchedule" :disabled="initializationFailed || (scheduleStale && !scheduleError)" :heading="$label('我的定时任务')" icon="mdi-clock-outline">
        <v-alert v-if="scheduleError" type="warning" variant="tonal" class="mb-3">{{scheduleError}}<v-btn variant="text" @click="reloadSchedules(selectedProjectId,true,false)">{{ $label('刷新') }}</v-btn></v-alert><v-table v-if="!scheduleStale && schedules.length"><thead><tr><th> {{ $label("任务") }} </th><th> {{ $label("间隔") }} </th><th> {{ $label("下次执行") }} </th><th> {{ $label("状态") }} </th><th> {{ $label("操作") }} </th></tr></thead><tbody><tr v-for="item in schedules" :key="item.id"><td>{{ item.title }}<small v-if="item.error" class="d-block text-error">{{ item.error }}</small></td><td>{{ Math.round(item.interval/3600) }} {{ $label("小时") }} </td><td>{{ date(item.next_run) }}</td><td>{{ item.enabled ? $label("启用") : $label("暂停") }}</td><td class="task-actions"><v-btn size="small" variant="text" :disabled="busy" @click="changeSchedule(item)">{{ item.enabled ? $label("暂停") : $label("启用") }}</v-btn><v-btn size="small" variant="text" color="error" :disabled="busy" @click="changeSchedule(item, true)"> {{ $label("删除") }} </v-btn></td></tr></tbody></v-table><p v-else-if="!scheduleStale"> {{ $label("暂无定时任务。") }} </p>
      </ActionDrawer>
      <v-btn variant="tonal" prepend-icon="mdi-refresh" :disabled="busy || loading" data-tour="refresh-tasks" @click="initializationFailed || scheduleStale ? initialize() : load()"> {{ $label("刷新") }} </v-btn><v-btn v-if="canSchedule && tables.length" :disabled="busy || loading || scheduleStale" color="primary" prepend-icon="mdi-clock-plus-outline" @click="tableId = tables[0]?.id; scheduleOpen = true"> {{ $label("定时导出") }} </v-btn></template>
    </PageHeader>
    <v-alert v-if="scheduleStale && !scheduleError" type="warning" variant="tonal" class="mb-3">{{ t('refreshAfterSave') }}</v-alert>
    <v-alert v-if="refreshError && !detailOpen" type="warning" variant="tonal" class="mb-3">{{refreshError}}</v-alert>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert>
    <v-alert v-if="!refreshError && !workerOnline && hasActive" type="info" variant="tonal" class="mb-4"> {{ $label("任务已保存，正在等待后台工作进程处理。") }} </v-alert>
    <v-card class="pa-4" elevation="0" :loading="loading">
      <v-select :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" :label="$label(&quot;应用&quot;)" variant="outlined" hide-details density="compact" class="mb-4" :disabled="busy" @update:model-value="setSelectedProjectId" />
      <v-table><thead><tr><th> {{ $label("任务") }} </th><th> {{ $label("状态") }} </th><th> {{ $label("进度") }} </th><th> {{ $label("提交时间") }} </th><th> {{ $label("操作") }} </th></tr></thead><tbody>
        <tr v-for="item in rows" :key="item.id"><td>{{ item.title }}</td><td><v-chip size="small" :color="colors[item.status]">{{ $label(statuses[item.status] || item.status) }}</v-chip><span v-if="item.cancel_requested && item.status === 'running'" class="text-caption ml-2"> {{ $label("正在取消") }} </span></td><td style="min-width:140px"><v-progress-linear :model-value="item.progress" :color="colors[item.status]" height="6" rounded /><small>{{ item.status === 'succeeded' ? '100%' : item.message || `${item.progress}%` }}</small></td><td>{{ date(item.created_at) }}</td><td class="task-actions"><v-btn size="small" variant="text" :disabled="busy" data-tour="task-detail" @click="showDetail(item)"> {{ $label("详情") }} </v-btn><v-btn v-if="active(item)" size="small" variant="text" :disabled="busy || item.cancel_requested" @click="act(() => cancelJob(item.id))"> {{ $label("取消") }} </v-btn><v-btn v-if="['failed','cancelled'].includes(item.status)" size="small" variant="text" :disabled="busy" @click="act(() => retryJob(item.id))"> {{ $label("重试") }} </v-btn></td></tr>
        <tr v-if="!rows.length && !loading"><td colspan="5" class="text-center py-8 text-medium-emphasis"> {{ $label("暂无任务。可从表单列表提交导出。") }} </td></tr>
      </tbody></v-table>
      <v-pagination v-if="total > 50" v-model="page" :length="Math.ceil(total/50)" :disabled="busy || loading" @update:model-value="load()" />
    </v-card>
    <v-dialog v-model="detailOpen" max-width="760" scrollable><v-card data-tour="task-details" v-if="detail" :title="detail.job.title"><v-card-text>
      <p class="mb-3">{{ $label(statuses[detail.job.status]) }} {{ $label("· 已尝试") }} {{ detail.job.attempts }} {{ $label("次") }} </p>
      <v-alert v-if="dialogError" role="alert" type="error" variant="tonal" class="mb-3">{{dialogError}}</v-alert>
      <v-alert v-else-if="refreshError" type="warning" variant="tonal" class="mb-3">{{refreshError}} <v-btn variant="text" :loading="loading" @click="load()">{{ $label('重试') }}</v-btn></v-alert>
      <v-alert v-if="!dialogError && !refreshError && detail.job.error" type="error" variant="tonal" class="mb-3">{{ detail.job.error }}</v-alert>
      <v-btn v-if="detail.job.result?.file_id" :href="downloadUrl(detail.job.result.file_id, detail.job.result.file_version)" color="primary" prepend-icon="mdi-download"> {{ $label("下载结果") }} </v-btn>
      <p v-if="detail.job.result?.rows != null" class="mt-2"> {{ $label("导出") }} {{ detail.job.result.rows }} {{ $label("条记录。") }} </p>
      <p v-if="detail.job.result?.import" class="mt-2"> {{ $label("导入完成：新增") }} {{ detail.job.result.import.created }} {{ $label("· 更新") }} {{ detail.job.result.import.updated }} {{ $label("· 跳过") }} {{ detail.job.result.import.skipped }}</p>
      <p v-if="detail.job.result?.preflight" class="mt-2"> {{ $label("后台预检：共") }} {{detail.job.result.preflight.total}} {{ $label("行，预计新增") }} {{detail.job.result.preflight.created}} {{ $label("· 更新") }} {{detail.job.result.preflight.updated}} {{ $label("· 跳过") }} {{detail.job.result.preflight.skipped}}</p>
      <div v-if="detail.job.bulk_run"><p class="my-3"> {{ $label("分批提交：已保存") }} {{detail.job.bulk_run.completed}} / {{detail.job.bulk_run.total}} {{ $label("行。已保存部分不会因后续失败或取消撤销。") }} </p><v-btn v-if="detail.job.bulk_run.status==='ready'" color="primary" :disabled="busy" @click="startBulk"> {{ $label("确认分批导入") }} </v-btn><v-btn v-if="detail.job.bulk_run.status==='running' && ['failed','cancelled'].includes(detail.job.status)" :disabled="busy" @click="startBulk"> {{ $label("从已提交位置续跑") }} </v-btn><v-alert v-if="detail.job.result?.valid===false" type="error" variant="tonal"> {{ $label("预检失败，请下载错误报告修正源文件后重新提交。") }} </v-alert></div>
      <v-list v-if="detail.attempts.length" density="compact"><v-list-item v-for="attempt in detail.attempts" :key="attempt.number" :title="$label(&quot;第 {p0} 次 · {p1}&quot;,{p0:(attempt.number),p1:($label(statuses[attempt.status] || attempt.status))})" :subtitle="attempt.error || date(attempt.started_at)" /></v-list>
    </v-card-text><v-card-actions><v-spacer /><v-btn data-tour="close-task-details" @click="detailOpen = false"> {{ $label("关闭") }} </v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="scheduleOpen" max-width="520" :persistent="busy"><v-card :title="$label(&quot;定时导出表单&quot;)"><v-card-text>
      <p class="mb-4 text-body-2"> {{ $label("按固定间隔生成 CSV。已有任务未结束时会跳过本次，停机期间不补发重复任务。") }} </p>
      <v-select v-model="tableId" :items="tables" item-title="name" item-value="id" :label="$label(&quot;表单&quot;)" variant="outlined" :disabled="busy" />
      <v-select v-model="interval" :items="[{title:$label(&quot;每小时&quot;),value:3600},{title:$label(&quot;每天&quot;),value:86400},{title:$label(&quot;每周&quot;),value:604800}]" :label="$label(&quot;执行间隔&quot;)" variant="outlined" :disabled="busy" />
      <v-alert v-if="dialogError" role="alert" type="error" variant="tonal">{{dialogError}}</v-alert>
    </v-card-text><v-card-actions><v-spacer /><v-btn :disabled="busy" @click="scheduleOpen = false"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="!tableId" @click="createSchedule"> {{ $label("创建") }} </v-btn></v-card-actions></v-card></v-dialog>
  </div>
</template>

<style scoped>
.task-actions { white-space: nowrap; }
</style>
