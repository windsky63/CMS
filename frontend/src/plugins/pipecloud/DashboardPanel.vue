<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import Initialization from './business/components/InitializationDashboardPanel.vue'
import Welding from './business/components/WeldingDashboardPanel.vue'
import Schedule from './business/components/ScheduleDashboardPanel.vue'
import Arrival from './business/components/ArrivalDashboardPanel.vue'
import {fetchInitializationStats,fetchWeldingDashboard,fetchAntiCorrosionDashboard,fetchCuttingDashboard,fetchArrivalDashboard} from './business/api/workflow'
const props=defineProps({projectId:{type:[Number,String],required:true},panel:String,title:String})
const sources={initialization:{component:Initialization,load:fetchInitializationStats},welding:{component:Welding,load:fetchWeldingDashboard},'anti-corrosion':{component:Schedule,load:fetchAntiCorrosionDashboard},cutting:{component:Schedule,load:fetchCuttingDashboard},arrival:{component:Arrival,load:fetchArrivalDashboard}}
const source=computed(()=>sources[props.panel]),dashboard=ref({}),loading=ref(false),error=ref(''),collapsed=ref(false)
let controller
async function load(){controller?.abort();const current=new AbortController();controller=current;loading.value=true;error.value='';try{const data=await source.value.load(new URLSearchParams({project_id:props.projectId}),{signal:current.signal});if(!current.signal.aborted)dashboard.value=data}catch(cause){if(!current.signal.aborted)error.value=cause.message}finally{if(!current.signal.aborted)loading.value=false}}
watch(()=>[props.projectId,props.panel],load,{immediate:true})
onBeforeUnmount(()=>controller?.abort())
</script>
<template><div class="pipecloud-board-panel"><component :is="source.component" :dashboard="dashboard" :title="title" :mode="panel" :loading="loading" :error="error" :collapsed="collapsed" show-refresh collapsible @refresh="load" @toggle="collapsed=!collapsed"/></div></template>
<style scoped>.pipecloud-board-panel{min-width:0}.pipecloud-board-panel :deep(.module-panel){margin:0;box-shadow:none}</style>
