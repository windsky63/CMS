<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { requestJson } from '../../api/http'
import { listTemplates, getTemplate, deleteTemplate } from './templateApi'
const props = defineProps({ projectId: [Number, String], disabled: Boolean, manage: Boolean })
const selection = defineModel({ default: null })
const templates = ref([]), selected = ref(null), detail = ref(null), targets = ref([]), bindings = ref({})
const loading = ref(false), error = ref(''), search = ref(''), page = ref(1), total = ref(0)
const targetChoices = computed(() => targets.value.map(item => ({ title: item.name, value: item.key })))
let generation = 0
async function load() {
  const current = ++generation
  if (!props.projectId) return
  loading.value = true; error.value = ''
  try {
    const [catalog, forms] = await Promise.all([listTemplates(props.projectId, { search: search.value || '', page: page.value }), requestJson(`/business-tables/?project_id=${props.projectId}&statistics=false`)])
    if (current !== generation) return
    templates.value = catalog.templates; total.value = catalog.total; targets.value = forms.targets
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}
let sequence = 0
async function choose(id) {
  const current = ++sequence
  selected.value = id; detail.value = null; bindings.value = {}; selection.value = id ? { id, revision: null, bindings: {}, ready: false } : null
  if (!id) return
  loading.value = true; error.value = ''
  try {
    const result = await getTemplate(props.projectId, id)
    if (current !== sequence) return
    detail.value = result.template
    publish()
  } catch (cause) { if (current === sequence) error.value = cause.message }
  finally { if (current === sequence) loading.value = false }
}
function publish() {
  selection.value = detail.value ? { id: detail.value.id, revision: detail.value.revision, bindings: { ...bindings.value }, ready: detail.value.dependencies.every(item => bindings.value[item.key]) } : null
}
async function remove() {
  if (!detail.value || !window.confirm(`删除模板“${detail.value.name}”？已创建的表单不受影响。`)) return
  loading.value = true; error.value = ''
  try { await deleteTemplate(props.projectId, detail.value); await choose(null); await load() }
  catch (cause) { error.value = cause.message }
  finally { loading.value = false }
}
watch(bindings, publish, { deep: true })
watch(() => props.projectId, () => { sequence++; selected.value = null; detail.value = null; bindings.value = {}; selection.value = null; page.value = 1; load() }, { immediate: true })
onBeforeUnmount(() => { generation++; sequence++ })
</script>
<template>
  <div class="template-picker">
    <div class="template-picker-heading"><span class="template-library-icon"><v-icon icon="mdi-file-document-multiple-outline" size="24"/></span><div><h3> {{ $label("选择表单模板") }} </h3><p> {{ $label("从可复用的结构开始，快速搭建新表单") }} </p></div><v-chip size="small" variant="tonal">{{total}} {{ $label("个模板") }} </v-chip></div>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
    <div class="template-search"><v-text-field v-model="search" :label="$label(&quot;搜索模板&quot;)" hide-details clearable :disabled="disabled || loading" @keydown.enter="page = 1; load()"/><v-btn variant="tonal" :disabled="disabled || loading" @click="page = 1; load()"> {{ $label("搜索") }} </v-btn></div>
    <v-select :model-value="selected" :items="templates" item-title="name" item-value="id" :label="$label(&quot;表单模板&quot;)" :placeholder="$label(&quot;留空创建空白表单&quot;)" clearable :loading="loading" :disabled="disabled || loading" hide-details class="template-selector" @update:model-value="choose">
      <template #prepend-inner><v-icon icon="mdi-file-document-outline" color="primary" size="20"/></template>
      <template #item="{props:itemProps,item}"><v-list-item v-bind="itemProps" :aria-label="item.raw.name" prepend-icon="mdi-file-document-outline" :subtitle="$label(&quot;{p0} 个字段{p1}&quot;,{p0:(item.raw.field_count),p1:(item.raw.dependencies.length ? ` · ${item.raw.dependencies.length} 个关联` : '')})"/></template>
    </v-select>
    <v-pagination v-if="total > 50" v-model="page" :length="Math.ceil(total / 50)" :disabled="disabled || loading" @update:model-value="load"/>
    <template v-if="detail">
      <section class="template-preview-card"><div class="template-preview-heading"><div><span class="template-eyebrow"> {{ $label("模板预览") }} </span><h4>{{detail.name}}</h4></div><v-chip size="small" color="primary" variant="tonal">{{detail.field_count}} {{ $label("个字段") }} </v-chip></div>
      <p class="template-note">{{ detail.description || $label("复用字段、控件和显示设置，不复制业务记录、审批流程或权限。") }}</p>
      <v-table density="compact" class="template-preview"><thead><tr><th> {{ $label("字段") }} </th><th> {{ $label("类型") }} </th><th> {{ $label("约束") }} </th></tr></thead><tbody><tr v-for="field in detail.definition.fields" :key="field.key"><td><span class="template-field-dot"/>{{ field.label }}</td><td><span class="template-field-type">{{({text:$label('文本'),integer:'整数',number:'数字',money:'金额',date:'日期',datetime:'日期时间',boolean:'是/否',enum:'选项',dictionary:'字典',member:'人员',attachment:'附件',json:'JSON'})[field.type] || field.type}}</span></td><td><span v-if="field.unique" class="template-rule is-key"><v-icon icon="mdi-key-outline" size="13"/> {{ $label("唯一") }} </span><span v-if="field.required" class="template-rule"> {{ $label("必填") }} </span><span v-if="!field.unique&&!field.required" class="template-field-optional"> {{ $label("可选") }} </span></td></tr></tbody></v-table></section>
      <v-select v-for="dependency in detail.dependencies" :key="dependency.key" v-model="bindings[dependency.key]" :items="targetChoices" :label="$label(&quot;关联目标：{p0}&quot;,{p0:(dependency.name)})" :disabled="disabled || loading" hide-details/>
      <p v-if="detail.dependencies.length" class="template-note"> {{ $label("请选择当前应用中可访问的目标表；后端会重新校验唯一键、字段类型和权限。") }} </p>
      <v-btn v-if="manage && detail.can_manage" color="error" variant="text" :disabled="disabled || loading" @click="remove"> {{ $label("删除此模板") }} </v-btn>
    </template>
    <div v-else-if="!loading && !templates.length" class="template-empty"><v-icon icon="mdi-file-document-plus-outline" size="34"/><strong> {{ $label("模板库还是空的") }} </strong><p> {{ $label("可以先设计模板，或将现有表单保存为模板。") }} </p></div>
  </div>
</template>
<style scoped>
.template-picker{min-width:0;grid-template-columns:minmax(0,1fr);display:grid;gap:16px;padding:20px;border:1px solid var(--line);border-radius:14px;background:var(--panel)}.template-picker-heading{display:flex;gap:12px;align-items:center}.template-picker-heading>div{min-width:0;flex:1}.template-library-icon{width:44px;height:44px;flex-shrink:0;display:grid;place-items:center;border-radius:12px;background:rgba(var(--v-theme-primary),.08);color:rgb(var(--v-theme-primary))}.template-picker-heading h3{font-size:15px;font-weight:600;margin:0}.template-picker-heading p{font-size:12px;color:var(--muted);margin:4px 0 0}.template-picker-heading>.v-chip{margin-left:auto;flex-shrink:0}.template-search{display:flex;gap:12px;align-items:center}.template-search>.v-input{min-width:0;flex:1}.template-selector :deep(.v-field){border-radius:10px}.template-note{font-size:12px;color:var(--muted);line-height:1.7;margin:0;padding:0 16px 14px}.template-preview-card{border:1px solid var(--line);border-radius:12px;overflow:hidden}.template-preview-heading{padding:16px;display:flex;align-items:center;justify-content:space-between;gap:12px;background:rgba(var(--v-theme-primary),.025)}.template-eyebrow{font-size:10px;font-weight:700;letter-spacing:.1em;color:rgb(var(--v-theme-primary))}.template-preview-heading>div{min-width:0;flex:1}.template-preview-heading h4{overflow-wrap:anywhere;font-size:15px;font-weight:600;margin:5px 0 0}.template-preview{max-height:260px;overflow:auto;background:transparent}.template-preview :deep(th){font-size:11px;color:var(--muted);font-weight:500;background:rgba(var(--v-theme-on-surface),.025)}.template-preview :deep(td){font-size:13px}.template-field-dot{display:inline-block;width:6px;height:6px;border-radius:2px;background:rgba(var(--v-theme-primary),.6);margin-right:9px}.template-field-type{font-size:11px;color:var(--muted)}.template-rule{display:inline-flex;align-items:center;gap:3px;padding:2px 5px;margin:2px 4px 2px 0;border-radius:4px;font-size:10px;background:rgba(var(--v-theme-on-surface),.05);color:var(--muted);white-space:nowrap}.template-rule.is-key{background:rgba(var(--v-theme-primary),.08);color:rgb(var(--v-theme-primary))}.template-field-optional{font-size:11px;color:var(--muted)}.template-empty{padding:22px 12px;text-align:center;display:grid;gap:9px;justify-items:center;color:var(--muted);border-radius:10px;border:1px dashed var(--line)}.template-empty strong{font-weight:500;font-size:14px}.template-empty p{font-size:12px;margin:0}@media(max-width:600px){.template-picker{padding:14px;gap:14px}.template-picker-heading{flex-wrap:wrap}.template-picker-heading>.v-chip{margin-left:56px}.template-search{gap:8px}.template-note{font-size:12px}.template-preview :deep(th),.template-preview :deep(td){padding-left:10px;padding-right:10px}}
</style>
