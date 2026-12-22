<script setup>
import { computed, ref, watch } from 'vue'
import { postForm, requestJson } from '../../api/http'
import { providePluginApplication } from '../../platform/applications'
import FileJobWorkspace from '../../platform/files/FileJobWorkspace.vue'
import SourceFiles from './SourceFiles.vue'

const { app, ready, error } = providePluginApplication()
const configurationError = ref(''), configured = ref(false), options = ref({})
const inputMode = ref('existing'), selection = ref({ sourceProjectId: null, files: [] })
const canSubmit = computed(() => selection.value.sourceProjectId && selection.value.files.length > 0
  && selection.value.files.length <= 100 && selection.value.files.reduce((sum, file) => sum + file.size, 0) <= 256 * 1024 * 1024)
async function submitExisting({ external, options: parameters }) {
  const body = new FormData()
  body.append('source_project_id', selection.value.sourceProjectId)
  body.append('files', JSON.stringify(selection.value.files.map(file => ({ id: file.id, revision: file.revision, unit: file.unit }))))
  body.append('options', JSON.stringify(parameters))
  if (external) body.append('external', external)
  return postForm(`/prefab_depth/runs/?project_id=${app.value.id}`, body)
}
const externalSheet = computed({
  get: () => typeof options.value.external_sheet === 'string' ? options.value.external_sheet : '',
  set: value => { options.value.external_sheet = value || 0 },
})
const labels = {
  plane_check_enabled: '检查预制段共面性', plane_tolerance_mm: '共面容差（毫米）',
  transport_max_mm: '运输最大长度（毫米）', transport_second_mm: '运输第二尺寸（毫米）',
  folded_length_max_m: '折线累计长度上限（米）', slope_coordinate_tolerance_mm: '找坡坐标容差（毫米）',
  external_table_coordinate_tolerance_mm: '外部表坐标匹配容差（毫米）', source_length_margin_ratio: '源长度裕量比例',
}
const fields = ref({})
watch([ready, () => app.value?.id], async ([active, id], _, onCleanup) => {
  configured.value = false; configurationError.value = ''
  if (!active || !id) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const data = await requestJson(`/prefab_depth/configuration/?project_id=${id}`, { signal: controller.signal })
    if (controller.signal.aborted) return
    options.value = { ...data.options, policy: Object.fromEntries(Object.keys(data.policy_fields).map(key => [key, data.policy[key]])) }
    fields.value = data.policy_fields
    configured.value = true
  } catch (cause) { if (!controller.signal.aborted) configurationError.value = cause.message }
}, { immediate: true })
const rate = value => value == null ? '无有效寸径' : `${(value * 100).toFixed(2)}%`
</script>

<template>
  <v-container fluid class="prefab-page pa-4 pa-md-6">
    <v-alert v-if="error || configurationError" type="error">{{ error || configurationError }}</v-alert>
    <v-progress-linear v-else-if="!ready || !configured" indeterminate />
    <FileJobWorkspace v-else :project-id="app.id" title="预制深度" endpoint="/prefab_depth" kind="prefab_depth.calculate" run-permission="prefab_depth.run" :options="options" :submit-job="inputMode === 'existing' ? submitExisting : undefined" :can-submit="!!canSubmit" input-title="选择设计资料与计算参数" submit-label="开始计算" allow-external>
      <template #heading="{ busy, canRun }"><header class="prefab-heading"><div class="heading-main"><span class="prefab-icon"><v-icon icon="mdi-pipe" size="30" /></span><div><h1>预制深度</h1><p>从项目应用选择设计资料，计算预制划分与管段编号。</p></div><v-btn to="/home" variant="text" prepend-icon="mdi-arrow-left">返回应用</v-btn></div><div class="workspace-context"><v-chip size="small" variant="tonal" prepend-icon="mdi-folder-check-outline">结果保存至：{{ app.name }}</v-chip><span class="step-hint">选择设计资料 <v-icon icon="mdi-chevron-right" size="16" /> 运行计算 <v-icon icon="mdi-chevron-right" size="16" /> 核查结果</span></div><v-btn-toggle v-model="inputMode" mandatory divided color="primary" variant="outlined" :disabled="busy || !canRun" class="input-mode"><v-btn value="existing" prepend-icon="mdi-folder-open-outline">选择应用文件</v-btn><v-btn value="upload" prepend-icon="mdi-upload">本地上传</v-btn></v-btn-toggle></header></template>
      <template v-if="inputMode === 'existing'" #source="{ disabled }"><SourceFiles :project-id="app.id" :disabled="disabled" @change="value => selection = value" /></template>
      <template #options="{ disabled }">
        <div class="parameter-heading"><v-icon icon="mdi-tune-variant" size="18" /><h2>计算参数</h2><span>默认沿用算法规则，可按项目调整</span></div>
        <v-row><v-col cols="12" md="4"><v-text-field v-model="options.line_attribute" label="PCF 管线号字段" hint="缺失时使用 PIPELINE-REFERENCE" persistent-hint :disabled="disabled" /></v-col><v-col cols="12" sm="6" md="4"><v-text-field v-model.number="options.stock_cs_m" type="number" min="0.1" max="100" step="0.1" label="碳钢分料长度（米）" :disabled="disabled" /></v-col><v-col cols="12" sm="6" md="4"><v-text-field v-model.number="options.stock_ss_m" type="number" min="0.1" max="100" step="0.1" label="不锈钢分料长度（米）" :disabled="disabled" /></v-col></v-row>
        <v-expansion-panels variant="accordion" class="mb-5"><v-expansion-panel title="计算策略与可选外部表参数"><v-expansion-panel-text><v-row><v-col v-for="(field, key) in fields" :key="key" cols="12" md="6"><v-switch v-if="field.type === 'boolean'" v-model="options.policy[key]" :label="labels[key]" :disabled="disabled" color="primary" hide-details /><v-text-field v-else v-model.number="options.policy[key]" type="number" :min="field.min" :max="field.max" step="any" :label="labels[key]" :disabled="disabled" /></v-col><v-col cols="12"><v-text-field v-model="externalSheet" label="外部表工作表名称" placeholder="留空读取首个工作表" :disabled="disabled" clearable /><p class="text-medium-emphasis">外部表只补充计算后的业务资料；不参与预制划分或寸径分母计算。</p></v-col></v-row></v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
      </template>
      <template #summary="{ summary }"><p v-if="summary.source_project_name" class="result-source">资料来源：{{ summary.source_project_name }}</p><div class="result-metrics"><div class="primary-metric"><span>寸径加权预制率</span><strong>{{ rate(summary.rate) }}</strong></div><div><span>焊口数量</span><strong>{{ summary.rows }}</strong></div><div><span>预制寸径 / 总寸径</span><strong>{{ summary.prefab_inches }} <small>/ {{ summary.total_inches }}</small></strong></div></div><v-alert class="mt-4" :type="summary.implemented_constraints_passed && summary.source_weld_coverage_complete ? 'info' : 'warning'">{{ summary.implemented_constraints_passed && summary.source_weld_coverage_complete ? '已通过已实现约束检查，结果待人工复核。' : '存在约束或来源覆盖核查事项，请查看核查资料。' }}</v-alert></template>
    </FileJobWorkspace>
  </v-container>
