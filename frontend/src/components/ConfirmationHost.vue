<script setup>
import ConfirmDialog from './ConfirmDialog.vue'
import { activeConfirmation, finishConfirmation } from '../platform/confirmation'
</script>
<template><ConfirmDialog v-if="activeConfirmation" :title="activeConfirmation.title" :text="activeConfirmation.text" :confirm-text="activeConfirmation.confirmText" :cancel-text="activeConfirmation.cancelText" :color="activeConfirmation.color" :icon="activeConfirmation.icon" :model-value="true" @answer="finishConfirmation"/></template>
