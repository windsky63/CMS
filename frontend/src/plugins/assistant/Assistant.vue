<script setup>
import {ref,reactive,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import PageHeader from '../../components/PageHeader.vue'
import {askAssistant,fetchAssistantStatus} from '../../api/assistant'
import {selectedProjectId} from '../../services/projectState'
import {useRoute} from 'vue-router'
defineProps({embedded:Boolean})
const route=useRoute()

import {postJson} from '../../api/http'
const input=ref(''),messages=ref([]),error=ref(''),busy=ref(false),proposal=ref(null),status=ref(null),messageList=ref(null),followBottom=ref(true),pending=ref('')
const plans=ref([]),applying=ref(false)
let controller,generation=0
function reset(){generation++;controller?.abort();messages.value=[];plans.value=[];proposal.value=null;input.value='';error.value='';busy.value=false}
watch(selectedProjectId,reset)
onBeforeUnmount(()=>{generation++;controller?.abort()})
onMounted(async()=>{try{status.value=await fetchAssistantStatus()}catch{status.value=null}})
async function scroll(){await nextTick();if(followBottom.value&&messageList.value)messageList.value.scrollTop=messageList.value.scrollHeight}
watch(()=>messages.value.at(-1)?.content,scroll)
function trackScroll(){const list=messageList.value;followBottom.value=list.scrollHeight-list.scrollTop-list.clientHeight<80}
function notice(content){messages.value.push({role:'assistant',content});scroll()}
async function confirmPlan(plan){if(applying.value)return;const current=generation;applying.value=true;error.value='';try{await postJson(`/platform/ai/plans/${plan.id}/confirm/?project_id=${selectedProjectId.value}`,{});if(current===generation){plans.value=plans.value.filter(item=>item.id!==plan.id);notice('操作计划已执行。')}}catch(cause){if(current===generation)error.value=cause.message}finally{applying.value=false}}
input.value=sessionStorage.getItem('erp.aiPrompt')||'';sessionStorage.removeItem('erp.aiPrompt')
async function send(){
 if(busy.value||applying.value||!input.value.trim())return
 const current=generation;busy.value=true;error.value='';proposal.value=null;plans.value=[];followBottom.value=true;pending.value='正在生成回答'
 messages.value.push({role:'user',content:input.value.trim()});input.value=''
 const history=messages.value.filter(item=>item.content.trim()).slice(-9).map(({role,content})=>({role,content:content.slice(0,4000)}))
 const reply=reactive({role:'assistant',content:''});messages.value.push(reply);scroll();controller=new AbortController()
 try{await askAssistant(history,{projectId:selectedProjectId.value,route:route.path},controller.signal,(kind,data)=>{
  if(current!==generation)return
  if(kind==='delta')reply.content+=data.content||''
  if(kind==='reset')reply.content=''
  if(kind==='status')pending.value=data.message||pending.value
  if(kind==='error')error.value=data.message||data.error||'请求失败'
  if(kind==='action_plan')plans.value.push(data)
  if(kind==='table_preview')proposal.value=data
  if(kind==='done'){if(data.answer)reply.content=data.answer;if(data.tableProposal)proposal.value=data.tableProposal}
 })}catch(cause){if(current===generation&&cause.name!=='AbortError')error.value=cause.message}
 finally{if(current===generation){if(!reply.content)reply.content=controller.signal.aborted?'已停止生成。':plans.value.length||proposal.value?'操作计划已准备，请审阅后确认。':'暂未收到回答，请重试。';busy.value=false;pending.value='';scroll()}}
}
async function apply(){if(applying.value)return;const current=generation;applying.value=true;try{await postJson(`/business-tables/apply-proposal/?project_id=${selectedProjectId.value}`,{token:proposal.value.token});if(current===generation){proposal.value=null;notice('业务表已创建。')}}catch(cause){if(current===generation)error.value=cause.message}finally{applying.value=false}}
function keydown(event){if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();send()}}
</script>
<template>
 <div class="assistant-chat" :class="{'is-embedded':embedded}">
  <PageHeader v-if="!embedded" title="AI 助手"/>
  <div class="chat-toolbar"><span class="text-caption">{{status?.configured?'智能问答':'本地指南模式'}} · CMS 公共助手</span><v-spacer/><v-btn variant="text" size="small" prepend-icon="mdi-chat-plus-outline" :disabled="busy||applying" @click="reset">新对话</v-btn></div>
  <div ref="messageList" class="chat-messages" aria-live="polite" @scroll="trackScroll">
   <div v-if="!messages.length" class="chat-welcome"><v-icon icon="mdi-creation" size="44" color="primary"/><h3>有什么可以帮你？</h3><p>描述当前页面的操作问题，或让助手查询数据、准备可确认的操作计划。</p></div>
   <article v-for="(message,index) in messages" :key="index" class="chat-message" :class="message.role"><small>{{message.role==='user'?'你':'AI 助手'}}</small><div class="chat-bubble">{{message.content||'正在思考…'}}</div></article>
   <v-alert v-if="error" type="warning" variant="tonal" class="my-3">{{error}}</v-alert>
   <v-alert v-if="proposal" type="info" variant="tonal" class="my-3">已生成建表草稿：{{JSON.stringify(proposal)}}。<v-btn :loading="applying" @click="apply">确认创建</v-btn></v-alert>
   <v-card v-for="plan in plans" :key="plan.id" variant="outlined" class="pa-4 mt-4"><h3>待确认操作 · {{plan.tool}}</h3><p>有效期至 {{new Date(plan.expires_at).toLocaleString()}}</p><pre class="plan-preview">{{JSON.stringify(plan.preview,null,2)}}</pre><v-btn color="primary" :loading="applying" :disabled="busy" @click="confirmPlan(plan)">确认执行</v-btn><v-btn :disabled="applying" @click="plans=plans.filter(item=>item.id!==plan.id)">取消</v-btn></v-card>
  </div>
  <div class="chat-composer"><div v-if="busy" class="d-flex align-center mb-2 text-caption" role="status"><v-progress-circular indeterminate size="16" width="2" class="mr-2"/>{{pending}}<v-spacer/><v-btn size="small" variant="text" @click="controller?.abort()">停止生成</v-btn></div><v-textarea v-model="input" label="你的需求" placeholder="描述你想完成的操作，或遇到的问题…" rows="3" maxlength="4000" auto-grow max-rows="6" :disabled="busy||applying" variant="outlined" hide-details @keydown="keydown"/><div class="composer-footer"><small>Enter 发送，Shift + Enter 换行</small><v-btn color="primary" prepend-icon="mdi-arrow-up" :disabled="!input.trim()||busy||applying" @click="send">发送</v-btn></div></div>
 </div>
