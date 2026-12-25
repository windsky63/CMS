<script setup>
import {language} from '../../i18n'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { requestJson } from './business/api/http'
const props = defineProps({ projectId: [String, Number], options: Object, title: String })
const result = ref(null), error = ref(''), busy = ref(false), page = ref(1), element = ref(null)
const detail = ref(null), detailPage = ref(1), detailResult = ref(null), detailError = ref(''), detailBusy = ref(false)
let generation = 0, detailGeneration = 0, chart, observer
const kind = computed(() => props.options?.chart || 'metric')
const format = value => value == null ? '—' : Number(value).toLocaleString(language.value, { maximumFractionDigits: 2 })
const url = () => `/dashboard/analytics/?project_id=${props.projectId}&options=${encodeURIComponent(JSON.stringify(props.options || {}))}`
async function load() { const current = ++generation; busy.value = true; error.value = ''; try { const data = await requestJson(`${url()}&page=${page.value}`); if (current === generation) result.value = data } catch (cause) { if (current === generation) { error.value = cause.message; result.value = null } } finally { if (current === generation) { busy.value = false; await nextTick(); draw() } } }
async function loadDetails() { const current = ++detailGeneration; detailBusy.value = true; detailError.value = ''; const options = kind.value === 'metric' ? { ...props.options, query: { ...props.options.query, groupBy: 'none' } } : props.options; const path = `/dashboard/analytics/?project_id=${props.projectId}&options=${encodeURIComponent(JSON.stringify(options))}`; try { const data = await requestJson(`${path}&page=${detailPage.value}&details=${encodeURIComponent(detail.value)}`); if (current === detailGeneration) detailResult.value = data } catch (cause) { if (current === detailGeneration) detailError.value = cause.message } finally { if (current === detailGeneration) detailBusy.value = false } }
function openDetails(label) { detail.value = label; detailPage.value = 1; detailResult.value = null; loadDetails() }
function dispose() { observer?.disconnect(); chart?.dispose(); chart = null }
function draw() {
  dispose(); if (!element.value || !result.value) return
  chart = echarts.init(element.value); observer = new ResizeObserver(() => chart?.resize()); observer.observe(element.value)
  const rows = result.value.groups, labels = rows.map(row => row.label), values = rows.map(row => row.value)
  const pie = ['pie', 'donut'].includes(kind.value), horizontal = kind.value === 'horizontal_bar'
  chart.setOption({ color: ['#699df4', '#58c6b0', '#f5bf68', '#a293e2', '#ec8f9d'], tooltip: { trigger: pie ? 'item' : 'axis' },
    ...(pie ? {} : { grid: { left: horizontal ? 100 : 55, right: 20, top: 20, bottom: 55 }, xAxis: { type: horizontal ? 'value' : 'category', ...(horizontal ? {} : { data: labels }) }, yAxis: { type: horizontal ? 'category' : 'value', ...(horizontal ? { data: labels } : {}) } }),
    series: [pie ? { type: 'pie', radius: kind.value === 'donut' ? ['40%', '70%'] : '70%', data: rows.filter(row => row.value != null).map(row => ({ name: row.label, value: row.value })) } : { type: ['line', 'area'].includes(kind.value) ? 'line' : 'bar', smooth: true, barMaxWidth: 40, ...(kind.value === 'area' ? { areaStyle: { opacity: 0.15 } } : {}), data: values }] })
  chart.on('click', event => openDetails(event.name))
}
watch(() => [props.projectId, props.options], () => { page.value = 1; detail.value = null; detailGeneration++; load() }, { deep: true, immediate: true })
watch(page, load)
onBeforeUnmount(() => { generation++; detailGeneration++; dispose() })
</script>
<template>
  <section class="analytics-panel">
    <div class="analytics-toolbar"><span class="text-caption text-medium-emphasis">{{ $label(result?.metricName) || $label('施工指标分析') }}</span><v-spacer/><v-btn icon="mdi-refresh" size="small" variant="text" :loading="busy" v-tooltip:bottom="$label('刷新')" :aria-label="$label(&quot;刷新施工分析&quot;)" @click="load"/></div>
    <v-alert v-if="error" type="warning" variant="tonal">{{$label(error)}}</v-alert>
    <template v-if="result">
      <div class="analytics-value">{{ format(result.value) }}<small>{{ result.unit }}</small></div>
      <p v-if="result.comparison" class="text-caption">{{ $label("前期") }} {{ format(result.comparison.previous) }} {{ $label("· 变化") }} {{ format(result.comparison.delta) }}{{ result.unit === '%' ? $label(' 个百分点') : result.unit }}</p>
      <v-chip v-if="result.target" size="small" variant="tonal" :color="result.target.met == null ? undefined : result.target.met ? 'success' : 'warning'">{{ $label("目标") }}{{ result.target.direction === 'at_least' ? $label('至少') : $label('不超过') }} {{ format(result.target.value) }}{{ result.unit }} · {{ result.target.met == null ? $label('暂无数据') : result.target.met ? $label('已达标') : $label('未达标') }}</v-chip>
      <v-alert v-for="warning in result.warnings" :key="warning" type="info" variant="tonal" density="compact" class="my-2">{{ warning }}</v-alert>
      <v-table v-if="kind === 'table'" density="compact"><thead><tr><th>{{ $label("分组") }}</th><th>{{ $label(result.metricName) }}</th><th>{{ $label("焊口数") }}</th><th/></tr></thead><tbody><tr v-for="row in result.groups" :key="row.label"><td>{{ row.label }}</td><td>{{ format(row.value) }}{{ result.unit }}</td><td>{{ row.count }}</td><td><v-btn variant="text" size="small" @click="openDetails(row.label)">{{ $label("明细") }}</v-btn></td></tr></tbody></v-table>
      <div v-else-if="kind !== 'metric'" ref="element" class="analytics-chart" role="img" :aria-label="$label(&quot;{p0}图表&quot;,{p0:($label(result.metricName))})"/>
      <v-btn v-else variant="text" size="small" @click="openDetails('全部')">{{ $label("查看明细") }}</v-btn>
      <v-pagination v-if="kind !== 'metric' && result.totalGroups > result.pageSize" v-model="page" :length="Math.ceil(result.totalGroups / result.pageSize)" :total-visible="4" density="compact"/>
      <p v-if="!result.count" class="text-caption text-medium-emphasis">{{ $label("当前范围没有可统计的焊口。") }}</p>
    </template>
    <v-dialog :model-value="detail !== null" max-width="1000" @update:model-value="if (!$event) { detail = null; detailGeneration++ }"><v-card><v-card-title class="d-flex align-center">{{ $label("焊口明细 ·") }} {{ detail }}<v-spacer/><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭明细&quot;)" @click="detail = null; detailGeneration++"/></v-card-title><v-card-text><v-progress-linear v-if="detailBusy" indeterminate/><v-alert v-if="detailError" type="warning" variant="tonal">{{ detailError }}</v-alert><v-table v-if="detailResult" density="compact"><thead><tr><th>{{ $label("库序号") }}</th><th>{{ $label("单元") }}</th><th>{{ $label("管线") }}</th><th>{{ $label("材质") }}</th><th>{{ $label("寸径") }}</th><th>{{ $label("计划日期") }}</th><th>{{ $label("实际日期") }}</th></tr></thead><tbody><tr v-for="row in detailResult.details" :key="row.library_seq"><td>{{ row.library_seq }}</td><td>{{ row.unit }}</td><td>{{ row.pipeline }}</td><td>{{ row.material }}</td><td>{{ row.diameter }}</td><td>{{ row.weld_date || '—' }}</td><td>{{ row.completed_date || '—' }}</td></tr></tbody></v-table><v-pagination v-if="detailResult?.detailTotal > 50" v-model="detailPage" :length="Math.ceil(detailResult.detailTotal / 50)" :total-visible="5" @update:model-value="loadDetails"/></v-card-text></v-card></v-dialog>
  </section>
</template>
<style scoped>.analytics-toolbar{display:flex;align-items:center}.analytics-value{font-size:2rem;font-weight:600;font-variant-numeric:tabular-nums}.analytics-value small{font-size:.85rem;font-weight:400;margin-left:8px;color:rgb(var(--v-theme-on-surface-variant))}.analytics-chart{height:280px;width:100%}</style>
