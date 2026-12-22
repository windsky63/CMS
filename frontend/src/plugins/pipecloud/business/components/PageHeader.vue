<script setup>
import {computed,inject,onMounted,onBeforeUnmount} from 'vue'
const sharedHeader=inject('pipecloud.pageHeader',null)
const owner=Symbol('page-header')
onMounted(()=>sharedHeader?.claim(owner))
onBeforeUnmount(()=>sharedHeader?.release(owner))
const props=defineProps({
  title: {
    type: String,
    required: true,
  },
  description: {
    type: String,
    default: '',
  },
})
const displayTitle=computed(()=>{const project=sharedHeader?.projectName?.value;return project?`${props.title}（${project}）`:props.title})
</script>

<template>
  <template v-if="sharedHeader">
    <Teleport :to="sharedHeader.titleTarget" defer><h1>{{displayTitle}}</h1><InfoTooltip v-if="description" :text="description" location="bottom"/></Teleport>
    <Teleport v-if="$slots.actions" :to="sharedHeader.actionsTarget" defer><slot name="actions"/></Teleport>
  </template>
  <header v-else class="page-header">
    <div>
      <div class="page-title-row">
        <h1>{{ title }}</h1>
        <InfoTooltip v-if="description" :text="description" location="bottom" />
      </div>
    </div>
    <div v-if="$slots.actions" class="page-header-actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<style scoped>
.page-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 18px;
}

.page-header > div:first-child {
  min-width: 0;
}

.page-header h1 {
  margin: 0;
  font-size: 26px;
  line-height: 1.25;
  letter-spacing: 0;
}

.page-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.page-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

@media (max-width: 600px) {
  .page-header {
    align-items: stretch;
    flex-direction: column;
    gap: 12px;
    margin-bottom: 12px;
  }

  .page-header h1 {
    font-size: 22px;
  }

  .page-header-actions {
    width: 100%;
    flex-wrap: wrap;
    gap: 8px;
  }

  .page-header-actions :deep(.v-btn) {
    flex: 1 1 auto;
  }

  .page-header-actions :deep(.v-input) {
    width: 100% !important;
    flex: 1 1 100% !important;
  }
}
</style>
