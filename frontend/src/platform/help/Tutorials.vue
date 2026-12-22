<script setup>
import { computed, inject, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDisplay } from 'vuetify'
import { helpTopics } from '../plugins/registry'

const props = defineProps({ pluginId: { type: String, required: true } })
const { account } = inject('erpApps')
const route = useRoute(), router = useRouter(), { smAndDown } = useDisplay()
const opened = ref(false), selectedId = ref(null), search = ref(''), completed = ref([]), error = ref('')
const key = computed(() => `erp.tutorials.${account.value.username || 'anonymous'}.${props.pluginId}`)
const allTopics = computed(() => helpTopics.value.filter(topic => topic.id.startsWith(`${props.pluginId}.`)))
const topics = computed(() => {
  const query = (search.value || '').trim().toLocaleLowerCase()
  return allTopics.value.filter(topic => [topic.title, topic.summary, topic.keywords, ...topic.steps.flatMap(step => [step.title, step.text])].join(' ').toLocaleLowerCase().includes(query))
})
const selected = computed(() => topics.value.find(topic => topic.id === selectedId.value) || topics.value[0])
const completedCount = computed(() => allTopics.value.filter(topic => completed.value.includes(topic.id)).length)
const selectedIndex = computed(() => topics.value.findIndex(topic => topic.id === selected.value?.id))
watch(key, value => {
  error.value = ''
  try { const data = JSON.parse(localStorage.getItem(value) || '[]'); completed.value = Array.isArray(data) ? data.filter(id => typeof id === 'string') : [] }
  catch { completed.value = [] }
}, { immediate: true })
watch(selected, value => { if (value) selectedId.value = value.id })
function open() {
  search.value = ''; error.value = ''
  selectedId.value = allTopics.value.find(topic => topic.route === route.path)?.id || selectedId.value || allTopics.value[0]?.id
  opened.value = true
}
function finish() {
  if (!selected.value || completed.value.includes(selected.value.id)) return
  const next = [...completed.value, selected.value.id]
  try { localStorage.setItem(key.value, JSON.stringify(next)); completed.value = next; error.value = '' }
  catch { error.value = '无法保存阅读进度，请检查浏览器存储设置后重试。' }
}
async function navigate() {
  if (!selected.value) return
  try { await router.push(selected.value.route); opened.value = false }
  catch { error.value = '页面暂时无法打开，请稍后重试。' }
}
</script>

<template>
  <v-btn variant="text" size="small" prepend-icon="mdi-book-open-page-variant-outline" @click="open">操作教程</v-btn>
  <v-dialog v-model="opened" class="tutorial-overlay" :fullscreen="smAndDown" max-width="1080" scrollable aria-label="操作教程">
    <v-card class="management-ui management-dialog tutorial-dialog">
      <div class="management-dialog-head">
        <div><h2>操作教程</h2><p>按业务流程查阅操作步骤，阅读进度保存在当前浏览器。</p></div>
        <v-btn icon="mdi-close" size="small" variant="text" aria-label="关闭操作教程" @click="opened = false" />
      </div>
      <div class="tutorial-layout">
        <aside class="tutorial-sidebar" aria-label="教程目录">
          <div class="tutorial-search management-control">
            <label for="tutorial-search">查找教程</label>
            <v-text-field id="tutorial-search" v-model="search" aria-label="搜索操作教程" placeholder="搜索名称、关键词或步骤" prepend-inner-icon="mdi-magnify" clearable hide-details />
          </div>
          <div class="tutorial-progress"><span>{{ search ? `找到 ${topics.length} 篇教程` : `共 ${allTopics.length} 篇教程` }}</span><span>已读 {{ completedCount }}/{{ allTopics.length }}</span></div>
          <v-list class="tutorial-topics" aria-label="选择教程" density="compact">
            <v-list-item v-for="topic in topics" :key="topic.id" :active="selected?.id === topic.id" color="primary" rounded="sm" @click="selectedId = topic.id">
              <template #prepend><v-icon :icon="topic.icon || 'mdi-book-open-outline'" size="18" /></template>
              <v-list-item-title>{{ topic.title }}</v-list-item-title>
              <template #append><v-icon v-if="completed.includes(topic.id)" icon="mdi-check-circle-outline" color="success" size="16" aria-label="已完成" /></template>
            </v-list-item>
          </v-list>
          <p v-if="!topics.length" class="management-empty">{{ allTopics.length ? '没有匹配的教程' : '暂无教程' }}</p>
        </aside>
        <section v-if="selected" :key="selected.id" class="tutorial-content" aria-label="教程内容" tabindex="0">
          <div class="tutorial-topic-heading"><span>操作指南 · {{ selected.steps.length }} 个步骤</span><span v-if="completed.includes(selected.id)" class="management-status is-active">已完成</span></div>
          <h3>{{ selected.title }}</h3>
          <p v-if="selected.summary" class="tutorial-summary">{{ selected.summary }}</p>
          <div v-if="selected.reference" class="tutorial-note"><v-icon icon="mdi-information-outline" size="16" /><p>部分流程仍在迁移，操作以当前页面提示为准。</p></div>
          <ol class="tutorial-steps">
            <li v-for="(step, index) in selected.steps" :key="index"><span class="tutorial-step-number" aria-hidden="true">{{ index + 1 }}</span><div><h4>{{ step.title }}</h4><p>{{ step.text }}</p></div></li>
          </ol>
        </section>
        <div v-else class="tutorial-empty" role="status"><v-icon icon="mdi-book-search-outline" size="36" /><h3>{{ allTopics.length ? '未找到匹配教程' : '暂无操作教程' }}</h3><p>{{ allTopics.length ? '试试其他名称或业务关键词。' : '该应用还没有提供教程。' }}</p><v-btn v-if="search" variant="text" color="primary" @click="search = ''">清除搜索</v-btn></div>
      </div>
      <v-alert v-if="error" type="error" variant="tonal" class="mx-4 mb-3" role="alert">{{ error }}</v-alert>
      <div class="management-dialog-actions tutorial-actions">
        <v-btn variant="text" :disabled="selectedIndex <= 0" @click="selectedId = topics[selectedIndex - 1].id">上一篇</v-btn>
        <v-btn variant="text" :disabled="!selected || selectedIndex >= topics.length - 1" @click="selectedId = topics[selectedIndex + 1].id">下一篇</v-btn>
        <v-spacer />
        <v-btn variant="tonal" color="secondary" :disabled="!selected || completed.includes(selected.id)" @click="finish">{{ selected && completed.includes(selected.id) ? '已完成阅读' : '标记教程完成' }}</v-btn>
        <v-btn color="primary" :disabled="!selected" @click="navigate">前往对应页面<v-icon icon="mdi-arrow-right" end size="16" /></v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style src="../../styles/management.css"></style>
