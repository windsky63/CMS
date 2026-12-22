<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from '../routing.js'
import { useApplication } from '../../../../platform/applications'
import { enabledPlugins } from '../../../../platform/plugins/registry'
import {
  isNavigationRouteVisible,
  navigationVisibility,
  sidebarCollapsed,
  summary,
  t,
} from '../services/pipecloudState'
import { localizedLibraryTitle, localizedModuleTitle } from '../services/navigationLabels'
import { libraries } from '../services/weldLibraryState'
import { notifyProjectRequired, selectedProjectId } from '../../../../services/projectState'

const { hasPermission } = useApplication()
const route = useRoute()
const dashboardMenus = [{title:'总览',icon:'mdi-chart-box-outline',to:'/dashboard',value:'/dashboard-overview'}]
const showDashboard = computed(() => navigationVisibility.value.dataDashboard && enabledPlugins.value.includes('dashboard') && hasPermission('dashboard.view'))
const props = defineProps({
  modelValue: {
    type: Boolean,
    default: false,
  },
  mobile: {
    type: Boolean,
    default: false,
  },
  mobileHeaderVisible: {
    type: Boolean,
    default: true,
  },
})
const emit = defineEmits(['update:modelValue'])
const effectiveCollapsed = computed(() => sidebarCollapsed.value)

const moduleIcons = {
  initialization: 'mdi-file-document-outline',
  arrival: 'mdi-truck-outline',
  antiCorrosion: 'mdi-package-variant-closed',
  cutting: 'mdi-saw-blade',
  welding: 'mdi-tools',
  schedule: 'mdi-calendar-sync',
}

const planMenus = computed(() => [
  { key: 'anti-corrosion', name: t('antiCorrosion'), icon: 'mdi-package-variant-closed' },
  { key: 'cutting', name: t('cutting'), icon: 'mdi-saw-blade' },
  { key: 'welding', name: t('welding'), icon: 'mdi-tools' },
  { key: 'gantt', name: t('gantt'), icon: 'mdi-calendar-week' },
])

const prefabModules = computed(() => {
  return summary.value.modules
    .filter((module) => isNavigationRouteVisible(`/pipecloud/prefab/${module.key}`))
    .map((module) => ({
      ...module,
      name: localizedModuleTitle(module),
    }))
})

const visiblePlanMenus = computed(() => {
  return planMenus.value.filter((plan) => isNavigationRouteVisible(`/pipecloud/plans/${plan.key}`))
})

const visibleLibraries = computed(() => {
  return [...(hasPermission('form.design')?[{ key: 'table-builder', name: t('tableBuilder') }]:[]), ...libraries.value]
    .filter((library) => isNavigationRouteVisible(`/pipecloud/libraries/${library.key}`))
    .map((library) => ({
      ...library,
      name: localizedLibraryTitle(library),
    }))
})

function openLibraryWhenProjectSelected(event) {
  if (selectedProjectId.value) return
  event?.preventDefault?.()
  event?.stopPropagation?.()
  notifyProjectRequired()
}

function libraryNavigationProps(library) {
  const route = `/pipecloud/libraries/${library.key}`
  return {
    to: selectedProjectId.value ? route : undefined,
    onClick: openLibraryWhenProjectSelected,
    prependIcon: 'mdi-file-document-outline',
    title: library.name,
    value: route,
  }
}

const fileMenus = computed(() => [
  {
    name: t('fileParser'),
    icon: 'mdi-file-search-outline',
    to: '/pipecloud/files/parser',
    value: '/pipecloud/files/parser',
  },
  {
    name: t('batchFileExport'),
    icon: 'mdi-folder-zip-outline',
    to: '/pipecloud/files/export',
    value: '/pipecloud/files/export',
  },
])

const activeMenu = computed(() => {
  if (route.path.startsWith('/accounts')) return '/accounts'
  if (route.name === 'spool-check' || route.path.startsWith('/pipecloud/spool-check')) return '/pipecloud/spool-check'
  if (route.path.startsWith('/pipecloud/files/export')) return '/pipecloud/files/export'
  if (route.path.startsWith('/pipecloud/files/parser') || route.path.startsWith('/pipecloud/parser')) return '/pipecloud/files/parser'
  if (route.name === 'prefab-factory' || route.path.startsWith('/pipecloud/factory')) return '/pipecloud/factory'
  if (route.name === 'prefab-home') return '/pipecloud/home'
  if (route.name === 'data-dashboard-page') return `/dashboard/${route.params.pageId}`
  if (route.name === 'data-dashboard') return '/dashboard'
  if (route.name === 'plan-viewer') return `/pipecloud/plans/${route.params.planKey}`
  if (route.name === 'prefab-module') return `/pipecloud/prefab/${route.params.moduleKey}`
  if (route.name === 'weld-library') return `/pipecloud/libraries/${route.params.libraryKey}`
  return '/pipecloud/prefab/initialization'
})

