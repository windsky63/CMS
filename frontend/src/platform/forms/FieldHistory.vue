<script setup>
import { computed } from 'vue'
import FieldValue from './FieldValue.vue'
import { canBackfillField, canConvertField } from './designDataChanges'
const props = defineProps({ field: Object, table: Object, original: Boolean, stored: Boolean, disabled: Boolean, canEditRecords: Boolean })
const model = defineModel()
const emit = defineEmits(['convert'])
const mode = computed({ get: () => model.value?.mode || 'none', set: value => { model.value = { ...model.value, mode: value } } })
const sources = computed(() => props.table.fields.filter(canConvertField))
</script>
<template>
  <div v-if="original && stored" class="field-history">
    <p>{{ $label('已有记录的字段不能直接修改类型、必填、唯一性或关联；转换时会新建字段并保留原值。') }}</p>
    <v-btn v-if="canConvertField(field)" variant="tonal" size="small" :disabled="disabled || !canEditRecords" @click="emit('convert')">{{ $label('转换并保留原字段') }}</v-btn>
  </div>
  <div v-else-if="!original && table?.id && canBackfillField(field)" class="field-history">
    <v-checkbox :model-value="mode !== 'none'" :label="$label('为已有记录填充值')" :disabled="disabled || !canEditRecords" hide-details @update:model-value="mode = $event ? 'default' : 'none'"/>
    <template v-if="mode !== 'none'">
      <v-select v-model="mode" :items="[{title:$label('统一填充值'),value:'default'},{title:$label('从原字段转换复制'),value:'copy'}]" :label="$label('历史数据处理方式')" :disabled="disabled" hide-details/>
      <v-select v-if="mode === 'copy'" :model-value="model?.source" :items="sources" item-title="label" item-value="key" :label="$label('转换来源字段')" :disabled="disabled" hide-details @update:model-value="model = {...model, source:$event}"/>
      <FieldValue v-else :model-value="model?.value" :field="field" :table="table" :label="$label('历史记录回填值')" :disabled="disabled" @update:model-value="model = {...model, value:$event}"/>
      <p>{{ $label('保存前先预览；只处理已有有效记录，不覆盖人工填写的新字段值，回收站记录保持原状。') }}</p>
    </template>
    <p v-if="!canEditRecords">{{ $label('处理历史数据需要查看和编辑记录权限。') }}</p>
  </div>
</template>
<style scoped>
.field-history{display:grid;gap:12px;margin:14px 0;padding:12px;border:1px solid var(--line);border-radius:8px;background:var(--panel-soft)}
.field-history p{margin:0;color:var(--muted);font-size:12px;line-height:1.7}.field-history .v-btn{justify-self:start}
</style>
