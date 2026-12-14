<script setup>
import { computed, inject, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { setSelectedProjectId } from '../services/projectState'

defineProps({ management: Boolean })
const { apps, account, loading, reload, create } = inject('erpApps')
const router = useRouter()
const search = ref('')
const entrySearch = ref('')
const tab = ref('todo')
const favoritesOpen = ref(false)
const shortcutsOpen = ref(false)
const favorites = ref([])
const shortcutIds = ref([])
const filtered = computed(() => apps.value.filter(app => app.project_name.toLowerCase().includes(search.value.trim().toLowerCase())))
const favoriteApps = computed(() => apps.value.filter(app => favorites.value.includes(app.id)))
const shortcutApps = computed(() => apps.value.filter(app => shortcutIds.value.includes(app.id) && app.project_name.includes(entrySearch.value.trim())))
const colors = ['blue', 'green', 'orange', 'purple', 'pink']
const greeting = computed(() => {
  const hour = Number(new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', hour: 'numeric', hourCycle: 'h23' }).format(new Date()))
  return hour < 12 ? '上午好' : hour < 18 ? '下午好' : '晚上好'
})
const storageKey = computed(() => `erp.home.${account.value.username || 'anonymous'}`)
watch(storageKey, key => {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || '{}')
    favorites.value = Array.isArray(saved.favorites) ? saved.favorites : []
    shortcutIds.value = Array.isArray(saved.shortcuts) ? saved.shortcuts : []
  } catch { favorites.value = []; shortcutIds.value = [] }
}, { immediate: true })
function toggle(id, target) {
  target.value = target.value.includes(id) ? target.value.filter(value => value !== id) : [...target.value, id]
  localStorage.setItem(storageKey.value, JSON.stringify({ favorites: favorites.value, shortcuts: shortcutIds.value }))
}
function toggleFavorite(id) { toggle(id, favorites) }
function toggleShortcut(id) { toggle(id, shortcutIds) }
function open(app, path = '/tables') {
  setSelectedProjectId(app.id)
  router.push(path)
}
</script>

