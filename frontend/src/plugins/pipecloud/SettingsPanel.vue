<script setup>
import { computed, ref } from 'vue'
import {
  sidebarCollapsed, setSidebarCollapsed,
  navigationVisibility, isNavigationRouteVisible, setNavigationVisibility, setNavigationRouteVisibility,
  homeComponentVisibility, setHomeComponentVisibility, dashboardVisibility, setDashboardVisibility, t,
} from './business/services/pipecloudState'
import { moduleKeys, localizedModuleTitle } from './business/services/navigationLabels'

const section=ref('home')
const expanded = ref([])
const navigation = computed(() => [
  {key:'home',title:t('prefabHome'),route:'/pipecloud/home'},
  {key:'parser',title:t('files'),route:'/pipecloud/files'},
  {key:'spoolCheck',title:t('spoolCheck'),route:'/pipecloud/spool-check'},
  {key:'factory',title:t('prefabFactory'),route:'/pipecloud/factory'},
  {key:'prefab',title:t('prefab'),route:'/pipecloud/prefab',children:moduleKeys.map(key=>({route:`/pipecloud/prefab/${key}`,title:localizedModuleTitle({key})}))},
  {key:'plans',title:t('plans'),route:'/pipecloud/plans',children:[['anti-corrosion','antiCorrosion'],['cutting','cutting'],['welding','welding'],['gantt','gantt']].map(([key,label])=>({route:`/pipecloud/plans/${key}`,title:t(label)}))},
])
const homeItems = computed(() => [
  ['initializationDashboard','initializationDashboardTitle'],['antiCorrosionDashboard','antiCorrosionDashboardTitle'],
  ['cuttingDashboard','cuttingDashboardTitle'],['weldingDashboard','weldingDashboardTitle'],
  ['arrivalDashboard','arrivalDashboardTitle'],['projectData','projectData'],['projectWeldInfo','projectWeldInfo'],
].map(([key,title])=>({key,title:t(title)})))
const componentGroups = computed(() => [
  {key:'home',title:'首页',icon:'mdi-home-outline',children:homeItems.value.map(item=>({...item,kind:'home'}))},
  {key:'business',title:'业务看板',icon:'mdi-chart-box-outline',children:[
    {key:'initialization',title:t('initialization'),children:[{key:'initialization',title:t('initializationDashboardTitle'),kind:'dashboard'}]},
    {key:'arrival',title:t('arrival'),children:[{key:'arrival',title:t('arrivalDashboardTitle'),kind:'dashboard'}]},
    ...[['antiCorrosion','antiCorrosionDashboardTitle'],['cutting','cuttingDashboardTitle'],['welding','weldingDashboardTitle']].map(([key,title])=>({key,title:t(key),children:[{key,title:t(title),kind:'dashboard'},{key:`future${key[0].toUpperCase()}${key.slice(1)}`,title:t('totalSchedulingPlan'),kind:'dashboard'}]})),
  ]},
])
function componentItems(node) { return node.kind ? [node] : (node.children || []).flatMap(componentItems) }
function componentChecked(node) { return componentItems(node).every(item => (item.kind==='home'?homeComponentVisibility.value:dashboardVisibility.value)[item.key]) }
function componentPartial(node) { const items=componentItems(node); return items.some(item=>(item.kind==='home'?homeComponentVisibility.value:dashboardVisibility.value)[item.key]) && !componentChecked(node) }
function changeComponent(node,value) { for(const item of componentItems(node)) (item.kind==='home'?setHomeComponentVisibility:setDashboardVisibility)(item.key,value) }
function visible(item) { return navigationVisibility.value[item.key] && isNavigationRouteVisible(item.route) }
function changeNavigation(item, value) {
  setNavigationVisibility(item.key, value)
  setNavigationRouteVisibility(item.route, value)
}
function toggle(key) { expanded.value = expanded.value.includes(key) ? expanded.value.filter(item=>item!==key) : [...expanded.value,key] }
</script>

