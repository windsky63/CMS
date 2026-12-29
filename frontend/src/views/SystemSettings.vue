<script setup>
import { computed, inject, ref } from 'vue'
import { language, languageOptions, setLanguage, resetLanguage, t } from '../i18n'
import PageHeader from '../components/PageHeader.vue'
import { workbenchTheme, managementTheme, themeOptions, setTheme, resetThemeSettings } from '../services/themeSettings'
import { tooltipsEnabled, setTooltipsEnabled, resetInterfaceSettings } from '../services/interfaceSettings'
import { settingsExtensions } from '../platform/plugins/registry'
import { isPluginEnabled } from '../platform/applications'

const resetOpen = ref(false)
const resetting = ref(false), error = ref('')
const { apps } = inject('erpApps')
const panels = computed(() => settingsExtensions.value.filter(panel => !panel.applicationPlugin || apps.value.some(app => isPluginEnabled(app, panel.applicationPlugin))))
const localizedThemes = computed(() => themeOptions.map(item => ({ ...item, title: t(({pipecloud:'themeLight',pipecloudGray:'themeGray',pipecloudDark:'themeDark'})[item.value]) })))
const managementOptions = computed(() => [{title:t('themeShared'),value:'shared'},...localizedThemes.value])
async function restoreDefaults() {
  resetting.value = true; error.value = ''
  try {
    for (const panel of panels.value) await panel.reset?.()
    resetThemeSettings(); resetInterfaceSettings(); resetLanguage()
    resetOpen.value = false
  } catch (cause) { error.value = cause.message }
  finally { resetting.value = false }
}
</script>

<template>
  <div class="system-settings">
    <PageHeader :title="t('platformSettings')">
      <template #actions>
        <v-btn to="/home" variant="text" prepend-icon="mdi-arrow-left">{{ t('returnHome') }}</v-btn>
        <v-btn variant="tonal" color="error" prepend-icon="mdi-restore" @click="error='';resetOpen=true">{{ t('restoreDefaults') }}</v-btn>
      </template>
    </PageHeader>
    <v-card class="settings-section language-settings" elevation="0"><div class="settings-section-head"><v-icon icon="mdi-translate" color="primary"/><div><h2>{{ t('platformLanguage') }}</h2><p>{{ t('languageHint') }}</p></div></div><div class="language-control"><v-select id="platform-language" :model-value="language" :items="languageOptions" :label="t('platformLanguage')" :aria-label="t('platformLanguage')" hide-details @update:model-value="setLanguage"/></div></v-card>
    <v-card class="settings-section" elevation="0">
      <div class="settings-section-head">
        <v-icon icon="mdi-palette-outline" color="primary"/>
        <div><h2>{{ t('appearance') }}</h2><p>{{ t('appearanceHint') }}</p></div>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="workbench-theme">{{ t('workbenchTheme') }}</label><p>{{ t('workbenchThemeHint') }}</p></div>
        <v-select data-tour="workbench-theme" id="workbench-theme" :model-value="workbenchTheme" :items="localizedThemes" :label="t('workbenchTheme')" :aria-label="t('workbenchTheme')" hide-details @update:model-value="value=>setTheme(value)"/>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="management-theme">{{ t('managementTheme') }}</label><p>{{ t('managementThemeHint') }}</p></div>
        <v-select id="management-theme" :model-value="managementTheme" :items="managementOptions" :label="t('managementTheme')" :aria-label="t('managementTheme')" hide-details @update:model-value="value=>setTheme(value,true)"/>
      </div>
      <div class="settings-row">
        <div class="settings-label"><label for="interface-tooltips">{{ t('interfaceTooltips') }}</label><p>{{ t('tooltipHint') }}</p></div>
        <v-switch data-tour="toggle-tooltips" id="interface-tooltips" :model-value="tooltipsEnabled" :label="t('enableTooltips')" color="primary" hide-details @update:model-value="setTooltipsEnabled"/>
      </div>
    </v-card>
    <section v-for="panel in panels" :id="`settings-${panel.plugin}`" :key="panel.id" class="plugin-settings"><component :is="panel.component"/></section>
    <v-dialog v-model="resetOpen" max-width="420" :persistent="resetting">
      <v-card :title="t('restoreDialog')">
        <v-card-text>{{ t('resetHint') }}</v-card-text>
        <v-alert v-if="error" role="alert" type="error" variant="tonal" class="mx-5">{{$label(error)}}</v-alert>
        <v-card-actions><v-spacer/><v-btn :disabled="resetting" @click="resetOpen=false">{{ t('cancelAction') }}</v-btn><v-btn color="primary" :loading="resetting" @click="restoreDefaults">{{ t('confirmReset') }}</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.system-settings{max-width:1000px;margin:0 auto;color:var(--text)}
.language-settings{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,300px);align-items:center;gap:20px;margin-bottom:16px}
.language-settings .settings-section-head{margin:0}
.language-control,.settings-row>*{min-width:0}
.plugin-settings{margin-top:16px;scroll-margin-top:84px}
.settings-section{padding:18px 22px;border:1px solid var(--line);border-radius:10px;background:var(--panel)}
.settings-section-head{display:flex;align-items:center;gap:12px;margin-bottom:8px}
.settings-section-head h2{font-size:17px;margin:0}.settings-section-head p,.settings-label p{font-size:13px;color:var(--muted);margin:6px 0 0;line-height:1.6}
.settings-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,300px);gap:24px;align-items:center;padding:14px 0;border-bottom:1px solid var(--line)}
.settings-row:last-child{border-bottom:0;padding-bottom:4px}.settings-label label{font-size:14px;font-weight:600}
@media(max-width:600px){.language-settings{grid-template-columns:minmax(0,1fr);gap:12px}.settings-section{padding:16px}.settings-row{grid-template-columns:minmax(0,1fr);gap:10px;padding:14px 0}}
</style>
