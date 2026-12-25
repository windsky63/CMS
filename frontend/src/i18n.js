import { computed } from 'vue'
import { createI18n } from 'vue-i18n'
import { messages } from './platform/i18n/messages.js'
import { platformMessages } from './platform/i18n/platformMessages.js'
import { uiEnglish } from './platform/i18n/catalog.js'

export { messages }
export const languageStorageKey = 'erp.language'
export const languageOptions = [{ title: '简体中文', value: 'zh-CN' }, { title: 'English', value: 'en-US' }]
const normalize = value => languageOptions.some(item => item.value === value) ? value : 'zh-CN'
function storedLanguage() {
  if (typeof window === 'undefined') return 'zh-CN'
  const storage = window.localStorage
  const value = normalize(storage.getItem(languageStorageKey) || storage.getItem('pipecloud.language'))
  storage.setItem(languageStorageKey, value)
  storage.removeItem('pipecloud.language')
  return value
}
for (const locale of languageOptions.map(item => item.value)) Object.assign(messages[locale], platformMessages[locale])
export const i18n = createI18n({ legacy: false, locale: storedLanguage(), fallbackLocale: 'zh-CN', messages })
export const language = computed(() => i18n.global.locale.value)
export const t = (...args) => i18n.global.t(...args)
export function setLanguage(value) {
  const locale = normalize(value)
  i18n.global.locale.value = locale
  if (typeof document !== 'undefined') document.documentElement.lang = locale
  if (typeof window !== 'undefined') window.localStorage.setItem(languageStorageKey, locale)
  return locale
}
export const resetLanguage = () => setLanguage('zh-CN')
if (typeof document !== 'undefined') document.documentElement.lang = language.value

export function translateLabel(value) {
  const key = Object.keys(platformMessages['zh-CN']).find(key => platformMessages['zh-CN'][key] === value)
  return key ? t(key) : translateUi(value)
}
export function translateUi(value,params={}){
  if(typeof value!=='string')return value
  const text=language.value==='en-US'&&Object.hasOwn(uiEnglish,value)?uiEnglish[value]:value
  return text.replace(/\{(\w+)\}/g,(match,key)=>Object.hasOwn(params,key)?String(params[key]):match)
}
const optionCache=new WeakMap()
export function translateOptions(items){
  if(!Array.isArray(items))return items
  const locale=language.value
  let cache=optionCache.get(items)
  if(!cache){cache=new Map();optionCache.set(items,cache)}
  if(!cache.has(locale))cache.set(locale,items.map(item=>typeof item==='object'?{...item,title:translateUi(item.title),...(item.label?{label:translateUi(item.label)}:{})}:item))
  return cache.get(locale)
}
