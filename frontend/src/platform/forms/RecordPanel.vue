<script setup>
defineProps({ modelValue: Boolean, persistent: Boolean })
defineEmits(['update:modelValue'])
</script>
<template>
  <v-dialog :model-value="modelValue" :persistent="persistent" class="record-side-panel" scrollable transition="slide-x-reverse-transition" @update:model-value="$emit('update:modelValue',$event)">
    <slot/>
  </v-dialog>
</template>
<style>
.record-side-panel.v-dialog>.v-overlay__content{position:absolute;inset:0 0 0 auto;margin:0;width:1080px;max-width:calc(100vw - 96px);height:100dvh;max-height:100dvh}
.record-side-panel.v-dialog>.v-overlay__content>.v-card{height:100%;max-height:100%;border:0;border-radius:16px 0 0 16px!important;background:var(--panel);display:flex;flex-direction:column;box-shadow:-8px 0 40px #15274420}
.record-side-panel .v-card-text{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain}
@media(max-width:600px){.record-side-panel.v-dialog>.v-overlay__content{width:100vw;max-width:100vw}.record-side-panel.v-dialog>.v-overlay__content>.v-card{border-radius:0!important}}
</style>
