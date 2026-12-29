import { computed, shallowRef, defineAsyncComponent } from 'vue'
import { pluginComponent } from './component'
import { requestJson } from '../../api/http'
import { validateManifests, validateRemote } from './contracts'

const modules = import.meta.glob('../../plugins/*/manifest.js', { eager: true, import: 'default' })
const manifests = Object.values(modules)
validateManifests(manifests)
export const enabledPlugins = shallowRef([])
export const pluginLoadError = shallowRef('')
let pending
export async function loadPlugins() {
  if (!pending) pending = requestJson('/platform/plugins/').then(data => {
    enabledPlugins.value = validateRemote(manifests, data)
    pluginLoadError.value = ''
  }).catch(error => { pending = null; pluginLoadError.value = error.message; throw error })
  return pending
}
export const pluginRoutes = manifests.flatMap(p => (p.routes || []).map(route => ({ ...route, component:pluginComponent(route.component,p.id), meta: { ...route.meta, plugin: p.id } })))
export const managementLinks = computed(() => manifests.filter(p=>enabledPlugins.value.includes(p.id)).flatMap(p=>p.managementLinks||[]))
const recordTools=manifests.filter(p=>p.recordTools).map(p=>({id:p.id,component:pluginComponent(p.recordTools,p.id)}))
export const recordExtensions=computed(()=>recordTools.filter(p=>enabledPlugins.value.includes(p.id)))
const panels = manifests.flatMap(p => (p.designTabs || []).map(tab => ({ ...tab, plugin: p.id, component: pluginComponent(tab.load,p.id) })))
export const designExtensions = computed(() => panels.filter(p => enabledPlugins.value.includes(p.plugin)).sort((a,b) => a.order-b.order))
const importers = manifests.flatMap(plugin => (plugin.formImporters || []).map(item => ({ ...item, plugin: plugin.id, component: pluginComponent(item.load, plugin.id) })))
export const formImporters = computed(() => importers.filter(item => enabledPlugins.value.includes(item.plugin)))
const features = manifests.flatMap(plugin => (plugin.applicationFeatures || []).map(feature => ({ ...feature, plugin: plugin.id, component: pluginComponent(feature.load, plugin.id) })))
const coreFeatures=[{id:'platform.collections',title:'表单外链',icon:'mdi-link-variant',component:defineAsyncComponent(()=>import('../forms/FormCollections.vue'))}]
export const applicationFeatures = computed(() => [...coreFeatures,...features.filter(feature => enabledPlugins.value.includes(feature.plugin))])
export const homeExtensions = computed(() => manifests.filter(p=>enabledPlugins.value.includes(p.id)).flatMap(p => (p.homePanels || []).map(panel=>({...panel,component:pluginComponent(panel.load,p.id)}))))
const toolbarPanels=manifests.flatMap(plugin=>(plugin.toolbarPanels||[]).map(panel=>({...panel,plugin:plugin.id,component:pluginComponent(panel.load,plugin.id)})))
export const toolbarExtensions=computed(()=>toolbarPanels.filter(panel=>enabledPlugins.value.includes(panel.plugin)))
const settingsPanels=manifests.flatMap(plugin=>(plugin.settingsPanels||[]).map(panel=>({...panel,plugin:plugin.id,component:pluginComponent(panel.load,plugin.id)})))
export const settingsExtensions=computed(()=>settingsPanels.filter(panel=>enabledPlugins.value.includes(panel.plugin)))
const boardPanels=manifests.flatMap(plugin=>(plugin.dashboardPanels||[]).map(panel=>({...panel,plugin:plugin.id,component:pluginComponent(panel.load,plugin.id),editorComponent:panel.editorLoad?pluginComponent(panel.editorLoad,plugin.id):null})))
export const dashboardPanels=computed(()=>boardPanels.filter(panel=>enabledPlugins.value.includes(panel.plugin)))
export const helpTopics=computed(()=>manifests.filter(plugin=>enabledPlugins.value.includes(plugin.id)).flatMap(plugin=>plugin.helpTopics||[]))
const actions = manifests.flatMap(p => (p.recordActions || []).map(action => ({...action,plugin:p.id,component:pluginComponent(action.load,p.id)})))
export const recordActions = computed(() => actions.filter(action=>enabledPlugins.value.includes(action.plugin)))
const controls = manifests.flatMap(p => (p.fieldControls || []).map(control=>({...control,plugin:p.id,component:pluginComponent(control.load,p.id),displayComponent:control.displayLoad?pluginComponent(control.displayLoad,p.id):null,editorComponent:control.editorLoad?pluginComponent(control.editorLoad,p.id):null})))
export const fieldControls = computed(()=>controls.filter(control=>enabledPlugins.value.includes(control.plugin)))
