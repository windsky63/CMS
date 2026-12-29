<script setup>
import RecordSection from './RecordSection.vue'
import {language as uiLocale} from '../../i18n'
import { computed, ref, watch } from 'vue'
import { useConfirmation } from '../confirmation'
import { fetchRecordHistory, fetchDeletedRecords, restoreRecord, purgeRecord } from './dataApi'

const props = defineProps({ table: Object, row: Object, mode: String, canDelete: Boolean })
const confirm = useConfirmation()
const emit = defineEmits(['changed','busy'])
const entries = ref([]), page = ref(1), total = ref(0), loading = ref(false), busy = ref(false), error = ref('')
const trash = computed(() => props.mode === 'trash')
const pages = computed(() => Math.max(1, Math.ceil(total.value / 50)))
const names = { created: '创建', updated: '修改', deleted: '移入回收站', restore: '恢复', purged: '永久删除' }
let generation = 0
const show = value => value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const date = value => new Date(value).toLocaleString(uiLocale.value)
const changes = revision => (props.table?.fields || []).filter(field => JSON.stringify(revision.previous?.values?.[field.key]) !== JSON.stringify(revision.current?.values?.[field.key]))

async function load() {
  const current = ++generation
  if (!props.table) return
  loading.value = true; error.value = ''; entries.value = []
  try {
    const payload = trash.value ? await fetchDeletedRecords(props.table.id, page.value) : await fetchRecordHistory(props.table.id, props.row.id)
    if (current !== generation) return
    entries.value = trash.value ? payload.rows : payload.revisions
    total.value = payload.total || 0
    if (trash.value && page.value > pages.value) { page.value = pages.value; await load() }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}

async function act(row, permanent = false) {
  if (permanent && !await confirm({title:'永久删除这条记录？',text:'记录删除后无法恢复，原有唯一键将被释放。',confirmText:'永久删除',color:'error'})) return
  const current = generation
  busy.value = true; error.value = ''
  try {
    if (permanent) await purgeRecord(props.table.id, row)
    else await restoreRecord(props.table, row)
    if (current !== generation) return
    emit('changed'); await load()
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}

watch(() => [props.table?.id, props.row?.id, props.mode], () => { page.value = 1; load() }, { immediate:true })
watch(busy, value => emit('busy', value))
</script>

<template>
  <section class="record-archive">
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}<v-btn variant="text" :disabled="busy" @click="load"> {{ $label("重试") }} </v-btn></v-alert>
    <v-progress-linear v-if="loading" indeterminate :aria-label="$label(&quot;正在加载&quot;)" />
    <template v-else-if="trash">
      <p class="text-body-2 mb-4"> {{ $label("删除的记录可以恢复，保留期间仍占用原有唯一键。") }} </p>
      <v-table v-if="entries.length" fixed-header height="480" class="builder-records">
        <thead><tr><th v-for="field in table.fields" :key="field.key">{{ field.label }}</th><th> {{ $label("操作") }} </th></tr></thead>
        <tbody><tr v-for="entry in entries" :key="entry.id">
          <td v-for="field in table.fields" :key="field.key">{{ show(entry.values[field.key]) }}</td>
          <td class="archive-actions"><v-btn size="small" variant="text" :disabled="busy" @click="act(entry)"> {{ $label("恢复") }} </v-btn><v-btn v-if="canDelete" size="small" variant="text" color="error" :disabled="busy" @click="act(entry, true)"> {{ $label("永久删除") }} </v-btn></td>
        </tr></tbody>
      </v-table>
      <p v-else-if="!error" class="text-medium-emphasis py-4"> {{ $label("回收站为空") }} </p>
      <v-pagination v-if="pages > 1" v-model="page" :length="pages" :disabled="busy" @update:model-value="load" />
    </template>
    <template v-else>
      <div v-if="entries.length">
        <RecordSection v-for="entry in entries" :key="entry.id">
          <template #heading>{{ names[entry.action] || entry.action }} · {{ entry.actor || $label("系统") }} · {{ date(entry.created_at) }}</template>

            <p class="text-caption mb-2"> {{ $label("来源：") }} {{ entry.source }}<span v-if="entry.previous?.state !== entry.current?.state"> {{ $label("· 状态：") }} {{ show(entry.previous?.state) }} → {{ show(entry.current?.state) }}</span></p>
            <v-table v-if="changes(entry).length" density="compact">
              <thead><tr><th> {{ $label("字段") }} </th><th> {{ $label("修改前") }} </th><th> {{ $label("修改后") }} </th></tr></thead>
              <tbody><tr v-for="field in changes(entry)" :key="field.key"><td>{{ field.label }}</td><td class="archive-value">{{ show(entry.previous?.values?.[field.key]) }}</td><td class="archive-value">{{ show(entry.current?.values?.[field.key]) }}</td></tr></tbody>
            </v-table>

        </RecordSection>
      </div>
      <p v-else-if="!error" class="text-medium-emphasis py-4"> {{ $label("暂无历史记录，启用记录历史前的数据不会补造历史。") }} </p>
      <p v-if="entries.length === 200" class="text-caption mt-3"> {{ $label("显示最近 200 次变更。") }} </p>
    </template>
  </section>
</template>

<style scoped>
.archive-actions { white-space: nowrap; }
.archive-value { max-width: 320px; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
