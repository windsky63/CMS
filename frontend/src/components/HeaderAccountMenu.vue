<script setup>
import { computed, ref } from 'vue'
import { t } from '../i18n'
import { useRouter } from 'vue-router'
import { signOut } from '../services/authState'

const props = defineProps({ account: { type: Object, default: () => ({}) } })
const router = useRouter()
const opened = ref(false)
const busy = ref(false)
const error = ref('')
const displayName = computed(() => props.account.displayName?.trim() || props.account.username || t('userLabel'))
const avatarText = computed(() => {
  const name = displayName.value
  if (/\p{Script=Han}/u.test(name)) return Array.from(name).slice(-2).join('')
  const words = name.split(/\s+/).filter(Boolean)
  return (words.length > 1 ? `${Array.from(words[0])[0]}${Array.from(words[words.length - 1])[0]}` : Array.from(name).slice(0, 2).join('')).toUpperCase()
})
// Add future account actions here; the menu renders all entries consistently.
const actions = computed(() => [
  { key: 'settings', title: t('platformSettings'), icon: 'mdi-tune-variant', to: '/settings' },
  { key: 'management', title: t('management'), icon: 'mdi-cog-outline', to: '/management' },
  { key: 'logout', title: t('logoutAction'), icon: 'mdi-logout', logout: true },
])
async function activate(action) {
  if (busy.value) return
  error.value = ''
  if (!action.logout) { opened.value = false; await router.push(action.to); return }
  busy.value = true
  try {
    await signOut()
    opened.value = false
    await router.replace('/login')
  } catch (cause) { error.value = cause.message || '退出登录失败，请重试。' }
  finally { busy.value = false }
}
</script>

<template>
  <v-menu v-model="opened" location="bottom end" :close-on-content-click="false" :close-on-back="!busy">
    <template #activator="{ props: menuProps }">
      <v-btn v-bind="menuProps" icon variant="text" :aria-label="`${displayName}，${t('personalMenu')}`" v-tooltip:bottom="t('personalInfo')" class="account-trigger">
        <v-avatar color="primary" size="36" class="name-avatar"><span>{{ avatarText }}</span></v-avatar>
      </v-btn>
    </template>
    <v-card class="account-menu" width="288" max-width="calc(100vw - 24px)" elevation="6">
      <div class="account-profile">
        <v-avatar color="primary" size="48" class="name-avatar"><span>{{ avatarText }}</span></v-avatar>
        <div class="account-identity"><strong>{{ displayName }}</strong><span>{{t('accountLabel')}}：{{ account.username || '—' }}</span><span v-if="account.email">{{ account.email }}</span><small>{{ t(account.admin ? 'systemAdministrator' : 'ordinaryUser') }}</small></div>
      </div>
      <v-divider />
      <v-alert v-if="error" type="error" variant="tonal" density="compact" class="ma-3" role="alert">{{$label(error)}}</v-alert>
      <v-list density="compact" :aria-label="t('personalActions')">
        <v-list-item v-for="action in actions" :key="action.key" :title="action.title" :prepend-icon="action.icon" :disabled="busy" :class="{ 'logout-action': action.logout }" @click="activate(action)">
          <template v-if="action.logout && busy" #append><v-progress-circular size="16" width="2" indeterminate /></template>
        </v-list-item>
      </v-list>
    </v-card>
  </v-menu>
</template>

<style scoped>
.name-avatar { font-size:14px; font-weight:600; letter-spacing:1px; }
.account-menu { background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:10px !important; }
.account-profile { display:flex; align-items:center; gap:12px; padding:20px 18px; }
.account-identity { display:grid; gap:5px; min-width:0; overflow-wrap:anywhere; }
.account-identity strong { font-size:15px; }.account-identity span,.account-identity small { font-size:12px; color:var(--muted); }
.account-menu :deep(.v-list) { background:transparent; padding:6px; }
.account-menu :deep(.v-list-item) { border-radius:6px; }
.logout-action { color:rgb(var(--v-theme-error)); }
</style>
