<script setup>
import { computed, ref, watch } from 'vue'
import { requestJson, postJson } from '../../api/http'
import { selectedProjectParams, selectedProjectId } from '../../services/projectState'
import NativeField from './NativeField.vue'
const props = defineProps({ table:Object, row:Object, tables:Array, permissions:Array })
const emit = defineEmits(['changed'])
const open = defineModel()
const choice = ref(null), rows = ref([]), removed = ref([]), busy = ref(false), uploading = ref(false), error = ref(''), total = ref(0)
let generation = 0
const relations = computed(() => (props.tables || []).filter(table => table.id !== props.table?.id && table.owner_project_id === props.table?.owner_project_id).flatMap(table => table.fields.filter(field => field.reference?.table === `custom:${props.table?.id}`).map(field => ({title:`${table.name} · ${field.label}`,value:`${table.id}:${field.key}`,table,field}))))
const active = computed(() => relations.value.find(item => item.value === choice.value))
const editable = computed(() => props.permissions?.includes('form.record.edit') && (!active.value?.table.shared || active.value.table.access === 'write'))
const fields = computed(() => active.value?.table.fields.filter(field => field.key !== active.value.field.key) || [])
const endpoint = () => `/platform/data/tables/${props.table.id}/master-detail/?${selectedProjectParams()}`
async function load() {
  const current = ++generation
  rows.value = []; removed.value = []; total.value = 0; error.value = ''
  if (!open.value || !active.value) return
  busy.value = true
  try {
    const params = new URLSearchParams({row_id:props.row.id,child_table_id:active.value.table.id,field:active.value.field.key})
    const data = await requestJson(`${endpoint()}&${params}`)
    if (current === generation) { rows.value = data.rows; total.value = data.total }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) busy.value = false }
}
function remove(index) { const row = rows.value.splice(index,1)[0]; if (row.id) removed.value.push({id:row.id,revision:row.revision,delete:true}) }
async function save() {
  const current = generation
  busy.value = true; error.value = ''
  try {
    if (rows.value.some(row => fields.value.some(field => field.type === 'json' && row.values[field.key] === undefined))) throw new Error('请修正 JSON 格式')
    await postJson(endpoint(), {master:{id:props.row.id,revision:props.row.revision,schemaRevision:props.table.revision,values:{}},details:[{table_id:active.value.table.id,field:active.value.field.key,schemaRevision:active.value.table.revision,records:[...rows.value.map(row => ({id:row.id,revision:row.revision,values:row.values})),...removed.value]}]})
    if (current === generation) { open.value = false; emit('changed') }
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
watch(open, value => { if (value) { choice.value = relations.value[0]?.value || null; load() } else generation++ })
watch(selectedProjectId, () => { generation++; open.value = false })
</script>
<template>
  <v-dialog v-model="open" max-width="1100" scrollable persistent><v-card title="主子表明细"><v-card-text>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ error }}</v-alert>
    <p class="mb-3">主记录 #{{ row?.id }} · {{ table?.name }}。关联键由后端带入，保存时主记录与本组明细一起提交。关闭会放弃未保存的明细编辑。</p>
    <v-select v-model="choice" :items="relations" label="子表" :disabled="busy || uploading" @update:model-value="load" />
    <v-alert v-if="total > 500" type="warning">此主记录超过 500 条明细，请进入子表筛选维护。本窗口只读显示前 500 条。</v-alert>
    <v-expansion-panels variant="accordion"><v-expansion-panel v-for="(item,index) in rows" :key="item.id || `new-${index}`"><v-expansion-panel-title>明细 {{ index+1 }} · {{ Object.values(item.values).slice(0,2).join(' / ') }}</v-expansion-panel-title><v-expansion-panel-text>
      <div v-for="field in fields" :key="field.key" class="mb-3"><label class="d-block mb-1">{{ field.label }}{{ field.required ? ' *' : '' }}</label>
        <NativeField v-if="['integer','money','datetime','enum','json','attachment','member','dictionary'].includes(field.type)" v-model="item.values[field.key]" :field="field" :table="active.table" :disabled="!editable || busy || !!field.lookup || total > 500" @busy="uploading = $event" />
        <v-select v-else-if="field.type === 'boolean'" v-model="item.values[field.key]" :items="[{title:'是',value:true},{title:'否',value:false}]" :disabled="!editable || busy || !!field.lookup || total > 500" clearable />
        <v-text-field v-else v-model="item.values[field.key]" :type="field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'" :disabled="!editable || busy || !!field.lookup || total > 500" hide-details />
      </div>
      <v-btn v-if="permissions?.includes('form.record.delete')" color="error" variant="text" :disabled="!editable || busy || uploading || total > 500" @click="remove(index)">删除此明细</v-btn>
    </v-expansion-panel-text></v-expansion-panel></v-expansion-panels>
    <v-btn v-if="permissions?.includes('form.record.create') && active" class="mt-3" prepend-icon="mdi-plus" :disabled="!editable || busy || uploading || rows.length >= 500 || total > 500" @click="rows.push({values:{}})">添加明细</v-btn>
  </v-card-text><v-card-actions><v-spacer /><v-btn :disabled="busy || uploading" @click="open = false">关闭</v-btn><v-btn color="primary" :loading="busy" :disabled="!active || !editable || uploading || total > 500" @click="save">保存主子表</v-btn></v-card-actions></v-card></v-dialog>
</template>
