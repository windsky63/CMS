<script setup>
import {ref,watch} from 'vue'
import {useDisplay} from 'vuetify'
import {selectedProjectId} from '../../services/projectState'
import {requestJson} from '../../api/http'
import Assistant from './Assistant.vue'
const {smAndDown}=useDisplay()
const opened=ref(false),booted=ref(false),permissions=ref([])
let generation=0
watch(selectedProjectId,async id=>{const current=++generation;opened.value=false;booted.value=false;permissions.value=[];if(!id)return;try{const data=await requestJson(`/accounts/me/?project_id=${id}`);if(current===generation)permissions.value=data.permissions||[]}catch{permissions.value=[]}},{immediate:true})
function open(){booted.value=true;opened.value=true}
</script>
<template>
 <v-btn v-if="permissions.includes('assistant.use')" variant="text" icon aria-label="AI 助手" @click="open"><v-icon icon="mdi-robot-outline"/><v-tooltip activator="parent" text="AI 助手" location="bottom"/></v-btn>
 <v-dialog v-model="opened" eager :aria-hidden="!opened" :inert="!opened||undefined" :fullscreen="smAndDown" :width="smAndDown?undefined:760" class="assistant-drawer" transition="slide-x-reverse-transition" aria-label="AI 助手侧栏">
  <v-card class="assistant-surface"><div class="assistant-heading"><div class="assistant-avatar"><v-icon icon="mdi-robot-outline"/></div><div class="assistant-title"><h2>AI 助手</h2><p>CMS 操作与业务助手</p></div><v-btn icon="mdi-close" variant="text" aria-label="关闭 AI 助手" @click="opened=false"/></div>
   <Assistant v-if="booted" embedded class="assistant-body"/>
  </v-card>
 </v-dialog>
</template>
<style scoped>
.assistant-drawer{justify-content:flex-end}.assistant-drawer :deep(.v-overlay__content){margin:0!important;height:100dvh;max-height:100dvh;max-width:100vw}.assistant-surface{height:100%;display:flex;flex-direction:column;overflow:hidden;border-radius:0!important;padding-top:env(safe-area-inset-top)}.assistant-heading{display:flex;align-items:center;gap:12px;padding:18px 24px;border-bottom:1px solid rgba(var(--v-theme-on-surface),.12);flex-shrink:0}.assistant-avatar{width:42px;height:42px;display:grid;place-items:center;border-radius:12px;background:rgba(var(--v-theme-primary),.1);color:rgb(var(--v-theme-primary))}.assistant-title{flex:1}.assistant-title h2{font-size:18px}.assistant-title p{font-size:12px;opacity:.65;margin-top:4px}.assistant-body{flex:1;min-height:0}
.assistant-drawer.v-dialog--fullscreen{inset-inline-start:0!important;inset-inline-end:0!important;width:100vw;max-width:100vw}.assistant-drawer.v-dialog--fullscreen :deep(.v-overlay__content){width:100vw!important;max-width:100vw!important;left:0!important;right:0!important}
</style>
