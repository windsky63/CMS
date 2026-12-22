<script setup>
import { ref } from 'vue'

defineProps({ text: String })
const label = ref(null)
const truncated = ref(false)
function measure() {
  truncated.value = !!label.value && label.value.scrollWidth > label.value.clientWidth
}
</script>

<template>
  <span ref="label" class="menu-label" tabindex="0" @mouseenter="measure" @focus="measure">
    {{ text }}
    <v-tooltip activator="parent" :text="text" :disabled="!truncated" location="end" />
  </span>
</template>

<style scoped>
.menu-label { display: block; flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
</style>
