<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { requestJson, postJson } from '../../api/http'
import DateInput from './DateInput.vue'
import { useConfirmation } from '../confirmation'
const props=defineProps({projectId:Number,tables:{type:Array,default:()=>[]},active:Object,canDesign:Boolean})
const confirm=useConfirmation()
const links=ref([]),error=ref(''),notice=ref(''),loading=ref(false),saving=ref(false),open=ref(false)
const name=ref(''),tableId=ref(null),expires=ref(null),copyValue=ref('')
let generation=0
onBeforeUnmount(()=>generation++)
const endpoint=()=>`/platform/form-collections/?project_id=${props.projectId}`
const url=link=>new URL(link.path,window.location.origin).href
const expired=link=>link.expires_at&&new Date(link.expires_at)<=new Date()
async function load(){const current=++generation;loading.value=true;error.value='';try{const data=await requestJson(endpoint());if(current===generation)links.value=data.links}catch(cause){if(current===generation)error.value=cause.message}finally{if(current===generation)loading.value=false}}
watch(()=>props.projectId,()=>{open.value=false;load()},{immediate:true})
function create(){tableId.value=props.active?.id||props.tables.find(table=>!table.shared)?.id||null;name.value='';expires.value=null;error.value='';open.value=true}
async function save(){saving.value=true;error.value='';try{await postJson(endpoint(),{table_id:tableId.value,name:name.value,expires_at:expires.value});open.value=false;await load()}catch(cause){error.value=cause.message}finally{saving.value=false}}
async function toggle(link){
 if(link.enabled&&!await confirm({title:'停用外链',text:'停用后，访客将无法继续通过此链接提交数据。',confirmText:'停用'}))return
 saving.value=true;error.value=''
 try{await postJson(`/platform/form-collections/${link.id}/?project_id=${props.projectId}`,{revision:link.revision,enabled:!link.enabled},{method:'PATCH'});await load()}catch(cause){error.value=cause.message}finally{saving.value=false}
}
async function copy(link){error.value='';notice.value='';try{await navigator.clipboard.writeText(url(link));notice.value='链接已复制'}catch{copyValue.value=url(link)}}
</script>
<template>
 <section class="collection-manager">
  <header class="collection-heading"><div><h2>{{ $label('表单外链') }}</h2><p>{{ $label('发布免登录填写入口，收集的数据直接保存到对应表单。') }}</p></div><v-btn color="primary" prepend-icon="mdi-plus" :disabled="!canDesign||saving" @click="create">{{ $label('新建外链') }}</v-btn></header>
  <div class="collection-body">
   <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{ $label(error) }}</v-alert><v-alert v-if="notice" type="success" variant="tonal" closable class="mb-4" @click:close="notice=''">{{ $label(notice) }}</v-alert>
   <p class="collection-note">{{ $label('访客只能提交新记录，不能查看已有数据。停用或到期后，链接立即停止接收。') }}</p>
   <v-progress-linear v-if="loading" indeterminate/>
   <article v-for="link in links" :key="link.id" class="collection-card"><div class="collection-card-title"><v-icon icon="mdi-link-variant" color="primary"/><h3>{{ link.name }}</h3><v-chip size="small" :color="!link.enabled||expired(link)?undefined:'success'">{{ $label(!link.enabled?'已停用':expired(link)?'已到期':'收集中') }}</v-chip></div><p>{{ link.table_name }}</p><div class="collection-meta"><span>{{ $label('已收集 {count} 条',{count:link.submission_count}) }}</span><span>{{ link.expires_at?$label('有效期至 {date}',{date:new Date(link.expires_at).toLocaleString()}):$label('长期有效') }}</span></div><div class="collection-actions"><v-btn variant="tonal" size="small" prepend-icon="mdi-content-copy" @click="copy(link)">{{ $label('复制链接') }}</v-btn><v-btn :href="url(link)" target="_blank" rel="noopener noreferrer" variant="text" size="small" prepend-icon="mdi-open-in-new">{{ $label('打开填写页') }}</v-btn><v-spacer/><v-btn variant="text" size="small" :color="link.enabled?'error':'primary'" :disabled="saving||!canDesign||!!expired(link)" @click="toggle(link)">{{ $label(link.enabled?'停用':'启用') }}</v-btn></div></article>
   <div v-if="!loading&&!links.length" class="collection-empty"><v-icon icon="mdi-link-variant-plus" size="42"/><h3>{{ $label('暂无表单外链') }}</h3><p>{{ $label('选择一张表单创建填写链接，即可向外部人员收集数据。') }}</p></div>
  </div>
  <v-dialog v-model="open" max-width="560" :persistent="saving"><v-card :title="$label('新建外链')"><v-card-text class="collection-create"><v-alert v-if="error" type="error" variant="tonal">{{ $label(error) }}</v-alert><div><label class="collection-input-label">{{ $label('收集到表单') }}</label><v-select v-model="tableId" :items="tables.filter(table=>!table.shared)" item-title="name" item-value="id" :aria-label="$label('收集到表单')" :disabled="saving" variant="outlined" hide-details/></div><div><label class="collection-input-label">{{ $label('外链名称') }}</label><v-text-field v-model="name" :aria-label="$label('外链名称')" maxlength="120" :disabled="saving" variant="outlined" hide-details/></div><div><label class="collection-input-label">{{ $label('有效期（留空为长期有效）') }}</label><DateInput v-model="expires" mode="datetime" value-type="iso" :aria-label="$label('有效期（留空为长期有效）')" :disabled="saving" variant="outlined" hide-details/></div><p>{{ $label('必填的关联、成员和附件字段暂不支持外链收集。') }}</p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="saving" @click="open=false">{{ $label('取消') }}</v-btn><v-btn color="primary" :loading="saving" :disabled="!tableId||!name.trim()" @click="save">{{ $label('创建外链') }}</v-btn></v-card-actions></v-card></v-dialog>
  <v-dialog :model-value="!!copyValue" max-width="600" @update:model-value="!$event&&(copyValue='')"><v-card :title="$label('复制链接')"><v-card-text><v-text-field :model-value="copyValue" :label="$label('填写地址')" readonly variant="outlined" hide-details @focus="$event.target.select()"/></v-card-text><v-card-actions><v-spacer/><v-btn @click="copyValue=''">{{ $label('关闭') }}</v-btn></v-card-actions></v-card></v-dialog>
 </section>