<template>
  <div class="home-page">
    <section class="home-card applications">
      <div class="card-heading">
        <h1>{{ management ? '应用管理' : '全部应用' }}</h1>
        <div class="heading-actions">
          <v-text-field v-model="search" placeholder="搜索应用" aria-label="搜索应用" prepend-inner-icon="mdi-magnify" hide-details density="compact" variant="solo-filled" flat class="app-search" />
          <v-btn v-if="management && account.admin" color="primary" prepend-icon="mdi-plus" @click="create">创建应用</v-btn>
          <v-btn icon="mdi-refresh" size="small" variant="text" :loading="loading" aria-label="刷新应用" @click="reload" />
        </div>
      </div>
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <div v-if="filtered.length" class="application-grid">
        <button v-for="(app, index) in filtered" :key="app.id" class="application-tile" @click="open(app)">
          <span class="application-icon" :class="colors[index % colors.length]"><v-icon icon="mdi-apps" size="30" /></span>
          <span class="application-name">{{ app.project_name }}</span>
        </button>
      </div>
      <div v-else-if="!loading" class="empty-state apps-empty"><v-icon icon="mdi-apps" size="40"/><p>{{ search ? '未找到匹配的应用' : '暂无可访问的应用，请联系管理员创建或授权。' }}</p></div>
      <p v-if="management" class="management-note">点击应用进入业务表。在“应用权限”和“角色与权限”中配置用户访问范围。</p>
    </section>

    <div v-if="!management" class="home-grid">
      <section class="home-card workflow-card">
        <div class="welcome"><span class="welcome-avatar"><v-icon icon="mdi-account-outline" size="34" /></span><div><h2>{{ account.username }}，{{ greeting }}！<span class="wave">☀</span></h2><p>今天的工作从这里开始</p></div></div>
        <div class="card-heading"><h2>我的流程</h2></div>
        <div class="workflow-stats"><div><strong>—</strong><span>待办</span></div><div><strong>—</strong><span>待阅</span></div><div><strong>—</strong><span>我发起的</span></div></div>
        <v-tabs v-model="tab" color="primary" density="compact"><v-tab value="todo">待办</v-tab><v-tab value="read">待阅</v-tab><v-tab value="started">我发起的</v-tab></v-tabs>
        <div class="empty-state workflow-empty"><v-icon icon="mdi-folder-open-outline" size="64"/><p>暂无{{ { todo: '待办', read: '待阅', started: '发起的流程' }[tab] }}</p><small>审批流程功能尚未接入</small></div>
      </section>
      <section class="home-card message-card">
        <div class="card-heading"><h2>消息中心</h2></div>
        <div class="empty-state"><v-icon icon="mdi-email-open-outline" size="58"/><p>暂无消息</p><small>消息通知功能尚未接入</small></div>
      </section>
      <section class="home-card favorites-card">
        <div class="card-heading"><h2>常用应用</h2><v-btn v-if="favoriteApps.length" variant="text" color="primary" size="small" @click="favoritesOpen = true">编辑</v-btn></div>
        <div v-if="favoriteApps.length" class="application-grid compact-grid"><button v-for="app in favoriteApps" :key="app.id" class="application-tile" @click="open(app)"><span class="application-icon blue"><v-icon icon="mdi-apps" size="26"/></span><span class="application-name">{{ app.project_name }}</span></button></div>
        <div v-else class="empty-state"><p>将常用应用添加到此处</p><v-btn color="primary" variant="outlined" prepend-icon="mdi-plus" @click="favoritesOpen = true">添加</v-btn></div>
      </section>
      <section class="home-card quick-card">
        <div class="card-heading"><h2>快速新增</h2></div>
        <div v-if="apps.length" class="quick-links"><button v-for="app in apps.slice(0,6)" :key="app.id" @click="open(app)"><v-icon icon="mdi-table-plus"/>{{ app.project_name }}</button></div>
        <p class="section-note">{{ apps.length ? '选择应用，进入业务表后新增记录。' : '应用授权后，可从这里进入业务表新增记录。' }}</p>
      </section>
      <section class="home-card shortcut-card">
        <div class="card-heading"><h2>快捷入口</h2><v-text-field v-model="entrySearch" placeholder="搜索入口" aria-label="搜索快捷入口" prepend-inner-icon="mdi-magnify" hide-details density="compact" variant="solo-filled" flat class="entry-search"/><v-btn v-if="shortcutIds.length" variant="text" color="primary" size="small" @click="shortcutsOpen = true">编辑</v-btn></div>
        <div v-if="shortcutApps.length" class="quick-links"><button v-for="app in shortcutApps" :key="app.id" @click="open(app, '/dashboard')"><v-icon icon="mdi-chart-box-outline"/>{{ app.project_name }} · 看板</button></div>
        <div v-else class="empty-state"><p>{{ entrySearch ? '未找到匹配的入口' : '添加常用数据看板，便于快速访问' }}</p><v-btn color="primary" variant="outlined" prepend-icon="mdi-plus" @click="shortcutsOpen = true">添加</v-btn></div>
      </section>
    </div>

    <v-dialog v-model="favoritesOpen" max-width="480"><v-card title="设置常用应用"><v-card-text><v-checkbox v-for="app in apps" :key="app.id" :label="app.project_name" :model-value="favorites.includes(app.id)" hide-details @update:model-value="toggleFavorite(app.id)"/><p v-if="!apps.length">暂无可添加的应用。</p></v-card-text><v-card-actions><v-spacer/><v-btn color="primary" @click="favoritesOpen = false">完成</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="shortcutsOpen" max-width="480"><v-card title="添加看板快捷入口"><v-card-text><v-checkbox v-for="app in apps" :key="app.id" :label="`${app.project_name} · 数据看板`" :model-value="shortcutIds.includes(app.id)" hide-details @update:model-value="toggleShortcut(app.id)"/><p v-if="!apps.length">暂无可添加的应用。</p></v-card-text><v-card-actions><v-spacer/><v-btn color="primary" @click="shortcutsOpen = false">完成</v-btn></v-card-actions></v-card></v-dialog>
  </div>
