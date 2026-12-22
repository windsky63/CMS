<script setup>
import {ref,watch,onBeforeUnmount,nextTick} from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import MetricBoard from './MetricBoard.vue'
import * as echarts from 'echarts'
import {requestJson} from '../../api/http'
import {selectedProjectId} from '../../services/projectState'
const data=ref(null),error=ref(''),element=ref(null);let chart,sequence=0
async function load(){const current=++sequence;error.value='';data.value=null;if(!selectedProjectId.value)return;try{const value=await requestJson(`/projects/${selectedProjectId.value}/data-dashboard/`);if(current!==sequence)return;data.value=value;await nextTick();chart?.dispose();if(!element.value)return;chart=echarts.init(element.value);chart.setOption({tooltip:{},xAxis:{type:'category',data:value.tables.map(t=>t.name)},yAxis:{type:'value',minInterval:1},series:[{type:'bar',data:value.tables.map(t=>t.count)}]})}catch(e){if(current===sequence)error.value=e.message}}
function resize(){chart?.resize()}
window.addEventListener('resize',resize);window.addEventListener('pipecloud:business-change',load)
watch(selectedProjectId,load,{immediate:true});onBeforeUnmount(()=>{sequence++;chart?.dispose();window.removeEventListener('resize',resize);window.removeEventListener('pipecloud:business-change',load)})
</script>
<template>
  <div>
    <PageHeader title="数据看板" description="查看当前应用的业务表和记录统计。">
      <template #actions><v-btn color="secondary" variant="tonal" prepend-icon="mdi-refresh" @click="load">刷新</v-btn></template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{ error }}</v-alert>
    <v-alert v-if="!selectedProjectId" type="info" variant="tonal">请创建或选择应用。</v-alert>
    <template v-if="data">
      <MetricBoard />
      <div class="dashboard-summary">
        <v-card class="module-panel" elevation="0"><span>当前应用</span><strong>{{ data.space }}</strong></v-card>
        <v-card class="module-panel" elevation="0"><span>业务表</span><strong>{{ data.tables.length }} <small>张</small></strong></v-card>
        <v-card class="module-panel" elevation="0"><span>数据记录</span><strong>{{ data.tables.reduce((s,t)=>s+t.count,0) }} <small>条</small></strong></v-card>
      </div>
      <v-card class="module-panel" elevation="0">
        <div class="section-head"><h2>业务表数据分布</h2></div>
        <div v-if="data.tables.length" ref="element" class="dashboard-chart" />
        <p v-else class="empty-hint">暂无业务表，请前往数据库创建业务表。</p>
      </v-card>
      <v-card class="module-panel" elevation="0">
        <div class="section-head"><h2>业务表概览</h2><v-btn to="/tables" color="primary" variant="tonal" prepend-icon="mdi-table-cog">管理业务表</v-btn></div>
        <v-table density="compact"><thead><tr><th>业务表</th><th>字段数</th><th>记录数</th></tr></thead><tbody><tr v-for="t in data.tables" :key="t.id"><td>{{t.name}}</td><td>{{t.fields}}</td><td>{{t.count}}</td></tr><tr v-if="!data.tables.length"><td colspan="3" class="empty-hint">暂无业务表</td></tr></tbody></v-table>
      </v-card>
    </template>
  </div>
</template>
<style scoped>
.dashboard-summary { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 16px; }
.dashboard-summary .module-panel { display: grid; gap: 12px; }
.dashboard-summary span,.empty-hint { color: var(--muted); font-size: 13px; }
.dashboard-summary strong { font-size: 26px; color: var(--strong); overflow-wrap: anywhere; }
.dashboard-summary small { font-size: 13px; font-weight: 400; }
.dashboard-chart { height: 360px; }
.empty-hint { padding: 24px 0; text-align: center; }
@media(max-width:600px) { .dashboard-summary { grid-template-columns: minmax(0,1fr); gap: 0; } }
</style>


