<script setup>
import { inject, ref, watch } from 'vue'
import { requestJson, postJson } from '../../api/http'
const {apps}=inject('erpApps'),rows=ref([]),error=ref('')
async function load(){
  error.value=''
  const results=await Promise.allSettled(apps.value.map(async app=>({app,...await requestJson(`/notifications/?project_id=${app.id}`)})))
  rows.value=results.filter(r=>r.status==='fulfilled').flatMap(r=>r.value.rows.map(item=>({...item,app:r.value.app})))
  if(results.some(r=>r.status==='rejected'))error.value='部分消息加载失败'
}
watch(()=>apps.value,load,{immediate:true})
async function read(item){try{await postJson(`/notifications/?project_id=${item.app.id}`,{id:item.id},{method:'PATCH'});await load()}catch(e){error.value=e.message}}
</script>
<template><v-alert v-if="error" type="warning">{{error}}</v-alert><v-list v-if="rows.length"><v-list-item v-for="item in rows.slice(0,10)" :key="item.id" :title="item.title" :subtitle="item.app.project_name"><template #append><v-btn v-if="item.link" variant="text" :to="item.link">查看</v-btn><v-btn v-if="!item.read" variant="text" @click="read(item)">标记已读</v-btn><v-chip v-else size="small">已读</v-chip></template></v-list-item></v-list><p v-else class="pa-6 text-center">暂无消息</p></template>