const openedMenuGroups = ref(route.path.startsWith('/dashboard') ? ['/dashboard'] : [])

const directNavigationItems = computed(() => [
  navigationVisibility.value.home && isNavigationRouteVisible('/pipecloud/home') && {
    title: t('prefabHome'),
    value: '/pipecloud/home',
    props: {
      to: '/pipecloud/home',
      prependIcon: 'mdi-view-dashboard-outline',
      title: t('prefabHome'),
      value: '/pipecloud/home',
    },
  },
  !props.mobile && navigationVisibility.value.spoolCheck && isNavigationRouteVisible('/pipecloud/spool-check') && {
    title: t('spoolCheck'),
    value: '/pipecloud/spool-check',
    props: {
      to: '/pipecloud/spool-check',
      prependIcon: 'mdi-source-branch-check',
      title: t('spoolCheck'),
      value: '/pipecloud/spool-check',
    },
  },
  !props.mobile && navigationVisibility.value.factory && isNavigationRouteVisible('/pipecloud/factory') && {
    title: t('prefabFactory'),
    value: '/pipecloud/factory',
    props: {
      to: '/pipecloud/factory',
      prependIcon: 'mdi-factory',
      title: t('prefabFactory'),
      value: '/pipecloud/factory',
    },
  },
].filter(Boolean))

const railMenus = computed(() => [
  showDashboard.value && { key:'dashboard',title:t('dataDashboard'),icon:'mdi-chart-box-outline',items:dashboardMenus },
  navigationVisibility.value.parser && {
    key: 'files',
    title: t('files'),
    icon: 'mdi-folder-multiple-outline',
    items: fileMenus.value.map((item) => ({
      ...item,
      title: item.name,
    })),
  },
  navigationVisibility.value.prefab && {
    key: 'prefab',
    title: t('prefab'),
    icon: 'mdi-folder-open-outline',
    items: prefabModules.value.map((module) => ({
      title: module.name,
      icon: moduleIcons[module.key] || 'mdi-folder-outline',
      to: `/pipecloud/prefab/${module.key}`,
      value: `/pipecloud/prefab/${module.key}`,
    })),
  },
  navigationVisibility.value.plans && {
    key: 'plans',
    title: t('plans'),
    icon: 'mdi-calendar-month-outline',
    items: visiblePlanMenus.value.map((plan) => ({
      title: plan.name,
      icon: plan.icon,
      to: `/pipecloud/plans/${plan.key}`,
      value: `/pipecloud/plans/${plan.key}`,
    })),
  },
  navigationVisibility.value.weldLibraries && {
    key: 'libraries',
    title: t('weldLibraries'),
    icon: 'mdi-table-large',
    items: visibleLibraries.value.map((library) => ({
      title: library.name,
      icon: 'mdi-file-document-outline',
      to: selectedProjectId.value ? `/pipecloud/libraries/${library.key}` : undefined,
      onClick: openLibraryWhenProjectSelected,
      value: `/pipecloud/libraries/${library.key}`,
    })),
  },
].filter(Boolean))

