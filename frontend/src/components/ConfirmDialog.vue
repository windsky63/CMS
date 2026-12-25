<script setup>
import { ref } from 'vue'
defineProps({modelValue:Boolean,title:String,text:String,confirmText:{type:String,default:'确定'},cancelText:{type:String,default:'取消'},color:{type:String,default:'primary'},icon:{type:String,default:'mdi-alert-circle'}})
const emit=defineEmits(['answer'])
const cancelButton=ref(null)
function focusCancel(){cancelButton.value?.$el?.focus()}
</script>
<template>
  <v-dialog :model-value="modelValue" max-width="520" persistent class="platform-confirm-dialog" @after-enter="focusCancel" @keydown.esc.stop.prevent="emit('answer',false)">
    <v-card class="confirm-card" role="alertdialog" :aria-label="$label(title)">
      <div class="confirm-content"><v-icon :icon="icon" color="#efa62e" size="30"/><div><h2>{{ $label(title) }}</h2><p>{{ $label(text) }}</p><slot/></div></div>
      <v-card-actions><v-spacer/><v-btn ref="cancelButton" variant="outlined" data-tour="cancel-operation" @click="emit('answer',false)">{{ $label(cancelText) }}</v-btn><v-btn data-tour="confirm-operation" :color="color" variant="flat" @click="emit('answer',true)">{{ $label(confirmText) }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>
</template>
<style scoped>
.confirm-content{display:grid;grid-template-columns:30px minmax(0,1fr);gap:16px;padding:30px 30px 18px}.confirm-content h2{margin:0;font-size:20px;font-weight:700;line-height:1.5}.confirm-content p{margin:16px 0 0;font-size:15px;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}
.confirm-card :deep(.v-card-actions){background:var(--panel);border-top:0;padding:10px 30px 28px}.confirm-card :deep(.v-card-actions .v-btn){min-width:80px;min-height:38px}
@media(max-width:600px){.confirm-content{padding:24px 20px 12px;gap:12px}.confirm-content h2{font-size:18px}.confirm-card :deep(.v-card-actions){padding:10px 20px 24px}}
</style>
<style>
.platform-confirm-dialog.v-dialog > .v-overlay__content > .v-card.confirm-card > .v-card-actions{background:var(--panel);border-top:0;padding:10px 30px 28px}
.platform-confirm-dialog.v-dialog > .v-overlay__content > .v-card.confirm-card > .v-card-actions > .v-btn{min-width:80px;min-height:40px;border-radius:8px!important}
.platform-confirm-dialog .confirm-card .v-card-actions>.v-btn--variant-outlined{border-color:var(--line)}
@media(max-width:600px){.platform-confirm-dialog.v-dialog>.v-overlay__content>.v-card.confirm-card>.v-card-actions{padding:10px 20px 24px}}
</style>
