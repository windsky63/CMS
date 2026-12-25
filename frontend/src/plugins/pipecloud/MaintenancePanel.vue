<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { postJson, requestJson } from '../../api/http'
const props = defineProps({ projectId: { type: Number, required: true } })
const state = ref(null), error = ref(''), busy = ref(false)
let generation = 0
const endpoint = () => `/pipecloud/business/schedule/maintenance/?project_id=${props.projectId}`
watch(() => props.projectId, async () => {
  const current = ++generation
  state.value = null; error.value = ''
  try { const data = await requestJson(endpoint()); if (current === generation) state.value = data }
  catch (cause) { if (current === generation) error.value = cause.message }
}, { immediate: true })
onBeforeUnmount(() => { generation++ })
async function change(enabled) {
  const current = generation
  busy.value = true; error.value = ''
  try { const data = await postJson(endpoint(), { enabled }); if (current === generation) state.value = data }
  catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) busy.value = false }
}
</script>

<template>
  <section class="maintenance-panel">
    <h3>{{ $label("每日计划维护") }}</h3>
    <p class="management-description">{{ $label("开启后由任务中心每小时检查一次，按业务时区同步前一天的施工完成情况，并滚动未完成计划。下料延期会连带重排尚未施工的焊接计划，遵守排产策略中的产能和工作日；已有施工记录的计划不会移动。需要任务工作进程持续运行。") }}</p>
    <v-alert v-if="error || state?.error" type="error" variant="tonal" class="mb-3">{{ error || state.error }}</v-alert>
    <v-switch v-if="state" :model-value="state.enabled" :disabled="!state.canEdit || busy" :loading="busy" :label="$label(&quot;自动同步完成情况并滚动计划&quot;)" color="primary" hide-details @update:model-value="change" />
    <p v-if="state && !state.canEdit" class="management-muted">{{ $label("已由另一位应用管理员配置，可请创建者在任务中心调整。") }}</p>
  </section>
</template>

<style scoped>
.maintenance-panel { border: 1px solid var(--line); border-radius:8px; margin-top: 20px; padding:20px; background:var(--panel); }
h3 { font-size: 15px; margin-bottom: 10px; }
</style>
