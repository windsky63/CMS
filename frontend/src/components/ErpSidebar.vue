<script setup>
import {computed,inject} from 'vue'
import { t, translateLabel } from '../i18n'
import {useRoute} from 'vue-router'
import MenuLabel from './MenuLabel.vue'
import {managementLinks} from '../platform/plugins/registry'
const props=defineProps({mobile:Boolean,modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const route=useRoute()
const {apps,account}=inject('erpApps')
const admin=computed(()=>Boolean(account.value.admin))
const canManageApplications=computed(()=>admin.value||apps.value.some(app=>app.permissions?.some(code=>['project.edit','project.delete'].includes(code))))
const items=computed(()=>[
  {title:'账号设置',to:'/management',icon:'mdi-account-circle-outline'},
  {title:'文件中心',to:'/management/files',icon:'mdi-folder-outline'},
  {title:'任务中心',to:'/management/tasks',icon:'mdi-progress-clock'},
  {title:'组织与字典',to:'/management/directory',icon:'mdi-account-group-outline'},
  ...(canManageApplications.value?[{title:'应用管理',to:'/management/apps',icon:'mdi-apps'}]:[]),
  ...(admin.value?[
    {title:"\u63d2\u4ef6\u7ba1\u7406",to:"/management/plugins",icon:"mdi-puzzle-outline"},
    {title:'用户管理',to:'/management/users',icon:'mdi-account-multiple-outline'},
    {title:'应用权限',to:'/management/permissions',icon:'mdi-shield-account-outline'},
    {title:'角色与权限',to:'/management/roles',icon:'mdi-shield-key-outline'},
  ]:[]),
  ...managementLinks.value.filter(item=>!item.adminOnly||admin.value),
])
const navigationItems = computed(() => items.value.map(item => ({
  title: translateLabel(item.title),
  value: item.to,
  props: { to: item.to, exact: true, title: translateLabel(item.title), value: item.to, prependIcon: item.icon },
})))
const activeMenu = computed(() => route.path)
</script>
<template>
  <v-navigation-drawer :permanent="!mobile" :temporary="mobile" :model-value="mobile?modelValue:true" width="220" class="management-sidebar" @update:model-value="emit('update:modelValue',$event)">
    <div class="management-brand"><v-btn to="/home" icon="mdi-arrow-left" variant="text" size="small" :aria-label="$label(&quot;返回前台&quot;)" v-tooltip:bottom="$label('返回前台')"/><div><strong>CMS</strong><small>{{ t('management') }}</small></div></div>
    <v-treeview :items="navigationItems" :activated="[activeMenu]" color="primary" density="compact" item-children="children" item-props="props" item-title="title" item-value="value" hide-actions open-on-click slim class="side-menu pipecloud-navigation">
      <template #item="{props}">
        <v-list-item v-bind="props" class="tree-root-item" :prepend-icon="props.prependIcon" :title="props.title" @click="emit('update:modelValue',false)"><template #title><MenuLabel :text="props.title"/></template></v-list-item>
      </template>
    </v-treeview>
  </v-navigation-drawer>
</template>
<style scoped>
.management-sidebar { border-right: 1px solid var(--sidebar-border); background: var(--sidebar-bg); color: var(--sidebar-text); box-shadow: var(--sidebar-shadow); }
.management-brand { display: flex; align-items: center; gap: 10px; height: calc(var(--app-header-height) + env(safe-area-inset-top)); padding: env(safe-area-inset-top) 14px 0; flex-shrink:0; border-bottom: 1px solid var(--sidebar-border); background: var(--sidebar-surface); }
.management-brand div { display: grid; gap: 4px; }.management-brand strong { font-size: 18px; line-height: 1.15; }.management-brand small { color: var(--sidebar-muted); font-size: 12px; }
.management-sidebar :deep(.v-list) { padding: 10px 8px; background: transparent; }
 .management-pipe-mark { display: inline-block; width: 30px; height: 18px; border: 3px solid var(--sidebar-brand-mark); border-radius: 10px; box-shadow: inset 0 0 0 3px var(--sidebar-surface); flex-shrink: 0; }
.management-sidebar :deep(.v-navigation-drawer__content) { --scrollbar-width: 6px; display:flex; flex-direction:column; overflow:hidden; }
.management-sidebar :deep(.side-menu) { flex:1; min-height:0; overflow-y:auto; }
</style>


