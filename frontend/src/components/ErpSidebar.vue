<script setup>
import {computed,onMounted,ref} from 'vue'
import {useRoute} from 'vue-router'
import {requestJson} from '../api/http'
const props=defineProps({mobile:Boolean,modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const route=useRoute(),admin=ref(false)
const items=computed(()=>[
  {title:'账号设置',to:'/management',icon:'mdi-account-circle-outline'},
  ...(admin.value?[
    {title:'应用管理',to:'/management/apps',icon:'mdi-apps'},
    {title:'用户管理',to:'/management/users',icon:'mdi-account-multiple-outline'},
    {title:'应用权限',to:'/management/permissions',icon:'mdi-shield-account-outline'},
    {title:'角色与权限',to:'/management/roles',icon:'mdi-shield-key-outline'},
    {title:'管理控制台',to:'/management/console',icon:'mdi-console'},
  ]:[]),
  {title:'返回前台',to:'/home',icon:'mdi-arrow-left'},
])
const navigationItems = computed(() => items.value.map(item => ({
  title: item.title,
  value: item.to,
  props: { to: item.to, exact: true, title: item.title, value: item.to, prependIcon: item.icon },
})))
const activeMenu = computed(() => route.path)
onMounted(async()=>{try{admin.value=(await requestJson('/accounts/me/')).admin}catch{admin.value=false}})
</script>
<template>
  <v-navigation-drawer :permanent="!mobile" :temporary="mobile" :model-value="mobile?modelValue:true" width="220" class="management-sidebar" @update:model-value="emit('update:modelValue',$event)">
    <div class="management-brand"><span class="management-pipe-mark" aria-hidden="true"/><div><strong>ERP</strong><small>后台管理</small></div></div>
    <v-treeview :items="navigationItems" :activated="[activeMenu]" color="primary" density="compact" item-children="children" item-props="props" item-title="title" item-value="value" hide-actions open-on-click slim class="side-menu pipecloud-navigation">
      <template #item="{props}">
        <v-list-item v-bind="props" class="tree-root-item" :prepend-icon="props.prependIcon" :title="props.title" @click="emit('update:modelValue',false)"/>
      </template>
    </v-treeview>
  </v-navigation-drawer>
</template>
<style scoped>
.management-sidebar { border-right: 1px solid var(--sidebar-border); background: var(--sidebar-bg); color: var(--sidebar-text); box-shadow: var(--sidebar-shadow); }
.management-brand { display: flex; align-items: center; gap: 10px; height: 66px; padding: 0 14px; border-bottom: 1px solid var(--sidebar-border); background: var(--sidebar-surface); }
.management-brand div { display: grid; gap: 4px; }.management-brand strong { font-size: 18px; line-height: 1.15; }.management-brand small { color: var(--sidebar-muted); font-size: 12px; }
.management-sidebar :deep(.v-list) { padding: 10px 8px; background: transparent; }
 .management-pipe-mark { display: inline-block; width: 30px; height: 18px; border: 3px solid var(--sidebar-brand-mark); border-radius: 10px; box-shadow: inset 0 0 0 3px var(--sidebar-surface); flex-shrink: 0; }
.management-sidebar :deep(.v-navigation-drawer__content) { --scrollbar-width: 6px; overflow-y: auto; }
</style>


