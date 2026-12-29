<script setup>
import {ref} from 'vue'
defineProps({heading:{type:String,required:true},icon:{type:String,default:'mdi-tune-variant'},width:{type:Number,default:840},disabled:Boolean})
const open=ref(false)
function dismiss(event){
 if(event.defaultPrevented||event.isComposing||event.target.closest('[aria-expanded="true"]'))return
 event.stopPropagation()
 open.value=false
}
</script>
<template>
 <v-dialog v-model="open" class="action-drawer" :width="width" :aria-label="heading" transition="slide-x-reverse-transition" scrollable>
  <template #activator="{props}">
   <v-btn v-bind="props" :disabled="disabled" :prepend-icon="icon" variant="text" color="primary" class="drawer-trigger">{{heading}}</v-btn>
  </template>
  <v-card class="action-sheet" rounded="0" @keydown.esc="dismiss">
   <div class="sheet-heading">
    <v-icon :icon="icon" color="primary" size="20"/>
    <h2>{{heading}}</h2>
    <v-btn icon="mdi-close" variant="text" size="small" :aria-label="$label('关闭')" @click="open=false"/>
   </div>
   <v-card-text class="sheet-body"><slot/></v-card-text>
  </v-card>
 </v-dialog>
</template>
<style scoped>
.action-sheet{height:100%;color:var(--text);background:var(--panel)}
.sheet-heading{flex:none;display:flex;align-items:center;padding:14px 20px;gap:10px;border-bottom:1px solid var(--line)}
.sheet-heading h2{font-size:16px;flex:1;overflow-wrap:anywhere}
.action-sheet .sheet-body{padding:20px 24px;overscroll-behavior:contain}
.sheet-body :deep(pre){white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:600px){.action-sheet .sheet-body{padding:16px}.sheet-heading{padding:10px 14px}}
</style>
