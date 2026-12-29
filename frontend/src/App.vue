<script setup>
import FeedbackHost from './platform/FeedbackHost.vue'
import ConfirmationHost from './components/ConfirmationHost.vue'
import DateInput from './platform/forms/DateInput.vue'
import { t as platformT } from './i18n'
import { computed, provide, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useDisplay, useTheme } from 'vuetify'
import { useRoute, useRouter } from 'vue-router'
import MenuIcon from './components/MenuIcon.vue'
import {selectableMenuIcons, canonicalMenuIcon} from './platform/coloredMenuIcons'
import ErpSidebar from './components/ErpSidebar.vue'
import HeaderAccountMenu from './components/HeaderAccountMenu.vue'
import ApplicationColorPicker from './components/ApplicationColorPicker.vue'
import { applicationBackground } from './platform/applicationColors'
import {applicationFeatures,toolbarExtensions} from './platform/plugins/registry'
import { requestJson } from './api/http'
import { isPreviewActive } from './platform/requestTransport'
import { createApplication, fetchProjects, updateApplication } from './api/projects'
import { selectedProjectId, setSelectedProjectId } from './services/projectState'
import { authenticated, authReady } from './services/authState'
import { workbenchTheme, managementTheme, resolveTheme, themeAppearance } from './services/themeSettings'