<template>
  <v-card class="pipecloud-preferences" elevation="0">
    <div class="preferences-head"><v-icon icon="mdi-pipe" color="primary"/><div><h2>PipeCloud</h2><p>{{ $label("适用于当前浏览器中的 PipeCloud 应用。") }}</p></div></div>
    <div class="preference-row"><span>{{ $label("业务侧栏") }}</span><v-switch :model-value="sidebarCollapsed" :label="$label(&quot;折叠 PipeCloud 侧栏&quot;)" color="primary" hide-details @update:model-value="setSidebarCollapsed"/></div>
    <v-tabs v-model="section" density="comfortable" color="primary" class="preferences-tabs">
      <v-tab value="home">{{ $label('首页组件') }}</v-tab>
      <v-tab value="business">{{ $label('业务看板') }}</v-tab>
      <v-tab value="navigation">{{ $label('业务导航') }}</v-tab>
    </v-tabs>
    <div v-for="group in componentGroups" v-show="section===group.key" :key="group.key" class="component-tree">
      <div class="component-heading">
        <v-icon :icon="group.icon" size="18"/><span>{{ componentItems(group).filter(componentChecked).length }} / {{ componentItems(group).length }}</span>
        <v-checkbox-btn class="group-toggle" :model-value="componentChecked(group)" :indeterminate="componentPartial(group)"
          :label="$label('显示全部{p0}组件',{p0:$label(group.title)})" color="primary" @update:model-value="changeComponent(group,$event)"/>
      </div>
      <div class="component-grid">
        <div v-for="node in group.children" :key="node.key" :class="node.kind?'component-leaf':'component-group'">
          <template v-if="node.kind">
            <span>{{node.title}}</span><v-switch :model-value="componentChecked(node)" :aria-label="node.title" color="primary" hide-details density="compact" @update:model-value="changeComponent(node,$event)"/>
          </template>
          <template v-else>
            <div class="component-heading"><strong>{{node.title}}</strong>
              <v-checkbox-btn class="group-toggle" :model-value="componentChecked(node)" :indeterminate="componentPartial(node)" :aria-label="$label('显示全部{p0}组件',{p0:node.title})" color="primary" @update:model-value="changeComponent(node,$event)"/>
            </div>
            <div v-for="leaf in node.children" :key="leaf.key" class="component-leaf">
              <span>{{leaf.title}}</span><v-switch :model-value="componentChecked(leaf)" :aria-label="node.title+' '+leaf.title" color="primary" hide-details density="compact" @update:model-value="changeComponent(leaf,$event)"/>
            </div>
          </template>
        </div>
      </div>
    </div>
    <div v-if="section==='navigation'">
        <div v-for="item in navigation" :key="item.key" class="navigation-preference">
          <div class="navigation-preference-row"><v-btn v-if="item.children" :icon="expanded.includes(item.key)?'mdi-chevron-down':'mdi-chevron-right'" size="x-small" variant="text" :aria-label="$label(&quot;展开或收起 {p0}&quot;,{p0:(item.title)})" @click="toggle(item.key)"/><v-switch :model-value="visible(item)" :label="item.title" color="primary" hide-details @update:model-value="value=>changeNavigation(item,value)"/></div>
          <div v-if="item.children&&expanded.includes(item.key)" class="navigation-preference-children"><v-switch v-for="child in item.children" :key="child.route" :model-value="isNavigationRouteVisible(child.route)" :label="child.title" :disabled="!visible(item)" color="primary" hide-details @update:model-value="value=>setNavigationRouteVisibility(child.route,value)"/></div>
        </div>
    </div>
  </v-card>
</template>

<style scoped>
.pipecloud-preferences{padding:18px 22px;border:1px solid var(--line);border-radius:10px;background:var(--panel);color:var(--text)}
.preferences-head{display:flex;gap:12px;align-items:center;margin-bottom:8px}.preferences-head h2{font-size:17px;margin:0}.preferences-head p{font-size:13px;color:var(--muted);margin-top:6px}
.preference-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,300px);gap:24px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line);font-size:14px}
.preferences-tabs :deep(.v-tab){min-width:0;padding-inline:12px}.preferences-tabs{margin:12px 0;border-bottom:1px solid var(--line)}
.component-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:0 28px}
.component-heading,.component-leaf{display:flex;align-items:center;gap:10px;font-size:14px;min-height:46px}
.component-heading{color:var(--muted);font-size:13px}.component-heading strong{color:var(--strong)}
.component-group,.component-leaf{border-top:1px solid var(--line)}
.component-leaf{justify-content:space-between}.component-leaf .v-switch,.group-toggle{flex:0 0 auto;margin-left:auto}
.navigation-preference-row{display:flex;align-items:center;gap:8px}.navigation-preference-children{padding-left:36px}.navigation-preference+.navigation-preference{border-top:1px solid var(--line)}
@media(max-width:600px){.pipecloud-preferences{padding:18px}.preference-row{grid-template-columns:minmax(0,1fr);gap:12px}.navigation-preference-children{padding-left:20px}}
</style>
