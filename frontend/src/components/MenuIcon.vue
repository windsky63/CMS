<script setup>
import { coloredMenuIcons } from '../platform/coloredMenuIcons'
defineProps({name:String,color:String})
</script>
<template><svg viewBox="0 0 24 24" width="22" height="22" style="flex-shrink:0" aria-hidden="true" v-html="coloredMenuIcons[name] || coloredMenuIcons.document"/></template>