const navigationTreeItems = computed(() => [
  ...directNavigationItems.value.filter(item => item.value === '/pipecloud/home'),
  showDashboard.value && {title:t('dataDashboard'),value:'/dashboard',props:{title:t('dataDashboard'),value:'/dashboard',prependIcon:'mdi-chart-box-outline'},children:dashboardMenus.map(item=>({title:item.title,value:item.value,props:{to:item.to,title:item.title,value:item.value,prependIcon:item.icon}}))},
  ...directNavigationItems.value.filter(item => item.value !== '/pipecloud/home'),
  navigationVisibility.value.parser && {
    title: t('files'),
    value: '/pipecloud/files',
    props: {
      prependIcon: 'mdi-folder-multiple-outline',
      title: t('files'),
      value: '/pipecloud/files',
    },
    children: fileMenus.value.map((item) => ({
      title: item.name,
      value: item.value,
      props: {
        to: item.to,
        prependIcon: item.icon,
        title: item.name,
        value: item.value,
      },
    })),
  },
  navigationVisibility.value.prefab && {
    title: t('prefab'),
    value: '/pipecloud/prefab',
    props: {
      prependIcon: 'mdi-folder-open-outline',
      title: t('prefab'),
      value: '/pipecloud/prefab',
    },
    children: prefabModules.value.map((module) => ({
      title: module.name,
      value: `/pipecloud/prefab/${module.key}`,
      props: {
        to: `/pipecloud/prefab/${module.key}`,
        prependIcon: moduleIcons[module.key] || 'mdi-folder-outline',
        title: module.name,
        value: `/pipecloud/prefab/${module.key}`,
      },
    })),
  },
  navigationVisibility.value.plans && {
    title: t('plans'),
    value: '/pipecloud/plans',
    props: {
      prependIcon: 'mdi-calendar-month-outline',
      title: t('plans'),
      value: '/pipecloud/plans',
    },
    children: visiblePlanMenus.value.map((plan) => ({
      title: plan.name,
      value: `/pipecloud/plans/${plan.key}`,
      props: {
        to: `/pipecloud/plans/${plan.key}`,
        prependIcon: plan.icon,
        title: plan.name,
        value: `/pipecloud/plans/${plan.key}`,
      },
    })),
  },
  navigationVisibility.value.weldLibraries && {
    title: t('weldLibraries'),
    value: '/pipecloud/libraries',
    props: {
      prependIcon: 'mdi-table-large',
      title: t('weldLibraries'),
      value: '/pipecloud/libraries',
    },
    children: visibleLibraries.value.map((library) => ({
      title: library.name,
      value: `/pipecloud/libraries/${library.key}`,
      props: libraryNavigationProps(library),
    })),
  },
].filter(Boolean))

function callTreeHeaderToggle(handler, event) {
  event.stopPropagation()
  if (Array.isArray(handler)) {
    handler.forEach((fn) => fn?.(event))
    return
  }
  handler?.(event)
}

function isPrimaryTreeLeaf(value) {
  return directNavigationItems.value.some((item) => item.value === value)
}

watch(sidebarCollapsed, (collapsed) => {
  if (collapsed) {
    openedMenuGroups.value = []
  }
})

watch(() => route.fullPath, () => {
  if (route.path.startsWith('/dashboard') && !openedMenuGroups.value.includes('/dashboard')) openedMenuGroups.value.push('/dashboard')
  if (props.mobile) emit('update:modelValue', false)
})
</script>

<template>
  <v-navigation-drawer
    :permanent="!mobile"
    :temporary="mobile"
    :model-value="mobile ? modelValue : true"
    :rail="effectiveCollapsed"
    :width="mobile ? 280 : 220"
    :rail-width="72"
    :class="[
      'sidebar',
      {
        'is-collapsed': effectiveCollapsed,
        'is-mobile': mobile,
        'has-mobile-header': mobile && mobileHeaderVisible,
      },
    ]"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="brand">
      <v-btn to="/home" icon="mdi-arrow-left" variant="text" size="small" aria-label="返回首页" title="返回首页"/>
      <div v-if="!effectiveCollapsed">
        <strong>PipeCloud</strong>
        <small>{{ t('appSubtitle') }}</small>
      </div>
    </div>

    <v-treeview
      v-if="!effectiveCollapsed"
      v-model:opened="openedMenuGroups"
      :activated="[activeMenu]"
      :items="navigationTreeItems"
      activatable
      color="primary"
      density="compact"
      item-children="children"
      item-props="props"
      item-title="title"
      item-value="value"
      hide-actions
      open-on-click
      slim
      class="side-menu pipecloud-navigation"
    >
      <template #header="{ props }">
        <v-list-item
          v-bind="props"
          class="tree-root-item"
          :prepend-icon="props.prependIcon"
          :title="props.title"
        >
          <template #append>
            <v-icon
              class="tree-root-toggle-icon"
              :icon="props.ariaExpanded ? 'mdi-chevron-down' : 'mdi-chevron-right'"
              size="18"
              @click.stop="callTreeHeaderToggle(props.onToggleExpand, $event)"
            />
          </template>
        </v-list-item>
      </template>

      <template #item="{ props, item }">
        <v-list-item
          v-bind="props"
          :class="isPrimaryTreeLeaf(item.value) ? 'tree-root-item' : 'tree-child-item'"
          :prepend-icon="props.prependIcon"
          :title="props.title"
        />
      </template>
    </v-treeview>

    <v-list v-else :selected="[activeMenu]" bg-color="transparent" class="rail-menu" density="compact" nav>
      <v-tooltip
        v-for="item in directNavigationItems"
        :key="item.value"
        location="end"
        open-delay="120"
      >
        <template #activator="{ props }">
          <v-list-item
            v-bind="props"
            :value="item.value"
            :to="item.props.to"
            :style="{ order: item.value === '/pipecloud/home' ? 0 : 2 }"
            :active="activeMenu === item.value"
            :aria-label="item.title"
            :prepend-icon="item.props.prependIcon"
          />
        </template>
        <span>{{ item.title }}</span>
      </v-tooltip>

      <v-menu
        v-for="menu in railMenus"
        :key="menu.key"
        location="end"
        open-on-hover
        close-delay="80"
      >
        <template #activator="{ props }">
          <v-list-item
            v-bind="props"
            :active="menu.key === 'prefab' ? activeMenu.startsWith('/pipecloud/prefab') : menu.items.some((item) => item.value === activeMenu)"
            :style="{ order: menu.key === 'dashboard' ? 1 : 3 }"
            :aria-label="menu.title"
            :prepend-icon="menu.icon"
          />
        </template>
        <v-card class="rail-flyout" elevation="10">
          <v-list :selected="[activeMenu]" density="compact" nav>
            <v-list-subheader>{{ menu.title }}</v-list-subheader>
            <v-list-item
              v-for="item in menu.items"
              :key="item.value"
              :value="item.value"
              :to="item.to"
              @click="item.onClick"
              :prepend-icon="item.icon"
              :title="item.title"
            />
          </v-list>
        </v-card>
      </v-menu>


    </v-list>
  </v-navigation-drawer>
