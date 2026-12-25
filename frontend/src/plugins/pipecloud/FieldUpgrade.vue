<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { API_PREFIX, requestJson, postJson } from '../../api/http'
import { waitForJob } from '../../platform/jobs/api'

const props = defineProps({ projectId: { type: Number, required: true } })
const emit = defineEmits(['ready'])
const state = ref(null), busy = ref(false), error = ref(''), progress = ref('')
let generation = 0, controller = null
const endpoint = () => `/pipecloud/field-upgrade/?project_id=${props.projectId}`
async function load() {
  const current = generation
  try {
    const data = await requestJson(endpoint())
    if (current === generation) state.value = data
  } catch (cause) { if (current === generation) error.value = cause.message }
}
watch(() => props.projectId, () => { generation++; controller?.abort(); state.value = null; error.value = ''; load() }, { immediate: true })
onBeforeUnmount(() => { generation++; controller?.abort() })
async function prepare() {
  const current = generation
  busy.value = true; error.value = ''
  try {
    const data = await postJson(endpoint(), { action: 'preview', revision: state.value.report.revision })
    if (current === generation) state.value = { ...state.value, ...data, can_resume: true }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) busy.value = false }
}
async function apply() {
  const current = generation, id = props.projectId
  busy.value = true; error.value = ''; controller = new AbortController()
  try {
    const { job } = await postJson(endpoint(), { action: 'apply', plan_id: state.value.plan.id })
    const result = await waitForJob(id, job, { signal: controller.signal, onProgress: item => { if (current === generation) progress.value = item.message || '等待任务工作进程执行升级' } })
    if (current !== generation) return
    if (result.status !== 'succeeded') throw new Error(result.error || '升级已取消，可在检查进度后继续')
    await load()
    if (!state.value?.needed) emit('ready')
  } catch (cause) {
    if (current === generation && cause.name !== 'AbortError') { error.value = cause.message; await load() }
  } finally { if (current === generation) { busy.value = false; progress.value = '' } }
}
</script>

<template>
  <section class="field-upgrade">
    <div class="management-subhead"><h3>{{ $label("配置升级") }}</h3></div>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3" role="alert">{{$label(error)}}</v-alert>
    <template v-if="state?.needed">
      <p class="management-description">{{ $label("将计划表的“材料焊接状态”由文本修正为布尔类型（是／否）。保留字段名和记录编号，先校验并备份原值，再执行转换。") }}</p>
      <p v-if="state.report" class="management-muted mb-3">{{ $label("共") }} {{ state.report.rows }} {{ $label("条记录：是") }} {{ state.report.counts.true }} {{ $label("条，否") }} {{ state.report.counts.false }} {{ $label("条，空值") }} {{ state.report.counts.empty }} {{ $label("条。空值保持为空。") }}</p>
      <v-table v-if="state.report?.errors.length" class="management-table mb-3"><thead><tr><th>{{ $label("记录编号") }}</th><th>{{ $label("无法识别的原值") }}</th></tr></thead><tbody><tr v-for="item in state.report.errors" :key="item.row_id"><td>{{ item.row_id }}</td><td>{{ item.value }}</td></tr></tbody></v-table>
      <p v-if="state.report?.errors.length" class="management-description">{{ $label("请先核对这些值，再重新检查；当前不会转换任何记录。") }}</p>
      <p v-if="state.plan" class="management-description">{{ $label("已保存原值备份，共") }} {{ state.plan.rows }} {{ $label("条，已处理") }} {{ state.plan.processed }} {{ $label("条。升级期间表单暂时锁定，失败可继续执行。") }}</p>
      <p v-if="state.plan?.error" class="management-description">{{ state.plan.error }}</p>
      <v-progress-linear v-if="busy" indeterminate color="primary" class="mb-3" />
      <p v-if="progress" class="management-muted mb-3" role="status">{{$label(progress)}}</p>
      <div class="management-actions">
        <v-btn v-if="state.plan?.backup_id" variant="text" :href="`${API_PREFIX}/platform/files/${state.plan.backup_id}/content/?project_id=${projectId}&version=1`" target="_blank" rel="noopener">{{ $label("下载原值备份") }}</v-btn>
        <v-btn v-if="state.report?.can_apply && !state.plan" color="secondary" variant="tonal" :loading="busy" @click="prepare">{{ $label("校验并备份") }}</v-btn>
        <v-btn v-if="state.plan && state.can_resume" color="primary" :loading="busy" @click="apply">{{ state.plan.status === 'proposed' ? $label('确认原地升级') : $label('继续字段升级') }}</v-btn>
        <v-btn variant="text" :disabled="busy" @click="error = ''; load()">{{ $label("重新检查") }}</v-btn>
      </div>
    </template>
    <template v-else-if="state"><p class="management-description">{{ $label("状态字段类型已符合要求，可以更新 PipeCloud 的表单分组配置。") }}</p><v-btn color="primary" @click="emit('ready')">{{ $label("更新菜单分组") }}</v-btn></template>
    <p v-else class="management-muted">{{ $label("正在检查已有配置…") }}</p>
  </section>
</template>

<style scoped>
.field-upgrade { margin-top:20px; padding:20px; border:1px solid var(--line); border-radius:8px; background:var(--panel); }
</style>