<style scoped>
.tutorial-dialog { height: min(760px, calc(100dvh - 48px)); }
.tutorial-overlay:not(.v-dialog--fullscreen) :deep(.v-overlay__content) { height: min(760px, calc(100dvh - 48px)); }
.tutorial-overlay.v-dialog--fullscreen :deep(.v-overlay__content) { width: 100% !important; max-width: 100% !important; height: 100%; max-height: 100%; margin: 0 !important; }
.tutorial-layout { display: grid; grid-template-columns: 290px minmax(0, 1fr); flex: 1 1 auto; min-height: 0; overflow: hidden; }
.tutorial-sidebar { display: flex; flex-direction: column; min-height: 0; border-right: 1px solid var(--line); background: var(--panel-soft); }
.tutorial-search { padding: 18px 16px 12px; }
.tutorial-progress { display: flex; justify-content: space-between; gap: 8px; padding: 0 16px 10px; color: var(--muted); font-size: 12px; }
.tutorial-topics { padding: 4px 8px 12px; background: transparent; overflow-y: auto; }
.tutorial-topics :deep(.v-list-item) { min-height: 44px; margin-bottom: 4px; padding: 8px; }
.tutorial-topics :deep(.v-list-item__prepend > .v-icon) { margin-inline-end: 10px; }
.tutorial-topics :deep(.v-list-item-title) { white-space: normal; font-size: 13px; line-height: 1.6; }
.tutorial-topics :deep(.v-list-item__append) { padding-left: 6px; }
.tutorial-content { min-width: 0; padding: 24px 28px; overflow-y: auto; overflow-wrap: anywhere; }
.tutorial-topic-heading { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; margin-bottom: 8px; color: var(--muted); font-size: 12px; }
.tutorial-content h3 { color: var(--strong); font-size: 20px; line-height: 1.5; }
.tutorial-summary { margin: 8px 0 0; color: var(--muted); font-size: 13px; line-height: 1.8; }
.tutorial-note { display: flex; align-items: flex-start; gap: 8px; margin-top: 18px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 6px; color: var(--muted); background: var(--panel-soft); font-size: 12px; line-height: 1.7; }
.tutorial-note .v-icon { margin-top: 2px; flex-shrink: 0; }.tutorial-note p { margin: 0; }
.tutorial-steps { list-style: none; display: grid; gap: 22px; padding: 0; margin: 24px 0 8px; }
.tutorial-steps li { display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 12px; }
.tutorial-step-number { display: grid; place-items: center; height: 26px; border-radius: 6px; color: var(--primary); background: color-mix(in srgb, var(--primary) 10%, var(--panel)); font-size: 12px; font-weight: 600; }
.tutorial-steps h4 { color: var(--strong); font-size: 14px; line-height: 26px; }
.tutorial-steps p { margin: 6px 0 0; color: var(--text); font-size: 13px; line-height: 1.9; white-space: pre-line; }
.tutorial-empty { display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 12px; padding: 28px; text-align: center; color: var(--muted); }
.tutorial-empty h3 { color: var(--strong); font-size: 16px; }.tutorial-empty p { font-size: 13px; }
.tutorial-actions { flex-wrap: wrap; }
@media (max-width: 960px) {
  .tutorial-dialog { height: 100dvh; max-height: 100dvh; border-radius: 0 !important; }
  .tutorial-layout { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .tutorial-sidebar { border-right: 0; border-bottom: 1px solid var(--line); }
  .tutorial-search { padding: 12px 16px 8px; }.tutorial-progress { padding-bottom: 4px; }
  .tutorial-topics { max-height: 128px; }
  .tutorial-content { padding: 18px 16px; }.tutorial-content h3 { font-size: 18px; }
}
@media (max-width: 600px) {
  .tutorial-actions { gap: 6px; }.tutorial-actions .v-spacer { display: none; }.tutorial-actions .v-btn { flex: 1 1 calc(50% - 6px); }
}
</style>