</template>

<style scoped>
.sidebar {
  border-right: 1px solid var(--sidebar-border);
  background: var(--sidebar-bg);
  box-shadow: var(--sidebar-shadow);
  color: var(--sidebar-text);
  position: fixed !important;
  top: 0 !important;
  height: 100dvh !important;
  max-height: 100dvh !important;
  transition: none;
  overflow: visible !important;
}
.rail-menu { display: flex; flex-direction: column; }
.rail-menu > :deep(.v-list-item) { order: 4; }

.sidebar :deep(.v-navigation-drawer__content) {
  --scrollbar-width: 6px;
  overflow-y: auto;
}

.sidebar :deep(.v-navigation-drawer__content::-webkit-scrollbar) {
  width: 6px;
}

.sidebar.is-collapsed :deep(.v-navigation-drawer__content) {
  overflow: visible;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  height: calc(var(--app-header-height, 64px) + env(safe-area-inset-top));
  padding: env(safe-area-inset-top) 14px 0;
  border-bottom: 1px solid var(--sidebar-border);
  background: var(--sidebar-surface);
}

.sidebar.is-collapsed .brand {
  justify-content: center;
  padding: 0;
}

.brand strong,
.brand small {
  display: block;
}

.brand strong {
  color: var(--sidebar-text);
  font-size: 18px;
  line-height: 1.15;
}

.brand small {
  margin-top: 4px;
  color: var(--sidebar-muted);
  font-size: 12px;
}

.brand > .v-btn { flex-shrink: 0; }

.side-menu {
  border-right: 0;
  padding: 10px 8px;
  color: var(--sidebar-muted);
}

.side-menu :deep(.v-list-item) {
  min-height: 42px;
  margin-bottom: 3px;
  padding-inline: 12px 10px;
  border-radius: 8px;
  color: var(--sidebar-text);
  font-weight: 600;
}

.side-menu :deep(.tree-root-item .v-list-item__prepend),
.side-menu :deep(.tree-child-item .v-list-item__prepend) {
  flex: 0 0 24px;
  align-items: center;
  justify-content: center;
  width: 24px;
  min-width: 24px;
  margin-inline-end: 0;
}

.side-menu :deep(.v-list-item__spacer) {
  width: 10px !important;
}

.side-menu :deep(.tree-root-item .v-list-item__append) {
  margin-inline-start: auto;
  padding-inline-start: 8px;
  color: var(--sidebar-icon);
}

.tree-root-toggle-icon {
  border-radius: 50%;
  cursor: pointer;
}

.tree-root-toggle-icon:hover {
  color: var(--sidebar-active-text);
}

.side-menu :deep(.v-list-item__content) {
  min-width: 0;
}

