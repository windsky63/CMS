<script setup>
import {downloadUrl} from '../../platform/files/api'
import {decimalTotal} from '../../platform/forms/pasteRows'
import {computed,ref,watch} from 'vue'
import {metricFormatter} from './chartOptions'
import MetricChart from './MetricChart.vue'
const props=defineProps({item:Object,result:Object,panels:Array,tables:Array,projectId:[String,Number],busy:Boolean,pending:Boolean,refreshKey:Number})
const emit=defineEmits(['drill','page'])
const panel=computed(()=>props.panels.find(panel=>panel.id===props.item.extension))
const dimensions=computed(()=>[...(props.item.query?.related_group?[props.item.query.related_group.name]:[]),...(props.item.query?.group_by||[])])
const format=computed(()=>metricFormatter(props.item.format))
const rows=computed(()=>props.result?.groups||[])
const month=ref('')
const calendar=computed(()=>new Map(rows.value.filter(r=>r[dimensions.value[0]]).map(r=>[String(r[dimensions.value[0]]).slice(0,10),r])))
watch(calendar,map=>{month.value=map.keys().next().value?.slice(0,7)||''},{immediate:true})
const days=computed(()=>{
 const [year,num]=month.value.split('-').map(Number)
 return month.value?Array.from({length:new Date(year,num,0).getDate()},(_,i)=>month.value+'-'+String(i+1).padStart(2,'0')):[]
})
function sum(data,metric){
 const value=decimalTotal(Array.from(data,values=>({values})),metric.name)
 return value==='—'?value:format.value(value)
}
const pivot=computed(()=>{
 const [x,y]=dimensions.value,columns=new Set(),groups=new Map()
 for(const row of rows.value){
  columns.add(row[y])
  if(!groups.has(row[x]))groups.set(row[x],new Map())
  groups.get(row[x]).set(row[y],row)
 }
 return {columns:[...columns],groups:[...groups]}
})
const metrics=computed(()=>(props.item.query?.metrics||[]).filter(m=>!m.hidden))
const keys=computed(()=>[...dimensions.value,...metrics.value.map(metric=>metric.name),...(props.result?.metrics?.some(m=>m.op==='yoy')?['同比']:[])])
function display(row,key){
 if(key==='同比'&&props.item.display?.yoy)return row[key]==null?'—':(Number(row[key])*100).toFixed(2)+'%'
 return props.item.format&&!dimensions.value.includes(key)?format.value(row[key]):row[key]??'—'
}
const label=key=>key===props.item.query?.related_group?.name?'关联维度':key==='value'?'指标值':props.tables.find(table=>table.id===props.item.table_id)?.fields.find(field=>field.key===key)?.label||props.result?.table?.fields?.find(field=>field.key===key)?.label||key
</script>
<template>
  <v-btn v-if="item.kind==='text'&&item.style==='button'" :to="['/notifications','/workflows'].includes(item.content)?item.content:'/apps/'+projectId+'?form='+Number(item.content)" color="primary">{{item.title}}</v-btn>
  <img v-else-if="item.kind==='text'&&item.style==='image'&&/^[0-9]+$/.test(item.content)" :src="downloadUrl(item.content)" :alt="item.title" style="width:100%;height:100%;min-height:0;object-fit:contain"/>
  <div v-else-if="item.kind==='text'"  class="board-text" :class="`text-${item.style||'body'}`">{{item.content}}</div>
  <template v-else-if="item.kind==='extension'">
    <component v-if="panel" :is="panel.component" :key="refreshKey" :project-id="projectId" :panel="panel.panel" :title="item.title" :options="item.options||{}"/>
    <v-alert v-else type="info" variant="tonal">{{ $label('业务组件暂不可用或没有访问权限') }}</v-alert>
  </template>
  <div v-else-if="pending||!item.table_id" class="widget-placeholder"><v-icon size="40" icon="mdi-chart-box-outline"/><strong>{{ $label(item.table_id?'保存看板后刷新统计数据':'待配置组件') }}</strong><span>{{ $label('在右侧设置数据来源、指标和分组') }}</span></div>
  <template v-else-if="item.chart==='details'&&result">
    <v-table density="compact" fixed-header><thead><tr><th>#</th><th v-for="key in item.columns_data" :key="key">{{label(key)}}</th></tr></thead>
    <tbody><tr v-for="(row,index) in result.rows" :key="row.id"><td>{{(result.page-1)*result.page_size+index+1}}</td><td v-for="key in item.columns_data" :key="key">{{row.memberNames?.[key]??row.values[key]??'—'}}</td></tr></tbody></v-table>
    <span>{{ $label('共 {p0} 条',{p0:result.total}) }}</span>
    <v-pagination v-if="result.totalPages>1" :model-value="result.page" :length="result.totalPages" :disabled="busy" @update:model-value="emit('page',$event)"/>
  </template>
  <div v-else-if="!rows.length"  class="widget-placeholder">{{ $label('暂无数据') }}</div>
  <template v-else-if="item.chart==='metric'">
    <div class="metric-values"><div v-for="metric in metrics" :key="metric.name"><span>{{$label(label(metric.name))}}</span><strong>{{rows.length===1?format(rows[0][metric.name]):'—'}}</strong></div></div>
    <v-alert v-if="rows.length>1" type="info" variant="tonal">{{ $label('指标卡请清除分组，或切换为图表展示。') }}</v-alert>
    <v-btn v-else variant="text" size="small" :disabled="busy" @click="emit('drill',rows[0])">{{ $label('查看记录') }}</v-btn>
  </template>
  <template v-else-if="item.chart==='calendar'">
   <v-text-field type="month" v-model="month" :label="$label('月份')" hide-details/>
   <div class="calendar">
    <b v-for="day in ['日','一','二','三','四','五','六']" :key="day">{{day}}</b>
    <button v-for="(day,i) in days" :key="day" :style="{gridColumnStart:i?undefined:new Date(day).getUTCDay()+1}" :disabled="!calendar.has(day)" @click="emit('drill',calendar.get(day))">
     {{i+1}}<template v-if="calendar.has(day)"><div v-for="m in metrics" :key="m.name">{{m.name}} {{format(calendar.get(day)[m.name])}}</div></template>
    </button>
   </div>
   <small v-if="calendar.size<rows.length">{{ $label('空日期不在日历中显示') }}</small>
  </template>
  <template v-else-if="item.chart==='pivot'">
   <v-table v-for="metric in metrics" :key="metric.name" density="compact">
    <thead><tr><th>{{metric.name}} · {{label(dimensions[0])}} / {{label(dimensions[1])}}</th><th v-for="col in pivot.columns" :key="String(col)">{{col??'—'}}</th><th v-if="['sum','count'].includes(metric.op)">{{ $label('合计') }}</th></tr></thead>
    <tbody><tr v-for="[name,cells] in pivot.groups" :key="String(name)"><th>{{name??'—'}}</th><td v-for="col in pivot.columns" :key="String(col)">
     <button v-if="cells.has(col)" type="button" class="text-primary" @click="emit('drill',cells.get(col))">{{format(cells.get(col)[metric.name])}}</button><span v-else>—</span>
    </td><th v-if="['sum','count'].includes(metric.op)">{{sum(cells.values(),metric)}}</th></tr></tbody>
    <tfoot v-if="['sum','count'].includes(metric.op)"><tr><th>{{$label('合计')}}</th><th v-for="col in pivot.columns" :key="String(col)">{{sum(rows.filter(r=>r[dimensions[1]]===col),metric)}}</th><th>{{sum(rows,metric)}}</th></tr></tfoot>
   </v-table>
  </template>
  <MetricChart v-else-if="item.chart!=='table'" :kind="item.chart" :rows="rows" :dimensions="dimensions" :metrics="metrics" :format="item.format" :display="item.display" @drill="row=>emit('drill',row)"/>
  <v-table v-else density="compact"><thead><tr><th v-for="key in keys" :key="key">{{$label(label(key))}}</th><th>{{ $label('明细') }}</th></tr></thead><tbody><tr v-for="(row,index) in rows" :key="index"><td v-for="key in keys" :key="key">{{display(row,key)}}</td><td><v-btn size="small" variant="text" :disabled="busy||result.otherIndex===index" @click="emit('drill',row)">{{ $label(item.link?'联动筛选':'查看记录') }}</v-btn></td></tr></tbody></v-table>
</template>
<style scoped>
.calendar{display:grid;grid-template-columns:repeat(7,minmax(72px,1fr));overflow:auto;gap:3px;text-align:center}.calendar button{background:var(--panel-soft);min-height:48px;overflow-wrap:anywhere}.calendar button:not(:disabled){color:rgb(var(--v-theme-primary))}

.board-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85}.text-title{font-size:28px;font-weight:650}.text-subtitle{font-size:20px;font-weight:600}.text-body{font-size:15px}.text-note{font-size:12px;color:var(--muted)}.widget-placeholder{min-height:130px;flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;color:var(--muted);font-size:13px}.widget-placeholder strong{font-weight:500}.metric-values{display:flex;flex-wrap:wrap;gap:24px;padding:12px 0;flex:1;align-items:center}.metric-values>div{display:flex;flex-direction:column;gap:8px}.metric-values span{font-size:12px;color:var(--muted)}.metric-values strong{font-size:40px;font-variant-numeric:tabular-nums}
</style>
