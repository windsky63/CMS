<script setup>
import { useConfirmation } from '../../../../platform/confirmation'
import { t } from '../services/pipecloudState'
const confirm = useConfirmation()
function open(options={}) { return confirm({title:t('unsyncedEditTitle'),text:t('unsavedLeaveConfirm'),confirmText:t('continueDiscard'),...options}) }
defineExpose({open})
</script>
<template><span hidden/></template>
