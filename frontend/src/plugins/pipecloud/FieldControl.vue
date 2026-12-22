<script setup>
defineProps({modelValue:[String,Number],field:Object,disabled:Boolean})
defineEmits(['update:modelValue'])
</script>
<template>
  <v-textarea v-if="field.control==='pipecloud.json'" :model-value="modelValue" :label="field.label" :disabled="disabled" hint="填写有效 JSON，例如 [] 或 {}" persistent-hint auto-grow rows="3" @update:model-value="$emit('update:modelValue',$event)"/>
  <v-text-field v-else :model-value="modelValue" :label="field.label" :disabled="disabled" :type="field.type==='number'?'number':'text'" :hint="field.control==='pipecloud.datetime'?'ISO 日期时间，例如 2026-12-17T09:00:00+08:00':'填写整数'" persistent-hint @update:model-value="$emit('update:modelValue',$event)"/>
</template>