const route = useRoute()
const router = useRouter()
const designHeaderOpen = ref(false)
provide('designHeaderOpen', designHeaderOpen)
watch(() => route.path, () => { designHeaderOpen.value = false })
const compactDesign = computed(() => route.params.mode === 'design' && !designHeaderOpen.value)
const account = ref({})
const appPermissions = ref([])
const appCanDesign = computed(() => appPermissions.value.includes('form.design') || appPermissions.value.includes('workflow.design'))
watch([() => route.params.appId, authenticated], async ([id, loggedIn], _, onCleanup) => {
  appPermissions.value = []
  if (!id || !loggedIn) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const data = await requestJson(`/accounts/me/?project_id=${id}`, { signal: controller.signal })
    if (!controller.signal.aborted && String(route.params.appId) === String(id)) appPermissions.value = data.permissions || []
  } catch { if (!controller.signal.aborted) appPermissions.value = [] }
}, { immediate: true })
const applicationSidebarWidth = ref(0)
provide('applicationLayout', { sidebarWidth: applicationSidebarWidth })
const isHome = computed(() => route.path === '/home')
const { smAndDown } = useDisplay()
const vuetifyTheme = useTheme()
const navigationOpen = ref(false)
const spaces = ref([])
const applicationTypes = ref([])
const featureEntries = computed(() => {
  const app = spaces.value.find(item => item.id === Number(route.params.appId))
  return applicationFeatures.value.filter(feature => app?.plugin_entries?.[feature.plugin]).map(feature => ({
    id: feature.id, title: feature.title || feature.plugin, icon:feature.icon || 'mdi-puzzle-outline', to: app.plugin_entries[feature.plugin],
  }))
})
const applicationType = ref(null)
const name = ref('')
const appIcon=ref('document')
const appIconBackground=ref('')
const startDate = ref('')
const editing = ref(null)
const fixedPlugin = ref(null)
const error = ref('')
const loading = ref(false)
const creating = ref(false)
const createOpen = ref(false)
// The toolbar owns the running tutorial, including its isolated request transport.
const previewActive = ref(isPreviewActive())
const closePreviewDialogs = () => {
  createOpen.value = false
  previewActive.value = isPreviewActive()
}
onMounted(() => window.addEventListener('erp:preview-change', closePreviewDialogs))
onBeforeUnmount(() => window.removeEventListener('erp:preview-change', closePreviewDialogs))
const isManagement = computed(() => route.path.startsWith('/management'))
const effectiveTheme = computed(() => resolveTheme(workbenchTheme.value, managementTheme.value, isManagement.value))
watch(effectiveTheme, value => {
  vuetifyTheme.change(value)
  const appearance = themeAppearance(value)
  document.documentElement.dataset.theme = appearance.mode
  document.documentElement.dataset.palette = appearance.palette
}, { immediate: true })
watch(() => route.path, () => { navigationOpen.value = false })
async function load() {
  if (!authenticated.value) { spaces.value = []; account.value = {}; createOpen.value = false; return }
  loading.value = true
  try {
    const [apps, me] = await Promise.all([fetchProjects(), requestJson('/accounts/me/')])
    spaces.value = apps.rows || []
    applicationTypes.value = apps.application_types || []
    account.value = me
    if (!spaces.value.some(p => p.id === selectedProjectId.value)) setSelectedProjectId(spaces.value[0]?.id)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}
function openApplicationDialog(app = null, pluginId = null) {
  editing.value = app
  fixedPlugin.value = pluginId
  applicationType.value = app?.plugin_id || pluginId
  name.value = app?.name || ''
  appIcon.value=app?.icon||'document'
  appIconBackground.value=app?.icon_background||''
  startDate.value = app?.start_date || ''
  error.value = ''
  createOpen.value = true
}
async function saveApplication() {
  if (creating.value || !name.value.trim()) return
  creating.value = true
  error.value = ''
  try {
    const values = { icon:appIcon.value, icon_background:appIconBackground.value, name: name.value.trim(), start_date: startDate.value || null }
    const saved = editing.value
      ? await updateApplication(editing.value.id, values)
      : await createApplication({ ...values, plugin_id: applicationType.value })
    createOpen.value = false
    await load()
    const entry = saved.plugin_entries?.[fixedPlugin.value] || saved.entry_path
    if (fixedPlugin.value && entry) await router.push(entry)
  } catch (e) { error.value = e.message }
  finally { creating.value = false }
}
provide('erpApps', { apps: spaces, account, loading, reload: load, create: () => openApplicationDialog(),
  createFor: pluginId => openApplicationDialog(null, pluginId), edit: app => openApplicationDialog(app) })
watch(authenticated, load, { immediate: true })
</script>

<template>
  <v-app>
    <FeedbackHost/>
    <router-view v-if="route.meta.publicForm"/>
    <div v-else-if="!authReady && route.path !== '/connection-error'" class="app-loading"><v-progress-circular indeterminate color="primary" :aria-label="$label(&quot;正在加载&quot;)" /></div>
    <v-layout v-else-if="authenticated" class="app-shell" :class="{'management-shell':isManagement}">
      <ErpSidebar v-if="isManagement" v-model="navigationOpen" :mobile="smAndDown" />
      <v-main class="workspace has-tools-header" :class="{ 'compact-design': compactDesign, 'is-management': isManagement, 'is-home': isHome, 'is-application': !!route.params.appId, 'is-plugin-application': route.meta.applicationShell }">
        <header v-if="!compactDesign || previewActive" v-show="!compactDesign" class="app-tools-header" :style="route.meta.applicationShell && !smAndDown ? { left: applicationSidebarWidth + 'px' } : undefined">
          <v-btn v-if="smAndDown && isManagement" icon="mdi-menu" variant="text" :aria-label="$label(&quot;打开导航&quot;)" @click="navigationOpen = !navigationOpen" />
          <router-link v-if="!isManagement && !route.params.appId && !route.meta.applicationShell" to="/home" class="erp-brand"><v-icon icon="mdi-view-grid" color="primary" size="30"/><strong>CMS</strong></router-link>
          <span v-if="isManagement" class="shell-title">{{ platformT('management') }}</span>
          <div class="app-tools-actions">
            <template v-if="route.params.appId">
              <v-btn v-for="feature in featureEntries" :key="feature.id" :to="feature.to" icon variant="text" :aria-label="$label(feature.title)"><v-icon :icon="feature.icon"/><v-tooltip activator="parent" :text="$label(feature.title)" location="bottom"/></v-btn>
              <v-btn v-if="!route.path.endsWith('/design') && appCanDesign" :to="{path:`/apps/${route.params.appId}/design`,query:route.query}" variant="text" icon :aria-label="$label(&quot;设计&quot;)"><v-icon icon="mdi-pencil-ruler"/><v-tooltip activator="parent" :text="$label(&quot;设计&quot;)" location="bottom"/></v-btn>
              <v-btn v-if="route.path.endsWith('/design')" :to="{path:`/apps/${route.params.appId}`,query:route.query}" variant="text" icon :aria-label="$label(&quot;返回应用&quot;)"><v-icon icon="mdi-arrow-left"/><v-tooltip activator="parent" :text="$label(&quot;返回应用&quot;)" location="bottom"/></v-btn>
              <span v-if="featureEntries.length || appCanDesign || route.path.endsWith('/design')" class="app-tools-divider" role="separator" aria-orientation="vertical"/>
            </template>
            <component v-for="tool in toolbarExtensions" :key="tool.id" :is="tool.component"/>
            <HeaderAccountMenu :account="account" />
          </div>
        </header>
        <div class="workspace-content">
          <v-alert v-if="error" type="error" variant="tonal" closable class="mb-4" @click:close="error = ''">{{$label(error)}}</v-alert>
          <router-view :key="route.meta.applicationShell ? route.meta.plugin : route.path" />
        </div>
      </v-main>
    </v-layout>
    <router-view v-else />
    <v-dialog v-model="createOpen" max-width="560" :persistent="creating">
      <v-card class="application-editor" data-tour="app-editor">
        <div class="application-editor-heading"><h1>{{editing ? $label('编辑应用') : $label('创建应用')}}</h1><v-btn icon="mdi-close" variant="text" :disabled="creating" :aria-label="$label(&quot;关闭应用编辑&quot;)" @click="createOpen=false"/></div>
        <form @submit.prevent="saveApplication">
          <v-card-text><div class="app-icon-preview"><span class="app-icon-preview-badge" :style="{backgroundColor:applicationBackground({id:editing?.id,icon_background:appIconBackground})}"><MenuIcon :name="appIcon"/></span><strong>{{name||$label('未命名应用')}}</strong></div><div class="app-icon-grid" :aria-label="$label(&quot;应用图标&quot;)"><button v-for="(_,key) in selectableMenuIcons" :key="key" type="button" :disabled="creating" :class="{chosen:canonicalMenuIcon(appIcon)===key}" :aria-label="'选择图标 '+key" :aria-pressed="canonicalMenuIcon(appIcon)===key" @click="appIcon=key"><MenuIcon :name="key"/></button></div><ApplicationColorPicker v-model="appIconBackground" :disabled="creating" :automatic="applicationBackground({id:editing?.id})"/><v-select v-if="!editing && !fixedPlugin && applicationTypes.length" v-model="applicationType" :items="[{id:null,name:$label('普通表单应用')},...applicationTypes]" item-title="name" item-value="id" :label="$label(&quot;应用类型&quot;)" variant="outlined" :disabled="creating || !!fixedPlugin"/><v-text-field data-tour="app-name" v-model="name" :label="$label(&quot;应用名称&quot;)" variant="outlined" autofocus :disabled="creating" /><DateInput v-model="startDate" :label="$label(&quot;开始日期（选填）&quot;)" variant="outlined" clearable :disabled="creating" /><v-alert v-if="error" type="error" variant="tonal" class="mt-4">{{$label(error)}}</v-alert></v-card-text>
          <v-card-actions><v-spacer /><v-btn :disabled="creating" @click="createOpen = false">{{ $label("取消") }}</v-btn><v-btn data-tour="save-app" type="submit" color="primary" :loading="creating" :disabled="!name.trim()">{{ editing ? $label('保存') : $label('创建应用') }}</v-btn></v-card-actions>
        </form>
      </v-card>
    </v-dialog>
    <ConfirmationHost/>
  </v-app>
</template>

<style scoped>
/* Layout geometry follows Pipecloud App.vue; colors use its shared theme variables. */
.app-shell { min-height: 100dvh; --app-header-height: 64px; }
.app-shell.management-shell { height:100dvh; min-height:0; overflow:hidden; }
.workspace.is-management { height:100dvh; overflow-y:auto; overscroll-behavior-y:contain; min-width:0; }
.app-loading { min-height: 100dvh; display: grid; place-items: center; }
.workspace { background: var(--soft); }
.workspace.is-application { --application-sidebar-width: 240px; }
.workspace.is-application .app-tools-header { left: var(--application-sidebar-width); }
.workspace.is-application .workspace-content { padding: 0 0 0 var(--application-sidebar-width); }
.workspace.compact-design { --design-header-height: 0px; transition: none; }
.workspace.has-tools-header { padding-top: calc(var(--design-header-height, var(--app-header-height)) + env(safe-area-inset-top)); }
.workspace.is-management .workspace-content { min-height:calc(100dvh - var(--app-header-height) - env(safe-area-inset-top)); }
.app-tools-header {
  position: fixed; top: 0; left: var(--v-layout-left, 0px); right: 0; z-index: 1004;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  height: calc(var(--app-header-height) + env(safe-area-inset-top)); padding: env(safe-area-inset-top) 16px 0;
  background: var(--panel); border-bottom: 1px solid var(--line); color: var(--strong);
}
.app-tools-actions { display: flex; align-items: center; gap: 4px; margin-left: auto; }
.app-tools-actions :deep(.mdi-robot-outline) { color:#9489b1; }
.app-tools-actions :deep(.mdi-school-outline),
.app-tools-actions :deep(.mdi-book-open-page-variant-outline) { color:#739b91; }
.app-tools-actions :deep(.mdi-pencil-ruler) { color:#af9372; }
.app-tools-actions :deep(.mdi-pipe),
.app-tools-actions :deep(.mdi-puzzle-outline) { color:#7e99b4; }
.app-tools-actions :deep(.mdi-arrow-left) { color:#8b99a7; }
.app-tools-divider { width:1px; height:24px; margin:0 10px; flex-shrink:0; background:var(--line); }
.application-editor-heading { display:flex; align-items:center; justify-content:space-between; padding:20px 24px 8px; }
.application-editor-heading h1 { margin:0; font-size:20px; font-weight:700; line-height:1.5; color:var(--strong); }
.erp-brand { display:flex; align-items:center; gap:10px; color:var(--strong); text-decoration:none; font-size:22px; margin-right:24px; }
.shell-title { font-weight:600; }
.app-icon-preview-badge{width:56px;height:56px;display:grid;place-items:center;border-radius:12px;flex-shrink:0}
.workspace.is-home .workspace-content { max-width:1800px; margin:auto; padding:28px 40px; }
.workspace-content { padding: 24px; }
.workspace.is-plugin-application .workspace-content { padding: 0; }
@media (max-width: 959px) {
  .workspace.is-application { --application-sidebar-width: 200px; }
  .app-tools-header { padding-left: 8px; padding-right: 8px; }
  .app-tools-actions { gap: 0; }
  .workspace-content { padding: 14px; }
}
@media (max-width: 600px) {
  .workspace.is-application { --application-sidebar-width: 152px; }
  .workspace.is-home .workspace-content { padding:16px 12px; }
  .app-tools-actions .v-btn { width: 34px; height: 34px; }
  .workspace-content { padding: 12px; }
}
</style>



<style scoped>
.application-editor{padding:8px;border:1px solid var(--line)}.application-editor :deep(.v-card-text){padding:16px 24px}.application-editor :deep(.v-input){margin-bottom:14px}.app-icon-preview{display:flex;gap:12px;align-items:center;padding:14px;background:var(--panel-soft);border-radius:8px;margin-bottom:14px}.app-icon-preview svg{width:36px;height:36px}.app-icon-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:8px;margin-bottom:24px}.app-icon-grid button{height:40px;display:grid;place-items:center;border:1px solid var(--line);border-radius:7px}.app-icon-grid button:hover,.app-icon-grid button.chosen{background:rgba(var(--v-theme-primary),.06);border-color:rgb(var(--v-theme-primary))}
</style>
