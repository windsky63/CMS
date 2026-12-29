<script setup>
import {ref,watch,onMounted,onBeforeUnmount} from 'vue'
import * as echarts from 'echarts'
import {chartOptions} from './chartOptions'
const props=defineProps({kind:String,rows:Array,dimensions:Array,metrics:Array,format:Object,display:Object})
const emit=defineEmits(['drill'])
const element=ref(null);let chart,observer
function draw(){chart?.setOption(chartOptions(props.kind,props.rows,props.dimensions,props.metrics,props.format,props.display),true)}
onMounted(()=>{chart=echarts.init(element.value);observer=new ResizeObserver(()=>chart?.resize());observer.observe(element.value);chart.on('click',event=>{const row=props.rows?.[event.dataIndex];if(row)emit('drill',row)});draw()});watch(()=>[props.kind,props.rows,props.dimensions,props.metrics,props.format,props.display],draw,{deep:true});onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose();chart=null})
</script>
<template><div ref="element" class="metric-chart" role="img" :aria-label="$label(&quot;业务指标图表&quot;)"/></template>
<style scoped>.metric-chart{min-height:260px;flex:1;width:100%}</style>
