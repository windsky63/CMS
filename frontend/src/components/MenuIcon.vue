<script setup>
import PlatformIcon from '../platform/icons/PlatformIcon.vue'
import { coloredMenuIcons } from '../platform/icons/catalog.js'
defineProps({name:String,color:String})
</script>
<template><PlatformIcon :name="`menu/${coloredMenuIcons[name]?name:'document'}`" :size="22"/></template>
