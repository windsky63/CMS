<script setup>
import { computed,inject,onBeforeUnmount,provide,ref,shallowRef,watch } from 'vue'
import { useDisplay } from 'vuetify'
import {useRoute} from 'vue-router'
import Tutorials from '../../platform/help/Tutorials.vue'
import AppSidebar from './business/components/AppSidebar.vue'
import { providePluginApplication } from '../../platform/applications'
import { selectedProjectId } from '../../services/projectState'
import { loadSummary, resetBusinessState, lastRun, errorMessage, summary, sidebarCollapsed } from './business/services/pipecloudState'
import { loadLibraries } from './business/services/weldLibraryState'
import './business/business.css'
const { smAndDown } = useDisplay()
const route=useRoute(),headerOwner=shallowRef(null)
const fallbackTitle=computed(()=>route.path.endsWith('/factory')?'预制工厂':route.path.endsWith('/spool-check')?'管段检查':'业务工作台')
const navigation = ref(false)
const { sidebarWidth } = inject('applicationLayout')
watch([sidebarCollapsed, smAndDown], ([collapsed, mobile]) => {
  sidebarWidth.value = mobile ? 0 : collapsed ? 72 : 220
}, { immediate: true })
onBeforeUnmount(() => { sidebarWidth.value = 0 })
const { app, ready, error } = providePluginApplication()
provide('pipecloud.pageHeader',{projectName:computed(()=>app.value?.name||''),titleTarget:'#pipecloud-header-title',actionsTarget:'#pipecloud-header-actions',claim:owner=>{headerOwner.value=owner},release:owner=>{if(headerOwner.value===owner)headerOwner.value=null}})

onBeforeUnmount(resetBusinessState)
watch(ready, active => {
  if (!active) return
  resetBusinessState()
  loadSummary()
  loadLibraries()
})
</script>
<template>
  <div class="pipecloud-shell">
    <v-alert v-if="error" type="error" variant="tonal" class="ma-4">{{$label(error)}}</v-alert>
    <v-card v-else-if="smAndDown" class="ma-4 pa-6" elevation="0"><h1 class="text-h6 mb-3">{{ $label("请使用电脑访问 PipeCloud") }}</h1><p class="mb-4">{{ $label("PipeCloud 手机端暂未开放，请在桌面浏览器中使用业务功能。") }}</p><v-btn to="/home" color="primary" variant="tonal">{{ $label("返回 CMS 首页") }}</v-btn></v-card>
    <v-progress-linear v-else-if="!ready || !app" indeterminate color="primary"/>
    <v-layout v-else :key="app.id" class="business-layout">
      <AppSidebar absolute :model-value="navigation" :mobile="smAndDown" :mobile-header-visible="true" @update:model-value="navigation=$event"/>
      <v-main class="business-main">
        <header class="business-toolbar" :aria-label="$label(&quot;PipeCloud 页面工具栏&quot;)"><v-btn v-if="smAndDown" icon="mdi-menu" variant="text" :aria-label="$label(&quot;打开业务导航&quot;)" @click="navigation=!navigation"/><div id="pipecloud-header-title" class="business-title"><h1 v-if="!headerOwner">{{fallbackTitle}}（{{app.name}}）</h1></div><div id="pipecloud-header-actions" class="business-page-actions"/><div class="business-common-actions"><Tutorials plugin-id="pipecloud"/><v-btn :to="`/apps/${selectedProjectId}`" variant="text" size="small">{{ $label("CMS 表单") }}</v-btn></div></header>
        <div class="business-content"><v-alert v-if="!summary.configured" type="info" variant="tonal" class="mb-3">{{ $label("当前应用尚未完成表单初始化，请联系管理员到应用设计中检查业务表单绑定。") }}</v-alert><v-alert v-if="errorMessage" type="error" variant="tonal" closable class="mb-3" @click:close="errorMessage=''">{{errorMessage}}</v-alert><router-view/></div>
        <v-expansion-panels v-if="lastRun" :data-tour="lastRun.ok ? 'workflow-success' : undefined" class="business-log"><v-expansion-panel :title="$label(&quot;最近运行记录&quot;)"><v-expansion-panel-text><pre>{{lastRun.stdout||lastRun.stderr}}</pre></v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
      </v-main>
    </v-layout>
  </div>
</template>
<style scoped>
.pipecloud-shell{min-height:calc(100dvh - 64px);background:var(--soft)}.business-layout{height:calc(100dvh - 64px);position:relative;overflow:hidden}.business-main{height:100%;overflow:auto}.business-toolbar{min-height:64px;display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px;padding:12px 20px;border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0;z-index:20}.business-title{display:flex;align-items:center;gap:6px;min-width:130px;flex:1}.business-title :deep(h1){font-size:20px;line-height:1.4;margin:0;color:var(--strong)}.business-page-actions,.business-common-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.business-page-actions:empty{display:none}.business-common-actions{margin-left:auto}.business-content{padding:20px}.business-log{padding:0 20px 20px}pre{white-space:pre-wrap}@media(max-width:600px){.business-content{padding:12px}.business-toolbar{padding:10px 12px;gap:8px}.business-title{min-width:calc(100% - 56px)}.business-title :deep(h1){font-size:18px}.business-page-actions{width:100%;overflow-x:auto;flex-wrap:nowrap}.business-page-actions :deep(.v-btn){flex-shrink:0}.business-common-actions{width:100%;justify-content:flex-end}}
</style>
