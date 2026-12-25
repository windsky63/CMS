<script setup>
import { t as platformT } from '../i18n'
import { computed, inject, ref, watch } from 'vue'
import MenuIcon from '../components/MenuIcon.vue'
import { applicationBackground } from '../platform/applicationColors'
import {homeExtensions} from '../platform/plugins/registry'
import { useRouter } from 'vue-router'
import { selectedProjectId, setSelectedProjectId } from '../services/projectState'
import { requestJson, postJson } from '../api/http'
import { moveApplication } from '../platform/applicationOrder'

defineProps({ management: Boolean })
const { apps, account, loading, reload, create, edit } = inject('erpApps')
const router = useRouter()
const search = ref('')
const ordering = ref(false), draggedId = ref(null), previewTargetId = ref(null), sortError = ref('')
let dragOrder = []
function cancelOrder() {
  draggedId.value = null
  previewTargetId.value = null
  dragOrder = []
}
watch([search, apps], cancelOrder)
const previewApps = computed(() => draggedId.value == null ? apps.value : moveApplication(apps.value, draggedId.value, previewTargetId.value))
function previewOrder(event, index) {
  if (draggedId.value == null || ordering.value || search.value.trim()) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'move'
  previewTargetId.value = apps.value[index]?.id ?? draggedId.value
}
function startOrder(event, app) {
  if (ordering.value || search.value.trim()) { event.preventDefault(); return }
  draggedId.value = app.id
  previewTargetId.value = app.id
  dragOrder = apps.value.map(item => item.id)
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', String(app.id))
  const entry = event.currentTarget.closest('.application-entry')
  if (entry) event.dataTransfer.setDragImage(entry, entry.offsetWidth / 2, 24)
}
async function saveOrder(sourceId, targetId, previous = apps.value.map(item => item.id)) {
  if (ordering.value || sourceId === targetId || search.value.trim() || !(account.value.admin || account.value.administrator)) return
  const snapshot = [...apps.value]
  const next = moveApplication(apps.value, sourceId, targetId)
  ordering.value = true; sortError.value = ''; draggedId.value = null
  apps.value = next
  try {
    const data = await postJson('/projects/order/', { order: next.map(item => item.id), previous_order: previous })
    apps.value = data.rows
  } catch (cause) {
    apps.value = snapshot
    sortError.value = cause.message
    try { await reload() } catch { /* Keep the last confirmed order when offline. */ }
  } finally { ordering.value = false }
}
function dropOrder() {
  const source = draggedId.value, target = previewTargetId.value, previous = dragOrder
  cancelOrder()
  if (source != null && target != null) saveOrder(source, target, previous)
}
function stepOrder(app, offset) {
  const index = apps.value.findIndex(item => item.id === app.id)
  const target = apps.value[index + offset]
  if (target) saveOrder(app.id, target.id)
}
const entrySearch = ref('')
const favoritesOpen = ref(false)
const shortcutsOpen = ref(false)
const deletionOpen = ref(false), deletion = ref(null), deletionTarget = ref(null), deletionName = ref(''), deletionBusy = ref(false), deletionError = ref(''), notice = ref('')
const canDelete = app => app.can_delete !== false && (account.value.admin || app.permissions?.includes('project.delete'))
async function previewDeletion(app) {
  deletionTarget.value=app;deletion.value=null;deletionName.value='';deletionError.value='';deletionOpen.value=true;deletionBusy.value=true
  try { deletion.value=await requestJson(`/projects/${app.id}/deletion/`) }
  catch(error) { deletionError.value=error.message }
  finally { deletionBusy.value=false }
}
async function deleteApplication() {
  if(deletionBusy.value||!deletion.value)return
  deletionBusy.value=true;deletionError.value=''
  try {
    const result=await postJson(`/projects/${deletionTarget.value.id}/`,{name:deletionName.value,confirmation:deletion.value.confirmation},{method:'DELETE'})
    if(selectedProjectId.value===deletionTarget.value.id)setSelectedProjectId(null)
    notice.value=result.cleanup_pending?result.message:'应用及所属数据已永久删除'
    deletionOpen.value=false;await reload()
  } catch(error) { deletionError.value=error.message }
  finally { deletionBusy.value=false }
}
const favorites = ref([])
const shortcutIds = ref([])
const filtered = computed(() => previewApps.value.filter(app => app.project_name.toLowerCase().includes(search.value.trim().toLowerCase())))
const favoriteApps = computed(() => apps.value.filter(app => favorites.value.includes(app.id)))
const shortcutApps = computed(() => apps.value.filter(app => shortcutIds.value.includes(app.id) && app.project_name.includes(entrySearch.value.trim())))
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
const canEdit = app => account.value.admin || app.permissions?.includes('project.edit')
function open(app, path = '/tables') {
  setSelectedProjectId(app.id)
  router.push(path === '/tables' ? (app.entry_path || `/apps/${app.id}`) : path)
}
</script>

