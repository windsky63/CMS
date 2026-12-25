<script setup>
import { computed, inject, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { requestJson } from '../../api/http'
import { setSelectedProjectId } from '../../services/projectState'
const { apps } = inject('erpApps')
const router=useRouter(),tab=ref('todo'),items=ref([]),counts=ref({}),error=ref(''),loading=ref(false)
let generation=0
async function load(){
 const version=++generation;loading.value=true;error.value=''
 const results=await Promise.allSettled(apps.value.map(async app=>({app,...await requestJson(`/workflows/instances/?project_id=${app.id}&box=${tab.value}`)})))
 if(version!==generation)return
 const data=results.filter(r=>r.status==='fulfilled').map(r=>r.value)
 counts.value={todo:0,read:0,started:0};items.value=[]
 for(const result of data){for(const key of Object.keys(counts.value))counts.value[key]+=result.counts[key]||0;items.value.push(...result.instances.map(i=>({...i,app:result.app})))}
 if(results.some(r=>r.status==='rejected'))error.value='部分应用的流程加载失败，请重试。'
 loading.value=false
}
watch([()=>apps.value,tab],load,{immediate:true})
const recent=computed(()=>[...items.value].sort((a,b)=>b.id-a.id).slice(0,6))
function open(item){setSelectedProjectId(item.app.id);router.push({path:'/workflows',query:{instance:item.id}})}
</script>
<template>
 <div class="inbox-stats"><div><strong>{{counts.todo||0}}</strong><span>{{ $label("待办") }}</span></div><div><strong>{{counts.read||0}}</strong><span>{{ $label("待阅") }}</span></div><div><strong>{{counts.started||0}}</strong><span>{{ $label("我发起的") }}</span></div></div>
 <v-tabs v-model="tab" color="primary" density="compact"><v-tab value="todo">{{ $label("待办") }}</v-tab><v-tab value="read">{{ $label("待阅") }}</v-tab><v-tab value="started">{{ $label("我发起的") }}</v-tab></v-tabs>
 <v-progress-linear v-if="loading" indeterminate color="primary"/>
 <v-alert v-if="error" type="warning" variant="tonal" class="mt-3">{{$label(error)}}<v-btn variant="text" @click="load">{{ $label("重试") }}</v-btn></v-alert>
 <v-list v-if="recent.length" bg-color="transparent"><v-list-item v-for="item in recent" :key="item.id" :title="item.title" :subtitle="`${item.app.project_name} · ${item.node||$label('流程已结束')}`" append-icon="mdi-chevron-right" @click="open(item)"/></v-list>
 <div v-else-if="!loading&&!error" class="inbox-empty"><v-icon icon="mdi-folder-open-outline" size="56"/><p>{{ $label("暂无") }}{{$label({todo:'待办',read:'待阅',started:'我发起的'}[tab])}}</p></div>
</template>
<style scoped>
.inbox-stats{display:flex;justify-content:space-around;padding:30px 0 36px}.inbox-stats div{display:grid;gap:12px;text-align:center}.inbox-stats strong{font-size:32px;font-weight:500}.inbox-stats span{font-size:14px}.inbox-empty{min-height:220px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:var(--muted)}.inbox-empty .v-icon{color:rgba(var(--v-theme-primary), .55)}
</style>
