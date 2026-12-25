<script setup>
import PlatformIcon from './PlatformIcon.vue'
import { fileIconKey } from './catalog.js'
defineProps({name:String,size:{type:[String,Number],default:28},folder:Boolean})
</script>
<template><PlatformIcon :name="folder?'folder':fileIconKey(name)" :size="size"/></template>
