<script setup>
import DateInput from '../../platform/forms/DateInput.vue'
import {translateUi} from '../../i18n'
import { computed, onMounted, ref } from 'vue'
import { requestJson } from './business/api/http'
const props = defineProps({ projectId: [String, Number] })
const model = defineModel({ type: Object, default: () => ({}) })
const catalog = ref(null), error = ref('')
const query = computed(() => model.value.query || {})
const items = values => Object.entries(values || {}).map(([value, item]) => ({ value, title: translateUi(item.title || item) }))
const source = computed(() => query.value.source || 'welds')
const metrics = computed(() => items(catalog.value?.metrics).filter(({ value }) => source.value === 'initialization' ? ['weld_count', 'diameter_total'].includes(value) : source.value === 'actuals' ? ['weld_count', 'completed_count', 'diameter_total', 'completed_diameter'].includes(value) : source.value === 'plans' || !['due_count', 'overdue_count', 'plan_achievement_rate', 'capacity_load_rate'].includes(value)))
const groups = computed(() => items(catalog.value?.groups).filter(({ value }) => source.value === 'plans' ? ['none', 'weld_date'].includes(value) : source.value === 'actuals' ? value !== 'weld_date' : !['weld_date', 'completed_date'].includes(value)))
const dated = computed(() => ['plans', 'actuals'].includes(source.value))
const chartNames = { metric: '指标卡', bar: '柱状图', horizontal_bar: '横向条形图', line: '折线图', area: '面积图', pie: '饼图', donut: '环形图', table: '数据表' }
const charts = computed(() => (catalog.value?.types || []).filter(value => !['pie', 'donut'].includes(value) || catalog.value?.metrics[query.value.metric]?.unit !== '%').map(value => ({ value, title: translateUi(chartNames[value]) })))
function patch(value) { model.value = { ...model.value, ...value } }
function setQuery(value) { patch({ query: { ...query.value, ...value } }) }
function setFilter(key, value) { const filters = { ...query.value.filters }; if (value) filters[key] = value; else delete filters[key]; setQuery({ filters }) }
function setSource(value) { patch({ query: { source: value, metric: 'weld_count', groupBy: 'none', filters: {}, pageSize: 20 }, comparePrevious: false, chart: 'metric' }) }
function setRange(value) { const next = { ...query.value, filters: { ...query.value.filters } }; delete next.dateRange; if (value) { next.dateRange = value; delete next.filters.date_from; delete next.filters.date_to } patch({ query: next, comparePrevious: false }) }
function setMetric(value) { setQuery({ metric: value }); if (catalog.value?.metrics[value]?.unit === '%' && ['pie', 'donut'].includes(model.value.chart)) patch({ chart: 'metric' }) }
onMounted(async () => { try { catalog.value = await requestJson(`/dashboard/catalog/?project_id=${props.projectId}`) } catch (cause) { error.value = cause.message } })
</script>
<template>
  <v-alert v-if="error" type="warning" variant="tonal">{{$label(error)}}</v-alert>
  <div v-if="catalog" class="analytics-editor">
    <v-select :model-value="source" :items="items(catalog.sources)" :label="$label(&quot;数据来源&quot;)" @update:model-value="setSource"/>
    <v-select :model-value="query.metric" :items="metrics" :label="$label(&quot;施工指标&quot;)" @update:model-value="setMetric"/>
    <v-select :model-value="query.groupBy" :items="groups" :label="$label(&quot;分组维度&quot;)" @update:model-value="setQuery({ groupBy: $event })"/>
    <v-select :model-value="model.chart || 'metric'" :items="charts" :label="$label(&quot;显示方式&quot;)" @update:model-value="patch({ chart: $event })"/>
    <template v-if="source !== 'plans'"><v-text-field v-for="(label, key) in { unit: '单元', pipeline: '管线', material: '材质' }" :key="key" :label="label" :model-value="query.filters?.[key] || ''" clearable @update:model-value="setFilter(key, $event)"/></template>
    <template v-if="dated">
      <v-select :model-value="query.dateRange" :items="items(catalog.dateRanges)" :label="$label(&quot;滚动日期范围&quot;)" clearable @update:model-value="setRange"/>
      <div v-if="!query.dateRange" class="date-fields"><DateInput v-for="(label, key) in { date_from: '开始日期', date_to: '结束日期' }" :key="key" :label="label" :model-value="query.filters?.[key] || ''" @update:model-value="setFilter(key, $event)"/></div>
      <v-switch :model-value="!!model.comparePrevious" :disabled="!query.dateRange && !(query.filters?.date_from && query.filters?.date_to)" :label="$label(&quot;与前一个等长时段对比&quot;)" color="primary" @update:model-value="patch({ comparePrevious: !!$event })"/>
    </template>
    <v-select :model-value="query.sortBy || 'label'" :items="items(catalog.sorts)" :label="$label(&quot;分组排序&quot;)" @update:model-value="setQuery({ sortBy: $event })"/>
    <v-select :model-value="query.pageSize || 20" :items="[5, 10, 20, 50]" :label="$label(&quot;每页分组数&quot;)" @update:model-value="setQuery({ pageSize: $event })"/>
    <v-switch :model-value="!!model.target" :label="$label(&quot;显示目标提示&quot;)" color="primary" @update:model-value="patch({ target: $event ? { direction: 'at_least', value: 0 } : null })"/>
    <template v-if="model.target"><v-select :model-value="model.target.direction" :items="[{ title: $label('至少达到'), value: 'at_least' }, { title: $label('不超过'), value: 'at_most' }]" :label="$label(&quot;目标方向&quot;)" @update:model-value="patch({ target: { ...model.target, direction: $event } })"/><v-text-field :model-value="model.target.value" :label="$label(&quot;目标值&quot;)" type="number" min="0" @update:model-value="patch({ target: { ...model.target, value: $event } })"/></template>
  </div>
</template>
<style scoped>.analytics-editor{display:grid;gap:4px}.date-fields{display:grid;grid-template-columns:1fr 1fr;gap:12px}</style>
