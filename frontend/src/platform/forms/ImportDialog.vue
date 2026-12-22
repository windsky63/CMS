<script setup>
import { ref, watch } from 'vue'
import { uploadFile } from '../files/api'
import { downloadUrl } from '../files/api'
import { postJson } from '../../api/http'
import { selectedProjectParams, selectedProjectId } from '../../services/projectState'
const props = defineProps({ table: Object })
const open = defineModel()
const file = ref(null), fileId = ref(null), headers = ref([]), mapping = ref({}), key = ref(null), mode = ref('error'), result = ref(null), busy = ref(false), error = ref(''), done = ref(false)
const bulk = ref(false)
const path = suffix => `/platform/jobs/${suffix}?${selectedProjectParams()}`
let generation = 0
watch(open, value => { generation++; if (value) { file.value = null; fileId.value = null; headers.value = []; mapping.value = {}; key.value = props.table.fields.find(field => field.required && field.unique)?.key; result.value = null; error.value = ''; done.value = false } })
watch(selectedProjectId, () => { generation++; open.value = false })
async function run(operation) {
  const current = generation; busy.value = true; error.value = ''
  try { await operation(current) } catch (cause) { if (current === generation) error.value = cause.message }
  finally { busy.value = false }
}
function upload() { run(async current => {
  const selected = Array.isArray(file.value) ? file.value[0] : file.value
  if (!selected) return
  const data = await uploadFile(selected, { tableId: props.table.id })
  if (current !== generation) return
  fileId.value = data.file.id
  const preview = await postJson(path('imports/inspect/'), { table_id: props.table.id, file_id: fileId.value, bulk: bulk.value })
  if (current !== generation) return
  headers.value = preview.headers
  mapping.value = Object.fromEntries(headers.value.map(header => [header, props.table.fields.find(field => field.label === header || field.key === header)?.key || null]))
}) }
function preflight() { run(async current => {
  const data = await postJson(path('imports/inspect/'), { table_id: props.table.id, file_id: fileId.value, bulk: bulk.value, mapping: Object.fromEntries(Object.entries(mapping.value).filter(([,value]) => value)), key: key.value, mode: mode.value })
  if (current === generation) { result.value = data; if (data.async) done.value = true }
}) }
function submit() { run(async current => {
  await postJson(path(''), { kind: 'platform.import_records', payload: { token: result.value.token }, key: result.value.token.slice(-80), title: `导入 · ${props.table.name}` })
  if (current === generation) done.value = true
}) }
</script>
<template>
  <v-dialog v-model="open" max-width="760" scrollable :persistent="busy"><v-card title="导入记录"><v-card-text>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{ error }}</v-alert>
    <v-alert v-if="done" type="success" variant="tonal">{{result?.async ? '后台预检已提交，请在任务中心查看结果，通过后点击确认分批导入。' : '导入已提交，请到后台管理的任务中心查看执行结果。'}}</v-alert>
    <template v-else>
      <p class="mb-3">支持 UTF-8 CSV 和 XLSX 第一张工作表，每次最多 500 行。首行为列名，XLSX 公式请先转为值。预检不会保存业务记录。</p>
      <v-checkbox v-model="bulk" label="后台预检与分批导入（最多 10000 行）" :disabled="busy || !!headers.length" hide-details />
      <v-alert v-if="bulk" type="info" variant="tonal" class="my-3">每 100 行独立提交。中断或失败会保留已提交部分，可从任务中心续跑；不是整文件原子回滚。</v-alert>
      <template v-if="!headers.length"><v-file-input v-model="file" label="选择导入文件" accept=".csv,.xlsx" :disabled="busy" /><v-btn :disabled="!file" :loading="busy" @click="upload">读取文件</v-btn></template>
      <template v-else>
        <v-btn v-if="result?.error_file" :href="downloadUrl(result.error_file.id, result.error_file.version)" variant="tonal" class="mb-3">下载错误报告</v-btn>
        <div v-for="header in headers" :key="header" class="d-flex ga-3 align-center mb-2"><span style="min-width:140px">{{ header }}</span><v-select v-model="mapping[header]" :items="table.fields" item-title="label" item-value="key" label="目标字段（留空忽略）" clearable hide-details density="compact" :disabled="busy" @update:model-value="result = null" /></div>
        <v-select v-model="key" :items="table.fields.filter(field => field.unique && field.required)" item-title="label" item-value="key" label="匹配唯一键" :disabled="busy" @update:model-value="result = null" />
        <v-select v-model="mode" :items="[{title:'重复时报错',value:'error'},{title:'跳过已有记录',value:'skip'},{title:'更新已映射字段',value:'update'}]" label="重复处理" :disabled="busy" @update:model-value="result = null" />
        <v-btn :loading="busy" @click="preflight">预检</v-btn>
        <template v-if="result"><p class="my-3">新增 {{ result.created }} · 更新 {{ result.updated }} · 跳过 {{ result.skipped }}</p><v-alert v-for="entry in result.errors" :key="entry.row" type="error" variant="tonal" class="mb-2">第 {{ entry.row }} 行：{{ entry.error }}</v-alert><p v-if="result.token" class="text-caption">预检通过，30 分钟内有效。执行前仍会检查权限、表结构与记录版本；任一行失败整批回滚。</p></template>
      </template>
    </template>
  </v-card-text><v-card-actions><v-spacer /><v-btn :disabled="busy" @click="open = false">关闭</v-btn><v-btn v-if="result?.token && !done" color="primary" :loading="busy" @click="submit">确认导入</v-btn></v-card-actions></v-card></v-dialog>
</template>
