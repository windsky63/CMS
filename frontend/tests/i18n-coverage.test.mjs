import test from 'node:test'
import assert from 'node:assert/strict'
import 'vue'
import 'vue-i18n'
import { readdir, readFile } from 'node:fs/promises'
import { parse } from '@vue/compiler-sfc'
import { baseParse } from '@vue/compiler-dom'
import { parseExpression } from '@babel/parser'
import { uiEnglish } from '../src/platform/i18n/catalog.js'
import { lessons } from '../src/plugins/tutorials/lessons.js'

const chinese = /[\u3400-\u9fff]/
async function* components(directory = new URL('../src/', import.meta.url)) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = new URL(entry.name + (entry.isDirectory() ? '/' : ''), directory)
    if (entry.isDirectory()) yield* components(path)
    else if (entry.name.endsWith('.vue')) yield path
  }
}

test('visible static UI copy and translated literals have English entries', async () => {
  const issues = []
  const attributes = new Set(['label', 'title', 'placeholder', 'hint', 'text', 'subtitle', 'aria-label', 'description', 'input-title', 'submit-label', 'no-data-text'])
  function expression(value, file) {
    let ast
    try { ast = parseExpression(value) } catch { return }
    function visit(node) {
      if (!node || typeof node !== 'object') return
      if (node.type === 'CallExpression' && node.callee?.name === '$label' && node.arguments[0]?.type === 'StringLiteral') {
        const text = node.arguments[0].value
        if (chinese.test(text) && !Object.hasOwn(uiEnglish, text)) issues.push(`${file}: missing ${text}`)
      }
      for (const [key, value] of Object.entries(node)) {
        if (['loc', 'extra'].includes(key)) continue
        if (Array.isArray(value)) value.forEach(visit)
        else if (value && typeof value === 'object') visit(value)
      }
    }
    visit(ast)
  }
  for await (const file of components()) {
    const { descriptor, errors } = parse(await readFile(file, 'utf8'))
    assert.deepEqual(errors, [], file.pathname)
    if (!descriptor.template) continue
    function visit(node) {
      if (node.type === 2 && chinese.test(node.content)) issues.push(`${file.pathname}: raw text ${node.content.trim()}`)
      if (node.type === 5) expression(node.content.content, file.pathname)
      if (node.type === 1) for (const attr of node.props) {
        if (attr.type === 6 && attributes.has(attr.name) && chinese.test(attr.value?.content || '')) issues.push(`${file.pathname}: raw ${attr.name}`)
        if (attr.type === 7 && attr.exp) expression(attr.exp.content, file.pathname)
      }
      for (const child of node.children || []) visit(child)
    }
    visit(baseParse(descriptor.template.content))
  }
  assert.deepEqual(issues, [])
})

test('all tutorial lesson titles and instructions are translated', () => {
  for (const lesson of lessons) for (const text of [lesson.title, ...lesson.steps.flatMap(step => [step.title, step.text])]) {
    assert.ok(Object.hasOwn(uiEnglish, text), text)
    assert.equal(chinese.test(uiEnglish[text]), false, text)
  }
})

test('language switching translates UI options while preserving identifiers and business data', async () => {
  const values = new Map()
  globalThis.window = { localStorage: { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) } }
  globalThis.document = { documentElement: { lang: '' } }
  const { setLanguage, translateUi, translateOptions } = await import('../src/i18n.js')
  try {
    const options = [{ title: '永久密钥', value: 'permanent' }, { title: '临时密钥', value: 'temporary' }]
    setLanguage('en-US')
    assert.equal(translateUi('新对话'), 'New chat')
    assert.equal(translateUi('参考资料（{count}）', { count: 3 }), 'References (3)')
    assert.deepEqual(translateOptions(options), [{ title: 'Permanent key', value: 'permanent' }, { title: 'Temporary key', value: 'temporary' }])
    assert.equal(translateUi('Business data stays 中文'), 'Business data stays 中文')
    assert.equal(translateUi('toString'), 'toString')
    setLanguage('zh-CN')
    assert.equal(translateUi('新对话'), '新对话')
    assert.deepEqual(translateOptions(options), options)
    assert.equal(document.documentElement.lang, 'zh-CN')
  } finally { delete globalThis.window; delete globalThis.document }
})
