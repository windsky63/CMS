<script setup>
import { computed } from 'vue'
import { iconDefinition } from './catalog.js'
const props=defineProps({name:{type:String,default:'file'},size:{type:[String,Number],default:24}})
const icon=computed(()=>iconDefinition(props.name))
</script>
<template><svg v-if="icon.svg" class="platform-icon" viewBox="0 0 24 24" :width="size" :height="size" aria-hidden="true" v-html="icon.svg"/><v-icon v-else class="platform-icon" :icon="icon.mdi" :size="size" :style="{color:icon.color}" aria-hidden="true"/></template>
<style scoped>.platform-icon{flex-shrink:0;vertical-align:middle}</style>
