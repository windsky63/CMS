import test from 'node:test'
import assert from 'node:assert/strict'
import 'vue'
import 'vue-i18n'

test('language preference belongs to the platform and migrates the previous choice', async () => {
  const values = new Map([['pipecloud.language','en-US']])
  globalThis.window = { localStorage: { getItem:key=>values.get(key) || null, setItem:(key,value)=>values.set(key,value), removeItem:key=>values.delete(key) } }
  globalThis.document = { documentElement: { lang:'' } }
  try {
    const { language, i18n, t, setLanguage, resetLanguage } = await import('../src/i18n.js')
    assert.equal(language.value,'en-US')
    assert.equal(document.documentElement.lang,'en-US')
    assert.equal(values.get('erp.language'),'en-US')
    assert.equal(values.has('pipecloud.language'),false)
    assert.equal(t('platformSettings'),'System settings')
    assert.equal(t('prefabHome'),'Prefab Home')
    setLanguage('zh-CN')
    assert.equal(i18n.global.locale.value,'zh-CN')
    assert.equal(t('platformSettings'),'系统设置')
    assert.equal(values.get('erp.language'),'zh-CN')
    setLanguage('unsupported')
    assert.equal(language.value,'zh-CN')
    resetLanguage()
  } finally { delete globalThis.window; delete globalThis.document }
})

test('themes share three options and normalize previously saved management themes', async () => {
  const { themeOptions, normalizeTheme, resolveTheme, themeAppearance } = await import('../src/services/themeSettings.js')
  assert.deepEqual(themeOptions.map(item=>item.title),['明亮','灰色','深色'])
  assert.equal(normalizeTheme('managementGray'),'pipecloudGray')
  assert.equal(normalizeTheme('managementDark'),'pipecloudDark')
  assert.equal(resolveTheme('pipecloudDark','shared',true),'pipecloudDark')
  assert.equal(resolveTheme('pipecloud','pipecloudGray',true),'pipecloudGray')
  assert.deepEqual(themeAppearance('pipecloudGray'),{mode:'gray',palette:'workbench'})
})
