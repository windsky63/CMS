<script setup>
import Inbox from './Inbox.vue'
</script>
<template><div class="message-center-page"><header class="message-center-heading"><v-btn icon="mdi-arrow-left" variant="text" to="/home" :aria-label="$label('返回首页')"/><h1>{{ $label('消息中心') }}</h1></header><section class="message-center-body"><Inbox :compact="false"/></section></div></template>
<style scoped>
.message-center-page{max-width:1440px;margin:0 auto}.message-center-heading{display:flex;align-items:center;gap:12px;margin-bottom:24px}.message-center-heading h1{font-size:22px;font-weight:600}.message-center-body{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:28px;min-height:65vh}@media(max-width:700px){.message-center-body{padding:16px}.message-center-heading{margin-bottom:16px}}
</style>
