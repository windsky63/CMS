<script setup>
import DateInput from './DateInput.vue'
import AttachmentInput from './AttachmentInput.vue'
import { fieldControls } from '../plugins/registry'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { fetchPeople } from '../directory/api'
const props = defineProps({ field: Object, table: Object, disabled: Boolean })
const model = defineModel()
const emit = defineEmits(['busy'])
const draft = ref(''), error = ref('')
const customControl = computed(() => fieldControls.value.find(item=>item.id===props.field.control))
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
watch(() => [model.value, props.field.key, props.field.type, props.table?.id], () => {
  if (props.field.type === 'member') loadPeople()
  if (props.field.type === 'json' && model.value !== undefined) {
    let same = false
    try { same = JSON.stringify(JSON.parse(draft.value)) === JSON.stringify(model.value) } catch { /* An external value replaces an invalid draft. */ }
    if (!same) draft.value = model.value == null ? '' : JSON.stringify(model.value, null, 2)
  }

}, { immediate: true, deep: true })
function changeJson(value) {
  draft.value = value; error.value = ''
  try { model.value = value.trim() ? JSON.parse(value) : null }
  catch { error.value = '请输入有效的 JSON'; model.value = undefined }
}
</script>

<template>
  <component v-if="customControl" :is="customControl.component" v-model="model" :field="field" :table="table" :disabled="disabled" @busy="emit('busy',$event)"/>
  <v-textarea v-else-if="field.type === 'json'" :model-value="draft" :aria-label="field.label" variant="outlined" density="compact" :error-messages="error" :disabled="disabled" rows="4" @update:model-value="changeJson" />
  <DateInput v-else-if="['date','datetime'].includes(field.type)" v-model="model" :mode="field.type" value-type="iso" :aria-label="field.label" :label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details />
  <v-select v-else-if="['enum','dictionary'].includes(field.type)" v-model="model" :items="field.options" :aria-label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details clearable />
  <v-autocomplete v-else-if="field.type === 'member'" v-model="model" :items="people" item-title="name" item-value="id" :aria-label="field.label" :disabled="disabled" :loading="peopleLoading" :error-messages="error" no-filter clearable variant="outlined" density="compact" @update:search="searchPeople" />
  <AttachmentInput v-else-if="field.type === 'attachment'" v-model="model" :field="field" :table="table" :disabled="disabled" @busy="emit('busy',$event)"/>
  <v-text-field v-else v-model="model" type="number" :step="field.type === 'integer' ? '1' : '.01'" :aria-label="field.label" :disabled="disabled" variant="outlined" density="compact" hide-details />
</template>
