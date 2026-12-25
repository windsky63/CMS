<script setup>
import { computed, ref, watch } from 'vue'
import { requestJson, postJson } from '../../api/http'
import { selectedProjectParams, selectedProjectId } from '../../services/projectState'
const props = defineProps({ table: Object, plan: Object })
const open = defineModel()
const emit = defineEmits(['applied'])
const plans = ref([]), busy = ref(false), error = ref(''), selected = ref(null), result = ref(null)
const statuses = {proposed:'待执行',schema:'结构处理中',backfill:'分批回填中',failed:'失败可重试',completed:'已完成'}
const types = {text:'文本',number:'数字',integer:'整数',money:'金额',date:'日期',datetime:'日期时间',boolean:'是/否',enum:'枚举',dictionary:'字典',json:'JSON',attachment:'附件',member:'人员'}
const existing = computed(() => new Set((selected.value?.before.fields || []).map(field => field.key)))
const sourceLabel = key => selected.value?.before.fields.find(field => field.key === key)?.label || key
const path = (suffix = '') => `/platform/data/tables/${props.table.id}/upgrades/${suffix}?${selectedProjectParams()}`
let generation = 0
async function run(operation) {
  const current = generation; busy.value = true; error.value = ''
  try { await operation(current) } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) busy.value = false }
}
async function load(current) {
  const data = await requestJson(path())
  if (current === generation) plans.value = data.plans
}
watch(open, value => {
  generation++
  if (value) { selected.value = props.plan; result.value = null; plans.value = []; run(load) }
  else busy.value = false
})
watch(selectedProjectId, () => { generation++; open.value = false })
function apply() {
  const plan = selected.value
  run(async current => {
    const data = await postJson(path(`${plan.id}/apply/`), {})
    if (current !== generation) return
    selected.value = data.plan; result.value = data
    emit('applied', data)
    await load(current)
  })
}
</script>
<template>
  <v-dialog v-model="open" max-width="860" scrollable :persistent="busy">
    <v-card :title="plan ? $label('保存前确认历史数据处理') : $label('历史数据处理记录')">
      <v-card-text>
        <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ $label(error) }}</v-alert>
        <v-alert v-if="result" type="success" variant="tonal" class="mb-3">
          {{ result.async ? $label('历史数据处理已提交，请在任务中心查看进度。') : $label('表单设计与历史数据已保存') }}
          <router-link v-if="result.async" :to="`/management/tasks?project_id=${selectedProjectId}`">{{ $label('前往任务中心') }}</router-link>
        </v-alert>
        <template v-if="selected">
          <p class="mb-3">{{ $label('表单名称') }}: {{ selected.before.name }} → {{ selected.name || selected.before.name }}</p>
          <p class="mb-3">{{ $label('当前有效记录数') }}: {{ selected.before.rows }}</p>
          <v-table density="compact" class="mb-3"><thead><tr><th>{{ $label('字段名称') }}</th><th>{{ $label('数据类型') }}</th><th>{{ $label('历史数据处理方式') }}</th></tr></thead><tbody>
            <tr v-for="field in selected.fields" :key="field.key"><td>{{ field.label }} <small v-if="!existing.has(field.key)">{{ $label('新增') }}</small></td><td>{{ $label(types[field.type] || field.type) }}</td><td>
              <template v-if="selected.copy_from[field.key]">{{ $label('从原字段转换复制') }}: {{ sourceLabel(selected.copy_from[field.key]) }}</template>
              <template v-else-if="Object.hasOwn(selected.defaults, field.key)">{{ $label('统一填充值') }}: {{ selected.defaults[field.key] }}</template>
              <template v-else>{{ existing.has(field.key) ? $label('保留已有数据') : $label('留空') }}</template>
            </td></tr>
          </tbody></v-table>
          <p class="mb-3">{{ $label('确认后保存本次表单设计，并处理预览时已有的有效记录。原字段和原值保留；只填目标空值，回收站记录保持原状。') }}</p>
          <v-alert type="info" variant="tonal" class="mb-3">{{ selected.before.rows > 500 ? $label('超过 500 条记录，将在任务中心分批处理；失败时保留已完成批次，可继续执行。') : $label('500 条以内的历史数据在同一事务中处理；回填失败时新增字段保留，修正后可重试。') }}</v-alert>
          <v-alert v-if="selected.error" type="error" variant="tonal" class="mb-3">{{ selected.error }}</v-alert>
        </template>
        <template v-if="!plan">
          <v-btn variant="text" :disabled="busy" @click="run(load)">{{ $label('刷新进度') }}</v-btn>
          <v-list><v-list-item v-for="entry in plans" :key="entry.id" :title="$label('计划 #{p0} · {p1}', {p0:entry.id,p1:$label(statuses[entry.status] || entry.status)})" :subtitle="entry.error || $label('已检查 {count} 条记录', {count:entry.processed || 0})"><template #append><v-btn variant="text" :disabled="busy" @click="selected = entry; result = null">{{ $label('查看') }}</v-btn></template></v-list-item></v-list>
          <p v-if="!plans.length">{{ $label('暂无历史数据处理记录') }}</p>
        </template>
      </v-card-text>
      <v-card-actions><v-spacer/><v-btn :disabled="busy" @click="open = false">{{ result ? $label('关闭') : plan ? $label('返回修改') : $label('关闭') }}</v-btn><v-btn v-if="selected && selected.status !== 'completed' && !result?.async" color="primary" :loading="busy" @click="apply">{{ selected.status === 'failed' ? $label('重试') : $label('确认保存并处理历史数据') }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>