</template>
<style scoped>
.assistant-chat{height:calc(100dvh - 130px);min-height:420px;display:flex;flex-direction:column;background:rgb(var(--v-theme-surface));border-radius:12px}.assistant-chat.is-embedded{height:100%;min-height:0;border-radius:0}.chat-toolbar{display:flex;align-items:center;padding:8px 24px;border-bottom:1px solid rgba(var(--v-theme-on-surface),.08);flex-shrink:0}.chat-messages{flex:1;min-height:0;overflow-y:auto;padding:24px}.chat-welcome{height:100%;min-height:180px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;gap:16px;color:rgba(var(--v-theme-on-surface),.7)}.chat-welcome p{max-width:420px;line-height:1.8}.chat-message{display:flex;flex-direction:column;gap:6px;margin-bottom:20px;align-items:flex-start}.chat-message.user{align-items:flex-end}.chat-message small{opacity:.6;font-size:12px}.chat-bubble{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85;padding:14px 18px;border:1px solid rgba(var(--v-theme-on-surface),.1);border-radius:4px 16px 16px;max-width:96%}.user .chat-bubble{background:rgba(var(--v-theme-primary),.09);border-color:transparent;border-radius:16px 4px 16px 16px}.chat-composer{padding:16px 24px;border-top:1px solid rgba(var(--v-theme-on-surface),.1);flex-shrink:0}.composer-footer{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:10px}.composer-footer small{opacity:.55;font-size:12px}.plan-preview{white-space:pre-wrap;overflow-wrap:anywhere;max-height:280px;overflow:auto;margin:12px 0}@media(max-width:600px){.chat-messages,.chat-composer{padding:16px}.chat-toolbar{padding:8px 16px}}
</style>
