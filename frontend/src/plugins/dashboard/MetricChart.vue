<script setup>
import {ref,watch,onMounted,onBeforeUnmount} from 'vue'
import * as echarts from 'echarts'
const props=defineProps({kind:String,rows:Array,dimensions:Array,metrics:Array})
const element=ref(null);let chart,observer
function draw(){if(!chart)return;const labels=(props.rows||[]).map(row=>props.dimensions.length?props.dimensions.map(key=>row[key]??'空值').join(' / '):'全部');const data=(props.rows||[]).map(row=>Number(row[props.metrics[0]?.name]||0));chart.setOption({color:['#699df4','#58c6b0','#f5bf68','#a293e2','#ec8f9d'],tooltip:{trigger:props.kind==='pie'?'item':'axis'},...(props.kind==='pie'?{}:{grid:{left:45,right:20,top:20,bottom:40},xAxis:{type:'category',data:labels},yAxis:{type:'value'}}),series:[props.kind==='pie'?{type:'pie',radius:['35%','68%'],data:data.map((value,index)=>({name:labels[index],value}))}:{type:props.kind==='line'?'line':'bar',smooth:true,barMaxWidth:40,data}]},true)}
onMounted(()=>{chart=echarts.init(element.value);observer=new ResizeObserver(()=>chart.resize());observer.observe(element.value);draw()});watch(()=>[props.kind,props.rows,props.dimensions,props.metrics],draw,{deep:true});onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose()})
</script>
<template><div ref="element" style="height:260px;width:100%" role="img" aria-label="业务指标图表"/></template>
