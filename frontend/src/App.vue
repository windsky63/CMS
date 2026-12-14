<script setup>
import { computed, provide, ref, watch } from 'vue'
import { useDisplay, useTheme } from 'vuetify'
import { useRoute } from 'vue-router'
import ErpSidebar from './components/ErpSidebar.vue'
import HeaderAccountMenu from './components/HeaderAccountMenu.vue'
import { requestJson, postJson } from './api/http'
import { selectedProjectId, setSelectedProjectId } from './services/projectState'
import { authenticated, authReady } from './services/authState'
import { normalizeTheme, resolveTheme, themeAppearance } from './services/themeSettings'

const route = useRoute()
const account = ref({})
const isHome = computed(() => route.path === '/home')
const { smAndDown } = useDisplay()
const vuetifyTheme = useTheme()
const navigationOpen = ref(false)
const spaces = ref([])
const name = ref('')
const error = ref('')
const loading = ref(false)
const creating = ref(false)
const createOpen = ref(false)
const isManagement = computed(() => route.path.startsWith('/management'))
const workbenchTheme = ref(normalizeTheme(localStorage.getItem('pipecloud.uiTheme')))
const managementTheme = ref(localStorage.getItem('pipecloud.managementTheme') || 'managementGray')
const effectiveTheme = computed(() => resolveTheme(workbenchTheme.value, managementTheme.value, isManagement.value))
const themeItems = [
  { title: '明亮', value: 'pipecloud' },
  { title: '灰色', value: 'pipecloudGray' },
  { title: '深色', value: 'pipecloudDark' },
  { title: '管理灰', value: 'managementGray' },
  { title: '管理深色', value: 'managementDark' },
]
watch(effectiveTheme, value => {
  vuetifyTheme.change(value)
  const appearance = themeAppearance(value)
  document.documentElement.dataset.theme = appearance.mode
  document.documentElement.dataset.palette = appearance.palette
}, { immediate: true })
function changeTheme(value) {
  const target = isManagement.value ? managementTheme : workbenchTheme
  target.value = value
  localStorage.setItem(isManagement.value ? 'pipecloud.managementTheme' : 'pipecloud.uiTheme', value)
}
watch(() => route.path, () => { navigationOpen.value = false })
async function load() {
  if (!authenticated.value) { spaces.value = []; account.value = {}; createOpen.value = false; return }
  loading.value = true
  try {
    const [apps, me] = await Promise.all([requestJson('/projects/'), requestJson('/accounts/me/')])
    spaces.value = apps.rows || []
    account.value = me
    if (!spaces.value.some(p => p.id === selectedProjectId.value)) setSelectedProjectId(spaces.value[0]?.id)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}
async function create() {
  if (creating.value || !name.value.trim()) return
  creating.value = true
  error.value = ''
  try {
    const { token } = await requestJson('/assistant/csrf/')
    await postJson('/projects/', { name: name.value.trim() }, { headers: { 'X-CSRFToken': token } })
    name.value = ''
    createOpen.value = false
    await load()
  } catch (e) { error.value = e.message }
  finally { creating.value = false }
}
provide('erpApps', { apps: spaces, account, loading, reload: load, create: () => { createOpen.value = true } })
watch(authenticated, load, { immediate: true })
</script>

<template>
  <v-app>
    <div v-if="!authReady" class="app-loading"><v-progress-circular indeterminate color="primary" aria-label="正在加载" /></div>
    <v-layout v-else-if="authenticated" class="app-shell">
      <ErpSidebar v-if="isManagement" v-model="navigationOpen" :mobile="smAndDown" />
      <v-main class="workspace has-tools-header" :class="{ 'is-management': isManagement, 'is-home': isHome }">
        <header class="app-tools-header">
          <v-btn v-if="smAndDown && isManagement" icon="mdi-menu" variant="text" aria-label="打开导航" @click="navigationOpen = !navigationOpen" />
          <router-link v-if="!isManagement" to="/home" class="erp-brand"><v-icon icon="mdi-view-grid" color="primary" size="30"/><strong>ERP</strong></router-link>
          <span v-if="isManagement" class="shell-title">后台管理</span>
          <nav v-if="!isHome && !isManagement" class="frontend-nav"><v-btn to="/home" variant="text">首页</v-btn><v-btn to="/tables" variant="text">业务表</v-btn><v-btn to="/dashboard" variant="text">数据看板</v-btn><v-btn to="/ai" variant="text">AI 助手</v-btn></nav>
          <div class="app-tools-actions">
            <v-btn v-if="isManagement" to="/home" variant="text" prepend-icon="mdi-arrow-left">返回前台</v-btn>
            <v-menu>
              <template #activator="{ props }"><v-btn v-bind="props" icon="mdi-palette-outline" variant="text" aria-label="切换主题" title="切换主题" /></template>
              <v-list :selected="[effectiveTheme]" density="compact" aria-label="界面主题"><v-list-item v-for="item in themeItems" :key="item.value" :value="item.value" :title="item.title" @click="changeTheme(item.value)" /></v-list>
            </v-menu>
            <HeaderAccountMenu :account="account" />
          </div>
        </header>
        <div class="workspace-content">
          <v-alert v-if="error" type="error" variant="tonal" closable class="mb-4" @click:close="error = ''">{{ error }}</v-alert>
          <router-view :key="route.path" />
        </div>
      </v-main>
    </v-layout>
    <router-view v-else />
    <v-dialog v-model="createOpen" max-width="480" :persistent="creating">
      <v-card title="创建应用">
        <form @submit.prevent="create">
          <v-card-text><p class="mb-4">由管理员创建应用，用于管理业务表和数据。</p><v-text-field v-model="name" label="应用名称" variant="outlined" hide-details autofocus :disabled="creating" /><v-alert v-if="error" type="error" variant="tonal" class="mt-4">{{ error }}</v-alert></v-card-text>
          <v-card-actions><v-spacer /><v-btn :disabled="creating" @click="createOpen = false">取消</v-btn><v-btn type="submit" color="primary" :loading="creating" :disabled="!name.trim()">创建应用</v-btn></v-card-actions>
        </form>
      </v-card>
    </v-dialog>
  </v-app>
</template>

<style scoped>
/* Layout geometry follows Pipecloud App.vue; colors use its shared theme variables. */
.app-shell { min-height: 100dvh; --app-header-height: 64px; }
.app-loading { min-height: 100dvh; display: grid; place-items: center; }
.workspace { background: var(--soft); }
.workspace.has-tools-header { padding-top: calc(var(--app-header-height) + env(safe-area-inset-top)); }
.workspace.is-management .workspace-content { max-width: 1400px; margin-inline: auto; }
.app-tools-header {
  position: fixed; top: 0; left: var(--v-layout-left, 0px); right: 0; z-index: 1004;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  height: calc(var(--app-header-height) + env(safe-area-inset-top)); padding: env(safe-area-inset-top) 16px 0;
  background: var(--panel); border-bottom: 1px solid var(--line); color: var(--strong);
}
.app-tools-actions { display: flex; align-items: center; gap: 4px; margin-left: auto; }
.erp-brand { display:flex; align-items:center; gap:10px; color:var(--strong); text-decoration:none; font-size:22px; margin-right:24px; }
.shell-title { font-weight:600; }
.frontend-nav { display:flex; flex-wrap:wrap; }
.workspace.is-home .workspace-content { max-width:1800px; margin:auto; padding:28px 40px; }
.workspace-content { padding: 24px; }
@media (max-width: 959px) {
  .app-tools-header { padding-left: 8px; padding-right: 8px; }
  .app-tools-actions { gap: 0; }
  .workspace-content { padding: 14px; }
}
@media (max-width: 600px) {
  .workspace.is-home .workspace-content { padding:16px 12px; }
  .frontend-nav { width:100%; order:3; }
  .app-tools-header:has(.frontend-nav) { height:112px; flex-wrap:wrap; }
  .workspace:has(.frontend-nav) { padding-top:112px; }
  .app-tools-actions .v-btn { width: 34px; height: 34px; }
  .workspace-content { padding: 12px; }
}
</style>