<template>
  <div class="home-page">
    <v-alert v-if="notice" type="info" variant="tonal" closable class="mb-4" @click:close="notice=''">{{$label(notice)}}</v-alert>
    <v-alert v-if="sortError" type="error" variant="tonal" closable class="mb-4" @click:close="sortError=''">{{sortError}}</v-alert>
    <section class="home-card applications">
      <div class="card-heading">
        <h1>{{ management ? $label("应用管理") : $label("全部应用") }}</h1>
        <div class="heading-actions">
          <v-text-field v-model="search" :placeholder="$label(&quot;搜索应用&quot;)" :aria-label="$label(&quot;搜索应用&quot;)" prepend-inner-icon="mdi-magnify" hide-details density="compact" variant="solo-filled" flat class="app-search" />
          <v-btn v-if="management && (account.admin || account.administrator)" color="primary" prepend-icon="mdi-plus" data-tour="create-app" @click="create"> {{ $label("创建应用") }} </v-btn>
          <v-btn icon="mdi-refresh" size="small" variant="text" :loading="loading" :aria-label="$label(&quot;刷新应用&quot;)" @click="reload" />
        </div>
      </div>
      <v-progress-linear v-if="loading" indeterminate color="primary" />
      <p v-if="management && (account.admin || account.administrator)" class="management-note">{{ ordering ? $label("正在保存应用顺序…") : search.trim() ? $label("清空搜索后可拖动调整应用顺序。") : $label("拖动排序手柄调整应用顺序，自动保存；也可聚焦手柄后按方向键调整。") }}</p>
      <div v-if="filtered.length" class="application-grid" @drop.prevent="dropOrder" @keydown.esc="cancelOrder">
        <div v-for="(app,index) in filtered" :key="index" class="application-entry" :class="{ 'is-dragging': draggedId === app.id }" :data-application-id="app.id" @dragover="previewOrder($event,index)">
        <button v-if="management && (account.admin || account.administrator)" class="application-drag-handle" :draggable="!ordering && !search.trim()" :disabled="ordering || !!search.trim()" :aria-label="$label(&quot;拖动应用 {p0}&quot;,{p0:(app.project_name)})" @dragstart="startOrder($event, app)" @dragend="cancelOrder" @keydown.up.prevent="stepOrder(app,-1)" @keydown.left.prevent="stepOrder(app,-1)" @keydown.down.prevent="stepOrder(app,1)" @keydown.right.prevent="stepOrder(app,1)"><v-icon icon="mdi-drag" size="20" /></button>
        <button class="application-tile" @click="open(app)">
          <span class="application-icon" :style="{backgroundColor:applicationBackground(app)}"><MenuIcon :name="app.icon||'document'"/></span>
          <span class="application-name">{{ app.project_name }}</span>
        </button>
        <v-btn v-if="management && canEdit(app)" class="application-edit" size="small" variant="text" prepend-icon="mdi-pencil-outline" :aria-label="$label(&quot;编辑应用 {p0}&quot;,{p0:(app.project_name)})" @click="edit(app)"> {{ $label("编辑") }} </v-btn>
        <v-btn v-if="management && canDelete(app)" class="application-edit" size="small" variant="text" color="error" prepend-icon="mdi-delete-outline" :aria-label="$label(&quot;删除应用 {p0}&quot;,{p0:(app.project_name)})" @click="previewDeletion(app)"> {{ $label("删除") }} </v-btn>
        </div>
      </div>
      <div v-else-if="!loading" class="empty-state apps-empty"><v-icon icon="mdi-apps" size="40"/><p>{{ search ? $label("未找到匹配的应用") : $label("暂无可访问的应用，请联系管理员创建或授权。") }}</p></div>
    </section>

    <div v-if="!management" class="home-grid">
      <section class="home-card workflow-card">
        <div class="welcome"><span class="welcome-avatar"><v-icon icon="mdi-account-outline" size="34" /></span><div><h2>{{ account.username }}，{{ greeting }}！<span class="wave">☀</span></h2><p> {{ $label("今天的工作从这里开始") }} </p></div></div>
        <div class="card-heading"><h2> {{ $label("我的流程") }} </h2><v-btn to="/workflows" color="primary" variant="text" append-icon="mdi-arrow-right"> {{ $label("进入流程中心") }} </v-btn></div>
        <component v-for="panel in homeExtensions.filter(p=>p.id==='workflow-inbox')" :key="panel.id" :is="panel.component"/>
      </section>
      <section class="home-card message-card">
        <div class="card-heading"><h2> {{ $label("消息中心") }} </h2></div>
        <component v-for="panel in homeExtensions.filter(p=>p.id!=='workflow-inbox')" :key="panel.id" :is="panel.component"/>
      </section>
      <section class="home-card favorites-card">
        <div class="card-heading"><h2> {{ $label("常用应用") }} </h2><v-btn v-if="favoriteApps.length" variant="text" color="primary" size="small" @click="favoritesOpen = true"> {{ $label("编辑") }} </v-btn></div>
        <div v-if="favoriteApps.length" class="application-grid compact-grid"><button v-for="app in favoriteApps" :key="app.id" class="application-tile" @click="open(app)"><span class="application-icon" :style="{backgroundColor:applicationBackground(app)}"><MenuIcon :name="app.icon||'document'"/></span><span class="application-name">{{ app.project_name }}</span></button></div>
        <div v-else class="empty-state"><p> {{ $label("将常用应用添加到此处") }} </p><v-btn color="primary" variant="outlined" prepend-icon="mdi-plus" @click="favoritesOpen = true"> {{ $label("添加") }} </v-btn></div>
      </section>
      <section class="home-card quick-card">
        <div class="card-heading"><h2> {{ $label("快速新增") }} </h2></div>
        <div v-if="apps.length" class="quick-links"><button v-for="app in apps.slice(0,6)" :key="app.id" @click="open(app)"><v-icon icon="mdi-table-plus"/>{{ app.project_name }}</button></div>
        <p class="section-note">{{ apps.length ? $label("选择应用，进入业务表后新增记录。") : $label("应用授权后，可从这里进入业务表新增记录。") }}</p>
      </section>
      <section class="home-card shortcut-card">
        <div class="card-heading"><h2> {{ $label("快捷入口") }} </h2><v-text-field v-model="entrySearch" :placeholder="$label(&quot;搜索入口&quot;)" :aria-label="$label(&quot;搜索快捷入口&quot;)" prepend-inner-icon="mdi-magnify" hide-details density="compact" variant="solo-filled" flat class="entry-search"/><v-btn v-if="shortcutIds.length" variant="text" color="primary" size="small" @click="shortcutsOpen = true"> {{ $label("编辑") }} </v-btn></div>
        <div v-if="shortcutApps.length" class="quick-links"><button v-for="app in shortcutApps" :key="app.id" @click="open(app, '/dashboard')"><v-icon icon="mdi-chart-box-outline"/>{{ app.project_name }} {{ $label("· 看板") }} </button></div>
        <div v-else class="empty-state"><p>{{ entrySearch ? $label("未找到匹配的入口") : $label("添加常用数据看板，便于快速访问") }}</p><v-btn color="primary" variant="outlined" prepend-icon="mdi-plus" @click="shortcutsOpen = true"> {{ $label("添加") }} </v-btn></div>
      </section>
    </div>

    <v-dialog v-model="favoritesOpen" max-width="480"><v-card :title="$label(&quot;设置常用应用&quot;)"><v-card-text><v-checkbox v-for="app in apps" :key="app.id" :label="app.project_name" :model-value="favorites.includes(app.id)" hide-details @update:model-value="toggleFavorite(app.id)"/><p v-if="!apps.length"> {{ $label("暂无可添加的应用。") }} </p></v-card-text><v-card-actions><v-spacer/><v-btn color="primary" @click="favoritesOpen = false"> {{ $label("完成") }} </v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog v-model="shortcutsOpen" max-width="480"><v-card :title="$label(&quot;添加看板快捷入口&quot;)"><v-card-text><v-checkbox v-for="app in apps" :key="app.id" :label="$label(&quot;{p0} · 数据看板&quot;,{p0:(app.project_name)})" :model-value="shortcutIds.includes(app.id)" hide-details @update:model-value="toggleShortcut(app.id)"/><p v-if="!apps.length"> {{ $label("暂无可添加的应用。") }} </p></v-card-text><v-card-actions><v-spacer/><v-btn color="primary" @click="shortcutsOpen = false"> {{ $label("完成") }} </v-btn></v-card-actions></v-card></v-dialog>
  </div>
  <v-dialog v-model="deletionOpen" max-width="640" :persistent="deletionBusy" scrollable>
    <v-card class="management-ui management-dialog"><div class="management-dialog-head"><h2> {{ $label("永久删除应用") }} </h2><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭删除确认&quot;)" :disabled="deletionBusy" @click="deletionOpen=false"/></div>
      <v-card-text><v-progress-linear v-if="deletionBusy" indeterminate color="primary"/><v-alert v-if="deletionError" type="error" variant="tonal" class="mb-4">{{deletionError}}</v-alert>
        <template v-if="deletion"><p class="mb-4"> {{ $label("将永久删除“") }} {{deletion.name}} {{ $label("”及所属数据，删除后无法恢复。") }} </p>
          <v-table density="compact"><tbody><tr v-for="(label,key) in {tables:'业务表单',records:'业务记录（含回收站）',files:'文件及全部版本',jobs:'任务记录',approvals:'审批记录',schedules:'定时任务',histories:'历史记录'}" :key="key"><td>{{label}}</td><td>{{deletion.impact[key]||0}}</td></tr></tbody></v-table>
          <p class="management-description my-4"> {{ $label("同时清理应用菜单、插件配置、角色授权和关联配置。用户账号、组织、公共字典及其他应用保留。") }} </p>
          <v-alert v-if="deletion.blockers.length" type="warning" variant="tonal" class="mb-4"><div v-for="reason in deletion.blockers" :key="reason">{{reason}}</div></v-alert>
          <v-text-field v-model="deletionName" :label="$label(&quot;输入完整应用名称以确认&quot;)" :placeholder="deletion.name" :disabled="deletionBusy||!!deletion.blockers.length" hide-details/>
        </template>
      </v-card-text>
      <v-card-actions class="management-dialog-actions"><v-btn v-if="deletionError" variant="text" :disabled="deletionBusy" @click="previewDeletion(deletionTarget)"> {{ $label("重新检查影响") }} </v-btn><v-spacer/><v-btn :disabled="deletionBusy" @click="deletionOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="error" :loading="deletionBusy" :disabled="!deletion||!!deletion.blockers.length||deletionName!==deletion.name" @click="deleteApplication"> {{ $label("永久删除") }} </v-btn></v-card-actions>
    </v-card>
  </v-dialog>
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
.application-entry { min-width:0; display:flex; flex-direction:column; align-items:stretch; position:relative; }.application-entry.is-dragging{opacity:.55;outline:2px dashed rgb(var(--v-theme-primary));outline-offset:-2px;border-radius:10px;background:rgba(var(--v-theme-primary),.06)}.application-drag-handle{align-self:center;cursor:grab;color:var(--muted);border-radius:4px;padding:2px 8px}.application-drag-handle:active{cursor:grabbing}.application-drag-handle:disabled{opacity:.4;cursor:default}.application-drag-handle:focus-visible{outline:2px solid var(--primary)}
.application-edit { align-self:center; }
.application-tile:focus-visible,.quick-links button:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
.application-icon { width:58px; height:58px; border-radius:16px; display:grid; place-items:center; color:white; }
.blue { background:linear-gradient(145deg,#587cfa,#70bcff); }.green { background:linear-gradient(145deg,#68d99a,#b8e884); }.orange { background:linear-gradient(145deg,#ed805e,#f2bd91); }.purple { background:linear-gradient(145deg,#8278f7,#ada0ff); }.pink { background:linear-gradient(145deg,#e9709a,#eea4b1); }
.application-name { font-size:14px; line-height:1.5; max-width:100%; overflow-wrap:anywhere; text-align:center; }
.home-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px; margin-top:18px; }
.workflow-card { grid-row:span 2; min-height:600px; }
.welcome { display:flex; align-items:center; gap:16px; margin:0 0 32px; }
.welcome h2 { font-size:19px; }.welcome p { font-size:13px; color:var(--muted); margin-top:8px; }
.welcome-avatar { width:64px; height:64px; flex-shrink:0; display:grid; place-items:center; color:rgb(var(--v-theme-on-primary)); border-radius:19px; background:rgb(var(--v-theme-primary)); }
.wave { color:#efb944; margin-left:8px; }
.workflow-stats { display:flex; justify-content:space-around; padding:30px 0 36px; }
.workflow-stats div { display:grid; gap:12px; text-align:center; }.workflow-stats strong { font-size:32px; font-weight:500; }.workflow-stats span { font-size:14px; }
.empty-state { min-height:210px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; color:var(--muted); font-size:14px; text-align:center; }
.empty-state .v-icon { color:rgba(var(--v-theme-primary), .55); }.empty-state small { font-size:12px; }.workflow-empty { min-height:270px; }.apps-empty { min-height:145px; }
.message-card,.favorites-card { min-height:300px; }.quick-card,.shortcut-card { min-height:220px; }
.compact-grid { grid-template-columns:repeat(auto-fill,minmax(100px,1fr)); padding-top:18px; }
.quick-links { display:flex; gap:10px; flex-wrap:wrap; margin-top:24px; }
.quick-links button { display:flex; align-items:center; gap:8px; text-align:left; border-radius:6px; padding:10px 12px; background:var(--panel-soft); font-size:13px; color:var(--text); }
.quick-links .v-icon { color:rgb(var(--v-theme-primary)); }.section-note,.management-note { font-size:12px; color:var(--muted); margin-top:18px; }
@media(min-width:1600px) { .application-grid { grid-template-columns:repeat(auto-fill,minmax(130px,1fr)); } }
@media(max-width:1100px) { .home-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }.workflow-card { grid-row:span 2; }.shortcut-card { grid-column:1/-1; } }
@media(max-width:700px) { .home-grid { grid-template-columns:minmax(0,1fr); }.workflow-card { grid-row:auto; min-height:500px; }.shortcut-card { grid-column:auto; }.home-card { padding:18px; }.card-heading { flex-wrap:wrap; gap:10px; }.heading-actions { width:100%; flex-wrap:wrap; }.app-search { width:160px; flex:1; }.application-grid { grid-template-columns:repeat(auto-fill,minmax(90px,1fr)); gap:12px; }.entry-search { max-width:160px; }.welcome h2 { font-size:17px; } }
</style>

<style scoped>.application-icon{background:var(--panel-soft)}.application-icon :deep(svg){width:36px;height:36px}</style>
