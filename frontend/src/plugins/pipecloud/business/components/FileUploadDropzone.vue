<script setup>
import { ref } from 'vue'
import FileUpload from '../../../../platform/files/FileUpload.vue'
const props = defineProps({
  files: { type: Array, default: () => [] },
  accept: { type: String, default: '' },
  multiple: { type: Boolean, default: true },
  disabled: Boolean,
  title: { type: String, default: '' },
  hint: { type: String, default: '' },
  maxDisplayFiles: { type: Number, default: 5 },
})
const emit = defineEmits(['files-selected'])
const upload = ref(null)
defineExpose({
  openFilePicker: () => upload.value?.openFilePicker(),
  openFolderPicker: () => upload.value?.openFolderPicker(),
})
</script>
<template>
  <FileUpload ref="upload" class="file-upload-dropzone" :model-value="multiple ? files : files[0]" :accept="accept" :multiple="multiple" :disabled="disabled" :title="title" :hint="hint" :append="false" @update:model-value="emit('files-selected', Array.isArray($event) ? $event : $event ? [$event] : [])"/>
</template>
