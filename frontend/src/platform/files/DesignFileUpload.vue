<script setup>
import FileUpload from './FileUpload.vue'
const model = defineModel({ default: null })
</script>
<template>
  <FileUpload v-model="model" class="design-upload" :label="$label('PCF / IDF 设计文件')" accept=".pcf,.idf" :hint="$label('单文件最大 1 GiB，文件数量不限')" :max-file-bytes="1073741824">
    <template #file="slotProps"><slot name="file" v-bind="slotProps"/></template>
  </FileUpload>
</template>