.side-menu :deep(.v-list-item-title) {
  overflow: hidden;
  font-size: 13px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side-menu :deep(.tree-child-item) {
  padding-inline-start: 38px !important;
  padding-inline-end: 10px !important;
}

.side-menu :deep(.tree-child-item .v-list-item__prepend) {
  flex-basis: 22px;
  width: 22px;
  min-width: 22px;
}

.side-menu :deep(.tree-child-item .v-list-item-title) {
  font-size: 12px;
}

.side-menu :deep(.v-list-item:hover) {
  background: var(--sidebar-hover);
  color: var(--sidebar-text);
}

.side-menu :deep(.v-list-item--active) {
  background: var(--sidebar-active);
  color: var(--sidebar-active-text) !important;
}

.side-menu :deep(.v-list-item--active .v-list-item-title),
.side-menu :deep(.v-list-item--active .v-list-item__content) {
  color: var(--sidebar-active-text) !important;
}

.side-menu :deep(.v-list-item__prepend > .v-icon),
.side-menu :deep(.v-list-item__append > .v-icon) {
  color: var(--sidebar-icon);
  opacity: 1;
}

.side-menu :deep(.v-list-item--active .v-list-item__prepend > .v-icon),
.side-menu :deep(.v-list-item--active .v-list-item__append > .v-icon) {
  color: var(--sidebar-active-text) !important;
}

.side-menu :deep(.v-list-item__overlay),
.side-menu :deep(.v-list-item__underlay) {
  display: none;
}

.rail-menu {
  padding: 10px 12px;
  background: transparent;
}

.rail-menu :deep(.v-list-item) {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  min-width: 48px;
  height: 48px;
  min-height: 48px;
  padding: 0;
  margin-bottom: 6px;
  border-radius: 8px;
  color: var(--sidebar-icon);
}

.rail-menu :deep(.v-list-item:hover),
.rail-menu :deep(.v-list-item--active) {
  background: var(--sidebar-active);
  color: var(--sidebar-active-text) !important;
}

.rail-menu :deep(.v-list-item__prepend) {
  flex: 0 0 24px;
  align-items: center;
  justify-content: center;
  width: 24px;
  min-width: 24px;
  height: 24px;
  margin: 0;
}

.rail-menu :deep(.v-list-item__prepend > .v-icon) {
  color: currentColor;
  opacity: 1;
  margin: 0;
}

.rail-menu :deep(.v-list-item__content),
.rail-menu :deep(.v-list-item__append),
.rail-menu :deep(.v-list-item__spacer) {
  display: none;
}

.rail-flyout {
  width: 220px;
  max-height: 420px;
  overflow: auto;
  border: 1px solid var(--sidebar-border);
  border-radius: 8px;
  background: var(--sidebar-bg);
  box-shadow: 0 18px 42px rgba(15, 23, 42, .16);
}

.rail-flyout :deep(.v-list) {
  background: var(--sidebar-bg);
  color: var(--sidebar-text);
  padding: 8px;
}

.rail-flyout :deep(.v-list-subheader) {
  min-height: 30px;
  padding-inline: 10px;
  color: var(--sidebar-muted);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
}

.rail-flyout :deep(.v-list-item) {
  min-height: 36px;
  border-radius: 7px;
  color: var(--sidebar-text);
  font-size: 13px;
}

.rail-flyout :deep(.v-list-item:hover) {
  background: var(--sidebar-hover);
}

.rail-flyout :deep(.v-list-item--active) {
  background: var(--sidebar-active);
  color: var(--sidebar-active-text);
}

.rail-flyout :deep(.v-list-item__prepend > .v-icon) {
  color: var(--sidebar-icon);
}

.rail-flyout :deep(.v-list-item--active .v-list-item__prepend > .v-icon) {
  color: var(--sidebar-active-text);
}

.sidebar.is-collapsed :deep(.v-list-item__prepend) {
  justify-content: center;
  width: 100%;
}

.sidebar.is-mobile {
  z-index: 1100 !important;
  top: 0 !important;
  height: 100dvh !important;
  max-height: 100dvh !important;
  max-width: 86vw;
  box-shadow: 18px 0 50px rgba(15, 23, 42, .24);
}

.sidebar.is-mobile.has-mobile-header {
  top: calc(var(--app-header-height, 48px) + env(safe-area-inset-top)) !important;
  height: calc(100dvh - var(--app-header-height, 48px) - env(safe-area-inset-top)) !important;
  max-height: calc(100dvh - var(--app-header-height, 48px) - env(safe-area-inset-top)) !important;
}

.sidebar.is-mobile :deep(.v-navigation-drawer__content) {
  overscroll-behavior: contain;
}
</style>