</template>
<style scoped>
.collection-manager{height:100%;display:flex;flex-direction:column;min-height:0;background:var(--panel)}.collection-heading{display:flex;align-items:center;gap:16px;justify-content:space-between;padding:24px 28px;border-bottom:1px solid var(--line)}.collection-heading h2{font-size:20px}.collection-heading p{font-size:13px;color:var(--muted);margin-top:8px}.collection-body{padding:24px 28px;overflow:auto;min-height:0;flex:1}.collection-note{color:var(--muted);font-size:13px;margin-bottom:22px;line-height:1.8}.collection-card{border:1px solid var(--line);border-radius:8px;padding:22px 24px;margin-bottom:18px}.collection-card-title{display:flex;align-items:center;gap:10px}.collection-card-title h3{font-size:16px}.collection-card>p{margin:12px 0;color:var(--muted);font-size:13px}.collection-meta{display:flex;gap:24px;flex-wrap:wrap;color:var(--muted);font-size:12px}.collection-actions{display:flex;align-items:center;gap:8px;margin-top:18px}.collection-empty{text-align:center;color:var(--muted);padding:80px 20px}.collection-empty h3{margin:16px 0 10px;color:var(--text)}.collection-empty p{font-size:13px}.collection-input-label{display:block;margin-bottom:10px;font-size:13px;color:var(--text)}.collection-create{display:grid;gap:22px;padding-top:22px!important}.collection-create>p{font-size:12px;color:var(--muted)}@media(max-width:700px){.collection-heading{align-items:flex-start;padding:20px 16px;flex-wrap:wrap}.collection-body{padding:16px}.collection-card{padding:18px 14px}.collection-actions{flex-wrap:wrap}}
</style>
