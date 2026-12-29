<script setup>
import {ref} from 'vue'
defineProps({label:{type:String,required:true}})
const query=defineModel({type:String,default:''})
const open=ref(false),input=ref(null)
</script>
<template>
 <v-menu v-model="open" location="bottom end" :offset="6" :close-on-content-click="false" @after-enter="input?.focus()"
   :content-props="{role:'dialog','aria-label':label}">
  <template #activator="{props}">
   <v-btn v-bind="props" :aria-label="label" aria-haspopup="dialog" v-tooltip:bottom="label" icon size="small"
    :color="query.trim()||open?'primary':undefined" :variant="query.trim()||open?'tonal':'text'">
    <v-badge :model-value="!!query.trim()" color="primary" dot><v-icon icon="mdi-magnify" size="21"/></v-badge>
   </v-btn>
  </template>
  <v-sheet rounded="lg" class="pa-3" width="340" max-width="90vw">
   <v-text-field ref="input" :model-value="query" :label="label" prepend-inner-icon="mdi-magnify" clearable hide-details density="compact"
    @update:model-value="query=$event||''" @keydown.enter.stop="!$event.isComposing&&(open=false)"/>
  </v-sheet>
 </v-menu>
</template>
