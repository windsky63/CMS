<script setup>
import { computed, ref } from 'vue'
import { enabledPlugins } from '../../platform/plugins/registry'
import {
  language, languageOptions, setLanguage, sidebarCollapsed, setSidebarCollapsed,
  navigationVisibility, isNavigationRouteVisible, setNavigationVisibility, setNavigationRouteVisibility,
  homeComponentVisibility, setHomeComponentVisibility, dashboardVisibility, setDashboardVisibility, t,
} from './business/services/pipecloudState'
import { moduleKeys, localizedModuleTitle, localizedLibraryTitle } from './business/services/navigationLabels'
import { defaultLibraries } from './business/services/weldLibraryState'

const expanded = ref([])
const navigation = computed(() => [
  {key:'home',title:t('prefabHome'),route:'/pipecloud/home'},
  ...(enabledPlugins.value.includes('dashboard') ? [{key:'dataDashboard',title:t('dataDashboard'),route:'/dashboard'}] : []),
  {key:'parser',title:t('files'),route:'/pipecloud/files'},
  {key:'spoolCheck',title:t('spoolCheck'),route:'/pipecloud/spool-check'},
  {key:'factory',title:t('prefabFactory'),route:'/pipecloud/factory'},
  {key:'prefab',title:t('prefab'),route:'/pipecloud/prefab',children:moduleKeys.map(key=>({route:`/pipecloud/prefab/${key}`,title:localizedModuleTitle({key})}))},
  {key:'plans',title:t('plans'),route:'/pipecloud/plans',children:[['anti-corrosion','antiCorrosion'],['cutting','cutting'],['welding','welding'],['gantt','gantt']].map(([key,label])=>({route:`/pipecloud/plans/${key}`,title:t(label)}))},
  {key:'weldLibraries',title:t('weldLibraries'),route:'/pipecloud/libraries',children:defaultLibraries.map(item=>({route:`/pipecloud/libraries/${item.key}`,title:localizedLibraryTitle(item)}))},
])
const homeItems = computed(() => [
  ['initializationDashboard','initializationDashboardTitle'],['antiCorrosionDashboard','antiCorrosionDashboardTitle'],
  ['cuttingDashboard','cuttingDashboardTitle'],['weldingDashboard','weldingDashboardTitle'],
  ['arrivalDashboard','arrivalDashboardTitle'],['projectData','projectData'],['projectWeldInfo','projectWeldInfo'],
].map(([key,title])=>({key,title:t(title)})))
const dashboardItems = computed(() => [
  ['initialization','initializationDashboardTitle','initialization'],['arrival','arrivalDashboardTitle','arrival'],
  ['antiCorrosion','antiCorrosionDashboardTitle','antiCorrosion'],['cutting','cuttingDashboardTitle','cutting'],
  ['welding','weldingDashboardTitle','welding'],['futureAntiCorrosion','antiCorrosionDashboardTitle','totalSchedulingPlan'],
  ['futureCutting','cuttingDashboardTitle','totalSchedulingPlan'],['futureWelding','weldingDashboardTitle','totalSchedulingPlan'],
].map(([key,title,page])=>({key,title:`${t(page)} / ${t(title)}`})))
function visible(item) { return navigationVisibility.value[item.key] && isNavigationRouteVisible(item.route) }
function changeNavigation(item, value) {
  setNavigationVisibility(item.key, value)
  setNavigationRouteVisibility(item.route, value)
}
function toggle(key) { expanded.value = expanded.value.includes(key) ? expanded.value.filter(item=>item!==key) : [...expanded.value,key] }
</script>

<template>
  <v-card class="pipecloud-preferences" elevation="0">
    <div class="preferences-head"><v-icon icon="mdi-pipe" color="primary"/><div><h2>PipeCloud 业务偏好</h2><p>适用于当前浏览器中的 PipeCloud 应用。</p></div></div>
    <div class="preference-row"><label for="pipecloud-language">PipeCloud 界面语言</label><v-select id="pipecloud-language" :model-value="language" :items="languageOptions" label="PipeCloud 界面语言" aria-label="PipeCloud 界面语言" hide-details @update:model-value="setLanguage"/></div>
    <div class="preference-row"><span>业务侧栏</span><v-switch :model-value="sidebarCollapsed" label="折叠 PipeCloud 侧栏" color="primary" hide-details @update:model-value="setSidebarCollapsed"/></div>
    <v-expansion-panels multiple variant="accordion" class="preferences-sections">
      <v-expansion-panel title="首页组件"><v-expansion-panel-text><v-switch v-for="item in homeItems" :key="item.key" :model-value="homeComponentVisibility[item.key]" :label="item.title" color="primary" hide-details @update:model-value="value=>setHomeComponentVisibility(item.key,value)"/></v-expansion-panel-text></v-expansion-panel>
      <v-expansion-panel title="业务看板"><v-expansion-panel-text><v-switch v-for="item in dashboardItems" :key="item.key" :model-value="dashboardVisibility[item.key]" :label="item.title" color="primary" hide-details @update:model-value="value=>setDashboardVisibility(item.key,value)"/></v-expansion-panel-text></v-expansion-panel>
      <v-expansion-panel title="业务导航"><v-expansion-panel-text>
        <div v-for="item in navigation" :key="item.key" class="navigation-preference">
          <div class="navigation-preference-row"><v-btn v-if="item.children" :icon="expanded.includes(item.key)?'mdi-chevron-down':'mdi-chevron-right'" size="x-small" variant="text" :aria-label="`展开或收起 ${item.title}`" @click="toggle(item.key)"/><v-switch :model-value="visible(item)" :label="item.title" color="primary" hide-details @update:model-value="value=>changeNavigation(item,value)"/></div>
          <div v-if="item.children&&expanded.includes(item.key)" class="navigation-preference-children"><v-switch v-for="child in item.children" :key="child.route" :model-value="isNavigationRouteVisible(child.route)" :label="child.title" :disabled="!visible(item)" color="primary" hide-details @update:model-value="value=>setNavigationRouteVisibility(child.route,value)"/></div>
        </div>
      </v-expansion-panel-text></v-expansion-panel>
    </v-expansion-panels>
  </v-card>
</template>

<style scoped>
.pipecloud-preferences{padding:24px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:var(--text)}
.preferences-head{display:flex;gap:12px;align-items:center;margin-bottom:8px}.preferences-head h2{font-size:17px;margin:0}.preferences-head p{font-size:13px;color:var(--muted);margin-top:6px}
.preference-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,300px);gap:24px;align-items:center;padding:20px 0;border-bottom:1px solid var(--line);font-size:14px}
.preferences-sections{margin-top:20px}.preferences-sections :deep(.v-expansion-panel){background:var(--panel);color:var(--text)}
.navigation-preference-row{display:flex;align-items:center;gap:8px}.navigation-preference-children{padding-left:36px}.navigation-preference+.navigation-preference{border-top:1px solid var(--line)}
@media(max-width:600px){.pipecloud-preferences{padding:18px}.preference-row{grid-template-columns:minmax(0,1fr);gap:12px}.navigation-preference-children{padding-left:20px}}
</style>
