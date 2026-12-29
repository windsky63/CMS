<script setup>
import {translateUi} from '../../i18n'
import { computed, nextTick, ref, useId } from 'vue'
import { t } from '../../i18n'
import SelectedFiles from './SelectedFiles.vue'
const props = defineProps({
  label: { type: String, default: '' },
  accept: { type: String, default: '' }, multiple: Boolean, disabled: Boolean,
  hint: { type: String, default: '' },
  editable: Boolean,
  append: { type: Boolean, default: true },
  title: { type: String, default: '' },
  maxFileBytes: { type: Number, default: 0 },
})
const model = defineModel({ default: null })
const folderEnabled = ref(false)
const input = ref(null), folderInput = ref(null), dragging = ref(false), error = ref(''), inputId = useId()
const files = computed(() => Array.isArray(model.value) ? model.value : model.value ? [model.value] : [])
function choose() { if (!props.disabled) input.value?.click() }
function receive(values) {
  if (props.disabled) return
  error.value = ''
  const incoming = Array.from(values || [])
  if (!incoming.length) return
  const extensions = props.accept.split(',').map(value => value.trim().toLowerCase()).filter(Boolean)
  if (extensions.length && incoming.some(file => !extensions.some(extension => extension.startsWith('.') ? file.name.toLowerCase().endsWith(extension) : extension.endsWith('/*') ? file.type.toLowerCase().startsWith(extension.slice(0, -1)) : file.type.toLowerCase() === extension))) { error.value = translateUi('请选择 {accept} 格式的文件',{accept:props.accept}); return }
  if (!props.multiple && incoming.length > 1) { error.value = '此处每次只能选择一个文件'; return }
  const next = props.multiple && props.append ? [...files.value] : []
  for (const file of incoming) if (!next.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified && (item.webkitRelativePath || '') === (file.webkitRelativePath || ''))) next.push(file)
  if (props.maxFileBytes && next.some(file => file.size > props.maxFileBytes)) { error.value = props.maxFileBytes === 1073741824 ? '单个文件不能超过 1 GiB' : translateUi('单个文件不能超过 {size} MB', {size: props.maxFileBytes / 1048576}); return }
  model.value = props.multiple ? next : next[0]
}
function changed(event) { receive(event.target.files); event.target.value = '' }
defineExpose({ openFilePicker: choose, openFolderPicker: async () => { if (!props.disabled) { folderEnabled.value = true; await nextTick(); folderInput.value?.click() } } })
function dropped(event) { dragging.value = false; receive(event.dataTransfer.files) }
function remove(index) { if (props.disabled) return; const next = files.value.filter((_,i) => i !== index); model.value = props.multiple ? next : null; error.value = '' }
</script>
<template>
  <section class="file-upload" :class="{ 'is-disabled': disabled, 'has-files': files.length }" :aria-labelledby="label ? `${inputId}-label` : undefined">
    <div v-if="label" class="upload-heading"><span :id="`${inputId}-label`">{{label}}</span><span v-if="accept" class="upload-meta">{{accept.replaceAll('.', '').replaceAll(',', ' / ').toUpperCase()}}</span></div>
    <input :id="inputId" ref="input" class="upload-native" type="file" tabindex="-1" :aria-label="label || t('chooseFiles')" :accept="accept" :multiple="multiple" :disabled="disabled" @change="changed"/>
    <input v-if="folderEnabled" ref="folderInput" type="file" hidden webkitdirectory multiple :accept="accept" :disabled="disabled" @change="changed"/>
    <div class="upload-dropzone" role="button" :tabindex="disabled ? -1 : 0" :aria-disabled="disabled" :class="{'is-dragging': dragging}" @click="choose" @keydown.enter.self.prevent="choose" @keydown.space.self.prevent="choose" @paste="receive($event.clipboardData?.files)" @dragover.prevent="!disabled && (dragging = true)" @dragleave.prevent="dragging = false" @drop.prevent="dropped">
      <v-btn class="upload-symbol" variant="outlined" icon="mdi-plus" :aria-label="t(files.length && !multiple ? 'replaceFile' : 'chooseFiles')" v-tooltip:bottom="t(files.length &amp;&amp; !multiple ? 'replaceFile' : 'chooseFiles')" :disabled="disabled" @click.stop="choose"/>
      <div class="upload-copy"><strong>{{ title || t('uploadTitle') }}</strong><p v-if="hint">{{hint}}</p></div>
    </div>
    <v-alert v-if="error" type="error" variant="tonal" density="compact" role="alert" class="mt-3">{{$label(error)}}</v-alert>
    <SelectedFiles :files="files" :disabled="disabled" :editable="editable" @remove="remove" @clear="model = multiple ? [] : null; error = ''"><template #row="slotProps"><slot name="file" v-bind="slotProps"/></template></SelectedFiles>
  </section>
</template>
<style scoped>
.file-upload { margin: 0 0 24px; min-width: 0; }
.upload-heading { display: flex; gap: 12px; align-items: center; justify-content: space-between; margin-bottom: 10px; font-size: 14px; font-weight: 600; }
.upload-meta { font-size: 11px; letter-spacing: .08em; font-weight: 600; color: var(--muted); background: rgba(var(--v-theme-primary), .06); border-radius: 5px; padding: 4px 8px; }
.upload-native { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.upload-dropzone { display: flex; align-items: center; gap: 14px; border: 1.5px dashed rgba(var(--v-theme-primary), .35); border-radius: 9px; padding: 16px 18px; cursor: pointer; background: var(--panel); transition: background .15s, border-color .15s; }
.upload-dropzone:focus-visible,
.upload-dropzone.is-dragging { background: rgba(var(--v-theme-primary), .1); border-color: rgb(var(--v-theme-primary)); }
.upload-symbol { display: grid; place-items: center; flex-shrink: 0; width: 42px; height: 42px; color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .08); border-radius: 8px; }
.upload-copy { flex: 1; min-width: 0; display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
.upload-copy strong { font-size: 15px; font-weight: 600; }
.upload-copy p { font-size: 12px; line-height: 1.7; color: var(--muted); margin: 0; }
.is-disabled .upload-dropzone { opacity: .55; cursor: default; }
.is-disabled .upload-dropzone.is-dragging { background: transparent; }
@media (max-width: 640px) {
  .upload-dropzone { padding: 12px; gap: 12px; }
  .upload-symbol { width: 40px; height: 40px; border-radius: 12px; }
  .upload-heading { align-items: flex-start; }
  .upload-meta { white-space: nowrap; }
  .upload-copy strong { font-size: 14px; }
}
</style>
