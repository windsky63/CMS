<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {useDisplay} from 'vuetify'
import {selectedProjectId} from '../../services/projectState'
import {requestJson} from '../../api/http'
import Assistant from './Assistant.vue'
const {smAndDown}=useDisplay()
const opened=ref(false),booted=ref(false),permissions=ref([]),checking=ref(false)
let generation=0
watch(selectedProjectId,async(id,_,onCleanup)=>{
 const current=++generation;opened.value=false;booted.value=false
 if(!id){permissions.value=[];checking.value=false;return}
 const controller=new AbortController();onCleanup(()=>controller.abort());checking.value=true
 try{const data=await requestJson(`/accounts/me/?project_id=${id}`,{signal:controller.signal});if(current===generation)permissions.value=data.permissions||[]}
 catch{if(current===generation)permissions.value=[]}
 finally{if(current===generation)checking.value=false}
},{immediate:true})
onBeforeUnmount(()=>generation++)
function open(){if(checking.value||!permissions.value.includes('assistant.use'))return;booted.value=true;opened.value=true}
</script>
<template>
 <v-btn v-if="permissions.includes('assistant.use')" :aria-disabled="checking||undefined" variant="text" icon :aria-label="$label(&quot;AI 助手&quot;)" @click="open"><v-icon icon="mdi-robot-outline"/><v-tooltip activator="parent" :text="$label(&quot;AI 助手&quot;)" location="bottom"/></v-btn>
 <v-dialog v-model="opened" eager :aria-hidden="!opened" :inert="!opened||undefined" :fullscreen="smAndDown" :width="smAndDown?undefined:'min(1040px, calc(100vw - 80px))'" class="assistant-drawer" transition="slide-x-reverse-transition" :aria-label="$label(&quot;AI 助手侧栏&quot;)">
  <v-card class="assistant-surface" :rounded="0"><div class="assistant-heading"><div class="assistant-avatar"><v-icon icon="mdi-chat-processing-outline" size="22"/></div><div class="assistant-title"><h2>{{ $label("AI 助手") }}</h2><p>{{ $label("系统引导与业务设计") }}</p></div><v-btn icon="mdi-close" size="small" variant="text" :aria-label="$label(&quot;关闭 AI 助手&quot;)" v-tooltip:bottom="$label('关闭')" @click="opened=false"/></div>
   <Assistant v-if="booted" embedded class="assistant-body"/>
  </v-card>
 </v-dialog>
</template>
<style scoped>
.assistant-drawer{justify-content:flex-end}.assistant-drawer :deep(.v-overlay__content){margin:0!important;height:100dvh;max-height:100dvh;max-width:100vw}.assistant-surface{height:100%;display:flex;flex-direction:column;overflow:hidden;border-radius:0!important;padding-top:env(safe-area-inset-top);box-shadow:-18px 0 60px rgba(var(--v-theme-on-surface),.16)!important}.assistant-heading{display:flex;align-items:center;gap:12px;min-height:68px;padding:12px 20px;border-bottom:1px solid rgba(var(--v-theme-on-surface),.09);flex-shrink:0}.assistant-avatar{width:38px;height:38px;display:grid;place-items:center;border-radius:11px;background:rgb(var(--v-theme-primary));color:rgb(var(--v-theme-on-primary));box-shadow:0 5px 14px rgba(var(--v-theme-primary),.15)}.assistant-title{flex:1;min-width:0}.assistant-title h2{font-size:17px;font-weight:650;line-height:1.25}.assistant-title p{font-size:11px;opacity:.5;margin-top:3px}.assistant-body{flex:1;min-height:0}
.assistant-drawer.v-dialog--fullscreen{inset-inline-start:0!important;inset-inline-end:0!important;width:100vw;max-width:100vw}.assistant-drawer.v-dialog--fullscreen :deep(.v-overlay__content){width:100vw!important;max-width:100vw!important;left:0!important;right:0!important}
</style>
