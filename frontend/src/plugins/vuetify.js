import { createVuetify } from 'vuetify'
import { watch } from 'vue'
import { en, zhHans } from 'vuetify/locale'
import { i18n } from '../i18n'
import { DropdownAwareTooltip, dropdownTooltipDirective } from './dropdownTooltips'

import { workbenchTheme } from '../services/themeSettings'

/**
 * UI 框架配置集中在插件层，避免应用入口同时承担主题、组件注册和挂载职责。
 * 主题名称属于持久化协议；修改名称时需要同步迁移 localStorage 中的旧值。
 */
export const vuetify = createVuetify({
  components: {
    VTooltip: DropdownAwareTooltip,
  },
  directives: { Tooltip: dropdownTooltipDirective },
  defaults: {
    VTextField: { variant: 'outlined', density: 'compact', rounded: 'sm' },
    VSelect: { variant: 'outlined', density: 'compact', rounded: 'sm' },
    VTextarea: { variant: 'outlined', density: 'compact', rounded: 'sm' },
    VAutocomplete: { variant: 'outlined', density: 'compact', rounded: 'sm' },
    VCombobox: { variant: 'outlined', density: 'compact', rounded: 'sm' },
    VBtn: { rounded: 'sm' },
    VCard: { rounded: 'sm' },
    VDialog: { rounded: 'lg', VCard: { rounded: 'lg' } },
    VSheet: { rounded: 'sm' },
    VChip: { rounded: 'm' },
  },
  icons: {
    defaultSet: 'mdi',
  },
  locale: {
    locale: i18n.global.locale.value === 'zh-CN' ? 'zhHans' : 'en',
    fallback: 'en',
    messages: { en, zhHans },
  },
  theme: {
    defaultTheme: workbenchTheme.value,
    themes: {
      pipecloud: {
        dark: false,
        colors: {
          primary: '#2563eb',
          'tool-tutorial': '#2563eb',
          'tool-assistant': '#7c3aed',
          'tool-logs': '#0f766e',
          'tool-settings': '#475569',
          secondary: '#475569',
          success: '#07734f',
          error: '#c52222',
          warning: '#965300',
          info: '#0369a1',
          'on-primary': '#ffffff',
          'on-secondary': '#ffffff',
          'on-success': '#ffffff',
          'on-error': '#ffffff',
          'on-warning': '#ffffff',
          'on-info': '#ffffff',
          surface: '#ffffff',
          background: '#f4f7fb',
        },
      },
      pipecloudGray: {
        dark: false,
        colors: {
          primary: '#3f6b8f',
          'tool-tutorial': '#3f6b8f',
          'tool-assistant': '#705a98',
          'tool-logs': '#39766f',
          'tool-settings': '#5f6f7d',
          secondary: '#526471',
          success: '#326850',
          error: '#a04444',
          warning: '#805a27',
          info: '#3b627e',
          'on-primary': '#ffffff',
          'on-secondary': '#ffffff',
          'on-success': '#ffffff',
          'on-error': '#ffffff',
          'on-warning': '#ffffff',
          'on-info': '#ffffff',
          surface: '#eef1f4',
          background: '#dfe5ea',
        },
      },
      pipecloudDark: {
        dark: true,
        colors: {
          primary: '#60a5fa',
          'tool-tutorial': '#93c5fd',
          'tool-assistant': '#c4b5fd',
          'tool-logs': '#5eead4',
          'tool-settings': '#cbd5e1',
          secondary: '#94a3b8',
          success: '#34d399',
          error: '#f87171',
          warning: '#fbbf24',
          info: '#7dd3fc',
          'on-primary': '#0b1c33',
          'on-secondary': '#142033',
          'on-success': '#052019',
          'on-error': '#3f0a0a',
          'on-warning': '#321d04',
          'on-info': '#082f49',
          surface: '#1f2937',
          background: '#111827',
        },
      },
    },
  },
})
watch(i18n.global.locale, locale => { vuetify.locale.current.value = locale === 'zh-CN' ? 'zhHans' : 'en' }, { immediate: true })
