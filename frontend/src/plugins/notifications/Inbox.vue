<script setup>
import { computed, inject, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { language } from '../../i18n'
import { requestJson, postJson } from '../../api/http'
const props=defineProps({compact:{type:Boolean,default:true}})
const {apps}=inject('erpApps'),router=useRouter()
const rows=ref([]),error=ref(''),loading=ref(false),marking=ref(false),unread=ref(0),total=ref(0),page=ref(1)
const status=ref('unread'),project=ref(null),category=ref('all'),search=ref('')
const categories={approval:'审批提醒',job:'任务通知',record:'业务记录',application:'应用消息'}
const icons={approval:'mdi-clipboard-check-outline',job:'mdi-progress-check',record:'mdi-file-document-outline',application:'mdi-apps'}
const size=computed(()=>props.compact?5:20)
const path=()=>`/platform/notifications/inbox/?${new URLSearchParams({status:status.value,category:category.value,page:page.value,page_size:size.value,...(project.value?{project_id:project.value}:{}),...(search.value.trim()?{search:search.value.trim()}:{})})}`
let generation=0,searchTimer,alive=true
async function load(){
 const current=++generation;loading.value=true;error.value=''
 try{const data=await requestJson(path());if(current===generation){rows.value=data.rows;unread.value=data.unread;total.value=data.total;if(page.value>1&&!data.rows.length&&data.total){page.value=Math.ceil(data.total/size.value);load()}}}
 catch(cause){if(current===generation){rows.value=[];error.value=cause.message}}
 finally{if(current===generation)loading.value=false}
}
watch([status,project,category,()=>apps.value.map(app=>app.id).join(',')],()=>{page.value=1;load()},{immediate:true})
async function mark(items,value=true){
 if(marking.value)return false
 const current=generation;marking.value=true;error.value=''
 try{await postJson('/platform/notifications/inbox/',{ids:items.map(item=>item.id),read:value},{method:'PATCH'});if(current===generation)await load();return true}
 catch(cause){if(current===generation)error.value=cause.message;return false}
 finally{marking.value=false}
}
async function openMessage(item){if(!item.read&&!await mark([item]))return;if(alive)await router.push(item.link)}
function applySearch(){clearTimeout(searchTimer);page.value=1;load()}
watch(search,()=>{clearTimeout(searchTimer);searchTimer=setTimeout(applySearch,300)})
onBeforeUnmount(()=>{alive=false;generation++;clearTimeout(searchTimer)})
</script>
<template>
 <div class="notification-inbox" :class="{'is-compact':compact}">
  <div v-if="compact" class="notification-home-link"><v-btn variant="text" color="primary" to="/notifications">{{ $label('查看全部') }}</v-btn></div>
  <div class="notification-workspace">
  <nav v-if="!compact" class="notification-categories" :aria-label="$label('消息类型')"><button v-for="entry in [['all','全部消息'],...Object.entries(categories)]" :key="entry[0]" type="button" :class="{active:category===entry[0]}" @click="category=entry[0]"><v-icon :icon="icons[entry[0]]||'mdi-inbox-outline'" size="20"/>{{ $label(entry[1]) }}</button></nav>
  <main class="notification-main">
  <div v-if="!compact" class="notification-toolbar">
   <v-select v-model="status" :items="[{title:$label('未读消息'),value:'unread'},{title:$label('已读消息'),value:'read'},{title:$label('全部消息'),value:'all'}]" :label="$label('消息状态')" hide-details density="compact"/>
   <template v-if="!compact"><v-select v-model="project" :items="[{title:$label('全部应用'),value:null},...apps.map(app=>({title:app.project_name,value:app.id}))]" :label="$label('所属应用')" hide-details density="compact"/><v-text-field v-model="search" :label="$label('搜索消息')" prepend-inner-icon="mdi-magnify" hide-details density="compact" clearable @keyup.enter="applySearch" @click:clear="search=''"/></template>
   <v-btn variant="text" :loading="loading" :disabled="marking" @click="load">{{ $label('刷新') }}</v-btn>
  </div>
  <div v-if="!compact" class="notification-summary"><span>{{ $label('未读 {count} 条',{count:unread}) }}<template v-if="!compact"> · {{ $label('符合筛选 {count} 条',{count:total}) }}</template></span><v-btn v-if="rows.some(item=>!item.read)" variant="text" size="small" :loading="marking" :disabled="loading" @click="mark(rows.filter(item=>!item.read))">{{ $label('本页标为已读') }}</v-btn></div>
  <v-alert v-if="error" type="warning" variant="tonal" class="mb-4">{{ $label(error) }}</v-alert>
  <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3"/>
  <div v-if="rows.length" class="notification-cards">
   <v-card v-for="item in rows" :key="item.id" class="notification-card" :class="{'is-unread':!item.read}" elevation="0" :data-notification-id="item.id" :tabindex="compact&&item.link?0:undefined" :role="compact&&item.link?'link':undefined" @click="compact&&item.link&&openMessage(item)" @keydown.enter="compact&&item.link&&openMessage(item)">
    <div class="notification-icon"><v-icon :icon="icons[item.category] || 'mdi-bell-outline'" size="23"/></div>
    <div class="notification-content"><div class="notification-title"><span v-if="!item.read" class="unread-dot" :aria-label="$label('未读')"/><h3>{{ item.title }}</h3><v-chip size="x-small" :color="item.read?'secondary':'primary'" variant="tonal">{{ item.read?$label('已读'):$label('未读') }}</v-chip></div><div class="notification-meta"><span>{{ item.project_name }}</span><span>{{ $label(categories[item.category] || '应用消息') }}</span><time :datetime="item.created_at">{{ new Date(item.created_at).toLocaleString(language) }}</time></div></div>
    <div v-if="!compact" class="notification-actions"><v-btn v-if="item.link" variant="tonal" color="primary" size="small" :disabled="marking" @click="openMessage(item)">{{ $label('查看') }}</v-btn><v-btn variant="text" size="small" :disabled="marking" @click="mark([item],!item.read)">{{ item.read?$label('标记未读'):$label('标记已读') }}</v-btn></div>
   </v-card>
  </div>
  <div v-else-if="!loading&&!error" class="notification-empty"><v-icon icon="mdi-email-check-outline" size="48"/><p>{{ status==='unread'?$label('暂无未读消息'):$label('暂无符合条件的消息') }}</p><v-btn v-if="!compact&&status==='unread'" variant="text" color="primary" @click="status='all'">{{ $label('查看全部消息') }}</v-btn></div>
  <v-pagination v-if="!compact && total>size" v-model="page" :length="Math.ceil(total/size)" :total-visible="5" :disabled="loading||marking" @update:model-value="load"/>
 </main></div>
 </div>
</template>
<style scoped>
.notification-home-link{display:flex;justify-content:flex-end;margin-top:-42px;margin-bottom:16px}.notification-workspace{display:flex;gap:28px}.notification-categories{width:190px;flex:none;display:flex;flex-direction:column;gap:6px;border-right:1px solid var(--line);padding-right:20px}.notification-categories button{display:flex;align-items:center;gap:12px;text-align:left;padding:13px 16px;border-radius:8px;color:var(--muted)}.notification-categories button.active{background:rgba(var(--v-theme-primary),.09);color:rgb(var(--v-theme-primary));font-weight:600}.notification-main{min-width:0;flex:1}.is-compact .notification-card[role=link]{cursor:pointer}.is-compact .notification-card[role=link]:focus-visible{outline:2px solid rgb(var(--v-theme-primary))}
@media(max-width:700px){.notification-workspace{flex-direction:column;gap:18px}.notification-categories{width:100%;flex-direction:row;overflow:auto;border-right:0;border-bottom:1px solid var(--line);padding:0 0 12px}.notification-categories button{white-space:nowrap;flex:none}}

.notification-toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:12px}.notification-toolbar>.v-input{flex:1 1 160px;min-width:130px;max-width:260px}.notification-summary{display:flex;align-items:center;justify-content:space-between;gap:12px;color:var(--muted);font-size:12px;margin-bottom:12px;min-height:28px}.notification-cards{display:grid;gap:12px}.notification-card{display:flex;align-items:flex-start;gap:14px;padding:18px;border:1px solid var(--line);border-radius:9px;background:var(--panel)}.notification-card.is-unread{border-left:3px solid rgb(var(--v-theme-primary));background:color-mix(in srgb,var(--panel) 97%,rgb(var(--v-theme-primary)))}.notification-icon{display:grid;place-items:center;width:40px;height:40px;flex:none;border-radius:9px;color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.07)}.notification-content{min-width:0;flex:1}.notification-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.notification-title h3{font-size:14px;font-weight:600;margin:0;overflow-wrap:anywhere}.unread-dot{width:6px;height:6px;border-radius:50%;background:rgb(var(--v-theme-primary));flex:none}.notification-meta{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:10px}.notification-actions{display:flex;gap:6px;flex-wrap:wrap;flex:none}.notification-empty{display:grid;justify-items:center;gap:14px;padding:48px 16px;color:var(--muted)}.notification-empty p{margin:0;font-size:13px}.is-compact .notification-card{padding:14px;flex-wrap:wrap}.is-compact .notification-actions{margin-left:auto}.is-compact .notification-meta{gap:8px}.is-compact .notification-toolbar>.v-input{max-width:190px}
@media(max-width:600px){.notification-toolbar>.v-input{max-width:none;flex-basis:calc(50% - 12px)}.notification-card{padding:14px;gap:10px;flex-wrap:wrap}.notification-actions{width:100%;justify-content:flex-end}.notification-icon{width:32px;height:32px}}
</style>
