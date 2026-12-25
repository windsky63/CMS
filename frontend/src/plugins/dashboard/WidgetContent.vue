<script setup>
import {computed} from 'vue'
import MetricChart from './MetricChart.vue'
const props=defineProps({item:Object,result:Object,panels:Array,tables:Array,projectId:[String,Number],busy:Boolean,pending:Boolean,refreshKey:Number})
const emit=defineEmits(['drill'])
const panel=computed(()=>props.panels.find(panel=>panel.id===props.item.extension))
const dimensions=computed(()=>[...(props.item.query?.related_group?[props.item.query.related_group.name]:[]),...(props.item.query?.group_by||[])])
const rows=computed(()=>props.result?.groups||[])
const keys=computed(()=>[...dimensions.value,...(props.item.query?.metrics||[]).map(metric=>metric.name)])
const label=key=>key===props.item.query?.related_group?.name?'关联维度':key==='value'?'指标值':props.tables.find(table=>table.id===props.item.table_id)?.fields.find(field=>field.key===key)?.label||props.result?.table?.fields?.find(field=>field.key===key)?.label||key
</script>
<template>
  <div v-if="item.kind==='text'" class="board-text" :class="`text-${item.style||'body'}`">{{item.content}}</div>
  <template v-else-if="item.kind==='extension'">
    <component v-if="panel" :is="panel.component" :key="refreshKey" :project-id="projectId" :panel="panel.panel" :title="item.title" :options="item.options||{}"/>
    <v-alert v-else type="info" variant="tonal">{{ $label('业务组件暂不可用或没有访问权限') }}</v-alert>
  </template>
  <div v-else-if="pending||!item.table_id" class="widget-placeholder"><v-icon size="40" icon="mdi-chart-box-outline"/><strong>{{ $label(item.table_id?'保存看板后刷新统计数据':'待配置组件') }}</strong><span>{{ $label('在右侧设置数据来源、指标和分组') }}</span></div>
  <div v-else-if="!rows.length" class="widget-placeholder">{{ $label('暂无数据') }}</div>
  <template v-else-if="item.chart==='metric'">
    <div class="metric-values"><div v-for="metric in item.query.metrics" :key="metric.name"><span>{{$label(label(metric.name))}}</span><strong>{{rows.length===1?rows[0][metric.name]??'—':'—'}}</strong></div></div>
    <v-alert v-if="rows.length>1" type="info" variant="tonal">{{ $label('指标卡请清除分组，或切换为图表展示。') }}</v-alert>
    <v-btn v-else variant="text" size="small" :disabled="busy" @click="emit('drill',rows[0])">{{ $label('查看记录') }}</v-btn>
  </template>
  <MetricChart v-else-if="item.chart!=='table'" :kind="item.chart" :rows="rows" :dimensions="dimensions" :metrics="item.query.metrics" @drill="row=>emit('drill',row)"/>
  <v-table v-else density="compact"><thead><tr><th v-for="key in keys" :key="key">{{$label(label(key))}}</th><th>{{ $label('明细') }}</th></tr></thead><tbody><tr v-for="(row,index) in rows" :key="index"><td v-for="key in keys" :key="key">{{row[key]??$label('空值')}}</td><td><v-btn size="small" variant="text" :disabled="busy" @click="emit('drill',row)">{{ $label('查看记录') }}</v-btn></td></tr></tbody></v-table>
</template>
<style scoped>
.board-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85}.text-title{font-size:28px;font-weight:650}.text-subtitle{font-size:20px;font-weight:600}.text-body{font-size:15px}.text-note{font-size:12px;color:var(--muted)}.widget-placeholder{min-height:130px;flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;color:var(--muted);font-size:13px}.widget-placeholder strong{font-weight:500}.metric-values{display:flex;flex-wrap:wrap;gap:24px;padding:12px 0;flex:1;align-items:center}.metric-values>div{display:flex;flex-direction:column;gap:8px}.metric-values span{font-size:12px;color:var(--muted)}.metric-values strong{font-size:40px;font-variant-numeric:tabular-nums}
</style>
