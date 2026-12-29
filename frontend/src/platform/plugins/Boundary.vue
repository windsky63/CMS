<script setup>
import {ref,onErrorCaptured} from 'vue'
defineProps({pluginId:String})
const error=ref(false),attempt=ref(0)
onErrorCaptured(()=>{error.value=true;return false})
function retry(){error.value=false;attempt.value++}
</script>
<template><v-alert v-if="error" type="error" variant="tonal">{{pluginId}} {{ $label("功能显示失败，其他功能仍可使用。") }} <v-btn variant="text" @click="retry"> {{ $label("重试") }} </v-btn></v-alert><div v-else :key="attempt" class="plugin-boundary"><slot/></div></template>
