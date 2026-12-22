import { computed, inject, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { requestJson } from '../api/http'
import { selectedProjectId, setSelectedProjectId } from '../services/projectState'

const currentApplication = Symbol('currentApplication')
export const isPluginEnabled = (app, pluginId) => app?.enabled_plugins?.includes(pluginId) || app?.plugin_id === pluginId
export const pluginEntry = (app, pluginId) => app?.plugin_entries?.[pluginId] || (app?.plugin_id === pluginId ? app.entry_path : null)

export function providePluginApplication() {
  const { apps, loading } = inject('erpApps')
  const route = useRoute()
  const router = useRouter()
  const permissions = ref([])
  const ready = ref(false)
  const error = ref('')
  const app = computed(() => {
    const matches = apps.value.filter(item => isPluginEnabled(item, route.meta.plugin) && pluginEntry(item, route.meta.plugin))
    const id = route.query.project_id
    if (id !== undefined) return matches.find(item => String(item.id) === id)
    return matches.find(item => item.id === selectedProjectId.value) || (matches.length === 1 ? matches[0] : null)
  })
  const hasPermission = code => permissions.value.includes(code)
  provide(currentApplication, { app, hasPermission })

  watch([() => app.value?.id, () => route.query.project_id, loading], async ([id, queryId, busy], _, onCleanup) => {
    if (busy) return
    if (!id) {
      ready.value = false
      permissions.value = []
      error.value = '请从 CMS 首页选择有权访问的应用。'
      return
    }
    if (queryId === undefined) {
      await router.replace({ path: route.path, query: { ...route.query, project_id: id }, hash: route.hash })
      return
    }
    if (ready.value && selectedProjectId.value === id) return
    ready.value = false
    error.value = ''
    permissions.value = []
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      const me = await requestJson(`/accounts/me/?project_id=${id}`, { signal: controller.signal })
      if (controller.signal.aborted) return
      setSelectedProjectId(id)
      permissions.value = me.permissions || []
      ready.value = true
    } catch (cause) {
      if (!controller.signal.aborted) error.value = cause.message
    }
  }, { immediate: true })
  return { app, hasPermission, ready, error }
}

export const useApplication = () => inject(currentApplication)
