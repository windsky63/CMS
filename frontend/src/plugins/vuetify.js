import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as labsComponents from 'vuetify/labs/components'
import * as directives from 'vuetify/directives'
import { en, zhHans } from 'vuetify/locale'
import { i18n } from '../i18n'
import { DropdownAwareTooltip, dropdownTooltipDirective } from './dropdownTooltips'

const THEME_STORAGE_KEY = 'pipecloud.uiTheme'
const DEFAULT_THEME = 'pipecloud'
const AVAILABLE_THEMES = new Set(['pipecloud', 'pipecloudGray', 'pipecloudDark', 'managementGray', 'managementDark'])

function readInitialTheme() {
  if (typeof window === 'undefined') return DEFAULT_THEME
  const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)
  return AVAILABLE_THEMES.has(storedTheme) ? storedTheme : DEFAULT_THEME
}

/**
 * UI 框架配置集中在插件层，避免应用入口同时承担主题、组件注册和挂载职责。
 * 主题名称属于持久化协议；修改名称时需要同步迁移 localStorage 中的旧值。
 */
export const vuetify = createVuetify({
  components: {
    ...components,
    ...labsComponents,
    VTooltip: DropdownAwareTooltip,
  },
  directives: { ...directives, Tooltip: dropdownTooltipDirective },
  defaults: {
    VBtn: { rounded: 'sm' },
    VCard: { rounded: 'sm' },
    VTextField: { rounded: 'sm' },
    VSelect: { rounded: 'sm' },
    VDialog: { rounded: 'sm' },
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
    defaultTheme: readInitialTheme(),
    themes: {
      managementGray: {
        dark: false,
        colors: {primary:'#536b85',secondary:'#66778c',surface:'#fafbfc',background:'#edf0f4','on-surface':'#344052',success:'#40816f',warning:'#ad803c',error:'#bd5e65','tool-tutorial':'#64778c','tool-assistant':'#71829a','tool-logs':'#637f86','tool-settings':'#66778c'},
      },
      managementDark: {
        dark: true,
        colors: {primary:'#a7bbcf',secondary:'#9aaec2',surface:'#202a37',background:'#151d27','on-surface':'#d4dce6',success:'#77baa3',warning:'#d1ae78',error:'#d78e96','tool-tutorial':'#9aafc5','tool-assistant':'#a8b4ca','tool-logs':'#8ab2ba','tool-settings':'#9aaec2'},
      },
      pipecloud: {
        dark: false,
        colors: {
          primary: '#2563eb',
          'tool-tutorial': '#2563eb',
          'tool-assistant': '#7c3aed',
          'tool-logs': '#0f766e',
          'tool-settings': '#475569',
          secondary: '#475569',
          success: '#0f9f6e',
          error: '#dc2626',
          warning: '#d97706',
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
          secondary: '#5f6f7d',
          success: '#3c7a63',
          error: '#b65b5b',
          warning: '#9a7440',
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
          surface: '#1f2937',
          background: '#111827',
        },
      },
    },
  },
})
