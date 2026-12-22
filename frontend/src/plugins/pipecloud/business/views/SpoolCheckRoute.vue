<script setup>
import { defineAsyncComponent } from 'vue'
import { useRouter } from '../routing.js'
import { useDisplay } from 'vuetify'
import { t } from '../services/pipecloudState'

const router = useRouter()
const { smAndDown: isMobile } = useDisplay()
const SpoolCheck = defineAsyncComponent(() => import('./SpoolCheck/index.vue'))
</script>

<template>
  <v-dialog
    v-if="isMobile"
    :model-value="true"
    fullscreen
    persistent
    transition="dialog-bottom-transition"
  >
    <v-card class="spool-check-mobile-notice">
      <v-icon icon="mdi-monitor-cellphone-off" color="primary" size="64" />
      <h1>{{ t('mobileSpoolCheckTitle') }}</h1>
      <p>{{ t('mobileSpoolCheckDescription') }}</p>
      <v-btn
        color="primary"
        prepend-icon="mdi-arrow-left"
        size="large"
        @click="router.push('/pipecloud/home')"
      >
        {{ t('mobileSpoolCheckReturn') }}
      </v-btn>
    </v-card>
  </v-dialog>

  <SpoolCheck v-else />
</template>

<style scoped>
.spool-check-mobile-notice {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 18px;
  min-height: 100dvh;
  padding: 32px 24px;
  background: var(--panel);
  color: var(--text);
  text-align: center;
}

.spool-check-mobile-notice h1 {
  max-width: 520px;
  margin: 0;
  color: var(--strong);
  font-size: clamp(24px, 7vw, 34px);
}

.spool-check-mobile-notice p {
  max-width: 520px;
  margin: 0 0 8px;
  color: var(--muted);
  font-size: 15px;
  line-height: 1.7;
}
</style>