</template>

<style scoped>
.prefab-page{max-width:1440px;margin:auto}.prefab-page :deep(.v-card--variant-outlined){border-color:rgba(var(--v-border-color),.12);border-radius:14px;background:var(--panel,#fff);box-shadow:0 3px 14px rgba(30,50,80,.025)}.prefab-page :deep(.v-card-title){font-size:18px;font-weight:600;line-height:1.6;white-space:normal}.prefab-heading{display:grid;gap:16px}.heading-main{display:flex;align-items:center;gap:14px}.heading-main h1{font-size:26px;line-height:1.4;letter-spacing:.5px}.heading-main p{color:var(--muted);font-size:14px;line-height:1.7;margin:4px 0 0}.heading-main>.v-btn{margin-left:auto}.prefab-icon{display:grid;place-items:center;width:54px;height:54px;border-radius:16px;background:rgba(var(--v-theme-primary),.1);color:rgb(var(--v-theme-primary));flex-shrink:0}.workspace-context{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.workspace-context>.step-hint{color:var(--muted);font-size:12px;display:flex;align-items:center;gap:6px}.input-mode{align-self:start;width:fit-content}.parameter-heading{display:flex;align-items:center;gap:8px;margin:24px 0 16px}.parameter-heading h2{font-size:15px;font-weight:600}.parameter-heading>span{font-size:12px;color:var(--muted);margin-left:auto}.result-source{font-size:13px;color:var(--muted);margin:20px 0 12px}.result-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:1px solid rgba(var(--v-border-color),var(--v-border-opacity));border-radius:12px;overflow:hidden}.result-metrics>div{padding:20px;display:grid;gap:8px}.result-metrics>div+div{border-left:1px solid rgba(var(--v-border-color),var(--v-border-opacity))}.result-metrics span{font-size:12px;color:var(--muted)}.result-metrics strong{font-size:25px;font-weight:600;overflow-wrap:anywhere}.result-metrics small{font-size:16px;font-weight:400}.primary-metric{background:rgba(var(--v-theme-primary),.05);color:rgb(var(--v-theme-primary))}@media(max-width:600px){.heading-main{flex-wrap:wrap}.heading-main>.v-btn{margin-left:0}.heading-main h1{font-size:23px}.workspace-context>.step-hint{display:none}.parameter-heading{flex-wrap:wrap}.parameter-heading>span{width:100%;margin-left:0}.result-metrics{grid-template-columns:1fr}.result-metrics>div{padding:16px}.result-metrics>div+div{border-left:0;border-top:1px solid rgba(var(--v-border-color),var(--v-border-opacity))}.input-mode :deep(.v-btn){padding:0 12px;font-size:13px}}
</style>
