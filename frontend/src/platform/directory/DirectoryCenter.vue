<script setup>
import { computed, inject, onBeforeUnmount, ref, watch } from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import { requestJson } from '../../api/http'
import { selectedProjectId, setSelectedProjectId } from '../../services/projectState'
import { fetchDirectory, saveDepartment, deleteDepartment, placePerson, fetchDictionaries, saveDictionary, deleteDictionary } from './api'
const { apps } = inject('erpApps')
const tab = ref('organization'), departments = ref([]), members = ref([]), dictionaries = ref([]), total = ref(0), page = ref(1), search = ref('')
const busy = ref(false), loading = ref(false), error = ref(''), admin = ref(false), editable = ref(false), departmentEditor = ref(null), dictionaryEditor = ref(null)
const managerOptions = ref([])
const dictionarySearch = ref('')
const filteredDictionaries = computed(() => {
  const query = (dictionarySearch.value || '').trim().toLocaleLowerCase()
  return dictionaries.value.filter(item => `${item.name} ${item.code}`.toLocaleLowerCase().includes(query))
})
const parentChoices = computed(() => {
  const excluded = new Set(departmentEditor.value?.id ? [departmentEditor.value.id] : [])
  let changed = true
  while (changed) {
    changed = false
    for (const item of departments.value) {
      if (excluded.has(item.parent_id) && !excluded.has(item.id)) { excluded.add(item.id); changed = true }
    }
  }
  return departmentChoices.value.filter(item => !excluded.has(item.value))
})
let managerTimer, managerSequence = 0
function searchManagers(search = '') {
  clearTimeout(managerTimer)
  const current = ++managerSequence, projectId = selectedProjectId.value
  managerTimer = setTimeout(async () => {
    try {
      const data = await fetchDirectory({ q: search || '' })
      if (current === managerSequence && projectId === selectedProjectId.value) {
        const selected = managerOptions.value.find(item => item.id === departmentEditor.value?.manager_id)
        const items = data.members.filter(item => item.eligible)
        if (selected && !items.some(item => item.id === selected.id)) items.unshift(selected)
        managerOptions.value = items
      }
    } catch (cause) { if (current === managerSequence) error.value = cause.message }
  }, 250)
}
watch(departmentEditor, value => {
  if (!value) { managerSequence++; clearTimeout(managerTimer); return }
  managerOptions.value = members.value.filter(item => item.eligible)
  if (value.manager_id && !managerOptions.value.some(item => item.id === value.manager_id)) managerOptions.value.unshift({ id: value.manager_id, name: value.manager_name || '历史负责人', props: { disabled: true } })
  searchManagers()
})
onBeforeUnmount(() => { generation++; managerSequence++; clearTimeout(managerTimer) })
let generation = 0
const clone = value => JSON.parse(JSON.stringify(value))
function path(item) {
  const names = [item.name], visited = new Set([item.id])
  let parent = departments.value.find(entry => entry.id === item.parent_id)
  while (parent && !visited.has(parent.id)) { names.unshift(parent.name); visited.add(parent.id); parent = departments.value.find(entry => entry.id === parent.parent_id) }
  return names.join(' / ')
}
const departmentChoices = computed(() => departments.value.map(item => ({ title: path(item), value: item.id })).sort((a, b) => a.title.localeCompare(b.title)))
const tree = computed(() => {
  const entries = new Map(departments.value.map(item => [item.id, { ...item, title: item.name, children: [] }]))
  const roots = []
  for (const entry of entries.values()) { if (entries.has(entry.parent_id)) entries.get(entry.parent_id).children.push(entry); else roots.push(entry) }
  return roots
})
async function load() {
  const current = ++generation
  if (!selectedProjectId.value) { departments.value = []; members.value = []; dictionaries.value = []; total.value = 0; loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const [me, directory, choices] = await Promise.all([requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`), fetchDirectory({ page: page.value, q: search.value }), fetchDictionaries()])
    if (current !== generation) return
    admin.value = me.admin; editable.value = me.permissions?.includes('project.edit') === true
    departments.value = directory.departments; members.value = directory.members; total.value = directory.total; dictionaries.value = choices.dictionaries
    if (page.value > Math.max(1, Math.ceil(total.value / 100))) { page.value = Math.max(1, Math.ceil(total.value / 100)); await load() }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}
async function run(operation) {
  if (busy.value || loading.value) return
  const current = generation
  busy.value = true; error.value = ''
  try { await operation(); if (current === generation) { departmentEditor.value = null; dictionaryEditor.value = null; await load() } }
  catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
function removeDepartment(item) { if (window.confirm(`删除部门“${item.name}”？有子部门或成员时无法删除。`)) run(() => deleteDepartment(item)) }
function removeDictionary(item) { if (window.confirm(`删除字典“${item.name}”？表单使用中的字典无法删除。`)) run(() => deleteDictionary(item)) }
watch(selectedProjectId, () => { managerSequence++; clearTimeout(managerTimer); page.value = 1; search.value = ''; dictionarySearch.value = ''; departments.value = []; members.value = []; dictionaries.value = []; total.value = 0; departmentEditor.value = null; dictionaryEditor.value = null; editable.value = false; admin.value = false; load() }, { immediate: true })
</script>

<template>
  <div class="management-ui directory-center">
    <PageHeader title="组织与字典" description="维护应用部门、成员归属和可复用的字典选项。">
      <template #actions><v-btn color="secondary" variant="tonal" prepend-icon="mdi-refresh" :disabled="busy || loading || !selectedProjectId" @click="load">刷新</v-btn></template>
    </PageHeader>
    <v-alert v-if="error && !departmentEditor && !dictionaryEditor" type="error" variant="tonal" class="mb-4" role="alert">{{ error }}</v-alert>
    <div class="directory-toolbar">
      <div class="management-control management-project-picker">
        <label for="directory-application">当前应用</label>
        <v-select id="directory-application" :model-value="selectedProjectId" :items="apps" item-title="project_name" item-value="id" aria-label="应用" placeholder="选择要管理的应用" hide-details :disabled="busy" @update:model-value="setSelectedProjectId" />
      </div>
      <span v-if="selectedProjectId && !loading" class="management-status" :class="{ 'is-active': editable }">{{ editable ? '可维护当前应用' : '当前应用只读' }}</span>
    </div>
    <v-tabs v-model="tab" class="directory-tabs" color="primary"><v-tab value="organization">组织与人员</v-tab><v-tab value="dictionaries">字典</v-tab></v-tabs>
    <v-card v-if="!selectedProjectId" class="module-panel directory-empty" elevation="0">
      <v-icon icon="mdi-apps" size="32" /><h3>请先选择应用</h3><p>选择应用后，查看和维护对应的部门、成员与字典。</p>
    </v-card>
    <template v-else-if="tab === 'organization'">
      <p class="directory-note"><v-icon icon="mdi-information-outline" size="16" />应用成员由账号角色分配确定，部门归属用于选人和业务流程。</p>
      <div class="organization-grid">
        <v-card class="module-panel directory-departments" elevation="0" :loading="loading">
          <div class="section-head">
            <div class="management-heading"><v-icon icon="mdi-file-tree-outline" color="primary" size="20" /><h2>部门</h2><span class="management-count">{{ departments.length }} 个</span></div>
            <v-btn v-if="editable" color="primary" size="small" variant="tonal" prepend-icon="mdi-plus" :disabled="busy || loading" @click="error = ''; departmentEditor = { code: '', name: '', parent_id: null, manager_id: null, revision: 0 }">新增部门</v-btn>
          </div>
          <v-treeview v-if="tree.length" class="department-tree" :items="tree" item-value="id" open-all density="compact">
            <template #subtitle="{ item }">{{ item.manager_name ? `负责人：${item.manager_name}` : '未设置负责人' }}</template>
            <template #append="{ item }"><div v-if="editable" class="department-actions">
              <v-btn icon="mdi-pencil-outline" size="x-small" variant="text" :aria-label="`编辑部门 ${item.name}`" :disabled="busy || loading" @click="error = ''; departmentEditor = clone(item)" />
              <v-btn icon="mdi-delete-outline" size="x-small" variant="text" color="error" :aria-label="`删除部门 ${item.name}`" :disabled="busy || loading" @click="removeDepartment(item)" />
            </div></template>
          </v-treeview>
          <div v-else class="directory-empty" role="status"><v-icon icon="mdi-file-tree-outline" size="28" /><h3>{{ loading ? '正在加载部门…' : '暂无部门' }}</h3><p>{{ editable ? '新增部门后，可为成员设置部门归属。' : '当前应用尚未设置部门。' }}</p></div>
        </v-card>
        <v-card class="module-panel" elevation="0" :loading="loading">
          <div class="section-head"><div class="management-heading"><v-icon icon="mdi-account-group-outline" color="primary" size="20" /><h2>应用成员</h2><span class="management-count">{{ total }} 人</span></div></div>
          <form class="directory-member-search management-control" @submit.prevent="page = 1; load()">
            <label for="directory-member-search">查找成员</label>
            <div class="directory-search-row"><v-text-field id="directory-member-search" v-model="search" aria-label="搜索姓名或账号" placeholder="输入姓名或账号" prepend-inner-icon="mdi-magnify" clearable hide-details :disabled="busy || loading" @click:clear="search = ''; page = 1; load()" /><v-btn type="submit" color="secondary" variant="tonal" :disabled="busy || loading">搜索</v-btn></div>
          </form>
          <v-table class="management-table directory-members">
            <thead><tr><th>人员</th><th>部门</th></tr></thead>
            <tbody>
              <tr v-for="person in members" :key="person.id">
                <td><div class="directory-person"><span class="directory-avatar" aria-hidden="true">{{ (person.name || '?').slice(0, 1) }}</span><div><strong>{{ person.name }}</strong><small v-if="!person.eligible" class="d-block management-muted">已停用或已移出应用</small></div></div></td>
                <td><v-select v-if="editable" :model-value="person.department_id" :items="departmentChoices" aria-label="部门" placeholder="未分组" clearable hide-details :disabled="busy || loading" @update:model-value="value => run(() => placePerson(person, value))" /><span v-else>{{ departments.find(item => item.id === person.department_id)?.name || '未分组' }}</span></td>
              </tr>
              <tr v-if="!members.length"><td colspan="2" class="management-empty" role="status">{{ loading ? '正在加载成员…' : search ? '没有匹配的成员，请调整搜索条件。' : '暂无成员，请在用户管理中分配应用角色。' }}</td></tr>
            </tbody>
          </v-table>
          <v-pagination v-if="total > 100" v-model="page" :length="Math.ceil(total / 100)" :total-visible="5" :disabled="busy || loading" density="compact" @update:model-value="load" />
        </v-card>
      </div>
    </template>
    <v-card v-else class="module-panel" elevation="0" :loading="loading">
      <div class="section-head">
        <div class="management-heading"><v-icon icon="mdi-book-alphabet" color="primary" size="20" /><h2>公共与应用字典</h2><span class="management-count">{{ dictionaries.length }} 个</span></div>
        <v-btn v-if="editable || admin" color="primary" prepend-icon="mdi-plus" :disabled="busy || loading" @click="error = ''; dictionaryEditor = { code: '', name: '', scope: editable ? 'application' : 'global', revision: 0, items: [{ key: '', label: '', active: true }] }">新增字典</v-btn>
      </div>
      <p class="management-description">维护表单共用的选项；当前应用字典仅供本应用使用，公共字典可跨应用复用。</p>
      <div class="management-control directory-dictionary-search"><label for="directory-dictionary-search">查找字典</label><v-text-field id="directory-dictionary-search" v-model="dictionarySearch" aria-label="搜索字典" placeholder="输入字典名称或编码" prepend-inner-icon="mdi-magnify" clearable hide-details /></div>
      <v-table class="management-table">
        <thead><tr><th>字典</th><th>使用范围</th><th>选项</th><th class="management-action-column">操作</th></tr></thead>
        <tbody>
          <tr v-for="item in filteredDictionaries" :key="item.id">
            <td><strong>{{ item.name }}</strong><small class="d-block management-muted">{{ item.code }}</small></td>
            <td><span class="management-role">{{ item.scope === 'global' ? '跨应用公共' : '当前应用' }}</span></td>
            <td>{{ item.items.length }} 项<span class="management-muted"> / 启用 {{ item.items.filter(entry => entry.active).length }}</span></td>
            <td><div v-if="item.scope === 'global' ? admin : editable" class="management-actions"><v-btn size="small" variant="text" color="primary" :disabled="busy || loading" @click="error = ''; dictionaryEditor = clone(item)">编辑</v-btn><v-btn size="small" variant="text" color="error" :disabled="busy || loading" @click="removeDictionary(item)">删除</v-btn></div><span v-else class="management-muted">只读</span></td>
          </tr>
          <tr v-if="!filteredDictionaries.length"><td colspan="4" class="management-empty" role="status">{{ loading ? '正在加载字典…' : dictionarySearch ? '没有匹配的字典，请调整搜索条件。' : '暂无字典，新增后可在表单中复用选项。' }}</td></tr>
        </tbody>
      </v-table>
    </v-card>

    <v-dialog :model-value="!!departmentEditor" max-width="600" scrollable :persistent="busy" aria-label="部门设置" @update:model-value="!$event && (departmentEditor = null)">
      <v-card v-if="departmentEditor" class="management-ui management-dialog">
        <div class="management-dialog-head"><div><h2>{{ departmentEditor.id ? '编辑部门' : '新增部门' }}</h2><p>设置部门层级与负责人，编码创建后不可修改。</p></div><v-btn icon="mdi-close" size="small" variant="text" aria-label="关闭部门设置" :disabled="busy" @click="departmentEditor = null" /></div>
        <v-card-text class="management-dialog-body">
          <v-alert v-if="error" type="error" variant="tonal" class="mb-4" role="alert">{{ error }}</v-alert>
          <form id="department-form" class="management-form-grid" @submit.prevent="run(() => saveDepartment(departmentEditor))">
            <div class="management-control"><label for="department-code">部门编码 <span class="directory-required">*</span></label><v-text-field id="department-code" v-model="departmentEditor.code" aria-label="部门编码" placeholder="例如 engineering" hide-details required :disabled="busy || !!departmentEditor.id" /></div>
            <div class="management-control"><label for="department-name">部门名称 <span class="directory-required">*</span></label><v-text-field id="department-name" v-model="departmentEditor.name" aria-label="部门名称" placeholder="输入部门名称" hide-details required :disabled="busy" /></div>
            <div class="management-control"><label for="department-parent">上级部门</label><v-select id="department-parent" v-model="departmentEditor.parent_id" :items="parentChoices" aria-label="上级部门" placeholder="无上级部门" clearable hide-details :disabled="busy" /></div>
            <div class="management-control"><label for="department-manager">负责人</label><v-autocomplete id="department-manager" v-model="departmentEditor.manager_id" :items="managerOptions" item-title="name" item-value="id" aria-label="负责人" placeholder="搜索应用成员" clearable no-filter hide-details :disabled="busy" @update:search="searchManagers" /></div>
          </form>
        </v-card-text>
        <v-card-actions class="management-dialog-actions"><v-spacer /><v-btn variant="text" :disabled="busy" @click="departmentEditor = null">取消</v-btn><v-btn type="submit" form="department-form" color="primary" variant="flat" :loading="busy">保存部门</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
    <v-dialog :model-value="!!dictionaryEditor" max-width="840" scrollable :persistent="busy" aria-label="字典设置" @update:model-value="!$event && (dictionaryEditor = null)">
      <v-card v-if="dictionaryEditor" class="management-ui management-dialog">
        <div class="management-dialog-head"><div><h2>{{ dictionaryEditor.id ? '编辑字典' : '新增字典' }}</h2><p>统一维护选项值和显示名称，供业务表单选用。</p></div><v-btn icon="mdi-close" size="small" variant="text" aria-label="关闭字典设置" :disabled="busy" @click="dictionaryEditor = null" /></div>
        <v-card-text class="management-dialog-body">
          <v-alert v-if="error" type="error" variant="tonal" class="mb-4" role="alert">{{ error }}</v-alert>
          <form id="dictionary-form" @submit.prevent="run(() => saveDictionary(dictionaryEditor))">
            <div class="management-form-grid">
              <div class="management-control"><label for="dictionary-code">字典编码 <span class="directory-required">*</span></label><v-text-field id="dictionary-code" v-model="dictionaryEditor.code" aria-label="字典编码" placeholder="例如 work_status" hide-details required :disabled="busy || !!dictionaryEditor.id" /></div>
              <div class="management-control"><label for="dictionary-name">字典名称 <span class="directory-required">*</span></label><v-text-field id="dictionary-name" v-model="dictionaryEditor.name" aria-label="字典名称" placeholder="输入字典名称" hide-details required :disabled="busy" /></div>
              <div class="management-control"><label for="dictionary-scope">使用范围</label><v-select id="dictionary-scope" v-model="dictionaryEditor.scope" :items="[...(editable ? [{ title: '当前应用', value: 'application' }] : []), ...(admin ? [{ title: '跨应用公共', value: 'global' }] : [])]" aria-label="使用范围" hide-details :disabled="busy || !!dictionaryEditor.id" /></div>
            </div>
            <div class="management-subhead dictionary-subhead"><h3>字典选项</h3><span>{{ dictionaryEditor.items.length }}/500 项</span></div>
            <p class="management-description">选项值保存到业务记录，显示名称可以修改。使用中的旧选项请停用，保留历史记录。</p>
            <div class="dictionary-entries">
              <div v-for="(entry, index) in dictionaryEditor.items" :key="index" class="dictionary-entry">
                <span class="dictionary-entry-number" aria-hidden="true">{{ index + 1 }}</span>
                <div class="management-control"><label :for="`dictionary-key-${index}`">选项值</label><v-text-field :id="`dictionary-key-${index}`" v-model="entry.key" aria-label="选项值" placeholder="例如 pending" hide-details required :disabled="busy" /></div>
                <div class="management-control"><label :for="`dictionary-label-${index}`">显示名称</label><v-text-field :id="`dictionary-label-${index}`" v-model="entry.label" aria-label="显示名称" placeholder="例如 待处理" hide-details required :disabled="busy" /></div>
                <v-checkbox v-model="entry.active" label="启用" hide-details density="compact" color="primary" :disabled="busy" />
                <v-btn icon="mdi-close" size="small" variant="text" :aria-label="`移除选项 ${index + 1}`" :disabled="busy" @click="dictionaryEditor.items.splice(index, 1)" />
              </div>
              <p v-if="!dictionaryEditor.items.length" class="management-empty">暂无选项，点击下方按钮添加。</p>
            </div>
            <v-btn class="mt-3" variant="tonal" color="secondary" prepend-icon="mdi-plus" :disabled="busy || dictionaryEditor.items.length >= 500" @click="dictionaryEditor.items.push({ key: '', label: '', active: true })">增加选项</v-btn>
          </form>
        </v-card-text>
        <v-card-actions class="management-dialog-actions"><v-spacer /><v-btn variant="text" :disabled="busy" @click="dictionaryEditor = null">取消</v-btn><v-btn type="submit" form="dictionary-form" color="primary" variant="flat" :loading="busy">保存字典</v-btn></v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<style src="../../styles/management.css"></style>
<style scoped>
.directory-toolbar { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 12px 20px; margin-bottom: 18px; }
.directory-toolbar .management-project-picker { width: min(100%, 360px); margin-bottom: 0; }
.directory-toolbar > .management-status { padding-bottom: 8px; }
.directory-tabs { margin-bottom: 18px; border-bottom: 1px solid var(--line); }
.directory-note { display: flex; align-items: flex-start; gap: 8px; margin: 0 0 16px; color: var(--muted); font-size: 12px; line-height: 1.8; }
.directory-note .v-icon { flex-shrink: 0; margin-top: 2px; }
.organization-grid { display: grid; grid-template-columns: minmax(280px, 1fr) minmax(0, 1.7fr); gap: 18px; align-items: start; }
.directory-center .organization-grid > .module-panel { min-width: 0; margin-bottom: 0; }
.department-tree { background: transparent; }
.department-tree :deep(.v-list-item) { padding-inline: 8px; }
.department-tree :deep(.v-list-item-title) { font-size: 13px; white-space: normal; overflow-wrap: anywhere; }
.department-tree :deep(.v-list-item-subtitle) { font-size: 12px; margin-top: 4px; }
.department-actions { display: flex; gap: 2px; padding-left: 6px; }
.directory-member-search { margin-bottom: 16px; }.directory-search-row { display: flex; gap: 8px; align-items: center; }.directory-search-row .v-input { flex: 1 1 auto; }
.directory-dictionary-search { max-width: 360px; margin-bottom: 18px; }
.directory-members :deep(td:first-child) { width: 40%; }.directory-members :deep(td:last-child) { min-width: 200px; }
.directory-person { display: flex; align-items: center; gap: 10px; }
.directory-person strong { font-weight: 500; overflow-wrap: anywhere; }
.directory-avatar { display: grid; place-items: center; flex-shrink: 0; width: 30px; height: 30px; border-radius: 6px; color: var(--primary); background: color-mix(in srgb, var(--primary) 9%, var(--panel)); font-size: 12px; }
.directory-empty { display: grid; justify-items: center; align-content: center; gap: 10px; padding: 36px 16px; text-align: center; color: var(--muted); }
.directory-empty h3 { color: var(--strong); font-size: 14px; font-weight: 500; }.directory-empty p { font-size: 12px; line-height: 1.8; }
.directory-required { color: rgb(var(--v-theme-error)); }
.dictionary-subhead { margin-top: 26px; }.dictionary-entries { border: 1px solid var(--line); border-radius: 6px; }
.dictionary-entry { display: grid; grid-template-columns: 24px minmax(0, 1fr) minmax(0, 1fr) 80px 32px; gap: 12px; align-items: center; padding: 14px 12px; }
.dictionary-entry + .dictionary-entry { border-top: 1px solid var(--line); }
.dictionary-entry-number { font-size: 12px; color: var(--muted); }
.dictionary-entry > .v-checkbox, .dictionary-entry > .v-btn, .dictionary-entry-number { align-self: end; margin-bottom: 0; }
.dictionary-entry > .v-checkbox { min-width: 0; }
@media (max-width: 1100px) { .organization-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 640px) {
  .directory-toolbar .management-project-picker { width: 100%; max-width: none; }
  .directory-toolbar { gap: 8px; }.directory-toolbar > .management-status { padding-bottom: 0; }
  .directory-dictionary-search { max-width: none; }
  .dictionary-entry { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 32px; gap: 10px; }
  .dictionary-entry-number { grid-column: 1; grid-row: 1; align-self: center; }
  .dictionary-entry > .management-control:nth-child(2) { grid-column: 1; grid-row: 2; }
  .dictionary-entry > .management-control:nth-child(3) { grid-column: 2 / 4; grid-row: 2; }
  .dictionary-entry > .v-checkbox { grid-column: 2; grid-row: 1; }
  .dictionary-entry > .v-btn { grid-column: 3; grid-row: 1; }
}
</style>
