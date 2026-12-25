<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { requestJson } from '../../api/http'
import { selectedProjectId, selectedProjectParams } from '../../services/projectState'
import { language } from '../../i18n'
const rows=ref([]),total=ref(0),page=ref(1),busy=ref(false),error=ref('')
const statuses={queued:'待执行',running:'执行中',succeeded:'已完成',failed:'失败',cancelled:'已取消'}
const colors={queued:'secondary',running:'primary',succeeded:'success',failed:'error',cancelled:'secondary'}
let generation=0
async function load() {
  const current=++generation; busy.value=true;error.value=''
  try { const result=await requestJson(`/platform/jobs/?${selectedProjectParams({category:'imports',page:page.value})}`); if(current===generation){rows.value=result.jobs;total.value=result.total} }
  catch(cause){if(current===generation)error.value=cause.message}
  finally{if(current===generation)busy.value=false}
}
onMounted(load)
onBeforeUnmount(()=>{generation++})
</script>
<template>
  <div class="import-history">
    <div class="history-heading"><p>{{ $label('当前应用中由我提交的导入任务；详细结果、错误报告和续跑操作请前往任务中心。') }}</p><v-btn variant="text" :loading="busy" @click="load">{{ $label('刷新') }}</v-btn></div>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ $label(error) }}</v-alert>
    <v-table><thead><tr><th>{{ $label('任务') }}</th><th>{{ $label('状态') }}</th><th>{{ $label('进度') }}</th><th>{{ $label('提交时间') }}</th></tr></thead><tbody><tr v-for="job in rows" :key="job.id"><td>{{ job.title }}</td><td><v-chip size="small" :color="colors[job.status]">{{ $label(statuses[job.status] || job.status) }}</v-chip></td><td>{{ job.progress }}%<small class="d-block">{{ $label(job.message) }}</small></td><td>{{ new Date(job.created_at).toLocaleString(language) }}</td></tr><tr v-if="!rows.length"><td colspan="4">{{ busy ? $label('加载中') : $label('暂无导入记录') }}</td></tr></tbody></v-table>
    <v-pagination v-if="total>50" v-model="page" :length="Math.ceil(total/50)" :disabled="busy" @update:model-value="load"/>
    <v-btn class="mt-4" variant="tonal" color="primary" :to="`/management/tasks?project_id=${selectedProjectId}`">{{ $label('前往任务中心') }}</v-btn>
  </div>
</template>
<style scoped>.history-heading{display:flex;gap:16px;align-items:center;justify-content:space-between;margin-bottom:16px}.history-heading p,small{color:var(--muted);font-size:12px;line-height:1.7}</style>
