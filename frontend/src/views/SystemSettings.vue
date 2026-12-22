<script setup>
import { computed, inject, ref } from 'vue'
import PageHeader from '../components/PageHeader.vue'
import { workbenchTheme, managementTheme, themeOptions, setTheme, resetThemeSettings } from '../services/themeSettings'
import { tooltipsEnabled, setTooltipsEnabled, resetInterfaceSettings } from '../services/interfaceSettings'
import { settingsExtensions } from '../platform/plugins/registry'
import { isPluginEnabled } from '../platform/applications'

const resetOpen = ref(false)
const resetting = ref(false), error = ref('')
const { apps } = inject('erpApps')
const panels = computed(() => settingsExtensions.value.filter(panel => !panel.applicationPlugin || apps.value.some(app => isPluginEnabled(app, panel.applicationPlugin))))
const managementOptions = [{ title: '跟随前台', value: 'shared' }, ...themeOptions]
async function restoreDefaults() {
  resetting.value = true; error.value = ''
  try {
    for (const panel of panels.value) await panel.reset?.()
    resetThemeSettings(); resetInterfaceSettings()
    resetOpen.value = false
  } catch (cause) { error.value = cause.message }
  finally { resetting.value = false }
}
</script>

<template>
  <div class="system-settings">
    <PageHeader title="系统设置">
      <template #actions>
        <v-btn to="/home" variant="text" prepend-icon="mdi-arrow-left">返回首页</v-btn>
        <v-btn variant="tonal" color="error" prepend-icon="mdi-restore" @click="resetOpen=true">恢复默认</v-btn>
      </template>
    </PageHeader>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{error}}</v-alert>
    <v-card class="settings-section" elevation="0">
      <div class="settings-section-head">
        <v-icon icon="mdi-palette-outline" color="primary"/>
        <div><h2>界面外观</h2><p>设置立即生效，并保存在当前浏览器。</p></div>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="workbench-theme">前台主题</label><p>用于首页、表单应用和业务界面。</p></div>
        <v-select id="workbench-theme" :model-value="workbenchTheme" :items="themeOptions" label="前台主题" aria-label="前台主题" hide-details @update:model-value="value=>setTheme(value)"/>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="management-theme">后台主题</label><p>用于后台管理，可独立设置或跟随前台。</p></div>
        <v-select id="management-theme" :model-value="managementTheme" :items="managementOptions" label="后台主题" aria-label="后台主题" hide-details @update:model-value="value=>setTheme(value,true)"/>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="interface-tooltips">悬浮提示</label><p>显示菜单完整名称和按钮功能提示。</p></div>
        <v-switch id="interface-tooltips" :model-value="tooltipsEnabled" label="启用悬浮提示" color="primary" hide-details @update:model-value="setTooltipsEnabled"/>
      </div>
    </v-card>
    <section v-for="panel in panels" :id="`settings-${panel.plugin}`" :key="panel.id" class="plugin-settings"><component :is="panel.component"/></section>
    <v-dialog v-model="resetOpen" max-width="420" :persistent="resetting">
      <v-card title="恢复默认设置">
        <v-card-text>将恢复主题、悬浮提示及本页业务界面偏好的默认设置，仅影响当前浏览器。</v-card-text>
        <v-card-actions><v-spacer/><v-btn :disabled="resetting" @click="resetOpen=false">取消</v-btn><v-btn color="primary" :loading="resetting" @click="restoreDefaults">确认恢复</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.system-settings{max-width:1000px;margin:0 auto;color:var(--text)}
.plugin-settings{margin-top:24px;scroll-margin-top:84px}
.settings-section{padding:24px;border:1px solid var(--line);border-radius:10px;background:var(--panel)}
.settings-section-head{display:flex;align-items:center;gap:12px;margin-bottom:8px}
.settings-section-head h2{font-size:17px;margin:0}.settings-section-head p,.settings-label p{font-size:13px;color:var(--muted);margin:6px 0 0;line-height:1.6}
.settings-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,300px);gap:24px;align-items:center;padding:24px 0;border-bottom:1px solid var(--line)}
.settings-row:last-child{border-bottom:0;padding-bottom:4px}.settings-label label{font-size:14px;font-weight:600}
@media(max-width:600px){.settings-section{padding:18px}.settings-row{grid-template-columns:minmax(0,1fr);gap:14px;padding:20px 0}}
</style>
