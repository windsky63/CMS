<script setup>
import {onBeforeUnmount, ref, toRaw} from 'vue'

const props=defineProps({
  options:{type:Object,required:true},
  busy:Boolean,
  warning:String,
  hint:String,
  confirmLabel:String,
})
const emit=defineEmits(['confirm','begin'])
const open=ref(false)
const heading=ref('')
const key=ref('')
let snapshot

function show(actionKey,title){
  if(open.value||props.busy)return
  snapshot=structuredClone(toRaw(props.options))
  key.value=actionKey
  heading.value=title
  emit('begin')
  open.value=true
}
function cancel(){
  if(!open.value)return
  open.value=false
  Object.assign(props.options,snapshot)
  snapshot=null
}
function confirm(){
  if(!open.value||props.busy||props.warning)return
  open.value=false
  snapshot=null
  emit('confirm',key.value)
}
onBeforeUnmount(cancel)
defineExpose({show})
</script>

<template>
  <v-dialog :model-value="open" :aria-label="heading" max-width="940" scrollable
    @update:model-value="value=>{if(!value)cancel()}">
    <v-card class="generation-dialog">
      <v-card-title class="d-flex align-center">
        <v-icon icon="mdi-tune-variant" color="primary" size="20" class="mr-2"/>
        {{heading}}
        <v-spacer/>
        <v-btn icon="mdi-close" size="small" variant="text" :aria-label="$label('关闭')" @click="cancel"/>
      </v-card-title>
      <v-card-text>
        <p v-if="hint" class="generation-hint">{{hint}}</p>
        <slot/>
      </v-card-text>
      <v-card-actions>
        <span v-if="warning" role="status" class="generation-warning">{{warning}}</span>
        <v-spacer/>
        <v-btn variant="text" @click="cancel">{{ $label('取消') }}</v-btn>
        <v-btn variant="flat" color="primary" :disabled="busy||!!warning" :data-tour="'confirm-'+key" @click="confirm">
          {{confirmLabel||$label('确认生成')}}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.generation-hint{color:var(--muted);margin-bottom:14px;line-height:1.6}
.generation-warning{font-size:13px;color:rgb(var(--v-theme-error));white-space:normal}
.generation-dialog .v-card-actions{flex-wrap:wrap}
@media(max-width:600px){.generation-warning{flex-basis:100%}}
</style>