</template>

<style scoped>
.home-page { color:var(--text); }
.home-card { background:var(--panel); border-radius:10px; padding:24px; min-width:0; }
.card-heading { display:flex; align-items:center; justify-content:space-between; gap:16px; min-height:34px; }
h1,h2 { font-size:18px; font-weight:700; margin:0; }
.heading-actions { display:flex; align-items:center; gap:10px; }
.app-search { width:240px; }
.entry-search { max-width:170px; margin-left:auto; }
.application-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(116px,1fr)); gap:24px 18px; padding:30px 0 8px; max-height:290px; overflow:auto; }
.application-tile { display:flex; flex-direction:column; align-items:center; gap:12px; padding:12px 8px; border-radius:10px; cursor:pointer; color:var(--text); min-width:0; }
.application-tile:hover { background:var(--panel-soft); }
.application-tile:focus-visible,.quick-links button:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
.application-icon { width:58px; height:58px; border-radius:16px; display:grid; place-items:center; color:white; }
.blue { background:linear-gradient(145deg,#587cfa,#70bcff); }.green { background:linear-gradient(145deg,#68d99a,#b8e884); }.orange { background:linear-gradient(145deg,#ed805e,#f2bd91); }.purple { background:linear-gradient(145deg,#8278f7,#ada0ff); }.pink { background:linear-gradient(145deg,#e9709a,#eea4b1); }
.application-name { font-size:14px; line-height:1.5; max-width:100%; overflow-wrap:anywhere; text-align:center; }
.home-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px; margin-top:18px; }
.workflow-card { grid-row:span 2; min-height:600px; }
.welcome { display:flex; align-items:center; gap:16px; margin:0 0 32px; }
.welcome h2 { font-size:19px; }.welcome p { font-size:13px; color:var(--muted); margin-top:8px; }
.welcome-avatar { width:64px; height:64px; flex-shrink:0; display:grid; place-items:center; color:white; border-radius:19px; background:#527fff; }
.wave { color:#efb944; margin-left:8px; }
.workflow-stats { display:flex; justify-content:space-around; padding:30px 0 36px; }
.workflow-stats div { display:grid; gap:12px; text-align:center; }.workflow-stats strong { font-size:32px; font-weight:500; }.workflow-stats span { font-size:14px; }
.empty-state { min-height:210px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; color:var(--muted); font-size:14px; text-align:center; }
.empty-state .v-icon { color:#87a7ee; }.empty-state small { font-size:12px; }.workflow-empty { min-height:270px; }.apps-empty { min-height:145px; }
.message-card,.favorites-card { min-height:300px; }.quick-card,.shortcut-card { min-height:220px; }
.compact-grid { grid-template-columns:repeat(auto-fill,minmax(100px,1fr)); padding-top:18px; }
.quick-links { display:flex; gap:10px; flex-wrap:wrap; margin-top:24px; }
.quick-links button { display:flex; align-items:center; gap:8px; text-align:left; border-radius:6px; padding:10px 12px; background:var(--panel-soft); font-size:13px; color:var(--text); }
.quick-links .v-icon { color:#648eff; }.section-note,.management-note { font-size:12px; color:var(--muted); margin-top:18px; }
@media(min-width:1600px) { .application-grid { grid-template-columns:repeat(auto-fill,minmax(130px,1fr)); } }
@media(max-width:1100px) { .home-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }.workflow-card { grid-row:span 2; }.shortcut-card { grid-column:1/-1; } }
@media(max-width:700px) { .home-grid { grid-template-columns:minmax(0,1fr); }.workflow-card { grid-row:auto; min-height:500px; }.shortcut-card { grid-column:auto; }.home-card { padding:18px; }.card-heading { flex-wrap:wrap; gap:10px; }.heading-actions { width:100%; flex-wrap:wrap; }.app-search { width:160px; flex:1; }.application-grid { grid-template-columns:repeat(auto-fill,minmax(90px,1fr)); gap:12px; }.entry-search { max-width:160px; }.welcome h2 { font-size:17px; } }
</style>
