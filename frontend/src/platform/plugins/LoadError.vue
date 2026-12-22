<script setup>
import { pluginLoadError } from './registry'
function reload(){window.location.reload()}
</script>
<template><v-card title="功能加载失败"><v-card-text>{{pluginLoadError||'请刷新页面重试'}}</v-card-text><v-card-actions><v-btn @click="reload">刷新页面</v-btn></v-card-actions></v-card></template>
