<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { uploadFile, fetchFile, downloadUrl } from '../files/api'
import { fetchPeople } from '../directory/api'
const props = defineProps({ field: Object, table: Object, disabled: Boolean })
const model = defineModel()
const emit = defineEmits(['busy'])
const draft = ref(''), error = ref(''), uploading = ref(false), selected = ref(null), attachments = ref([])
const people = ref([]), peopleLoading = ref(false)
let peopleTimer, peopleSequence = 0
async function loadPeople(search = '') {
  const current = ++peopleSequence
  peopleLoading.value = true
  try {
    const data = await fetchPeople({ table_id: props.table.id, field: props.field.key, q: search, ...(model.value ? { selected: model.value } : {}) })
    if (current !== peopleSequence) return
    const items = data.members.map(person => ({ ...person, props: { disabled: !person.eligible } }))
    if (data.selected && !items.some(person => person.id === data.selected.id)) items.unshift({ ...data.selected, props: { disabled: !data.selected.eligible } })
    people.value = items
  } catch (cause) { if (current === peopleSequence) error.value = cause.message }
  finally { if (current === peopleSequence) peopleLoading.value = false }
}
function searchPeople(search) { clearTimeout(peopleTimer); peopleTimer = setTimeout(() => loadPeople(search || ''), 250) }
onBeforeUnmount(() => { peopleSequence++; clearTimeout(peopleTimer) })
let generation = 0
watch(() => [model.value, props.field.key, props.field.type, props.table?.id], async () => {
  const current = ++generation
  if (props.field.type === 'member') loadPeople()
  if (props.field.type === 'json' && model.value !== undefined) {
    let same = false
    try { same = JSON.stringify(JSON.parse(draft.value)) === JSON.stringify(model.value) } catch { /* An external value replaces an invalid draft. */ }
    if (!same) draft.value = model.value == null ? '' : JSON.stringify(model.value, null, 2)
  }
  if (props.field.type === 'datetime') {
    const date = model.value ? new Date(model.value) : null
    draft.value = date && !Number.isNaN(date.getTime()) ? new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0, 23) : ''
  }
  if (props.field.type === 'attachment') {
    const items = await Promise.all((model.value || []).map(async id => {
      try { const data = await fetchFile(id); return { id, name: data.file.name } }
      catch { return { id, name: `附件 #${id}` } }
    }))
    if (current === generation) attachments.value = items
  }
}, { immediate: true, deep: true })
function changeJson(value) {
  draft.value = value; error.value = ''
  try { model.value = value.trim() ? JSON.parse(value) : null }
  catch { error.value = '请输入有效的 JSON'; model.value = undefined }
}
function changeDate(value) {
  draft.value = value
  const date = value ? new Date(value) : null
  model.value = date && !Number.isNaN(date.getTime()) ? date.toISOString() : null
}
async function upload() {
  const file = Array.isArray(selected.value) ? selected.value[0] : selected.value
  if (!file) return
  const current = generation
  uploading.value = true; emit('busy', true); error.value = ''
  try {
    const data = await uploadFile(file, { tableId: props.table.id })
    if (current === generation) model.value = [...(model.value || []), data.file.id]
    selected.value = null
  } catch (cause) { error.value = cause.message }
  finally { uploading.value = false; emit('busy', false) }
}
</script>

<template>
  <v-textarea v-if="field.type === 'json'" :model-value="draft" :aria-label="field.label" variant="outlined" density="compact" :error-messages="error" :disabled="disabled" rows="4" @update:model-value="changeJson" />
  <v-text-field v-else-if="field.type === 'datetime'" :model-value="draft" type="datetime-local" step="0.001" :aria-label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details @update:model-value="changeDate" />
  <v-select v-else-if="['enum','dictionary'].includes(field.type)" v-model="model" :items="field.options" :aria-label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details clearable />
  <v-autocomplete v-else-if="field.type === 'member'" v-model="model" :items="people" item-title="name" item-value="id" :aria-label="field.label" :disabled="disabled" :loading="peopleLoading" :error-messages="error" no-filter clearable variant="outlined" density="compact" @update:search="searchPeople" />
  <div v-else-if="field.type === 'attachment'">
    <v-alert v-if="error" type="error" variant="tonal" class="mb-2">{{ error }}</v-alert>
    <div v-for="item in attachments" :key="item.id" class="d-flex align-center mb-1"><a :href="downloadUrl(item.id)">{{ item.name }}</a><v-btn icon="mdi-close" size="x-small" variant="text" :aria-label="`移除 ${item.name}`" :disabled="disabled || uploading" @click="model = model.filter(id => id !== item.id)" /></div>
    <div v-if="(model || []).length < 20" class="d-flex ga-2 align-center"><v-file-input v-model="selected" :aria-label="field.label" label="选择附件" :disabled="disabled || uploading" density="compact" variant="outlined" hide-details /><v-btn :disabled="!selected || disabled" :loading="uploading" @click="upload">上传</v-btn></div>
    <small class="text-medium-emphasis">保存记录后关联附件；取消填写时，已上传文件仍可在文件中心管理。</small>
  </div>
  <v-text-field v-else v-model="model" type="number" :step="field.type === 'integer' ? '1' : '.01'" :aria-label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details />
</template>
