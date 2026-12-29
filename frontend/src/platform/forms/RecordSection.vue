<script setup>
import {ref} from 'vue'
const open=ref(false)
</script>
<template>
 <section class="record-section">
  <button type="button" :aria-expanded="open" @click="open=!open">
   <v-icon :icon="open?'mdi-chevron-down':'mdi-chevron-right'" size="18"/>
   <span><slot name="heading"/></span>
  </button>
  <div v-if="open" class="record-content"><slot/></div>
 </section>
</template>
<style scoped>
.record-section{border-bottom:1px solid var(--line)}
button{display:flex;align-items:center;gap:8px;padding:12px 6px;width:100%;text-align:left;font-weight:500;color:var(--strong);border-radius:6px}
button:hover,button[aria-expanded=true]{background:var(--panel-soft)}
span{overflow-wrap:anywhere}.record-content{padding:16px 8px}
</style>
